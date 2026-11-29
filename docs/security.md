# Security

## Network exposure
- Runner publishes only on `127.0.0.1:8000` (host loopback) + the private `n8n-net`.
- Not reachable from the internet.

## Authentication
- Shared secret `RUNNER_TOKEN`, sent as `X-Runner-Token` header (or `?token=` for browser GET).
- Compared with `hmac.compare_digest` (constant time). Empty configured token denies all.
- Guards all mutating + job-data endpoints. Read-only asset endpoints (`/preview`, `/model.glb`,
  `/viewer`) are open on loopback for browser rendering.

## No arbitrary execution
- Only the allowlisted profile `roblox_static_prop` is accepted.
- Blender is invoked with a fixed script + **argv list** (`subprocess.run([...])`), never a shell
  string. User filenames are arguments, never interpolated into a command.

## Filesystem safety
- Extension allowlist: `.fbx .glb .gltf .obj`.
- `resolve_within()` rejects absolute paths, `..` traversal, and symlink escape (real path must
  stay under `DATA_ROOT`). Unit-tested in `tests/test_path_security.py`.
- Job dirs are UUIDs. Source files are copied read-only; originals are never modified.
- Upload size cap (`MAX_UPLOAD_MB`), job timeout (`JOB_TIMEOUT_SEC`), concurrency cap
  (`MAX_CONCURRENT_JOBS`) via semaphore.

## Secret handling
- Roblox API key lives in the n8n credential store / env — never in code, workflow JSON, logs, or
  manifests.
- `security.redact()` scrubs `authorization/api_key/bearer/cookie/token/secret` values and AWS keys
  from any Blender stderr before it is stored.

## Failure behavior
- Failed jobs keep the original source (never deleted).
- Errors report stage + exit code + redacted stderr tail + job id — never a bare "conversion failed".
- Forbidden-license jobs are quarantined and cannot be published.
