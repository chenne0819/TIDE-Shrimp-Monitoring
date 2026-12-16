"""Build and verify a fresh CPU stack with isolated storage and no model files."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import urlopen

WEB = Path(__file__).resolve().parents[1]


def isolated_environment(directory):
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("TIDE_", "COMPOSE_", "POSTGRES_", "WORKER_", "ANALYZER_"))
           and key not in {"DATABASE_URL", "OPENAI_API_KEY", "MAX_UPLOAD_BYTES", "TRUSTED_HOSTS"}}
    with ExitStack() as stack:
        for key in ("TIDE_API_PORT", "TIDE_WEB_PORT", "POSTGRES_PORT"):
            reserve = stack.enter_context(socket.socket())
            reserve.bind(("127.0.0.1", 0))
            env[key] = str(reserve.getsockname()[1])
    env.update(POSTGRES_PASSWORD=secrets.token_hex(24), TIDE_BIND_ADDRESS="127.0.0.1",
               NEXT_PUBLIC_API_URL="http://127.0.0.1:" + env["TIDE_API_PORT"],
               CORS_ORIGINS="http://127.0.0.1:" + env["TIDE_WEB_PORT"],
               TIDE_MODEL_DIR=directory.as_posix(), TIDE_EVENT_LOG="true")
    return env


def verify(env, compose):
    with urlopen(env["NEXT_PUBLIC_API_URL"] + "/api/health", timeout=10) as response:
        status = json.load(response)
    if status["database"] != "connected" or status["worker"] != "online":
        raise RuntimeError(f"Unexpected stack health: {status}")
    with urlopen(env["CORS_ORIGINS"] + "/", timeout=15) as response:
        if response.status != 200 or b"TIDE" not in response.read():
            raise RuntimeError("The production frontend did not serve the TIDE homepage")
    compose("exec", "-T", "worker", "python", "-m", "app.queue_status", "--max-wait", "30")
    probe = 'from app.config import Settings; path = Settings.from_env().storage_root / "volume-check"; '
    compose("exec", "-T", "api", "python", "-c", probe + 'path.write_text("api")')
    compose("exec", "-T", "worker", "python", "-c",
            probe + 'raise SystemExit(0 if path.read_text() == "api" else 1)')
    print("CPU stack passed: database, worker heartbeat, UI, queue and shared storage.", flush=True)


def main():
    # This ID and its volumes are never used by an existing deployment.
    project = "tide-check-" + secrets.token_hex(8)
    with TemporaryDirectory(prefix=project) as tmp:
        directory = Path(tmp)
        empty = directory / "empty.env"
        empty.touch()
        models = directory / "models"
        models.mkdir()
        env = isolated_environment(models)

        def compose(*args, check=True):
            return subprocess.run(["docker", "compose", "--project-name", project,
                                   "--env-file", str(empty), "--file", "compose.yaml",
                                   "--profile", "app", *args], check=check, cwd=WEB, env=env)

        print(f"Checking temporary project {project}", flush=True)
        try:
            compose("up", "-d", "--build", "--wait", "--wait-timeout", "180")
            verify(env, compose)
        except Exception:
            compose("logs", "--tail", "50", check=False)
            raise
        finally:
            compose("down", "--volumes", "--rmi", "local")


if __name__ == "__main__":
    main()
