"""
api/routes/prediction.py
========================
Route handlers:

* `POST /predict` — validate payload, build the single-row feature frame,
  run inference and return the predicted price (₹).
* `GET  /health`  — liveness/readiness probe (model loaded? metrics? uptime).
* `GET  /`        — service banner (endpoint discovery).
"""

from __future__ import annotations

import time

from fastapi import APIRouter, HTTPException, status

from app.core.config import settings
from app.schemas.prediction import HealthResponse, PredictionRequest, PredictionResponse
from app.services.inference import format_inr, model_service
from app.services.preprocessing import build_feature_frame

router = APIRouter(tags=["prediction"])


@router.get("/", summary="Service banner")
def root() -> dict:
    """Small discovery endpoint: tells clients the API is up and where to look."""
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "endpoints": ["POST /predict", "GET /health"],
    }


@router.api_route(
    "/predict",
    methods=["POST"],
    response_model=PredictionResponse,
    status_code=status.HTTP_200_OK,
    summary="Predict house price",
    description=(
        "Predicts the price (in Indian Rupees) of a residential property from "
        "location, size, furnishing status, areas, floor information and "
        "amenities. The model was trained on log1p(price); predictions are "
        "inverted with np.expm1. GET is not allowed (405)."
    ),
)
@router.api_route(
    "/predict/",
    methods=["POST"],
    response_model=PredictionResponse,
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def predict(request: PredictionRequest) -> PredictionResponse:
    """Validate → preprocess → infer → format the prediction response."""
    if not model_service.is_loaded:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model is not loaded. The service is still starting up.",
        )

    try:
        feature_frame = build_feature_frame(request, model_service.top_locations)
        predicted_price = model_service.predict(feature_frame)
    except ValueError as exc:  # feature-frame or pipeline contract issue
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Could not preprocess the request: {exc}",
        ) from exc
    except Exception as exc:  # unexpected inference failure
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Inference failed: {exc}",
        ) from exc

    return PredictionResponse(
        predicted_price=predicted_price,
        formatted_price=format_inr(predicted_price),
        model=model_service.model_name,
        r2_score=model_service.r2_score,
        trained_at=model_service.trained_at,
    )


@router.get("/health", response_model=HealthResponse, summary="Health check")
@router.get("/health/", response_model=HealthResponse, include_in_schema=False)
def health() -> HealthResponse:
    """Readiness probe used by the frontend / load balancers."""
    uptime = (
        round(time.time() - model_service.loaded_at, 1)
        if model_service.loaded_at is not None
        else None
    )
    return HealthResponse(
        status="healthy" if model_service.is_loaded else "degraded",
        model_loaded=model_service.is_loaded,
        model=model_service.model_name if model_service.is_loaded else None,
        r2_score=model_service.r2_score,
        trained_at=model_service.trained_at,
        version=settings.app_version,
        uptime_seconds=uptime,
    )
