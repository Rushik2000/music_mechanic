# Music Mechanic (local)

## You need
- Python 3.10, 3.11 or 3.12
- FFmpeg on your PATH (Windows: `winget install ffmpeg`, macOS: `brew install ffmpeg`, Ubuntu: `sudo apt install ffmpeg`)

## Set up (once), inside this folder
    python -m venv .venv
    .venv\Scripts\activate          # Windows
    source .venv/bin/activate       # macOS / Linux
    pip install -r requirements.txt

## Run
    uvicorn app:app --host 127.0.0.1 --port 8000

Open http://127.0.0.1:8000

## Notes
- The first split downloads the model, so it needs internet.
- NVIDIA GPU on Windows: after installing, run
  `pip install torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cu121`
- Songs and stems are saved in `data/`. Delete it to free space.
- Restarting the server clears the song list.
- Exporting with sliders above 100% can clip (distort).

# music_mechanic
One app provides multiple features like vocal and instrument separator, YT link to mp3 downloader and many more coming soon.
