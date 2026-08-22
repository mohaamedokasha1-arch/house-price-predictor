"""FastAPI entrypoint for the house-price prediction service.

Local command (from ``backend/``):

    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

Production hosts should use the start command in ``render.yaml``.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import prediction
from app.core.config import settings
from app.services.inference import model_service

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load the model once at startup and release it at shutdown."""
    model_service.load()
    yield
    model_service.unload()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=settings.app_description,
    lifespan=lifespan,
    # Trailing-slash 307/301 redirects can be flattened to GET by some
    # proxies (including certain Vercel rewrite paths) and then 405.
    redirect_slashes=False,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.cors_origin_regex,
    # The public prediction API has no cookie-based authentication. Keeping
    # credentials disabled allows standards-compliant wildcard CORS.
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)

app.include_router(prediction.router)
