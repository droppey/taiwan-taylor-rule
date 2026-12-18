import numpy as np
import pandas as pd
import pytest
from scipy import stats

from study import inference, model
from study.config import EVAL, HIKES
from study.inference import Boot
from study.model import Spec
from tests.synthetic import rule_data

N = 500  # bootstrap draws in tests, for speed


def data(**kw) -> pd.DataFrame:
    """64 estimation quarters (2002Q1-2017Q4) and 35 comparison quarters, plus the 2001Q4 lag."""
    return rule_data(n=100, start="2001Q4", **kw)


def actual(df: pd.DataFrame) -> pd.Series:
    return df["rate"].loc[pd.Period(EVAL[0], "Q"):pd.Period(EVAL[1], "Q")]


@pytest.fixture(scope="module")
def base():
    df = data(seed=11)
    return df, inference.bootstrap(df, Spec(), n=N, seed=7)


def test_same_seed_same_paths(base):
    df, boot = base
    again = inference.bootstrap(df, Spec(), n=N, seed=7)
    assert np.array_equal(boot.paths, again.paths) and np.array_equal(boot.params, again.params)
    assert not np.array_equal(boot.paths, inference.bootstrap(df, Spec(), n=N, seed=8).paths)


def test_bootstrap_shapes_and_base(base):
    df, boot = base
    assert boot.paths.shape == (N, 35) and boot.params.shape == (N, 4) and boot.raw.shape == (N, 4)
    assert list(boot.quarters) == list(pd.period_range(*EVAL, freq="Q"))
    res = model.fit(df, Spec(), "2002Q1", "2017Q4")
    np.testing.assert_allclose(boot.base, res.params.to_numpy())
    # centred residuals, scaled up by sqrt(T / (T - k)) because OLS residuals understate the shocks
    assert len(boot.resid) == 64 and abs(boot.resid.mean()) < 1e-12
    assert np.std(boot.resid) == pytest.approx(np.std(res.resid) * np.sqrt(64 / 60))


def test_bootstrap_starts_from_actual_2017q4(base):
    df, boot = base
    X = model.design(df, Spec(), "2018Q1", "2018Q1")[1].to_numpy()[0]  # its rate lag is the actual 2017Q4 rate
    shocks = boot.paths[:, 0] - boot.params @ X
    assert np.isclose(shocks[:, None], boot.resid[None, :]).any(axis=1).all()


def test_bias_correction_moves_rho_toward_truth():
    """OLS understates rho in 64 quarters; the corrected rule that generates the bootstrap samples should not."""
    ols, corrected = [], []
    for seed in range(20):
        boot = inference.bootstrap(data(seed=300 + seed, a=(0.95,), c=0.1), Spec(), n=N, seed=seed)
        ols.append(boot.base[1])
        corrected.append(boot.truth[1])
        assert boot.truth[1] < 1
        assert not ((boot.raw[:, 1] < 1) & (boot.params[:, 1] >= 1)).any()  # the correction never pushes rho past 1
    assert np.mean(ols) < np.mean(corrected)
    assert abs(np.mean(corrected) - 0.95) < abs(np.mean(ols) - 0.95)


def test_correction_checks_every_root_and_leaves_explosive_rows_alone():
    # AR(2) with a1 + a2 < 1 but a root near -1.11: the old sum check called it stationary
    assert not inference._stationary(np.array([0.0, -0.3, 0.9]), 2)
    assert inference._stationary(np.array([0.0, 1.1, -0.3]), 2)
    bias = np.array([0.0, -0.05, 0.0])
    raw = np.array([[0.1, 1.02, 0.0], [0.1, 0.9, 0.0], [0.1, 0.98, 0.0]])
    out = inference._correct(raw, bias, 1)
    assert out[0, 1] == raw[0, 1]                         # already explosive: Kilian leaves it uncorrected
    assert out[1, 1] == pytest.approx(0.95)               # full correction
    assert 0.98 <= out[2, 1] < 1                          # correction shrunk to stay below one


def test_band_orders_quantiles(base):
    _, boot = base
    b = inference.band(boot)
    assert list(b.columns) == ["median", "lo", "hi"] and list(b.index) == list(boot.quarters)
    assert (b.lo < b["median"]).all() and (b["median"] < b.hi).all()


def test_false_positive_rate():
    ps = []
    for seed in range(200):
        df = data(seed=1000 + seed)
        ps.append(inference.rmsd_test(actual(df), inference.bootstrap(df, Spec(), n=N, seed=seed))["p"])
    assert 0.01 <= np.mean(np.array(ps) < 0.05) <= 0.10


def test_detects_a_one_point_shift():
    hits = 0
    for seed in range(50):
        df = data(seed=2000 + seed)
        boot = inference.bootstrap(df, Spec(), n=N, seed=seed)
        hits += inference.rmsd_test(actual(df) + 1.0, boot)["p"] < 0.05
    assert hits >= 40


def test_rmsd_p_by_hand():
    paths = np.array([[0.0, 0.0], [1.0, 1.0], [2.0, 2.0], [3.0, 3.0]])
    boot = Boot(pd.period_range("2018Q1", periods=2, freq="Q"), paths, np.zeros((4, 3)), np.zeros(3), np.zeros(5),
                np.zeros(3), np.zeros((4, 3)))
    out = inference.rmsd_test(pd.Series([1.5, 1.5], index=boot.quarters), boot)
    # median 1.5: actual RMSD 0; simulated 1.5, 0.5, 0.5, 1.5 are all >= 0
    assert out == {"rmsd": 0.0, "p": 1.0}
    out = inference.rmsd_test(pd.Series([3.0, 3.0], index=boot.quarters), boot)
    assert out["rmsd"] == 1.5 and out["p"] == pytest.approx(3 / 5)


def test_paths_are_finite_near_unit_root():
    df = data(seed=5, a=(0.99,), c=0.02)
    boot = inference.bootstrap(df, Spec(), n=N, seed=1)
    assert np.isfinite(boot.paths).all()


def test_chow_matches_formula():
    df = data(seed=12)
    out = inference.chow(df, Spec())
    rss = lambda end: model.fit(df, Spec(), "2002Q1", end).ssr  # noqa: E731
    F = ((rss("2026Q3") - rss("2017Q4")) / 35) / (rss("2017Q4") / (64 - 4))
    assert (out["df1"], out["df2"]) == (35, 60)
    assert out["F"] == pytest.approx(F)
    assert out["p"] == pytest.approx(stats.f.sf(F, 35, 60))


def test_chow_detects_a_decision_change():
    assert inference.chow(data(seed=13, shift=0.5, shift_from="2018Q1"), Spec())["p"] < 0.001


def test_episode_band_contains_zero_without_change(base):
    df, boot = base
    out = inference.episode(df, Spec(), boot)
    assert out["lo"] < 0 < out["hi"]
    assert out["lo"] < out["mean"] < out["hi"]
    errors = df["rate"] - model.one_step(boot.base, df, Spec(), *HIKES)
    assert out["mean"] == pytest.approx(errors.dropna().mean())


def test_episode_flags_a_rule_change_in_the_window():
    df = data(seed=14, shift=0.3, shift_from=HIKES[0])
    out = inference.episode(df, Spec(), inference.bootstrap(df, Spec(), n=N, seed=2))
    assert out["mean"] > out["hi"]


def test_mde_detection_rises_with_d(base):
    _, boot = base
    rates = [inference.detection_rate(boot, d) for d in (0.0, 0.1, 0.3, 0.6, 1.2)]
    assert rates[0] == pytest.approx(0.05, abs=0.01)
    assert all(x < y for x, y in zip(rates, rates[1:]))
    d = inference.mde(boot)
    assert inference.detection_rate(boot, d) >= 0.8 > inference.detection_rate(boot, d - 0.05)


def test_mde_none_when_undetectable():
    rng = np.random.default_rng(0)
    boot = Boot(pd.period_range("2018Q1", periods=35, freq="Q"), rng.normal(0, 20, (N, 35)),
                np.zeros((N, 4)), np.zeros(4), np.zeros(64), np.zeros(4), np.zeros((N, 4)))
    assert inference.mde(boot) is None


def test_split_wald_detects_break():
    out = inference.split_wald(data(seed=15, shift=0.3, shift_from="2020Q1"), Spec())
    assert (out["df1"], out["df2"]) == (3, 99 - 7)
    assert out["p"] < 0.001
    assert set(out["coef"]) == {"post_const", "post_cpi_yoy_lag1", "post_gap_hp_lag1"}
    assert abs(out["coef"]["post_const"]["b"] - 0.3) < 3 * out["coef"]["post_const"]["se"]


def test_split_wald_no_break():
    assert inference.split_wald(data(seed=16), Spec())["p"] > 0.05


def test_ordered_probit_hikes_when_inflation_high():
    rng = np.random.default_rng(3)
    T = 100
    pi = np.zeros(T)
    rate = np.full(T, 2.0)
    for t in range(1, T):
        pi[t] = 0.4 + 0.7 * pi[t - 1] + rng.normal(0, 0.8)
        push = pi[t - 1] + rng.normal(0, 0.3)
        rate[t] = rate[t - 1] + 0.25 * (push > 2.0) - 0.25 * (push < 0.4)
    df = pd.DataFrame({"rate": rate, "cpi_yoy": pi, "gap_hp": rng.normal(0, 1, T)},
                      index=pd.period_range("2001Q4", periods=T, freq="Q"))
    out = inference.ordered_probit(df, Spec())
    assert list(out.columns) == ["p_cut", "p_hold", "p_hike", "actual"]
    assert list(out.index) == list(pd.period_range(*EVAL, freq="Q"))
    np.testing.assert_allclose(out[["p_cut", "p_hold", "p_hike"]].sum(axis=1), 1.0)
    assert set(out.actual) <= {-1, 0, 1}
    lagged = pd.Series(pi, index=df.index).shift(1).loc[out.index]
    assert out.p_hike[lagged > 2.3].mean() > 0.5 > out.p_hike[lagged < 0.3].mean()


def test_verdict_wording():
    assert inference.verdict(0.03) == "deviation"
    assert inference.verdict(0.2) == "no deviation detected"
    assert inference.verdict(0.05) == "no deviation detected"


def test_size_check_near_nominal(base):
    df, _ = base
    boot = inference.bootstrap(df, Spec(), n=300, seed=3)
    out = inference.size(df, Spec(), boot, sets=100, draws=300)
    assert out["datasets"] == 100 and out["dgp_rho"] == pytest.approx(boot.truth[1])
    assert 0.0 < out["rate"] <= 0.12


def test_size_uses_boot_evaluate_window():
    df = rule_data(n=85, start="2001Q4", seed=19)  # ends 2022Q4, before EVAL[1]
    boot = inference.bootstrap(df, Spec(), evaluate=("2018Q1", "2022Q4"), n=100, seed=5)
    out = inference.size(df, Spec(), boot, sets=5, draws=50)
    assert out["datasets"] == 5 and 0.0 <= out["rate"] <= 1.0


def test_split_wald_reports_robust_p_values():
    out = inference.split_wald(data(seed=15, shift=0.3, shift_from="2020Q1"), Spec())
    assert set(out["p_robust"]) == {"HC1", "HC3", "HAC4"}
    assert all(0 < p < 1 for p in out["p_robust"].values())
    assert out["p_robust"]["HC1"] != out["p"]
    assert all(c["se_hc1"] > 0 for c in out["coef"].values())
    assert set(out["resid_sd"]) == {"before", "after"} and min(out["resid_sd"].values()) > 0
    assert set(out["F_robust"]) == {"HC1", "HC3", "HAC4"} and out["F_robust"]["HC1"] != out["F"]
    assert set(out["before"]) == set(c.removeprefix("post_") for c in out["coef"])
