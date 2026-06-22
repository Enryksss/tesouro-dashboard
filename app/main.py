"""
Application factory — FastAPI + APScheduler para atualização periódica de dados.
"""

from __future__ import annotations
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.requests import Request
from fastapi.responses import HTMLResponse
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.api.routes import router
from app.core.config import get_settings
from app.services.data_fetcher import fetch_macro_indicadores, fetch_titulos

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)
settings = get_settings()

scheduler = AsyncIOScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Iniciando Tesouro Direto Dashboard...")

    # Warm-up do cache na inicialização
    await fetch_macro_indicadores()
    await fetch_titulos()

    # Atualização periódica via APScheduler
    scheduler.add_job(
        fetch_macro_indicadores,
        "interval",
        minutes=settings.DATA_REFRESH_MINUTES,
        id="macro_refresh",
    )
    scheduler.add_job(
        fetch_titulos,
        "interval",
        minutes=settings.DATA_REFRESH_MINUTES,
        id="titulos_refresh",
    )
    scheduler.start()
    logger.info("Scheduler iniciado — refresh a cada %d min.", settings.DATA_REFRESH_MINUTES)

    yield

    scheduler.shutdown()
    logger.info("Scheduler encerrado.")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Tesouro Direto Dashboard",
        description="API de análise de títulos públicos federais brasileiros",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(router)

    # Servir frontend estático
    app.mount("/static", StaticFiles(directory="frontend/static"), name="static")
    templates = Jinja2Templates(directory="frontend/templates")

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request):
        return templates.TemplateResponse("index.html", {"request": request})

    return app
