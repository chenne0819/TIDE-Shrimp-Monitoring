"""Opt-in operational events. Only fixed fields and route templates go to stderr."""
import json
import sys
from time import monotonic

from .database import utcnow


def emit(event: str, started: float, **fields):
    record = {"timestamp": utcnow().isoformat(), "event": event,
              "duration_ms": round((monotonic() - started) * 1000, 2), **fields}
    try:
        print(json.dumps(record, separators=(",", ":")), file=sys.stderr, flush=True)
    except (OSError, ValueError):
        # A closed log stream must not interrupt requests or job publication.
        pass


class RequestTiming:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = monotonic()
        status = 500
        complete = False

        async def observe(message):
            nonlocal status, complete
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body"):
                complete = True

        try:
            await self.app(scope, receive, observe)
        finally:
            method = scope["method"]
            emit("http.request", started, status=status, complete=complete,
                 method=method if method in {"GET", "HEAD", "POST", "OPTIONS"} else "OTHER",
                 route=getattr(scope.get("route"), "path", "unmatched"))
