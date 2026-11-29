# Roblox Asset Conversion Pipeline

Semi-automatic pipeline that prepares Unity / Unreal-Fab / Meshy 3D assets (FBX, GLB/glTF, OBJ)
for Roblox. **n8n orchestrates; a separate Blender runner does the work.** Nothing is uploaded to
Roblox without explicit human approval.

```
n8n (Docker, n8n-net) ──HTTP+token──► runner (FastAPI + Blender headless, n8n-net)
   form / review / approve            inspect → normalize → optimize → export FBX+GLB
                                       → 4 previews → validate → manifest
                                       → /viewer (three.js Roblox-suitability QA page)
```

## Phases

| Phase | Scope | State |
|------|-------|-------|
| 1 | Local runner MVP (convert + validate + manifest + preview) | built |
| 2 | n8n integration (convert/review/approve, **mock** upload) | built |
| 3 | **Roblox suitability web viewer** (GLB 3D + spec checklist) — the test stage | built |
| 4 | Real Roblox Open Cloud upload | deferred until API key provided |

## Requirements (already satisfied on this host)

- Docker + the external `n8n-net` bridge (n8n already runs on it)
- ~3 GB disk for the runner image (Blender bundled)
- Blender is baked into the image — **no host install**
- Roblox Open Cloud API key: **not needed** until Phase 4

## Start

```bash
cp .env.example .env        # already generated with a random RUNNER_TOKEN
docker compose build         # ~a few minutes: pulls Blender + three.js
docker compose up -d
curl http://127.0.0.1:8000/health
```

`/health` returns `blender_available: true` and the detected Blender version.

## Generate test fixtures (optional)

```bash
docker compose exec runner /opt/blender/blender --background --factory-startup \
  --python blender/make_fixtures.py
# writes small_prop.glb, highpoly.fbx, multimat.obj into shared-data/inbox/
```

## Submit a job (host test)

```bash
TOKEN=$(grep RUNNER_TOKEN .env | cut -d= -f2)
curl -X POST http://127.0.0.1:8000/v1/jobs \
  -H "X-Runner-Token: $TOKEN" \
  -F 'payload={"asset_name":"chair","source_platform":"meshy","license":{"status":"verified"},"profile":"roblox_static_prop"}' \
  -F 'file=@shared-data/inbox/small_prop.glb'
# → { "job_id": "...", "status": "queued", "status_url": "/v1/jobs/..." }
```

Then open the **suitability viewer** in a browser:

```
http://127.0.0.1:8000/v1/jobs/<job_id>/viewer
```

3D GLB preview + green/yellow/red Roblox spec checklist (triangles ≤ 20k, file ≤ 20 MB,
single UV, no rig, license verified) + 4 render thumbnails.

## Approve / reject

```bash
curl -X POST http://127.0.0.1:8000/v1/jobs/<job_id>/approve -H "X-Runner-Token: $TOKEN"
```

Approval only flips the review flag and recomputes `publish_allowed`. It does **not** upload.

## Tests

```bash
docker compose exec runner python -m pytest -q
```

## Stop / rollback

```bash
docker compose down            # stop runner (n8n untouched)
docker compose down --rmi local # also remove the runner image
```

The runner has its own container, image, and volume (`shared-data/`). It only **joins**
`n8n-net`; it never modifies the n8n container, its DB, or its bind mounts. Source files under
`shared-data/inbox/` are copied read-only into each job and never modified in place.

## Security summary

- Runner published on `127.0.0.1` only; n8n reaches it via the private `n8n-net` DNS name.
- Every mutating/job endpoint requires the shared `RUNNER_TOKEN` (constant-time compared).
- No free-form shell/Python/Blender expression is accepted — only the allowlisted profile
  `roblox_static_prop` and fixed Blender scripts run, always via an argv list.
- Path traversal, symlink escape, and extension spoofing are rejected and unit-tested.
- Secrets are redacted from logs/manifests. See `docs/security.md`.
