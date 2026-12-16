# Operating and verifying TIDE

## Inspect the queue

For a running deployment, `GET /api/health` checks API and database availability and reports whether a worker is online. The API can serve past recordings while a worker is offline. To check the queue separately, use one of the following commands with the deployment's own configuration.

```sh
# From web/backend with the backend Python environment active
python -m app.queue_status --max-wait 300

# From web with the Compose app profile running
docker compose --profile app exec -T worker python -m app.queue_status --max-wait 300
```

The command reads the configured database without applying migrations or changing leases. It writes one JSON object with the number of live workers, job counts by state, expired processing leases and the age in seconds of the oldest queued job. An empty queue has a null age. The age starts at the most recent enqueue or retry. Choose a wait threshold in seconds to suit the workload or omit it to disable the wait check.

| Exit | Meaning | Operator action |
| --- | --- | --- |
| 0 | A worker is online and no configured threshold was exceeded | Continue monitoring. Check historical failure counts separately. |
| 1 | `no_live_worker`, `expired_lease` or `queue_wait_exceeded` | Check worker logs, storage and available resources. Let a live worker process expired leases. Review a failed job before retrying it. |
| 2 | Invalid configuration, unavailable database or invalid command arguments | Check deployment settings, connectivity and schema migrations. Argument errors are reported on stderr. |

## Timing events

Set `TIDE_EVENT_LOG=true` and restart the API and worker to enable one JSON record per HTTP request and worker stage on stderr. The default is off. Existing framework, process and application logs remain separate and may contain local paths or request URLs. Restrict access to logs and redact them before sharing.

- `http.request` includes a UTC timestamp, route template, method, status, completion flag and elapsed milliseconds including streamed responses. An unknown path is recorded as `unmatched`. No request or response body, header or query value is copied to these events.
- `worker.stage` includes the job ID, attempt, stage, outcome and elapsed milliseconds. Compare `source`, `inference` and `import` on the same attempt. An interrupted stage can indicate a timeout, a lost lease or a processing error. Consult the private attempt log to determine the cause.

## Verify an isolated CPU deployment

From the repository root, with Docker Compose and Python 3.12 or newer available, run the same smoke test as CI.

```sh
python web/scripts/test_compose.py
```

It builds the CPU images, uses a fresh Compose project with loopback ports, an empty model directory and a random database password, and waits for the four services. It checks the homepage, API, database, worker heartbeat, queue report and a write from the API that the worker must read. It removes the temporary project, volumes and local image tags when finished. Docker may retain build cache. A forced process kill can leave resources under the printed `tide-check-...` project name. Inspect that exact project before cleanup.

The [CI workflow](../../.github/workflows/ci.yml) checks default, CPU and GPU Compose configurations on pull requests. A push to `main`, a version tag or a manual run also starts the CPU stack. This test needs no private recordings, inference weights or external AI account.

## Compare pipeline performance

From `web/backend`, install `requirements-dev-lock.txt` in the Python 3.12 environment. Start with a small repeatable workload and then change one input at a time.

```sh
python scripts/benchmark_pipeline.py --seconds 5 --fps 24 --size 640x360 --runs 3
python scripts/benchmark_pipeline.py --seconds 120 --fps 24 --size 640x360 --runs 3
```

The tool generates a solid-color MP4 and uploads it through the FastAPI test client. A real worker uses FFmpeg, a fixed-output analyzer and temporary SQLite storage. Each run verifies the imported frame count, tracking summary and byte-range playback. No uploaded media or benchmark database is retained.

The timed region starts after the claim and ends when the worker finishes. It excludes fixture generation, HTTP upload, queue wait and result readback. `frames_per_second` divides input frames by worker time. `sampled_peak_rss_mib` samples resident memory for the test process and its children about every 50 ms. Shared pages may be counted multiple times and shorter spikes may be missed. Compare medians on the same machine, OS, Python version and dependency set. These measurements cover orchestration, encoding and import. Use separate labeled video trials to measure model speed and accuracy.
