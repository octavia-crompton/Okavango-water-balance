"""Ranking ET products by closure, and swapping one in for the median."""
import numpy as np
import pandas as pd
import pytest

from src.balance import assemble_balance, et_product_skill, with_et_product


def _balance(n=48, seed=0):
    """Closed synthetic cell: ΔS = P − ET_true; products are ET_true + error."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2010-01-01", periods=n, freq="MS")
    p = 40 + 30 * np.sin(np.arange(n) * 2 * np.pi / 12) + 30
    et_true = 0.9 * p
    # storage S such that the centred difference equals P − ET_true (km³ = mm here)
    flux = p - et_true
    s = np.zeros(n)
    s[1] = flux[0]                                # any start; centred dS uses s[t+1] − s[t−1]
    for t in range(1, n - 1):
        s[t + 1] = s[t - 1] + 2 * flux[t]
    noise = {"good": rng.normal(0, 1, n), "biased": 5 + rng.normal(0, 1, n),
             "noisy": rng.normal(0, 6, n), "short": rng.normal(0, 0.1, n)}
    rows = []
    for name, e in noise.items():
        et = et_true + e
        if name == "short":                       # only the last quarter of the record
            et[: 3 * n // 4] = np.nan
        rows += [{"dataset": name, "date": d, "et_mm_mean": v, "et_km3_total": v}
                 for d, v in zip(dates, et)]
    df_et = pd.DataFrame(rows).dropna()
    chirps = pd.DataFrame({"date": dates, "ppt_mm_mean": p, "ppt_km3_total": p})
    tws = pd.DataFrame({"TWS_cm": s / 10, "TWS_km3": s}, index=dates)
    return assemble_balance(df_et, chirps, tws, area_m2=1e9, start=str(dates[0].date()),
                            min_et_products=1)


def test_skill_ranks_the_accurate_product_first_and_short_record_last():
    skill = et_product_skill(_balance(), min_coverage=0.75)
    assert skill.index[0] == "good"
    # the short record has the smallest errors but covers too few months to compete
    assert skill.index[-1] == "short" and not skill.loc["short", "eligible"]
    assert skill.loc["biased", "bias_common_km3"] == pytest.approx(-5, abs=0.6)


def test_with_et_product_swaps_et_and_recomputes_residual():
    bal = _balance()
    best = with_et_product(bal, "good")
    assert best.et_source == "good" and bal.et_source == "median of products"
    pd.testing.assert_series_equal(best.df["ET_km3"], bal.et_km3_wide["good"], check_names=False)
    d = best.df
    expected = d["P_km3"] - d["ET_km3"] - d["dS_km3"]
    pd.testing.assert_series_equal(d["resid_km3"], expected, check_names=False)
    assert d["has_closure"].sum() == (d[["P_km3", "ET_km3", "dS_km3"]].notna().all(axis=1)).sum()
    # the original balance is untouched
    assert not bal.df["ET_km3"].equals(best.df["ET_km3"])


def test_with_et_product_rejects_unknown_product():
    with pytest.raises(KeyError):
        with_et_product(_balance(), "nope")
