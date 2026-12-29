import tempfile
from pathlib import Path

from fastapi import UploadFile

from app.services.errors import UploadTooLargeError


async def save_upload(file: UploadFile, tmp_directory: Path, max_bytes: int) -> Path:
    tmp_directory.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "upload").suffix or ".bin"
    handle = tempfile.NamedTemporaryFile(delete=False, dir=tmp_directory, suffix=suffix)
    temp_path = Path(handle.name)
    total = 0
    try:
        with handle:
            while chunk := await file.read(1024 * 1024):
                total += len(chunk)
                if total > max_bytes:
                    raise UploadTooLargeError(f"Upload exceeds the configured limit of {max_bytes} bytes.")
                handle.write(chunk)
        return temp_path
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise
