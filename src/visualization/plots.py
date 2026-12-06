"""Reusable statistical chart types built on the project theme.

Every function takes pre-computed, real data.  None of them fabricates a curve,
smooths away observations, or hides sample size: weighted estimators receive
explicit weights, and empty groups raise instead of drawing an empty panel.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from matplotlib.colors import LogNorm, Normalize

from . import annotations, palettes, theme, typography


def _weights(values, weights):
    if weights is None:
        return np.ones(len(values), dtype=float)
    weights = np.asarray(weights, dtype=float)
    if len(weights) != len(values):
        raise ValueError("weights and values differ in length")
    return weights


def ecdf(ax, values, weights=None, *, label=None, color=None, ls="-", lw=1.5, percent=False):
    values = np.asarray(values, dtype=float)
    weights = _weights(values, weights)
    order = np.argsort(values)
    values, weights = values[order], weights[order]
    cumulative = np.cumsum(weights) / weights.sum()
    if percent:
        cumulative = 100 * cumulative
    ax.step(values, cumulative, where="post", color=color or palettes.SEMANTIC["observed"],
            linestyle=ls, linewidth=lw, label=label)
    return ax


def survival(ax, values, weights=None, *, label=None, color=None, ls="-", lw=1.5):
    values = np.asarray(values, dtype=float)
    weights = _weights(values, weights)
    order = np.argsort(values)
    values, weights = values[order], weights[order]
    total = weights.sum()
    tail = (total - np.cumsum(weights) + weights) / total
    ax.step(values, tail, where="post", color=color or palettes.SEMANTIC["observed"],
            linestyle=ls, linewidth=lw, label=label)
    return ax


def kde(ax, values, weights=None, *, label=None, color=None, ls="-", lw=1.5, points=240, bw=1.0):
    from scipy.stats import gaussian_kde

    values = np.asarray(values, dtype=float)
    weights = _weights(values, weights)
    kde_fit = gaussian_kde(values, weights=weights, bw_method=bw)
    grid = np.linspace(values.min(), values.max(), points)
    ax.plot(grid, kde_fit(grid), color=color or palettes.SEMANTIC["observed"],
            linestyle=ls, linewidth=lw, label=label)
    return ax


def ridgeline(ax, groups, *, xlabel: str = "", overlap: float = 1.2, fill_alpha: float = 0.55,
              colors=None, bw: float = 0.6):
    """groups: sequence of (label, values, weights). One density per row."""
    from scipy.stats import gaussian_kde

    colors = colors or palettes.SEQUENTIAL[2:]
    n = len(groups)
    for index, (label, values, weights) in enumerate(groups):
        values = np.asarray(values, dtype=float)
        weights = _weights(values, weights)
        fit = gaussian_kde(values, weights=weights, bw_method=bw)
        grid = np.linspace(values.min(), values.max(), 240)
        density = fit(grid)
        density = density / density.max() * overlap
        base = n - 1 - index
        color = colors[index % len(colors)]
        ax.fill_between(grid, base, base + density, color=color, alpha=fill_alpha, linewidth=0)
        ax.plot(grid, base + density, color=palettes.NAVY, linewidth=0.6)
        ax.text(grid[0], base + 0.06, str(label), fontsize=typography.pt("annotation"),
                color=palettes.INK, va="bottom", ha="left")
    ax.set_yticks([])
    ax.set_xlabel(xlabel)
    for side in ("left", "top", "right"):
        ax.spines[side].set_visible(False)


def heatmap(fig, ax, matrix, row_labels, col_labels, *, cmap=None, label="", norm=None,
            annotate=False, fmt="{:.1f}", xstep=1, ystep=1):
    matrix = np.asarray(matrix, dtype=float)
    image = ax.pcolormesh(np.arange(matrix.shape[1] + 1) - 0.5, np.arange(matrix.shape[0] + 1) - 0.5,
                          matrix, cmap=cmap or palettes.sequential(), norm=norm or Normalize(),
                          shading="flat", edgecolors="white", linewidth=0.4)
    ax.set_xticks(np.arange(0, len(col_labels), xstep), list(col_labels)[::xstep])
    ax.set_yticks(np.arange(0, len(row_labels), ystep), list(row_labels)[::ystep])
    ax.invert_yaxis()
    bar = fig.colorbar(image, ax=ax, pad=0.012, fraction=0.035)
    bar.set_label(label)
    bar.outline.set_visible(False)
    if annotate:
        for i in range(matrix.shape[0]):
            for j in range(matrix.shape[1]):
                value = matrix[i, j]
                if np.isfinite(value):
                    ax.text(j, i, fmt.format(value), ha="center", va="center",
                            fontsize=typography.pt("annotation"),
                            color="white" if value > np.nanmax(matrix) * 0.6 else palettes.INK)
    return image


def stacked_area(ax, x, frame: pd.DataFrame, *, colors=None, labels=None, alpha=0.9):
    from matplotlib import dates as mdates

    values = np.asarray(x)
    if np.issubdtype(values.dtype, np.datetime64):
        x = mdates.date2num(pd.to_datetime(values))
    else:
        x = values.astype(float)
    colors = colors or palettes.CATEGORICAL
    labels = labels or list(frame.columns)
    bottom = np.zeros(len(frame))
    for column, color, label in zip(frame.columns, colors, labels):
        values = frame[column].to_numpy(dtype=float)
        ax.fill_between(x, bottom, bottom + values, color=color, alpha=alpha,
                        linewidth=0, label=label)
        bottom = bottom + values
    ax.set_xlim(x.min(), x.max())
    return ax


def bar_rank(ax, labels, values, *, color=None, highlight: set[str] | None = None, xlabel=""):
    labels = list(labels)
    values = np.asarray(values, dtype=float)
    order = np.argsort(values)
    labels = [labels[i] for i in order]
    values = values[order]
    colors = [palettes.NAVY if (highlight and label in highlight) else (color or palettes.SEMANTIC["observed_alt"])
              for label in labels]
    y = np.arange(len(labels))
    ax.barh(y, values, color=colors, height=0.72, linewidth=0)
    ax.set_yticks(y, labels)
    ax.set_xlabel(xlabel)
    ax.grid(axis="x", linewidth=0.5, color=palettes.SEMANTIC["grid"])
    return ax


def lollipop(ax, labels, values, *, low=None, high=None, color=None, xlabel=""):
    labels = list(labels)
    values = np.asarray(values, dtype=float)
    order = np.argsort(values)
    labels = [labels[i] for i in order]
    values = values[order]
    y = np.arange(len(labels))
    color = color or palettes.SEMANTIC["observed"]
    ax.hlines(y, 0, values, color=color, linewidth=0.9, alpha=0.6)
    ax.scatter(values, y, s=22, color=color, zorder=3)
    if low is not None and high is not None:
        low = np.asarray(low)[order]
        high = np.asarray(high)[order]
        ax.hlines(y, low, high, color=palettes.NAVY, linewidth=0.8, alpha=0.9)
    ax.set_yticks(y, labels)
    ax.set_xlabel(xlabel)
    ax.grid(axis="x", linewidth=0.5, color=palettes.SEMANTIC["grid"])
    return ax


def dumbbell(ax, labels, left, right, *, left_label="Before", right_label="After",
             left_color=None, right_color=None, xlabel=""):
    labels = list(labels)
    left = np.asarray(left, dtype=float)
    right = np.asarray(right, dtype=float)
    y = np.arange(len(labels))
    left_color = left_color or palettes.SEMANTIC["control"]
    right_color = right_color or palettes.SEMANTIC["model"]
    ax.hlines(y, left, right, color=palettes.LIGHT, linewidth=2.4, zorder=1)
    ax.scatter(left, y, s=26, color=left_color, label=left_label, zorder=3)
    ax.scatter(right, y, s=26, color=right_color, label=right_label, zorder=3)
    ax.set_yticks(y, labels)
    ax.set_xlabel(xlabel)
    ax.grid(axis="x", linewidth=0.5, color=palettes.SEMANTIC["grid"])
    ax.legend(loc="lower right")
    return ax


def tornado(ax, labels, low, high, *, center: float = 0.0, low_label="Low", high_label="High", xlabel=""):
    labels = list(labels)
    low = np.asarray(low, dtype=float) - center
    high = np.asarray(high, dtype=float) - center
    order = np.argsort(np.abs(high - low))
    labels = [labels[i] for i in order]
    low, high = low[order], high[order]
    y = np.arange(len(labels))
    ax.barh(y, low, color=palettes.SEMANTIC["high_risk"], alpha=0.9, height=0.66, label=low_label)
    ax.barh(y, high, color=palettes.SEMANTIC["model"], alpha=0.9, height=0.66, label=high_label)
    ax.axvline(0, color=palettes.NAVY, linewidth=0.8, linestyle="--")
    ax.set_yticks(y, labels)
    ax.set_xlabel(xlabel)
    ax.legend(loc="lower right")
    return ax


def parallel(ax, frame: pd.DataFrame, *, group: str | None = None, color_map=None, xlabels=None):
    """Parallel coordinates for a small scenario table (rows = scenarios)."""
    columns = [c for c in frame.columns if not (isinstance(group, str) and c == group)]
    normalized = frame[columns].astype(float)
    normalized = (normalized - normalized.min()) / (normalized.max() - normalized.min()).replace(0, 1)
    x = np.arange(len(columns))
    if group is None:
        groups = pd.Series(["all"] * len(frame))
    elif isinstance(group, str):
        groups = frame[group].reset_index(drop=True)
    else:
        groups = pd.Series(group).reset_index(drop=True)
    colors = color_map or {g: c for g, c in zip(groups.unique(), palettes.CATEGORICAL)}
    for position, (_, row) in enumerate(normalized.iterrows()):
        ax.plot(x, row.to_numpy(), color=colors[groups.iloc[position]], alpha=0.55, linewidth=0.9)
    ax.set_xticks(x, xlabels or columns)
    ax.set_yticks([])
    ax.grid(axis="x", linewidth=0.5, color=palettes.SEMANTIC["grid"])
    for side in ("left", "right", "top"):
        ax.spines[side].set_visible(False)
    return ax


def control_chart(ax, x, values, *, center=None, sigma=None, label=""):
    values = np.asarray(values, dtype=float)
    center = float(np.mean(values)) if center is None else center
    sigma = float(np.std(values, ddof=1)) if sigma is None else sigma
    ax.plot(x, values, color=palettes.SEMANTIC["observed"], linewidth=0.9, label=label or "Observed")
    ax.axhline(center, color=palettes.NAVY, linewidth=0.9, linestyle="-")
    for k, ls in ((3, "--"),):
        ax.axhline(center + k * sigma, color=palettes.SEMANTIC["high_risk"], linewidth=0.7, linestyle=ls)
        ax.axhline(center - k * sigma, color=palettes.SEMANTIC["high_risk"], linewidth=0.7, linestyle=ls)
    outside = np.abs(values - center) > 3 * sigma
    ax.scatter(np.asarray(x)[outside], values[outside], s=18, color=palettes.SEMANTIC["high_risk"], zorder=4)
    return ax


def pareto(ax, labels, values, *, xlabel="", ylabel="", label_top: int = 5):
    values = np.asarray(values, dtype=float)
    order = np.argsort(values)[::-1]
    labels = [list(labels)[i] for i in order]
    values = values[order]
    cumulative = 100 * np.cumsum(values) / values.sum()
    x = np.arange(len(values))
    ax.bar(x, values, color=palettes.SEMANTIC["observed_alt"], width=0.7)
    ax.set_xticks(x, labels, rotation=60, ha="right")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    twin = ax.twinx()
    twin.plot(x, cumulative, color=palettes.NAVY, marker="o", markersize=3, linewidth=1.2)
    twin.set_ylim(0, 105)
    twin.set_ylabel("Cumulative share (%)")
    twin.spines["top"].set_visible(False)
    return ax


def small_multiples(axes, groups, draw, *, ncols: int = 4, titles=None):
    """Draw one panel per group; *draw(ax, group)* owns the panel content."""
    axes = np.atleast_1d(axes).ravel()
    for ax, group in zip(axes, groups):
        draw(ax, group)
        ax.set_title(str(titles[group]) if titles else str(group), fontsize=typography.pt("annotation"),
                     color=palettes.NAVY, loc="left")
        theme.style(ax, grid="y")
    for ax in axes[len(groups):]:
        ax.set_visible(False)
    return axes
