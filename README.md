# Music Mechanic
 
One app for several music tools. It runs locally on your computer.
 
## Features
- **Mixer:** upload a song and split it into vocals, drums, bass and other instruments
- Volume, mute and solo for each stem, plus one slider for all the music
- Download stems, the instrumental (no vocals) or your own mix as MP3
- Remove a song and its files
- **Coming soon:** YouTube link to MP3, profile, voiceover ducking
 
## You need
- Python 3.10, 3.11 or 3.12 (3.13 and newer won't work)
- FFmpeg on your PATH (Windows: `winget install ffmpeg`, macOS: `brew install ffmpeg`, Ubuntu: `sudo apt install ffmpeg`)
 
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
 
## Notes
- The first split downloads the model, so it needs internet.
- Splitting on a CPU can take several minutes.
- NVIDIA GPU on Windows:
 
      pip uninstall -y torch torchaudio
      pip install torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cu121
 
- Songs and stems are saved in `data/`. Use **Remove song**, or delete the folders inside it.
- Refreshing the page or restarting the server clears the current song from the screen; its files stay in `data/`.
- Exporting with sliders above 100% can clip (distort).
 