# Architecture

## Why a separate runner (not n8n Execute Command)

n8n here runs in Docker (`n8n-ffmpeg-py:latest`, v2.65.1). `Execute Command`:
- is disabled by default since n8n 2.0,
- would run inside the n8n container, not on the Windows host / not where Blender is,
- concatenating user input into a shell is a command-injection risk.

So n8n is **orchestration only**. Blender runs in a dedicated runner container that accepts only
predefined conversion profiles over HTTP.

## Decoupling: n8n never touches the runner filesystem

The runner owns `shared-data/`. n8n uploads the file as **multipart** to `POST /v1/jobs`; the runner
writes it into its own `inbox/`. Previews and the GLB are served back over HTTP
(`/preview/{view}`, `/model.glb`). Result: no new bind mount on the running n8n container
(handoff rule #2 preserved). The user can also drop files directly into `shared-data/inbox/`.

## Networking

Both containers sit on the external `n8n-net` bridge. n8n calls
`http://roblox-asset-runner:8000` by DNS — no `host.docker.internal`. The runner also publishes
`127.0.0.1:8000` on the host for local testing/QA only.

## Pipeline stages (runner)

1. **inspect** (`inspect_asset.py`) — metrics only, never saves the .blend.
2. **process** (`process_asset.py`) — normalize (remove cams/lights, apply transforms, triangulate,
   drop unused material slots) → optimize (decimate meshes over 20k tris) → export
   `asset_roblox.fbx` + `asset_roblox.glb` → render 4 workbench previews (CPU, GPU-zero).
3. **validate** (`app/validate.py`, pure Python) — blocking errors + warnings + manifest.
4. **awaiting_review** — human opens the viewer, approves/rejects.

## Data layout

```
shared-data/
  inbox/                 uploads / hand-dropped sources
  jobs/<uuid>/
    source/<original>    read-only copy (original never modified)
    output/              asset_roblox.fbx, .glb, preview_*.png, conversion.json
    inspection.json  validation-report.json  manifest.json  state.json
  quarantine/            forbidden-license jobs
  approved/              (reserved)
```

## Roblox spec targets (validator)

- ≤ 20,000 triangles per mesh · output ≤ 20 MB (Open Cloud single-call limit)
- Triangulated, transforms applied, axis normalized
- PBR maps `_ALB/_MET/_NOR/_RGH`; OpenGL tangent-space normals (DirectX → warn)
- No rig/animation/shape-keys in MVP → warned, not converted
