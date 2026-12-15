import shutil, subprocess, sys, tempfile, threading, uuid
from contextlib import asynccontextmanager
import imageio_ffmpeg
from pathlib import Path
from urllib.parse import urlparse
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.background import BackgroundTask

ROOT = Path(__file__).parent
DATA = ROOT / "data"
STEMS = ("vocals", "drums", "bass", "other")
MAX_UPLOAD_MB = 50  # change this to allow bigger songs
MAX_YT_MINUTES = 15  # longest YouTube video accepted
YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}


def clear_data():
    if DATA.exists():
        shutil.rmtree(DATA, ignore_errors=True)


@asynccontextmanager
async def lifespan(app):
    clear_data()  # leftovers from a crash or a force-closed window
    yield
    clear_data()  # normal stop with Ctrl+C


app = FastAPI(lifespan=lifespan)
jobs = {}
lock = threading.Lock()  # separate one song at a time


procs = {}
discarded = set()  # songs removed while still processing


def separate(job_id, src):
    with lock:
        folder = src.parent
        if job_id in discarded:
            discarded.discard(job_id)
            shutil.rmtree(folder, ignore_errors=True)
            return
        jobs[job_id] = {"status": "working"}
        try:
            p = subprocess.Popen(
                [sys.executable, "-m", "demucs", "-n", "htdemucs", "--overlap", "0.1", "-j", "2",
                 "-o", str(folder / "out"), str(src)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
            procs[job_id] = p
            _, err = p.communicate()
            procs.pop(job_id, None)
            if job_id in discarded:
                discarded.discard(job_id)
                shutil.rmtree(folder, ignore_errors=True)
                jobs.pop(job_id, None)
                return
            if p.returncode == 0:
                jobs[job_id] = {"status": "done"}
            else:
                print(err)
                jobs[job_id] = {"status": "error", "detail": err.strip()[-400:]}
        except Exception as e:
            jobs[job_id] = {"status": "error", "detail": str(e)}


@app.get("/api/config")
def config():
    return {"max_upload_mb": MAX_UPLOAD_MB, "max_youtube_minutes": MAX_YT_MINUTES,
            "js_runtime": bool(shutil.which("deno"))}


@app.post("/api/songs")
def upload(file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".mp3", ".wav", ".flac", ".m4a"}:
        raise HTTPException(400, "Choose an MP3, WAV, FLAC or M4A file.")
    job_id = uuid.uuid4().hex
    folder = DATA / job_id
    folder.mkdir(parents=True)
    src = folder / f"input{ext}"
    size = 0
    with src.open("wb") as f:
        while chunk := file.file.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_UPLOAD_MB * 1024 * 1024:
                f.close()
                shutil.rmtree(folder, ignore_errors=True)
                raise HTTPException(413, f"That file is too big. The limit is {MAX_UPLOAD_MB} MB.")
            f.write(chunk)
    jobs[job_id] = {"status": "queued"}
    threading.Thread(target=separate, args=(job_id, src), daemon=True).start()
    return {"id": job_id}


@app.get("/api/songs/{job_id}")
def status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(404, "Song not found. Upload it again.")
    return jobs[job_id]


@app.get("/api/songs/{job_id}/{stem}")
def stem_file(job_id: str, stem: str):
    if job_id not in jobs or stem not in STEMS:
        raise HTTPException(404)
    path = DATA / job_id / "out" / "htdemucs" / "input" / f"{stem}.wav"
    if not path.exists():
        raise HTTPException(404)
    return FileResponse(path, media_type="audio/wav", filename=f"{stem}.wav")


def to_mp3(sources, dest, bitrate="320k"):
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error"]
    for s in sources:
        cmd += ["-i", str(s)]
    if len(sources) > 1:
        cmd += ["-filter_complex",
                f"amix=inputs={len(sources)}:normalize=0,alimiter=limit=0.95:level=disabled"]
    r = subprocess.run(cmd + ["-b:a", bitrate, str(dest)], capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        print(r.stderr)
        raise HTTPException(500, "MP3 conversion failed. Check the server window.")


@app.get("/api/songs/{job_id}/{name}/mp3")
def download_mp3(job_id: str, name: str):
    if jobs.get(job_id, {}).get("status") != "done" or name not in (*STEMS, "instrumental"):
        raise HTTPException(404)
    folder = DATA / job_id / "out" / "htdemucs" / "input"
    parts = ("drums", "bass", "other") if name == "instrumental" else (name,)
    dest = folder / f"{name}.mp3"
    with lock:
        if not dest.exists():
            to_mp3([folder / f"{p}.wav" for p in parts], dest)
    return FileResponse(dest, media_type="audio/mpeg", filename=f"{name}.mp3")


@app.post("/api/mp3")
def convert_mix(file: UploadFile = File(...)):
    tmp = Path(tempfile.mkdtemp())
    clean = BackgroundTask(shutil.rmtree, tmp, ignore_errors=True)
    with (tmp / "mix.wav").open("wb") as f:
        shutil.copyfileobj(file.file, f)
    to_mp3([tmp / "mix.wav"], tmp / "mix.mp3")
    return FileResponse(tmp / "mix.mp3", media_type="audio/mpeg", filename="mix.mp3", background=clean)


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


@app.post("/api/youtube")
def youtube_start(body: YouTubeLink):
    if not valid_youtube(body.url):
        raise HTTPException(400, "Paste a YouTube video link, like https://www.youtube.com/watch?v=...")
    job_id = uuid.uuid4().hex
    (DATA / job_id).mkdir(parents=True)
    jobs[job_id] = {"status": "downloading"}
    threading.Thread(target=fetch_youtube, args=(job_id, body.url.strip()), daemon=True).start()
    return {"id": job_id}


@app.get("/api/youtube/{job_id}/mp3")
def youtube_mp3(job_id: str):
    path = DATA / job_id / "audio.mp3"
    if jobs.get(job_id, {}).get("status") != "ready" or not path.exists():
        raise HTTPException(404)
    return FileResponse(path, media_type="audio/mpeg", filename="audio.mp3")


@app.post("/api/youtube/{job_id}/mixer")
def youtube_to_mixer(job_id: str):
    path = DATA / job_id / "audio.mp3"
    if jobs.get(job_id, {}).get("status") != "ready" or not path.exists():
        raise HTTPException(404, "That conversion is no longer available. Convert the link again.")
    new_id = uuid.uuid4().hex  # its own copy, so removing either one leaves the other
    folder = DATA / new_id
    folder.mkdir(parents=True)
    src = folder / "input.mp3"
    shutil.copy(path, src)
    jobs[new_id] = {"status": "queued"}
    threading.Thread(target=separate, args=(new_id, src), daemon=True).start()
    return {"id": new_id}


@app.delete("/api/songs/{job_id}")
def remove_song(job_id: str):
    # only IDs this app could have created, so no other folder can be deleted
    if len(job_id) != 32 or any(c not in "0123456789abcdef" for c in job_id):
        raise HTTPException(404, "Song not found.")
    if jobs.get(job_id, {}).get("status") in ("queued", "working", "downloading"):
        discarded.add(job_id)  # cleaned up as soon as processing stops
        p = procs.get(job_id)
        if p:
            p.terminate()
        jobs.pop(job_id, None)
        return {"removed": job_id}
    folder = DATA / job_id
    if folder.exists():
        try:
            shutil.rmtree(folder)
        except OSError:
            raise HTTPException(409, "Files are in use. Try again in a moment.")
    jobs.pop(job_id, None)
    return {"removed": job_id}


@app.post("/api/songs/{job_id}/remove")
def remove_song_beacon(job_id: str):
    return remove_song(job_id)  # the browser sends this when the page is closed or refreshed


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)