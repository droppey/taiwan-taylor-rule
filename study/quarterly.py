"""The quarterly dataset: policy rate by announcement quarter, inflation, output gaps and the extras."""
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.tsa.filters.hp_filter import hpfilter

from study import sources
from study.config import (CPI_QUERY, CPI_YOY_OFFICIAL, DISCOUNT, EVAL, FEDFUNDS, FIRST_Q, GDP_QUERY,
                          GROWTH_QUERY, HAMILTON_H, HAMILTON_P, HP_LAMBDA, HP_MIN_OBS, NTD_USD, OVERNIGHT)

ANNOUNCED_FROM = pd.Period("2002Q1", "Q")  # the announcement table starts in 2002
COMPLETE_FROM = "1997Q1"                    # every column must exist from here (1998Q1 minus a lag, and more)
COLUMNS = ["rate", "rate_on", "cpi_yoy", "core_yoy", "gap_hp", "gap_hamilton", "fedfunds", "ntd_yoy"]


def policy_rate(table: list[tuple[date, float]], announcements: pd.DataFrame, month_end: pd.Series,
                start: str, end: str) -> pd.Series:
    """Discount rate after every decision announced up to each quarter; month-end values before 2002."""
    announced = dict(zip(announcements.effective_date.dt.date, announcements.announce_date))
    first = ANNOUNCED_FROM.start_time.date()
    level = [r for d, r in table if d < first][-1]  # in force when 2002 began
    changes = []
    for d, r in table:
        if d >= first:
            if d not in announced:
                raise ValueError(f"no announcement date for the change effective {d}")
            changes.append((pd.Period(announced[d], "Q"), r))
    out = {}
    for q in pd.period_range(start, end, freq="Q"):
        if q < ANNOUNCED_FROM:
            out[q] = month_end[q.asfreq("M", "end")]
        else:
            out[q] = ([level] + [r for aq, r in changes if aq <= q])[-1]
    return pd.Series(out, name="rate")


def quarterly_mean(m: pd.Series, start: str, end: str) -> pd.Series:
    quarters = pd.period_range(start, end, freq="Q")
    grouped = m.dropna().groupby(m.dropna().index.asfreq("Q"))
    counts = grouped.count().reindex(quarters, fill_value=0)
    if (short := [str(q) for q, n in counts.items() if n < 3]):
        raise ValueError(f"{m.name}: quarters with fewer than 3 months: {short}")
    return grouped.mean().reindex(quarters)


def yoy(s: pd.Series) -> pd.Series:
    lag = 12 if s.index.freqstr.startswith("M") else 4
    year_ago = pd.Series(s.to_numpy(), index=s.index + lag).reindex(s.index)  # by period, so a gap stays a gap
    return 100 * (s / year_ago - 1)


def hp_gap_one_sided(log_gdp: pd.Series, lamb: float = HP_LAMBDA, min_obs: int = HP_MIN_OBS) -> pd.Series:
    """HP cycle at t from the data up to t only: what a forecaster could have known then."""
    gap = pd.Series(np.nan, index=log_gdp.index, name="gap_hp")
    for t in range(min_obs - 1, len(log_gdp)):
        gap.iloc[t] = hpfilter(log_gdp.iloc[: t + 1], lamb)[0].iloc[-1]
    return gap


def hamilton_gap(log_gdp: pd.Series, h: int = HAMILTON_H, p: int = HAMILTON_P,
                 min_obs: int = HP_MIN_OBS) -> pd.Series:
    """Residual of y_t on a constant and y_{t-h}, ..., y_{t-h-p+1} (Hamilton 2018), with the regression run
    on the data up to t only, like the one-sided HP gap. Starts once `min_obs` regression rows exist."""
    y = log_gdp.to_numpy()
    first = h + p - 1
    X = np.array([[1.0] + [y[t - h - j] for j in range(p)] for t in range(first, len(y))])
    Y = y[first:]
    gap = pd.Series(np.nan, index=log_gdp.index, name="gap_hamilton")
    for i in range(min_obs - 1, len(Y)):
        beta = np.linalg.lstsq(X[:i + 1], Y[:i + 1], rcond=None)[0]
        gap.iloc[first + i] = Y[i] - X[i] @ beta
    return gap


def _cpi() -> tuple[pd.Series, pd.Series]:
    """Headline and core CPI, picked by name rather than position, so a reordered reply cannot swap them."""
    cpi = sources.dgbas(*CPI_QUERY)
    core = [c for c in cpi.columns if "核心" in c]
    headline = [c for c in cpi.columns if "核心" not in c]
    if len(core) != 1 or len(headline) != 1:
        raise ValueError(f"unexpected CPI columns: {list(cpi.columns)}")
    return cpi[headline[0]], cpi[core[0]]


def _log_gdp() -> pd.Series:
    gdp = sources.dgbas(*GDP_QUERY).iloc[:, 0]
    # The HP and Hamilton filters index GDP by position, so a hole would shift them without an error.
    full = pd.period_range(gdp.index[0], gdp.index[-1], freq="Q")
    if (holes := full.difference(gdp.dropna().index)).size:
        raise ValueError(f"real GDP has no value for {', '.join(map(str, holes))}")
    return 100 * np.log(gdp)


def build() -> pd.DataFrame:
    quarters = pd.period_range(FIRST_Q, EVAL[1], freq="Q")
    span = (FIRST_Q, EVAL[1])
    cpi, core = _cpi()
    log_gdp = _log_gdp()
    df = pd.DataFrame({
        "rate": policy_rate(sources.cbc_rate_table(), sources.announcements(),
                            sources.cbc_monthly(*DISCOUNT), *span),
        "rate_on": quarterly_mean(sources.cbc_monthly(*OVERNIGHT), *span),
        "cpi_yoy": yoy(quarterly_mean(cpi, *span)),
        "core_yoy": yoy(quarterly_mean(core, *span)),
        "gap_hp": hp_gap_one_sided(log_gdp),
        "gap_hamilton": hamilton_gap(log_gdp),
        "fedfunds": quarterly_mean(sources.fred(FEDFUNDS), *span),
        "ntd_yoy": yoy(quarterly_mean(sources.cbc_monthly(*NTD_USD), *span)),
    }).reindex(quarters)
    return df[COLUMNS]


def check(df: pd.DataFrame) -> list[str]:
    """Our arithmetic against the official figures, and no holes; an empty list means it passed."""
    problems = []
    holes = df.loc[pd.Period(COMPLETE_FROM, "Q"):, COLUMNS]
    for col in COLUMNS:
        if (missing := [str(q) for q in holes.index[holes[col].isna()]]):
            problems.append(f"{col} is missing in {missing}")
    cpi = _cpi()[0]
    diff = (yoy(cpi) - sources.cbc_monthly(*CPI_YOY_OFFICIAL)).dropna().abs()
    if diff.empty or diff.max() > 0.02:
        problems.append(f"CPI year-on-year vs EF07M01: {len(diff)} months, largest gap {diff.max():.3f} pp (limit 0.02)")
    growth = sources.dgbas(*GROWTH_QUERY).iloc[:, 0]
    gdp = np.exp(_log_gdp() / 100)
    gdiff = (yoy(gdp).reindex(growth.index) - growth).dropna()
    if len(gdiff) != len(growth) or gdiff.abs().max() >= 0.6 or abs(gdiff.mean()) >= 0.1:
        problems.append(f"GDP growth vs A018101010: largest gap {gdiff.abs().max():.2f} pp (limit 0.6), "
                        f"mean {gdiff.mean():.3f} (limit 0.1), {len(gdiff)}/{len(growth)} quarters")
    return problems


def write(df: pd.DataFrame, path: Path) -> None:
    df.to_csv(path, index_label="quarter", lineterminator="\n")


def load(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, index_col="quarter")
    df.index = pd.PeriodIndex(df.index, freq="Q")
    return df
