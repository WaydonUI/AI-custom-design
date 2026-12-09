"""Reference-bound icon style presets and deterministic Chinese prompt assembly."""
import base64
import hashlib
import io
import json
import re
import math
import subprocess
from pathlib import Path
from PIL import Image, ImageOps
from runtime_check import require_node

STYLE_FIELDS = ('rendering', 'material', 'lighting', 'color', 'outline', 'composition', 'background')
STYLE_LABELS = dict(zip(STYLE_FIELDS, ('渲染方式', '材质质感', '光影', '配色', '描边与轮廓', '视角与构图', '背景')))
NEGATIVE_FIXED = ('禁止水印、商标、签名、无关文字、额外物体或装饰、重复、裁切、遮挡、变形、断裂、'
                  '模糊、锯齿、过曝、网格线和棋盘格；保留主体要求的功能字形。')
CONSTRAINTS = '单个完整图标，等比居中，1:1正方形画布。'
OBJECT_LEAK = re.compile(r'球形主体|核心球体|环绕球体|彩票球|印刷数字|立体数字|spherical (?:body|shape)|lottery ball|printed numbers', re.I)


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def require_text(value, label):
    if not isinstance(value, str) or not value.strip() or value.strip() in ('待补', '待填写', 'TODO', 'TBD'):
        raise ValueError('请填写' + label)
    return value.strip()


def negative_list(value):
    if value is None: return []
    if isinstance(value, str): value = [value] if value.strip() else []
    if not isinstance(value, list): raise ValueError('negative_auto必须为文字或文字列表')
    return list(dict.fromkeys(require_text(item, 'negative_auto') for item in value))


def validate_color(color):
    if not isinstance(color, dict) or set(color) != {'description', 'proportions', 'basis', 'tolerance'}:
        raise ValueError('color须包含description、proportions、basis、tolerance；旧配色需从参考图补齐占比')
    require_text(color['description'], '配色描述')
    if color['basis'] != 'subject-visible-area': raise ValueError('颜色占比按主体可见面积计算，不能包含背景')
    rows = color['proportions']
    if not isinstance(rows, list) or not rows: raise ValueError('需填写颜色占比')
    names = []
    for row in rows:
        names.append(require_text(row.get('color'), '占比颜色'))
        value = row.get('percent')
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= 100:
            raise ValueError('颜色占比必须大于0且不超过100')
    if len(set(names)) != len(names) or abs(sum(row['percent'] for row in rows)-100) > .01:
        raise ValueError('颜色占比不得重复，合计必须为100%')
    if type(color['tolerance']) not in (int, float) or not 0 <= color['tolerance'] <= 10:
        raise ValueError('颜色占比误差须为0至10个百分点')
    return color


def style_text(key, value):
    if key != 'color': return value
    validate_color(value)
    parts = '、'.join(row['color'] + f"{row['percent']:g}%" for row in value['proportions'])
    return value['description'] + '；颜色占比（按主体可见面积计，不含背景）：' + parts + f"；允许误差±{value['tolerance']:g}个百分点。"


def prompt_style_text(key, value):
    """Render instructions only; keep analysis and QA metadata in the preset."""
    if key != 'color':
        return value.replace('真实Alpha透明PNG', '透明PNG').replace('，与原参考透明背景一致；', '；')
    validate_color(value)
    visual=[]
    for clause in re.split(r'[。；\n]', value['description']):
        clause=re.sub(r'^未选中态为AI设计建议[：:]', '', clause.strip())
        clause=re.sub(r'(?:均)?计入蓝色.*$', '', clause).strip(' ，；')
        if clause and not re.search(r'估算|统计|测量|像素|误差|指纹|回执|依据|来源|业主|参考|计入|归入|单列|记录',clause):
            visual.append(clause)
    direction='；'.join(visual)
    ratios='、'.join(row['color'] + f"{row['percent']:g}%" for row in value['proportions'])
    return (direction+'；' if direction else '') + ratios + '（主体面积，不含背景）。'


def prompt_uses_style(prompt, style):
    """Accept concise instructions and unchanged historical execution records."""
    return all(prompt_style_text(key, value) in prompt or style_text(key, value) in prompt
               for key, value in style.items())


def validate_analysis(analysis):
    style = analysis.get('style', {})
    if not isinstance(style, dict) or set(style) != set(STYLE_FIELDS):
        raise ValueError('风格块必须恰好包含7个字段：' + '、'.join(STYLE_FIELDS))
    style = {key: validate_color(style[key]) if key == 'color' else require_text(style[key], STYLE_LABELS[key]) for key in STYLE_FIELDS}
    for key, value in style.items():
        text = style_text(key, value)
        if OBJECT_LEAK.search(text): raise ValueError(STYLE_LABELS[key] + '混入参考物体特征；请先做可迁移性检查')
    audit = analysis.get('transferability', {})
    checks = audit.get('checks', [])
    if len(checks) != 7 or {row.get('field') for row in checks} != set(STYLE_FIELDS):
        raise ValueError('必须逐项提交7个风格字段的可迁移性检查')
    for row in checks:
        if row.get('passes') is not True: raise ValueError('可迁移性检查未通过：' + str(row.get('field')))
        require_text(row.get('reason'), '可迁移性检查原因')
    removed = audit.get('removed', [])
    if not isinstance(removed, list): raise ValueError('removed必须为列表')
    for row in removed:
        if row.get('field') not in (*STYLE_FIELDS, 'reference'): raise ValueError('删除项来源字段无效')
        for key in ('feature', 'negative', 'reason'): require_text(row.get(key), '删除项' + key)
        if any(row['feature'].strip().lower() in text.lower() for text in (style_text(key, value) for key, value in style.items())):
            raise ValueError('已删除的参考物体特征仍出现在风格块：' + row['feature'])
    return style, audit


def image_data(path, rect=None):
    path = Path(path)
    with Image.open(path) as opened:
        image = ImageOps.exif_transpose(opened).convert('RGBA')
        if rect:
            if len(rect) != 4: raise ValueError('参考区域rect须为x、y、宽、高')
            x, y, w, h = rect
            if min(x, y) < 0 or min(w, h) <= 0 or x+w > image.width or y+h > image.height:
                raise ValueError('风格参考区域超出图片范围')
            image = image.crop((round(x), round(y), round(x+w), round(y+h)))
        buffer = io.BytesIO(); image.save(buffer, format='PNG')
    raw = buffer.getvalue()
    return {'path': str(path.resolve()), 'rect': rect, 'hasTransparency': image.getchannel('A').getextrema()[0] < 255, 'imageSha256': hashlib.sha256(raw).hexdigest()}, 'data:image/png;base64,' + base64.b64encode(raw).decode()


class GatewayCallError(ValueError):
    def __init__(self, message, submission_state='unknown'):
        super().__init__(message); self.submission_state = submission_state


def gateway_call(action, payload):
    try:
        require_node()
    except RuntimeError as error:
        raise GatewayCallError(str(error), 'not-submitted') from None
    result = subprocess.run(['node', str(Path(__file__).with_name('bridge.mjs')), action],
        input=json.dumps(payload, ensure_ascii=False).encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        message = result.stderr.decode('utf8', 'replace').strip()
        try: detail = json.loads(message)
        except json.JSONDecodeError: detail = {}
        raise GatewayCallError(detail.get('message', message), detail.get('submissionState', 'unknown'))
    return json.loads(result.stdout)


def analyze_reference(image, legacy=None):
    legacy = dict(legacy or {})
    requirements = legacy.pop('userStyleRequirements', '')
    facts = legacy.pop('imageFacts', {})
    return gateway_call('analyze-icon-style', {'image': image, 'legacy': legacy,
        'userStyleRequirements': requirements, 'imageFacts': facts})


def create_preset(name, reference, analysis):
    style, audit = validate_analysis(analysis)
    preset = {'schemaVersion': 2, 'name': require_text(name, '预设名称'), 'reference': reference,
        'style': style, 'transferability': audit, 'locked': True, 'language': 'zh-Hans'}
    if analysis.get('userStyleRequirements'): preset['userStyleRequirements'] = analysis['userStyleRequirements']
    if analysis.get('analysisReceipt'): preset['analysisReceipt'] = analysis['analysisReceipt']
    preset['styleSha256'] = digest(style)
    preset['presetSha256'] = digest(preset)
    return preset


def validate_preset(preset, check_reference=True):
    if preset.get('schemaVersion') != 2 or preset.get('locked') is not True or preset.get('language') != 'zh-Hans':
        raise ValueError('需要已锁定的中文v2风格预设')
    validate_analysis(preset)
    if preset.get('styleSha256') != digest(preset['style']): raise ValueError('锁定风格块发生变化，请创建新版本预设')
    core = {k: v for k, v in preset.items() if k != 'presetSha256'}
    if preset.get('presetSha256') != digest(core): raise ValueError('风格预设或可迁移性记录发生变化')
    if check_reference:
        current, _ = image_data(preset['reference']['path'], preset['reference'].get('rect'))
        if current['imageSha256'] != preset['reference']['imageSha256']: raise ValueError('风格参考图片已变化，请创建新版本预设')
    return preset


def save_preset(path, preset):
    validate_preset(preset)
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as file: json.dump(preset, file, ensure_ascii=False, indent=2)


def load_preset(path):
    return validate_preset(json.loads(Path(path).read_text(encoding='utf-8-sig')))


def prepare_preset(payload, path, root=None):
    # Target is mandatory even when an existing preset is being reused.
    subject = require_text(payload.get('subject'), '目标主体；用户未提供时先询问，不得自行假设')
    path = Path(path)
    if path.is_file():
        preset = load_preset(path)
        if payload.get('reference'):
            source = (Path(root) if root else Path('.')) / payload['reference']
            reference, _ = image_data(source, payload.get('rect'))
            if reference['imageSha256'] != preset['reference']['imageSha256']: raise ValueError('参考图已更换，请创建新版本预设')
        if payload.get('userStyleRequirements', '') != preset.get('userStyleRequirements', ''):
            raise ValueError('用户风格要求已变化，请创建新版本预设')
        return preset
    source = payload.get('reference')
    if not source: raise ValueError('请提供风格参考图；图标风格抽离至少需要一张图片')
    source = (Path(root) if root else Path('.')) / source
    reference, image = image_data(source, payload.get('rect'))
    legacy = {key: payload[key] for key in ('material', 'rendering', 'negative', 'analysis') if payload.get(key)}
    analysis = payload.get('analysisSupplement') or analyze_reference(image, dict(legacy, userStyleRequirements=payload.get('userStyleRequirements', ''), imageFacts={'hasTransparency': reference['hasTransparency']}))
    if payload.get('userStyleRequirements'): analysis['userStyleRequirements'] = payload['userStyleRequirements']
    preset = create_preset(payload.get('presetName', '图标风格 v1'), reference, analysis)
    save_preset(path, preset)
    return preset


def compose_prompt(payload, preset, *, batch_constraints=None):
    validate_preset(preset)
    subject = require_text(payload.get('subject'), '目标主体；用户未提供时先询问，不得自行假设')
    if 'negative_fixed' in payload: raise ValueError('negative_fixed由脚本写死，模型不能覆盖')
    for key in STYLE_FIELDS:
        if key in payload and payload[key] != preset['style'][key]:
            raise ValueError('单枚输入不能修改锁定风格字段：' + key)
    if 'style' in payload and payload['style'] != preset['style']: raise ValueError('单枚输入不能修改锁定风格块')
    negatives = [row['negative'] for row in preset['transferability']['removed']]
    negatives += negative_list(payload.get('negative_auto')) + negative_list(payload.get('negative'))
    style = preset['style']
    material = '\n'.join(STYLE_LABELS[key] + '：' + prompt_style_text(key, style[key]) for key in ('material', 'color', 'outline'))
    rendering = '\n'.join(STYLE_LABELS[key] + '：' + prompt_style_text(key, style[key]) for key in ('rendering', 'lighting', 'composition', 'background'))
    negative = NEGATIVE_FIXED + ('\n' + '；'.join(dict.fromkeys(negatives)) + '。' if negatives else '')
    constraints = batch_constraints or CONSTRAINTS
    positive = '主体：' + subject + '\n\n' + '\n'.join(STYLE_LABELS[key] + '：' + prompt_style_text(key, style[key]) for key in STYLE_FIELDS) + '\n\n输出：' + constraints
    # The delivered four-section document contains the negative block only once.
    # Single-input image APIs join it at submission time, not in the document.
    sections = (('材质提示词', material), ('渲染风格提示词', rendering), ('整合版', positive), ('负面提示词', negative))
    return '\n\n'.join('**' + title + '：**  \n' + body for title, body in sections)


def submission_prompt(document):
    """Join one batch's positive and negative sections once for a single-input API."""
    headings = ('**整合版：**', '**负面提示词：**')
    if any(document.count(heading) != 1 for heading in headings):
        raise ValueError('每次提交需要一批完整提示词，不能合并多个批次')
    _, _, content = document.partition(headings[0])
    positive, _, negative = content.partition(headings[1])
    positive, negative = positive.strip(), negative.strip()
    if not positive or not negative:
        raise ValueError('整合版与负面提示词正文不能为空')
    # Read older saved documents without duplicating their inline negative block.
    legacy_suffix = '\n\n负面要求：' + negative
    if positive.endswith(legacy_suffix):
        positive = positive[:-len(legacy_suffix)].rstrip()
    return positive + '\n\n负面要求：' + negative


def ensure_module_preset(cfg, module, root, subject):
    ref = cfg.get('iconStyleReferences', {}).get(module, {})
    existing = ref.get('stylePreset')
    if existing:
        preset = load_preset(Path(root) / existing) if isinstance(existing, str) else validate_preset(existing)
        if isinstance(ref.get('style'), dict) and ref['style'] != preset['style']: raise ValueError('同组风格已锁定，不能改动style')
        return preset
    image_path = ref.get('image') or cfg.get('finished') or cfg.get('reference')
    if not image_path: raise ValueError('缺少' + module + '的真实风格参考图，先补充图片')
    reference, image = image_data(Path(root) / image_path, ref.get('rect'))
    path = Path(root) / '风格预设' / (module + '-' + reference['imageSha256'][:12] + '.json')
    if path.is_file(): preset = load_preset(path)
    else:
        supplement = ref.get('analysisSupplement')
        if not supplement and ref.get('style') and ref.get('transferability'):
            supplement = {'style': ref['style'], 'transferability': ref['transferability']}
        if not supplement and cfg.get('generationMethod', {}).get('mode') in ('owner-platform', 'prompt-only'):
            raise ValueError('沿用第三方路线：请模型读取参考图，补齐7个风格字段及颜色占比，填入analysisSupplement；不调用网关分析')
        analysis = supplement or analyze_reference(image, {key: ref[key] for key in ('material', 'rendering', 'analysis', 'negative') if ref.get(key)})
        preset = create_preset(ref.get('presetName', module + '风格 v1'), reference, analysis)
        save_preset(path, preset)
    # Store a path rather than rewriting the seven fields per icon.
    cfg.setdefault('iconStyleReferences', {}).setdefault(module, {})['stylePreset'] = path.relative_to(root).as_posix()
    return preset


def validate_review(review, preset, output):
    validate_preset(preset)
    if review.get('styleSha256') != preset['styleSha256']: raise ValueError('验收未绑定锁定风格')
    if review.get('imageSha256') != hashlib.sha256(Path(output).read_bytes()).hexdigest(): raise ValueError('验收图片指纹不符')
    checks = review.get('checks', {})
    expected = (*STYLE_FIELDS, 'subject', 'reference_features_absent', 'fixed_constraints')
    if set(checks) != set(expected): raise ValueError('须检查7个风格字段、主体、参考形状及固定约束')
    for key, row in checks.items():
        if type(row.get('passes')) is not bool: raise ValueError('验收结果必须为布尔值')
        require_text(row.get('observation'), '实际图片观察：' + key)
    color = preset['style']['color']
    measured = checks['color'].get('measuredProportions')
    if not isinstance(measured, list) or {row.get('color') for row in measured} != {row['color'] for row in color['proportions']}:
        raise ValueError('颜色验收缺少主体各颜色的实际面积占比估计')
    for row in measured:
        value = row.get('percent')
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 100: raise ValueError('成图颜色占比无效')
    if len(measured) != len(color['proportions']) or abs(sum(row['percent'] for row in measured)-100) > .01:
        raise ValueError('成图颜色占比须无重复且合计100%')
    estimates = {row['color']: row['percent'] for row in measured}
    ratios_pass = all(abs(estimates[row['color']]-row['percent']) <= color['tolerance'] for row in color['proportions'])
    if '透明' in preset['style']['background']:
        with Image.open(output) as image:
            transparent = 'A' in image.getbands() and image.getchannel('A').getextrema()[0] < 255
        checks['background']['pixelAlpha'] = transparent
        if not transparent: ratios_pass = False
    from color_coverage import blue_coverage
    blue_target = next((row['percent'] for row in color['proportions'] if '蓝' in row['color']), None)
    if blue_target is not None:
        coverage = blue_coverage(output)
        checks['color']['pixelCoverage'] = coverage
        if coverage.get('supported') and abs(round(coverage['bluePercent']) - blue_target) > color['tolerance']:
            ratios_pass = False
    return ratios_pass and all(row['passes'] for row in checks.values())


def retry_payload(payload, preset, review, attempt):
    if not 0 <= attempt < 2: raise ValueError('已经达到最多2次重试；不交付未通过结果')
    proposed = review.get('retry', {})
    if set(proposed) != {'subject', 'negative_auto'}: raise ValueError('重试仅可修正subject和negative_auto')
    additions = negative_list(proposed['negative_auto'])
    coverage = review.get('checks', {}).get('color', {}).get('pixelCoverage', {})
    color = preset['style']['color']
    blue_target = next((row['percent'] for row in color['proportions'] if '蓝' in row['color']), None)
    if blue_target is not None and coverage.get('supported') and abs(round(coverage['bluePercent']) - blue_target) > color['tolerance']:
        if coverage['bluePercent'] > blue_target:
            additions.append('不让蓝色铺满主体的大面、内部或整片顶面；蓝色仅保留少量细线或小嵌件，缩小蓝色区域至锁定占比；保留主体结构，不增加额外装饰。')
        else:
            additions.append('不省略锁定要求的蓝色区域；在主体的已有局部面保留适量蓝色，不把这些区域全部改成白色或银色，不新增物体或装饰。')
    updated = dict(payload, subject=require_text(proposed.get('subject') or payload.get('subject'), '重试主体'),
        negative_auto=negative_list(payload.get('negative_auto')) + additions)
    compose_prompt(updated, preset)
    return updated
