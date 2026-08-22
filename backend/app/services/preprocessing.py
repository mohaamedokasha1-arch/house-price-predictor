"""
services/preprocessing.py
=========================
Turns a validated `PredictionRequest` into a single-row pandas DataFrame that
matches — column for column, in the exact same order — the feature matrix the
model pipeline was trained on (see `models/feature_columns.json`).

These parsers are intentionally kept in sync with the ones used inside
`notebooks/house_price_model.ipynb` (Section 2.3):

* floor strings:  'Ground' -> (0, NaN), 'Basement' -> (-1, NaN),
                  '2 out of 5' -> (2, 5), '1st' -> (1, NaN)
* total_sqft:     numeric only (the notebook also resolves '1100 - 1300' ranges)
* carpet area:    square metres -> sqft with 1 sqm = 10.764 sqft
* location:       unknown locations are bucketed to 'other' exactly like the
                  top-50 grouping done at training time
"""

from __future__ import annotations

import math
import re
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from app.core.config import settings
from app.schemas.prediction import PredictionRequest

# Feature columns in the exact order used during training
FEATURE_COLUMNS: List[str] = [
    "location",
    "size",
    "furnishingstatus",
    "total_sqft",
    "carpet_sqft",
    "floor_number",
    "total_floors",
    "bathrooms",
    "balcony",
    "car_parking",
]

FLOOR_WORDS: Dict[str, int] = {
    "ground": 0,
    "basement": -1,
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
}


def parse_floor(text: Optional[str]) -> Tuple[float, float]:
    """Mirror of the notebook's `parse_floor`.

    Returns (floor_number, total_floors) with NaN where unknown.
    """
    if not text or (isinstance(text, float) and math.isnan(text)):
        return float("nan"), float("nan")
    s = re.sub(r"\s+", " ", str(text).strip().lower().replace("floor", " ")).strip()
    if not s:
        return float("nan"), float("nan")
    # '2 out of 5' / '2 of 5' / '2 / 5'
    m = re.search(r"(\d+)\s*(?:out\s*of|of|/)\s*(\d+)", s)
    if m:
        return float(m.group(1)), float(m.group(2))
    first = s.split()[0]
    if first in FLOOR_WORDS:
        return float(FLOOR_WORDS[first]), float("nan")
    m = re.search(r"(\d+)", s)
    if m:
        return float(m.group(1)), float("nan")
    return float("nan"), float("nan")


def build_feature_frame(
    request: PredictionRequest,
    top_locations: Sequence[str],
) -> pd.DataFrame:
    """Build the single-row feature DataFrame expected by the model pipeline.

    Args:
        request: validated prediction payload.
        top_locations: the top-50 location names from `models/locations.json`.
                      Any location not in this list is bucketed to 'other',
                      exactly as during training.
    """
    top_set = set(top_locations)

    # Unknown / unlisted location -> 'other' bucket (training-time behaviour)
    location: str = request.location if request.location in top_set else "other"

    # Floor string extraction
    floor_number, total_floors = parse_floor(request.floor)

    # Carpet area is supplied in sqm -> convert to sqft (1 sqm = 10.764 sqft)
    carpet_sqft = (
        float(request.carpet_area_sqm) * settings.sqft_per_sqm
        if request.carpet_area_sqm is not None
        else float("nan")
    )

    row: Dict[str, object] = {
        "location": location,
        "size": request.size,
        "furnishingstatus": request.furnishingstatus,
        "total_sqft": float(request.total_sqft),
        "carpet_sqft": carpet_sqft,
        "floor_number": floor_number,
        "total_floors": total_floors,
        "bathrooms": float(request.bathrooms) if request.bathrooms is not None else float("nan"),
        "balcony": float(request.balcony) if request.balcony is not None else float("nan"),
        "car_parking": float(request.car_parking) if request.car_parking is not None else float("nan"),
    }

    frame = pd.DataFrame([row])
    # Guarantee exact column order & dtype compatibility with the training matrix
    frame = frame[FEATURE_COLUMNS]
    frame["total_sqft"] = pd.to_numeric(frame["total_sqft"], errors="coerce").astype(np.float64)
    frame["carpet_sqft"] = pd.to_numeric(frame["carpet_sqft"], errors="coerce").astype(np.float64)
    frame[["floor_number", "total_floors", "bathrooms", "balcony", "car_parking"]] = frame[
        ["floor_number", "total_floors", "bathrooms", "balcony", "car_parking"]
    ].astype(np.float64)
    return frame
