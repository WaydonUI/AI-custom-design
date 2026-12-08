"""Resolve page canvases and optional current layout constraints, without image edits."""
import hashlib
import json
from pathlib import Path


def canvas(value, label):
    if (not isinstance(value, (list, tuple)) or len(value) != 2
            or any(not isinstance(n, int) or isinstance(n, bool) or n <= 0 for n in value)):
        raise ValueError(label + '需为两个正整数像素，如[750,1750]')
    if value[0] != 750:
        raise ValueError(label + '为750px宽设计坐标；网关像素请使用renderSize')
    return list(value)


def resolve_canvases(cfg, prototype_height):
    # New direct jobs default to 9:21 generation, while legacy manual jobs retain their size.
    mode = cfg.get('deliveryMode', 'content' if cfg.get('workflowMode') == 'reference-direct' else 'fixed')
    if mode not in ('content', 'fixed'):
        raise ValueError('deliveryMode只支持content或fixed')
    explicit_delivery = canvas(cfg['deliveryCanvas'], 'deliveryCanvas') if 'deliveryCanvas' in cfg else None
    content_height = cfg.get('contentHeight', explicit_delivery[1] if explicit_delivery and mode == 'content'
                             else prototype_height)
    if not isinstance(content_height, int) or isinstance(content_height, bool) or content_height <= 0:
        raise ValueError('contentHeight需为正整数设计像素')
    default_height = (max(1750, content_height) if cfg.get('workflowMode') == 'reference-direct'
                      else prototype_height)
    generation = canvas(cfg.get('generationCanvas', [750, default_height]), 'generationCanvas')
    delivery = explicit_delivery or ([750, content_height] if mode == 'content' else generation)
    if mode == 'content' and delivery[1] != content_height:
        raise ValueError('content模式下deliveryCanvas高度需与contentHeight一致；固定交付请使用fixed')
    if content_height > delivery[1] and mode == 'fixed':
        raise ValueError('固定交付高度小于内容高度，请核对内容排版与业主指定的尺寸')
    if content_height > generation[1]:
        raise ValueError('内容高度超出generationCanvas，请增大生成画布或按模块分段；不能压缩卡片和模块')
    return {'generationCanvas': generation, 'contentHeight': content_height,
            'deliveryCanvas': delivery, 'deliveryMode': mode,
            'reflowRequired': delivery != generation}


def layout_digest(spec):
    return hashlib.sha256(json.dumps(spec, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def page_target(cfg, key):
    """Single-state jobs edit the root. Merged jobs use explicitly keyed overrides."""
    target = dict(cfg)
    targets = cfg.get('pageLayoutTargets', {})
    saved = targets.get(key, {})
    active = (f"{cfg.get('view', 'home')}:{cfg['authState']}" if cfg.get('authState')
              else next(iter(targets)) if len(targets) == 1 else None)
    for field in ('layoutSpec', 'deliveryCanvas', 'stateBase'):
        if field in saved and (key != active or field not in cfg):
            target[field] = saved[field]
    if key == active and 'deliveryCanvas' not in cfg and 'contentHeight' in cfg and cfg.get('deliveryMode', 'content') == 'content':
        target['deliveryCanvas'] = [750, cfg['contentHeight']]
    if key and key.rsplit(':', 1)[-1] in ('loggedOut', 'loggedIn'):
        target['authState'] = key.rsplit(':', 1)[-1]
    return target


def layout_prompt(spec):
    """A single current specification overrides old template gaps, never old evidence."""
    if not isinstance(spec, dict):
        raise ValueError('layoutSpec需为当前布局规格对象')
    lines = []
    for field in ('notice', 'cardText', 'counts'):
        if field in spec and not isinstance(spec[field], dict):
            raise ValueError('layoutSpec.' + field + '需为对象')
    for field in ('gaps', 'cards'):
        if field in spec and (not isinstance(spec[field], list)
                or any(not isinstance(entry, dict) for entry in spec[field])):
            raise ValueError('layoutSpec.' + field + '需为对象列表')
    notice = spec.get('notice', {})
    if notice:
        for key in ('containers', 'visibleRows'):
            if not isinstance(notice.get(key), int) or isinstance(notice[key], bool) or notice[key] <= 0:
                raise ValueError('layoutSpec.notice需分别记录containers及visibleRows正整数')
        lines.append(f"Notice: {notice['containers']} independent container(s), "
                     f"{notice['visibleRows']} visible row(s); carousel items are not extra containers.")
    text = spec.get('cardText', {})
    if text:
        meanings = {'topGap':'from face bottom to text line-box top',
                    'bottomGap':'from line-box bottom to the next face/banner',
                    'lineHeight':'text line-box height'}
        for key, value in text.items():
            if key not in meanings or type(value) is not int or value < (1 if key == 'lineHeight' else 0):
                raise ValueError('cardText支持非负整数topGap及bottomGap和正整数lineHeight')
            lines.append(f"Outside card labels: {value}px {meanings[key]}.")
    for gap in spec.get('gaps', []):
        target = gap.get('target')
        if (not isinstance(target, int) or isinstance(target, bool) or target < 0
                or gap.get('axis', 'vertical') not in ('vertical', 'horizontal')
                or any(not isinstance(gap.get(k), str) or not gap[k] for k in ('from', 'to'))):
            raise ValueError('layoutSpec.gaps需记录非负整数target及vertical/horizontal轴')
        lines.append(f"Gap {gap['from']} -> {gap['to']}: exactly {target}px "
                     f"({gap.get('axis', 'vertical')}, visible module/plate edges, excluding floating controls).")
    for card in spec.get('cards', []):
        if any(not isinstance(card.get(k), str) or not card[k] for k in ('id', 'face')):
            raise ValueError('layoutSpec.cards需包含id及face边界名称')
        for key in ('faceSize', 'aspectRatio'):
            value = card.get(key)
            if value is not None and (not isinstance(value, list) or len(value) != 2
                    or any(not isinstance(n, (int, float)) or isinstance(n, bool)
                           or not 0 < n < float('inf') for n in value)):
                raise ValueError('layoutSpec.cards尺寸和比例需为两个有限正数')
        size, ratio = card.get('faceSize'), card.get('aspectRatio')
        details = []
        if size:
            details.append(f"display {size[0]}x{size[1]}px")
        if ratio:
            details.append(f"aspect ratio {ratio[0]}:{ratio[1]}")
        if details:
            lines.append(f"Card {card['id']} ({card['face']}): " + ', '.join(details) + '.')
    for value in spec.get('counts', {}).values():
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError('layoutSpec.counts需为非负整数')
    if spec.get('counts'):
        lines.append('Expected visible counts: ' + json.dumps(spec['counts'], ensure_ascii=False) + '.')
    return '\n'.join(lines)


def state_base(cfg, root):
    value = cfg.get('stateBase')
    if value is None:
        return None
    if (not isinstance(value, dict) or value.get('authState') not in ('loggedOut', 'loggedIn')
            or not value.get('path') or not value.get('sha256')
            or not isinstance(value.get('preserveRegions'), list) or not value['preserveRegions']
            or any(not isinstance(n, str) or not n for n in value['preserveRegions'])):
        raise ValueError('stateBase需包含path、sha256、authState及非空preserveRegions')
    if value['authState'] == cfg.get('authState'):
        raise ValueError('stateBase必须指向另一登录状态的成图')
    path = Path(root) / value['path']
    if hashlib.sha256(path.read_bytes()).hexdigest() != value['sha256']:
        raise ValueError('stateBase图片已变化，请核对另一态依据并更新版本')
    return path
