"""serial_corr.py – correlation significance for autocorrelated monthly series.

Monthly hydrological series (GRACE TWS differences, accumulated rainfall
indices) change slowly: each month is strongly correlated with the previous
one.  A Pearson p-value that treats every month as an independent observation
then overstates significance, because two slowly varying series share only a
few independent swings.

``pearson_effective_n`` reports both the naive p-value and one based on an
effective sample size (Bretherton et al. 1999, J. Climate 12, eq. 31)::

    n_eff = n · (1 − ρx·ρy) / (1 + ρx·ρy)

where ρx, ρy are the lag-1 autocorrelations of the two series.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def lag1_autocorr(s: pd.Series) -> float:
    """Lag-1 autocorrelation on a continuous monthly grid.

    ``s`` must be indexed by month-start dates; it is reindexed onto a full
    monthly grid first, so a lag is always one calendar month and pairs that
    straddle a gap (e.g. missing GRACE months) are dropped rather than joined.
    """
    s = s.dropna()
    if len(s) < 3:
        return np.nan
    grid = pd.date_range(s.index.min(), s.index.max(), freq="MS")
    s = s.reindex(grid)
    return float(s.autocorr(lag=1))


def pearson_effective_n(x: pd.Series, y: pd.Series) -> dict:
    """Pearson r between two monthly series, with an autocorrelation-adjusted p.

    Both series are indexed by month-start dates.  Returns ``r``, ``n`` (paired
    months), ``p_naive`` (independent-months p), ``rho_x``, ``rho_y`` (lag-1
    autocorrelations), ``n_eff`` and ``p_adj`` (two-sided, t-test with
    ``n_eff − 2`` degrees of freedom).  ``n_eff`` is clipped to ``[3, n]``.
    """
    pair = pd.concat([x.rename("x"), y.rename("y")], axis=1).dropna()
    n = len(pair)
    if n < 4:
        return dict(r=np.nan, n=n, p_naive=np.nan, rho_x=np.nan, rho_y=np.nan,
                    n_eff=np.nan, p_adj=np.nan)
    r, p_naive = stats.pearsonr(pair["x"], pair["y"])
    rho_x, rho_y = lag1_autocorr(x), lag1_autocorr(y)
    prod = rho_x * rho_y if np.isfinite(rho_x) and np.isfinite(rho_y) else 0.0
    n_eff = float(np.clip(n * (1 - prod) / (1 + prod), 3, n))
    df = n_eff - 2
    t = r * np.sqrt(df / max(1 - r * r, 1e-12))
    p_adj = float(2 * stats.t.sf(abs(t), df))
    return dict(r=float(r), n=n, p_naive=float(p_naive), rho_x=rho_x, rho_y=rho_y,
                n_eff=n_eff, p_adj=p_adj)
