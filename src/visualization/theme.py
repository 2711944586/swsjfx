"""Global plotting theme: verified fonts, fixed rcParams, canvas and axis helpers."""

from __future__ import annotations

from contextlib import contextmanager

import matplotlib
import matplotlib.pyplot as plt

from . import layouts, palettes, typography
from .fonts import register_matplotlib

matplotlib.use("Agg")

_FONT_FAMILIES: dict[str, str] | None = None


def _families() -> dict[str, str]:
    global _FONT_FAMILIES
    if _FONT_FAMILIES is None:
        _FONT_FAMILIES = register_matplotlib()
    return _FONT_FAMILIES


def rcparams() -> dict[str, object]:
    """Return the complete rcParam set; callers use ``plt.rc_context(rcparams())``."""
    families = _families()
    sans = families["sans"]
    serif = families["serif"]
    return {
        "font.family": "sans-serif",
        "font.sans-serif": [sans, "DejaVu Sans"],
        "font.serif": [serif, "DejaVu Serif"],
        "mathtext.fontset": "dejavusans",
        "axes.unicode_minus": False,
        "font.size": typography.pt("body"),
        "axes.labelsize": typography.pt("axis_label"),
        "axes.titlesize": typography.pt("figure_title"),
        "axes.titleweight": "semibold",
        "axes.titlelocation": "left",
        "axes.titlepad": 6.0,
        "xtick.labelsize": typography.pt("tick"),
        "ytick.labelsize": typography.pt("tick"),
        "legend.fontsize": typography.pt("legend"),
        "figure.titlesize": typography.pt("figure_title"),
        "axes.edgecolor": palettes.SEMANTIC["axis"],
        "axes.linewidth": 0.6,
        "axes.labelcolor": palettes.NAVY,
        "axes.titlecolor": palettes.NAVY,
        "axes.axisbelow": True,
        "axes.grid": False,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.prop_cycle": matplotlib.cycler(color=palettes.CATEGORICAL),
        "grid.color": palettes.SEMANTIC["grid"],
        "grid.linewidth": 0.5,
        "grid.alpha": 1.0,
        "text.color": palettes.INK,
        "xtick.color": palettes.SEMANTIC["annotation"],
        "ytick.color": palettes.SEMANTIC["annotation"],
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.major.size": 3.0,
        "ytick.major.size": 3.0,
        "xtick.major.pad": 3.0,
        "ytick.major.pad": 3.0,
        "lines.linewidth": 1.4,
        "lines.markersize": 4.0,
        "legend.frameon": False,
        "legend.handlelength": 2.2,
        "legend.handletextpad": 0.6,
        "legend.columnspacing": 1.2,
        "legend.labelspacing": 0.45,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
        "savefig.bbox": "standard",
        "savefig.pad_inches": 0.02,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "pdf.compression": 6,
        "figure.dpi": 150,
    }


def activate() -> None:
    plt.rcParams.update(rcparams())


@contextmanager
def canvas(template: str = "single", *, height_mm: float | None = None, nrows: int = 1, ncols: int = 1,
           sharex: bool = False, sharey: bool = False, **subplot_kw):
    """Create a themed figure of a named physical size.

    Yields ``(fig, axes)`` where ``axes`` is a single Axes when 1x1, otherwise a
    NumPy array of Axes.
    """
    width, height = layouts.size(template, height_mm)
    with plt.rc_context(rcparams()):
        fig, axes = plt.subplots(nrows, ncols, figsize=(width, height), layout="constrained",
                                 sharex=sharex, sharey=sharey, **subplot_kw)
        try:
            yield fig, axes
        finally:
            plt.close(fig)


def style(ax, *, grid: str | None = "y", spines: tuple[str, ...] = ("top", "right")):
    """Apply the house axis style to one Axes."""
    for side in spines:
        ax.spines[side].set_visible(False)
    if grid:
        axis = {"both": "both", "x": "x", "y": "y", "none": None}[grid]
        if axis:
            ax.grid(axis=axis, linewidth=0.5, color=palettes.SEMANTIC["grid"])
            ax.set_axisbelow(True)
    return ax


def suptitle(fig, text: str, *, sub: str | None = None) -> None:
    """Figure-level title in the editorial position, with an optional deck line."""
    fig.suptitle(text, x=0.005, ha="left", fontsize=typography.pt("figure_title"),
                 color=palettes.NAVY, fontweight="semibold")
    if sub:
        fig.text(0.005, 0.955, sub, ha="left", va="top", fontsize=typography.pt("annotation"),
                 color=palettes.SEMANTIC["annotation"])
