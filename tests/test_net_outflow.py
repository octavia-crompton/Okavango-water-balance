"""Net river outflow: gauge seasonality and its use in the balance."""
import numpy as np
import pandas as pd
import pytest

from src.balance import Balance, _set_residual, et_product_skill, with_net_outflow
from src.discharge import gauge_seasonality


def test_seasonality_sums_to_one_and_skips_incomplete_years():
    t = pd.date_range("1990-10-01", "1993-09-30")
    q = pd.Series(np.where(t.month == 3, 10.0, 1.0), index=t)
    q.loc["1992-03-01":"1992-03-31"] = np.nan          # water year 1992 loses its peak
    share, years = gauge_seasonality(q)
    assert years == [1991, 1993]
    assert share.sum() == pytest.approx(1)
    assert share[3] == pytest.approx(310 / (334 + 310))


def test_seasonality_calendar_year():
    t = pd.date_range("1990-01-01", "1991-12-30")
    assert gauge_seasonality(pd.Series(1.0, index=t), first_month=1)[1] == [1990]


def _balance():
    t = pd.date_range("2003-01-01", periods=24, freq="MS", name="date")
    df = pd.DataFrame({"P_km3": 5.0, "P_mm": 50.0, "ET_km3": 2.0, "ET_mm": 20.0,
                       "dS_km3": 0.0, "dS_mm": 0.0}, index=t)
    _set_residual(df, False)
    et = pd.DataFrame({"A": 2.0}, index=t)
    return Balance(df=df, et_km3_wide=et, et_mm_wide=et * 10, area_m2=1e11, ds_scheme="centered", has_qin=False)


def test_net_outflow_is_subtracted_and_original_untouched():
    bal = _balance()
    b = with_net_outflow(bal, pd.Series(np.arange(1, 13) / 4, index=range(1, 13)))
    assert b.df["resid_km3"].iloc[0] == pytest.approx(3 - 0.25)
    assert b.df["resid_mm"].iloc[23] == pytest.approx(30 - 30)
    assert (bal.df["resid_km3"] == 3).all() and not bal.has_qin
    assert b.flux_label == "P − ET − Q_net" and bal.flux_label == "P − ET"
    assert et_product_skill(b).loc["A", "bias_km3"] == pytest.approx(3 - 19.5 / 12)
    with pytest.raises(ValueError):
        with_net_outflow(b, pd.Series(1.0, index=range(1, 13)))


def test_not_in_median_keeps_product_but_not_in_median():
    from src.balance import assemble_balance
    t = pd.date_range("2003-01-01", periods=6, freq="MS")
    et = pd.concat([pd.DataFrame({"dataset": n, "date": t, "et_mm_mean": v, "et_km3_total": v / 10})
                    for n, v in (("A", 10.0), ("B", 20.0), ("C", 90.0))])
    p = pd.DataFrame({"date": t, "ppt_mm_mean": 50.0, "ppt_km3_total": 5.0})
    s = pd.DataFrame({"TWS_cm": 1.0, "TWS_km3": 1.0}, index=t)
    b = assemble_balance(et, p, s, 1e11, start="2003-01-01", min_et_products=2, not_in_median=("C",))
    assert (b.df["ET_mm"] == 15).all() and (b.df["n_et_products"] == 2).all()
    assert "C" in b.et_km3_wide


def test_with_precip_swaps_p_and_leaves_gaps():
    from src.balance import with_precip
    bal = _balance()
    t = bal.df.index[:12]                    # the product covers the first year only
    b = with_precip(bal, pd.DataFrame({"date": t, "ppt_mm_mean": 70.0, "ppt_km3_total": 7.0}), "X")
    assert b.p_source == "X" and bal.p_source == "CHIRPS"
    assert (b.df["resid_km3"].iloc[:12] == 5).all() and (b.df["resid_mm"].iloc[:12] == 50).all()
    assert b.df["has_closure"].sum() == 12 and bal.df["has_closure"].all()
