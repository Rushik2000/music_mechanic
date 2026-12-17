"""Job status and removal, shared by the Mixer and YouTube features."""
from fastapi import APIRouter, HTTPException

from ..jobs import jobs, remove_job

router = APIRouter()


@router.get("/api/songs/{job_id}")
def status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(404, "Song not found. Upload it again.")
    return jobs[job_id]


@router.delete("/api/songs/{job_id}")
def remove_song(job_id: str):
    return remove_job(job_id)


@router.post("/api/songs/{job_id}/remove")
def remove_song_beacon(job_id: str):
    return remove_job(job_id)  # the browser sends this when the page is closed or refreshed
