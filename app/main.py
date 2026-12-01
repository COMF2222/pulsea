from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.api import router
from app.database import init_db


def create_app(*, init_database: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        if init_database:
            init_db()
        yield

    application = FastAPI(
        title="Pulsea API",
        description="API абонементов и посещений фитнес-клуба.",
        version=__version__,
        lifespan=lifespan,
    )
    application.include_router(router)
    return application


app = create_app()
