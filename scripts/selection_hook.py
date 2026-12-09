"""Skill-local preflight for direct reference adaptation or optional manual selection.

No network calls or state writes. CLI exits 2 when continuation is blocked.
"""
import argparse
import hashlib
import json
import re
import uuid
from pathlib import Path

TARGET = 'h5-client'
FIELDS = (
    ('customizationLevel', '定制等级', {'normal', 'advanced', 'comprehensive'}),
    ('banner', 'Banner样式', {'B1', 'B2', 'B3', 'B4', '参考图'}),
    ('game', '游戏卡片样式', {*('G'+str(i) for i in range(1, 7)), '不使用', '参考图'}),
    ('platform', '平台卡片样式', {*('T'+str(i) for i in range(1, 7)), '不使用', '参考图'}),
)


def is_direct_design(cfg):
    return cfg.get('workflowMode') == 'reference-direct'


def prompt_starters(cfg):
    layout = cfg.get('referenceLayout', 'none')
    if layout not in ('h5', 'non-h5', 'unclear', 'none'):
        raise ValueError('referenceLayout需为h5、non-h5、unclear或none')
    return ('custom',) if layout == 'h5' else ('A', 'B', 'C', 'D')


SETTINGS = Path(__file__).resolve().parents[1] / 'team-settings.json'
GENERATION_QUESTION = '你希望怎样生成？'


def new_generation_question():
    """A new generation scope requires a fresh question, never an inherited answer."""
    return {'id': uuid.uuid4().hex, 'text': GENERATION_QUESTION, 'presented': False}


def require_generation_choice(cfg, *, assistant_only=False):
    """Require a real reply to this scope's displayed question before execution."""
    question = cfg.get('generationQuestion', {})
    method = cfg.get('generationMethod', {})
    if (not isinstance(question, dict) or question.get('presented') is not True
            or question.get('text') != GENERATION_QUESTION
            or not isinstance(question.get('id'), str) or not question['id'].strip()):
        raise ValueError('必须先在对话中强制提问“你希望怎样生成？”并展示三个选项，再等待业主回复')
    if (not isinstance(method, dict) or method.get('source') == 'team-default'
            or method.get('questionId') != question['id']
            or not isinstance(method.get('sourceUtterance'), str) or not method['sourceUtterance'].strip()
            or method.get('mode') not in ('assistant', 'owner-platform', 'prompt-only')):
        raise ValueError('请记录本轮生成方式提问后的真实回复；团队默认、历史路线和原始“生成”请求不能代替回答')
    if assistant_only and method['mode'] != 'assistant':
        raise ValueError('只有本轮选择由AI生成才提交生图；其他选项按所选路线交付')
    return method


def team_settings(root=None):
    """Team-wide defaults; a task folder copy overrides the skill copy."""
    for path in ((Path(root) / 'team-settings.json') if root else None, SETTINGS):
        if path and path.is_file():
            data = json.loads(path.read_text(encoding='utf-8-sig'))
            return data if isinstance(data, dict) else {}
    return {}


def require_direct_generation(cfg, root):
    """Generate only after the layout prompts are presented and a method is chosen."""
    expected = prompt_starters(cfg)
    variants = cfg.get('promptVariants', {})
    if not isinstance(variants, dict) or set(variants) != set(expected):
        raise ValueError('请先完成并展示'+('H5参考布局提示词' if expected == ('custom',) else 'A–D四套默认原型提示词'))
    for starter, filename in variants.items():
        if not isinstance(filename, str) or not filename.strip():
            raise ValueError(starter+'提示词需指向实际文件')
        path = Path(root) / filename
        if not path.is_file() or not path.read_text(encoding='utf-8-sig').strip():
            raise ValueError(starter+'提示词文件不存在或为空')
    if cfg.get('promptsPresented') is not True:
        raise ValueError('先向业主展示已生成提示词，再询问生成方式')
    require_generation_choice(cfg, assistant_only=True)
    if cfg.get('promptVariant') not in expected:
        raise ValueError('当前生图需指定对应的promptVariant，逐套生成，不拼成四方案对照图')


def check_direct_design(cfg, stage):
    """Owner input authorizes adaptation; AI choices are not owner confirmations."""
    errors = []
    if cfg.get('designTarget') != TARGET:
        errors.append('输出目标需为H5客户端设计图，请填写 designTarget=h5-client')
    source = cfg.get('designInput', {})
    if not isinstance(source, dict):
        source = {}
        errors.append('designInput需为业主参考图或配色输入对象')
    references = source.get('references', [])
    palette = source.get('palette', {})
    description = source.get('paletteDescription', '')
    if not isinstance(references, list) or any(not isinstance(p, str) or not p.strip() for p in references):
        errors.append('designInput.references需为参考图路径列表')
    if not isinstance(palette, dict) or any(not isinstance(v, str) or not re.fullmatch(r'#[0-9A-Fa-f]{6}', v) for v in palette.values()):
        errors.append('designInput.palette需为六位HEX色值对象')
    if not isinstance(description, str):
        errors.append('designInput.paletteDescription需为配色描述文字')
    if not references and not palette and not (isinstance(description, str) and description.strip()):
        errors.append('请业主提供参考图或配色，任意一种即可')
    utterance = source.get('sourceUtterance')
    if not isinstance(utterance, str) or not utterance.strip():
        errors.append('请记录业主提供参考图或配色时的实际请求，不能虚构确认')
    try:
        starters = prompt_starters(cfg)
    except ValueError as exc:
        errors.append(str(exc))
        starters = ()
    return {'ok': not errors or stage == 'extract', 'selectionReady': not errors,
            'stage': stage, 'nextStage': 'continue' if not errors else 'design-input',
            'errors': errors, 'selection': selection_snapshot(cfg), 'workflowMode': 'reference-direct',
            'promptStarters': list(starters)}


def selection_snapshot(cfg):
    selection = cfg.get('selection')
    selection = selection if isinstance(selection, dict) else {}
    return {'designTarget': cfg.get('designTarget'),
            'customizationLevel': cfg.get('customizationLevel'),
            **{key: selection.get(key) for key in ('banner', 'game', 'platform')}}


def selection_fingerprint(snapshot):
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True, ensure_ascii=False)
                          .encode('utf-8')).hexdigest()


def starter_snapshot(cfg):
    selection = cfg.get('selection')
    selection = selection if isinstance(selection, dict) else {}
    starter = selection.get('starter')
    layout = cfg.get('referenceLayout', 'unclear')
    if layout not in ('h5', 'non-h5', 'unclear', 'none'):
        raise ValueError('referenceLayout需为h5、non-h5、unclear或none')
    if starter not in ('A', 'B', 'C', 'D', 'custom'):
        raise ValueError('请先展示并选择A–D起始原型；明确H5布局可选择custom')
    if starter == 'custom' and layout != 'h5':
        raise ValueError('参考图没有明确H5布局，请展示并选择A–D起始原型，不能直接使用自定义布局')
    return {'designTarget': cfg.get('designTarget'), 'referenceLayout': layout, 'starter': starter}


def confirmed(cfg, field, snapshot):
    record = cfg.get('confirmations', {}).get(field, {})
    return (record.get('status') == 'confirmed'
            and isinstance(record.get('utterance'), str) and bool(record['utterance'].strip())
            and record.get('fingerprint') == selection_fingerprint(snapshot))


def check_selection(cfg, stage='continue', require_confirmed=True):
    if is_direct_design(cfg):
        return check_direct_design(cfg, stage)
    snapshot = selection_snapshot(cfg)
    errors = []
    if snapshot['designTarget'] != TARGET:
        errors.append('输出目标需为H5客户端设计图，请填写 designTarget=h5-client；参考图不能改变交付目标')
    for key, label, choices in FIELDS:
        value = snapshot[key]
        if value is None or value == '':
            errors.append('待确认：'+label)
        elif not isinstance(value, str) or value not in choices:
            errors.append('无效选择：'+label)
    if (any(snapshot[key] == '参考图' for key in ('banner', 'game', 'platform'))
            and cfg.get('referenceLayout') != 'h5'):
        errors.append('仅明确H5自定义布局可确认沿用参考图样式；其他参考图请选标准Banner和卡片样式')
    if not errors and require_confirmed:
        if not confirmed(cfg, 'initialSelection', snapshot):
            errors.append('定制等级、Banner和卡片尚未确认或已修改，请集中展示当前选择并记录业主实际回复')
    selection_ready = not errors
    if require_confirmed and selection_ready:
        selection = cfg.get('selection', {})
        starter = selection.get('starter')
        if starter or stage in ('continue', 'page'):
            try:
                current_starter = starter_snapshot(cfg)
                if not confirmed(cfg, 'starterSelection', current_starter):
                    errors.append('起始原型尚未由业主选择或已修改，请记录starterSelection确认；不能默认A或custom')
            except ValueError as exc:
                errors.append(str(exc))
        if starter != 'custom' and any(snapshot[key] == '参考图' for key in ('banner', 'game', 'platform')):
            errors.append('A–D原型需要B1–B4、G1–G6、T1–T6或卡片不使用；仅明确H5自定义布局可确认沿用参考图样式')
    # Read-only extraction remains possible; it never authorizes continuation.
    allowed = not errors or stage == 'extract'
    return {'ok': allowed, 'selectionReady': selection_ready, 'stage': stage,
            'nextStage': 'continue' if not errors else ('starter-selection' if selection_ready else 'initial-selection'),
            'errors': errors, 'selection': snapshot}


def require_selection(cfg, stage='continue', native=False):
    result = check_selection(cfg, stage)
    if not result['ok']:
        raise ValueError('H5定制流程钩子：'+'；'.join(result['errors']))
    if native and is_direct_design(cfg):
        snapshot = result['selection']
        for key, label, choices in FIELDS[1:]:
            if not isinstance(snapshot[key], str) or snapshot[key] not in choices - {'参考图'}:
                raise ValueError('固定模块拼接前由AI填写可用的'+label+'编号；无需业主选型确认。自定义样式请另行绘制原型')
    if native and any(result['selection'][key] == '参考图' for key in ('banner', 'game', 'platform')):
        raise ValueError('参考图自定义样式需要另行绘制H5原型，不能用于固定模块拼接')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--stage', choices=['extract', 'continue', 'prototype', 'page'], default='continue')
    args = parser.parse_args()
    cfg = json.loads(args.manifest.read_text(encoding='utf-8-sig'))
    result = check_selection(cfg, args.stage)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
