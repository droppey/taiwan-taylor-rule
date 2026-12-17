from datetime import date

import numpy as np
import pandas as pd
import pytest
from statsmodels.tsa.filters.hp_filter import hpfilter

from study import config, quarterly, sources

Q = lambda s: pd.Period(s, "Q")  # noqa: E731


@pytest.fixture(scope="module")
def real():
    """The repo's cached CBC data: offline, the same bytes every run."""
    return sources.cbc_rate_table(), sources.announcements(), sources.cbc_monthly(*config.DISCOUNT)


@pytest.fixture(scope="module")
def rate(real):
    return quarterly.policy_rate(*real, "1996Q1", "2026Q3")


def test_announced_quarter_not_effective_quarter(rate, real):
    # announced 2016-06-30, effective 2016-07-01: the cut belongs to 2016Q2
    assert rate[Q("2016Q2")] == 1.375
    assert real[2][pd.Period("2016-06", "M")] == 1.5


def test_multiple_changes_in_a_quarter_use_the_last(rate):
    assert rate[Q("2008Q3")] == 3.5
    assert rate[Q("2008Q4")] == 2.0  # four cuts that quarter


def test_pre_2002_uses_month_end(rate, real):
    assert rate[Q("2001Q4")] == 2.125
    assert rate[Q("1998Q1")] == real[2][pd.Period("1998-03", "M")]
    assert rate.index[0] == Q("1996Q1") and rate.index[-1] == Q("2026Q3")


def test_change_without_announcement_raises(real):
    table, ann, month_end = real
    ann = ann[ann.effective_date != pd.Timestamp("2016-07-01")]
    with pytest.raises(ValueError, match="2016-07-01"):
        quarterly.policy_rate(table, ann, month_end, "2002Q1", "2017Q4")


def test_rate_matches_month_end_except_six_quarters(rate, real):
    month_end = real[2]
    since = rate[Q("2002Q1"):]
    differ = {str(q) for q, r in since.items() if r != month_end[q.asfreq("M", "end")]}
    assert differ == {"2004Q3", "2005Q2", "2010Q3", "2011Q1", "2011Q2", "2016Q2"}


def test_incomplete_quarter_raises():
    months = pd.period_range("2005-01", "2005-12", freq="M").delete(4)  # no 2005-05
    m = pd.Series(1.0, index=months)
    with pytest.raises(ValueError, match="2005Q2"):
        quarterly.quarterly_mean(m, "2005Q1", "2005Q4")


def test_quarterly_mean_by_hand():
    m = pd.Series([1.0, 2.0, 6.0, 4.0, 4.0, 4.0], index=pd.period_range("2005-01", "2005-06", freq="M"))
    q = quarterly.quarterly_mean(m, "2005Q1", "2005Q2")
    assert q.to_dict() == {Q("2005Q1"): 3.0, Q("2005Q2"): 4.0}


def test_yoy_by_hand():
    q = pd.Series([100, 101, 102, 103, 110, 99.99], index=pd.period_range("2000Q1", "2001Q2", freq="Q"))
    y = quarterly.yoy(q)
    assert y[:4].isna().all()
    assert y[Q("2001Q1")] == pytest.approx(10.0)
    assert y[Q("2001Q2")] == pytest.approx(-1.0)
    m = pd.Series(np.arange(100.0, 113.0), index=pd.period_range("2000-01", "2001-01", freq="M"))
    assert quarterly.yoy(m)[pd.Period("2001-01", "M")] == pytest.approx(12.0)


def test_hamilton_gap_of_a_line_is_zero():
    x = pd.Series(50 + 2.0 * np.arange(40), index=pd.period_range("1990Q1", periods=40, freq="Q"))
    gap = quarterly.hamilton_gap(x, min_obs=6)
    assert gap[:16].isna().all()  # 11 quarters of lags, then 6 regression rows
    assert np.abs(gap[16:]).max() < 1e-8


def test_hamilton_gap_ignores_future():
    rng = np.random.default_rng(2)
    x = pd.Series(np.cumsum(rng.normal(0.8, 1.0, 80)), index=pd.period_range("1990Q1", periods=80, freq="Q"))
    changed = x.copy()
    changed[61:] += 5.0
    pd.testing.assert_series_equal(quarterly.hamilton_gap(x)[:61], quarterly.hamilton_gap(changed)[:61])


def test_one_sided_gap_ignores_future():
    rng = np.random.default_rng(1)
    x = pd.Series(np.cumsum(rng.normal(0.8, 1.0, 80)), index=pd.period_range("1990Q1", periods=80, freq="Q"))
    gap = quarterly.hp_gap_one_sided(x)
    changed = x.copy()
    changed[61:] += 5.0  # quarters after t = 60
    again = quarterly.hp_gap_one_sided(changed)
    assert gap[:39].isna().all() and gap[39:].notna().all()
    pd.testing.assert_series_equal(gap[:61], again[:61])
    assert not np.allclose(gap[61:], again[61:])


def test_one_sided_gap_is_last_cycle_of_each_prefix():
    rng = np.random.default_rng(2)
    x = pd.Series(np.cumsum(rng.normal(0.8, 1.0, 60)), index=pd.period_range("1990Q1", periods=60, freq="Q"))
    gap = quarterly.hp_gap_one_sided(x)
    assert gap.iloc[49] == pytest.approx(hpfilter(x.iloc[:50], 1600)[0].iloc[-1])
    assert gap.iloc[-1] == pytest.approx(hpfilter(x, 1600)[0].iloc[-1])


def test_check_passes():
    df = quarterly.build()
    assert list(df.columns) == ["rate", "rate_on", "cpi_yoy", "core_yoy", "gap_hp", "gap_hamilton",
                                "fedfunds", "ntd_yoy"]
    assert df.index[0] == Q(config.FIRST_Q) and df.index[-1] == Q(config.EVAL[1])
    assert quarterly.check(df) == []


def test_check_reports_missing_values():
    df = quarterly.build()
    df.loc[Q("2010Q2"), "cpi_yoy"] = np.nan
    assert any("2010Q2" in p for p in quarterly.check(df))


def test_write_and_load_round_trip(tmp_path):
    df = pd.DataFrame({"rate": [1.0, 1.25]}, index=pd.period_range("2002Q1", "2002Q2", freq="Q"))
    path = tmp_path / "q.csv"
    quarterly.write(df, path)
    assert path.read_bytes() == b"quarter,rate\n2002Q1,1.0\n2002Q2,1.25\n"
    pd.testing.assert_frame_equal(quarterly.load(path), df, check_names=False)


@pytest.mark.parametrize("hole", ["drop", "nan"])
def test_gap_in_gdp_raises_with_the_quarter(monkeypatch, hole):
    # The HP and Hamilton filters index GDP by position, so a hole before 1997 would shift them silently.
    gdp = pd.DataFrame({"gdp": np.linspace(100, 120, 20)}, index=pd.period_range("1982Q1", periods=20, freq="Q"))
    if hole == "drop":
        gdp = gdp.drop(Q("1983Q2"))
    else:
        gdp.loc[Q("1983Q2"), "gdp"] = np.nan
    monkeypatch.setattr(quarterly.sources, "dgbas", lambda *a: gdp)
    with pytest.raises(ValueError, match="1983Q2"):
        quarterly._log_gdp()
