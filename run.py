"""From raw data to results: `uv run python run.py data`."""
import sys

from study import quarterly, sources
from study.config import DATA

QUARTERLY = DATA / "quarterly.csv"


def data() -> None:
    sources.download_all()
    df = quarterly.build()
    if (problems := quarterly.check(df)):
        raise SystemExit("data check failed:\n" + "\n".join(problems))
    quarterly.write(df, QUARTERLY)
    print(f"wrote {QUARTERLY.name}: {df.index[0]}–{df.index[-1]}, {len(df)} quarters")


if __name__ == "__main__":
    steps = {"data": data}
    steps[sys.argv[1] if len(sys.argv) > 1 else "data"]()
