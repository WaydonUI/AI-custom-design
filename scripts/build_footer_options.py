"""Build source Figma F1/F2/F3 footer choices with authentic logos.

No model calls. F2/F3 source: rXSM0ZWfi1HNssfYeEaeE4, section 65827:16751.
F1 source: 10vz65hunghJhuMqeuHyUw, component 6240:8808.
Original 710px content sits inside a 750px page with 20px side margins.
"""
import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageChops

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets/footer-layouts"
CONTENT = json.loads((OUT / "content.json").read_text(encoding="utf-8"))
HEIGHTS = {style: CONTENT[style]["height"] for style in ("F1", "F2", "F3")}
PARTNERS = ["PG", "JDB", "CQ9", "AG", "BBIN", "LEG", "EVO", "KY"]
BG, PLATE, INK, MUTED = "#212124", "#38383F", "#DDDEE3", "#A5A5AE"


def font(size):
    return ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", size)


def label(draw, xy, text, size=22, fill=INK):
    draw.text(xy, text, font=font(size), fill=fill)


def recolor_source_footer(source):
    """Match the wireframe palette while preserving authentic colored marks."""
    im = ImageOps.colorize(ImageOps.grayscale(source), "#1C1C1E", "#E7E7EA",
                          blackpoint=29, whitepoint=255).convert("RGBA")
    original_background = Image.new("RGB", source.size, (22, 31, 44))
    difference = ImageChops.difference(source.convert("RGB"), original_background)
    channels = difference.split()
    mask = ImageChops.lighter(ImageChops.lighter(channels[0], channels[1]), channels[2])
    mask = mask.point(lambda value: 255 if value else 0)
    # Licence marks, branded contact icons, and original partner/compliance marks.
    for box in [(20, 998, 160, 1124), (206,1017,296,1107),
                (20, 1242, 360, 1312), (20, 1718, 730, 1814)]:
        im.paste(source.crop(box), box[:2], mask.crop(box))
    # The source uses a dim blue for the description and contact text. Use the
    # same readable secondary text color as the other templates, including AA.
    source_gray = ImageOps.grayscale(source)
    for box in [(20,1562,730,1698), (48,1834,702,1952)]:
        text_mask = source_gray.crop(box).point(
            lambda value: max(0, min(255, round((value-29)*255/71))))
        im.paste(Image.new("RGBA", text_mask.size, MUTED), box[:2], text_mask)
    d = ImageDraw.Draw(im)
    for x, y, width, text in [(20,30,220,"娱乐城"), (265,30,220,"游戏"),
                              (510,30,220,"支持"), (20,933,150,"牌照合规"),
                              (20,1184,150,"联系我们"), (20,1373,150,"官方频道")]:
        d.rectangle((x,y,x+width-1,y+37), fill="#1C1C1E")
        label(d, (x,y+2), text, 26, INK)
    return im


def paragraph(draw, xy, text, width, rows, spacing, fill=MUTED):
    textfont = font(20)
    lines = wrapped_lines(draw, text, width, textfont)
    if len(lines) > rows:
        raise ValueError(f"Paragraph needs {len(lines)} lines; source area allows {rows}")
    for i, line in enumerate(lines):
        draw.text((xy[0], xy[1]+i*spacing-4), line, font=textfont, fill=fill)


def wrapped_lines(draw, text, width, textfont):
    lines, line = [], ""
    for token in re.findall(r"[A-Za-z0-9@.+©]+|.", text):
        if draw.textlength(line+token, font=textfont) > width:
            if token in "，。；：！？、）】》」』" and line:
                lines.append(line[:-1])
                line = line[-1]+token
            else:
                lines.append(line)
                line = token.lstrip()
        else:
            line += token
    if line:
        lines.append(line)
    return lines


def extract_logos():
    source = Image.open(OUT / "partner-logos-source.png").convert("RGBA")
    tree = ET.parse(OUT / "partner-logos-source.xml").getroot()
    logos = OUT / "partner-logos"
    logos.mkdir(exist_ok=True)
    records = []
    for node in tree:
        raw_name = node.attrib["name"].split("/", 1)[-1].strip()
        name = raw_name.replace("--", "").strip()
        # Preserve all source nodes, including alternate marks, by node ID.
        filename = node.attrib["id"].replace(":", "-") + ".png"
        x, y, w, h = [float(node.attrib[k]) for k in ("x", "y", "width", "height")]
        im = source.crop((round(x), round(y), round(x+w), round(y+h)))
        im.save(logos / filename)
        records.append({"name": name, "sourceName": raw_name, "nodeId": node.attrib["id"],
                        "path": "partner-logos/" + filename, "canvas": list(im.size)})
    (OUT / "partner-logos.json").write_text(json.dumps({
        "fileKey": "10vz65hunghJhuMqeuHyUw", "nodeId": "4159:45979",
        "export": "partner-logos-source.png", "logos": records,
        "note": "Original Figma marks and colors; preserve original opaque backgrounds where present."
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return {r["name"]: r for r in records}


def footer(style, logos):
    if style == "F1":
        source = Image.open(OUT / CONTENT[style]["source"]).convert("RGBA")
        if source.size != (750, HEIGHTS[style]):
            raise ValueError(f"Source Figma footer dimensions changed: {style} {source.size}")
        return recolor_source_footer(source)
    source = Image.open(OUT / CONTENT[style].get("source", "source/"+style+".png")).convert("RGBA")
    if source.size != (710, HEIGHTS[style]):
        raise ValueError(f"Source Figma export dimensions changed: {style} {source.size}")
    background = source.getpixel((709, 0))
    im = Image.new("RGBA", (750, HEIGHTS[style]), background)
    im.alpha_composite(source, (20, 0))
    d = ImageDraw.Draw(im)
    # The originals are kept byte-for-byte in source/. Remove only the number badge
    # and text placeholder bars; preserve plates, row geometry and all whitespace.
    d.rectangle((20, 0, 76, 47), fill=background)
    c = CONTENT[style]

    def text_slot(x, y, width, height, text, size=20, fill=MUTED, centered=False, plate=None):
        d.rectangle((round(20+x), y, round(20+x+width)-1, y+height-1),
                    fill=background if plate is None else plate)
        textfont = font(size)
        bounds = d.textbbox((0, 0), text, font=textfont)
        textwidth = bounds[2]-bounds[0]
        available = width if centered else 710-x
        if textwidth > available:
            raise ValueError(f"Copy exceeds available source row in {style}: {text}")
        tx = 20+x+(width-textwidth)/2 if centered else 20+x
        ty = y+(height-(bounds[3]-bounds[1]))/2-bounds[1]
        d.text((round(tx), round(ty)), text, font=textfont, fill=fill)

    def plate_label(x, y, width, height, text, size=20):
        textfont = font(size)
        bounds = d.textbbox((0, 0), text, font=textfont)
        d.text((round(20+x+(width-(bounds[2]-bounds[0]))/2),
                round(y+(height-(bounds[3]-bounds[1]))/2-bounds[1])),
               text, font=textfont, fill=MUTED)

    if style == "F2":
        text_slot(0, 32, 140, 26, c["heading"], 25, INK)
        d.rectangle((20, 70, 729, 221), fill=background)
        paragraph(d, (20,74), c["descriptionParagraph"], 710, 5, 32)
        text_slot(0, 250, 160, 26, c["partnersHeading"], 25, INK)
        for i, name in enumerate(c["partners"]):
            x, y, width, height = (i % 4)*181.5, 292+(i//4)*72, 165.5, 56
            logo = Image.open(OUT / logos[name]["path"]).convert("RGBA")
            logo = ImageOps.contain(logo, (136, 48), Image.Resampling.LANCZOS)
            im.alpha_composite(logo, (round(20+x+(width-logo.width)/2),
                                     round(y+(height-logo.height)/2)))
    else:
        card_background = source.getpixel((200, 70))
        d.rectangle((20, 32, 76, 47), fill=card_background)
        for i, text in enumerate(c["accordions"]):
            text_slot(24, 62+i*96, 140, 20, text, 24, INK, plate=card_background)
            x, y = 20+672, 72+i*96
            d.line([(x-6,y-3),(x,y+3),(x+6,y-3)], fill=INK, width=2)
        plate_label(265, 320, 180, 72, c["siteLogo"], 25)
        d.rectangle((20, 404, 729, 566), fill=background)
        paragraph(d, (20,408), c["declarationParagraph"], 710, 6, 28)
        for i, text in enumerate(c["responsibilityMarks"]):
            plate_label(193+i*174, 580, 150, 56, text, 21)
    return im


def expanded_footer(closed, collapsed_ids=()):
    """Render F3 group states without compressing the remaining footer."""
    c = CONTENT["F3"]
    measuring = ImageDraw.Draw(Image.new("RGB", (750, 1)))
    lines = wrapped_lines(measuring, c["expandedAbout"], 662, font(20))
    sections = [(c["accordions"][0], lines, 28),
                (c["accordions"][1], c["expandedHelp"], 44),
                (c["accordions"][2], c["expandedContact"], 44)]
    total = sum(80 if i in collapsed_ids else 80+32+len(items)*spacing
                for i,(_,items,spacing) in enumerate(sections))+32
    # Original folded group runs from y32 to y304. Keep the rest byte-for-byte.
    delta = total-272
    im = Image.new("RGBA", (750, closed.height+delta), closed.getpixel((749,0)))
    im.alpha_composite(closed.crop((0,304,750,closed.height)), (0,304+delta))
    d = ImageDraw.Draw(im)
    y = 32
    for section_id,(title, items, spacing) in enumerate(sections):
        folded = section_id in collapsed_ids
        height = 80 if folded else 80+32+len(items)*spacing
        d.rounded_rectangle((20,y,729,y+height-1),radius=18,fill="#2A2A2D")
        label(d,(44,y+25),title,24,INK)
        d.ellipse((678,y+26,705,y+53),fill="#48484E")
        arrow = [(686,y+36),(692,y+42),(698,y+36)] if folded else [(686,y+42),(692,y+36),(698,y+42)]
        d.line(arrow,fill=INK,width=2)
        if folded:
            y += height+16
            continue
        d.line((44,y+79,705,y+79),fill="#3A3A40",width=1)
        for i,text in enumerate(items):
            label(d,(44,y+96+i*spacing),text,20,MUTED)
            if spacing == 44:
                label(d,(682,y+96+i*spacing),"›",20,MUTED)
        y += height+16
    return im


def insert_footer(base, style, bottomnav_height):
    if base.width != 750 or not 0 < bottomnav_height < base.height:
        raise ValueError("Use a complete 750px-wide prototype and measured bottom navigation height")
    panel = Image.open(OUT / (style + ".png")).convert("RGBA")
    split = base.height - bottomnav_height
    result = Image.new("RGBA", (750, base.height + panel.height + 20), BG)
    result.alpha_composite(base.convert("RGBA").crop((0, 0, 750, split)), (0, 0))
    result.alpha_composite(panel, (0, split))
    result.alpha_composite(base.convert("RGBA").crop((0, split, 750, base.height)),
                           (0, split + panel.height + 20))
    return result


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    logos = extract_logos()
    board = Image.new("RGB", (1560, 83 + round(max(HEIGHTS.values())*500/750)), "#18181C")
    d = ImageDraw.Draw(board)
    for i, style in enumerate(("F1", "F2", "F3")):
        im = footer(style, logos)
        im.save(OUT / (style + ".png"))
        x = 20+i*520
        label(d, (x, 12), style, 28)
        preview = im.resize((500, round(im.height*500/750)), Image.Resampling.LANCZOS)
        board.paste(preview.convert("RGB"), (x, 63))
    board.save(OUT / "options.png")
    closed = Image.open(OUT / "F3.png").convert("RGBA")
    expanded = expanded_footer(closed)
    expanded.save(OUT / "F3-expanded.png")
    mixed = expanded_footer(closed, collapsed_ids=(0,))
    mixed.save(OUT / "F3-about-collapsed.png")
    states = Image.new("RGB", (1060,83+round(mixed.height*500/750)), "#18181C")
    sd = ImageDraw.Draw(states)
    for i,(text,im) in enumerate([("F3 · 折叠",closed),("F3 · 展开示例",mixed)]):
        label(sd,(20+i*520,12),text,28)
        states.paste(im.resize((500,round(im.height*500/750)),Image.Resampling.LANCZOS).convert("RGB"),(20+i*520,63))
    states.save(OUT / "F3-states.png")
    (OUT / "index.json").write_text(json.dumps({
        "width": 750, "contentWidth": 710, "sideMargin": 20, "source": CONTENT["source"],
        "content": "content.json", "contentStatus": CONTENT["contentStatus"],
        "choices": [{"id": k, "canvas": [750, HEIGHTS[k]],
                     "sourceCanvas": [750,HEIGHTS[k]] if k == "F1" else [710,HEIGHTS[k]],
                     "nodeId": CONTENT[k]["nodeId"],
                     "fileKey": CONTENT[k].get("fileKey", CONTENT["source"]["fileKey"]),
                     "source": CONTENT[k].get("source", "source/"+k+".png"), "prototype": k+".png"}
                    for k in ("F1", "F2", "F3")],
        "partnerLogoCatalog": "partner-logos.json", "F2Partners": PARTNERS,
        "F3States": {"collapsed": "F3.png", "expanded": "F3-expanded.png", "display": "F3-about-collapsed.png",
                     "displayState": {"about": "collapsed", "help": "expanded", "contact": "expanded"},
                     "comparison": "F3-states.png", "expandedCanvas": list(expanded.size), "displayCanvas": list(mixed.size)},
        "note": "Template dimensions are layout references, not backend upload specifications."
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Built F1/F2/F3 footer choices and original partner logo catalogue")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path)
    parser.add_argument("--style", choices=HEIGHTS)
    parser.add_argument("--bottomnav-height", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if any(v is not None for v in (args.prototype, args.style, args.bottomnav_height, args.output)):
        if not all(v is not None for v in (args.prototype, args.style, args.bottomnav_height, args.output)):
            parser.error("Insertion requires --prototype, --style, --bottomnav-height and --output")
        if args.output.exists():
            parser.error("Use a new output path; existing prototype will not be overwritten")
        insert_footer(Image.open(args.prototype), args.style, args.bottomnav_height).save(args.output)
        print(args.output)
    else:
        build()
