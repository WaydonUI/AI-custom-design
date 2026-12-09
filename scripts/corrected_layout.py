"""Redraw owner H5 card faces at the matched specification ratio before page generation.

Image models follow the uploaded layout picture more than prompt text. When a card group
is switched to a specification ratio, the uploaded reference must show that ratio too.
Cards are measured on the 750px prototype as `referenceRects` ([{x, y, width, height}]).
Each card row keeps its top edge, card widths, columns and gaps; only the face height
changes, and everything below the row moves by the height difference.
"""
from PIL import Image, ImageDraw

RATIO_TOLERANCE = 0.02
ROW_TOLERANCE = 2
FACE_FILL = (217, 217, 217, 255)
FACE_LINE = (150, 150, 150, 255)


def _rects(card, width, height):
    rects = card.get('referenceRects') or []
    if not isinstance(rects, list):
        raise ValueError(f"{card.get('id')} 的 referenceRects 需为卡面矩形列表")
    for r in rects:
        if not isinstance(r, dict) or any(type(r.get(k)) not in (int, float) for k in ('x', 'y', 'width', 'height')):
            raise ValueError(f"{card.get('id')} 的 referenceRects 每项需含数值 x、y、width、height")
        if r['width'] <= 0 or r['height'] <= 0 or r['x'] < 0 or r['y'] < 0 \
                or r['x'] + r['width'] > width or r['y'] + r['height'] > height:
            raise ValueError(f"{card.get('id')} 的卡面矩形超出750px原型范围")
    return rects


def needs_correction(card):
    """True when the reference face ratio differs from the matched asset ratio."""
    if not card.get('referenceRects') or 'assetSize' not in card:
        return False
    if card.get('referenceClipped'):
        return True
    rw, rh = card['referenceFaceSize']
    sw, sh = card['assetSize']
    return abs((rw / rh) / (sw / sh) - 1) > RATIO_TOLERANCE


def _rows(cards, width, height):
    rows = []
    for card in cards:
        if not needs_correction(card):
            continue
        sw, sh = card['assetSize']
        for r in _rects(card, width, height):
            x, y, w, h = (round(r[k]) for k in ('x', 'y', 'width', 'height'))
            if card.get('referenceClipped') and any(e in ('left','right') for e in card.get('clippedEdges', [])):
                w = card['faceSize'][0]
                if x + w > width:
                    raise ValueError('完整卡面超出布局宽度，请模型按完整列槽重排修正版参考图，不能保留半张卡')
            face = dict(id=card.get('id'), x=x, width=w, height=max(1, round(w * sh / sw)), ratio=card.get('aspectRatio'))
            row = next((row for row in rows if abs(row['y'] - y) <= ROW_TOLERANCE
                        and abs(row['height'] - h) <= ROW_TOLERANCE), None)
            if row is None:
                rows.append(dict(y=y, height=h, faces=[face]))
            else:
                row['faces'].append(face)
    rows.sort(key=lambda row: row['y'])
    for row in rows:
        faces = sorted(row['faces'], key=lambda face: face['x'])
        if any(left['x'] + left['width'] > right['x'] for left, right in zip(faces, faces[1:])):
            raise ValueError('补齐后的完整卡面发生重叠，请模型按完整列槽重排修正版参考图')
    for upper, lower in zip(rows, rows[1:]):
        if upper['y'] + upper['height'] > lower['y']:
            raise ValueError('卡面行在纵向重叠，请核对 referenceRects')
    return rows


def correct_layout(image, cards):
    """Return (corrected RGBA image, change records). Unchanged image when nothing to fix."""
    source = image.convert('RGBA')
    rows = _rows(cards, *source.size)
    if not rows:
        return source, []
    strips, changes, cursor = [], [], 0
    for row in rows:
        strips.append(source.crop((0, cursor, source.width, row['y'])))
        band = source.crop((0, row['y'], source.width, row['y'] + row['height']))
        new_height = max(face['height'] for face in row['faces'])
        background = source.getpixel((0, row['y']))
        rebuilt = Image.new('RGBA', (source.width, new_height), background)
        rebuilt.alpha_composite(band.crop((0, 0, source.width, min(row['height'], new_height))))
        draw = ImageDraw.Draw(rebuilt)
        for face in row['faces']:
            # Clear the old face first so the original ratio cannot show through.
            draw.rectangle((face['x'], 0, face['x'] + face['width'] - 1, new_height - 1), fill=background)
            draw.rounded_rectangle((face['x'], 0, face['x'] + face['width'] - 1, face['height'] - 1),
                                   radius=max(4, round(min(face['width'], face['height']) * 0.06)),
                                   fill=FACE_FILL, outline=FACE_LINE, width=2)
            if face['ratio']:
                draw.text((face['x'] + 8, 6), ':'.join(map(str, face['ratio'])), fill=FACE_LINE)
        strips.append(rebuilt)
        changes.append(dict(y=row['y'], oldHeight=row['height'], newHeight=new_height,
                            delta=new_height - row['height'], cards=sorted({f['id'] for f in row['faces']})))
        cursor = row['y'] + row['height']
    strips.append(source.crop((0, cursor, source.width, source.height)))
    result = Image.new('RGBA', (source.width, sum(s.height for s in strips)))
    y = 0
    for strip in strips:
        result.alpha_composite(strip, (0, y))
        y += strip.height
    return result, changes
