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
