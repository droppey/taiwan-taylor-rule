"""The paper's three figures, as SVG files whose bytes do not change between runs."""
import io
from pathlib import Path

import matplotlib

matplotlib.use("svg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from study.config import HIKES  # noqa: E402

ACTUAL = "#257de0"     # categorical slot 1
PROJECTED = "#f47230"  # categorical slot 2 (below 3:1 on white, so it is always named by the legend)
INK, INK2 = "#191919", "#666666"
GRID, AXIS, SHADE = "#e7e7e7", "#c2c2c2", "#efefef"
DASH = (0, (6, 4))
STYLE = {
    "svg.hashsalt": "taylor-rule-taiwan", "svg.fonttype": "path",
    "font.family": "DejaVu Sans", "font.size": 8.5, "text.color": INK,
    "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "axes.linewidth": 0.8,
    "xtick.color": INK2, "ytick.color": INK2, "xtick.major.size": 0, "ytick.major.size": 0,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.8,
    "lines.solid_capstyle": "round", "lines.solid_joinstyle": "round",
    "legend.frameon": False, "legend.fontsize": 8,
}


def _x(quarters: list[str]) -> np.ndarray:
    """Quarter-end position on a year axis, so 2017Q4 sits at 2018.0."""
    return np.array([int(q[:4]) + int(q[-1]) / 4 for q in quarters])


def _save(fig, out: Path) -> None:
    buf = io.BytesIO()
    fig.savefig(buf, format="svg", metadata={"Date": None}, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_bytes(buf.getvalue().replace(b"\r\n", b"\n"))


def path(results: dict, out: Path) -> None:
    """Figure 1: the actual rate, and from 2018Q1 the projection of the 2002-2017 rule with its 90% band."""
    s, v = results["series"], results["variants"]["main"]["path"]
    xs = _x(s["quarter"])
    i0 = s["quarter"].index(v["quarter"][0]) - 1  # the projection leaves from the last actual quarter
    xp = np.r_[xs[i0], _x(v["quarter"])]
    start = s["rate"][i0]
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(6.5, 3.1))
        ax.fill_between(xp, np.r_[start, v["lo"]], np.r_[start, v["hi"]], color=PROJECTED, alpha=0.15,
                        linewidth=0, label="90% band")
        ax.plot(xs, s["rate"], color=ACTUAL, linewidth=2, label="Actual discount rate")
        ax.plot(xp, np.r_[start, v["median"]], color=PROJECTED, linewidth=2,
                label="Projection of the 2002–2017 rule (median)")
        ax.axvline(xs[i0], color=INK2, linewidth=1.5, linestyle=DASH)
        top = max(max(s["rate"]), max(v["hi"]))
        ax.text(xs[i0] + 0.15, top, "New governor", color=INK2, va="top", fontsize=8)
        ax.set_xlim(xs[0] - 0.25, xs[-1] + 0.25)
        bottom = min(0, np.floor(min(v["lo"])))  # a whole-point tick below the band, which goes under zero
        if bottom < 0:
            ax.axhline(0, color=AXIS, linewidth=0.8)
        ax.set_ylim(bottom=bottom)
        ax.set_ylabel("Percent")
        handles, labels = ax.get_legend_handles_labels()
        ax.legend([handles[i] for i in (1, 2, 0)], [labels[i] for i in (1, 2, 0)], loc="upper left")
        _save(fig, out)


def data(results: dict, out: Path) -> None:
    """Figure 2: the three series of the rule, 2002-2026."""
    s = results["series"]
    x = _x(s["quarter"])
    split = x[s["quarter"].index(results["variants"]["main"]["path"]["quarter"][0]) - 1]
    panels = [("rate", "Discount rate (%)"), ("cpi_yoy", "CPI inflation, year on year (%)"),
              ("gap_hp", "Output gap, one-sided HP filter (% of trend GDP)")]
    with plt.rc_context(STYLE):
        fig, axes = plt.subplots(3, 1, figsize=(6.5, 5.0), sharex=True)
        for ax, (col, title) in zip(axes, panels):
            if col != "rate":
                ax.axhline(0, color=AXIS, linewidth=0.8)
            ax.plot(x, s[col], color=ACTUAL, linewidth=1.6)
            ax.axvline(split, color=INK2, linewidth=1.2, linestyle=DASH)
            ax.set_title(title, loc="left", fontsize=8.5, color=INK)
        axes[0].text(split + 0.15, max(s["rate"]), "2018Q1", color=INK2, va="top", fontsize=8)
        axes[-1].set_xlim(x[0] - 0.25, x[-1] + 0.25)
        fig.tight_layout(h_pad=1.0)
        _save(fig, out)


def errors(results: dict, out: Path) -> None:
    """Figure 3: actual minus one-step prediction each quarter since 2018, with the hike episode shaded."""
    v = results["variants"]["main"]
    q, err = v["one_step"]["quarter"], np.array(v["one_step"]["error"], dtype=float)
    x = _x(q) - 0.125  # each bar at the middle of its quarter
    band = 1.96 * v["sigma"]
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(6.5, 3.0))
        lo, hi = _x([HIKES[0]])[0] - 0.25, _x([HIKES[1]])[0]
        ax.axvspan(lo, hi, color=SHADE, linewidth=0, zorder=0)
        ax.axhline(0, color=AXIS, linewidth=0.8, zorder=1)
        for sign in (1, -1):
            ax.axhline(sign * band, color=INK2, linewidth=1.5, linestyle=DASH, zorder=1)
        ax.bar(x, err, width=0.16, color=ACTUAL, zorder=2)
        span = max(np.abs(err).max(), band) * 1.25
        ax.set_ylim(-span, span)
        ax.text((lo + hi) / 2, span * 0.97, f"Hike episode {HIKES[0]}–{HIKES[1]}", ha="center", va="top",
                color=INK2, fontsize=8)
        ax.text(x[0] - 0.2, band * 1.04, "±1.96 × residual s.d. (2002–2017)", va="bottom", ha="left", color=INK2,
                fontsize=7.5)
        named = []
        for k in np.argsort(-np.abs(err)):  # name the two largest surprises a year or more apart
            if len(named) == 2:
                break
            if all(abs(k - j) >= 4 for j in named):
                named.append(k)
        for k in named:
            # beyond the bar and the dashed band line, whichever is farther out, so the line never crosses the label
            ax.text(x[k], np.sign(err[k]) * (max(abs(err[k]), band) + span * 0.04), q[k], ha="center",
                    va="bottom" if err[k] > 0 else "top", color=INK, fontsize=7.5)
        ax.set_xlim(x[0] - 0.25, x[-1] + 0.25)
        ax.set_ylabel("Actual minus prediction (pp)")
        _save(fig, out)
