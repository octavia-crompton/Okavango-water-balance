"""precip.py – monthly precipitation over an Earth Engine geometry.

    df_p = compute_chirps(ee_region, area_m2, START, END,
                          csv_path=DATA_DIR / "chirps_monthly.csv", run=RUN_EE)
    df_e = compute_precip("ERA5-Land", ee_region, area_m2, START, END, csv_path=..., run=RUN_EE)

``compute_chirps`` is CHIRPS v2, the P of every mass-balance notebook; the other
``PRODUCTS`` are alternatives for testing how much the balance depends on P.

Columns: ``dataset, date (month start), ppt_mm_mean, ppt_km3_total, coverage``.
Months with no imagery (beyond the latest release) are NaN, not 0.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.ee_monthly import make_monthly_ic, reduce_monthly_chunked, totals_to_df

CHIRPS_ID = "UCSB-CHG/CHIRPS/DAILY"

# factor: image value → mm over the image's own period (one day or one month)
PRODUCTS = {
    "CHIRPS v2": dict(id=CHIRPS_ID, band="precipitation", factor=1, period="day", scale=5566,
                      dataset="CHIRPS_monthly"),
    # the two v3 daily versions (SAT, RNL) differ in how rain is split between days, not in the totals
    "CHIRPS v3": dict(id="UCSB-CHC/CHIRPS/V3/DAILY_SAT", band="precipitation", factor=1, period="day", scale=5566,
                      dataset="CHIRPS_v3"),
    "ERA5-Land": dict(id="ECMWF/ERA5_LAND/MONTHLY_AGGR", band="total_precipitation_sum", factor=1000,  # m → mm
                      period="month", scale=11132, dataset="ERA5Land_precip"),
}


def ee_precip_monthly(product: str, region, area_m2: float, start: str, end: str,
                      min_coverage: float = 0.5) -> pd.DataFrame:
    import ee
    d = PRODUCTS[product]
    images = ee.ImageCollection(d["id"]).filterBounds(region).filterDate(start, end)
    mic = make_monthly_ic(images, lambda img: img.select(d["band"]).multiply(d["factor"]), start, end,
                          period=d["period"], is_rate=d["period"] == "day")
    totals = reduce_monthly_chunked(mic, region, scale_m=d["scale"], chunk_months=60)
    df = totals_to_df(totals, d["dataset"], area_m2, prefix="ppt", min_coverage=min_coverage)
    ok = df["ppt_mm_mean"].notna()
    print(f"{product}: {ok.sum()} valid months "
          f"({df.loc[ok, 'date'].min().date()} → {df.loc[ok, 'date'].max().date()})")
    return df


def compute_precip(product: str, region, area_m2: float, start: str, end: str,
                   csv_path: str | Path, run: bool = True) -> pd.DataFrame:
    from src.cache import load_or_compute
    return load_or_compute(csv_path, lambda: ee_precip_monthly(product, region, area_m2, start, end), run=run,
                           start=start, end=end)


def compute_chirps(region, area_m2: float, start: str, end: str,
                   csv_path: str | Path, run: bool = True) -> pd.DataFrame:
    return compute_precip("CHIRPS v2", region, area_m2, start, end, csv_path, run=run)
