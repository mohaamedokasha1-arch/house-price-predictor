"""Train and export the model artifacts required by the FastAPI service.

Run from anywhere inside the repository:

    python scripts/train_model.py

The script intentionally mirrors the preprocessing contract in
``backend/app/services/preprocessing.py`` and writes:

* ``models/house_price.pkl``
* ``models/locations.json``
* ``models/metrics.json``
* ``models/feature_columns.json``
* ``frontend/src/data/locations.json``
"""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "house_prices.csv"
MODELS_DIR = ROOT / "models"
FRONTEND_LOCATIONS_PATH = ROOT / "frontend" / "src" / "data" / "locations.json"

SQFT_PER_SQM = 10.764
LAC = 100_000.0
CR = 10_000_000.0
RANDOM_STATE = 42
FEATURE_COLUMNS = [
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
NUMERIC_FEATURES = [
    "total_sqft",
    "carpet_sqft",
    "floor_number",
    "total_floors",
    "bathrooms",
    "balcony",
    "car_parking",
]
CATEGORICAL_FEATURES = ["location", "size", "furnishingstatus"]
FLOOR_WORDS = {
    "ground": 0,
    "basement": -1,
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
}


def parse_amount(value: Any) -> float:
    """Convert Lac/Cr/Rupee price values to a float, or NaN when invalid."""
    if pd.isna(value):
        return float("nan")
    if isinstance(value, (int, float, np.number)):
        return float(value)

    text = (
        str(value)
        .strip()
        .lower()
        .replace("₹", " ")
        .replace("inr", " ")
        .replace("rs", " ")
        .replace(",", "")
        .replace("`", "")
    )
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return float("nan")

    numeric = re.sub(r"[^0-9.]", "", text)
    if not numeric:
        return float("nan")
    if "cr" in text:
        return float(numeric) * CR
    if "lac" in text or "lakh" in text:
        return float(numeric) * LAC
    try:
        return float(text)
    except ValueError:
        return float("nan")


def parse_total_sqft(value: Any) -> float:
    """Parse a number or convert a range such as ``1100 - 1300`` to its midpoint."""
    if pd.isna(value):
        return float("nan")
    if isinstance(value, (int, float, np.number)):
        return float(value)

    text = str(value).strip().lower().replace(",", "")
    match = re.match(r"^([0-9.]+)\s*-\s*([0-9.]+)$", text)
    if match:
        return (float(match.group(1)) + float(match.group(2))) / 2.0
    try:
        return float(text)
    except ValueError:
        return float("nan")


def parse_floor(value: Any) -> tuple[float, float]:
    """Extract the current floor and total floors from the dataset's text values."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return float("nan"), float("nan")

    text = re.sub(
        r"\s+", " ", str(value).strip().lower().replace("floor", " ")
    ).strip()
    if not text:
        return float("nan"), float("nan")

    match = re.search(r"(\d+)\s*(?:out\s*of|of|/)\s*(\d+)", text)
    if match:
        return float(match.group(1)), float(match.group(2))

    first_word = text.split()[0]
    if first_word in FLOOR_WORDS:
        return float(FLOOR_WORDS[first_word]), float("nan")

    match = re.search(r"(\d+)", text)
    if match:
        return float(match.group(1)), float("nan")
    return float("nan"), float("nan")


def clean_dataset(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Return the model-ready dataset and its top 50 location labels."""
    frame = raw.copy()
    frame["price"] = frame["price"].map(parse_amount)
    frame = frame.dropna(subset=["price"])
    frame = frame[frame["price"] >= 5 * LAC].copy()

    frame["total_sqft"] = frame["total_sqft"].map(parse_total_sqft)
    frame["carpet_sqft"] = pd.to_numeric(
        frame["carpet_area"], errors="coerce"
    ) * SQFT_PER_SQM

    floor_parts = frame["floor"].map(parse_floor)
    frame["floor_number"] = floor_parts.map(lambda item: item[0])
    frame["total_floors"] = floor_parts.map(lambda item: item[1])

    frame["size"] = frame["size"].fillna("UNKNOWN").astype(str).str.strip().str.upper()
    frame["furnishingstatus"] = (
        frame["furnishingstatus"].fillna("Unfurnished").astype(str).str.strip()
    )
    frame["location"] = frame["location"].fillna("other").astype(str).str.strip()

    for column in ["bathrooms", "balcony", "car_parking", "total_floors"]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
        frame[column] = frame[column].fillna(frame[column].median())

    top_locations = frame["location"].value_counts().head(50).index.tolist()
    frame["location"] = np.where(
        frame["location"].isin(top_locations), frame["location"], "other"
    )

    frame = frame.dropna(subset=["total_sqft"])
    frame = frame[frame["total_sqft"] > 0].copy()
    frame["price_per_sqft"] = frame["price"] / frame["total_sqft"]
    low, high = frame["price_per_sqft"].quantile([0.01, 0.99])
    frame = frame[frame["price_per_sqft"].between(low, high)].copy()

    return frame[FEATURE_COLUMNS + ["price"]].reset_index(drop=True), top_locations


def build_pipeline() -> Pipeline:
    """Create the exact sklearn pipeline persisted for production inference."""
    numeric_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore")),
        ]
    )
    preprocessor = ColumnTransformer(
        transformers=[
            ("num", numeric_transformer, NUMERIC_FEATURES),
            ("cat", categorical_transformer, CATEGORICAL_FEATURES),
        ]
    )
    return Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            (
                "regressor",
                RandomForestRegressor(
                    # Keep the deployment artifact and runtime memory modest
                    # while preserving the model's predictive quality.
                    n_estimators=150,
                    max_depth=24,
                    max_features="sqrt",
                    random_state=RANDOM_STATE,
                    n_jobs=-1,
                ),
            ),
        ]
    )


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def main() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Dataset not found at {DATA_PATH}. Run: python data/generate_sample_data.py"
        )

    raw = pd.read_csv(DATA_PATH)
    frame, top_locations = clean_dataset(raw)
    x = frame[FEATURE_COLUMNS]
    y = frame["price"]
    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.2, random_state=RANDOM_STATE
    )

    evaluation_pipeline = build_pipeline()
    evaluation_pipeline.fit(x_train, np.log1p(y_train))
    predictions = np.expm1(evaluation_pipeline.predict(x_test))
    metrics = {
        "best_model": "Random Forest",
        "mae": round(float(mean_absolute_error(y_test, predictions)), 2),
        "rmse": round(float(np.sqrt(mean_squared_error(y_test, predictions))), 2),
        "r2": round(float(r2_score(y_test, predictions)), 4),
        "n_train": int(len(x_train)),
        "n_test": int(len(x_test)),
        "n_total": int(len(frame)),
        "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "features": FEATURE_COLUMNS,
    }

    production_pipeline = build_pipeline()
    production_pipeline.fit(x, np.log1p(y))

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model_path = MODELS_DIR / "house_price.pkl"
    joblib.dump(production_pipeline, model_path, compress=3)

    locations_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "other_label": "other",
        "top_50": top_locations,
    }
    write_json(MODELS_DIR / "locations.json", locations_payload)
    write_json(FRONTEND_LOCATIONS_PATH, locations_payload)
    write_json(
        MODELS_DIR / "feature_columns.json",
        {"features": FEATURE_COLUMNS, "target": "price"},
    )
    write_json(MODELS_DIR / "metrics.json", metrics)

    print(f"Training rows: {len(frame):,}")
    print(f"R²: {metrics['r2']:.4f} | MAE: ₹{metrics['mae']:,.0f}")
    print(f"Model: {model_path} ({model_path.stat().st_size / 1_000_000:.2f} MB)")


if __name__ == "__main__":
    main()
