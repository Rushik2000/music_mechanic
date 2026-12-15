import shutil, subprocess, sys, tempfile, threading, uuid
import imageio_ffmpeg
from pathlib import Path
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).parent
DATA = ROOT / "data"
STEMS = ("vocals", "drums", "bass", "other")
app = FastAPI()
jobs = {}
lock = threading.Lock()  # separate one song at a time
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


def separate(job_id, src):
    with lock:
        jobs[job_id] = {"status": "working"}
        out = src.parent / "out"
        try:
            r = subprocess.run(
                [sys.executable, "-m", "demucs", "-n", "htdemucs", "--overlap", "0.1", "-j", "2", "-o", str(out), str(src)],
                capture_output=True, text=True, errors="replace")
            ok = r.returncode == 0
            if not ok:
                print(r.stderr)
            jobs[job_id] = {"status": "done"} if ok else {
                "status": "error", "detail": r.stderr.strip()[-400:]}
        except Exception as e:
            jobs[job_id] = {"status": "error", "detail": str(e)}


@app.post("/api/songs")
def upload(file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".mp3", ".wav", ".flac", ".m4a"}:
        raise HTTPException(400, "Choose an MP3, WAV, FLAC or M4A file.")
    job_id = uuid.uuid4().hex
    folder = DATA / job_id
    folder.mkdir(parents=True)
    src = folder / f"input{ext}"
    with src.open("wb") as f:
        shutil.copyfileobj(file.file, f)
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


def to_mp3(sources, dest):
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error"]
    for s in sources:
        cmd += ["-i", str(s)]
    if len(sources) > 1:
        cmd += ["-filter_complex",
                f"amix=inputs={len(sources)}:normalize=0,alimiter=limit=0.95:level=disabled"]
    r = subprocess.run(cmd + ["-b:a", "320k", str(dest)], capture_output=True, text=True, errors="replace")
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


@app.delete("/api/songs/{job_id}")
def remove_song(job_id: str):
    # only IDs this app could have created, so no other folder can be deleted
    if len(job_id) != 32 or any(c not in "0123456789abcdef" for c in job_id):
        raise HTTPException(404, "Song not found.")
    if jobs.get(job_id, {}).get("status") in ("queued", "working"):
        raise HTTPException(409, "This song is still processing.")
    folder = DATA / job_id
    if folder.exists():
        try:
            shutil.rmtree(folder)
        except OSError:
            raise HTTPException(409, "Files are in use. Try again in a moment.")
    jobs.pop(job_id, None)
    return {"removed": job_id}


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
