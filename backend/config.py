"""Settings in one place. Change limits here."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"        # songs and stems, cleared when the app starts and stops
STATIC = ROOT / "static"    # the web page

STEMS = ("vocals", "drums", "bass", "other")
DEMUCS_MODEL = "htdemucs"

MAX_UPLOAD_MB = 50          # biggest song file accepted
MAX_YT_MINUTES = 15         # longest YouTube video accepted
YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
