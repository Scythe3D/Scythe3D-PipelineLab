from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app.api.routes import auth, datasets, health, pipelines, runs
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.middleware import RequestIDMiddleware, SecurityHeadersMiddleware
from app.database.session import init_db
from app.services.errors import (
    DatasetFileError,
    DatasetNotFoundError,
    DatasetValidationError,
    RunQueueFullError,
    StorageQuotaError,
    UploadTooLargeError,
    WorksheetSelectionRequired,
)
from app.services.runs import recover_interrupted_runs, start_dispatcher


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        init_db()
        recover_interrupted_runs()
        start_dispatcher(settings)
        yield

    app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
    app.state.settings = settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Request-ID"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestIDMiddleware)

    app.include_router(health.router, prefix="/api")
    app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
    app.include_router(datasets.router, prefix="/api/datasets")
    app.include_router(pipelines.router, prefix="/api/pipelines")
    app.include_router(runs.router, prefix="/api")

    @app.exception_handler(DatasetNotFoundError)
    async def dataset_not_found_handler(request: Request, exc: DatasetNotFoundError):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(DatasetValidationError)
    async def dataset_validation_handler(request: Request, exc: DatasetValidationError):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(UploadTooLargeError)
    async def upload_too_large_handler(request: Request, exc: UploadTooLargeError):
        return JSONResponse(status_code=413, content={"detail": str(exc)})

    @app.exception_handler(WorksheetSelectionRequired)
    async def worksheet_selection_handler(request: Request, exc: WorksheetSelectionRequired):
        return JSONResponse(
            status_code=422,
            content={"detail": {"code": "worksheet_selection_required", "message": str(exc), "sheets": exc.sheets}},
        )

    @app.exception_handler(DatasetFileError)
    async def dataset_file_handler(request: Request, exc: DatasetFileError):
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    @app.exception_handler(StorageQuotaError)
    async def storage_quota_handler(request: Request, exc: StorageQuotaError):
        return JSONResponse(status_code=413, content={"detail": str(exc)})

    @app.exception_handler(RunQueueFullError)
    async def run_queue_full_handler(request: Request, exc: RunQueueFullError):
        return JSONResponse(status_code=429, content={"detail": str(exc)})

    @app.get("/api", include_in_schema=False)
    def api_root() -> dict[str, str]:
        return {"name": settings.app_name, "version": settings.app_version, "docs": "/docs"}

    frontend_dist = settings.frontend_dist
    spa_enabled = frontend_dist.is_dir() and (frontend_dist / "index.html").is_file()
    dist_root = frontend_dist.resolve() if spa_enabled else None

    @app.get("/", include_in_schema=False, response_model=None)
    def root():
        if spa_enabled and dist_root is not None:
            return FileResponse(dist_root / "index.html")
        return {"name": settings.app_name, "docs": "/docs", "health": "/api/health"}

    if spa_enabled and dist_root is not None:

        @app.get("/{full_path:path}", include_in_schema=False, response_model=None)
        async def spa_fallback(full_path: str):
            if full_path == "api" or full_path.startswith("api/"):
                return JSONResponse(status_code=404, content={"detail": "Not found."})
            candidate = (dist_root / full_path).resolve()
            if full_path and candidate.is_file() and candidate.is_relative_to(dist_root):
                return FileResponse(candidate)
            return FileResponse(dist_root / "index.html")

    return app


app = create_app()
