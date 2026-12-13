"""The project type scale, shared by figures and by the LaTeX template.

Values are in points at final printed size.  The LaTeX side receives the same
numbers through ``docs/upgrade/latex/typography.tex``; the audit in
``tests/test_visualization.py`` fails if any figure role drops below 8.5 pt.
"""

from __future__ import annotations

#: role -> (pt, line height pt)
SCALE = {
    "report_title": (24.0, 32.0),
    "chapter": (19.0, 26.0),
    "section": (15.0, 21.0),
    "subsection": (12.5, 18.0),
    "body": (10.5, 14.5),
    "table": (9.0, 12.5),
    "figure_title": (10.0, 13.5),
    "axis_label": (9.5, 13.0),
    "tick": (8.8, 12.0),
    "legend": (8.8, 12.0),
    "caption": (9.0, 12.5),
    "annotation": (8.5, 11.5),
    "source": (8.5, 11.5),
    "header_footer": (8.8, 11.5),
}

#: Matplotlib role -> rcParam key that consumes it.
RC_ROLES = {
    "axes.labelsize": "axis_label",
    "xtick.labelsize": "tick",
    "ytick.labelsize": "tick",
    "legend.fontsize": "legend",
    "figure.titlesize": "figure_title",
    "axes.titlesize": "figure_title",
    "font.size": "body",
    "axes.linewidth": None,
}

MIN_PT = 8.5


def pt(role: str) -> float:
    return SCALE[role][0]


def latex_commands() -> str:
    lines = [r"\providecommand{\FigureTitleSize}{\fontsize{10.0}{13.5}\selectfont}",
             r"\providecommand{\AxisLabelSize}{\fontsize{9.5}{13.0}\selectfont}",
             r"\providecommand{\TickSize}{\fontsize{8.8}{12.0}\selectfont}",
             r"\providecommand{\CaptionSize}{\fontsize{9.0}{12.5}\selectfont}",
             r"\providecommand{\SourceSize}{\fontsize{8.5}{11.5}\selectfont}"]
    return "\n".join(lines)


def audit() -> dict[str, object]:
    below = {role: value[0] for role, value in SCALE.items() if value[0] < MIN_PT}
    return {"scale": {k: v[0] for k, v in SCALE.items()}, "below_min": below, "min_pt": MIN_PT}
