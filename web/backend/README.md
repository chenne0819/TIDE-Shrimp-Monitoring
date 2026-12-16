# FastAPI and the video worker

See the [operations guide](../docs/operations.md) for the read-only queue probe, opt-in timing events, CPU stack checks and pipeline benchmarks.

Run these commands from **`web/backend/`**, using `web/.venv`. Tracking uses Python 3.14 in the repository-root `.venv`. The worker derives a per-job TOML from `tracking/general_track/config.toml`, enables water and biometric monitoring, and invokes the analyzer with `--config`. Compatible OBB/CNN weights must be supplied separately.

Install `requirements-lock.txt` for the API and worker. Use `requirements-dev-lock.txt` for tests and smoke scripts. Install `requirements-ai-codex-lock.txt` when using the Codex provider. The development and Codex files each include the runtime and can be installed together. The runtime lock includes HTTPX because the OpenAI SDK also depends on it.

```powershell
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
..\.venv\Scripts\python.exe -m app.worker
# Process one job for integration testing
..\.venv\Scripts\python.exe -m app.worker --once
..\.venv\Scripts\python.exe -m pytest tests -q
```

On macOS/Linux use `../.venv/bin/python`. Interactive API docs are at `http://127.0.0.1:8000/docs`. API and worker startup both upgrade the configured database to the Alembic head.

## PostgreSQL integration tests

The regular suite uses temporary SQLite databases. To exercise migrations, concurrent claims, stale ownership, retries and real FFmpeg, set `TIDE_TEST_POSTGRES_URL` to a dedicated PostgreSQL test database. The account needs permission to create schemas. For example, with a local test database named `tide_test` and credentials configured for libpq, run the following commands from `web/backend`.

```powershell
$env:TIDE_TEST_POSTGRES_URL = "postgresql+psycopg://tide_test@127.0.0.1:5432/tide_test"
..\.venv\Scripts\python.exe -m pytest -q tests/integration
```

Each test creates a random schema and drops it at teardown. The integration suite skips when the variable is absent and never falls back to `DATABASE_URL`. Run `python -m pytest -q` with the variable set to run both suites. The analyzer fixture writes deterministic exports from a one-second synthetic clip. It does not load model weights. See the [code and test guide](../docs/architecture.md).

## Schema migrations

Run these commands from `web/backend/` with the backend environment active. Alembic uses the same `DATABASE_URL` setting as the application.

```sh
python -m alembic current
python -m alembic history
python -m alembic upgrade head
python -m alembic downgrade 0001
python -m alembic upgrade head
```

Revision `0001` records the original core and assistant tables. On a legacy database, existing tables and rows are kept, missing baseline tables are created, and Alembic stamps the baseline automatically. Revision `0002` checks existing values before adding the job and track constraints. If it reports an invalid value, correct that column in the affected records and rerun the upgrade. Revision `0003` adds users and hashed sessions. Downgrading through `0003` drops both account tables. Downgrading to `0001` also removes the job and track checks and preserves the observation records.

## Configuration

The application loads `web/.env` regardless of working directory. `DATABASE_URL` is required, using `postgresql+psycopg://...`; missing configuration fails explicitly. URL-encode reserved characters such as `@` in its password.

Relative settings such as `STORAGE_ROOT=storage` and `ANALYZER_ROOT=../tracking` resolve from **`web/`**. With an empty `ANALYZER_PYTHON`, the worker looks for a `.venv` in the analyzer's parent directory (the repository root in this layout), then under `ANALYZER_ROOT`, and falls back to its own interpreter. To override this search, set `ANALYZER_PYTHON` to the desired executable.

`CORS_ORIGINS` is a comma-separated list of complete frontend origins. `TRUSTED_HOSTS` contains API hostnames without scheme/port, defaulting to `localhost,127.0.0.1`. `MAX_UPLOAD_BYTES` defaults to 2 GiB and is enforced during parsing, with an additional bounded form-data allowance for the total body. Defaults: `ANALYZER_TIMEOUT_SECONDS=86400`, `WORKER_LEASE_SECONDS=180` (minimum 30), `WORKER_POLL_SECONDS=3`. API and worker must share access to storage and the analyzer environment.

## Optional shared-workspace login

Login defaults to off. To enable it, set `TIDE_AUTH_ENABLED=true` in the backend environment, create a user, and restart the API. Run the following commands from this directory. The first two prompt for the password twice.

```sh
python -m app.manage create-user observer
python -m app.manage set-password observer
python -m app.manage list-users
python -m app.manage disable-user observer
```

All active users share the recordings and assistant history. Password changes and disabling an account revoke its sessions. Login uses salted scrypt hashes. The database stores only SHA-256 hashes of session tokens. Login throttling is per username and client address in each API process. Authenticated requests renew the HttpOnly, SameSite=Lax cookie and its database expiry. Set `TIDE_AUTH_SESSION_HOURS` to change the 12-hour inactivity limit. Use `TIDE_AUTH_COOKIE_SECURE=true` when serving HTTPS. The worker and inbox operate independently of browser sessions.

## Upload and results

Every POST, including retry, needs `X-Tide-CSRF`. Obtain `csrf_token` from `GET /api/session`; the frontend does this automatically. Do not cache the token across API restarts. CLI requests without Origin still require it; supplied Origins must be allowed. By default each process generates a random token at startup. To share a token across API processes, set the same high-entropy server-side `TIDE_CSRF_SECRET` in their environments. Rotating the secret rotates the token. When login is enabled, retain the session cookie from login for subsequent requests. Login and logout also require the CSRF header.

Example from a directory containing your own `sample.mp4`:

```powershell
$TideSession = Invoke-RestMethod http://127.0.0.1:8000/api/session
curl.exe -H "X-Tide-CSRF: $($TideSession.csrf_token)" -F "file=@sample.mp4" -F "pond=A-01" -F "recorded_at=2026-09-20" -F "mode=general" -F "water_policy=report" http://127.0.0.1:8000/api/jobs
```

No private sample footage/still is distributed. Python clients can GET the session, then pass `headers={"X-Tide-CSRF": token}` on POST. In Swagger, call session first and paste the token into Authorize.

Modes are `general` and the compatibility alias `head_tail`. General mode runs head/tail OBB tracking, classifier-based sex classification and measurements through `general_track.run_track`. The legacy `head_tail` mode invokes the same entry for compatibility. Omit `max_frames` for the full video; `max_frames=8` is a test limit. `recorded_at` accepts a Taipei date or timezone-qualified ISO datetime. `water_policy=report` records classification and continues; `stop` produces `stopped` when the first frame is turbid.

The API returns 202 with a job ID; the worker claims it separately. Read `GET /api/jobs/{id}` or `GET /api/overview?start_date=2026-09-20&end_date=2026-09-20&pond=A-01`. Date bounds include the full Taipei day. Empty averages are `null`, never fabricated values.

Dashboard measurements use each video's per-ID aggregate, preventing IDs seen in more frames from receiving extra weight. IDs do not link individuals across recordings. Prediction mode retains the analyzer's paired IDs. Width is an OBB proxy; inherited camera/regression calibration still requires validation. AI inferential methods additionally offer/require video means as documented in [statistical methods](../docs/statistical-methods.md).

The worker enables `smooth_video = true` for every job. Result-video sex labels/colors use EMA and one-second switch confirmation on the video's timeline, without opening a desktop preview. Raw CSV predictions, measurements and final per-ID majority voting remain unchanged. Existing completed videos require a new analysis to receive smoothed overlays.

The worker transcodes source/result videos to H.264/yuv420p MP4 and creates JPEG thumbnails. Playback URLs appear only when ready. Video endpoints support one HTTP Range and HEAD. Allowlisted CSV/JSON exports are downloadable; execution logs are not public. Transcoding removes audio.

## Inbox delivery

Default inbox: `web/storage/inbox`. An explicit relative `--inbox storage/inbox` also resolves from `web/`.

1. Finish writing `storage/inbox/example.mp4`.
2. Optionally add `example.json`.
3. Only after writing is complete, create empty `example.mp4.ready`.

```json
{"pond":"A-01","recorded_at":"2026-09-20","mode":"general","water_policy":"report","max_frames":8}
```

Omit `max_frames` for full-video analysis or supply a JSON integer between 1 and 2,147,483,647. The API and inbox share `MAX_UPLOAD_BYTES` and validate the same job fields. Legacy numeric pond IDs are converted to strings. The source remains in place and the marker becomes `example.mp4.ingested`. A unique ingestion key uses source path, size and modification time to prevent re-queuing after restart. Finish writing the file before adding `.ready`. Errors produce `.error.txt`. After correction, a successful scan clears that error file.

## State and recovery

PostgreSQL `FOR UPDATE SKIP LOCKED` lets workers claim different jobs. The claim transaction commits before starting inference. Leases and worker heartbeats update approximately every five seconds. Progress describes transcoding/inference/import stages, not exact per-frame completion.

After a worker exits and its lease expires, another worker marks the stale job failed; it does **not** rerun inference automatically. `POST /api/jobs/{id}/retry` re-queues failed or stopped jobs in a supported mode. Retired modes return HTTP 409 and require a new upload. Each attempt has a separate output directory; an old process that lost its lease cannot publish results. Retry retains `water_policy`, so `stop` may stop again. Logs stay under `web/storage/jobs/{id}/attempt-*/`.

For exposure beyond a trusted LAN, enable login and deploy HTTPS and a reverse proxy with request limits. Plan record permissions, quotas, retention and backups for a shared installation. Extensions and size are validated first; worker decoding rejects invalid video content with a failed state rather than fabricated success.

## Frontend API types

Run `python scripts/export_openapi.py openapi.json` here to export the contract offline. From `web/frontend/`, run `npm run gen:api-types` to refresh `src/lib/api-schema.ts` after a schema change. `npm run check:api-types` compares it with a fresh export. Both commands use the backend Python in `web/.venv`, then `python` on PATH. Set `TIDE_BACKEND_PYTHON` to select a different interpreter with the backend dependencies installed.
