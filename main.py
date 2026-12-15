from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
import uvicorn

from app.config import ROOT
from app.api.router.router import api_router
from app.api.utils.db_utils import initialize
from app.ui.router.router import ui_router


@asynccontextmanager
async def lifespan(app):
    initialize()
    yield


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "app/ui/static"), name="static")
app.include_router(api_router, prefix="/api")
app.include_router(ui_router)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
