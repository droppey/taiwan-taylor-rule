"""Fresh downloads into a temporary folder: do the sources still answer in the format the cache holds?"""
import pytest

from study import config, sources

pytestmark = pytest.mark.live


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "RAW", tmp_path)


def test_cbc_rate_table_live(fresh):
    assert sources.cbc_rate_table()[-1][1] > 0


def test_cbc_api_live(fresh):
    assert len(sources.cbc_monthly(*config.DISCOUNT)) > 400


def test_dgbas_live(fresh):
    funid, query, start, end = config.CPI_QUERY
    df = sources.dgbas(funid, query, "2025-01", "2025-03")
    assert df.shape == (3, 2)


def test_fred_live(fresh):
    assert sources.fred("FEDFUNDS").index[0].year == 1954
