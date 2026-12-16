"""Freeze the specification on the estimation period, then run every variant and write the results."""
import json
from pathlib import Path

import pandas as pd

from study import model
from study.config import ALPHA, EST
from study.model import Spec


def freeze(df: pd.DataFrame) -> dict:
    """The one permitted choice, made on 2002Q1-2017Q4 only: add a second rate lag if Breusch-Godfrey rejects."""
    bg = model.bg_pvalue(model.fit(df, Spec(ar_lags=1), *EST))
    spec = Spec(ar_lags=2 if bg < ALPHA else 1)
    res = model.fit(df, spec, *EST)
    return {"ar_lags": spec.ar_lags, "bg_p": bg, "est": list(EST), "n": int(res.nobs),
            "params": {k: float(v) for k, v in res.params.items()},
            "long_run": {k: float(v) for k, v in model.long_run(res, spec).items()}}


def write_json(obj: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
