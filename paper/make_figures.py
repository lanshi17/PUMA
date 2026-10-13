"""Generate all paper figures from frozen PUMA artifacts.

Run with the pipeline venv (torch / scipy extra) from repository root::

    PYTHONPATH=pipeline pipeline/.venv/bin/python ../paper/make_figures.py

Outputs PDF + PNG into ../paper/figures/.
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

REPO = Path(__file__).resolve().parents[1] / "code"
sys.path.insert(0, str(REPO / "pipeline"))
import scienceplots  # noqa: F401  (registers the "science" style)

OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(exist_ok=True)

plt.style.use(["science"])
plt.rcParams.update(
    {
        "font.size": 8,
        "axes.labelsize": 9,
        "axes.titlesize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 7.5,
        "legend.frameon": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    }
)

# SciencePlots "muted" palette
GREEN = "#55a868"
RED = "#c44e52"
BLUE = "#4c72b0"
GREY = "#555555"


# ---------------------------------------------------------------- pipeline schematic
def box(ax, xy, w, h, text, fc, ec="black", fs=7.6, bold=False):
    x, y = xy
    p = FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.02", fc=fc, ec=ec, lw=1.0
    )
    ax.add_patch(p)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            fontweight="bold" if bold else "normal", wrap=True)
    return (x, y, w, h)


def arrow(ax, p1, p2, color="black", style="-", rad=0.0, lw=1.0):
    a = FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=9, lw=lw, color=color,
                        linestyle=style, connectionstyle=f"arc3,rad={rad}", shrinkA=2, shrinkB=2)
    ax.add_patch(a)


def fig_pipeline():
    """Compact flow diagram with readable labels at LNCS text width."""
    fig, ax = plt.subplots(figsize=(5.6, 2.05))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    box(ax, (0.02, 0.69), 0.22, 0.24,
        "Image + question\npixel spacing", "#e8e8e8", fs=9)
    box(ax, (0.32, 0.69), 0.28, 0.24,
        "Contour segmentation\nellipse fit to HC (mm)", "#dce8f5", fs=9)
    box(ax, (0.70, 0.69), 0.27, 0.24,
        "Candidate gate\n$c \\geq \\tau$, $L$--450 mm", "#fdf0d5", fs=9)
    box(ax, (0.70, 0.12), 0.27, 0.25,
        "Six-view fallback\nshifts / zooms + gate", "#fdf0d5", fs=9)
    box(ax, (0.32, 0.12), 0.28, 0.25,
        "Observation JSON\nmeasured / abstained", "#e5f3e5", fs=9)
    box(ax, (0.02, 0.12), 0.22, 0.25,
        "VLM checks anatomy\nanswer / abstain", "#f3e0e8", fs=9)
    arrow(ax, (0.24, 0.81), (0.32, 0.81))
    arrow(ax, (0.60, 0.81), (0.70, 0.81))
    arrow(ax, (0.835, 0.69), (0.835, 0.37))
    ax.text(0.85, 0.52, "fail", fontsize=8.5, ha="left", va="center")
    ax.plot([0.70, 0.46, 0.46], [0.60, 0.60, 0.39], color=GREY, lw=1)
    ax.plot([0.715, 0.715, 0.70], [0.69, 0.60, 0.60], color=GREY, lw=1)
    arrow(ax, (0.46, 0.42), (0.46, 0.37))
    ax.text(0.57, 0.625, "pass", fontsize=8.5, ha="center", va="bottom")
    arrow(ax, (0.70, 0.245), (0.60, 0.245))
    arrow(ax, (0.32, 0.245), (0.24, 0.245))
    fig.subplots_adjust(left=0.015, right=0.985, top=0.97, bottom=0.015)
    fig.savefig(OUT / "fig_pipeline.pdf", bbox_inches="tight", pad_inches=0.03)
    fig.savefig(OUT / "fig_pipeline.png", dpi=300, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)


if __name__ == "__main__":
    fig_pipeline()
    print("figures written to", OUT)
