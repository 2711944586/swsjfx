"""Statistical annotation helpers shared by every figure."""

from __future__ import annotations

import numpy as np
from matplotlib.patches import FancyArrowPatch

from . import palettes, typography


def zero(ax, *, axis: str = "x", label: str | None = None) -> None:
    color = palettes.SEMANTIC["baseline"]
    if axis == "x":
        ax.axvline(0, color=color, linewidth=0.9, linestyle="--", zorder=1)
    else:
        ax.axhline(0, color=color, linewidth=0.9, linestyle="--", zorder=1)
    if label:
        ax.annotate(label, xy=(0.985, 0.02), xycoords="axes fraction", ha="right", va="bottom",
                    fontsize=typography.pt("annotation"), color=color)


def reference(ax, value: float, *, axis: str = "y", label: str | None = None, color: str | None = None) -> None:
    color = color or palettes.SEMANTIC["control"]
    line = ax.axhline if axis == "y" else ax.axvline
    line(value, color=color, linewidth=0.8, linestyle=":", zorder=1)
    if label:
        ax.annotate(label, xy=(value, 1.0), xycoords=("data", "axes fraction"), xytext=(2, -3),
                    textcoords="offset points", fontsize=typography.pt("annotation"), color=color, va="top")


def forest(ax, labels, estimate, low, high, *, xlabel: str, color: str | None = None,
           marker_size: float = 26.0, sort: bool = False, xlim=None) -> None:
    """Caterpillar/forest display with a zero line and interval whiskers."""
    color = color or palettes.SEMANTIC["observed"]
    order = np.argsort(np.asarray(estimate)) if sort else np.arange(len(labels))
    estimate = np.asarray(estimate)[order]
    low = np.asarray(low)[order]
    high = np.asarray(high)[order]
    labels = list(np.asarray(labels)[order])
    y = np.arange(len(labels))
    ax.axvline(0, color=palettes.SEMANTIC["baseline"], linewidth=0.9, linestyle="--", zorder=1)
    ax.hlines(y, low, high, color=color, linewidth=1.5, alpha=0.85, zorder=2)
    ax.scatter(estimate, y, s=marker_size, color=palettes.NAVY, zorder=3, edgecolor="white", linewidth=0.4)
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlabel(xlabel)
    if xlim:
        ax.set_xlim(*xlim)
    ax.grid(axis="x", linewidth=0.5, color=palettes.SEMANTIC["grid"])


def interval(ax, x, y, low, high, *, color: str | None = None, marker: str = "o", label: str | None = None) -> None:
    color = color or palettes.SEQUENTIAL[4]
    ax.errorbar(x, y, yerr=[np.asarray(y) - np.asarray(low), np.asarray(high) - np.asarray(y)],
                fmt=marker, color=color, ecolor=color, elinewidth=1.2, capsize=2.4,
                markersize=3.6, label=label, zorder=3)


def panel(ax, letter: str, *, x: float = -0.02, y: float = 1.04) -> None:
    ax.text(x, y, f"({letter})", transform=ax.transAxes, ha="left", va="bottom",
            fontsize=typography.pt("figure_title"), fontweight="bold", color=palettes.NAVY)


def n_note(ax, text: str) -> None:
    ax.annotate(text, xy=(0.992, 0.015), xycoords="axes fraction", ha="right", va="bottom",
                fontsize=typography.pt("annotation"), color=palettes.INK,
                bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor="none", alpha=0.82),
                annotation_clip=False, zorder=7)


def source(fig, text: str, *, y: float = 0.006, reserve: float = 0.055) -> None:
    """Place the data-source line and reserve space for it in the layout."""
    engine = fig.get_layout_engine()
    if engine is not None:
        try:
            engine.set(rect=(0.004, reserve, 0.992, 0.996))
        except (AttributeError, TypeError):
            pass
    fig.text(0.005, y, text, ha="left", va="bottom", fontsize=typography.pt("source"),
             color=palettes.SEMANTIC["annotation"])


def direct_label(ax, x: float, y: float, text: str, *, dx: float = 0.02, dy: float = 0.0,
                 color: str | None = None, align: str = "left") -> None:
    color = color or palettes.SEMANTIC["annotation"]
    ax.annotate(text, xy=(x, y), xytext=(x + dx * (ax.get_xlim()[1] - ax.get_xlim()[0]), y + dy),
                textcoords="data", fontsize=typography.pt("annotation"), color=color,
                ha=align, va="center",
                arrowprops=dict(arrowstyle="-", color=color, linewidth=0.6, shrinkA=0, shrinkB=2))


def significance(ax, x1: float, x2: float, y: float, text: str, *, height: float = 0.02) -> None:
    ax.plot([x1, x1, x2, x2], [y, y + height, y + height, y], color=palettes.SEMANTIC["annotation"],
            linewidth=0.8, clip_on=False)
    ax.text((x1 + x2) / 2, y + height, text, ha="center", va="bottom",
            fontsize=typography.pt("annotation"), color=palettes.SEMANTIC["annotation"])


def bracket(ax, xy1, xy2, text: str = "", *, color: str | None = None) -> None:
    color = color or palettes.SEMANTIC["annotation"]
    arrow = FancyArrowPatch(xy1, xy2, arrowstyle="-", color=color, linewidth=0.7,
                            connectionstyle="arc3,rad=0.2")
    ax.add_patch(arrow)
    if text:
        ax.text((xy1[0] + xy2[0]) / 2, (xy1[1] + xy2[1]) / 2, text,
                fontsize=typography.pt("annotation"), color=color, ha="center")
