# n8n Setup

Three workflows are deployed to the running n8n (v2.65.1) via MCP. All are **inactive** by default.

| Workflow | ID | Purpose |
|----------|-----|---------|
| Roblox Asset — A: Convert & Review | `K5X1B9HKnO3wpNvK` | Form → create job → poll → review-ready |
| Roblox Asset — B: Approve / Reject | `IAIIHBLMbIQ659UK` | Form → approve or reject |
| Roblox Asset — C: Upload (MOCK) | `DcBIUkc2v8A3qqyt` | Form → recompute publish gate → **mock** upload |

## Credential

An HTTP Header Auth credential **"Roblox Runner Token"** (`ep5dmuKzR24FHCAT`) holds
`X-Runner-Token: <RUNNER_TOKEN>`. Every runner HTTP node uses it. The secret lives in n8n's
encrypted store — never in the workflow JSON. If you rotate `RUNNER_TOKEN` in `.env`, update this
credential too.

## Networking

n8n and the runner share the external `n8n-net` bridge, so nodes call
`http://roblox-asset-runner:8000` by DNS. Verified reachable from the n8n container. No
`host.docker.internal` needed. n8n's own container, DB, and bind mounts are untouched.

## Usage flow

1. Drop the source file into `shared-data/inbox/` (e.g. `chair.glb`).
2. Activate **Workflow A**, open its Form URL, enter the filename + metadata → submit.
   - Runner converts; the workflow polls until `awaiting_review`.
   - Output includes `viewer_url` → open `http://127.0.0.1:8000/v1/jobs/<id>/viewer`
     to inspect the GLB in 3D against the Roblox spec checklist.
3. Activate **Workflow B**, open its Form, paste the `job_id`, choose approve/reject.
4. Activate **Workflow C**, paste the `job_id` → it recomputes `publish_allowed` and returns a
   **mock** upload result. Real Open Cloud upload is the disabled `Faz 4` node, enabled only once a
   Roblox API key is provided.

## Exported JSON

Re-import copies live in `n8n/workflows/` (see repo). The authoritative versions are the ones in
the running n8n instance.

## Publish gate (enforced in Workflow C, recomputed server-side)

```
publish_allowed = (blocking_errors == 0) AND (license_status == "verified") AND (user_approved)
```

Verified live: a `license=missing` asset stays `publish_allowed=false` even after approval.
