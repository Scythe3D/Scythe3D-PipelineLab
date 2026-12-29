import secrets
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import SESSION_COOKIE, get_current_user, get_db
from app.core.config import Settings, get_settings
from app.models.user import User
from app.schemas.auth import Credentials, UserOut
from app.services import auth as auth_service

router = APIRouter()

_RATE_LIMIT = 10
_RATE_WINDOW_SECONDS = 300
_attempts: dict[str, deque[float]] = defaultdict(deque)

_USERNAME_TAKEN = "Username is already taken."


def _rate_limit(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    attempts = _attempts[ip]
    while attempts and now - attempts[0] > _RATE_WINDOW_SECONDS:
        attempts.popleft()
    if len(attempts) >= _RATE_LIMIT:
        raise HTTPException(status_code=429, detail="Too many attempts. Try again later.")
    attempts.append(now)


def _user_out(user: User) -> UserOut:
    return UserOut(id=user.id, username=user.username, is_guest=user.is_guest)


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_ttl_days * 24 * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def _claim_legacy_resources(db: Session, user: User) -> None:
    from app.models.dataset import Dataset
    from app.models.pipeline import Pipeline
    from app.models.pipeline_run import PipelineRun

    first_user = db.query(User).order_by(User.created_at.asc(), User.id.asc()).first()
    if first_user is None or first_user.id != user.id:
        return
    for model in (Dataset, Pipeline, PipelineRun):
        db.query(model).filter(model.owner_id.is_(None)).update({"owner_id": user.id})
    db.commit()


@router.post("/register", response_model=UserOut, status_code=201)
def register(
    payload: Credentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserOut:
    _rate_limit(request)
    if auth_service.get_user_by_username(db, payload.username) is not None:
        raise HTTPException(status_code=409, detail=_USERNAME_TAKEN)
    user = auth_service.create_user(db, username=payload.username, password=payload.password)
    _claim_legacy_resources(db, user)
    token = auth_service.create_session(db, user, settings)
    _set_session_cookie(response, token, settings)
    return _user_out(user)


@router.post("/login", response_model=UserOut)
def login(
    payload: Credentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserOut:
    _rate_limit(request)
    user = auth_service.get_user_by_username(db, payload.username)
    if user is None or not auth_service.verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password.")
    _claim_legacy_resources(db, user)
    token = auth_service.create_session(db, user, settings)
    _set_session_cookie(response, token, settings)
    return _user_out(user)


@router.post("/demo", response_model=UserOut, status_code=201)
def demo(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserOut:
    _rate_limit(request)
    username = f"guest-{secrets.token_hex(6)}"
    user = auth_service.create_user(
        db, username=username, password=secrets.token_urlsafe(24), is_guest=True
    )
    token = auth_service.create_session(db, user, settings)
    _set_session_cookie(response, token, settings)
    return _user_out(user)


@router.post("/logout", status_code=204)
def logout(request: Request, db: Session = Depends(get_db)) -> Response:
    auth_service.delete_session(db, request.cookies.get(SESSION_COOKIE))
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return _user_out(user)
