"""Measure the selected native card module, never its upload artwork or column slot.

The PNG detector is deliberately limited to the native gray prototypes. A changed
or illustrated export that cannot be identified returns unresolved, not guesses.
"""
import copy
import hashlib
import json
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from pathlib import Path

from PIL import Image, ImageChops

CACHE = Path(__file__).resolve().parents[1] / 'assets' / 'template-modules'
VERSION = 1
INDEX_FILES = ('index.json', 'game-style-source.json', 'platform-source.json', 'card-layouts-596.json')


def _load(root, name):
    return json.loads((root / name).read_text(encoding='utf-8-sig'))


def _identity(root, source):
    index = _load(root, 'index.json')['modules']
    entry = index.get(source)
    if not entry:
        raise ValueError(f'没有原生模块索引：{source}')
    narrow = _load(root, 'card-layouts-596.json').get(source, {})
    wide = narrow.get('wideSourceId', source)
    games = _load(root, 'game-style-source.json')
    for style, item in games.items():
        for layout in [item, *item.get('variants', [])]:
            if wide == layout['sourceId']:
                return dict(kind='games', style=style, columns=layout['columns'],
                            rows=layout['rows'], title='inside' if style == 'G1' else 'outside-below',
                            shape='circle' if style == 'G5' else 'rounded-rectangle',
                            path=root / entry['path'], wideSourceId=wide, narrow=narrow)
    platforms = _load(root, 'platform-source.json')
    for item in platforms['modules']:
        if wide == item['sourceId'] or source == 'platform-' + item['key']:
            style = item['key']
            card = next(c for c in platforms['cards'] if c['key'] == style)
            return dict(kind='platforms', style=style, columns=narrow.get('columns', item['columns']),
                        rows=1, title='inside' if style in ('T2', 'T3') else 'outside-below',
                        shape='circle' if style == 'T4' else 'rounded-rectangle',
                        cardRatio=card['width'] / card['height'],
                        cardGap=narrow.get('cardGap', item.get('cardGap')),
                        path=root / entry['path'], wideSourceId=item['sourceId'], narrow=narrow)
    raise ValueError(f'不是已索引的游戏/平台卡片模块：{source}')


def _evidence(root, path, source, size):
    return dict(schemaVersion=VERSION, source=source, renderedSize=list(size),
                pngSha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                indexSha256={name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                             for name in INDEX_FILES})


def _components(image):
    # Native card fill is #38383C. Restrict to this known substrate, excluding
    # header icons/text; do not detect arbitrary illustrations as card bounds.
    rgba = image.convert('RGBA')
    rgb = rgba.convert('RGB')
    delta = ImageChops.difference(rgb, Image.new('RGB', image.size, (56, 56, 60)))
    channels = delta.split()
    maximum = ImageChops.lighter(ImageChops.lighter(channels[0], channels[1]), channels[2])
    mask = ImageChops.multiply(maximum.point(lambda x: 255 if x <= 2 else 0),
                               rgba.getchannel('A').point(lambda x: 255 if x >= 240 else 0))
    pixels = mask.tobytes()
    width, height = image.size
    parent, boxes, areas = [], [], []
    previous = []

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for y in range(height):
        line = pixels[y * width:(y + 1) * width]
        runs, x = [], 0
        while x < width:
            if not line[x]:
                x += 1
                continue
            start = x
            while x < width and line[x]:
                x += 1
            end = x
            matches = [find(i) for a, b, i in previous if a < end and b > start]
            if matches:
                root = matches[0]
                for i in matches[1:]:
                    i, root = find(i), find(root)
                    if i != root:
                        parent[i] = root
                        a, b = boxes[root], boxes[i]
                        boxes[root] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                        areas[root] += areas[i]
                root = find(root)
                b = boxes[root]
                boxes[root] = [min(b[0], start), b[1], max(b[2], end), y + 1]
                areas[root] += end - start
            else:
                root = len(parent)
                parent.append(root)
                boxes.append([start, y, end, y + 1])
                areas.append(end - start)
            runs.append((start, end, root))
        previous = runs
    return [b for i, b in enumerate(boxes) if find(i) == i and areas[i] > 800
            and b[2] - b[0] > 40 and b[3] - b[1] > 40]


def _edge_span(image, box, horizontal=True):
    # Coverage at the straight central boundary recovers fractional raster
    # edges. Only report game measurements to 1px; PNGs do not expose Figma floats.
    x0, y0, x1, y1 = box
    if horizontal:
        fixed = (y0 + y1) // 2
        first, last, limit = x0, x1, image.width
        pixel = lambda n: image.getpixel((n, fixed))
    else:
        fixed = (x0 + x1) // 2
        first, last, limit = y0, y1, image.height
        pixel = lambda n: image.getpixel((fixed, n))
    bg = image.getpixel((0, image.height - 1))

    def coverage(n):
        p = pixel(n)
        if p[3] < 255:
            return p[3] / 255 if p[3] and max(p[:3]) < 90 else 0
        if bg[3] == 255 and bg[0] != 56:
            return max(0, min(1, (p[0] - bg[0]) / (56 - bg[0])))
        return 1 if max(abs(p[i] - (56, 56, 60)[i]) for i in range(3)) < 4 else 0
    start, end = float(first), float(last)
    if first > 0 and 0 < coverage(first - 1) < 1:
        start = first - coverage(first - 1)
    if last < limit and 0 < coverage(last) < 1:
        end = last + coverage(last)
    return start, end


def _rect(x, y, w, h):
    return dict(x=round(x, 4), y=round(y, 4), width=round(w, 4), height=round(h, 4))


def extract_card_geometry(source, module_rect, cache_dir=None):
    """Return one module's geometry. rect is its actual composed page rectangle.

    Exact metadata/layout arithmetic is labeled separately from 1px PNG
    measurements. A height crop is respected (e.g. C's single game row).
    """
    root = Path(cache_dir) if cache_dir else CACHE
    result = dict(source=source, moduleRect=copy.deepcopy(module_rect), status='unresolved')
    try:
        identity = _identity(root, source)
        with Image.open(identity['path']) as raw:
            image = raw.convert('RGBA')
        size = (module_rect['width'], module_rect['height'])
        result['evidence'] = _evidence(root, identity['path'], source, size)
        if size[0] != image.width or not 0 < size[1] <= image.height:
            raise ValueError('显示模块被缩放或超出原生PNG；不能沿用原卡面尺寸')
        if size[1] < image.height and any(b[1] < size[1] < b[3] for b in _components(image)):
            raise ValueError('裁切穿过卡面，无法提供完整显示卡面')
        image = image.crop((0, 0, *size))
        boxes = sorted(_components(image), key=lambda b: (b[1], b[0]))
        columns = identity['columns']
        # Group rows by a small raster tolerance, rather than trusting the index
        # row count when the selected starter has cropped the module.
        rows = []
        for box in boxes:
            row = next((r for r in rows if abs(r[0][1] - box[1]) <= 2), None)
            if row is None:
                rows.append([box])
            else:
                row.append(box)
        if not rows or any(len(r) != columns for r in rows) or len(rows) > identity['rows']:
            raise ValueError('原生灰色卡面数量/列数无法可靠识别')
        if size[1] == raw.height and len(rows) != identity['rows']:
            raise ValueError('完整原生模块的卡面行数与来源索引不一致')
        faces = []
        precision = 'native-png-1px'
        for row in rows:
            for box in sorted(row, key=lambda b: b[0]):
                left, right = _edge_span(image, box)
                top, bottom = _edge_span(image, box, False)
                faces.append(_rect(round(left), round(top), round(right - left), round(bottom - top)))
        gap = identity.get('cardGap')
        # Only use exact arithmetic when the metadata actually declares the gap
        # and native artwork ratio, and the detected full-width row agrees.
        if identity['kind'] == 'platforms' and gap is not None:
            w = (image.width - gap * (columns - 1)) / columns
            h = w / identity['cardRatio']
            if any(abs(f['width'] - w) > 2 or abs(f['height'] - h) > 2 for f in faces):
                raise ValueError('平台卡面实测与来源宽高比/间距不一致，需刷新来源资料')
            y = faces[0]['y']
            faces = [_rect(i * (w + gap), y, w, h) for i in range(columns)]
            precision = 'native-index-layout-arithmetic'
        # Reject partial last rows; a crop may only remove complete rows.
        if any(f['y'] + f['height'] > image.height + 1 for f in faces):
            raise ValueError('卡面被裁切，无法提供完整显示卡面')
        # Verify the indexed title relationship against the first card's lower
        # band. The native titles are light gray; a moved/missing outside title
        # must not silently inherit a different layout's relationship.
        first = faces[0]
        next_y = rows[1][0][1] if len(rows) > 1 else image.height
        right = (first['x'] + first['width'] + faces[1]['x']) / 2 if columns > 1 else image.width
        band_top = min(next_y, round(first['y'] + first['height']) + 1)
        band = image.crop((0, band_top, round(right), next_y))
        outside_title_pixels = sum(1 for r, g, b, a in band.getdata() if a >= 200 and min(r, g, b) >= 85)
        observed_title = 'outside-below' if outside_title_pixels >= 10 else 'inside'
        if observed_title != identity['title']:
            raise ValueError('原生卡面标题图内/图外关系与来源样式不一致，需核对当前原型')
        # Alignment regions partition available width halfway through neighboring
        # gutters. They are derived regions, not the original Figma column slots.
        cards = []
        for i, face in enumerate(faces):
            col, row = i % columns, i // columns
            row_faces = faces[row * columns:(row + 1) * columns]
            left = 0 if col == 0 else (row_faces[col - 1]['x'] + row_faces[col - 1]['width'] + face['x']) / 2
            right = image.width if col == columns - 1 else (face['x'] + face['width'] + row_faces[col + 1]['x']) / 2
            next_y = rows[row + 1][0][1] if row + 1 < len(rows) else image.height
            slot = _rect(left, face['y'], right - left, next_y - face['y'])
            cards.append(dict(row=row + 1, column=col + 1, faceRect=face,
                              pageFaceRect=_rect(module_rect['x'] + face['x'], module_rect['y'] + face['y'], face['width'], face['height']),
                              slotRect=None, alignmentRegionRect=slot,
                              titlePlacement=identity['title'], shape=identity['shape']))
        h_gaps = [round(faces[i + 1]['x'] - faces[i]['x'] - faces[i]['width'], 4)
                  for i in range(len(faces) - 1) if (i + 1) % columns]
        v_gaps = [round(faces[i + columns]['y'] - faces[i]['y'] - faces[i]['height'], 4)
                  for i in range(len(faces) - columns)]
        exact_ratio = Fraction(identity['cardRatio']).limit_denominator(10000) if identity.get('cardRatio') else None
        ratio_label = f'{exact_ratio.numerator}:{exact_ratio.denominator}' if exact_ratio else ('1:1' if faces[0]['width'] == faces[0]['height'] else None)
        result.update(status='resolved', module=identity['kind'], style=identity['style'],
                      wideSourceId=identity['wideSourceId'], columns=columns, rows=len(rows),
                      titlePlacement=identity['title'], shape=identity['shape'], cards=cards,
                      horizontalFaceGaps=h_gaps, verticalFaceGaps=v_gaps,
                      measurement=dict(method=precision, tolerancePx=1 if precision == 'native-png-1px' else 0.0001),
                      aspectRatio=dict(width=faces[0]['width'], height=faces[0]['height'],
                                       value=round(faces[0]['width'] / faces[0]['height'], 6), notation=ratio_label))
    except (ValueError, KeyError, OSError, StopIteration) as error:
        result['reason'] = str(error)
    return result


def manifest_card_geometry(manifest, cache_dir=None):
    """Validate embedded geometry against current evidence, otherwise recompute.

    Callers may save the returned list at manifest.cardGeometry. There is no
    process/global cache: same source with a different crop/placement is distinct.
    """
    root = Path(cache_dir) if cache_dir else CACHE
    cached = manifest.get('cardGeometry', [])
    result = []
    for module in manifest.get('geometry', {}).get('modules', []):
        if module.get('module') not in ('games', 'platforms'):
            continue
        if not module.get('source'):
            result.append(dict(status='unresolved', source=module.get('id') or module['module'],
                               reason='缺少原生卡面来源，需参考图实测'))
            continue
        source, rect = module['source'], module['rect']
        existing = next((g for g in cached if g.get('source') == source and g.get('moduleRect') == rect), None)
        try:
            current = _evidence(root, _identity(root, source)['path'], source, (rect['width'], rect['height']))
        except (ValueError, KeyError, OSError, StopIteration):
            current = None
        if existing and current and existing.get('evidence') == current:
            result.append(copy.deepcopy(existing))
        else:
            result.append(extract_card_geometry(source, rect, root))
    return result


def prompt_px(value):
    """Whole pixels for prompts; measurement data retains its original precision."""
    return str(Decimal(str(value)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def card_prompt_lines(manifest, cache_dir=None, *, include_positions=False):
    """Chinese geometry clauses for page generation; unresolved numbers are omitted."""
    lines = []
    for geometry in manifest_card_geometry(manifest, cache_dir):
        if geometry['status'] != 'resolved':
            lines.append(f"卡片模块 {geometry['source']} 的准确卡面未识别：{geometry['reason']}。沿用原型可见形状与位置，补实测后再给出数值，不采用上传规格或整列槽位尺寸代替。")
            continue
        first = geometry['cards'][0]['faceRect']
        ratio = geometry['aspectRatio']['notation'] or f"{prompt_px(first['width'])}:{prompt_px(first['height'])}"
        title = '标题位于卡面图内' if geometry['titlePlacement'] == 'inside' else '标题位于卡面图外下方，独立排版'
        locations = '；'.join(f"第{c['row']}行第{c['column']}列({prompt_px(c['pageFaceRect']['x'])},{prompt_px(c['pageFaceRect']['y'])})/{prompt_px(c['faceRect']['width'])}×{prompt_px(c['faceRect']['height'])}px"
                             for c in geometry['cards'])
        gaps = lambda values: '、'.join(sorted({prompt_px(x) for x in values}, key=int)) + 'px' if values else '无相邻卡面'
        position_clause = f"各卡面左上角在页面中的坐标及尺寸：{locations}；" if include_positions else ''
        method = '原生索引与布局计算' if geometry['measurement']['method'] == 'native-index-layout-arithmetic' else '原生PNG实测，精度1px'
        lines.append(f"{geometry['style']} {geometry['module']} 卡片：本次显示{geometry['columns']}列×{geometry['rows']}行；"
                     f"首卡可见卡面约{prompt_px(first['width'])}×{prompt_px(first['height'])}px，卡面宽高比{ratio}（{method}）；"
                     f"{position_clause}水平卡面边到边间距{gaps(geometry['horizontalFaceGaps'])}，"
                     f"垂直卡面边到边间距{gaps(geometry['verticalFaceGaps'])}；{title}。"
                     "提示词中的像素数四舍五入至整数，精确值保留在几何JSON；卡面保持原比例及列内对齐留白，整列槽位和上传图片规格不作为卡面尺寸。")
    return lines
