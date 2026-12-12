"""Authenticate API requests before body parsing, including native media requests."""
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from .services.auth import refresh_session

COOKIE = "tide_session"
COOKIE_PATH = "/api"
LOGIN = "/api/auth/login"
LOGOUT = "/api/auth/logout"


def set_session_cookie(response, token, settings):
    response.set_cookie(COOKIE, token, max_age=settings.auth_session_hours * 3600,
                        path=COOKIE_PATH, secure=settings.auth_cookie_secure, httponly=True, samesite="lax")


class SessionAuthentication:
    def __init__(self, app, *, factory, settings):
        self.app = app
        self.factory = factory
        self.settings = settings

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/")
        method = scope["method"]
        if (method, path) in {("GET", "/api/health"), ("POST", LOGIN)}:
            return await self.app(scope, receive, send)

        token = Request(scope).cookies.get(COOKIE)
        username = None
        if token:
            username = await run_in_threadpool(refresh_session, self.factory, token, self.settings.auth_session_hours)
        if username is None and (method, path) != ("GET", "/api/session"):
            response = JSONResponse({"detail": "請先登入，再使用分析服務。"}, status_code=401,
                                    headers={"Cache-Control": "no-store"})
            return await response(scope, receive, send)
        scope.setdefault("state", {})["username"] = username

        async def with_session_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "private, no-store"
                if username is not None and path != LOGOUT:
                    cookie = Response()
                    set_session_cookie(cookie, token, self.settings)
                    headers.append("Set-Cookie", cookie.headers["Set-Cookie"])
            await send(message)

        await self.app(scope, receive, with_session_headers)
