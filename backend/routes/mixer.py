"""Feature: Mixer. Upload a song, split it into stems, download MP3s."""
import shutil
import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from ..audio import to_mp3
from ..config import DATA, DEMUCS_MODEL, MAX_UPLOAD_MB, STEMS
from ..jobs import jobs, lock
from ..separation import start_separation

router = APIRouter()


def stem_folder(job_id):
    return DATA / job_id / "out" / DEMUCS_MODEL / "input"


@router.post("/api/songs")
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
    start_separation(job_id, src)
    return {"id": job_id}


@router.get("/api/songs/{job_id}/{stem}")
def stem_file(job_id: str, stem: str):
    if job_id not in jobs or stem not in STEMS:
        raise HTTPException(404)
    path = stem_folder(job_id) / f"{stem}.wav"
    if not path.exists():
        raise HTTPException(404)
    return FileResponse(path, media_type="audio/wav", filename=f"{stem}.wav")


@router.get("/api/songs/{job_id}/{name}/mp3")
def download_mp3(job_id: str, name: str):
    if jobs.get(job_id, {}).get("status") != "done" or name not in (*STEMS, "instrumental"):
        raise HTTPException(404)
    folder = stem_folder(job_id)
    parts = ("drums", "bass", "other") if name == "instrumental" else (name,)
    dest = folder / f"{name}.mp3"
    with lock:
        if not dest.exists():
            to_mp3([folder / f"{p}.wav" for p in parts], dest)
    return FileResponse(dest, media_type="audio/mpeg", filename=f"{name}.mp3")


@router.post("/api/mp3")
def convert_mix(file: UploadFile = File(...)):
    tmp = Path(tempfile.mkdtemp())
    clean = BackgroundTask(shutil.rmtree, tmp, ignore_errors=True)
    with (tmp / "mix.wav").open("wb") as f:
        shutil.copyfileobj(file.file, f)
    to_mp3([tmp / "mix.wav"], tmp / "mix.mp3")
    return FileResponse(tmp / "mix.mp3", media_type="audio/mpeg", filename="mix.mp3", background=clean)
