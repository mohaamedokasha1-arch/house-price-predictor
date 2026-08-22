"""
services/inference.py
=====================
Singleton model service: loads the fitted `joblib` pipeline once at application
startup (via the FastAPI lifespan), exposes prediction logic that inverts the
log-target with `np.expm1`, and serves the auxiliary metadata (top locations,
metrics, feature columns) needed by the API and its consumers.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd

from app.core.config import settings

logger = logging.getLogger("uvicorn.error")


class ModelService:
    """Loads and wraps the exported sklearn pipeline (house_price.pkl)."""

    def __init__(self) -> None:
        self._pipeline: Optional[Any] = None
        self._top_locations: List[str] = []
        self._metrics: Dict[str, Any] = {}
        self._feature_columns: List[str] = []
        self._loaded_at: Optional[float] = None

    # ------------------------------------------------------------------ load

    def load(self) -> None:
        """Load the .pkl pipeline + JSON metadata. Called once from lifespan."""
        model_path: Path = settings.model_path
        if not model_path.exists():
            raise FileNotFoundError(
                f"Model artifact not found at {model_path}. Run the training "
                "notebook (Phase 2) first: `jupyter nbconvert --to notebook "
                "--execute --inplace notebooks/house_price_model.ipynb`."
            )
        self._pipeline = joblib.load(model_path)
        self._top_locations = self._load_json_list(settings.locations_path, "top_50")
        self._metrics = self._load_json_object(settings.metrics_path)
        feats = self._load_json_object(settings.feature_columns_path)
        self._feature_columns = list(feats.get("features", []))
        self._loaded_at = time.time()
        logger.info(
            "Model loaded: %s | R²=%.4f | MAE=₹%s | features=%d",
            self.model_name,
            self.r2_score or 0.0,
            f"{self.metrics.get('mae', 0.0):,.0f}",
            len(self._feature_columns),
        )

    def unload(self) -> None:
        """Release references; called once from lifespan shutdown."""
        self._pipeline = None
        self._loaded_at = None

    def _load_json_object(self, path: Path) -> Dict[str, Any]:
        if not path.exists():
            return {}
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def _load_json_list(self, path: Path, key: str) -> List[str]:
        data = self._load_json_object(path)
        return list(data.get(key, [])) if isinstance(data.get(key), list) else []

    # ---------------------------------------------------------------- state

    @property
    def is_loaded(self) -> bool:
        return self._pipeline is not None

    @property
    def model_name(self) -> str:
        return str(self._metrics.get("best_model", "unknown"))

    @property
    def r2_score(self) -> Optional[float]:
        return self._metrics.get("r2")

    @property
    def trained_at(self) -> Optional[str]:
        return self._metrics.get("trained_at")

    @property
    def metrics(self) -> Dict[str, Any]:
        return self._metrics

    @property
    def top_locations(self) -> List[str]:
        return self._top_locations

    @property
    def feature_columns(self) -> List[str]:
        return self._feature_columns

    @property
    def loaded_at(self) -> Optional[float]:
        return self._loaded_at

    # ------------------------------------------------------------- predict

    def predict(self, feature_frame: pd.DataFrame) -> float:
        """Predict for a single-row DataFrame and invert the log target.

        The pipeline was trained on `np.log1p(y)`, so raw model output (in
        log space) is exponentiated with `np.expm1` back to Indian Rupees.
        """
        if not self.is_loaded:
            raise RuntimeError("Model is not loaded. Call ModelService.load() first.")
        if self._feature_columns and list(feature_frame.columns) != self._feature_columns:
            raise ValueError(
                f"Feature-frame column mismatch.\nExpected: {self._feature_columns}\n"
                f"Received: {list(feature_frame.columns)}"
            )
        y_pred_log = self._pipeline.predict(feature_frame)  # log1p space
        y_pred = float(np.expm1(y_pred_log)[0])             # real Rupees
        return max(0.0, y_pred)


def format_inr(amount: float) -> str:
    """Format a Rupee amount in Indian digit grouping: 6938498 -> '₹ 69,38,498'."""
    return "₹ {:,.0f}".format(float(amount))


# Singleton shared across the app (import once, use everywhere)
model_service = ModelService()
