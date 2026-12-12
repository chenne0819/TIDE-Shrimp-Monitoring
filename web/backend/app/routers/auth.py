from fastapi import APIRouter, HTTPException, Request, Response, Security

from ..auth_middleware import COOKIE, COOKIE_PATH, set_session_cookie
from ..dependencies import AppSettings, Database, csrf_header
from ..schemas import Account, Login
from ..services import auth

router = APIRouter(prefix="/api/auth")


@router.post("/login", response_model=Account, dependencies=[Security(csrf_header)])
def login(body: Login, request: Request, response: Response, db: Database, settings: AppSettings):
    username = body.username.strip()
    key = (username, request.client.host if request.client else "")
    throttle = request.app.state.login_throttle
    delay = throttle.reserve(key)
    if delay:
        raise HTTPException(429, "登入嘗試過於頻繁，請稍後再試。", headers={"Retry-After": str(delay)})
    token = auth.login(db, username, body.password.get_secret_value(), settings.auth_session_hours,
                       request.cookies.get(COOKIE))
    if token is None:
        raise HTTPException(401, "使用者名稱或密碼錯誤。", headers={"Cache-Control": "no-store"})
    throttle.clear(key)
    set_session_cookie(response, token, settings)
    response.headers["Cache-Control"] = "no-store"
    return {"username": username}


@router.post("/logout", status_code=204, dependencies=[Security(csrf_header)])
def logout(request: Request, db: Database, settings: AppSettings):
    auth.revoke_session(db, request.cookies[COOKIE])
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path=COOKIE_PATH, secure=settings.auth_cookie_secure, httponly=True, samesite="lax")
    return response


@router.get("/me", response_model=Account)
def me(request: Request):
    return {"username": request.state.username}
