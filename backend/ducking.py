"""Voiceover ducking: lower the music while someone speaks, then mix and master.

Steps: read both files (with trims) -> clean the voice -> find where it speaks ->
build a smooth volume curve for the music -> place the voice -> mix -> normalise loudness -> MP3.
"""
import json
import math
import re
import subprocess

import imageio_ffmpeg
import numpy as np

from .config import DUCK_LIMITS, DUCK_PRESETS, DUCK_SHARED, MAX_DUCK_MINUTES

SR = 44100          # sample rate of the mix
CONTROL_SR = 1000   # the volume curve is built at 1000 points per second


class DuckError(ValueError):
    """A problem the user can understand and fix. The message is shown on the page."""


# ---------- settings ----------

def _num(value, default):
    try:
        v = float(value)
        return v if math.isfinite(v) else default
    except (TypeError, ValueError):
        return default


def parse_options(raw):
    """Turn the page's JSON settings into safe numbers."""
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        raise DuckError("The settings were not understood.")
    if not isinstance(data, dict):
        raise DuckError("The settings were not understood.")
    base = {**DUCK_PRESETS["Voiceover"], **DUCK_SHARED}
    opts = {}
    for key, (lo, hi) in DUCK_LIMITS.items():
        opts[key] = min(hi, max(lo, _num(data.get(key), base[key])))
    opts["offset"] = min(MAX_DUCK_MINUTES * 60, max(0.0, _num(data.get("offset"), 0.0)))
    for key in ("vocal_start", "vocal_end", "inst_start", "inst_end"):
        opts[key] = max(0.0, _num(data.get(key), 0.0))
    for a, b, label in (("vocal_start", "vocal_end", "voice"), ("inst_start", "inst_end", "instrumental")):
        if opts[b] and opts[b] < opts[a] + 0.1:
            raise DuckError(f"The end of the {label} must be after its start.")
    opts["clean_voice"] = bool(data.get("clean_voice", True))
    opts["reduce_noise"] = bool(data.get("reduce_noise", False))
    return opts


# ---------- reading audio ----------

def decode(path, label, sr=SR, channels=2, start=0.0, end=0.0, filters=None):
    """Read an audio file as float32 samples, optionally trimmed and filtered."""
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error"]
    if start > 0:
        cmd += ["-ss", f"{start:.3f}"]
    if end > start:
        cmd += ["-t", f"{end - start:.3f}"]
    cmd += ["-i", str(path), "-vn"]
    if filters:
        cmd += ["-af", filters]
    cmd += ["-f", "f32le", "-ac", str(channels), "-ar", str(sr), "pipe:1"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0 or len(r.stdout) < 4 * channels * sr // 10:
        raise DuckError(f"Couldn't read the {label}. Try another file, or check that the trim is inside it.")
    a = np.frombuffer(r.stdout, dtype=np.float32)
    return a[: len(a) // channels * channels].reshape(-1, channels).copy()


def voice_filters(opts):
    chain = []
    if opts["reduce_noise"]:
        chain.append("afftdn=nr=12:nf=-40")
    if opts["clean_voice"]:
        chain.append("highpass=f=80")  # removes rumble and plosive thumps
        chain.append("acompressor=threshold=0.125:ratio=3:attack=10:release=150:makeup=2")  # evens out volume
    return ",".join(chain) or None


# ---------- finding speech ----------

def _runs(mask):
    d = np.diff(np.concatenate(([0], mask.astype(np.int8), [0])))
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


def energy_vad(x, sr=16000):
    """Simple fallback detector based on loudness. Returns [(start_s, end_s), ...]."""
    hop = sr // 50  # 20 ms frames
    n = len(x) // hop
    if n < 5:
        return []
    frames = x[: n * hop].reshape(n, hop)
    db = 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-9)
    floor, peak = np.percentile(db, 10), np.percentile(db, 95)
    if peak - floor < 6:  # nothing stands out from the background
        return []
    active = db > floor + 0.3 * (peak - floor)
    merged = []
    for a, b in _runs(active):
        if merged and a - merged[-1][1] <= 6:  # close gaps shorter than 120 ms
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [(a * 0.02, b * 0.02) for a, b in merged if b - a >= 5]  # ignore blips under 100 ms


def detect_speech(path, opts):
    """Find where the voice is speaking. Returns (segments, detector_name)."""
    audio = decode(path, "voice recording", sr=16000, channels=1,
                   start=opts["vocal_start"], end=opts["vocal_end"], filters=voice_filters(opts))[:, 0]
    try:
        import torch
        from silero_vad import get_speech_timestamps, load_silero_vad
        stamps = get_speech_timestamps(
            torch.from_numpy(audio), load_silero_vad(), sampling_rate=16000, return_seconds=True,
            min_speech_duration_ms=150, min_silence_duration_ms=100, speech_pad_ms=60)
        return [(t["start"], t["end"]) for t in stamps], "Silero"
    except Exception as e:  # not installed, or failed: use the simple detector
        print("Silero speech detection unavailable, using the simple detector:", e)
        return energy_vad(audio), "basic"


# ---------- the volume curve ----------

def duck_curve(segments, total_seconds, opts):
    """Music gain (1.0 = full volume) at CONTROL_SR points per second."""
    n = int(total_seconds * CONTROL_SR) + 2
    ducked = 10 ** (-opts["depth_db"] / 20)
    look, hold = opts["lookahead_ms"] / 1000, opts["hold_ms"] / 1000
    spans = sorted((max(0.0, a + opts["offset"] - look), b + opts["offset"] + hold) for a, b in segments)
    merged = []
    for a, b in spans:  # phrases closer than the hold time become one ducked stretch
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    target = np.ones(n)
    for a, b in merged:
        target[int(a * CONTROL_SR): int(b * CONTROL_SR) + 1] = ducked
    # smooth: fall quickly (fade down), recover slowly (fade up)
    k_down = 1 - math.exp(-3 * 1000 / (CONTROL_SR * opts["fade_down_ms"]))
    k_up = 1 - math.exp(-3 * 1000 / (CONTROL_SR * opts["fade_up_ms"]))
    out, cur = np.empty(n), 1.0
    for i, t in enumerate(target.tolist()):
        cur += (t - cur) * (k_down if t < cur else k_up)
        out[i] = cur
    return out


def apply_curve(music, curve):
    """Multiply the music by the curve, a few seconds at a time to save memory."""
    times = np.arange(len(curve)) / CONTROL_SR
    step = SR * 10
    for s in range(0, len(music), step):
        e = min(len(music), s + step)
        gain = np.interp(np.arange(s, e) / SR, times, curve).astype(np.float32)
        music[s:e] *= gain[:, None]


# ---------- mastering ----------

def master_to_mp3(mix, out_path, target_lufs, raw_path):
    """Normalise loudness to the target in two passes, limit peaks, and write a 320 kbps MP3."""
    mix.astype("<f4", copy=False).tofile(raw_path)
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    base = [exe, "-hide_banner", "-nostats", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", str(raw_path)]
    t = f"{target_lufs:g}"
    first = subprocess.run(base + ["-af", f"loudnorm=I={t}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True, errors="replace")
    limiter = "alimiter=limit=0.95:level=disabled"
    chain = limiter
    found = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", first.stderr, re.S)
    if found:
        m = json.loads(found[-1])
        keys = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
        if all(math.isfinite(_num(m.get(k), math.nan)) for k in keys):
            chain = (f"loudnorm=I={t}:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
                     f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
                     f":offset={m['target_offset']}:linear=true,{limiter}")
    r = subprocess.run(base + ["-af", chain, "-ar", str(SR), "-b:a", "320k", str(out_path)],
                       capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        print(r.stderr)
        raise DuckError("Couldn't create the MP3. Check the server window for details.")


# ---------- the whole job ----------

def process(vocal_path, inst_path, opts, out_path, progress):
    """Duck the instrumental under the voice and write the MP3. Returns facts about the result."""
    limit = MAX_DUCK_MINUTES * 60
    progress("Reading your files")
    voice = decode(vocal_path, "voice recording", start=opts["vocal_start"], end=opts["vocal_end"],
                   filters=voice_filters(opts))
    music_in = decode(inst_path, "instrumental", start=opts["inst_start"], end=opts["inst_end"])
    offset = int(round(opts["offset"] * SR))
    total = max(len(music_in), offset + len(voice))
    if total / SR > limit:
        raise DuckError(f"The finished mix would be {total / SR / 60:.1f} minutes. The limit is {MAX_DUCK_MINUTES} minutes. "
                        "Trim the files or move the voice earlier.")

    progress("Finding where you speak")
    segments, detector = detect_speech(vocal_path, opts)
    if not segments:
        raise DuckError("No speech was found in the voice recording. Check the file, the trim, and that it isn't silent.")

    progress("Ducking the music")
    music = np.zeros((total, 2), dtype=np.float32)
    music[: len(music_in)] = music_in
    del music_in
    apply_curve(music, duck_curve(segments, total / SR, opts))

    progress("Mixing")
    music *= 10 ** (opts["music_db"] / 20)
    music[offset: offset + len(voice)] += voice * np.float32(10 ** (opts["voice_db"] / 20))
    del voice

    progress("Setting the loudness and creating the MP3")
    master_to_mp3(music, out_path, opts["target_lufs"], out_path.with_suffix(".raw"))
    out_path.with_suffix(".raw").unlink(missing_ok=True)
    return {"seconds": round(total / SR, 1), "phrases": len(segments), "detector": detector}
