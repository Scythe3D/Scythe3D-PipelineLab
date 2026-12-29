from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def database_path(database_url: str) -> Path | None:
    if not database_url.startswith("sqlite:///"):
        return None
    raw_path = database_url.removeprefix("sqlite:///")
    return Path(raw_path)


def ensure_database_directory(database_url: str) -> None:
    path = database_path(database_url)
    if path is not None and str(path) not in {"", ":memory:"}:
        path.parent.mkdir(parents=True, exist_ok=True)
