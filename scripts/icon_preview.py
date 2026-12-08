"""Compose delivered glyphs on their original Figma presentation boards."""
import io
from PIL import Image, ImageOps


def render_svg(file):
    from resvg_py import svg_to_bytes
    data = svg_to_bytes(svg_string=file.read_text(encoding="utf-8-sig"), zoom=3, skip_system_fonts=True)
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
