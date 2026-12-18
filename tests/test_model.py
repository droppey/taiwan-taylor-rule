from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from study import model
from study.model import Spec
from tests.synthetic import rule_data

Q = lambda s: pd.Period(s, "Q")  # noqa: E731


@pytest.fixture
def small():
    index = pd.period_range("2000Q1", "2001Q4", freq="Q")
    return pd.DataFrame({"rate": np.arange(1.0, 9.0), "cpi_yoy": np.arange(10.0, 18.0),
                         "gap_hp": np.arange(20.0, 28.0), "fedfunds": np.arange(30.0, 38.0)}, index=index)


def test_design_lags_and_columns(small):
    y, X = model.design(small, Spec(), "2000Q3", "2001Q4")
    assert list(X.columns) == ["const", "rate_lag1", "cpi_yoy_lag1", "gap_hp_lag1"]
    assert list(y.index) == list(pd.period_range("2000Q3", "2001Q4", freq="Q"))
    assert list(y) == [3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
    assert X.loc[Q("2000Q3")].tolist() == [1.0, 2.0, 11.0, 21.0]
    y2, X2 = model.design(small, Spec(ar_lags=2, extra=("fedfunds",)), "2000Q3", "2001Q4")
    assert list(X2.columns) == ["const", "rate_lag1", "rate_lag2", "cpi_yoy_lag1", "gap_hp_lag1", "fedfunds_lag1"]
    assert X2.loc[Q("2001Q4")].tolist() == [1.0, 7.0, 6.0, 16.0, 26.0, 36.0]


def test_design_rejects_missing_values(small):
    small.loc[Q("2000Q4"), "cpi_yoy"] = np.nan
    with pytest.raises(ValueError, match=r"cpi_yoy_lag1.*2001Q1"):
        model.design(small, Spec(), "2000Q3", "2001Q4")
    with pytest.raises(ValueError, match="2000Q1"):  # the first quarter has no lag at all
        model.design(small, Spec(), "2000Q1", "2000Q2")


def test_fit_recovers_known_params():
    df = rule_data(400, sigma=0.05, seed=3)
    res = model.fit(df, Spec(), str(df.index[1]), str(df.index[-1]))
    truth = {"const": 0.2, "rate_lag1": 0.9, "cpi_yoy_lag1": 0.15, "gap_hp_lag1": 0.05}
    for name, value in truth.items():
        assert abs(res.params[name] - value) < 3 * res.bse[name], name


def test_fit_supports_hc1():
    df = rule_data(100, sigma=0.1, seed=9)
    ols = model.fit(df, Spec(), str(df.index[1]), str(df.index[-1]))
    hc1 = model.fit(df, Spec(), str(df.index[1]), str(df.index[-1]), cov_type="HC1")
    np.testing.assert_allclose(hc1.params, ols.params)
    assert (hc1.bse > 0).all() and not np.allclose(hc1.bse, ols.bse)


def test_long_run_by_hand():
    names = ["const", "rate_lag1", "cpi_yoy_lag1", "gap_hp_lag1"]
    params = pd.Series([0.1, 0.8, 0.3, 0.05], index=names)
    cov = pd.DataFrame(np.diag([0.02, 0.01, 0.04, 0.0025]), index=names, columns=names)
    cov.loc["rate_lag1", "cpi_yoy_lag1"] = cov.loc["cpi_yoy_lag1", "rate_lag1"] = 0.005
    res = SimpleNamespace(params=params, cov_params=lambda: cov)
    lr = model.long_run(res, Spec())
    assert lr["rho"] == pytest.approx(0.8)
    assert lr["cpi_yoy"] == pytest.approx(1.5)
    assert lr["gap_hp"] == pytest.approx(0.25)
    # gradient of b/(1-rho): d/drho = 0.3/0.2^2 = 7.5, d/db = 1/0.2 = 5
    assert lr["cpi_yoy_se"] == pytest.approx(np.sqrt(7.5**2 * 0.01 + 5**2 * 0.04 + 2 * 7.5 * 5 * 0.005))
    assert lr["rho_se"] == pytest.approx(0.1)


def test_long_run_sums_two_lags():
    names = ["const", "rate_lag1", "rate_lag2", "cpi_yoy_lag1", "gap_hp_lag1"]
    params = pd.Series([0.1, 1.1, -0.3, 0.3, 0.05], index=names)
    res = SimpleNamespace(params=params, cov_params=lambda: pd.DataFrame(np.eye(5) * 0.01, index=names, columns=names))
    lr = model.long_run(res, Spec(ar_lags=2))
    assert lr["rho"] == pytest.approx(0.8) and lr["cpi_yoy"] == pytest.approx(1.5)
    assert lr["rho_se"] == pytest.approx(np.sqrt(0.02))


def test_long_run_is_undefined_at_a_unit_root():
    names = ["const", "rate_lag1", "cpi_yoy_lag1", "gap_hp_lag1"]
    for rho in (1.0, 1.001):  # 1.0 used to divide by zero
        res = SimpleNamespace(params=pd.Series([0.1, rho, 0.3, 0.05], index=names),
                              cov_params=lambda: pd.DataFrame(np.eye(4) * 0.01, index=names, columns=names))
        lr = model.long_run(res, Spec())
        assert lr["rho"] == pytest.approx(rho) and lr["cpi_yoy"] is None and lr["gap_hp_se"] is None


def test_one_step_uses_actual_lags(small):
    params = np.array([0.1, 0.5, 0.2, -0.1])
    fitted = model.one_step(params, small, Spec(), "2001Q1", "2001Q2")
    # 2001Q2 uses the actual 2001Q1 rate (5.0), not the fitted 2001Q1 value
    assert fitted[Q("2001Q1")] == pytest.approx(0.1 + 0.5 * 4.0 + 0.2 * 13.0 - 0.1 * 23.0)
    assert fitted[Q("2001Q2")] == pytest.approx(0.1 + 0.5 * 5.0 + 0.2 * 14.0 - 0.1 * 24.0)


def test_simulate_by_hand():
    params = np.array([0.1, 0.5, 0.2])
    x = np.array([[1.0], [2.0], [3.0]])
    path = model.simulate(params, x, np.array([2.0]), None)
    assert path.shape == (1, 3)
    np.testing.assert_allclose(path[0], [1.3, 1.15, 1.275])
    shocked = model.simulate(params, x, np.array([2.0]), np.array([[0.1, 0.0, 0.0]]))
    np.testing.assert_allclose(shocked[0], [1.4, 1.2, 1.3])


def test_simulate_with_two_lags():
    params = np.array([[0.0, 0.6, 0.3, 0.0], [0.0, 0.5, 0.0, 0.0]])
    path = model.simulate(params, np.zeros((3, 1)), np.array([1.0, 2.0]), None)  # init oldest first
    np.testing.assert_allclose(path, [[1.5, 1.5, 1.35], [1.0, 0.5, 0.25]])


def test_simulate_one_params_many_shocks():
    shocks = np.array([[0.0, 0.0], [1.0, 0.0]])
    path = model.simulate(np.array([0.0, 0.5, 0.0]), np.zeros((2, 1)), np.array([2.0]), shocks)
    np.testing.assert_allclose(path, [[1.0, 0.5], [2.0, 1.0]])


def test_bg_detects_autocorrelation():
    sticky = rule_data(200, phi=0.6, seed=4)
    res = model.fit(sticky, Spec(), str(sticky.index[1]), str(sticky.index[-1]))
    assert model.bg_pvalue(res) < 0.05
    clean = rule_data(200, phi=0.0, seed=4)
    res = model.fit(clean, Spec(), str(clean.index[1]), str(clean.index[-1]))
    assert model.bg_pvalue(res) > 0.05
