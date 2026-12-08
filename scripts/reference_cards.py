"""Fit visible H5 reference faces to the game and platform artwork specifications."""
import argparse
from collections import Counter
from fractions import Fraction
import json
from math import dist, isfinite, log
from pathlib import Path

from card_geometry import CACHE, prompt_px


def catalog():
    directory = Path(__file__).parent
    demo = json.loads((directory / 'demo-gateway-layout.json').read_text(encoding='utf-8-sig'))
    generic = {c['id']: c for c in demo['specification']['gameCards']['generic']}
    games = json.loads((CACHE / 'game-style-source.json').read_text(encoding='utf-8-sig'))
    platforms = json.loads((CACHE / 'platform-source.json').read_text(encoding='utf-8-sig'))
    sources = {'G1':'A3', 'G2':'A1', 'G3':'A4', 'G4':'A5', 'G5':'A6', 'G6':'A7'}
    game_cards = {key:(games[key]['name'], generic[source]['width'], generic[source]['height'])
                  for key, source in sources.items()}
    names = {m['key']:m['name'].split(' ', 1)[1] for m in platforms['modules']}
    platform_cards = {c['key']:(names[c['key']], c['width'], c['height']) for c in platforms['cards']}
    return {'games':game_cards, 'platforms':platform_cards}


def positive(value):
    return type(value) in (int, float) and isfinite(value) and value > 0


def pair(value, name):
    if not isinstance(value, list) or len(value) != 2 or not all(positive(n) for n in value):
        raise ValueError(f'{name} 需为卡面的正数宽高 [w,h]')
    return value


def fit(card, standards):
    kind = card.get('kind')
    if kind not in standards:
        raise ValueError('参考卡片 kind 需为 games 或 platforms')
    w, h = pair(card['referenceFaceSize'], 'referenceFaceSize')
    page_width = card.get('referencePageWidth', 750)
    if not positive(page_width):
        raise ValueError('referencePageWidth 需为参考页面内容的实测宽度')
    w, h = w * 750 / page_width, h * 750 / page_width
    display_width = card.get('displayWidth', w)
    if not positive(display_width):
        raise ValueError('displayWidth 需为750px页面中可见卡面的正数宽度')

    options = standards[kind]
    style = card.get('style')
    if style and style not in options:
        raise ValueError(f'{kind} 没有款式 {style}')
    candidates = [style] if style else list(options)
    # Shape and image direction can distinguish designs with identical dimensions.
    shape = card.get('shape')
    if shape in ('circle', 'rectangle', 'rounded-rectangle'):
        candidates = [k for k in candidates if (k in ('G5', 'T4')) == (shape == 'circle')]
    side = card.get('imageSide')
    if kind == 'platforms' and side in ('left', 'right'):
        candidates = [k for k in candidates if k == {'left':'T2', 'right':'T3'}[side]]
    if not candidates:
        raise ValueError(f"{card['id']} 的款式、卡形与图文方向冲突，请核对读图记录")

    def score(key):
        _, sw, sh = options[key]
        return abs(log((w / h) / (sw / sh))), dist((w, h), (sw, sh))

    best = min(candidates, key=score)
    _, sw, sh = options[best]
    keys = [k for k in candidates if options[k][1:] == (sw, sh)]
    if keys == ['G1', 'G3'] and card.get('titlePlacement') in ('inside', 'outside-below'):
        keys = ['G1' if card['titlePlacement'] == 'inside' else 'G3']
    if 'ownerAssetSize' in card:
        sw, sh = pair(card['ownerAssetSize'], 'ownerAssetSize')
        if any(type(n) is not int for n in (sw, sh)):
            raise ValueError('ownerAssetSize 需为整数像素')
    ratio = Fraction(sw, sh)
    size = [max(1, int(prompt_px(n))) for n in (display_width, display_width * sh / sw)]
    return dict(card, matchedStyles=keys, assetSize=[sw, sh], faceSize=size,
                aspectRatio=[ratio.numerator, ratio.denominator])


def ratio_words(width, height):
    """Ratio wording an image model can follow: a simple ratio plus a shape description."""
    value = width / height
    simple = min(((n, d) for d in range(1, 6) for n in range(1, 31)),
                 key=lambda nd: (abs(nd[0] / nd[1] / value - 1), nd[1]))
    ratio = f'{simple[0]}:{simple[1]}' if abs(simple[0] / simple[1] / value - 1) <= 0.03 else f'{value:.2f}:1'
    prefix = '' if Fraction(width, height) == Fraction(*simple) else '约 '
    if 0.95 <= value <= 1.05:
        shape = '正方形卡'
    elif value > 1:
        shape = f'横版卡，宽约为高的 {value:.1f} 倍' if value >= 1.3 else '略宽的横版卡'
    else:
        shape = f'竖版卡，高约为宽的 {1 / value:.1f} 倍' if value <= 1 / 1.3 else '略高的竖版卡'
    return f'{prefix}{ratio}（{shape}）'


def prompt_line(card, standards):
    kind = card['kind']
    group = '游戏卡' if kind == 'games' else '平台卡'
    keys = card['matchedStyles']
    style = standards[kind][keys[0]][0] if len(keys) == 1 else '沿用参考图构图'
    sw, sh = card['assetSize']
    size = f'{sw}×{sh}'
    display = '×'.join(map(str, card['faceSize']))
    share = round(card['faceSize'][0] / 750 * 100)
    source = '业主指定' if 'ownerAssetSize' in card else '规范'
    layout = '保留参考布局的行列、间距及图文位置。'
    if card.get('rows') and card.get('columns'):
        layout = f"按{card['columns']}列×{card['rows']}行排版，保留卡面间距及图文位置。"
    title = {'inside':'标题在图内。', 'outside-below':'标题在卡面下方独立排版。'}
    return (f"{card['id']}（{group}，{style}）：卡面比例 {ratio_words(sw, sh)}，"
            f"每张卡宽约占页面宽度 {share}%（750px基准约 {display}px）；"
            f"同组卡片同尺寸、同比例，不沿用原布局卡形，不随内容变形。{layout}"
            + title.get(card.get('titlePlacement'), '') + f"{source}卡面素材 {size}px。")


def resolve(cards):
    standards = catalog()
    fitted, lines = [], []
    for card in cards:
        if 'referenceFaceSize' in card:
            card = fit(card, standards)
            lines.append(prompt_line(card, standards))
        fitted.append(card)
    return fitted, lines


def native_references(cards, modules, geometry):
    """Use each native module only where a measured owner face is unavailable."""
    totals = Counter(m['module'] for m in modules)
    counts = Counter()
    if not modules:
        return list(cards), []
    cards = [c for c in cards if c.get('referenceSource') != 'native-prototype']
    inputs = list(cards)
    missing = []
    for module, g in zip(modules, geometry):
        kind = module['module']
        counts[kind] += 1
        module_id = module.get('id') or f'{kind}-{counts[kind]}'
        bound = [c for c in cards if c.get('moduleId', c.get('id')) == module_id
                 and c.get('kind') == kind]
        if not bound and totals[kind] == 1:
            bound = [c for c in cards if c.get('kind') == kind and not c.get('moduleId')]
        if any('referenceFaceSize' in c or c.get('faceSize') or c.get('aspectRatio') for c in bound):
            continue
        if g['status'] != 'resolved':
            missing.append(g)
            continue
        r = g['cards'][0]['faceRect']
        inputs.append(dict(id=module_id, face=module_id + '-face', kind=kind, moduleId=module_id,
                           referenceSource='native-prototype', referenceFaceSize=[r['width'], r['height']],
                           style=g['style'], rows=g['rows'], columns=g['columns'], titlePlacement=g['titlePlacement']))
    return inputs, missing


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='输出业主H5布局的游戏与平台卡规范提示词')
    parser.add_argument('job', type=Path)
    args = parser.parse_args()
    job = json.loads(args.job.read_text(encoding='utf-8-sig'))
    if job.get('referenceLayout') == 'h5':
        _, lines = resolve(job.get('layoutSpec', {}).get('cards', []))
        print('\n'.join(lines))
