# TIDE web application

TIDE is a shrimp-video analysis and data workspace. Next.js serves the landing page, uploads, daily trends, measurement distributions, video playback, and AI analysis. FastAPI accepts videos, PostgreSQL stores jobs, measurements and conversations, and a separate worker invokes the analyzer.

This monorepo keeps the application and analyzer separate:

```text
TIDE-Shrimp-Monitoring/
  .venv/                # Python 3.14 tracking environment; excluded from Git
  tracking/             # Python analyzer and included monitoring models
  web/                  # This application
    frontend/           # Next.js, TypeScript, Motion, Recharts
    backend/            # FastAPI, SQLAlchemy, worker
    agent/skills/       # Project-local analysis and chart-selection instructions
    storage/            # Local videos, outputs, inbox; excluded from Git
    scripts/            # Optional local startup tools
    docs/               # API, AI analysis, statistics and visual asset guides
    compose.yaml        # PostgreSQL and the optional full application profile
```

The web architecture delegates inference to the analyzer under `tracking/`. The worker creates a job-specific TOML from `tracking/general_track/config.toml` and calls the analyzer with `--config`. Each job enables both water and biometric monitoring and saves results with desktop preview disabled. Result videos automatically use EMA-smoothed sex labels and colors, calculated on video time, plus the smoothed male probability (`Pm`). The [threshold experiment](../tracking/docs/ema-threshold-results.md) replayed recorded wall-clock processing times. Its tuning results need separate validation on the video timeline. CSV and final per-ID majority voting retain the raw predictions, so a displayed label can differ from the final table. Existing completed videos are unchanged; submit a new analysis to generate a smoothed result. Standalone tracking supports the included four regressors and water checkpoint; OBB/CNN weights must be supplied separately as described in the [tracking setup](../tracking/README.md).

## Using the application

- Landing page: `http://localhost:3000`
- Real workspace: `http://localhost:3000/dashboard`
- Explicit synthetic-data preview: `http://localhost:3000/dashboard?demo=1`
- AI analysis: `http://localhost:3000/assistant`
- API documentation: `http://127.0.0.1:8000/docs`

The real workspace only displays API results. Connection failures produce an error, never substituted demo numbers. Dashboard/recording demos do not create measurement records, and uploading requires real mode. AI demos do not create video jobs, but their conversations and boards are persisted separately and still consume the configured model's quota. **Published demos contain synthetic statistics; private sample footage and stills are not bundled.** Landing images are generated illustrations, not measurements.

1. Upload a video with its pond, capture time and analysis mode.
2. The API saves the file and queues a durable job; a separate worker runs inference.
3. Review the annotated H.264 video, per-ID length/width/weight and sex labels, and CSV exports.
4. Filter by capture date in Asia/Taipei and pond. Switch the dashboard's trend/distribution metric.
5. Ask natural-language questions in AI analysis. The center initially shows an empty-state icon; a confirmed visual analysis shows progress and then its results. Explanations and text-only follow-ups retain the current board. The full-height chat supports draggable/keyboard resizing, history, example questions, expandable execution records and factual completion summaries.

Enable AI in `web/.env`. The `codex` provider can use an existing local ChatGPT/Codex login for testing; `openai` uses the official SDK and a separate API key. See [AI analysis](docs/ai-analysis.md) for configuration, skills and the ten chart templates. `/assistant?demo=1` uses 60 days of labeled synthetic measurements.

Supported statistics include minimum/maximum, mean, median, sample SD, quartiles, Pearson/Spearman correlation, Welch t and Welch one-way ANOVA. Each request supports up to eight charts and six statistical requests. Inferential comparisons use video means, not individual IDs from the same recording as independent replicates. See [statistical methods](docs/statistical-methods.md).

Estimated width is available in the overview KPI, width trend/distribution tabs and recording details. It is the regressed OBB short-edge proxy, not a direct anatomical width measurement.

Videos may also arrive through the API or inbox; see the [API contract](docs/api-contract.md) and [backend guide](backend/README.md).

## Interface tour

These are screenshots of the running application. The dashboard and AI examples use synthetic measurements; no private recordings, account details or production conversations are shown. The interface is in Traditional Chinese. Click an image to view it at full size.

### Landing page

A scroll-driven underwater scene introduces video tracking, body-size estimates and water appearance classification. The image below captures one frame of the animation.

[![TIDE landing page with navigation, upload action and animated underwater scene](docs/screenshots/landing.jpg)](docs/screenshots/landing.jpg)

### Dashboard

Filter by capture date and pond, then review tracked IDs, estimated length, width and weight, daily trends and clear/turbid video counts. The example below is scrolled to the measurements and trend chart.

[![Demo dashboard showing five measurement cards, a daily trend and water appearance counts](docs/screenshots/dashboard.jpg)](docs/screenshots/dashboard.jpg)

### Upload and capture settings

Choose a video and record its pond, capture date and time. Select the tracking mode and whether analysis should continue when the first frame is classified as turbid. This form is shown before selecting a file.

[![Video upload area beside pond, capture time, analysis mode and turbid-water handling settings](docs/screenshots/upload.jpg)](docs/screenshots/upload.jpg)

### AI analysis

Ask for a comparison in natural language. Results appear beside the conversation, with execution steps, chart/table views and CSV export. This example used the configured AI model with synthetic measurements to create a monthly length comparison and a daily weight trend; the visible chart is the length comparison.

[![AI workspace with a monthly length comparison chart, the user's question and completed execution steps](docs/screenshots/assistant.jpg)](docs/screenshots/assistant.jpg)

See [AI analysis](docs/ai-analysis.md) for model configuration, chart templates and supported statistics.

## First-time setup

Requirements: Node.js 22+, a Python environment for the backend, PostgreSQL installed locally or through Docker, and a working `tracking/` installation. Tracking requires Python 3.14 in the repository-root `.venv`; the backend keeps its separate `web/.venv`. The website does not download or train weights. The worker requires the configured inference Python and compatible model assets.

Run from **`web/`**:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-lock.txt
Copy-Item .env.example .env
cd frontend
npm.cmd ci
cd ..
```

On macOS/Linux, use `.venv/bin/python`, `npm ci` and `cp .env.example .env`. Historical validation was on Windows; install an appropriate analyzer environment on other platforms. Recreate virtual environments on each machine.

`backend/requirements.txt` defines the runtime dependencies. Use `requirements-lock.txt` for the tested runtime, `requirements-dev-lock.txt` for tests and smoke scripts, and `requirements-ai-codex-lock.txt` for the optional local Codex provider. The development and Codex files each include the runtime. The corresponding range files are `requirements-dev.txt` and `requirements-ai-codex.txt`. The frontend uses `package-lock.json`.

### Database: choose one approach

**Docker Compose:** set `POSTGRES_PASSWORD` in `web/.env`, and use the same password in `DATABASE_URL`. The default exposed port is 55432.

`POSTGRES_PASSWORD` contains the raw password; URL-encode reserved characters in the password portion of `DATABASE_URL`. For example, the illustrative password `example@pass` becomes `example%40pass` in the URL but remains unchanged in `POSTGRES_PASSWORD`. Do not use that example password. Python's `urllib.parse.quote(password, safe="")` can encode locally; do not submit real passwords to online encoders. `DATABASE_URL` is required: the API/worker fail explicitly rather than connecting to a fallback database.

```powershell
docker compose up -d db
```

**Existing Windows PostgreSQL installation:** the optional helper creates a dedicated cluster under `web/.local/postgres`, generates credentials and updates `web/.env`; it does not modify an existing PostgreSQL database.

```powershell
.\scripts\local-db.ps1 -Action start
```

Use `-PgBin 'path to PostgreSQL bin'` if discovery fails; `-Action status` checks it and `-Action stop` stops this project's cluster. Do not run two databases on port 55432. Deleting `.local/postgres` or the Docker volume destroys the stored records.

The helper verifies startup, connectivity and database creation before atomically updating `.env`; failures preserve the old configuration. Stop this cluster before changing its port so an old running port cannot be mistaken for readiness on the new one.

### Analyzer location

Relative paths in `web/.env` resolve from `web/`. With `ANALYZER_ROOT=../tracking` and an empty `ANALYZER_PYTHON`, the worker looks for Python in the repository-root `.venv`, then in `tracking/.venv`, and falls back to its own interpreter. Set `ANALYZER_PYTHON` to select a specific interpreter.

The API runs in the backend environment. The worker launches the selected analyzer interpreter with `-m general_track.run_track --config <job.toml>`.

## Start three processes

From `web/`, open separate terminals:

```powershell
# API
.\scripts\start-local.ps1 api
# Analysis worker
.\scripts\start-local.ps1 worker
# Next.js
.\scripts\start-local.ps1 web
```

PowerShell scripts are optional launchers. The implementation is Python and Next.js; direct equivalents are:

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# Another terminal in web/backend/
..\.venv\Scripts\python.exe -m app.worker
# A third terminal in web/frontend/
npm.cmd run dev
```

For a production build, run `npm.cmd run build` then `npm.cmd start` in `web/frontend/`. An API without a worker leaves video jobs queued. PostgreSQL preserves records across restarts. API and worker startup apply the versioned Alembic migrations.

`NEXT_PUBLIC_API_URL` in `web/frontend/.env.local` defaults to `http://localhost:8000`. Include the actual frontend origin in backend `CORS_ORIGINS`. Next.js embeds `NEXT_PUBLIC_*` values at build time, so rebuild after changing them.

### Local request protection and uploads

`TRUSTED_HOSTS` is a list of API hostnames without scheme/port (default `localhost,127.0.0.1`); `CORS_ORIGINS` contains full frontend origins including scheme/port.

The frontend obtains an in-memory CSRF token from `GET /api/session` and sends `X-Tide-CSRF` on mutations. The server validates Host, Origin and token before reading the body. By default tokens rotate on API restart. Processes configured with the same server-side `TIDE_CSRF_SECRET` derive the same token. CLI clients should obtain a fresh token before POST. See the [backend guide](backend/README.md). Do not put this token in `.env` or public frontend variables.

`MAX_UPLOAD_BYTES` defaults to 2 GiB. File size is limited during multipart parsing, with a separate total-body allowance for bounded form data. Extra/duplicate fields and multiple files are rejected. Parsing failures and oversized requests clean up temporary files and create no job. The worker verifies whether the video is decodable.

Recording lists refresh for jobs submitted through the inbox or other windows. After transfer completes, the upload page waits for server commitment and no longer offers transport cancellation. If the outcome is unknown after a disconnect, inspect the recording list before resubmitting. Aborting a browser transfer does not cancel an already-created analysis.

### Optional LAN login

Local installations default to `TIDE_AUTH_ENABLED=false`. For a shared LAN workspace, set it to `true` in `web/.env`, create an account with `python -m app.manage create-user observer` from `web/backend/`, and restart the API. Set `TRUSTED_HOSTS`, `CORS_ORIGINS`, the listener addresses and the frontend's build-time `NEXT_PUBLIC_API_URL` for the LAN hostname. Use the same hostname and scheme for both ports so browsers can send the media cookie. All signed-in users share the workspace. Synthetic demo pages remain accessible to visitors.

Use `set-password`, `disable-user` or `list-users` through the same CLI. `TIDE_AUTH_SESSION_HOURS` controls the sliding session lifetime (default 12 hours). Set `TIDE_AUTH_COOKIE_SECURE=true` for HTTPS. Beyond a trusted LAN, HTTPS and a reverse proxy with request limits are required. Plan for record permissions, quotas, retention and backups. [Backend account management](backend/README.md#optional-shared-workspace-login)

When login is enabled, visitors can open `/assistant?demo=1` to see a synthetic chart. Signing in enables saved demo conversations and model-backed questions.

## Meaning of the results

- Modes: head/tail OBB tracking with a CNN/sex classifier (`general`). The previous `head_tail` mode remains supported for stored jobs and API clients.
- Water classification describes only the first frame as clear/turbid. `report` records it and continues; `stop` stops on turbidity.
- Length and weight use inherited regression models; width estimates OBB width. New cameras are not calibrated automatically.
- Counts are per-video tracked IDs, not a pond-wide deduplicated population.
- Distributions use each video's per-ID aggregate, not every frame as a new individual.
- A test frame limit shortens processing; leave it empty to analyze the entire video. CPU time depends on video and model.

## Changing videos, cameras or regression models

**The default remains the old reference size `800 × 450`, `2.5 px/mm` and inherited regression models. New-camera accuracy has not been validated.** The implementation is in `tracking/shrimp_monitoring/biometrics.py`; active execution settings are in `tracking/general_track/config.toml`. The web worker inherits calibration and model settings from that template; there is no per-camera calibration form or scale environment variable.

```text
s = min(reference_width / original_width, reference_height / original_height)
reference_length_px = original_OBB_long_edge_px × s
reference_width_px  = original_OBB_short_edge_px × s
estimated_length_mm = length_regressor(reference_length_px / pixels_per_mm)
estimated_width_mm  = width_regressor(reference_width_px / pixels_per_mm)
estimated_weight_g  = weight_regressor(estimated_length_mm)  # default length mode
```

### 1. Measure the new capture scale

A different camera, lens, distance, crop or animal depth requires calibration. Place a known-length ruler/target in the animal's plane under the same capture conditions and measure its pixel span. Using the source resolution as the reference canvas makes `s=1` for that resolution. Otherwise, multiply the target's pixel span by the same `s` before computing `pixels_per_mm = reference_pixels / known_mm`. Resolution alone does not establish physical scale.

**Illustrative values only:** on a `990 × 1398` reference canvas, a 20 mm target spanning 100 px gives `pixels_per_mm=5.0`. These are not measured local calibration values. The old regressors still apply after scaling; validate against measured shrimp dimensions/weights and retrain if necessary. OBB short-edge width and the old segmentation width definition require separate validation.

### 2. Direct analyzer invocation

Run from **`tracking/`**. Copy the configuration so its relative model paths keep the same base directory:

```powershell
Copy-Item general_track/config.toml general_track/calibration.toml
```

Edit the corresponding existing keys in `general_track/calibration.toml` (these are illustrative scale values, not supplied calibration):

```toml
video = "../video/new-video.mp4"
output_root = "exports/new-calibration"
biometrics = true
measurement_reference_size = [990, 1398]
pixels_per_mm = 5.0
weight_mode = "length"
preview_only = false
max_frames = 8
```

Then run:

```powershell
..\.venv\Scripts\python.exe -m general_track.run_track --config general_track/calibration.toml
```

The entry accepts only `--config` and `--help`. Editing this standalone config does not configure future web jobs.

### 3. Web or inbox jobs

Edit the model and calibration fields in `tracking/general_track/config.toml`. The worker reads that template when a job starts, so subsequent jobs use the updated values without changing the shared file. It resolves relative asset paths against the template directory and writes the uploaded input, job output, frame limit and selected water policy into a private per-attempt `analyzer.toml`. Water classification, biometrics and `smooth_video` are enabled; preview, preview-only, debug panels and crop saving are disabled. A template frame limit is replaced by the job limit, or removed when the full video was requested. Multiple camera calibrations still require an explicit per-job configuration design.

### 4. Replacement regression weights

Place new files under `tracking/model/biometrics-new/`, retaining these names and contracts. The loader checks all four files even in `length` mode.

| File | Input → output |
| --- | --- |
| `final_linear_model_length.pkl` | Converted length mm → calibrated length mm |
| `final_linear_model_width.pkl` | Converted OBB width mm → calibrated width mm |
| `polynomial_regression_model_degree3.pkl` | Calibrated length mm → weight g |
| `multi_feature_model.pkl` | [calibrated length mm, calibrated width mm] → weight g |

Files must load with `joblib.load`, expose `.predict()`, and have the expected `n_features_in_` (1 for the first three, 2 for the last). A different format requires loader changes, not an extension rename.

For a TOML kept under `tracking/general_track/`, set `biometrics_model_dir = "../model/biometrics-new"`. Water-model replacement uses `water_model = "../model/water/replacement.pth"`. Paths resolve from the TOML directory; model formats must remain compatible. For web jobs, edit these fields in the shared `tracking/general_track/config.toml` template.

Validate a short standalone run and inspect `monitoring.json` fields `reference_size`, `pixels_per_mm` and `weight_mode`. For new web and inbox jobs, `metadata.analysis_settings` in the job detail records the calibration used for that run. Reanalyze earlier videos to apply a new calibration, and compare measurements from matching capture conditions.

## Capture dates

| Entry point | Date source |
| --- | --- |
| Web upload | Form defaults to the local time when opened; edit to the video's actual capture time. Submitted with timezone as ISO time |
| API | `recorded_at`; date-only means Taipei midnight, or supply timezone-qualified ISO time such as `2026-09-17T09:30:00+08:00` |
| Inbox | Same-stem JSON `recorded_at`, with the same format |
| API/inbox without `recorded_at` | Server receipt/job-creation time, not extracted capture time |
| Real dashboard default filter | Today in Taipei and the preceding six days; other records remain stored |
| Dashboard/recording `?demo=1` | Synthetic values dated `2026-09-14`–`2026-09-20`; no PostgreSQL measurement jobs or private bundled media |
| AI `/assistant?demo=1` | 60 synthetic days anchored to `2026-09-20`; model calls and separately saved conversations/boards |

The application does not infer capture time from embedded video metadata, filenames or file modification time. `recorded_at` drives daily statistics; `created_at` separately records server creation time. UI/filter dates use Asia/Taipei. Keep test databases separate from farm records and supply the correct capture time.

## Docker deployment

Run Compose from `web/`. Set a private `POSTGRES_PASSWORD` in `.env`. The existing `docker compose up -d db` command starts PostgreSQL alone. The `app` profile adds the API, worker and production Next.js server.

```sh
docker compose --profile app up -d --build
docker compose --profile app ps
docker compose --profile app logs worker
docker compose --profile app down
```

Open `http://localhost:3000`. At `http://localhost:8000/api/health`, a ready stack reports `database: connected` and `worker: online`. API startup applies Alembic migrations. PostgreSQL uses the existing `postgres_data` volume. The API and worker share a separate `storage` volume for uploads, results and the inbox. Ordinary `down` preserves them. Adding `-v` removes the project's named volumes and their data.

The worker mounts `tracking/model` read-only. Set `TIDE_MODEL_DIR` to use a different host directory with the same model layout. Supply the compatible weights before submitting inference jobs. The worker uses the API's Python 3.12 environment for queue management and a separate Python 3.14 environment with CPU PyTorch for analysis. On a host with NVIDIA container support, build and start the CUDA 12.6 variant with:

```sh
docker compose -f compose.yaml -f compose.gpu.yaml --profile app up -d --build
```

Published ports bind to loopback by default. For LAN use, configure `TIDE_BIND_ADDRESS`, optional `TIDE_WEB_PORT` and `TIDE_API_PORT`, `TRUSTED_HOSTS` and `CORS_ORIGINS`. Keep `127.0.0.1` in trusted hosts for the API health check. Set `NEXT_PUBLIC_API_URL` in the Compose environment to the API URL reachable **from the browser**, then rebuild the frontend. PostgreSQL remains bound to loopback. Containers connect internally to `db:5432` using the raw Compose password, including any reserved URL characters.

Enable LAN login with `TIDE_AUTH_ENABLED=true`, then run `docker compose --profile app exec api python -m app.manage create-user observer`. Use HTTPS, Secure cookies and a reverse proxy for deployment beyond a trusted LAN.

The API image includes the OpenAI provider. To use it, set `TIDE_AI_PROVIDER=openai`, `TIDE_AI_MODEL` and the server-side `OPENAI_API_KEY` in the Compose environment. The local Codex provider uses `backend/requirements-ai-codex-lock.txt` and a Codex login under the account running the API.

## Animation and checks

The landing page uses a layered, scroll-driven Canvas: the camera pans from surface to bed while a shrimp crosses right to left, blending three transparent poses. Scrolling backward reverses it; stopping freezes it. Copy fades early, with skip and reduced-motion support. This is generated-image animation, not footage or inference.

The four runtime WebP layers under `web/frontend/public/images/swim/` total 883,224 bytes. Static fallback and feature images are under `images/`. See the [scene implementation](docs/swimming-scene.md) and [asset provenance](docs/assets.md).

From `web/`:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest tests -q
cd ../frontend
npm.cmd test
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
```

For browser tests, install Chromium once with `npx playwright install chromium`, then run `npm run test:e2e` from `web/frontend/`. The runner starts Next.js and FastAPI on loopback ports and seeds separate temporary SQLite databases for the local and login-enabled flows. It uses `web/.venv` when available. Set `TIDE_BACKEND_PYTHON` to select another Python with the backend requirements installed. Both flows upload a synthetic clip, run the worker once with real FFmpeg and a test analyzer, and download the resulting CSV. The assistant tests simulate delayed responses and cover mobile and desktop layouts.

The [code and test guide](docs/architecture.md) maps features to their owners and test commands. The [PostgreSQL integration suite](backend/README.md#postgresql-integration-tests) uses an explicit test URL. The [operations guide](docs/operations.md) covers queue health, optional JSON timing events and reproducible CPU benchmarks. Pushes to `main`, version tags and manual CI runs also start an isolated CPU stack. Run `python scripts/test_compose.py` from `web/` to repeat that check locally.

The Windows database-helper tests run from `web/` with `pwsh -NoProfile -File scripts/tests/test-local-db.ps1`. They use temporary folders and fake PostgreSQL executables, not a real database.

With the API ready, no other worker and an empty queue, this optional smoke test creates a real analysis in a **test database**:

```powershell
.\.venv\Scripts\python.exe scripts/smoke-test.py --video path/to/your-sample.mp4 --max-frames 8
```

It uploads the supplied video and writes a validation-pond record. No sample video is bundled.

Do not commit `.env`, virtual environments, `.local`, `storage`, private videos/stills or unpublished model weights. Ignore rules exclude these, with explicit exceptions for the five published monitoring checkpoints; public deployment controls and backup/retention policies still need implementation.
