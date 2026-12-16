import pytest

from study import figures, report
from tests.synthetic import full_data


@pytest.fixture(scope="module")
def res():
    df = full_data(seed=41)
    return report.clean(report.build(df, report.freeze(df), n_boot=100, size_sets=2, size_draws=50))


@pytest.mark.parametrize("draw", [figures.path, figures.data, figures.errors])
def test_svg_is_deterministic(res, tmp_path, draw):
    a, b = tmp_path / "a.svg", tmp_path / "b.svg"
    draw(res, a)
    draw(res, b)
    assert a.read_bytes() == b.read_bytes()
    body = a.read_bytes()
    assert body.startswith(b"<?xml") and b"<svg" in body
    assert b"<dc:date>" not in body and b"\r\n" not in body
