"""Parsers for the four sources: the CBC rate table, the CBC data API, DGBAS and FRED."""
import html
import io
import json
import re
from datetime import date, datetime

import pandas as pd

from study import net
from study.config import (CBC_API, CBC_URL, CPI_QUERY, CPI_YOY_OFFICIAL, DATA, DGBAS, DISCOUNT, FEDFUNDS,
                          FRED, GDP_QUERY, GROWTH_QUERY, NTD_USD, OVERNIGHT, RAW)

DATE = re.compile(r"\d{4}/\d{1,2}/\d{1,2}")
# The CBC table says 2004/12/13; the 2004-12-30 press release says the hike took effect on 12/31.
TABLE_ERRATA = {date(2004, 12, 13): date(2004, 12, 31)}


def _cells(tr: str) -> list[str]:
    return [html.unescape(re.sub(r"<[^>]+>", "", c)).strip()
            for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]


def parse_rate_table(page: str) -> list[tuple[date, float]]:
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S | re.I):
        cells = _cells(tr)
        if len(cells) >= 2 and (m := DATE.match(cells[0])):
            rows.append((datetime.strptime(m.group(), "%Y/%m/%d").date(), float(cells[1])))
    if not rows:
        raise ValueError("no rate rows found: the CBC page layout may have changed")
    if len({d for d, _ in rows}) != len(rows):
        raise ValueError("the rate table lists a date twice")
    return sorted(rows)


def cbc_rate_table() -> list[tuple[date, float]]:
    """Every discount-rate change the CBC lists, as (effective date, new rate)."""
    body = net.fetch(CBC_URL, RAW / "cbc_rates.html", lambda b: parse_rate_table(b.decode("utf-8")))
    return sorted((TABLE_ERRATA.get(d, d), r) for d, r in parse_rate_table(body.decode("utf-8")))


def _json_reply(source: str, body: bytes) -> dict:
    try:
        return json.loads(body)
    except ValueError:
        text = body[:200].decode("utf-8", "replace")
        raise RuntimeError(f"{source} did not answer with JSON: {text!r}") from None


def _check_cbc(body: bytes) -> None:
    data = _json_reply("CBC", body).get("data") or {}
    if not data.get("dataSets") or not data.get("structure", {}).get("Table1"):
        raise RuntimeError("CBC reply has no rows")


def cbc_monthly(code: str, column: str) -> pd.Series:
    body = net.fetch(f"{CBC_API}?FileName={code}", RAW / f"cbc_{code}.json", _check_cbc)
    data = json.loads(body)["data"]
    names = [c["data"] for c in data["structure"]["Table1"]]
    if column not in names:
        raise KeyError(f"{code} has no column {column!r}; columns: {names}")
    i = names.index(column) + 1  # each row starts with its month
    rows = [(r[0], r[i]) for r in data["dataSets"] if r[i] not in ("-", "")]
    index = pd.PeriodIndex([f"{m[:4]}-{m[5:]}" for m, _ in rows], freq="M")
    return pd.Series([float(v) for _, v in rows], index=index, name=column)


def _check_dgbas(body: bytes) -> None:
    data = _json_reply("DGBAS", body).get("data") or {}
    if not data.get("dataSets") or not data["dataSets"][0].get("series"):
        raise RuntimeError("DGBAS reply has no series")


def _period(dgbas_id: str) -> pd.Period:
    year, part = dgbas_id.split("-")  # "1998-M1" or "1998-Q1"
    if part[0] == "M":
        return pd.Period(f"{year}-{int(part[1:]):02d}", "M")
    return pd.Period(f"{year}{part}", "Q")


def dgbas(funid: str, query: str, start: str, end: str) -> pd.DataFrame:
    url = f"{DGBAS}?sys=220&sdmx={funid}/{query}&startTime={start}&endTime={end}"
    cache = RAW / f"dgbas_{funid}_{re.sub(r'[+.]', '_', query)}_{start}_{end}.json"
    data = json.loads(net.fetch(url, cache, _check_dgbas))["data"]
    dims = data["structure"]["dimensions"]
    periods = [_period(v["id"]) for v in dims["observation"][0]["values"]]
    columns = {}
    for key, s in data["dataSets"][0]["series"].items():
        name = "_".join(d["values"][int(i)]["name"] for d, i in zip(dims["series"], key.split(":")))
        columns[name] = pd.Series({periods[int(i)]: float(v[0]) for i, v in s["observations"].items()
                                   if v[0] is not None})
    df = pd.DataFrame(columns)
    df.index = pd.PeriodIndex(df.index)
    return df.sort_index()


def _check_fred(body: bytes) -> None:
    if not body.startswith(b"observation_date,"):
        raise RuntimeError(f"FRED did not answer with CSV: {body[:200]!r}")


def fred(series_id: str) -> pd.Series:
    # Python's own User-Agent: FRED times out on browser agents.
    body = net.fetch(f"{FRED}?id={series_id}", RAW / f"fred_{series_id}.csv", _check_fred, user_agent=None)
    df = pd.read_csv(io.BytesIO(body), na_values=".").dropna()
    index = pd.PeriodIndex(pd.to_datetime(df["observation_date"]), freq="M")
    return pd.Series(df[series_id].astype(float).to_numpy(), index=index, name=series_id)


def announcements() -> pd.DataFrame:
    """Announcement dates of every CBC decision since 2002 (copied from project 1-1)."""
    df = pd.read_csv(DATA / "announcements.csv", dtype=str, keep_default_na=False)
    for col in ("effective_date", "announce_date"):
        df[col] = pd.to_datetime(df[col])
    return df


def download_all() -> None:
    cbc_rate_table()
    for code, column in (DISCOUNT, OVERNIGHT, NTD_USD, CPI_YOY_OFFICIAL):
        cbc_monthly(code, column)
    for q in (CPI_QUERY, GDP_QUERY, GROWTH_QUERY):
        dgbas(*q)
    fred(FEDFUNDS)
