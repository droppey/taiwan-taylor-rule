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
