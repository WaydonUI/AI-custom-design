"""Require an image-engine source for colored icon deliverables."""
import hashlib
import json
import re
from pathlib import Path


def multicolor_png(path):
    from PIL import Image
    path = Path(path)
    if not path.is_file(): return False
    with Image.open(path) as image:
        image = image.convert('RGBA'); image.thumbnail((100, 100))
        colors = image.getcolors(image.width * image.height) or []
    visible = [(count, color[:3]) for count, color in colors if color[3] >= 220]
    if not any(max(rgb) - min(rgb) > 24 for _, rgb in visible): return False
    palette = {}
    for count, rgb in visible:
        bucket = tuple(value // 16 for value in rgb)
        palette[bucket] = palette.get(bucket, 0) + count
    minimum = max(3, sum(count for count, _ in visible) * .01)
    return sum(count >= minimum for count in palette.values()) > 1


def requires_image_engine(cfg, item, root=None):
    if Path(item['path']).suffix.lower() != '.png': return False
    group = item.get('module')
    declared = (group == 'game' and cfg.get('gameIconStyle') == 'color' or group in cfg.get('colorIconModules', []))
    reference = cfg.get('iconStyleReferences', {}).get(group, {})
    material = ' '.join(str(reference.get(key, '')) for key in ('material', 'rendering', 'analysis'))
    illustrated = bool(re.search(r'三维|3D|树脂|水晶|宝石|CG渲染', material, re.I))
    colored = root is not None and group in ('game', 'mid', 'bottom', 'message', 'sidebar') and multicolor_png(Path(root) / item['path'])
    return declared or illustrated or colored


def check_origin(item, root):
    root = Path(root).resolve()
    evidence = item.get('generationEvidence', {})
    errors = []
    source = (root / evidence.get('source', '')).resolve()
    if not source.is_relative_to(root) or not source.is_file():
        return ['彩色图标缺少任务目录内的生图引擎原图：' + item['key']]
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    if source_hash != evidence.get('sourceFingerprint'):
        errors.append('彩色图标生图原图指纹不一致：' + item['key'])
    if evidence.get('route') == 'gateway':
        receipt = (root / evidence.get('receipt', '')).resolve()
        if not receipt.is_relative_to(root) or not receipt.is_file():
            errors.append('彩色图标缺少真实网关回执：' + item['key'])
        else:
            result = json.loads(receipt.read_text(encoding='utf-8-sig')).get('result', {})
            if result.get('imageSha256') != source_hash or result.get('modelCheck', {}).get('source') != 'user-gateway':
                errors.append('彩色图标回执未绑定原图或用户网关模型检查：' + item['key'])
            if not result.get('modelCheck', {}).get('model'):
                errors.append('彩色图标回执缺少实际生图模型：' + item['key'])
    elif evidence.get('route') == 'owner-platform':
        if not all(isinstance(evidence.get(name), str) and evidence[name].strip()
                   for name in ('platform', 'sourceUtterance')):
            errors.append('第三方生图回传缺少平台及用户实际来源说明：' + item['key'])
    else:
        errors.append('彩色图标必须来自生图引擎，不能用本地绘制代替：' + item['key'])
    if evidence.get('styleReview') or evidence.get('stylePreset'):
        try:
            from icon_style import load_preset, validate_review
            preset_file = root / evidence.get('stylePreset', '')
            review_file = root / evidence.get('styleReview', '')
            if not preset_file.is_file() or not review_file.is_file(): raise ValueError('缺少锁定风格或实际成图验收记录')
            preset = load_preset(preset_file)
            review = json.loads(review_file.read_text(encoding='utf-8-sig'))
            if not validate_review(review, preset, source): raise ValueError('成图风格或颜色占比未通过验收')
        except (ValueError, KeyError, OSError, TypeError) as error:
            errors.append('图标风格验收失效：' + item['key'] + '：' + str(error))
    return errors


def check_color_file(path):
    """Stop hooks re-read evidence instead of trusting a passed boolean."""
    path = Path(path).resolve()
    root = path.parent.parent
    report_file = root / '图标生成来源.json'
    if not report_file.is_file(): return ['彩色图标缺少生图来源清单：' + path.name]
    report = json.loads(report_file.read_text(encoding='utf-8-sig'))
    item = next((row for row in report.get('items', []) if row.get('deliveryPath') == path.relative_to(root).as_posix()), None)
    if item is None: return ['彩色图标未登记生图来源：' + path.name]
    if hashlib.sha256(path.read_bytes()).hexdigest() != item.get('fingerprint'):
        return ['彩色图标已变更，原生图来源记录失效：' + path.name]
    errors = check_origin(item, report.get('taskRoot', root))
    names = {'游戏类型': '游戏类型图标', '中部导航': '中部导航图标', '底部导航': '底部导航图标', '消息图标': '消息图标', '侧边栏': '侧边栏图标'}
    prompt = root / 'AI生图提示词' / (names.get(path.parent.name, '游戏类型图标') + '提示词.md')
    if not prompt.is_file(): errors.append('彩色图标缺少配套四段提示词：' + path.name)
    else:
        from prompt_guard import validate_document
        errors.extend(validate_document(prompt)['errors'])
    return errors
