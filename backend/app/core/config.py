"""Environment-backed configuration for the FastAPI application."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# config.py -> backend/app/core/config.py
BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Typed settings loaded from process variables or ``backend/.env``."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "House Price Prediction API"
    app_version: str = "1.0.0"
    app_description: str = (
        "Machine-learning microservice that predicts Indian residential house "
        "prices (in ₹) from location, size, area, floor and amenity features."
    )

    # Absolute defaults are derived from this file, not the process working
    # directory. They therefore work from the repo root, backend/, and Render.
    model_path: Path = REPO_ROOT / "models" / "house_price.pkl"
    locations_path: Path = REPO_ROOT / "models" / "locations.json"
    metrics_path: Path = REPO_ROOT / "models" / "metrics.json"
    feature_columns_path: Path = REPO_ROOT / "models" / "feature_columns.json"

    # This API is public and does not use cookies, so wildcard CORS is a safe,
    # deployment-friendly default. Production owners can replace it with a JSON
    # list of exact frontend origins through CORS_ORIGINS.
    # Example: CORS_ORIGINS='["https://my-app.vercel.app"]'
    cors_origins: list[str] = ["*"]
    cors_origin_regex: str | None = None

    sqft_per_sqm: float = 10.764
    lac: float = 100_000.0
    cr: float = 10_000_000.0


settings = Settings()
