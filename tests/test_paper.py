import re

import run
from study.config import PAPER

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
