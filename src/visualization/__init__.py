"""Scientific visualization & academic publishing system for the flight study.

The package centralises every visual decision that used to be re-declared in
individual plotting scripts: physical canvas sizes tied to the A4 text block,
a fixed semantic colour language, a verified CJK/Latin font stack, statistical
annotation helpers, vector export with integrity checks, and a figure registry.

Public entry points
-------------------
``theme``       rcParams, canvases and axis styling
``palettes``    semantic colours and continuous colour maps
``typography``  the type scale used in figures and in LaTeX
``layouts``     named page/panel templates measured in millimetres
``annotations`` forest plots, intervals, direct labels, source notes
``plots``       reusable statistical chart types
``export``      PDF/SVG/PNG export plus verification receipts
``registry``    figure registry writer and validator
``fonts``       static instance generation for variable CJK fonts
"""

__all__ = [
    "theme",
    "palettes",
    "typography",
    "layouts",
    "annotations",
    "plots",
    "export",
    "registry",
    "fonts",
]

__version__ = "1.0.0"
