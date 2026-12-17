"""Audio helpers shared by features."""
import subprocess

import imageio_ffmpeg
from fastapi import HTTPException


def to_mp3(sources, dest, bitrate="320k"):
    """Convert one file, or mix several files together, into an MP3."""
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
