"""Fake quarterly data that follows a known rule, for testing the model and the tests."""
import numpy as np
import pandas as pd


def rule_data(n: int = 99, c: float = 0.2, a: tuple[float, ...] = (0.9,), b_pi: float = 0.15, b_y: float = 0.05,
              sigma: float = 0.1, phi: float = 0.0, seed: int = 0, start: str = "2001Q4",
              shift: float = 0.0, shift_from: str | None = None) -> pd.DataFrame:
    """i_t = c + sum a_k i_{t-k} + b_pi pi_{t-1} + b_y y_{t-1} + u_t, with u_t = phi u_{t-1} + e_t.

    From quarter `shift_from` on, the constant is c + shift: the rule itself changes.
    """
    rng = np.random.default_rng(seed)
    p = len(a)
    burn = 50
    T = n + burn
    moved = T if shift_from is None else burn + (pd.Period(shift_from, "Q") - pd.Period(start, "Q")).n
    pi, y, u, i = np.zeros(T), np.zeros(T), np.zeros(T), np.zeros(T)
    i[:p] = c / (1 - sum(a))
    for t in range(1, T):
        pi[t] = 0.3 + 0.7 * pi[t - 1] + rng.normal(0, 0.5)
        y[t] = 0.8 * y[t - 1] + rng.normal(0, 1.0)
        u[t] = phi * u[t - 1] + rng.normal(0, sigma)
        if t >= p:
            i[t] = c + shift * (t >= moved) + sum(a[k] * i[t - 1 - k] for k in range(p)) + b_pi * pi[t - 1] + b_y * y[t - 1] + u[t]
    index = pd.period_range(start, periods=n, freq="Q")
    return pd.DataFrame({"rate": i[burn:], "cpi_yoy": pi[burn:], "gap_hp": y[burn:]}, index=index)


def full_data(seed: int = 0) -> pd.DataFrame:
    """Every column of data/quarterly.csv, 1996Q1-2026Q3 like the real file, rate on a 0.25 grid so holds happen."""
    df = rule_data(n=123, start="1996Q1", seed=seed)
    df["rate"] = (df["rate"] * 4).round() / 4
    rng = np.random.default_rng(seed + 1)
    n = len(df)
    df["rate_on"] = df["rate"] - 0.5 + rng.normal(0, 0.05, n)
    df["core_yoy"] = 0.6 * df["cpi_yoy"] + rng.normal(0, 0.2, n)
    df["gap_hamilton"] = df["gap_hp"] + rng.normal(0, 0.5, n)
    df["fedfunds"] = 2 + 0.1 * rng.normal(0, 1, n).cumsum()
    df["ntd_yoy"] = rng.normal(0, 3, n)
    return df[["rate", "rate_on", "cpi_yoy", "core_yoy", "gap_hp", "gap_hamilton", "fedfunds", "ntd_yoy"]]
