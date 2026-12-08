"""Check observed final-image boxes against layoutSpec; never infer boxes from targets.

Manual raster measurements must identify the image and its hash. A passed report
means those observations meet targets, not that image segmentation was automated.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from PIL import Image
from page_layout import layout_digest, layout_prompt, page_target, state_base
from reference_cards import resolve as resolve_reference_cards

VISUAL_CHECKS = ('readability', 'occlusion', 'repairEdges', 'floatingControls')


def has_note(value):
    return isinstance(value, str) and bool(value.strip())


def reviewed(entry):
    return isinstance(entry, dict) and entry.get('status') == 'passed' and has_note(entry.get('notes'))


def valid_rect(box, width, height):
    return (isinstance(box, list) and len(box) == 4
            and all(type(n) in (int, float) and math.isfinite(n) for n in box)
            and min(box[2:]) > 0 and min(box[:2]) >= 0
            and box[0]+box[2] <= width and box[1]+box[3] <= height)


def audit_image(cfg, root, observations):
    errors = []
    measurements = []
    root = Path(root)
    spec = cfg.get('layoutSpec', {})
    layout_prompt(spec)  # Validate current constraints rather than a stale prose appendix.
    if (cfg.get('referenceLayout') == 'h5' and cfg.get('workflowMode') == 'reference-direct'
            and any('referenceFaceSize' in c for c in spec.get('cards', []))):
        cards, _ = resolve_reference_cards(spec['cards'])
        spec = dict(spec, cards=cards)
    path = root / observations.get('image', '')
    if not path.is_file():
        return {'ok': False, 'errors': ['缺少最终页面图片'], 'measurements': []}
    image_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    with Image.open(path) as image:
        width, height = image.size
    if observations.get('imageSHA256') != image_hash:
        errors.append('测量记录与最终图片版本不一致')
    if (observations.get('method') not in ('manual-raster-boundaries', 'rendered-layer-bounds')
            or observations.get('coordinateSpace') != 'image-pixels'
            or not has_note(observations.get('notes'))):
        errors.append('需最终图片像素或已渲染图层边界的测量方法、坐标系及观察说明；目标坐标不能充当实测')
    if width != 750:
        errors.append('最终图片需750px宽；在最终图上重新测量')
    expected_size = cfg.get('deliveryCanvas')
    if expected_size and list((width, height)) != list(expected_size):
        errors.append('最终图片与deliveryCanvas不一致')
    if not spec or not any(spec.get(k) for k in ('gaps', 'cards', 'counts', 'notice')):
        errors.append('layoutSpec缺少本次需检查的模块、卡片或数量约束')
    tolerance = spec.get('tolerancePx', 1)
    if (not isinstance(tolerance, (int, float)) or isinstance(tolerance, bool)
            or not math.isfinite(tolerance) or tolerance < 0):
        raise ValueError('tolerancePx需为有限非负数')
    boxes = observations.get('rects', {})

    def rect(key):
        value = boxes.get(key)
        if not valid_rect(value, width, height):
            errors.append('缺少或无效的最终图片边界：'+key)
            return None
        return value

    def check(label, observed, expected):
        passed = abs(observed-expected) <= tolerance
        measurements.append({'label': label, 'observed': observed, 'target': expected,
                             'tolerancePx': tolerance, 'passed': passed})
        if not passed:
            errors.append(f'{label}实测{observed}px，目标{expected}px')

    for gap in spec.get('gaps', []):
        before, after = rect(gap['from']), rect(gap['to'])
        if before is not None and after is not None:
            axis = 1 if gap.get('axis', 'vertical') == 'vertical' else 0
            check(gap.get('id', gap['from']+'->'+gap['to']),
                  after[axis]-before[axis]-before[axis+2], gap['target'])
    text = spec.get('cardText', {})
    if text and not any(c.get('label') for c in spec.get('cards', [])):
        errors.append('已指定卡片文案间距，请关联最终图中的卡面及名称行框')
    if 'bottomGap' in text and not any(c.get('label') and c.get('next') for c in spec.get('cards', [])):
        errors.append('已指定文案下间距，请关联下一排卡面或横幅')
    for card in spec.get('cards', []):
        face = rect(card['face'])
        if face is None:
            continue
        if card.get('faceSize'):
            check(card['id']+' width', face[2], card['faceSize'][0])
            check(card['id']+' height', face[3], card['faceSize'][1])
        if card.get('aspectRatio'):
            rw, rh = card['aspectRatio']
            check(card['id']+' aspect height', face[3], face[2]*rh/rw)
        if text and card.get('label'):
            label = rect(card['label'])
            if label is not None:
                if 'topGap' in text:
                    check(card['id']+' label top', label[1]-face[1]-face[3], text['topGap'])
                if 'lineHeight' in text:
                    check(card['id']+' line height', label[3], text['lineHeight'])
                if 'bottomGap' in text and card.get('next'):
                    following = rect(card['next'])
                    if following is not None:
                        check(card['id']+' label bottom', following[1]-label[1]-label[3], text['bottomGap'])
    for key, expected in spec.get('counts', {}).items():
        observed = observations.get('counts', {}).get(key)
        if not isinstance(observed, int) or isinstance(observed, bool) or observed != expected:
            errors.append(f'{key}数量实测{observed}，目标{expected}')
    if spec.get('notice'):
        for key in ('containers', 'visibleRows'):
            observed = observations.get('notice', {}).get(key)
            if type(observed) is not int or observed != spec['notice'][key]:
                errors.append('公告'+key+'未符合当前数量要求')
    for key in VISUAL_CHECKS:
        item = observations.get('visualChecks', {}).get(key, {})
        if not reviewed(item):
            errors.append('缺少实际视觉检查与观察说明：'+key)
    # Optional two-state check compares measured unchanged regions, not planned coords.
    base = cfg.get('stateBase')
    if base:
        other = observations.get('stateComparison', {})
        base_size = (0, 0)
        try:
            base_path = state_base(cfg, root)
            if base_path.resolve() == path.resolve():
                errors.append('两态对照使用了同一个图片文件')
            with Image.open(base_path) as reference:
                base_size = reference.size
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
        if other.get('imageSHA256') != base.get('sha256'):
            errors.append('另一态对照图片版本缺失或已变化')
        for key in base.get('preserveRegions', []):
            here = rect(key)
            there = other.get('rects', {}).get(key)
            if not valid_rect(there, *base_size):
                errors.append('缺少另一态未修改区域实测：'+key)
            elif here is not None:
                for i, edge in enumerate(('x', 'y', 'width', 'height')):
                    check('state '+key+' '+edge, here[i], there[i])
        for key in ('artwork', 'icons'):
            review = other.get('visualChecks', {}).get(key, {})
            if not reviewed(review):
                errors.append('缺少两态'+key+'视觉对照')
    return {'ok': not errors, 'errors': errors, 'measurements': measurements,
            'image': str(path), 'imageSHA256': image_hash, 'size': [width, height],
            'layoutSHA256': layout_digest(spec), 'observationMethod': observations.get('method'),
            'note': '基于所提供的最终图边界实测与人工观察，非自动图像识别。'}


def require_page_reviews(cfg, root, items):
    errors = []
    for item in items:
        if item.get('module') not in ('home', 'sidebar-page'):
            continue
        key = item['key']
        filename = cfg.get('pageReviews', {}).get(key)
        if not filename or not (Path(root)/filename).is_file():
            errors.append('缺少最终页面实测记录：'+key)
            continue
        try:
            observed = json.loads((Path(root)/filename).read_text(encoding='utf-8-sig'))
            if (Path(root)/observed.get('image', '')).resolve() != (Path(root)/item['path']).resolve():
                errors.append('实测记录不是本次交付图片：'+key)
                continue
            # Multiple page variants may have different current specs; no silent reuse.
            target = page_target(cfg, key)
            report = audit_image(target, root, observed)
            errors.extend(key+'：'+e for e in report['errors'])
        except (ValueError, KeyError, TypeError, OSError) as exc:
            errors.append(key+'：'+str(exc))
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job', type=Path)
    parser.add_argument('observations', type=Path)
    parser.add_argument('--key', help='合并任务中的页面键，例如home:loggedIn')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    cfg = json.loads(args.job.read_text(encoding='utf-8-sig'))
    observations = json.loads(args.observations.read_text(encoding='utf-8-sig'))
    try:
        root = args.job.resolve().parent
        keys = [k for k, file in cfg.get('pageReviews', {}).items()
                if (root/file).resolve() == args.observations.resolve()]
        key = args.key or (keys[0] if len(keys) == 1 else None)
        if not key and cfg.get('authState'):
            key = f"{cfg.get('view', 'home')}:{cfg['authState']}"
        if not key and len(cfg.get('pageLayoutTargets', {})) == 1:
            key = next(iter(cfg['pageLayoutTargets']))
        if not key and cfg.get('pageLayoutTargets'):
            raise ValueError('多个页面规格，请用--key指定检查对象')
        known = set(cfg.get('pageLayoutTargets', {})) | set(cfg.get('pageReviews', {}))
        if args.key and known and args.key not in known:
            raise ValueError('指定的页面键不在任务单中')
        if args.key and keys and args.key not in keys:
            raise ValueError('实测记录已关联其他页面')
        registered = next((item for item in cfg.get('deliveryItems', []) if item.get('key') == key), None)
        if registered and (root/registered['path']).resolve() != (root/observations.get('image','')).resolve():
            raise ValueError('实测记录不是本次登记的交付图片')
        report = audit_image(page_target(cfg, key), root, observations)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        report = {'ok': False, 'errors': [str(exc)], 'measurements': []}
    output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding='utf-8')
    print(output)
    return 0 if report['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
