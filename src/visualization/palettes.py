"""Fixed colour language for every report and every figure.

Rules enforced here (and checked by ``tests/test_visualization.py``):

* one palette, one meaning: an object keeps its colour across all five reports;
* colour is never the only encoding -- callers pair it with marker/linestyle;
* sequential data uses a single-hue ramp, signed data a zero-centred diverging
  ramp, categories a colour-blind-safe qualitative set;
* no rainbow maps, no 3-D effects, no decorative gradients.
"""

from __future__ import annotations

from matplotlib.colors import LinearSegmentedColormap, to_rgb

# --- base palette -----------------------------------------------------------
NAVY = "#18324A"
BLUE = "#3978A8"
TEAL = "#168B83"
ORANGE = "#D99536"
RED = "#C45B55"
PURPLE = "#7566A7"
GRAY = "#66717D"
LIGHT = "#E8EDF1"
OFFWHITE = "#F5F7F8"
INK = "#1F2A33"
MUTED = "#8A97A3"

BASE = {
    "navy": NAVY,
    "blue": BLUE,
    "teal": TEAL,
    "orange": ORANGE,
    "red": RED,
    "purple": PURPLE,
    "gray": GRAY,
    "light": LIGHT,
    "offwhite": OFFWHITE,
}

# --- semantic mapping -------------------------------------------------------
# Use these names in plotting code, never the raw palette names.
SEMANTIC = {
    "observed": NAVY,          # actual observations
    "observed_alt": BLUE,      # second observation series
    "baseline": GRAY,          # rule-based baseline / historical reference
    "model": TEAL,             # risk model / improved strategy
    "control": "#7C93A8",      # comparison / placebo group
    "forecast": PURPLE,        # forecast or counterfactual
    "high_risk": RED,          # severe delay, high risk state
    "mid_risk": ORANGE,        # intermediate risk state
    "low_risk": TEAL,          # low risk / improvement
    "missing": "#C9D3DA",      # missing data (always paired with a hatch)
    "invalid": "#B4BFC8",      # invalid record
    "grid": "#DDE5EA",
    "axis": GRAY,
    "annotation": "#546473",
    "highlight": "#B23A48",
}

STATUS = {
    "normal": TEAL,
    "late15": BLUE,
    "late60": ORANGE,
    "late180": RED,
    "cancelled": GRAY,
    "diverted": PURPLE,
}

#: Colour-blind-safe qualitative order (Okabe-Ito adapted to the palette).
CATEGORICAL = [BLUE, ORANGE, TEAL, RED, PURPLE, GRAY, "#8C6D4F", "#4E8FA6"]

#: Sequential ramp: single hue, light to dark (dark = high value).
SEQUENTIAL = [OFFWHITE, "#DCE7EF", "#A9C4D8", "#6E9BBB", "#3978A8", "#1F4E70", NAVY]
#: Diverging ramp: cool -- neutral -- warm, centred on zero.
DIVERGING = [NAVY, "#6E9BBB", "#DCE7EF", OFFWHITE, "#EDC9B8", "#D99536", "#A8433C"]


def sequential() -> LinearSegmentedColormap:
    return LinearSegmentedColormap.from_list("flight-seq", SEQUENTIAL).with_extremes(bad=SEMANTIC["missing"])


def diverging() -> LinearSegmentedColormap:
    return LinearSegmentedColormap.from_list("flight-div", DIVERGING).with_extremes(bad=SEMANTIC["missing"])


def categorical(n: int) -> list[str]:
    if n <= len(CATEGORICAL):
        return CATEGORICAL[:n]
    out: list[str] = []
    for i in range(n):
        out.append(CATEGORICAL[i % len(CATEGORICAL)])
    return out


def with_alpha(color: str, alpha: float) -> tuple[float, float, float, float]:
    r, g, b = to_rgb(color)
    return r, g, b, alpha


# --- accessibility ----------------------------------------------------------
#: Viénot-Brettel-Mollon 1999 matrices for the two most common CVD types.
_CVD = {
    "deuteranopia": ((0.367, 0.861, -0.228), (0.280, 0.673, 0.047), (-0.012, 0.043, 0.969)),
    "protanopia": ((0.152, 1.053, -0.205), (0.115, 0.786, 0.099), (-0.004, -0.048, 1.052)),
}


def simulate(hex_color: str, kind: str = "deuteranopia") -> str:
    """Return the approximate sRGB colour seen with the given CVD type."""
    matrix = _CVD[kind]
    r, g, b = to_rgb(hex_color)
    out = [min(1.0, max(0.0, m[0] * r + m[1] * g + m[2] * b)) for m in matrix]
    return "#" + "".join(f"{round(c * 255):02X}" for c in out)


def luminance(hex_color: str) -> float:
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in to_rgb(hex_color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(hex_a: str, hex_b: str) -> float:
    a, b = sorted((luminance(hex_a), luminance(hex_b)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def audit() -> dict[str, object]:
    """Machine-checkable summary used by the visual QA report."""
    pairs = [(c, simulate(c)) for c in CATEGORICAL]
    return {
        "categorical": CATEGORICAL,
        "cvd_pairs": [{"source": s, "simulated": t} for s, t in pairs],
        "min_contrast_on_white": round(min(contrast(c, "#FFFFFF") for c in CATEGORICAL), 2),
        "text_contrast": {"ink_on_white": round(contrast(INK, "#FFFFFF"), 2),
                          "annotation_on_white": round(contrast(SEMANTIC["annotation"], "#FFFFFF"), 2)},
    }
