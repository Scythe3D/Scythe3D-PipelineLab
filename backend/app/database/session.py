from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.database.base import Base, ensure_database_directory
from app.models import dataset, pipeline, pipeline_run, user  # noqa: F401

settings = get_settings()
ensure_database_directory(settings.database_url)
engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if settings.database_url.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _ensure_owner_columns() -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.begin() as connection:
        for table in ("datasets", "pipelines", "pipeline_runs"):
            if table not in tables:
                continue
            columns = {column["name"] for column in inspector.get_columns(table)}
            if "owner_id" not in columns:
                connection.execute(text(f"ALTER TABLE {table} ADD COLUMN owner_id VARCHAR(36)"))
                connection.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{table}_owner_id ON {table} (owner_id)"))


def init_db() -> None:
    from app.database.base import Base

    Base.metadata.create_all(bind=engine)
    _ensure_owner_columns()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
