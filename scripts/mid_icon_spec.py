"""Default middle-navigation silhouettes and preview from Figma 67981:137962."""
import json
from pathlib import Path

from PIL import Image
from icon_preview import draw_slot, render_svg

ASSETS = Path(__file__).resolve().parents[1] / "assets/mid-icon-spec"


def box(rect):
    x, y, width, height = rect
    return x, y, x + width, y + height


class MidIconSpec:
    def __init__(self):
        self.slots = json.loads((ASSETS / "layout.json").read_text(encoding="utf-8"))
        self.prompts = json.loads((ASSETS / "default-prompts.json").read_text(encoding="utf-8"))
        with Image.open(ASSETS / "default.png") as image:
            self.board = image.convert("RGB")

    def reference(self, name):
        if name in self.slots:
            return render_svg((ASSETS / "vectors" / self.slots[name]["file"]).with_suffix(".svg"))

    def preview(self, directory, output, names, messages_only):
        from preview_layout import build_module_preview, MESSAGE_IDS
        selected=set(names)
        if messages_only:
            selected.intersection_update(MESSAGE_IDS)
        return build_module_preview('mid', directory, output, names=selected)
