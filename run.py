"""From raw data to results: `uv run python run.py data|freeze`."""
import sys

from study import quarterly, report, sources
from study.config import DATA, RESULTS

QUARTERLY = DATA / "quarterly.csv"
SPEC = RESULTS / "spec.json"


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


if __name__ == "__main__":
    steps = {"data": data, "freeze": freeze}
    steps[sys.argv[1] if len(sys.argv) > 1 else "data"]()
