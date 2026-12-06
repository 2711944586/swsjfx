"""Resolve, freeze and register the project font stack.

The system fonts ``Noto Serif SC`` / ``Noto Sans SC`` are distributed as
variable fonts.  XeTeX and Matplotlib both pick the *default* instance of a
variable font (ExtraLight/Thin for Noto), which is unreadable at 9 pt and, in
Matplotlib's PDF backend, raises ``ValueError: invalid value 458752`` because
the variation flags cannot be embedded.

This module instantiates static Regular (400) and Bold (700) cuts with
fontTools, caches them under ``.build/visualization/fonts`` together with the
source SHA-256, and registers them with Matplotlib.  The same cached files are
referenced by the LaTeX template so that figures and body text share one
verified font stack.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".build" / "visualization" / "fonts"
WEIGHTS = {"Regular": 400, "Bold": 700}
FAMILIES = {
    "serif": ("Noto Serif CJK SC", "Source Han Serif SC", "Noto Serif SC"),
    "sans": ("Noto Sans CJK SC", "Source Han Sans SC", "Noto Sans SC"),
}
LATIN_SERIF = ("Libertinus Serif", "TeX Gyre Termes", "Times New Roman", "Liberation Serif")
LATIN_SANS = ("Noto Sans", "IBM Plex Sans", "Arial", "Liberation Sans")


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _installed() -> list[tuple[str, Path]]:
    result = subprocess.run(["fc-list"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    index: list[tuple[str, Path]] = []
    for line in result.stdout.splitlines():
        path, sep, rest = line.partition(": ")
        if not sep:
            continue
        family = rest.split(":")[0].strip()
        if family:
            index.append((family, Path(path)))
    return index


def _match(family: str, index: list[tuple[str, Path]]) -> Path | None:
    result = subprocess.run(["fc-match", family], capture_output=True, text=True, encoding="utf-8", errors="replace")
    token = result.stdout.partition(":")[0].strip()
    for installed_family, path in index:
        if installed_family == family and path.name == token and path.is_file():
            return path
    for installed_family, path in index:
        if installed_family == family and path.is_file():
            return path
    return None


def resolve(role: str) -> tuple[str, Path]:
    """Return the first installed family for *role* (``serif``/``sans``) and its file."""
    index = _installed()
    for family in FAMILIES[role]:
        path = _match(family, index)
        if path:
            return family, path
    raise RuntimeError(f"No CJK {role} font installed from {FAMILIES[role]}")


def ensure(role: str, weight: str = "Regular") -> Path:
    """Instantiate and cache a static cut; return its path."""
    family, source = resolve(role)
    CACHE.mkdir(parents=True, exist_ok=True)
    slug = {"serif": "NotoSerifSC", "sans": "NotoSansSC"}[role] if "Noto" in family else family.replace(" ", "")
    target = CACHE / f"{slug}-{weight}.ttf"
    manifest_path = CACHE / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    key = target.name
    record = {"source": str(source), "source_sha256": _sha256(source), "weight": WEIGHTS[weight], "family": family}
    if target.is_file() and manifest.get(key, {}).get("source_sha256") == record["source_sha256"]:
        return target

    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont

    with TTFont(source) as font_file:
        if "fvar" not in font_file:
            return source
        instance = instantiateVariableFont(font_file, {"wght": WEIGHTS[weight]}, inplace=True, updateFontNames=True)
        instance.save(target)
    manifest[key] = record
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


_REGISTERED: dict[str, str] | None = None


def register_matplotlib() -> dict[str, str]:
    """Register static cuts with Matplotlib and return ``{role: family name}``."""
    global _REGISTERED
    if _REGISTERED is not None:
        return _REGISTERED
    from matplotlib import font_manager

    families: dict[str, str] = {}
    for role in ("serif", "sans"):
        cuts = [ensure(role, "Regular"), ensure(role, "Bold")]
        for cut in cuts:
            font_manager.fontManager.addfont(str(cut))
        families[role] = font_manager.FontProperties(fname=str(cuts[0])).get_name()
    _REGISTERED = families
    return families


def latex_main_font() -> str:
    """Return a fontspec declaration for the Latin body face.

    TeX Gyre Termes is preferred because it ships with the TeX distribution,
    is installed under a known kpathsea name, and is a Times-compatible text
    face that pairs with Noto Serif SC.  System Libertinus is used when present;
    Liberation is only the last resort.
    """
    import shutil

    if shutil.which("kpsewhich"):
        probe = subprocess.run(["kpsewhich", "texgyretermes-regular.otf"], capture_output=True, text=True)
        if probe.stdout.strip():
            return (
                r"\setmainfont[Extension=.otf,UprightFont=*-regular,BoldFont=*-bold,"
                r"ItalicFont=*-italic,BoldItalicFont=*-bolditalic]{texgyretermes}"
            )
    for family in ("Libertinus Serif", "Times New Roman", "Liberation Serif"):
        probe = subprocess.run(["fc-match", family], capture_output=True, text=True, encoding="utf-8", errors="replace")
        matched = probe.stdout.partition(":")[0].strip()
        if matched.startswith(family.replace(" ", "")):
            return rf"\setmainfont{{{family}}}"
    return r"\setmainfont{Liberation Serif}"


def latex_config(build_dir: Path) -> tuple[str, dict[str, str]]:
    """Write ``font-config.tex`` next to a LaTeX build and describe the choices."""
    build_dir = Path(build_dir)
    build_dir.mkdir(parents=True, exist_ok=True)
    cache = build_dir / "font-cache"
    cache.mkdir(exist_ok=True)

    def freeze(role: str) -> tuple[str, str]:
        family = resolve(role)[0]
        for weight in WEIGHTS:
            source = ensure(role, weight)
            target = cache / f"{role}-{weight}.ttf"
            if source.resolve() != target.resolve() and source.is_file():
                target.write_bytes(source.read_bytes())
        return family, role

    body_family, _ = freeze("serif")
    title_family, _ = freeze("sans")
    lines = [
        latex_main_font(),
        r"\setsansfont[Path=font-cache/,BoldFont={sans-Bold.ttf}]{sans-Regular.ttf}",
        rf"\setCJKmainfont[Path=font-cache/,BoldFont={{serif-Bold.ttf}}]{{serif-Regular.ttf}}",
        rf"\setCJKsansfont[Path=font-cache/,BoldFont={{sans-Bold.ttf}}]{{sans-Regular.ttf}}",
        rf"\setCJKmonofont[Path=font-cache/,BoldFont={{sans-Bold.ttf}}]{{sans-Regular.ttf}}",
    ]
    config = "\n".join(lines)
    (build_dir / "font-config.tex").write_text(config + "\n", encoding="utf-8")
    return config, {"cjk_body": body_family, "cjk_title": title_family, "cache": str(cache)}
