"""Compose delivered glyphs on their original Figma presentation boards."""
import hashlib
import io
import tempfile
from pathlib import Path
from PIL import Image, ImageOps

# Bundled SVGs are pre-rendered (zoom 3) so owners do not need resvg-py for default routes.
SVG_CACHE = Path(__file__).resolve().parents[1] / "assets" / "svg-cache"
# Rasters derived from bundled renders (e.g. recolored game vectors) for machines without resvg-py.
DERIVED_CACHE = Path(tempfile.gettempdir()) / "ai-custom-design-svg-cache"


def svg_key(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def bundled_render(text):
    """Pre-rendered zoom-3 raster of a bundled SVG, or None."""
    cached = SVG_CACHE / (svg_key(text) + ".png")
    if not cached.is_file():
        return None
    with Image.open(cached) as src:
        return src.convert("RGBA")


def remember_render(text, image):
    """Store a raster derived from bundled renders for an SVG generated at runtime."""
    try:
        DERIVED_CACHE.mkdir(parents=True, exist_ok=True)
        image.save(DERIVED_CACHE / (svg_key(text) + ".png"))
    except OSError:
        pass  # Only an optimisation; resvg-py still renders when installed.


def render_svg(file):
    text = Path(file).read_text(encoding="utf-8-sig")
    image = bundled_render(text)
    if image is not None:
        return image
    try:
        from resvg_py import svg_to_bytes
    except ImportError:
        derived = DERIVED_CACHE / (svg_key(text) + ".png")
        if derived.is_file():
            with Image.open(derived) as src:
                return src.convert("RGBA")
        raise RuntimeError(
            f"{Path(file).name} 不是随包图标，渲染它需要 resvg-py。请在任务虚拟环境中运行 "
            "`python -m pip install resvg-py` 后重试；随包图标无需安装。") from None
    data = svg_to_bytes(svg_string=text, zoom=3, skip_system_fonts=True)
    with Image.open(io.BytesIO(data)) as src:
        return src.convert("RGBA")


def draw_slot(board, rect, file=None):
    x, y, width, height = rect
    board.paste(board.getpixel((40, 40)), (x, y, x + width, y + height))
    if file is None or not file.is_file():
        return
    if file.suffix == ".svg":
        glyph = render_svg(file)
    else:
        with Image.open(file) as src:
            glyph = src.convert("RGBA")
    glyph = ImageOps.contain(glyph, (width, height), Image.Resampling.LANCZOS)
    board.paste(glyph, (x + (width-glyph.width)//2, y + (height-glyph.height)//2), glyph)
