"""Splits a song into stems with Demucs. Used by the Mixer and by YouTube's "Send to Mixer"."""
import shutil
import subprocess
import sys
import threading

from .config import DEMUCS_MODEL
from .jobs import discarded, jobs, lock, procs


def start_separation(job_id, src):
    """Queue a song for splitting in the background."""
    jobs[job_id] = {"status": "queued"}
    threading.Thread(target=separate, args=(job_id, src), daemon=True).start()


def separate(job_id, src):
    with lock:  # one song at a time
        folder = src.parent
        if job_id in discarded:
            discarded.discard(job_id)
            shutil.rmtree(folder, ignore_errors=True)
            return
        jobs[job_id] = {"status": "working"}
        try:
            p = subprocess.Popen(
                [sys.executable, "-m", "demucs", "-n", DEMUCS_MODEL, "--overlap", "0.1", "-j", "2",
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
