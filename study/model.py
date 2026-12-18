"""The partial-adjustment Taylor rule: design matrix, OLS, long-run coefficients and projections."""
from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.stats.diagnostic import acorr_breusch_godfrey

from study.config import BG_LAGS


@dataclass(frozen=True)
class Spec:
    name: str = "main"
    rate: str = "rate"
    inflation: str = "cpi_yoy"
    gap: str = "gap_hp"
    extra: tuple[str, ...] = ()
    est_start: str = "2002Q1"
    ar_lags: int = 1

    @property
    def drivers(self) -> list[str]:
        return [self.inflation, self.gap, *self.extra]


def _lag(s: pd.Series, k: int) -> pd.Series:
    return pd.Series(s.to_numpy(), index=s.index + k).reindex(s.index)  # by period, so a hole stays a hole


def design(df: pd.DataFrame, spec: Spec, start: str, end: str) -> tuple[pd.Series, pd.DataFrame]:
    cols = {"const": pd.Series(1.0, index=df.index)}
    for k in range(1, spec.ar_lags + 1):
        cols[f"{spec.rate}_lag{k}"] = _lag(df[spec.rate], k)
    for v in spec.drivers:
        cols[f"{v}_lag1"] = _lag(df[v], 1)
    window = slice(pd.Period(start, "Q"), pd.Period(end, "Q"))
    X = pd.DataFrame(cols).loc[window]
    y = df[spec.rate].loc[window]
    full = pd.concat([y, X], axis=1)
    if full.isna().any().any():
        missing = {c: [str(q) for q in full.index[full[c].isna()]] for c in full.columns if full[c].isna().any()}
        raise ValueError(f"missing values in the regression rows: {missing}")
    return y, X


def fit(df: pd.DataFrame, spec: Spec, start: str, end: str, cov_type: str = "nonrobust"):
    y, X = design(df, spec, start, end)
    return sm.OLS(y, X).fit(cov_type=cov_type)


def long_run(res, spec: Spec) -> dict:
    """rho = sum of rate lags; each driver's long-run effect b/(1-rho) with a delta-method s.e.

    With rho at or above one the rate never settles, so the long-run effects are None, not a meaningless ratio.
    """
    params, cov = res.params, res.cov_params()
    lags = [f"{spec.rate}_lag{k}" for k in range(1, spec.ar_lags + 1)]
    rho = params[lags].sum()
    out = {"rho": rho, "rho_se": float(np.sqrt(cov.loc[lags, lags].to_numpy().sum()))}
    if rho >= 1:
        return out | {k: None for v in spec.drivers for k in (v, f"{v}_se")}
    for v in spec.drivers:
        b = params[f"{v}_lag1"]
        grad = pd.Series(0.0, index=params.index)
        grad[lags] = b / (1 - rho) ** 2
        grad[f"{v}_lag1"] = 1 / (1 - rho)
        out[v] = b / (1 - rho)
        out[f"{v}_se"] = float(np.sqrt(grad @ cov @ grad))
    return out


def bg_pvalue(res, lags: int = BG_LAGS) -> float:
    return float(acorr_breusch_godfrey(res, nlags=lags, result_object=False)[1])  # [1] is the LM p-value


def one_step(params: np.ndarray, df: pd.DataFrame, spec: Spec, start: str, end: str) -> pd.Series:
    """Fitted rate each quarter from the actual rate of the quarters before it."""
    X = design(df, spec, start, end)[1]
    return pd.Series(X.to_numpy() @ np.asarray(params), index=X.index, name="one_step")


def simulate(params: np.ndarray, x: np.ndarray, init: np.ndarray, shocks: np.ndarray | None) -> np.ndarray:
    """Dynamic path that feeds on its own lags; params (n, k) or (k,), x (H, m), init oldest first, shocks (n, H)."""
    P = np.atleast_2d(params)
    p = len(init)
    a, b = P[:, 1:1 + p], P[:, 1 + p:]
    exo = P[:, :1] + b @ x.T  # (n, H): constant plus the drivers
    n = max(len(P), 1 if shocks is None else len(shocks))
    hist = np.tile(np.asarray(init, float), (n, 1))  # newest last
    out = np.empty((n, len(x)))
    for h in range(len(x)):
        i = exo[:, h] + (a * hist[:, ::-1]).sum(axis=1)  # a_1 pairs with the newest rate
        if shocks is not None:
            i = i + shocks[:, h]
        out[:, h] = i
        hist = np.column_stack([hist[:, 1:], i])
    return out
