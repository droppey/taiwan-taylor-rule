"""From raw data to the paper: `uv run python run.py` (or one step: data|freeze|results|paper)."""
import json
import sys
from pathlib import Path

import typst

from study import figures, quarterly, report, sources
from study.config import DATA, PAPER, PDF_TIMESTAMP, RESULTS, ROOT

QUARTERLY = DATA / "quarterly.csv"
SPEC = RESULTS / "spec.json"
RESULTS_JSON = RESULTS / "results.json"
PDF = PAPER / "taylor-rule-taiwan.pdf"


def data() -> None:
    sources.download_all()
    df = quarterly.build()
    if (problems := quarterly.check(df)):
        raise SystemExit("data check failed:\n" + "\n".join(problems))
    quarterly.write(df, QUARTERLY)
    print(f"wrote {QUARTERLY.name}: {df.index[0]}–{df.index[-1]}, {len(df)} quarters")


def freeze() -> None:
    """Run once, before anything touches 2018 onward; its commit is the pre-registration."""
    frozen = report.freeze(quarterly.load(QUARTERLY))
    report.write_json(frozen, SPEC)
    print(f"ar_lags = {frozen['ar_lags']} (Breusch-Godfrey p = {frozen['bg_p']:.3f}), n = {frozen['n']}")
    for name, value in frozen["params"].items():
        print(f"  {name:14s} {value: .4f}")
    print("  long run: " + ", ".join(f"{k} {v:.3f}" for k, v in frozen["long_run"].items()))


def results(spec_path: Path = SPEC) -> dict:
    if not spec_path.exists():
        raise SystemExit(f"{spec_path.name} is missing: run `uv run python run.py freeze` first")
    frozen = json.loads(spec_path.read_text(encoding="utf-8"))
    df = quarterly.load(QUARTERLY)
    if not report.same_spec(report.freeze(df), frozen):
        raise SystemExit("the data no longer give the frozen specification: rebuild data/quarterly.csv "
                         "from data/raw, or re-freeze and say so in the paper")
    res = report.build(df, frozen)
    report.write_json(res, RESULTS_JSON)
    figures.path(res, PAPER / "fig1_path.svg")
    figures.data(res, PAPER / "fig2_data.svg")
    figures.errors(res, PAPER / "fig3_errors.svg")
    for name, v in res["variants"].items():
        print(f"{name:11s} rmsd {v['rmsd']:.3f}  p {v['p']:.4f}  {v['verdict']:22s} "
              f"Chow p {v['chow']['p']:.4f}  hikes {v['episode']['mean']:+.3f} "
              f"[{v['episode']['lo']:+.3f}, {v['episode']['hi']:+.3f}]")
    print(f"MDE {res['mde']}  split 2020 p {res['split_2020']['p']:.4f}  "
          f"size {res['size']['rate']:.3f} ({res['size']['datasets']} sets, rho {res['size']['dgp_rho']:.3f})")
    return res


def paper(output: Path = PDF) -> None:
    # Typst's bundled fonts only and a fixed timestamp, so the same results give the same PDF bytes anywhere.
    typst.compile(str(PAPER / "main.typ"), output=str(output), root=str(ROOT),
                  timestamp=PDF_TIMESTAMP, ignore_system_fonts=True)
    print(f"wrote {output.name}")


if __name__ == "__main__":
    steps = {"data": data, "freeze": freeze, "results": results, "paper": paper}
    if len(sys.argv) > 1:
        steps[sys.argv[1]]()
    else:
        data()
        results()
        paper()
