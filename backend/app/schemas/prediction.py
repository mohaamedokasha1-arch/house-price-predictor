"""
schemas/prediction.py
=====================
Pydantic request/response contracts for the prediction endpoint.

`PredictionRequest` mirrors the raw feature columns the model pipeline was
trained on. Fields that are optional in the real dataset (`carpet_area_sqm`,
`bathrooms`, `balcony`, `car_parking`) may be omitted — they are imputed with
the training-set medians inside the pipeline.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator

# Canonical furnishing values the model was trained on
FURNISHING_VALUES = {
    "furnished": "Furnished",
    "semi-furnished": "Semi-Furnished",
    "semi furnished": "Semi-Furnished",
    "unfurnished": "Unfurnished",
}


class PredictionRequest(BaseModel):
    """Input payload for POST /predict."""

    location: str = Field(..., min_length=1, max_length=80, examples=["Whitefield"])
    size: str = Field(..., min_length=1, max_length=20, examples=["2 BHK"])
    furnishingstatus: str = Field(..., min_length=1, max_length=20, examples=["Semi-Furnished"])
    total_sqft: float = Field(..., gt=0.0, le=1_000_000.0, examples=[1200.0],
                              description="Total built-up area in square feet")
    carpet_area_sqm: Optional[float] = Field(
        None, ge=0.0, le=100_000.0, examples=[92.9],
        description="Carpet area in SQUARE METRES; converted to sqft (× 10.764). "
                    "Omit if unknown — the median carpet area is imputed.",
    )
    floor: str = Field(..., min_length=1, max_length=40, examples=["2 out of 5"],
                       description="e.g. 'Ground', 'Basement', '2 out of 5' or '4'")
    bathrooms: Optional[int] = Field(None, ge=0, le=50, examples=[2])
    balcony: Optional[int] = Field(None, ge=0, le=50, examples=[1])
    car_parking: Optional[int] = Field(None, ge=0, le=1, examples=[1],
                                       description="1 = parking available, 0 = not, omit = unknown")

    # --- Validators -----------------------------------------------------------

    @field_validator("location", mode="before")
    @classmethod
    def strip_location(cls, v: object) -> object:
        """Trim whitespace; keep the exact case used in locations.json."""
        if isinstance(v, str):
            v = v.strip()
            if not v:
                raise ValueError("location must not be blank")
        return v

    @field_validator("size", mode="before")
    @classmethod
    def normalize_size(cls, v: object) -> object:
        """Normalise to the canonical uppercase forms used in training.

        '2 bhk' / '2 Bedroom' -> '2 BHK' / '2 BEDROOM'; 'studio' -> 'STUDIO'.
        """
        if isinstance(v, str):
            v = " ".join(v.strip().upper().split())
            if "BHK" in v and len(v.split()) == 2 and v.split()[0].isdigit():
                return v
            if "BEDROOM" in v:
                return v
            if v.endswith(" RK") and v.split()[0].isdigit():
                return v
            if v == "STUDIO":
                return v
            raise ValueError("size must look like '2 BHK', '3 BEDROOM', '1 RK' or 'STUDIO'")
        return v

    @field_validator("furnishingstatus", mode="before")
    @classmethod
    def normalize_furnishing(cls, v: object) -> object:
        """Case-insensitive normalisation to the canonical training values."""
        if isinstance(v, str):
            key = " ".join(v.strip().lower().split())
            if key in FURNISHING_VALUES:
                return FURNISHING_VALUES[key]
            raise ValueError(
                "furnishingstatus must be one of: 'Furnished', 'Semi-Furnished', 'Unfurnished'"
            )
        return v

    @field_validator("floor", mode="before")
    @classmethod
    def strip_floor(cls, v: object) -> object:
        if isinstance(v, str):
            v = " ".join(v.strip().split())
            if not v:
                raise ValueError("floor must not be blank")
        return v


class PredictionResponse(BaseModel):
    """Response payload for POST /predict."""

    request_id: str = Field(default_factory=lambda: uuid4().hex, description="Unique request id")
    predicted_price: float = Field(..., description="Predicted house price in Indian Rupees (₹)")
    formatted_price: str = Field(..., description="Indian-formatted price, e.g. '₹ 69,38,498'")
    currency: str = Field("INR", description="ISO 4217 currency code")
    model: str = Field(..., description="Name of the model that produced the prediction")
    r2_score: Optional[float] = Field(None, description="Test-set R² of the deployed model")
    trained_at: Optional[str] = Field(None, description="UTC timestamp when the model was trained")
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class HealthResponse(BaseModel):
    """Response payload for GET /health."""

    status: str
    model_loaded: bool
    model: Optional[str] = None
    r2_score: Optional[float] = None
    trained_at: Optional[str] = None
    version: Optional[str] = None
    uptime_seconds: Optional[float] = None
