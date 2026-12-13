"""Named canvas templates measured in millimetres of the printed A4 page.

The LaTeX text block is 162 mm wide (A4 210 mm minus 24 mm margins).  Figures
are designed at that physical width so that a 9 pt label stays 9 pt after
inclusion -- never drawn large and shrunk into illegibility.
"""

from __future__ import annotations

MM_PER_INCH = 25.4

#: template -> (width_mm, height_mm)
TEMPLATES = {
    "single": (162.0, 88.0),
    "single_tall": (162.0, 112.0),
    "single_short": (162.0, 66.0),
    "double": (162.0, 62.0),
    "triple": (162.0, 52.0),
    "quad": (162.0, 120.0),
    "wide": (176.0, 70.0),
    "map": (162.0, 104.0),
    "network": (162.0, 118.0),
    "forest": (162.0, 98.0),
    "half": (78.0, 62.0),
    "third": (51.0, 48.0),
}

TEXT_WIDTH_MM = 162.0
MARGINS_MM = {"top": 24.0, "bottom": 24.0, "left": 25.0, "right": 23.0}


def size(template: str = "single", height_mm: float | None = None) -> tuple[float, float]:
    """Return ``(width_in, height_in)`` for a named template or explicit height."""
    if template not in TEMPLATES:
        raise KeyError(f"Unknown layout {template!r}; choose from {sorted(TEMPLATES)}")
    width_mm, default_height = TEMPLATES[template]
    height = default_height if height_mm is None else height_mm
    return width_mm / MM_PER_INCH, height / MM_PER_INCH


def mm(value: float) -> float:
    return value / MM_PER_INCH


def describe() -> dict[str, object]:
    return {"text_width_mm": TEXT_WIDTH_MM, "margins_mm": MARGINS_MM,
            "templates": {k: {"width_mm": v[0], "height_mm": v[1]} for k, v in TEMPLATES.items()}}
