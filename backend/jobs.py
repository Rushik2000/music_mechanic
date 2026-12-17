"""Shared job tracking and cleanup, used by every feature."""
import shutil
import threading

from fastapi import HTTPException

from .config import DATA

jobs = {}             # job id -> {"status": ...}
procs = {}            # job id -> running separation process
discarded = set()     # jobs removed while still processing
lock = threading.Lock()  # separate one song at a time


def clear_data():
    if DATA.exists():
        shutil.rmtree(DATA, ignore_errors=True)


def is_valid_id(job_id):
    # only IDs this app creates, so no other folder can ever be deleted
    return len(job_id) == 32 and all(c in "0123456789abcdef" for c in job_id)


def remove_job(job_id):
    if not is_valid_id(job_id):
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
