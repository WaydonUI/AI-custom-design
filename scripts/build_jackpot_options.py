"""Build complete J1/J2/none homepage prototypes without any model calls.

The legacy B2-3 source is a viewport crop. Its catalogue declares a 3x3
portrait grid and 636px overflow; reconstruct those declared cells only.
"""
from pathlib import Path
import json
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets/jackpot-layouts"


def centered_text(draw, y, text, font, fill):
    box = draw.textbbox((0, 0), text, font=font)
    x = 375 - (box[2] - box[0]) / 2 - box[0]
    draw.text((x, y), text, font=font, fill=fill)


def complete_b2_3(base):
    if base.size != (750, 1334):
        raise ValueError("Expected the legacy B2-3 750x1334 source")
    im = Image.new("RGB", (750, 1970), "#212124")
    # Keep original module sizes; use exactly 20px between major modules.
    for top, bottom, target in [(0, 90, 0), (112, 333, 110),
                                (355, 405, 351), (427, 552, 421),
                                (573, 713, 566), (733, 837, 726),
                                (864, 904, 850)]:
        im.paste(base.crop((0, top, 750, bottom)), (0, target))
    d = ImageDraw.Draw(im)
    for row in range(3):
        y = 910 + row * 312
        for x, width in [(33, 197), (277, 196), (520, 197)]:
            im.paste(base.crop((x, 925, x + width, 1187)), (x, y))
            # Caption placeholders, outside each unchanged 3:4 cover.
            d.rounded_rectangle((x + 57, y + 275, x + width - 57, y + 281), radius=3, fill="#49494E")
    im.paste(base.crop((0, 1210, 750, 1334)), (0, 1846))
    return im


def insert_jackpot(base, code):
    height = {"J1": 90, "J2": 444, "none": 0}[code]
    if not height:
        return base.copy()
    at, shift = 566, height + 20
    im = Image.new("RGB", (750, base.height + shift), "#212124")
    im.paste(base.crop((0, 0, 750, at)), (0, 0))
    im.paste(base.crop((0, at, 750, base.height)), (0, at + shift))
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 28)
    caption = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 24)
    if code == "J1":
        d.rounded_rectangle((20, at, 730, at + 90), radius=12, fill="#3C3C44")
        d.text((42, at + 25), "彩金池", font=font, fill="#DDDEE3")
        d.rounded_rectangle((300, at + 18, 710, at + 72), radius=8, fill="#575761")
        d.text((330, at + 27), "— — — — — —", font=caption, fill="#E0E1E6")
    else:
        d.rectangle((0, at, 749, at + height - 1), fill="#383840")
        d.rounded_rectangle((55, at + 30, 695, at + 264), radius=12, fill="#4A4A55")
        centered_text(d, at + 126, "插画区域", font, "#BFC0C8")
        centered_text(d, at + 286, "彩金池", font, "#DDDEE3")
        d.rounded_rectangle((115, at + 338, 635, at + 412), radius=8, fill="#575761")
        centered_text(d, at + 360, "— — — — — —", caption, "#E0E1E6")
    return im


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    base = complete_b2_3(Image.open(ROOT / "assets/auth-templates/B2-3/loggedOut-prototype.png").convert("RGB"))
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 28)
    caption = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 24)
    for code, height in [("J1", 90), ("J2", 444), ("none", 0)]:
        im = insert_jackpot(base, code)
        im.save(OUT / f"{code}.png")
    board = Image.new("RGB", (1260, 63 + round(2434 * 400 / 750) + 38), "#18181C")
    d = ImageDraw.Draw(board)
    for i, (code, label) in enumerate([("J1", "J1"), ("J2", "J2"), ("none", "不添加")]):
        x = 20 + i * 420
        d.text((x, 12), label, font=font, fill="#DDDEE3")
        preview = Image.open(OUT / f"{code}.png")
        board.paste(preview.resize((400, round(preview.height * 400 / 750)), Image.Resampling.LANCZOS), (x, 63))
    board.save(OUT / "options.png")
    (OUT / "index.json").write_text(json.dumps({"viewport":[750,1334],"fullPage":True,"choices":[{"id":"J1","enabled":True,"canvas":[750,2080],"slot":[710,90]},{"id":"J2","enabled":True,"canvas":[750,2434],"slot":[750,444]},{"id":"none","enabled":False,"canvas":[750,1970],"slot":None}],"baseSource":"B2-3: declared 3x3 portrait grid, catalogue overflow 636px; caption placeholders","slotSource":"existing Demo; not upload image specification"},ensure_ascii=False,indent=2),encoding="utf-8")
    print("Built J1, J2 and no-jackpot layout options")


if __name__ == "__main__":
    build()
