"""Game category outlines and preview geometry from Figma 67981:139486."""
import json
from pathlib import Path
from PIL import Image
from icon_preview import draw_slot, render_svg

ASSETS = Path(__file__).resolve().parents[1] / "assets/game-icon-spec"


class GameIconSpec:
    def __init__(self):
        self.slots = json.loads((ASSETS / "layout.json").read_text(encoding="utf-8-sig"))
        with Image.open(ASSETS / "board.png") as source:
            self.board = source.convert("RGB")

    def reference(self, name):
        return render_svg(ASSETS / "vectors" / (self.slots[name]["stem"] + ".svg"))

    def preview(self, directory, output, monochrome):
        from preview_layout import build_module_preview
        return build_module_preview('game', directory, output, include_color=not monochrome)
