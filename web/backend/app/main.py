from contextlib import asynccontextmanager

from fastapi import FastAPI, Security
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .assistant.routes import router as assistant_router
from .assistant.service import AssistantService
from .auth_middleware import SessionAuthentication
from .config import Settings
from .database import init_database, make_engine, make_session_factory
from .dependencies import csrf_header
from .security import LocalRequestProtection, make_csrf_token
from .routers import auth, jobs, media, overview, system
from .services.auth import LoginThrottle
from .telemetry import RequestTiming


def create_app(settings: Settings | None = None):
    settings = settings or Settings.from_env()
    engine = make_engine(settings.database_url)
    session_factory = make_session_factory(engine)
    assistant = AssistantService(session_factory)

    @asynccontextmanager
    async def lifespan(app):
        settings.storage_root.mkdir(parents=True, exist_ok=True)
        init_database(engine)
        assistant.recover_interrupted()
        try:
            yield
        finally:
            await assistant.close()
            engine.dispose()

    app = FastAPI(title="蝦況 TIDE API", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessions = session_factory
    app.state.assistant = assistant
    csrf_token = make_csrf_token(settings.csrf_secret)
    app.state.csrf_token = csrf_token
    app.add_middleware(LocalRequestProtection, allowed_origins=settings.cors_origins,
                       csrf_token=csrf_token, max_upload_bytes=settings.max_upload_bytes)
    if settings.auth_enabled:
        app.state.login_throttle = LoginThrottle()
        app.add_middleware(SessionAuthentication, factory=session_factory, settings=settings)
        app.include_router(auth.router)
    # CORS decorates early security/size errors for the trusted frontend. It does
    # not bypass the inner pre-body protection for mutation requests.
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_credentials=settings.auth_enabled,
                       allow_methods=["GET", "HEAD", "POST"], allow_headers=["X-Tide-CSRF", "Content-Type", "Range"],
                       expose_headers=["Content-Range", "Accept-Ranges", "Content-Length"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.trusted_hosts), www_redirect=False)
    if settings.event_log:
        app.add_middleware(RequestTiming)

    app.include_router(assistant_router, dependencies=[Security(csrf_header)])
    app.include_router(system.router)
    app.include_router(jobs.router)
    app.include_router(media.router)
    app.include_router(overview.router)
    return app


app = create_app()
