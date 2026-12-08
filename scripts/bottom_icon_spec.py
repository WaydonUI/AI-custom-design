"""Reference silhouettes and native preview geometry for bottom navigation."""
import json
from pathlib import Path
from PIL import Image
from icon_preview import render_svg
from icon_preview import draw_slot

ASSETS = Path(__file__).resolve().parents[1] / "assets/bottom-icon-spec"

class BottomIconSpec:
    def __init__(self, style):
        layout = json.loads((ASSETS / "layout.json").read_text(encoding="utf-8"))[style]
        self.slots = {entry["stem"]: entry for entry in layout["slots"]}
        with Image.open(ASSETS / (style + ".png")) as source:
            self.board = source.convert("RGB")
        self.background = self.board.getpixel((20, 30))  # Sample inside the rounded frame.
        self.node = layout["node"]
        self.style = style

    def box(self, stem):
        x, y, w, h = self.slots[stem]["rect"]
        return (x, y, x + w, y + h)

    def reference(self, stem):
        if stem not in self.slots and stem.endswith('1') and stem[:-1] in self.slots:
            stem = stem[:-1]
        return render_svg(ASSETS / self.style / (stem + ".svg")) if stem in self.slots else None

    def preview(self, directory, output):
        from preview_layout import build_module_preview
        return build_module_preview('bottom', directory, output, style=self.style)
