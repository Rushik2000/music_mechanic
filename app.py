"""Music Mechanic: starts the app. Each feature lives in backend/routes/."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import STATIC
from backend.jobs import clear_data
from backend.routes import ducking, mixer, songs, system, youtube


@asynccontextmanager
async def lifespan(app):
    clear_data()  # leftovers from a crash or a force-closed window
    yield
    clear_data()  # normal stop with Ctrl+C


app = FastAPI(lifespan=lifespan)

# Add new features here: create backend/routes/<feature>.py and include its router.
for module in (system, songs, mixer, youtube, ducking):
    app.include_router(module.router)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
