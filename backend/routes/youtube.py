"""Feature: YouTube to MP3. Download a video's audio, then save it or send it to the Mixer."""
import shutil
import threading
import uuid
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..audio import to_mp3
from ..config import DATA, MAX_YT_MINUTES, YT_HOSTS
from ..jobs import discarded, jobs
from ..separation import start_separation

router = APIRouter()


class YouTubeLink(BaseModel):
    url: str


def valid_youtube(url):
    try:
        u = urlparse(url.strip())
        return u.scheme in ("http", "https") and (u.hostname or "").lower() in YT_HOSTS
    except ValueError:
        return False


def fetch_youtube(job_id, url):
    folder = DATA / job_id

    def finish(state):
        if job_id in discarded:  # removed while downloading
            discarded.discard(job_id)
            shutil.rmtree(folder, ignore_errors=True)
            jobs.pop(job_id, None)
        else:
            jobs[job_id] = state

    try:
        import yt_dlp
    except ImportError:
        return finish({"status": "error", "detail": "yt-dlp is not installed. Run: pip install -r requirements.txt"})
    opts = {"format": "bestaudio/best", "outtmpl": str(folder / "source.%(ext)s"),
            "noplaylist": True, "quiet": True, "no_warnings": True, "noprogress": True,
            "socket_timeout": 20, "retries": 3, "max_filesize": 150 * 1024 * 1024}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if info.get("_type") == "playlist":
                raise ValueError("Please paste a link to a single video, not a playlist.")
            if info.get("is_live"):
                raise ValueError("Live streams are not supported.")
            duration = info.get("duration") or 0
            if duration > MAX_YT_MINUTES * 60:
                raise ValueError(f"That video is {round(duration / 60)} minutes long. The limit is {MAX_YT_MINUTES} minutes.")
            ydl.process_ie_result(info, download=True)
        source = next(p for p in folder.glob("source.*") if p.suffix != ".part")
        to_mp3([source], folder / "audio.mp3", "192k")
        source.unlink(missing_ok=True)
        finish({"status": "ready", "title": info.get("title") or "youtube-audio", "duration": duration})
    except ValueError as e:
        finish({"status": "error", "detail": str(e)})
    except Exception as e:
        print(e)
        finish({"status": "error", "detail": "Couldn't get that video. It may be private, age-restricted or "
                "blocked in your region, or yt-dlp may need an update: pip install -U \"yt-dlp[default]\""})


@router.post("/api/youtube")
def youtube_start(body: YouTubeLink):
    if not valid_youtube(body.url):
        raise HTTPException(400, "Paste a YouTube video link, like https://www.youtube.com/watch?v=...")
    job_id = uuid.uuid4().hex
    (DATA / job_id).mkdir(parents=True)
    jobs[job_id] = {"status": "downloading"}
    threading.Thread(target=fetch_youtube, args=(job_id, body.url.strip()), daemon=True).start()
    return {"id": job_id}


@router.get("/api/youtube/{job_id}/mp3")
def youtube_mp3(job_id: str):
    path = DATA / job_id / "audio.mp3"
    if jobs.get(job_id, {}).get("status") != "ready" or not path.exists():
        raise HTTPException(404)
    return FileResponse(path, media_type="audio/mpeg", filename="audio.mp3")


@router.post("/api/youtube/{job_id}/mixer")
def youtube_to_mixer(job_id: str):
    path = DATA / job_id / "audio.mp3"
    if jobs.get(job_id, {}).get("status") != "ready" or not path.exists():
        raise HTTPException(404, "That conversion is no longer available. Convert the link again.")
    new_id = uuid.uuid4().hex  # its own copy, so removing either one leaves the other
    folder = DATA / new_id
    folder.mkdir(parents=True)
    src = folder / "input.mp3"
    shutil.copy(path, src)
    start_separation(new_id, src)
    return {"id": new_id}
