"""Freeze the specification on the estimation period, then run every variant and write the results."""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

from study import inference, model
from study.config import ALPHA, EST, EVAL, LONG_START, N_BOOT, SEED, SIZE_DRAWS, SIZE_SETS
from study.inference import Boot
from study.model import Spec

POWER_GRID = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0]  # shifts (pp) at which detection is reported

# DESIGN.md §5: the main rule and the robustness variants, all with the frozen number of rate lags
VARIANTS = {
    "main": {},
    "core": {"inflation": "core_yoy"},
    "hamilton": {"gap": "gap_hamilton"},
    "overnight": {"rate": "rate_on"},
    "fed_fx": {"extra": ("fedfunds", "ntd_yoy")},
    "since_1998": {"est_start": LONG_START},
}


def freeze(df: pd.DataFrame) -> dict:
    """The one permitted choice, made on 2002Q1-2017Q4 only: add a second rate lag if Breusch-Godfrey rejects."""
    bg = model.bg_pvalue(model.fit(df, Spec(ar_lags=1), *EST))
    spec = Spec(ar_lags=2 if bg < ALPHA else 1)
    res = model.fit(df, spec, *EST)
    return {"ar_lags": spec.ar_lags, "bg_p": bg, "est": list(EST), "n": int(res.nobs),
            "params": {k: float(v) for k, v in res.params.items()},
            "long_run": {k: None if v is None else float(v) for k, v in model.long_run(res, spec).items()}}


def same_spec(a, b, rel: float = 1e-6, tol: float = 1e-9) -> bool:
    """Equal up to floating-point noise: another BLAS build changes the last digits, a data change far more."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same_spec(a[k], b[k], rel, tol) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same_spec(x, y, rel, tol) for x, y in zip(a, b))
    if isinstance(a, float) or isinstance(b, float):
        nums = (int, float)
        return isinstance(a, nums) and isinstance(b, nums) and math.isclose(a, b, rel_tol=rel, abs_tol=tol)
    return a == b


def _quarters(index) -> list[str]:
    return [str(q) for q in index]


def _inflation_pull(df: pd.DataFrame, spec: Spec, res) -> dict:
    """How far the inflation term alone moves the projection: the rule's path without shocks, minus the same
    path with the inflation response set to zero."""
    x = model.design(df, spec, *EVAL)[1]
    params = res.params.to_numpy()
    none = params.copy()
    none[list(res.params.index).index(f"{spec.inflation}_lag1")] = 0.0
    drivers, init = x.to_numpy()[:, 1 + spec.ar_lags:], inference._init(df, spec, EVAL[0])
    pull = model.simulate(params, drivers, init, None)[0] - model.simulate(none, drivers, init, None)[0]
    return {"quarter": _quarters(x.index), "pull": pull.tolist()}


def _without(df: pd.DataFrame, spec: Spec, quarters: list[str]) -> dict:
    """The rule re-estimated without some quarters: a description of which quarters drive a coefficient."""
    y, X = model.design(df, spec, spec.est_start, EST[1])
    keep = ~X.index.isin(pd.PeriodIndex(quarters, freq="Q"))
    res = sm.OLS(y[keep], X[keep]).fit()
    return {"dropped": quarters, "coef": {k: {"b": res.params[k], "se": res.bse[k], "p": res.pvalues[k]}
                                          for k in res.params.index}}


def _variant(df: pd.DataFrame, spec: Spec, n_boot: int) -> tuple[dict, Boot]:
    res = model.fit(df, spec, spec.est_start, EST[1])
    hc1 = model.fit(df, spec, spec.est_start, EST[1], cov_type="HC1")
    boot = inference.bootstrap(df, spec, n=n_boot)
    band = inference.band(boot)
    actual = df[spec.rate].reindex(boot.quarters)
    test = inference.rmsd_test(actual, boot)
    errors = actual - model.one_step(res.params.to_numpy(), df, spec, *EVAL)
    return {
        "coef": {k: {"b": res.params[k], "se": res.bse[k], "se_hc1": hc1.bse[k], "p": res.pvalues[k]}
                 for k in res.params.index},
        "long_run": model.long_run(res, spec),
        "n": int(res.nobs), "r2": res.rsquared, "sigma": math.sqrt(res.scale),
        "rho_corrected": boot.truth[1:1 + spec.ar_lags].sum(),
        "rmsd": test["rmsd"], "p": test["p"], "verdict": inference.verdict(test["p"]),
        "chow": inference.chow(df, spec),
        "episode": inference.episode(df, spec, boot),
        "path": {"quarter": _quarters(boot.quarters), "actual": actual.tolist(),
                 **{c: band[c].tolist() for c in ("median", "lo", "hi")}},
        "one_step": {"quarter": _quarters(errors.index), "error": errors.tolist()},
    }, boot


def build(df: pd.DataFrame, frozen: dict, n_boot: int = N_BOOT, size_sets: int = SIZE_SETS,
          size_draws: int = SIZE_DRAWS) -> dict:
    """Every number the paper reports. Runs only after the freeze commit."""
    specs = {name: Spec(name=name, ar_lags=frozen["ar_lags"], **kw) for name, kw in VARIANTS.items()}
    variants, boots = {}, {}
    for name, spec in specs.items():
        variants[name], boots[name] = _variant(df, spec, n_boot)
    main = specs["main"]
    probit = inference.ordered_probit(df, main)
    series = df.loc[pd.Period(EST[0], "Q"):pd.Period(EVAL[1], "Q"), ["rate", "cpi_yoy", "gap_hp"]]
    return clean({
        "meta": {"est": list(EST), "eval": list(EVAL), "n_boot": n_boot, "seed": SEED,
                 "ar_lags": frozen["ar_lags"], "bg_p": frozen["bg_p"]},
        "variants": variants,
        "mde": inference.mde(boots["main"]),
        "power": {"d": POWER_GRID, "rate": [inference.detection_rate(boots["main"], d) for d in POWER_GRID]},
        "split_2020": inference.split_wald(df, main),
        # added after an outside review: what drives the negative inflation response, and what it does
        "without_2008q4": _without(df, main, ["2008Q4"]),
        "inflation_pull": {k: _inflation_pull(df, s, model.fit(df, s, s.est_start, EST[1]))
                           for k, s in specs.items() if k in ("main", "core", "fed_fx")},
        "probit": {"quarter": _quarters(probit.index), **{c: probit[c].tolist() for c in probit.columns}},
        "series": {"quarter": _quarters(series.index), **{c: series[c].tolist() for c in series.columns}},
        "size": inference.size(df, main, boots["main"], size_sets, size_draws),
    })


def clean(obj):
    """Plain JSON types: numpy scalars to Python, tuples to lists, NaN and infinities to None."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, np.ndarray)):
        return [clean(v) for v in obj]
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        return float(obj) if math.isfinite(obj) else None
    return obj


def write_json(obj: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False)
    path.write_bytes((text + "\n").encode("utf-8"))
