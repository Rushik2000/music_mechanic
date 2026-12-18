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

# Ducking: lowering the music while the voice speaks
MAX_DUCK_MINUTES = 10       # longest finished mix
DUCK_PRESETS = {
    "Voiceover":     {"depth_db": 12, "lookahead_ms": 150, "fade_down_ms": 200, "hold_ms": 600, "fade_up_ms": 800},
    "Natural":       {"depth_db": 8,  "lookahead_ms": 120, "fade_down_ms": 150, "hold_ms": 450, "fade_up_ms": 600},
    "Music-forward": {"depth_db": 5,  "lookahead_ms": 100, "fade_down_ms": 120, "hold_ms": 350, "fade_up_ms": 500},
}
DUCK_SHARED = {"voice_db": 0, "music_db": 0, "target_lufs": -14}
DUCK_LIMITS = {  # (lowest, highest) accepted for each setting
    "depth_db": (0, 40), "lookahead_ms": (0, 2000), "fade_down_ms": (10, 3000),
    "hold_ms": (0, 5000), "fade_up_ms": (10, 5000),
    "voice_db": (-24, 12), "music_db": (-24, 12), "target_lufs": (-30, -8),
}
