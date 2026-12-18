import json

import numpy as np
import pandas as pd
import pytest

from study import report
from study.config import RESULTS
from tests.synthetic import rule_data


@pytest.fixture
def df():
    return rule_data(n=101, start="2001Q3", seed=21)


def test_freeze_uses_only_estimation_data(df):
    before = report.freeze(df)
    blind = df.copy()
    blind.loc[pd.Period("2018Q1", "Q"):, :] = np.nan
    assert report.freeze(blind) == before
    assert before["est"] == ["2002Q1", "2017Q4"] and before["n"] == 64


def test_freeze_adds_lag_only_when_bg_rejects(df, monkeypatch):
    monkeypatch.setattr(report.model, "bg_pvalue", lambda res, lags=4: 0.01)
    frozen = report.freeze(df)
    assert frozen["ar_lags"] == 2 and frozen["bg_p"] == 0.01
    assert list(frozen["params"]) == ["const", "rate_lag1", "rate_lag2", "cpi_yoy_lag1", "gap_hp_lag1"]
    monkeypatch.setattr(report.model, "bg_pvalue", lambda res, lags=4: 0.5)
    assert report.freeze(df)["ar_lags"] == 1


def test_freeze_reports_long_run(df):
    frozen = report.freeze(df)
    assert set(frozen["long_run"]) == {"rho", "rho_se", "cpi_yoy", "cpi_yoy_se", "gap_hp", "gap_hp_se"}
    assert frozen["long_run"]["rho"] == pytest.approx(frozen["params"]["rate_lag1"])


def test_write_json_is_stable(tmp_path):
    path = tmp_path / "out" / "x.json"
    report.write_json({"b": 1.5, "a": "Δ"}, path)
    assert path.read_bytes() == '{\n  "b": 1.5,\n  "a": "Δ"\n}\n'.encode()
    assert json.loads(path.read_text(encoding="utf-8")) == {"b": 1.5, "a": "Δ"}


# ---- results (Task 6): the whole pipeline on fake data, with few draws ----

VARIANT_KEYS = {"coef", "long_run", "n", "r2", "sigma", "rho_corrected", "rmsd", "p", "verdict", "chow",
                "episode", "path", "one_step"}


@pytest.fixture(scope="module")
def fake():
    from tests.synthetic import full_data
    df = full_data(seed=31)
    frozen = report.freeze(df)
    return df, frozen, report.build(df, frozen, n_boot=200, size_sets=8, size_draws=100)


def test_every_variant_is_reported(fake):
    _, _, res = fake
    assert set(res["variants"]) == {"main", "core", "hamilton", "overnight", "fed_fx", "since_1998"}
    for name, v in res["variants"].items():
        assert set(v) == VARIANT_KEYS, name
        assert all(c["se_hc1"] > 0 for c in v["coef"].values()), name
        assert v["verdict"] in ("deviation", "no deviation detected")
        assert len(v["path"]["quarter"]) == 35 and v["path"]["quarter"][0] == "2018Q1"
    assert set(res) == {"meta", "variants", "mde", "power", "split_2020", "without_2008q4", "inflation_pull",
                        "probit", "series", "size"}
    assert set(res["inflation_pull"]) == {"main", "core", "fed_fx"}
    assert len(res["inflation_pull"]["main"]["pull"]) == 35 and res["without_2008q4"]["dropped"] == ["2008Q4"]
    assert res["meta"]["ar_lags"] == 1 and res["meta"]["n_boot"] == 200


def test_variants_use_their_own_columns_and_start(fake):
    _, _, res = fake
    v = res["variants"]
    assert "core_yoy_lag1" in v["core"]["coef"] and "gap_hamilton_lag1" in v["hamilton"]["coef"]
    assert "rate_on_lag1" in v["overnight"]["coef"] and {"fedfunds_lag1", "ntd_yoy_lag1"} <= set(v["fed_fx"]["coef"])
    assert v["main"]["n"] == 64 and v["since_1998"]["n"] == 80


def test_variants_use_the_frozen_lags(fake):
    df, frozen, _ = fake
    res = report.build(df, {**frozen, "ar_lags": 2}, n_boot=50, size_sets=2, size_draws=50)
    assert all(any(k.endswith("_lag2") for k in v["coef"]) for v in res["variants"].values())


def test_main_path_is_the_bootstrap_band(fake):
    from study import inference
    from study.model import Spec
    df, _, res = fake
    band = inference.band(inference.bootstrap(df, Spec(), n=200))
    assert res["variants"]["main"]["path"]["median"] == pytest.approx(band["median"].tolist())
    assert res["variants"]["main"]["path"]["lo"] == pytest.approx(band["lo"].tolist())


def test_no_nan_in_json(fake, tmp_path):
    _, _, res = fake
    path = tmp_path / "results.json"
    report.write_json(res, path)
    text = path.read_text(encoding="utf-8")
    assert "NaN" not in text and "Infinity" not in text
    json.loads(text)


def test_power_curve_reported(fake):
    _, _, res = fake
    assert res["power"]["d"] == [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0]
    rates = res["power"]["rate"]
    assert all(0 <= x <= 1 for x in rates) and rates == sorted(rates)


def test_size_check_reported(fake):
    _, _, res = fake
    assert res["size"]["datasets"] == 8 and res["size"]["draws"] == 100
    assert 0 <= res["size"]["rate"] <= 1 and res["size"]["dgp_rho"] < 1


def test_results_refuse_without_spec(tmp_path):
    import run
    with pytest.raises(SystemExit, match="freeze"):
        run.results(spec_path=tmp_path / "missing.json")


def test_spec_check_ignores_float_noise_but_not_real_changes():
    # Other BLAS builds change the last digits (bg_p moved by 2.6e-11 under another OpenBLAS kernel).
    frozen = json.loads((RESULTS / "spec.json").read_text(encoding="utf-8"))
    noisy = json.loads(json.dumps(frozen))
    noisy["bg_p"] += 3e-11
    noisy["params"]["gap_hp_lag1"] *= 1 + 1e-12
    noisy["long_run"]["gap_hp_se"] *= 1 - 1e-12
    assert report.same_spec(noisy, frozen)
    for section, key, value in ((None, "ar_lags", 2), (None, "n", 63),
                                ("params", "rate_lag1", frozen["params"]["rate_lag1"] + 1e-4)):
        changed = json.loads(json.dumps(frozen))
        (changed[section] if section else changed)[key] = value
        assert not report.same_spec(changed, frozen), key
