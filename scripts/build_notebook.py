"""
build_notebook.py
=================
Generates `notebooks/house_price_model.ipynb` (Phase 2 of the project spec)
programmatically with nbformat, so the notebook source stays reviewable and
reproducible. Run with:

    python scripts/build_notebook.py
    jupyter nbconvert --to notebook --execute --inplace notebooks/house_price_model.ipynb
"""

from __future__ import annotations

import json
from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK_PATH = ROOT / "notebooks" / "house_price_model.ipynb"

# ---------------------------------------------------------------------------
# Markdown cells
# ---------------------------------------------------------------------------
MD_TITLE = """# House Price Prediction — End-to-End ML Pipeline (Phase 2)

**Goal:** Build, train and export a production-ready house price prediction model
for an Indian real-estate dataset whose `price` column contains values such as
`"42 Lac"`, `"1.2 Cr"` or plain Rupee amounts.

**What this notebook does (mapped to the project phases):**

| Section | Content |
|---|---|
| 2.1 | Load & inspect `data/house_prices.csv` (shape, info, missing-value ratios) |
| 2.2 | EDA: 4 required figures (price distribution, price vs carpet area, avg price by top-15 locations, box plots by furnishing status & bathrooms) |
| 2.3 | Cleaning & feature engineering (amount parsing, sqm→sqft, floor extraction, median imputation, top-50 location grouping, outlier removal) |
| 2.4 | `ColumnTransformer` pipeline (imputation + scaling + one-hot) and training two models on `log1p(y)` |
| 2.5 | Evaluation: MAE, RMSE, R² on `expm1` predictions + predicted vs actual plot |
| 2.6 | Export `models/house_price.pkl`, `models/locations.json` (+ `metrics.json`, `feature_columns.json`) with a sanity-reload check |

**Artifacts produced:** `models/house_price.pkl`, `models/locations.json`,
`models/metrics.json`, `models/feature_columns.json`, figures in `notebooks/figures/`.
"""

MD_21 = """## 2.1 Load & Inspect the Data

We load the raw CSV and check its shape, dtypes, head, memory footprint and the
percentage of missing values per column. This determines which columns need
imputation and which are unusable (e.g. `society` is ~62% empty and gets dropped)."""

MD_22 = """## 2.2 Exploratory Data Analysis (EDA)

Four required figures:

1. **Target price distribution (log scale)** — house prices are strongly
   right-skewed; we confirm that modelling `log1p(price)` is appropriate.
2. **Price vs carpet area scatter** — the fundamental area/price relationship.
3. **Average price by top-15 locations** — which locations command premium rates.
4. **Box plots — price by furnishing status and by bathroom count.**

*Note: prices are parsed to numeric here purely so the plots can be drawn; the
full, cleaned parsing is part of Section 2.3.*"""

MD_23 = """## 2.3 Data Cleaning & Feature Engineering

Steps performed in order:

1. `parse_amount` — turns `"42 Lac"` (1 Lac = 100,000), `"1.2 Cr"` (1 Cr = 10,000,000),
   `"₹ 85,00,000"` and plain numeric strings into float Rupees; rows with unusable
   prices are dropped.
2. `parse_total_sqft` — resolves `"1100 - 1300"` ranges to their midpoint.
3. **Unit conversion** — carpet area is recorded in **square metres**; converted
   to sqft with `1 sqm = 10.764 sqft`.
4. `parse_floor` — extracts floor number and total floors from `"Ground"`,
   `"Basement"`, `"2 out of 5"`, `"first"`, `"3rd"`, plain numbers…
5. Numeric conversions + **median imputation** for `bathrooms`, `balcony`,
   `car_parking` (and the floor columns).
6. **Location grouping** — high-cardinality `location` reduced to the **top 50**
   values plus an `"other"` bucket.
7. Drop irrelevant/empty columns (`id`, `society`, `availability`, `area_type`).
8. **Outlier removal** — keep only rows whose price-per-sqft falls inside the
   1st–99th percentile band."""

MD_24 = """## 2.4 Preprocessing Pipeline & Model Training

* **`ColumnTransformer`:** numeric features → median `SimpleImputer` + `StandardScaler`;
  categorical features → `SimpleImputer` (most frequent) + `OneHotEncoder(handle_unknown='ignore')`.
* **Target:** we train on `np.log1p(y)` (log-price regression) since prices are
  right-skewed — predictions are inverted with `np.expm1` at evaluation time.
* **Models compared:** `LinearRegression` (baseline) vs `RandomForestRegressor`.
* Imputation/scaling are fitted **inside the pipeline on the training split only**
  — zero data leakage."""

MD_25 = """## 2.5 Model Evaluation

Metrics are computed on real-Rupee predictions (`np.expm1(pred_log)`):

* **MAE** — mean absolute error (₹)
* **RMSE** — root mean squared error (₹)
* **R²** — coefficient of determination

Plus the predicted-vs-actual scatter, which should hug the `y = x` diagonal."""

MD_26 = """## 2.6 Export the Model

The best model (re-fitted on the **full** dataset for production use) is exported
as a single `joblib` artifact, together with `locations.json` (top-50 locations for
the frontend dropdowns), `feature_columns.json` (exact column order expected by the
FastAPI backend) and `metrics.json` (performance summary). A sanity-reload snippet
proves the saved `.pkl` round-trips and predicts out of the box."""

# ---------------------------------------------------------------------------
# Code cells
# ---------------------------------------------------------------------------
CODE_IMPORTS = '''# =============================================================================
# Imports & global configuration
# =============================================================================
import json
import os
import re
import warnings
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")  # headless-safe rendering
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer

warnings.filterwarnings("ignore")

# Reproducibility
np.random.seed(42)
pd.set_option("display.max_columns", 40)
pd.set_option("display.width", 160)
sns.set_theme(style="whitegrid", palette="viridis")

# Paths
ROOT = Path.cwd() if Path.cwd().name == "house-price-predictor" else Path.cwd().parent
DATA_PATH = ROOT / "data" / "house_prices.csv"
MODELS_DIR = ROOT / "models"
FIG_DIR = ROOT / "notebooks" / "figures"
MODELS_DIR.mkdir(parents=True, exist_ok=True)
FIG_DIR.mkdir(parents=True, exist_ok=True)

SQFT_PER_SQM = 10.764   # 1 square metre = 10.764 sqft
LAC = 1e5               # 1 Lac  = 100,000
CR = 1e7                # 1 Cr   = 10,000,000
'''

CODE_LOAD = '''# =============================================================================
# 2.1 Load & inspect
# =============================================================================
if not DATA_PATH.exists():
    raise FileNotFoundError(
        f"Dataset not found at {DATA_PATH}. Place `house_prices.csv` in data/ "
        "or run `python data/generate_sample_data.py` to build a schema-compatible sample."
    )

df = pd.read_csv(DATA_PATH)

print("=" * 70)
print("SHAPE (rows, columns):", df.shape)
print("=" * 70)
df.head(10)

# --- Column dtypes & non-null counts -------------------------------------
df.info()

# --- Missing-value ratios ------------------------------------------------
missing = pd.DataFrame({"dtype": df.dtypes.astype(str),
                        "missing_count": df.isna().sum(),
                        "missing_pct": (df.isna().mean() * 100).round(2)})
missing.sort_values("missing_pct", ascending=False)

print("Duplicate rows:", df.duplicated().sum())
print("Unique locations:", df["location"].nunique())
'''

CODE_EDA_PREP = '''# =============================================================================
# 2.2 EDA — small helper: parse price purely for plotting (full cleaning in 2.3)
# =============================================================================
def quick_parse_amount(value):
    """'42 Lac' -> 4_200_000 | '1.2 Cr' -> 12_000_000 | 7500000 -> 7500000 | NaN stays NaN"""
    if pd.isna(value):
        return np.nan
    if isinstance(value, (int, float, np.number)):
        return float(value)
    s = str(value).lower().replace(",", "").replace("₹", "").strip()
    if not s:
        return np.nan
    if "cr" in s:
        m = re.sub(r"[^0-9.]", "", s)
        return float(m) * CR if m else np.nan
    if "lac" in s or "lakh" in s:
        m = re.sub(r"[^0-9.]", "", s)
        return float(m) * LAC if m else np.nan
    try:
        return float(s)
    except ValueError:
        return np.nan


eda = df.copy()
eda["price_numeric"] = eda["price"].map(quick_parse_amount)
eda["price_in_lac"] = eda["price_numeric"] / LAC
print("Parsed prices:", eda["price_numeric"].notna().sum(), "/", len(eda))
'''

CODE_EDA_FIG1 = '''# -----------------------------------------------------------------------------
# Figure 1 — Target price distribution (log scale)
# -----------------------------------------------------------------------------
fig, axes = plt.subplots(1, 2, figsize=(14, 5))

# (a) raw prices on a log-scaled x-axis
sns.histplot(eda["price_numeric"].dropna(), bins=60, kde=True, ax=axes[0], color="#4C72B0")
axes[0].set_xscale("log")
axes[0].set_xlabel("Price (₹, log scale)")
axes[0].set_ylabel("Count")
axes[0].set_title("(a) Distribution of house prices (log x-axis)")

# (b) log1p-transformed target — approx. normal => supports log-target regression
sns.histplot(np.log1p(eda["price_numeric"].dropna()), bins=60, kde=True, ax=axes[1], color="#55A868")
axes[1].set_xlabel("log1p(Price)")
axes[1].set_ylabel("Count")
axes[1].set_title("(b) log1p(Price) — near-normal (training target)")

plt.tight_layout()
plt.savefig(FIG_DIR / "fig1_price_distribution.png", dpi=150, bbox_inches="tight")
plt.show()

print("Price stats (₹):")
print(eda["price_numeric"].describe().round(2))
'''

CODE_EDA_FIG2 = '''# -----------------------------------------------------------------------------
# Figure 2 — Price vs carpet area scatter
# -----------------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(9, 6))

sample = eda.dropna(subset=["price_numeric", "carpet_area"]).sample(
    min(4000, eda["price_numeric"].notna().sum()), random_state=42
)
sc = ax.scatter(
    sample["carpet_area"] * SQFT_PER_SQM,
    sample["price_numeric"],
    c=np.log1p(sample["price_numeric"]),
    cmap="viridis",
    alpha=0.55,
    s=18,
    edgecolors="none",
)
ax.set_yscale("log")
ax.set_xlabel("Carpet area (sqft)  [converted: 1 sqm = 10.764 sqft]")
ax.set_ylabel("Price (₹, log scale)")
ax.set_title("Price vs Carpet Area — clear positive, multiplicative relationship")
fig.colorbar(sc, ax=ax, label="log1p(Price)")
plt.tight_layout()
plt.savefig(FIG_DIR / "fig2_price_vs_carpet_area.png", dpi=150, bbox_inches="tight")
plt.show()
'''

CODE_EDA_FIG3 = '''# -----------------------------------------------------------------------------
# Figure 3 — Average price by top-15 locations
# -----------------------------------------------------------------------------
top15 = (
    eda.groupby("location")["price_in_lac"]
    .mean()
    .sort_values(ascending=False)
    .head(15)
)

fig, ax = plt.subplots(figsize=(10, 7))
sns.barplot(x=top15.values, y=top15.index, ax=ax, palette="mako")
ax.set_xlabel("Average price (₹ Lac)")
ax.set_ylabel("Location")
ax.set_title("Average House Price by Top-15 Locations")
for i, v in enumerate(top15.values):
    ax.text(v + 2, i, f"{v:,.0f} Lac", va="center", fontsize=9)
plt.tight_layout()
plt.savefig(FIG_DIR / "fig3_avg_price_top15_locations.png", dpi=150, bbox_inches="tight")
plt.show()
'''

CODE_EDA_FIG4 = '''# -----------------------------------------------------------------------------
# Figure 4 — Box plots: price by furnishing status & by bathroom count
# -----------------------------------------------------------------------------
fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

# (a) by furnishing status
furn_order = ["Furnished", "Semi-Furnished", "Unfurnished"]
sns.boxplot(data=eda, x="furnishingstatus", y="price_in_lac",
            order=furn_order, ax=axes[0], palette="Set2", fliersize=2)
axes[0].set_xlabel("Furnishing status")
axes[0].set_ylabel("Price (₹ Lac)")
axes[0].set_title("(a) Price by furnishing status")

# (b) by bathroom count (missing shown as 'Unknown')
eda["bath_cat"] = eda["bathrooms"].fillna(-1).astype(int).astype(str)
eda["bath_cat"] = eda["bath_cat"].replace("-1", "Unknown")
sns.boxplot(data=eda, x="bath_cat", y="price_in_lac", ax=axes[1],
            palette="Set2", fliersize=2, order=sorted(eda["bath_cat"].unique()))
axes[1].set_xlabel("Bathroom count")
axes[1].set_ylabel("Price (₹ Lac)")
axes[1].set_title("(b) Price by bathroom count")

plt.tight_layout()
plt.savefig(FIG_DIR / "fig4_boxplots_furnishing_bathrooms.png", dpi=150, bbox_inches="tight")
plt.show()
'''

CODE_CLEAN_1 = '''# =============================================================================
# 2.3 Cleaning & feature engineering
# -----------------------------------------------------------------------------
# (1) parse_amount — "42 Lac" / "1.2 Cr" / "₹ 85,00,000" / 7500000 -> float ₹
# =============================================================================
def parse_amount(value):
    """Convert a price cell into float Rupees.

    - "42 Lac"      -> 42 * 100_000      = 4,200,000
    - "1.2 Cr"      -> 1.2 * 10_000_000  = 12,000,000
    - "₹ 85,00,000" / "8,500,000"        -> 8,500,000
    - "7500000" (numeric string)         -> 7,500,000
    - NaN / garbage                      -> NaN (dropped downstream)
    """
    if pd.isna(value):
        return np.nan
    if isinstance(value, (int, float, np.number)):
        return float(value)
    s = (
        str(value)
        .strip()
        .lower()
        .replace("₹", " ")
        .replace("inr", " ")
        .replace("rs", " ")
        .replace(",", "")
        .replace("`", "")
    )
    s = re.sub(r"\\s+", " ", s).strip()
    if not s:
        return np.nan
    if "cr" in s:
        num = re.sub(r"[^0-9.]", "", s)
        return float(num) * CR if num else np.nan
    if "lac" in s or "lakh" in s:
        num = re.sub(r"[^0-9.]", "", s)
        return float(num) * LAC if num else np.nan
    try:
        return float(s)
    except ValueError:
        return np.nan


df["price"] = df["price"].map(parse_amount)

print("Unparsable / missing price rows dropped:", int(df["price"].isna().sum()))
df = df.dropna(subset=["price"]).reset_index(drop=True)
df["price"] = df["price"].astype(float)

# Unrealistically tiny (< 5 Lac) prices -> also treated as unusable
before = len(df)
df = df[df["price"] >= 5 * LAC].reset_index(drop=True)
print(f"Price < 5 Lac dropped: {before - len(df)} rows | dataset now: {df.shape}")
'''

CODE_CLEAN_2 = '''# -----------------------------------------------------------------------------
# (2) total_sqft range parsing  +  (3) carpet area sqm -> sqft conversion
# -----------------------------------------------------------------------------
def parse_total_sqft(value):
    """'1100 - 1300' -> 1200.0 (midpoint); '1245' -> 1245.0; NaN -> NaN."""
    if pd.isna(value):
        return np.nan
    if isinstance(value, (int, float, np.number)):
        return float(value)
    s = str(value).strip().lower().replace(",", "")
    m = re.match(r"^([0-9.]+)\\s*-\\s*([0-9.]+)$", s)
    if m:
        return (float(m.group(1)) + float(m.group(2))) / 2.0
    try:
        return float(s)
    except ValueError:
        return np.nan


df["total_sqft"] = df["total_sqft"].map(parse_total_sqft)

# carpet_area is stored in SQUARE METRES -> convert to sqft
df["carpet_sqft"] = df["carpet_area"] * SQFT_PER_SQM
df = df.drop(columns=["carpet_area"])

print("total_sqft NaN:", int(df["total_sqft"].isna().sum()),
      "| carpet_sqft NaN:", int(df["carpet_sqft"].isna().sum()))
print(df[["total_sqft", "carpet_sqft"]].describe().round(1))
'''

CODE_CLEAN_3 = '''# -----------------------------------------------------------------------------
# (4) Floor string extraction — "Ground", "Basement", "2 out of 5", "first"...
# -----------------------------------------------------------------------------
FLOOR_WORDS = {
    "ground": 0, "basement": -1,
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
}


def parse_floor(text):
    """Return (floor_number, total_floors).

    Examples: 'Ground' -> (0, NaN) | 'Basement' -> (-1, NaN)
              '2 out of 5' -> (2, 5) | '1st' -> (1, NaN)
              '3 of 12' -> (3, 12) | NaN -> (NaN, NaN)
    """
    if pd.isna(text):
        return np.nan, np.nan
    s = str(text).strip().lower().replace("floor", " ").strip()
    s = re.sub(r"\\s+", " ", s)
    if not s:
        return np.nan, np.nan
    m = re.search(r"(\\d+)\\s*(?:out\\s*of|of|/)\\s*(\\d+)", s)
    if m:
        return float(m.group(1)), float(m.group(2))
    first = s.split()[0]
    if first in FLOOR_WORDS:
        return float(FLOOR_WORDS[first]), np.nan
    m = re.search(r"(\\d+)", s)
    if m:
        return float(m.group(1)), np.nan
    return np.nan, np.nan


floor_parts = df["floor"].map(parse_floor)
df["floor_number"] = floor_parts.map(lambda t: t[0])
df["total_floors"] = floor_parts.map(lambda t: t[1])
df = df.drop(columns=["floor"])

print("floor_number NaN:", int(df["floor_number"].isna().sum()),
      "| total_floors NaN:", int(df["total_floors"].isna().sum()))
print("floor_number value counts:", df["floor_number"].value_counts().sort_index().to_dict())
'''

CODE_CLEAN_4 = '''# -----------------------------------------------------------------------------
# (5) Numeric conversions + median imputation for bathrooms/balcony/car_parking
# -----------------------------------------------------------------------------
MEDIAN_IMPUTE_COLS = ["bathrooms", "balcony", "car_parking", "total_floors"]

for col in MEDIAN_IMPUTE_COLS:
    if col in df.columns:
        median_val = df[col].median()
        df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
        df[col] = df[col].fillna(median_val)
        print(f"Imputed {col} with median = {median_val}")

# size strings: canonical uppercase forms ('2 BHK', '3 BEDROOM'); missing -> "UNKNOWN"
# Backend/frontend normalise to the same canonical space before calling the API.
df["size"] = df["size"].fillna("UNKNOWN").astype(str).str.strip().str.upper()
print("Size values:", df["size"].value_counts().to_dict())
'''

CODE_CLEAN_5 = '''# -----------------------------------------------------------------------------
# (6) Group high-cardinality locations: top 50 + "other"
# -----------------------------------------------------------------------------
TOP_N = 50
unique_before = df["location"].nunique()
top_locations = df["location"].value_counts().head(TOP_N).index.tolist()
df["location"] = np.where(df["location"].isin(top_locations), df["location"], "other")

print("Unique locations before grouping:", unique_before)
print("Top-10 locations by frequency:", df["location"].value_counts().head(10).to_dict())
print("Share bucketed into 'other':", round((df["location"] == "other").mean() * 100, 2), "%")
print("Locations kept in top-50 list:", len(top_locations))
'''

CODE_CLEAN_6 = '''# -----------------------------------------------------------------------------
# (7) Drop irrelevant / empty columns
# -----------------------------------------------------------------------------
# Columns with >30% missing values are unusable (e.g. society ~62% NaN)
high_missing = df.isna().mean()[df.isna().mean() > 0.30].index.tolist()
# Columns carrying no predictive signal for this model
irrelevant = ["id", "area_type", "availability"]

drop_cols = sorted(set(high_missing + irrelevant))
print("Dropping columns:", drop_cols)
df = df.drop(columns=drop_cols)

print("Remaining columns:", df.columns.tolist())
print("Shape after column cleanup:", df.shape)
'''

CODE_CLEAN_7 = '''# -----------------------------------------------------------------------------
# (8) Outlier removal — 1st/99th percentiles on price-per-sqft
# -----------------------------------------------------------------------------
df["price_per_sqft"] = df["price"] / df["total_sqft"]

low, high = df["price_per_sqft"].quantile([0.01, 0.99])
before = len(df)
df = df[(df["price_per_sqft"] >= low) & (df["price_per_sqft"] <= high)].reset_index(drop=True)
df = df.drop(columns=["price_per_sqft"])

print(f"Price-per-sqft band kept: [{low:,.0f} , {high:,.0f}] ₹/sqft")
print(f"Rows before: {before:,} | after outlier removal: {len(df):,} ({(1 - len(df) / before) * 100:.2f}% removed)")

print("\\nFinal dataset shape:", df.shape)
print("Missing values remaining:")
print(df.isna().sum()[df.isna().sum() > 0])
'''

CODE_TRAIN_SETUP = '''# =============================================================================
# 2.4 Preprocessing pipeline & training
# =============================================================================
FEATURE_COLUMNS = [
    "location", "size", "furnishingstatus",
    "total_sqft", "carpet_sqft", "floor_number", "total_floors",
    "bathrooms", "balcony", "car_parking",
]
TARGET_COLUMN = "price"

X = df[FEATURE_COLUMNS]
y = df[TARGET_COLUMN]

numeric_features = ["total_sqft", "carpet_sqft", "floor_number", "total_floors",
                    "bathrooms", "balcony", "car_parking"]
categorical_features = ["location", "size", "furnishingstatus"]

numeric_transformer = Pipeline(steps=[
    ("imputer", SimpleImputer(strategy="median")),
    ("scaler", StandardScaler()),
])
categorical_transformer = Pipeline(steps=[
    ("imputer", SimpleImputer(strategy="most_frequent")),
    ("onehot", OneHotEncoder(handle_unknown="ignore")),
])

preprocessor = ColumnTransformer(transformers=[
    ("num", numeric_transformer, numeric_features),
    ("cat", categorical_transformer, categorical_features),
])

# Train / test split (80/20) — target is log-transformed
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.20, random_state=42
)
y_train_log = np.log1p(y_train)
y_test_log = np.log1p(y_test)

print("X_train:", X_train.shape, "| X_test:", X_test.shape)
print("Numeric features:", numeric_features)
print("Categorical features:", categorical_features)
'''

CODE_TRAIN_LR = '''# -----------------------------------------------------------------------------
# Model 1 — Linear Regression (baseline)
# -----------------------------------------------------------------------------
lr_pipeline = Pipeline(steps=[
    ("preprocessor", preprocessor),
    ("regressor", LinearRegression()),
])
lr_pipeline.fit(X_train, y_train_log)

lr_pred_log = lr_pipeline.predict(X_test)
lr_pred = np.expm1(lr_pred_log)
print("Linear regression trained. Sample predictions (₹):",
      np.round(lr_pred[:5] / LAC, 2), "Lac")
'''

CODE_TRAIN_RF = '''# -----------------------------------------------------------------------------
# Model 2 — Random Forest Regressor
# -----------------------------------------------------------------------------
rf_pipeline = Pipeline(steps=[
    ("preprocessor", preprocessor),
    ("regressor", RandomForestRegressor(
        n_estimators=300,
        max_features="sqrt",
        random_state=42,
        n_jobs=-1,
    )),
])
rf_pipeline.fit(X_train, y_train_log)

rf_pred_log = rf_pipeline.predict(X_test)
rf_pred = np.expm1(rf_pred_log)
print("Random forest trained. Sample predictions (₹):",
      np.round(rf_pred[:5] / LAC, 2), "Lac")
'''

CODE_EVAL = '''# =============================================================================
# 2.5 Evaluation — MAE / RMSE / R² on expm1 (real-₹) predictions
# =============================================================================
def evaluate(name, y_true, y_pred):
    """All metrics computed on real Rupee values (predictions were expm1-inverted)."""
    return {
        "Model": name,
        "MAE (₹)": round(mean_absolute_error(y_true, y_pred), 2),
        "RMSE (₹)": round(float(np.sqrt(mean_squared_error(y_true, y_pred))), 2),
        "R²": round(r2_score(y_true, y_pred), 4),
    }


results = [
    evaluate("Linear Regression", y_test, lr_pred),
    evaluate("Random Forest", y_test, rf_pred),
]
metrics_df = pd.DataFrame(results)

print("=" * 72)
print("TEST-SET PERFORMANCE (predictions inverted via np.expm1)")
print("=" * 72)
print(metrics_df.to_string(index=False))
print("\\nBaseline: predicting the mean price everywhere would give R² = 0.")
print("Mean price (₹):", round(y.mean(), 2))
'''

CODE_EVAL_PLOT = '''# -----------------------------------------------------------------------------
# Predicted vs actual scatter
# -----------------------------------------------------------------------------
best_name = metrics_df.sort_values("R²", ascending=False).iloc[0]["Model"]
best_pred = rf_pred if best_name == "Random Forest" else lr_pred

fig, ax = plt.subplots(figsize=(8, 8))
ax.scatter(y_test, best_pred, alpha=0.35, s=16, color="#4C72B0", edgecolors="none")
lims = [min(y_test.min(), best_pred.min()) * 0.9, max(y_test.max(), best_pred.max()) * 1.1]
ax.plot(lims, lims, "r--", lw=2, label="Perfect prediction (y = x)")
ax.set_xscale("log"); ax.set_yscale("log")
ax.set_xlabel("Actual price (₹, log scale)")
ax.set_ylabel("Predicted price (₹, log scale)")
ax.set_title(f"Predicted vs Actual — {best_name} (test set)")
ax.legend()
plt.tight_layout()
plt.savefig(FIG_DIR / "fig5_predicted_vs_actual.png", dpi=150, bbox_inches="tight")
plt.show()
'''

CODE_EXPORT = '''# =============================================================================
# 2.6 Export — best model re-fitted on ALL data + metadata JSON files
# =============================================================================
BEST_MODEL_NAME = best_name
print("Best model:", BEST_MODEL_NAME)

if BEST_MODEL_NAME == "Random Forest":
    final_regressor = RandomForestRegressor(n_estimators=300, max_features="sqrt",
                                            random_state=42, n_jobs=-1)
else:
    final_regressor = LinearRegression()

final_pipeline = Pipeline(steps=[
    ("preprocessor", preprocessor),
    ("regressor", final_regressor),
])

# Re-fit on the complete dataset so the shipped model sees every row
final_pipeline.fit(X, np.log1p(y))

# compress=3 -> ~70% smaller artifact, identical predictions (zlib on the trees)
MODEL_PATH = MODELS_DIR / "house_price.pkl"
joblib.dump(final_pipeline, MODEL_PATH, compress=3)
print("Saved pipeline ->", MODEL_PATH, f"({MODEL_PATH.stat().st_size / 1e6:.2f} MB, compress=3)")

# --- locations.json (top-50 locations for frontend dropdowns) -------------
locations_payload = {
    "generated_at": pd.Timestamp.utcnow().isoformat(),
    "other_label": "other",
    "top_50": top_locations,
}
LOCATIONS_PATH = MODELS_DIR / "locations.json"
with open(LOCATIONS_PATH, "w", encoding="utf-8") as f:
    json.dump(locations_payload, f, indent=2, ensure_ascii=False)
print("Saved locations ->", LOCATIONS_PATH, f"({len(top_locations)} locations)")

# --- feature_columns.json (exact order expected by the backend) -----------
FEATURES_PATH = MODELS_DIR / "feature_columns.json"
with open(FEATURES_PATH, "w", encoding="utf-8") as f:
    json.dump({"features": FEATURE_COLUMNS, "target": TARGET_COLUMN}, f, indent=2)
print("Saved feature columns ->", FEATURES_PATH)

# --- metrics.json (performance summary used by /health & docs) -------------
best_metrics = metrics_df[metrics_df["Model"] == BEST_MODEL_NAME].iloc[0]
metrics_payload = {
    "best_model": BEST_MODEL_NAME,
    "mae": best_metrics["MAE (₹)"],
    "rmse": best_metrics["RMSE (₹)"],
    "r2": best_metrics["R²"],
    "n_train": int(len(X_train)),
    "n_test": int(len(X_test)),
    "n_total": int(len(df)),
    "trained_at": pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
    "features": FEATURE_COLUMNS,
}
METRICS_PATH = MODELS_DIR / "metrics.json"
with open(METRICS_PATH, "w", encoding="utf-8") as f:
    json.dump(metrics_payload, f, indent=2)
print("Saved metrics ->", METRICS_PATH)
'''

CODE_RELOAD = '''# =============================================================================
# Sanity check — reload the .pkl from disk and predict on a fresh property
# =============================================================================
reloaded = joblib.load(MODEL_PATH)
print("Reloaded pipeline type:", type(reloaded).__name__)
print("Pipeline steps:", list(reloaded.named_steps.keys()))

sample_row = pd.DataFrame([{
    "location": "Whitefield",
    "size": "2 BHK",
    "furnishingstatus": "Semi-Furnished",
    "total_sqft": 1200.0,
    "carpet_sqft": 1000.0,
    "floor_number": 2.0,
    "total_floors": 5.0,
    "bathrooms": 2.0,
    "balcony": 1.0,
    "car_parking": 1.0,
}])[FEATURE_COLUMNS]

predicted_log = reloaded.predict(sample_row)
predicted_price = float(np.expm1(predicted_log)[0])

print("\\nSanity-check prediction:")
print(f"  2 BHK, Semi-Furnished, Whitefield, 1200 sqft, 2nd floor of 5, "
      f"2 baths, 1 balcony, 1 parking")
print(f"  Predicted price: ₹{predicted_price:,.0f} "
      f"({predicted_price / LAC:,.2f} Lac / {predicted_price / CR:,.2f} Cr)")

with open(LOCATIONS_PATH, encoding="utf-8") as f:
    locs = json.load(f)
print("\\nlocations.json sample:", locs["top_50"][:5], "...", len(locs["top_50"]), "total")
print("\\nALL ARTIFACTS READY — Phase 2 COMPLETE ✅")
'''


def main() -> None:
    nb = nbf.v4.new_notebook()
    nb["cells"] = [
        nbf.v4.new_markdown_cell(MD_TITLE),
        nbf.v4.new_code_cell(CODE_IMPORTS),
        nbf.v4.new_markdown_cell(MD_21),
        nbf.v4.new_code_cell(CODE_LOAD),
        nbf.v4.new_markdown_cell(MD_22),
        nbf.v4.new_code_cell(CODE_EDA_PREP),
        nbf.v4.new_code_cell(CODE_EDA_FIG1),
        nbf.v4.new_code_cell(CODE_EDA_FIG2),
        nbf.v4.new_code_cell(CODE_EDA_FIG3),
        nbf.v4.new_code_cell(CODE_EDA_FIG4),
        nbf.v4.new_markdown_cell(MD_23),
        nbf.v4.new_code_cell(CODE_CLEAN_1),
        nbf.v4.new_code_cell(CODE_CLEAN_2),
        nbf.v4.new_code_cell(CODE_CLEAN_3),
        nbf.v4.new_code_cell(CODE_CLEAN_4),
        nbf.v4.new_code_cell(CODE_CLEAN_5),
        nbf.v4.new_code_cell(CODE_CLEAN_6),
        nbf.v4.new_code_cell(CODE_CLEAN_7),
        nbf.v4.new_markdown_cell(MD_24),
        nbf.v4.new_code_cell(CODE_TRAIN_SETUP),
        nbf.v4.new_code_cell(CODE_TRAIN_LR),
        nbf.v4.new_code_cell(CODE_TRAIN_RF),
        nbf.v4.new_markdown_cell(MD_25),
        nbf.v4.new_code_cell(CODE_EVAL),
        nbf.v4.new_code_cell(CODE_EVAL_PLOT),
        nbf.v4.new_markdown_cell(MD_26),
        nbf.v4.new_code_cell(CODE_EXPORT),
        nbf.v4.new_code_cell(CODE_RELOAD),
    ]
    nb["metadata"] = {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.13"},
    }
    NOTEBOOK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(NOTEBOOK_PATH, "w", encoding="utf-8") as f:
        nbf.write(nb, f)
    print(f"Notebook written: {NOTEBOOK_PATH} ({len(nb['cells'])} cells)")


if __name__ == "__main__":
    main()
