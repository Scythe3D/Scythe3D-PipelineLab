import os
import tempfile
from pathlib import Path
from uuid import uuid4

_TEST_ROOT = Path(tempfile.mkdtemp(prefix="pipelinelab-test-"))
os.environ.setdefault("PIPELINELAB_DATABASE_URL", f"sqlite:///{(_TEST_ROOT / 'test.db').as_posix()}")
os.environ.setdefault("PIPELINELAB_DATA_DIRECTORY", str(_TEST_ROOT / "data"))
os.environ.setdefault("PIPELINELAB_MAX_UPLOAD_SIZE_BYTES", "16384")
os.environ.setdefault("PIPELINELAB_MAX_DATASET_ROWS", "50")
os.environ.setdefault("PIPELINELAB_MAX_DATASET_COLUMNS", "10")
os.environ.setdefault("PIPELINELAB_MAX_PREVIEW_ROWS", "20")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import ratelimit
from app.core.config import get_settings
from app.database.session import SessionLocal, init_db
from app.main import create_app
from app.models import AuthSession, Dataset, Pipeline, PipelineRun, User
from app.services.runs import start_dispatcher

init_db()
start_dispatcher(get_settings())


@pytest.fixture(autouse=True)
def clean_state():
    db = SessionLocal()
    try:
        db.query(Dataset).delete()
        db.query(Pipeline).delete()
        db.query(PipelineRun).delete()
        db.query(AuthSession).delete()
        db.query(User).delete()
        db.commit()
    finally:
        db.close()

    settings = get_settings()
    data_dir = Path(settings.data_directory)
    for directory in (data_dir / "datasets", data_dir / "tmp", data_dir / "runs"):
        if directory.exists():
            for child in directory.iterdir():
                if child.is_dir():
                    import shutil

                    shutil.rmtree(child, ignore_errors=True)
                elif child.is_file():
                    child.unlink(missing_ok=True)
    ratelimit.limiter.reset()
    yield


@pytest.fixture
def db_session() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client() -> TestClient:
    test_client = TestClient(create_app())
    response = test_client.post(
        "/api/auth/register",
        json={"username": f"user-{uuid4().hex[:12]}", "password": "test-password-123"},
    )
    assert response.status_code == 201, response.text
    return test_client
