import json
import re

import typst

import run
from study.config import PAPER, RESULTS, ROOT

MAIN = PAPER / "main.typ"
# Decimals main.typ may contain: set values (test level, band ends, power target, p-value display floor).
SET_DECIMALS = {"0.05", "0.8", "0.9", "0.95", "0.001"}
# Whole-number percentages that are set values or facts: the CBC's 0%-2% range, test level and bands, widths.
SET_PERCENTS = {"0", "2", "5", "80", "90", "95", "100"}
REQUIRED = {"taylor1993", "clarida2000", "orphanides2001", "chow1960", "hodrick1997",
            "hamilton2018", "breusch1978", "godfrey1978", "chen2010"}


def test_every_reference_has_url_or_doi():
    entries = re.split(r"\n(?=@)", (PAPER / "refs.bib").read_text(encoding="utf-8").strip())
    keys = {re.match(r"@\w+\{([^,]+),", e).group(1) for e in entries}
    assert REQUIRED <= keys, REQUIRED - keys
    missing = [e.split(",", 1)[0] for e in entries if not re.search(r"^\s*(url|doi)\s*=", e, re.M)]
    assert not missing, missing


def test_no_result_numbers_typed_by_hand():
    text = MAIN.read_text(encoding="utf-8")
    assert 'json("/results/results.json")' in text
    decimals = set(re.findall(r"(?<![\w.])\d*\.\d+(?![\d.]|pt|mm|cm|em|fr)", text))
    assert decimals <= SET_DECIMALS, decimals - SET_DECIMALS
    percents = set(re.findall(r"(?<![\w.])(\d+)\s*%", text))
    assert percents <= SET_PERCENTS, percents - SET_PERCENTS


def test_paper_compiles(tmp_path):
    out = tmp_path / "paper.pdf"
    run.paper(out)
    body = out.read_bytes()
    assert body.startswith(b"%PDF") and len(body) > 50_000


def test_pdf_is_deterministic(tmp_path):
    a, b = tmp_path / "a.pdf", tmp_path / "b.pdf"
    run.paper(a)
    run.paper(b)
    assert a.read_bytes() == b.read_bytes()


def _query(label: str) -> list:
    return json.loads(typst.query(str(MAIN), f"<{label}>", root=str(ROOT), ignore_system_fonts=True))


def _texts(node) -> list[str]:
    if isinstance(node, dict):
        return ([node["text"]] if isinstance(node.get("text"), str) else []) + \
            [t for v in node.values() for t in _texts(v)]
    if isinstance(node, list):
        return [t for v in node for t in _texts(v)]
    return []


def _results() -> dict:
    return json.loads((RESULTS / "results.json").read_text(encoding="utf-8"))


def test_paper_shows_every_quarters_hike_probability():
    shown = sorted(float(t) for t in _texts(_query("tab-probit")) if re.fullmatch(r"\d\.\d\d", t))
    expected = sorted(_results()["probit"]["p_hike"])
    assert len(shown) == len(expected)
    assert all(abs(a - b) <= 0.005 + 1e-9 for a, b in zip(shown, expected))


def test_paper_says_where_the_hike_episode_result_holds():
    v = _results()["variants"]
    inside = sorted(k for k, x in v.items() if x["episode"]["lo"] <= x["episode"]["mean"] <= x["episode"]["hi"])
    meta = _query("episode-robustness")
    assert meta, "the paper has no <episode-robustness> metadata"
    assert sorted(meta[0]["value"]["inside"]) == inside
    assert sorted(meta[0]["value"]["outside"]) == sorted(set(v) - set(inside))


def test_paper_corrections_from_review():
    text = MAIN.read_text(encoding="utf-8")
    assert "at the end of quarter $t$" not in text   # i_t is the rate after the quarter's announced decisions
    assert "could only have caught" not in text      # detection is under one half even at two points
    assert "size check was announced" in text        # its code was written after the first run
    assert "B.p_robust" in text                      # supplement B's robust p-values are reported
