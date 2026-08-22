"""
generate_sample_data.py
=======================
Generates a realistic, schema-compatible `data/house_prices.csv` for the
House Price Prediction project.

The real project dataset is an India-style housing dataset whose `price`
column contains strings such as "42 Lac", "1.2 Cr" or plain numbers
(in Rupees), a `carpet_area` column expressed in square metres, floors
recorded as "Ground", "Basement" or "2 out of 5", and a `total_sqft`
column that sometimes contains ranges such as "1100 - 1300".

If you already have the real `house_prices.csv`, simply place it in
`data/` and skip this script - the notebook needs the following columns:

    id, area_type, availability, society, location, size, total_sqft,
    carpet_area, floor, bathrooms, balcony, car_parking, price

Each column is generated (and sometimes corrupted) exactly the way the
real-world dataset behaves, so every cleaning step in the notebook
(parse_amount, sqm -> sqft conversion, floor extraction, range parsing,
median imputation, top-50 location grouping, percentile outlier removal)
is exercised for real.

Usage:
    python data/generate_sample_data.py
"""

from __future__ import annotations

import os
import random
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
random.seed(42)
np.random.seed(42)

OUTPUT_PATH = Path(__file__).resolve().parent / "house_prices.csv"
N_ROWS = 9000

SQFT_PER_SQM = 10.764

# Location pool: a few premium + many mid-range + some rare (high cardinality)
LOCATIONS = [
    # premium locations
    "Whitefield", "Indiranagar", "Koramangala", "HSR Layout", "Electronic City",
    "Sarjapur Road", "Jayanagar", "Malleshwaram", "MG Road", "Marathahalli",
    # mid / high volume
    "Hebbal", "Yelahanka", "Thanisandra", "Kundalahalli", "Kanakapura Road",
    "Bommanahalli", "Banashankari", "Rajaji Nagar", "RT Nagar", "Vijayanagar",
    "Jalahalli", "RR Nagar", "Bannerghatta Road", "Bilekahalli", "Devanahalli",
    "Domlur", "Hoodi", "KR Puram", "Kadugodi", "Kaggadasapura",
    "Malleshpalya", "Nagarbhavi", "Padmanabha Nagar", "Peenya", "Ramamurthy Nagar",
    "Sahakar Nagar", "Sanjay Nagar", "Shankar Nagar", "T Dasarahalli", "Varthur",
    # quick city coverage for the "other" bucket
    "Mumbai", "Thane", "Pune", "Hyderabad", "Chennai", "Delhi", "Gurgaon",
    "Noida", "Kolkata", "Ahmedabad", "Jaipur", "Lucknow",
]

# --- rare locations (will be automatically bucketed into "other") -----------
RARE_LOCATIONS = [
    "Nri Layout", "Kumaraswamy Layout", "Vidyaranyapura", "Nandini Layout",
    "Chikkalasandra", "Kothnur", "Uttarahalli", "Anekal", "Hoskote",
    "Doddaballapur", "Nelamangala", "Magadi Road", "Bidadi", "Bommasandra",
]
ALL_LOCATIONS = LOCATIONS + RARE_LOCATIONS

AREA_TYPES = ["Carpet Area", "Built Area", "Super built-up Area", "Plot Area"]
SIZES = ["1 RK", "1 BHK", "2 BHK", "3 BHK", "4 BHK", "5 BHK", "2 Bedroom", "3 Bedroom", "4 Bedroom"]
SIZE_WEIGHTS = [0.06, 0.12, 0.34, 0.27, 0.12, 0.02, 0.02, 0.03, 0.02]

FURNISHING = ["Furnished", "Semi-Furnished", "Unfurnished"]
FURNISHING_WEIGHTS = [0.22, 0.48, 0.30]
FURNISHING_MULTIPLIER = {"Furnished": 1.08, "Semi-Furnished": 1.00, "Unfurnished": 0.94}

BASE_PRICE_PER_SQFT = {
    # premium
    "Indiranagar": 12500, "Koramangala": 11800, "Jayanagar": 10500,
    "MG Road": 16200, "Whitefield": 7600, "HSR Layout": 8900,
    "Malleshwaram": 9800, "Sarjapur Road": 6400, "Electronic City": 5200,
    "Marathahalli": 6700,
    # mid
    "Hebbal": 6900, "Yelahanka": 6100, "Thanisandra": 5800, "Kundalahalli": 6200,
    "Kanakapura Road": 4900, "Bommanahalli": 5600, "Banashankari": 7400,
    "Rajaji Nagar": 7100, "RT Nagar": 7200, "Vijayanagar": 6800,
    "Jalahalli": 5900, "RR Nagar": 6300, "Bannerghatta Road": 5400,
    "Bilekahalli": 5700, "Devanahalli": 4700, "Domlur": 8300, "Hoodi": 6000,
    "KR Puram": 5900, "Kadugodi": 5400, "Kaggadasapura": 5600,
    "Malleshpalya": 6600, "Nagarbhavi": 5600, "Padmanabha Nagar": 6800,
    "Peenya": 4300, "Ramamurthy Nagar": 4700, "Sahakar Nagar": 6200,
    "Sanjay Nagar": 6600, "Shankar Nagar": 6200, "T Dasarahalli": 4100,
    "Varthur": 6000,
    # other cities
    "Mumbai": 21500, "Thane": 13200, "Pune": 8400, "Hyderabad": 7200,
    "Chennai": 7800, "Delhi": 13600, "Gurgaon": 11300, "Noida": 8100,
    "Kolkata": 6400, "Ahmedabad": 5100, "Jaipur": 4700, "Lucknow": 4300,
}
for loc in RARE_LOCATIONS:
    BASE_PRICE_PER_SQFT[loc] = np.random.uniform(3300, 5800)


def _money_to_lac_cr(amount: float, rng: random.Random) -> str:
    """Format a Rupee amount like the real dataset: '42 Lac', '1.2 Cr', or raw."""
    roll = rng.random()
    if roll < 0.52:
        lac = amount / 100_000.0
        return f"{lac:.1f} Lac"
    if roll < 0.72:
        cr = amount / 10_000_000.0
        return f"{cr:.2f} Cr"
    if roll < 0.88:
        lac = amount / 100_000.0
        return f"{lac:.0f} Lac"
    # occasional raw rupee figure (comma-formatted sometimes)
    if rng.random() < 0.4:
        return f"{amount:,.0f}"
    return f"{amount:.0f}"


def _floor_string(floor: int, total: int, rng: random.Random) -> str:
    """Produce realistic floor strings, including 'Ground' / 'Basement'."""
    if not pd.notna(total):
        return str(floor)
    if floor == 0:
        return "Ground"
    if floor == -1:
        return "Basement"
    if rng.random() < 0.78:
        return f"{floor} out of {total}"
    return str(floor)


def _maybe_range(value: float, rng: random.Random) -> object:
    """Sometimes turn a sqft number into a '1100 - 1300' style range."""
    if rng.random() < 0.09:
        lo = int(value * 0.86)
        hi = int(value * 1.12)
        return f"{lo} - {hi}"
    if rng.random() < 0.05:
        return int(value * 1.5)  # inflated built-up figure
    return round(value, 1)


def main() -> None:
    rng = random.Random(42)
    rows: list[dict] = []

    for i in range(N_ROWS):
        location = rng.choices(ALL_LOCATIONS, weights=[20.0] * len(LOCATIONS) + [1.0] * len(RARE_LOCATIONS))[0]

        size = rng.choices(SIZES, weights=SIZE_WEIGHTS)[0]
        bedrooms = int(next((s for s in str(size) if s.isdigit()), 1) or 1)

        # carpet area in square metres (built-up = carpet * ~1.25)
        base_sqm = np.random.lognormal(mean=3.9 + 0.32 * bedrooms, sigma=0.34)
        carpet_sqm = round(float(base_sqm), 2)

        built_sqft = carpet_sqm * SQFT_PER_SQM * np.random.uniform(1.18, 1.34)
        total_sqft = _maybe_range(float(built_sqft), rng)

        floors_real = max(1, min(40, int(np.random.gamma(shape=3.2, scale=2.0)) + 1))
        floor_choice = np.random.choice(
            ["ground", "basement", "middle", "top"],
            p=[0.17, 0.03, 0.66, 0.14],
        )
        if floor_choice == "ground":
            floor, total = 0, floors_real
        elif floor_choice == "basement":
            floor, total = -1, floors_real
        else:
            floor = int(rng.randint(1, floors_real))
            total = floors_real if rng.random() < 0.85 else np.nan
        floor_str = _floor_string(floor, total, rng) if rng.random() < 0.9 else str(floor)

        bathrooms = max(1, int(np.clip(round(np.random.normal(bedrooms + 0.6, 0.9)), 1, 7)))
        balcony = int(np.clip(round(np.random.normal(max(1, bedrooms - 1), 1.0)), 0, 5)) if rng.random() < 0.8 else np.nan
        car_parking = int(rng.random() < 0.55) if rng.random() < 0.85 else np.nan
        furnishingstatus = rng.choices(FURNISHING, weights=FURNISHING_WEIGHTS)[0] if rng.random() < 0.92 else np.nan

        # price: base psf * built sqft * location premium * amenities noise
        base_psf = BASE_PRICE_PER_SQFT.get(location, 5200.0)
        psf = base_psf * np.exp(np.random.normal(0, 0.14))
        if bedrooms <= 1:
            psf *= 0.94
        if car_parking == 1:
            psf *= 1.05
        if furnishingstatus in FURNISHING_MULTIPLIER:
            psf *= FURNISHING_MULTIPLIER[furnishingstatus]
        price = float(psf * carpet_sqm * SQFT_PER_SQM * np.random.uniform(0.94, 1.10))

        row: dict = {
            "id": 10000 + i,
            "area_type": rng.choices(AREA_TYPES, weights=[0.42, 0.30, 0.24, 0.04])[0],
            "availability": rng.choices(
                ["Immediate", "Ready To Move", "Under Construction", "Completed"],
                weights=[0.30, 0.30, 0.22, 0.18],
            )[0],
            "society": np.nan if rng.random() < 0.62 else rng.choice(
                ["Cosmos", "Prestige", "Sobha", "Brigade", "Purva", "Salarpuria", "Gold", "Vajram", "Sattva", "Birla"]
            ),
            "location": location,
            "size": size if rng.random() < 0.97 else np.nan,
            "total_sqft": total_sqft,
            "carpet_area": round(carpet_sqm, 2) if rng.random() < 0.88 else np.nan,
            "floor": floor_str if rng.random() < 0.95 else np.nan,
            "furnishingstatus": furnishingstatus,
            "bathrooms": bathrooms if rng.random() < 0.9 else np.nan,
            "balcony": balcony,
            "car_parking": car_parking,
            "price": _money_to_lac_cr(price, rng) if rng.random() < 0.97 else np.nan,
        }
        rows.append(row)

    df = pd.DataFrame(rows)
    df.to_csv(OUTPUT_PATH, index=False)
    print(f"Wrote {len(df):,} rows -> {OUTPUT_PATH}")
    print(df.head(8).to_string())
    print("\nMissing-value ratios:")
    print((df.isna().mean() * 100).round(2).to_string())
    print("\nPrice samples:", df["price"].sample(8, random_state=7).tolist())


if __name__ == "__main__":
    main()
