"""The old rule's path by bootstrap, and the tests of whether the CBC kept to it."""
from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from statsmodels.miscmodels.ordinal_model import OrderedModel

from study import model
from study.config import ALPHA, BAND, EPISODE_BAND, EVAL, HIKES, MDE_MAX, MDE_STEP, N_BOOT, POWER, SEED, SPLIT_B
from study.model import Spec


@dataclass
class Boot:
    quarters: pd.PeriodIndex
    paths: np.ndarray   # (n, H) simulated rates over the comparison period
    params: np.ndarray  # (n, k) bias-corrected coefficients each path was projected with
    base: np.ndarray    # (k,) OLS coefficients from the actual data
    resid: np.ndarray   # centred, rescaled residuals of the actual estimation
    truth: np.ndarray   # (k,) bias-corrected coefficients that generate the rebuilt samples
    raw: np.ndarray     # (n, k) OLS coefficients re-estimated on each rebuilt sample


def _windows(spec: Spec, evaluate: tuple[str, str]) -> tuple[tuple[str, str], tuple[str, str]]:
    """Estimation runs from spec.est_start to the quarter before the comparison period."""
    return (spec.est_start, str(pd.Period(evaluate[0], "Q") - 1)), evaluate


def _init(df: pd.DataFrame, spec: Spec, before: str) -> np.ndarray:
    """The p actual rates just before quarter `before`, oldest first."""
    q = pd.Period(before, "Q")
    return df[spec.rate].loc[[q - k for k in range(spec.ar_lags, 0, -1)]].to_numpy(float)


def _reestimate(gen: np.ndarray, drivers: np.ndarray, init: np.ndarray, resid: np.ndarray,
                rng: np.random.Generator, n: int) -> np.ndarray:
    """Rebuild n estimation samples from rule `gen` and resampled shocks; OLS on each, returns (n, k)."""
    T, p = len(drivers), len(init)
    rebuilt = model.simulate(gen, drivers, init, resid[rng.integers(0, len(resid), (n, T))])
    hist = np.concatenate([np.tile(init, (n, 1)), rebuilt], axis=1)
    lags = np.stack([hist[:, p - k:p - k + T] for k in range(1, p + 1)], axis=2)  # (n, T, p)
    Xb = np.concatenate([np.ones((n, T, 1)), lags, np.broadcast_to(drivers, (n, *drivers.shape))], axis=2)
    Xt = Xb.transpose(0, 2, 1)
    return np.linalg.solve(Xt @ Xb, Xt @ rebuilt[..., None])[..., 0]


def _stationary(row: np.ndarray, p: int) -> bool:
    """Every root of the rate's AR(p) part inside the unit circle: the companion matrix's largest |eigenvalue| < 1."""
    companion = np.eye(p, k=-1)
    companion[0] = row[1:1 + p]
    return bool(np.abs(np.linalg.eigvals(companion)).max() < 1)


def _correct(raw: np.ndarray, bias: np.ndarray, p: int) -> np.ndarray:
    """Kilian (1998): a row that is already non-stationary is left as it is; otherwise subtract the bias,
    shrinking the correction in 0.01 steps while it would make the row non-stationary."""
    out = raw - bias
    for j in range(len(raw)):
        if not _stationary(raw[j], p):
            out[j] = raw[j]
            continue
        share = 1.0
        while share > 0 and not _stationary(raw[j] - share * bias, p):
            share = round(share - 0.01, 2)
        out[j] = raw[j] - max(share, 0.0) * bias
    return out


def bootstrap(df: pd.DataFrame, spec: Spec, evaluate: tuple[str, str] = EVAL, n: int = N_BOOT,
              seed: int = SEED) -> Boot:
    """Bias-corrected residual bootstrap (Kilian 1998) of the rule's dynamic path over the comparison period.

    OLS understates rho in a short persistent sample; without the correction the paths revert too fast
    and the RMSD test rejects a true rule far more often than 5% of the time.
    """
    (est_start, est_end), (ev_start, ev_end) = _windows(spec, evaluate)
    p = spec.ar_lags
    y, X = model.design(df, spec, est_start, est_end)
    Xa, ya = X.to_numpy(), y.to_numpy()
    base = np.linalg.lstsq(Xa, ya, rcond=None)[0]
    T, k = Xa.shape
    resid = ya - Xa @ base
    resid = (resid - resid.mean()) * np.sqrt(T / (T - k))  # OLS residuals understate the shocks
    drivers, init = Xa[:, 1 + p:], _init(df, spec, est_start)
    rng = np.random.default_rng(seed)

    bias = _reestimate(base, drivers, init, resid, rng, n).mean(axis=0) - base
    truth = _correct(base[None, :], bias, p)[0]
    raw = _reestimate(truth, drivers, init, resid, rng, n)
    params = _correct(raw, bias, p)

    # project each draw forward from the actual rates before the comparison period
    future = model.design(df, spec, ev_start, ev_end)[1].to_numpy()[:, 1 + p:]
    shocks = resid[rng.integers(0, T, (n, len(future)))]
    paths = model.simulate(params, future, _init(df, spec, ev_start), shocks)
    if not np.isfinite(paths).all():
        raise RuntimeError("bootstrap produced non-finite paths: a re-estimated rule exploded")
    return Boot(pd.period_range(ev_start, ev_end, freq="Q"), paths, params, base, resid, truth, raw)


def band(boot: Boot, q: tuple[float, float] = BAND) -> pd.DataFrame:
    return pd.DataFrame({"median": np.median(boot.paths, axis=0),
                         "lo": np.quantile(boot.paths, q[0], axis=0),
                         "hi": np.quantile(boot.paths, q[1], axis=0)}, index=boot.quarters)


def _rmsd(paths: np.ndarray, centre: np.ndarray) -> np.ndarray:
    return np.sqrt(((paths - centre) ** 2).mean(axis=-1))


def rmsd_test(actual: pd.Series, boot: Boot) -> dict:
    """Is the actual path farther from the median path than the simulated paths usually are?"""
    a = actual.reindex(boot.quarters)
    if a.isna().any():
        raise ValueError(f"actual rate missing in {[str(q) for q in a.index[a.isna()]]}")
    centre = np.median(boot.paths, axis=0)
    stat = float(_rmsd(a.to_numpy(float), centre))
    sims = _rmsd(boot.paths, centre)
    return {"rmsd": stat, "p": float((1 + (sims >= stat).sum()) / (1 + len(sims)))}


def chow(df: pd.DataFrame, spec: Spec, evaluate: tuple[str, str] = EVAL) -> dict:
    """Chow (1960) predictive failure test: F with (n2, n1 - k) degrees of freedom."""
    (start, est_end), (_, ev_end) = _windows(spec, evaluate)
    short, pooled = model.fit(df, spec, start, est_end), model.fit(df, spec, start, ev_end)
    n1, k = int(short.nobs), len(short.params)
    n2 = int(pooled.nobs) - n1
    F = ((pooled.ssr - short.ssr) / n2) / (short.ssr / (n1 - k))
    return {"F": float(F), "df1": n2, "df2": n1 - k, "p": float(stats.f.sf(F, n2, n1 - k))}


def episode(df: pd.DataFrame, spec: Spec, boot: Boot, window: tuple[str, str] = HIKES, seed: int = SEED) -> dict:
    """Mean one-step error over the window, and the 95% band it would fall in under the old rule."""
    y, X = model.design(df, spec, *window)
    Xa = X.to_numpy()
    fitted = Xa @ boot.base
    rng = np.random.default_rng([seed, 1])  # its own stream, apart from the bootstrap's draws
    e = boot.resid[rng.integers(0, len(boot.resid), (len(boot.params), len(y)))]
    null = (Xa @ boot.truth + e - boot.raw @ Xa.T).mean(axis=1)  # mirrors actual - OLS fit under the old rule
    lo, hi = np.quantile(null, EPISODE_BAND)
    return {"mean": float((y.to_numpy() - fitted).mean()), "lo": float(lo), "hi": float(hi)}


def detection_rate(boot: Boot, d: float) -> float:
    """Share of simulated paths shifted by +d or -d for which the RMSD test gives p < ALPHA."""
    centre = np.median(boot.paths, axis=0)
    sims = np.sort(_rmsd(boot.paths, centre))
    n = len(sims)
    hits = 0
    for sign in (1, -1):
        stat = _rmsd(boot.paths + sign * d, centre)
        at_least = n - np.searchsorted(sims, stat, side="left")  # simulated RMSDs >= stat
        hits += ((1 + at_least) / (1 + n) < ALPHA).sum()
    return float(hits / (2 * n))


def mde(boot: Boot) -> float | None:
    """Smallest persistent shift (on the MDE_STEP grid) the main test detects with probability POWER."""
    for step in range(1, round(MDE_MAX / MDE_STEP) + 1):
        d = round(step * MDE_STEP, 10)
        if detection_rate(boot, d) >= POWER:
            return d
    return None


def split_wald(df: pd.DataFrame, spec: Spec, split: str = SPLIT_B, end: str = EVAL[1]) -> dict:
    """Supplement B: do the constant and both responses change from `split` on (rho shared)?

    The Wald test with ordinary standard errors is the one specified in advance; the robust p-values,
    HC1 standard errors and residual spreads were added after a review of the draft.
    """
    y, X = model.design(df, spec, spec.est_start, end)
    post = (X.index >= pd.Period(split, "Q")).astype(float)
    moved = ["const", f"{spec.inflation}_lag1", f"{spec.gap}_lag1"]
    for c in moved:
        X[f"post_{c}"] = X[c] * post
    ols = sm.OLS(y, X)
    res = ols.fit()
    R = np.zeros((len(moved), X.shape[1]))
    for row, c in enumerate(moved):
        R[row, X.columns.get_loc(f"post_{c}")] = 1.0
    t = res.f_test(R)
    robust = {"HC1": ols.fit(cov_type="HC1"), "HC3": ols.fit(cov_type="HC3"),
              "HAC4": ols.fit(cov_type="HAC", cov_kwds={"maxlags": 4})}
    tests = {k: r.f_test(R) for k, r in robust.items()}
    return {"F": float(np.squeeze(t.fvalue)), "df1": int(t.df_num), "df2": int(t.df_denom),
            "p": float(np.squeeze(t.pvalue)),
            "p_robust": {k: float(np.squeeze(r.pvalue)) for k, r in tests.items()},
            "F_robust": {k: float(np.squeeze(r.fvalue)) for k, r in tests.items()},
            # the responses before the split, from this same regression, so the changes have a baseline
            "before": {c: {"b": float(res.params[c]), "se_hc1": float(robust["HC1"].bse[c])} for c in moved},
            "resid_sd": {"before": float(res.resid[post == 0].std()), "after": float(res.resid[post == 1].std())},
            "coef": {f"post_{c}": {"b": float(res.params[f"post_{c}"]), "se": float(res.bse[f"post_{c}"]),
                                   "p": float(res.pvalues[f"post_{c}"]),
                                   "se_hc1": float(robust["HC1"].bse[f"post_{c}"])} for c in moved}}


def _decisions(y: pd.Series, X: pd.DataFrame, spec: Spec) -> np.ndarray:
    return np.sign(np.round(y.to_numpy() - X[f"{spec.rate}_lag1"].to_numpy(), 6)).astype(int)


def ordered_probit(df: pd.DataFrame, spec: Spec, evaluate: tuple[str, str] = EVAL) -> pd.DataFrame:
    """Cut / hold / hike probabilities for each comparison quarter, from a probit fit on the estimation period."""
    (start, est_end), (ev_start, ev_end) = _windows(spec, evaluate)
    y, X = model.design(df, spec, start, est_end)
    endog = pd.Series(pd.Categorical(_decisions(y, X, spec), categories=[-1, 0, 1], ordered=True), index=X.index)
    res = OrderedModel(endog, X.drop(columns="const"), distr="probit").fit(method="bfgs", disp=False)
    if not res.mle_retvals["converged"]:
        raise RuntimeError("the ordered probit did not converge")
    y2, X2 = model.design(df, spec, ev_start, ev_end)
    prob = np.asarray(res.model.predict(res.params, exog=X2.drop(columns="const")))
    return pd.DataFrame({"p_cut": prob[:, 0], "p_hold": prob[:, 1], "p_hike": prob[:, 2],
                         "actual": _decisions(y2, X2, spec)}, index=X2.index)


def size(df: pd.DataFrame, spec: Spec, boot: Boot, sets: int, draws: int, seed: int = SEED) -> dict:
    """How often the main test rejects a rule that did not change: `sets` fake rate histories drawn from
    the bias-corrected estimated rule with the actual drivers, each run through the whole test."""
    p = spec.ar_lags
    y, X = model.design(df, spec, spec.est_start, str(boot.quarters[-1]))
    rng = np.random.default_rng([seed, 2])  # its own stream
    shocks = boot.resid[rng.integers(0, len(boot.resid), (sets, len(y)))]
    histories = model.simulate(boot.truth, X.to_numpy()[:, 1 + p:], _init(df, spec, spec.est_start), shocks)
    evaluate = (str(boot.quarters[0]), str(boot.quarters[-1]))
    rejected = 0
    for r in range(sets):
        fake = df.copy()
        fake.loc[y.index, spec.rate] = histories[r]
        rejected += rmsd_test(fake[spec.rate], bootstrap(fake, spec, evaluate=evaluate, n=draws, seed=r))["p"] < ALPHA
    return {"datasets": sets, "draws": draws, "rate": rejected / sets, "dgp_rho": float(boot.truth[1:1 + p].sum())}


def verdict(p: float) -> str:
    return "deviation" if p < ALPHA else "no deviation detected"
