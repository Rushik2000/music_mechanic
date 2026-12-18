# Music Mechanic

One app for several music tools. It runs locally on your computer.

## Features
- **Mixer:** upload a song and split it into vocals, drums, bass and other instruments
- Volume, mute and solo for each stem, plus one slider for all the music
- Download stems, the instrumental (no vocals) or your own mix as MP3
- Remove a song and its files
- **YT - mp3:** paste a YouTube link (single video, up to 15 minutes), download the audio as MP3 or send it to the Mixer
- **Ducking:** add your voice recording and an instrumental, trim both, and get one MP3 where the music lowers whenever you speak
- **Coming soon:** profile

## Project structure

    music_mechanic/
      app.py                  starts the app and plugs in each feature
      run.bat                 double-click to start on Windows
      requirements.txt
      backend/
        config.py             limits and settings (upload size, video length)
        jobs.py               shared job tracking and cleanup
        audio.py              MP3 conversion
        ducking.py            speech detection, volume curve, mixing, loudness
        uploads.py            saving uploads with a size limit
        separation.py         splitting songs into stems (Demucs)
        routes/
          system.py           settings the page reads
          songs.py            job status and removal (shared)
          mixer.py            feature: Mixer
          youtube.py          feature: YouTube to MP3
          ducking.py          feature: Ducking
      static/
        index.html            the page
        css/style.css         styles
        js/common.js          shared helpers, downloads, tabs
        js/mixer.js           feature: Mixer
        js/youtube.js         feature: YouTube to MP3
        js/ducking.js         feature: Ducking
        js/main.js            page close cleanup

## Adding a feature
1. Create `backend/routes/<feature>.py` with a `router = APIRouter()` and your endpoints.
2. Add the module to the import and the list in `app.py`.
3. Create `static/js/<feature>.js` and add its `<script>` tag in `static/index.html` (before `main.js`).
4. Add its tab in the bottom bar and its section in `static/index.html`.
5. If it has download buttons, add their selectors with `downloadSelectors.push(...)`.

## You need
- Python 3.10, 3.11 or 3.12 (3.13 and newer won't work)
- FFmpeg on your PATH (Windows: `winget install ffmpeg`, macOS: `brew install ffmpeg`, Ubuntu: `sudo apt install ffmpeg`)
- Deno, for YouTube downloads (Windows: `winget install DenoLand.Deno`)

Only download content you own, that is licensed for it, or where the creator allows it. YouTube's terms restrict downloading.

## Set up (once), inside this folder
Windows:

    py -3.12 -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt

macOS / Linux:

    python3.12 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

## Run
On Windows, double-click `run.bat`.

Or, with the virtual environment active:

    python app.py

Then open http://127.0.0.1:8000. Press Ctrl+C to stop.

## Ducking
1. Add your voice recording and the instrumental. Press **Adjust** on either one and drag the two lines on its waveform to crop the start and end. **Preview** plays just the cropped part.
2. Under **Line them up**, press **Play together** to hear both at once. Drag the pink voice lane (or use the -1 s, -0.1 s, +0.1 s and +1 s buttons) until the voice fits the music. Click the blue lane to start playback from a different point.
3. Pick a style (Voiceover, Natural or Music-forward) and press **Duck it**.

The music starts lowering about 150 ms before you speak, stays low through short pauses, then fades back up. The finished mix is set to -14 LUFS (streaming loudness) with a peak limiter and saved as a 320 kbps MP3. Change the style's numbers under **Advanced**, or edit the presets in `backend/config.py`.

Speech is found with Silero VAD. If it can't be loaded, a simpler loudness-based detector is used instead and the result says which one ran. Files are limited to 50 MB each and the finished mix to 10 minutes (`MAX_DUCK_MINUTES` in `backend/config.py`).

## Notes
- The first split downloads the model, so it needs internet.
- Splitting on a CPU can take several minutes.
- Songs are limited to 50 MB. To change it, edit `MAX_UPLOAD_MB` in `app.py`.
- NVIDIA GPU on Windows:

      pip uninstall -y torch torchaudio
      pip install torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cu121

- Songs and stems are saved in `data/`. Use **Remove song** to delete one, or stop the app: everything in `data/` is deleted when the app stops or starts.
- Refreshing or closing the page clears the current song from the screen and deletes its files from `data/`.
- Adding a new song deletes the previous song's files first.
- Exporting with sliders above 100% can clip (distort).

## Troubleshooting

### The app won't start, or you see errors from installed packages
The virtual environment may be damaged, for example after a Git cleanup. It only holds installed packages, so you can safely rebuild it. In Command Prompt:

    cd /d "D:\Git projects\music_mechanic"
    deactivate
    rmdir /s /q .venv
    py -3.12 -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    python app.py

Change the folder in the first line if your project is somewhere else. If `deactivate` says it isn't recognized, ignore that and continue. The install takes a while because PyTorch is large.

Then check that Git is not tracking the environment. This should print nothing:

    git ls-files .venv

### "Could not find a version that satisfies the requirement torch==2.5.1"
You are on Python 3.13 or newer. Install Python 3.12 (`winget install -e --id Python.Python.3.12`), open a new Command Prompt and rebuild the environment with the steps above.

### "'source' is not recognized"
`source` is for macOS and Linux. On Windows, use `.venv\Scripts\activate`.

### YouTube conversion fails
YouTube changes often, so update the downloader and try again:

    pip install -U "yt-dlp[default]"

Also check that Deno is installed (`deno --version`) and restart the app after installing it. Private, age-restricted and region-blocked videos can't be downloaded.

### `pip install -r requirements.txt` fails on `silero-vad`
Delete the `silero-vad==5.1.2` line from `requirements.txt` and install again. Ducking still works with the simpler speech detector.
