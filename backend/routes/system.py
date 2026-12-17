"""Settings the web page needs."""
from fastapi import APIRouter

from ..config import MAX_UPLOAD_MB, MAX_YT_MINUTES

router = APIRouter()


@router.get("/api/config")
def config():
    return {"max_upload_mb": MAX_UPLOAD_MB, "max_youtube_minutes": MAX_YT_MINUTES}