"""
main.py
=======
FastAPI application entrypoint for the House Price Prediction microservice.

* The fitted model pipeline (`models/house_price.pkl`) and its metadata JSONs
  are loaded exactly ONCE at startup through the `lifespan` handler.
* CORS is enabled for the Vite dev server (http://localhost:5173) plus the
  preview server, so the React frontend can call the API from the browser.
* Routers: `POST /predict`, `GET /health`, `GET /`.

Run locally:
    cd backend
    uvicorn app.main:app --reload --port 8000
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
    """Startup: load the trained model once. Shutdown: release it."""
    model_service.load()
    yield
    model_service.unload()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=settings.app_description,
    lifespan=lifespan,
)

# CORS — allow the React (Vite) dev server to call this API. The regex covers
# workspace preview tunnels (https://<port>-<sandbox>.e2b.app) dynamically.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,          # http://localhost:5173 (+ preview)
    allow_origin_regex=settings.cors_origin_regex,  # e.g. https://5173-<id>.e2b.app
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(prediction.router)
