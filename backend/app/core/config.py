"""
config.py
=========
Application configuration using pydantic-settings.

All values can be overridden through environment variables or a `.env`
file placed in the `backend/` directory, e.g.:

    MODEL_PATH=/absolute/path/to/models/house_price.pkl
    CORS_ORIGINS=["http://localhost:5173","http://localhost:3000"]
"""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# config.py -> .../backend/app/core -> parents[2] == .../backend
BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",      # Vite dev server (frontend)
    "http://127.0.0.1:5173",
    "http://localhost:4173",      # Vite preview server
]


class Settings(BaseSettings):
    """Typed environment-backed settings for the API."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Application -------------------------------------------------------
    app_name: str = "House Price Prediction API"
    app_version: str = "1.0.0"
    app_description: str = (
        "Machine-learning microservice that predicts Indian residential house "
        "prices (in ₹) from location, size, area, floor and amenity features."
    )

    # --- Model artifacts ----------------------------------------------------
    model_path: Path = REPO_ROOT / "models" / "house_price.pkl"
    locations_path: Path = REPO_ROOT / "models" / "locations.json"
    metrics_path: Path = REPO_ROOT / "models" / "metrics.json"
    feature_columns_path: Path = REPO_ROOT / "models" / "feature_columns.json"

    # --- CORS ----------------------------------------------------------------
    cors_origins: list[str] = DEFAULT_CORS_ORIGINS
    # Additional safety net: allow ANY workspace preview tunnel origin
    # (e.g. https://5173-<sandbox>.e2b.app) so the live preview keeps working
    # even when the sandbox id changes between sessions.
    cors_origin_regex: str = r"https?://\d+-[a-z0-9-]+\.e2b\.app"

    # --- Inference -----------------------------------------------------------
    sqft_per_sqm: float = 10.764  # 1 square metre ≈ 10.764 sqft
    lac: float = 100_000.0        # 1 Lac = 100,000 INR
    cr: float = 10_000_000.0      # 1 Cr = 10,000,000 INR


settings = Settings()
