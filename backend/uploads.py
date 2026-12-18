"""Saving uploaded files with a size limit."""
from fastapi import HTTPException


def save_upload(upload, dest, max_mb):
    """Write an upload to disk in chunks. The caller removes the folder if this raises."""
    size = 0
    with dest.open("wb") as f:
        while chunk := upload.file.read(1024 * 1024):
            size += len(chunk)
            if size > max_mb * 1024 * 1024:
                raise HTTPException(413, f"That file is too big. The limit is {max_mb} MB.")
            f.write(chunk)
