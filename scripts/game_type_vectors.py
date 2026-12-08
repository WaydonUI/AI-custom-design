"""Export the mandatory 13 native game-category vectors and their preview.

This is deterministic vector work. It never calls a gateway or embeds raster data.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import json
import re
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFont, ImageOps
from icon_preview import bundled_render, remember_render, render_svg

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "game-icon-spec"
SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)
SIZE = (100, 76)
LABELS = {
    "popular": "热门", "table-games": "棋牌", "fishing": "捕鱼",
    "live-casino": "真人", "slots": "电子", "sports": "体育",
    "esports": "电竞", "rooster": "斗鸡", "lottery": "彩票",
    "trial": "试玩", "blockchain": "区块链", "recent": "最近",
    "favorites": "收藏",
}
NON_PAINT_CONTEXTS = {"defs", "mask", "clipPath", "filter", "pattern"}


def _opaque_geometric_mask(node):
    """Recognize the one rectangular white clip mask in the native lottery SVG.

    Do not convert arbitrary luminance/alpha masks, gradients or partial opacity.
    """
    if _local(node.tag) != "mask" or len(node) != 1:
        return False
    if not re.fullmatch(r"\s*(?:mask-type\s*:\s*(?:luminance|alpha)\s*;?)?\s*", node.get("style", "").lower()):
        return False
    try:
        if not all(abs(float(node.get(key, "nan"))-value)<1e-9 for key,value in {"x":11,"y":13,"width":77,"height":51}.items()):
            return False
    except ValueError:
        return False
    child = node[0]
    return (
        node.get("maskUnits") == "userSpaceOnUse"
        and node.get("maskContentUnits", "userSpaceOnUse") == "userSpaceOnUse"
        and _local(child.tag) == "path"
        and child.get("d") == "M11.0605 13H87.4804V63.262H11.0605V13Z"
        and child.get("fill", "").lower() in ("white", "#ffffff", "#fff")
        and not child.get("stroke")
        and not child.get("style")
        and all(child.get(key, "1") == "1" for key in ("opacity", "fill-opacity"))
        and all(node.get(key, "1") == "1" for key in ("opacity", "fill-opacity"))
        and not child.get("filter")
        and not node.get("filter")
    )


def _compatible_geometry_masks(root):
    """Move the opaque lottery mask to defs/clipPath for thumbnail compatibility."""
    converted = []
    for parent in list(root.iter()):
        for mask in list(parent):
            if not _opaque_geometric_mask(mask):
                continue
            identifier = mask.get("id")
            if not identifier:
                raise ValueError("Opaque geometric mask has no ID")
            defs = next((child for child in parent if _local(child.tag) == "defs"), None)
            if defs is None:
                defs = ET.Element(f"{{{SVG_NS}}}defs")
                parent.insert(0, defs)
            clip = ET.SubElement(defs, f"{{{SVG_NS}}}clipPath", {
                "id": identifier, "clipPathUnits": "userSpaceOnUse"
            })
            clip.append(deepcopy(mask[0]))
            parent.remove(mask)
            for node in root.iter():
                if node.get("mask") == f"url(#{identifier})":
                    node.attrib.pop("mask")
                    node.set("clip-path", f"url(#{identifier})")
            converted.append(identifier)
    return converted


def normalize_svg_compatibility(source_path, output_path=None):
    """Normalize the known opaque lottery mask without repainting or rescaling.

    Files without the recognized mask are copied byte-for-byte. Complex or
    partially transparent masks remain unchanged. Callers can pass an output
    path inside their task to avoid editing a user-provided original.
    """
    source = Path(source_path).resolve()
    output = Path(output_path).resolve() if output_path else source
    original = ET.parse(source).getroot()
    if _local(original.tag) != "svg":
        raise ValueError("Expected an SVG document")
    converted = _compatible_geometry_masks(original)
    output.parent.mkdir(parents=True, exist_ok=True)
    if converted:
        ET.ElementTree(original).write(output, encoding="utf-8", xml_declaration=False)
    elif output != source:
        output.write_bytes(source.read_bytes())
    return {"source":str(source),"output":str(output),"convertedMasks":converted}


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _slots():
    data = json.loads((ASSETS / "layout.json").read_text(encoding="utf-8-sig"))
    if set(data) != set(LABELS):
        raise ValueError("Game category specification must contain the 13 required IDs")
    return data


def _recolor(node, color, blocked=False):
    # White/black inside luminance masks are geometry, not visible role colors.
    blocked = blocked or _local(node.tag) in NON_PAINT_CONTEXTS
    if not blocked:
        for attr in ("fill", "stroke"):
            paint = node.get(attr)
            if paint and paint.lower() not in ("none", "transparent") and not paint.startswith("url("):
                node.set(attr, color)
        style = node.get("style")
        if style:
            def replace(match):
                value = match.group(2).strip()
                if value.lower() in ("none", "transparent") or value.startswith("url("):
                    return match.group(0)
                return match.group(1) + color
            node.set("style", re.sub(r"((?:fill|stroke)\s*:\s*)([^;]+)", replace, style))
    for child in node:
        _recolor(child, color, blocked)


def export_game_vectors(output_dir, color="#FFFFFF") -> dict[str, str]:
    """Export all 13 categories into output_dir; return ID -> absolute SVG path.

    The source is 101x76. A single uniform transform fits it into 100x76;
    path data, negative space and mask contents remain unchanged.
    """
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
        raise ValueError("Vector color must be a six-digit HEX value")
    output = Path(output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    result = {}
    for type_id, slot in _slots().items():
        source = ASSETS / "vectors" / (slot["stem"] + ".svg")
        original = ET.parse(source).getroot()
        if any(_local(node.tag) == "image" for node in original.iter()):
            raise ValueError(f"Mandatory vector contains a raster image: {source}")
        x, y, width, height = map(float, original.get("viewBox", "").split())
        if min(width, height) <= 0:
            raise ValueError(f"Invalid viewBox: {source}")
        scale = min(SIZE[0] / width, SIZE[1] / height)
        offset_x = (SIZE[0] - width * scale) / 2 - x * scale
        offset_y = (SIZE[1] - height * scale) / 2 - y * scale
        vector = ET.Element(f"{{{SVG_NS}}}svg", dict(original.attrib))
        vector.set("width", "100")
        vector.set("height", "76")
        vector.set("viewBox", "0 0 100 76")
        group = ET.SubElement(vector, f"{{{SVG_NS}}}g", {
            "transform": f"translate({offset_x:.10f} {offset_y:.10f}) scale({scale:.10f})"
        })
        for child in original:
            group.append(deepcopy(child))
        _compatible_geometry_masks(group)
        _recolor(group, color.upper())
        destination = output / (slot["stem"] + ".svg")
        ET.ElementTree(vector).write(destination, encoding="utf-8", xml_declaration=False)
        _remember_recolored(source, destination, color.upper())
        result[type_id] = str(destination)
    validate_game_vectors(output)
    return result


def _remember_recolored(source, destination, color):
    """Without resvg-py: derive the exported raster from the bundled render.

    Export only applies a uniform fit and paints every visible fill/stroke one color,
    so the result equals the source alpha, scaled into 100x76, filled with that color.
    """
    image = bundled_render(source.read_text(encoding="utf-8-sig"))
    if image is None:
        return
    canvas = (SIZE[0] * 3, SIZE[1] * 3)
    fitted = ImageOps.contain(image, canvas, Image.Resampling.LANCZOS)
    alpha = Image.new("L", canvas, 0)
    alpha.paste(fitted.getchannel("A"), ((canvas[0] - fitted.width) // 2, (canvas[1] - fitted.height) // 2))
    raster = Image.new("RGBA", canvas, color)
    raster.putalpha(alpha)
    remember_render(destination.read_text(encoding="utf-8-sig"), raster)


def _path_geometry(root):
    return [tuple(node.get(name) for name in ("d", "fill-rule", "clip-rule"))
            for node in root.iter() if _local(node.tag) == "path"]


def _structural_signature(node):
    return (_local(node.tag), tuple(node.attrib.items()),
            tuple(_structural_signature(child) for child in node))


def validate_game_vectors(game_dir):
    """Validate dimensions, preserved paths/masks and transparent rendering."""
    folder = Path(game_dir).resolve()
    checks = []
    for type_id, slot in _slots().items():
        source = ASSETS / "vectors" / (slot["stem"] + ".svg")
        file = folder / source.name
        root = ET.parse(file).getroot()
        original = ET.parse(source).getroot()
        if (root.get("width"), root.get("height"), root.get("viewBox")) != ("100", "76", "0 0 100 76"):
            raise ValueError(f"SVG is not 100x76: {file}")
        if any(_local(node.tag) in ("image", "foreignObject") for node in root.iter()):
            raise ValueError(f"SVG is not a native vector: {file}")
        if _path_geometry(root) != _path_geometry(original):
            raise ValueError(f"Source paths or winding rules changed: {file}")
        masks = [_structural_signature(node) for node in root.iter() if _local(node.tag) == "mask"]
        source_masks = [_structural_signature(node) for node in original.iter()
                        if _local(node.tag) == "mask" and not _opaque_geometric_mask(node)]
        if masks != source_masks:
            raise ValueError(f"Source masks changed: {file}")
        converted_mask_ids = []
        for source_mask in original.iter():
            if not _opaque_geometric_mask(source_mask):
                continue
            identifier = source_mask.get("id")
            clip = next((node for node in root.iter()
                         if _local(node.tag) == "clipPath" and node.get("id") == identifier), None)
            if (clip is None or clip.get("clipPathUnits") != "userSpaceOnUse"
                    or len(clip) != 1
                    or _structural_signature(clip[0]) != _structural_signature(source_mask[0])):
                raise ValueError(f"Opaque mask was not converted to the equivalent clip: {file}")
            if any(node.get("mask") == f"url(#{identifier})" for node in root.iter()):
                raise ValueError(f"Old mask reference survived: {file}")
            if not any(node.get("clip-path") == f"url(#{identifier})" for node in root.iter()):
                raise ValueError(f"Equivalent clip is not referenced: {file}")
            converted_mask_ids.append(identifier)
        image = render_svg(file)
        alpha = image.getchannel("A")
        if not alpha.getbbox() or alpha.getextrema() != (0, 255):
            raise ValueError(f"Empty vector or opaque background: {file}")
        if any(alpha.getpixel(point) for point in [(0, 0), (image.width-1, 0),
                                                  (0, image.height-1), (image.width-1, image.height-1)]):
            raise ValueError(f"Vector has an opaque corner: {file}")
        checks.append({"id": type_id, "label": LABELS[type_id], "path": str(file),
                       "source": str(source), "size": list(SIZE), "pathsPreserved": True,
                       "masksPreserved": True, "opaqueMasksConvertedToClipPath": converted_mask_ids,
                       "rasterElements": 0, "transparent": True,
                       "pathCount": len(_path_geometry(root))})
    return checks


def _font(size):
    candidates = [Path("C:/Windows/Fonts/msyh.ttc"),
                  Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")]
    for file in candidates:
        if file.exists():
            return ImageFont.truetype(str(file), size)
    return ImageFont.load_default(size=size)


def build_game_preview(game_dir, output_path, include_color=True):
    """Build a labeled vector row plus the optional delivered-color row.

    Types are matched by file stem; source color-board positions are not reused.
    If no PNG exists, only the mandatory vector row is shown.
    """
    folder = Path(game_dir).resolve()
    validate_game_vectors(folder)
    from preview_layout import build_module_preview
    return build_module_preview('game', folder, output_path, include_color=include_color)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path, help="Game-type icon directory")
    parser.add_argument("--color", default="#FFFFFF")
    parser.add_argument("--preview", type=Path)
    parser.add_argument("--no-color", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    files = export_game_vectors(args.output_dir, args.color)
    report = {"count": len(files), "files": files,
              "checks": validate_game_vectors(args.output_dir)}
    if args.preview:
        report["preview"] = build_game_preview(args.output_dir, args.preview, not args.no_color)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"count": len(files), "output": str(args.output_dir.resolve()),
                      "preview": report.get("preview")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
