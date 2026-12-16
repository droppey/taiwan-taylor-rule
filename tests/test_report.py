import json

import numpy as np
import pandas as pd
import pytest

from study import report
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
