import json
from datetime import date

import pandas as pd
import pytest

from study import net, sources

RATE_PAGE = """<table>
<tr><th>調整日期</th><th>重貼現率</th></tr>
<tr><td>2004/12/13</td><td>1.750</td></tr>
<tr><td>2004/10/01</td><td>1.625</td></tr>
<tr><td>2008/12/12</td><td>2.000</td></tr>
</table>"""

CBC_JSON = {"meta": {"title": "t"}, "data": {
    "structure": {"Table1": [{"data": "重貼現率"}, {"data": "擔保放款融通利率"}]},
    "dataSets": [["2001M11", "2.250", "2.625"], ["2001M12", "2.125", "-"], ["2002M01", "-", "2.500"]]}}

DGBAS_MONTHLY = {"meta": {}, "data": {
    "dataSets": [{"series": {"0": {"observations": {"0": [80.18], "1": [79.69]}},
                             "1": {"observations": {"0": [81.0], "1": [81.5]}}}}],
    "structure": {"dimensions": {
        "series": [{"name": "項目", "values": [{"id": "1", "name": "CPI"}, {"id": "3", "name": "Core"}]}],
        "observation": [{"values": [{"id": "1998-M1", "name": "87年1月"}, {"id": "1998-M2", "name": "87年2月"}]}]}}}}

DGBAS_QUARTERLY = {"meta": {}, "data": {
    "dataSets": [{"series": {"0:0:0": {"observations": {"0": [2180707], "1": [2204325]}}}}],
    "structure": {"dimensions": {
        "series": [{"name": "類別", "values": [{"id": "1", "name": "金額"}]},
                   {"name": "計價方式", "values": [{"id": "2", "name": "實質"}]},
                   {"name": "項目", "values": [{"id": "1", "name": "GDP"}]}],
        "observation": [{"values": [{"id": "1998-Q1", "name": "87年第1季"}, {"id": "1998-Q2", "name": "87年第2季"}]}]}}}}

FRED_CSV = b"observation_date,FEDFUNDS\n2001-11-01,2.09\n2001-12-01,1.82\n"


@pytest.fixture
def serve(tmp_path, monkeypatch):
    """Answer every download with `body`, and cache into a fresh folder."""
    monkeypatch.setattr(sources, "RAW", tmp_path)

    def set_body(body: bytes):
        monkeypatch.setattr(net, "_download", lambda url, user_agent=net.BROWSER_UA: body)
        return tmp_path
    return set_body


def test_parse_rate_table():
    assert sources.parse_rate_table(RATE_PAGE) == [
        (date(2004, 10, 1), 1.625), (date(2004, 12, 13), 1.75), (date(2008, 12, 12), 2.0)]


def test_rate_table_errata(serve):
    serve(RATE_PAGE.encode())
    rows = sources.cbc_rate_table()
    assert (date(2004, 12, 31), 1.75) in rows
    assert all(d != date(2004, 12, 13) for d, _ in rows)


def test_rate_table_without_rows_is_not_cached(serve):
    folder = serve(b"<html>maintenance</html>")
    with pytest.raises(ValueError, match="no rate rows"):
        sources.cbc_rate_table()
    assert list(folder.iterdir()) == []


def test_cbc_monthly_parses_and_drops_dash(serve):
    serve(json.dumps(CBC_JSON).encode())
    s = sources.cbc_monthly("EG2AM01", "重貼現率")
    assert list(s.index) == [pd.Period("2001-11", "M"), pd.Period("2001-12", "M")]
    assert list(s) == [2.25, 2.125]


def test_cbc_monthly_unknown_column_names_the_columns(serve):
    serve(json.dumps(CBC_JSON).encode())
    with pytest.raises(KeyError, match="擔保放款融通利率"):
        sources.cbc_monthly("EG2AM01", "沒有這欄")


def test_dgbas_parses_months_and_quarters(serve):
    serve(json.dumps(DGBAS_MONTHLY).encode())
    m = sources.dgbas("A030601015", "1+3...M", "1998-01", "1998-02")
    assert list(m.columns) == ["CPI", "Core"]
    assert list(m.index) == [pd.Period("1998-01", "M"), pd.Period("1998-02", "M")]
    assert m.loc[pd.Period("1998-02", "M"), "Core"] == 81.5
    serve(json.dumps(DGBAS_QUARTERLY).encode())
    q = sources.dgbas("A018102030", "1.2.1.Q", "1998-01", "1998-06")
    assert list(q.columns) == ["金額_實質_GDP"]
    assert list(q.index) == [pd.Period("1998Q1", "Q"), pd.Period("1998Q2", "Q")]
    assert q.iloc[1, 0] == 2204325


def test_dgbas_error_reply_is_not_cached(serve):
    folder = serve("參數錯誤(Parameter error)".encode())
    with pytest.raises(RuntimeError, match="參數錯誤"):
        sources.dgbas("A030601015", "1+3...M", "1998-01", "1998-02")
    assert list(folder.iterdir()) == []


def test_fred_parses_csv(serve):
    serve(FRED_CSV)
    s = sources.fred("FEDFUNDS")
    assert list(s.index) == [pd.Period("2001-11", "M"), pd.Period("2001-12", "M")]
    assert list(s) == [2.09, 1.82]


def test_fred_html_reply_is_not_cached(serve):
    folder = serve(b"<html>Too many requests</html>")
    with pytest.raises(RuntimeError):
        sources.fred("FEDFUNDS")
    assert list(folder.iterdir()) == []


def test_fred_uses_python_user_agent(serve, monkeypatch):
    seen = {}

    def record(url, user_agent="unset"):
        seen["ua"] = user_agent
        return FRED_CSV
    monkeypatch.setattr(net, "_download", record)
    sources.fred("FEDFUNDS")
    assert seen["ua"] is None


def test_announcements_parse_dates():
    a = sources.announcements()
    assert len(a) == 42
    row = a[a.effective_date == pd.Timestamp("2016-07-01")].iloc[0]
    assert row.announce_date == pd.Timestamp("2016-06-30")
