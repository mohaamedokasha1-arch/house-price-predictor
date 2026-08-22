# `data/` — raw dataset

`house_prices.csv` contains the raw Indian housing listings used for training.
It is **git-ignored** (`data/*.csv`) because datasets are large and often
licensed separately — this file explains how to get it back.

## Required schema

| Column | Type | Notes |
|---|---|---|
| `id` | int | row identifier (dropped during cleaning) |
| `area_type` | str | Carpet / Built / Super built-up / Plot Area (dropped) |
| `availability` | str | Immediate / Ready To Move / … (dropped) |
| `society` | str | ~62% missing → dropped by the >30% rule |
| `location` | str | high cardinality → top-50 + `"other"` |
| `size` | str | `"2 BHK"`, `"3 Bedroom"`, `"1 RK"` → canonical uppercase |
| `total_sqft` | str/float | sometimes a range, e.g. `"1100 - 1300"` |
| `carpet_area` | float | in **square metres** → converted (× 10.764) |
| `floor` | str | `"Ground"`, `"Basement"`, `"2 out of 5"`, `"4"` |
| `furnishingstatus` | str | Furnished / Semi-Furnished / Unfurnished |
| `bathrooms`, `balcony`, `car_parking` | int | have missing values → median imputation |
| `price` | str | `"42 Lac"`, `"1.2 Cr"`, `"₹ 85,00,000"`, plain numbers |

## Regenerating the sample

```bash
python data/generate_sample_data.py   # writes data/house_prices.csv (9,000 rows)
```

The generator introduces realistic imperfect data (Lac/Cr strings, sqm areas,
floor strings, total_sqft ranges, NaN ratios, high-cardinality locations) so
every cleaning step in the notebook is exercised for real. Replace it with your
own `house_prices.csv` any time — the notebook only requires the columns above.
