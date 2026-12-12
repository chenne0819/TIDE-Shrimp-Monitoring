from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session

from .config import Settings


def database(request: Request):
    with request.app.state.sessions() as db:
        yield db


def settings(request: Request):
    return request.app.state.settings


Database = Annotated[Session, Depends(database)]
AppSettings = Annotated[Settings, Depends(settings)]
csrf_header = APIKeyHeader(name="X-Tide-CSRF", auto_error=False,
                          description="先 GET /api/session，將 csrf_token 貼入此欄。此 token 防止本機跨站請求，不代表使用者登入。")
