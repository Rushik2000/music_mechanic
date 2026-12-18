"""Settings the web page needs."""
from fastapi import APIRouter

from ..config import (DUCK_LIMITS, DUCK_PRESETS, DUCK_SHARED, MAX_DUCK_MINUTES,
                      MAX_UPLOAD_MB, MAX_YT_MINUTES)

router = APIRouter()


@router.get("/api/config")
def config():
    return {
        "max_upload_mb": MAX_UPLOAD_MB,
        "max_youtube_minutes": MAX_YT_MINUTES,
        "ducking": {"presets": DUCK_PRESETS, "shared": DUCK_SHARED,
                    "limits": DUCK_LIMITS, "max_minutes": MAX_DUCK_MINUTES},
    }
