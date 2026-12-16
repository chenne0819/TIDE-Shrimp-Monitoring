# TIDE code and test guide

A recording crosses two Python environments. The API and queue worker use Python 3.12. The worker launches the Python 3.14 analyzer as a child process. They exchange a per-attempt TOML, media and analysis exports. The tracking package can run on its own.

## Follow a recording

```mermaid
flowchart LR
    browser[Browser] --> api[FastAPI]
    api --> intake[Job intake]
    inbox[Inbox scanner] --> intake
    intake --> queue[(PostgreSQL)]
    queue -->|claim| worker[Video worker]
    worker -->|TOML| tracking[Tracking process]
    tracking -->|CSV and JSON| reader[Result validation]
    reader -->|publish| queue
    worker -->|FFmpeg| media[(Shared storage)]
    api -->|range requests and downloads| media
    api -->|queries| queue
```

Backend paths below are relative to [backend/app](../backend/app/).

| Change | Where to start | Behavior to preserve |
| --- | --- | --- |
| Accept a recording | [uploads.py](../backend/app/uploads.py), [jobs/inbox.py](../backend/app/jobs/inbox.py), [jobs/intake.py](../backend/app/jobs/intake.py) | HTTP bounds the incoming multipart stream. The inbox handles ready markers and deduplication. Both use the same fields, date parser, size limit and storage transaction. |
| Claim, retry or finish a job | [jobs/lifecycle.py](../backend/app/jobs/lifecycle.py) | Commit the claim before running external commands. A worker must still own the attempt to publish media and results. A stale job can be retried explicitly. |
| Change an analysis step | [jobs/pipeline.py](../backend/app/jobs/pipeline.py), [jobs/media.py](../backend/app/jobs/media.py) | The pipeline logs elapsed time per stage. Process supervision covers heartbeat, timeout and cleanup. Keep the [worker CLI](../backend/app/worker.py) stable. |
| Change analyzer output | [tracking writer](../../tracking/general_track/modules/output.py), [results.py](../backend/app/results.py) | Update both ends and the [writer-to-reader tests](../../tracking/tests/test_general_monitoring.py). Read historical files during upgrades. |
| Change measurements | [measurements.py](../backend/app/measurements.py), [services/measurements.py](../backend/app/services/measurements.py) | Evaluate each dimension independently in Python and SQL. Keep the Python reader usable from the tracking environment. |
| Serve media or reports | [services/media.py](../backend/app/services/media.py), [services/jobs.py](../backend/app/services/jobs.py), [services/overview.py](../backend/app/services/overview.py) | Support range requests and allowlisted downloads. Recording detail, lists, dashboard and assistant must agree on valid samples. |

### Export rules

A monitored tracking run writes `schema_version: 1` and `summary_rows` in `monitoring.json`. The CSV needs a header even for zero tracks. The reader checks track IDs, observations, labels, the declared row count and the measurement columns when biometrics are enabled. A stopped run has zero tracks. An unexpected status, including `no_frames`, fails the attempt. An older unversioned export may have the historical column names or an empty file.

For example, two tracks with lengths of 80 and 0 mm contribute two IDs and one valid length. The mean length is 80 mm. Independent valid widths and weights still count. Existing rows stay intact. Read paths correct old aggregates for invalid samples without rewriting the database. The raw CSV remains available.

## Assistant and frontend

[AssistantService](../backend/app/assistant/service.py) owns task capacity, timeout and cancellation. [RunStore](../backend/app/assistant/runs.py) loads context and commits activity, messages and results together. [Planning](../backend/app/assistant/planning.py) resolves follow-ups and validates plans. [Analytics](../backend/app/assistant/analytics.py) and [statistics](../backend/app/assistant/statistics.py) compute results. [Facts](../backend/app/assistant/facts.py) and [prompts](../backend/app/assistant/prompts.py) bound the evidence sent to the provider. Run a single API process while assistant task ownership is local to that process.

[Response models](../backend/app/assistant/responses.py) feed OpenAPI and the [generated TypeScript](../frontend/src/lib/api-schema.ts). After an API change, run `npm run gen:api-types` and `npm run check:api-types` in `web/frontend`. Verify a saved conversation as well as a new response.

Routes in [src/app](../frontend/src/app/) compose [features](../frontend/src/features/). Each feature owns its page-specific components and state. Keep reusable components in `src/components` and shared functions in `src/lib`. ESLint checks dependency direction. The global CSS entry preserves the existing cascade, and the assistant route loads its own stylesheet.

## Choose a test

| Scope | Run from | Command |
| --- | --- | --- |
| Backend without PostgreSQL | `web/backend` | `python -m pytest -q --ignore=tests/integration` |
| Real locks, migrations, FFmpeg and downloads | `web/backend` | Set [the test URL](../backend/README.md#postgresql-integration-tests) and run `python -m pytest -q tests/integration` |
| Tracking and export compatibility | `tracking` | `python -m pytest -q` |
| Frontend and API types | `web/frontend` | `npm test`, `npm run typecheck`, `npm run lint`, `npm run check:api-types` |
| Local and login-enabled Chromium | `web/frontend` | `npm run test:e2e` after [browser setup](../README.md) |
| CPU containers | Repository root | `python web/scripts/test_compose.py` runs the [isolated deployment check](operations.md#verify-an-isolated-cpu-deployment). |
| Queue and media timings | `web/backend` | [Inspect live queue health](operations.md#inspect-the-queue) or [run the synthetic benchmark](operations.md#compare-pipeline-performance). |

The integration and browser suites use [a synthetic clip](../backend/tests/media_fixture.py) and [a deterministic analyzer](../backend/tests/analysis_stub.py). Model inference and accuracy require separate verification with compatible weights. See the [real-video smoke test](../scripts/smoke-test.py).
