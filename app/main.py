import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.database import init_db
from app.auth import router as auth_router
from app.monitors import router as monitors_router
from app.status_page import router as status_router
from app.billing import router as billing_router
from app.api import router as api_router
from app.checker import run_scheduler

logging.basicConfig(level=getattr(logging, settings.LOG_LEVEL, logging.INFO))
logger = logging.getLogger(__name__)

scheduler_task = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    global scheduler_task
    scheduler_task = asyncio.create_task(run_scheduler())
    logger.info("StatusPing started")
    yield
    if scheduler_task:
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass
    logger.info("StatusPing stopped")


app = FastAPI(title="StatusPing", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="app/templates")
app.state.templates = templates

app.include_router(auth_router)
app.include_router(monitors_router)
app.include_router(status_router)
app.include_router(billing_router)
app.include_router(api_router)


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})
