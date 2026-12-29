import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.user import AuthSession, User

_PBKDF2_ITERATIONS = 200_000


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), _PBKDF2_ITERATIONS)
    return f"pbkdf2${_PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt, expected = stored.split("$", 3)
        if scheme != "pbkdf2":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), expected)
    except (ValueError, TypeError):
        return False


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_user(
    db: Session,
    *,
    username: str,
    password: str,
    is_guest: bool = False,
) -> User:
    from uuid import uuid4

    user = User(
        id=str(uuid4()),
        username=username,
        password_hash=hash_password(password),
        is_guest=is_guest,
        created_at=_utcnow().isoformat(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_user_by_username(db: Session, username: str) -> User | None:
    return db.query(User).filter(User.username == username).first()


def create_session(db: Session, user: User, settings: Settings) -> str:
    token = secrets.token_urlsafe(32)
    now = _utcnow()
    db.add(
        AuthSession(
            token_hash=_hash_token(token),
            user_id=user.id,
            created_at=now.isoformat(),
            expires_at=(now + timedelta(days=settings.session_ttl_days)).isoformat(),
        )
    )
    db.commit()
    return token


def get_user_for_token(db: Session, token: str | None, settings: Settings) -> User | None:
    if not token:
        return None
    session = db.get(AuthSession, _hash_token(token))
    if session is None:
        return None
    expires_at = datetime.fromisoformat(session.expires_at)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= _utcnow():
        db.delete(session)
        db.commit()
        return None
    return db.get(User, session.user_id)


def delete_session(db: Session, token: str | None) -> None:
    if not token:
        return
    session = db.get(AuthSession, _hash_token(token))
    if session is not None:
        db.delete(session)
        db.commit()
