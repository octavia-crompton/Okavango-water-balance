"""cache.py – tiny CSV cache for expensive (Earth Engine) computations.

    df = load_or_compute(FIG_DIR / "et_monthly.csv", compute_fn, run=RUN_EE)

* ``run=True``  → call ``compute_fn()``, write the CSV, return the frame.
* ``run=False`` → read the CSV if it exists, otherwise fall back to computing
  (so a missing cache never raises ``FileNotFoundError``).

Pass ``start``/``end`` (the window the caller asked for; ``end`` exclusive, as
in Earth Engine ``filterDate``) to be told when a cached CSV does not cover it,
e.g. because it was written months ago.  The cache is still used; recompute
with ``run=True`` to extend it.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Sequence

import pandas as pd


def load_or_compute(
    path: str | Path,
    compute: Callable[[], pd.DataFrame],
    run: bool = True,
    parse_dates: Sequence[str] = ("date",),
    start: str | None = None,
    end: str | None = None,
) -> pd.DataFrame:
    path = Path(path)
    if not run:
        if path.exists():
            df = pd.read_csv(path, parse_dates=[c for c in parse_dates if c])
            print(f"Loaded cached: {path}  ({len(df)} rows)")
            _warn_if_window_not_covered(df, path, start, end)
            return df
        print(f"No cache at {path} — computing.")
    df = compute()
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    print(f"Saved: {path}  ({len(df)} rows)")
    return df


def _warn_if_window_not_covered(df: pd.DataFrame, path: Path, start, end) -> None:
    """Print a note when the cached months do not span ``[start, end)``."""
    if "date" not in df.columns or df.empty or (start is None and end is None):
        return
    months = pd.to_datetime(df["date"]).dt.to_period("M")
    first, last = months.min(), months.max()
    notes = []
    if start is not None and first > pd.Period(start, "M"):
        notes.append(f"starts {first}, window starts {pd.Period(start, 'M')}")
    if end is not None:
        want_last = pd.Period(end, "M") - 1            # end is exclusive
        if last < want_last:
            notes.append(f"ends {last}, window runs to {want_last}")
    if notes:
        print(f"  Note: cache {'; '.join(notes)}. Set RUN_EE = True to recompute "
              f"(sources that have not published those months stay NaN).")
