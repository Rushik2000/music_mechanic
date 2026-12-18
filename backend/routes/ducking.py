"""Feature: Ducking. Lower an instrumental under a voice recording and download the merged MP3."""
import shutil
import threading
import traceback
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from ..config import DATA, MAX_UPLOAD_MB
from ..ducking import DuckError, parse_options, process
from ..jobs import discarded, jobs, lock
from ..uploads import save_upload

router = APIRouter()
AUDIO_EXT = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".webm"}


def run_ducking(job_id, vocal, instrumental, opts):
    folder = DATA / job_id

    def finish(state):
        if job_id in discarded:  # removed while processing
            discarded.discard(job_id)
            shutil.rmtree(folder, ignore_errors=True)
            jobs.pop(job_id, None)
        else:
            jobs[job_id] = state

    def progress(text):
        if job_id not in discarded:
            jobs[job_id] = {"status": "working", "stage": text}

    with lock:  # one heavy job at a time, shared with song splitting
        if job_id in discarded:
            discarded.discard(job_id)
            shutil.rmtree(folder, ignore_errors=True)
            return
        progress("Starting")
        try:
            info = process(vocal, instrumental, opts, folder / "result.mp3", progress)
            state = {"status": "ready", **info}
        except DuckError as e:
            state = {"status": "error", "detail": str(e)}
        except Exception:
            traceback.print_exc()
            state = {"status": "error", "detail": "Something went wrong while ducking. Check the server window for details."}
        for leftover in (vocal, instrumental):
            leftover.unlink(missing_ok=True)  # the inputs are no longer needed
        finish(state)


@router.post("/api/ducking")
def start(vocal: UploadFile = File(...), instrumental: UploadFile = File(...), options: str = Form("{}")):
    try:
        opts = parse_options(options)
    except DuckError as e:
        raise HTTPException(400, str(e))
    exts = []
    for upload in (vocal, instrumental):
        ext = Path(upload.filename or "").suffix.lower()
        if ext not in AUDIO_EXT:
            raise HTTPException(400, "Choose MP3, WAV, FLAC, M4A, AAC or OGG files.")
        exts.append(ext)
    job_id = uuid.uuid4().hex
    folder = DATA / job_id
    folder.mkdir(parents=True)
    vocal_path, inst_path = folder / f"vocal{exts[0]}", folder / f"instrumental{exts[1]}"
    try:
        save_upload(vocal, vocal_path, MAX_UPLOAD_MB)
        save_upload(instrumental, inst_path, MAX_UPLOAD_MB)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    jobs[job_id] = {"status": "queued"}
    threading.Thread(target=run_ducking, args=(job_id, vocal_path, inst_path, opts), daemon=True).start()
    return {"id": job_id}


@router.get("/api/ducking/{job_id}/mp3")
def result_mp3(job_id: str):
    path = DATA / job_id / "result.mp3"
    if jobs.get(job_id, {}).get("status") != "ready" or not path.exists():
        raise HTTPException(404)
    return FileResponse(path, media_type="audio/mpeg", filename="ducked.mp3")
