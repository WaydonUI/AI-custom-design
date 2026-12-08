"""Prepare prompts and gray semantic references when no image engine is available."""
import json
from pathlib import Path
from PIL import Image, ImageOps
from game_type_vectors import export_game_vectors, LABELS
from icon_preview import render_svg
from icon_prompt_delivery import export_prompts
from icon_scope import icon_groups, resolve_scope, states, ICON_SIZES
from bottom_icon_spec import BottomIconSpec
from mid_icon_spec import MidIconSpec
from prompt_guard import validate_delivery, write_report


def prepare_game_prompts(cfg, root, reason):
    root = Path(root).resolve()
    output = root / cfg.get('promptFallbackFolder', '图标待生成')
    if not output.resolve().is_relative_to(root): raise ValueError('提示词交付目录必须位于任务目录')
    references = output / '参考资料/语义模板'
    references.mkdir(parents=True, exist_ok=True)
    groups = icon_groups(cfg, resolve_scope(cfg)) if 'icons' in cfg else {'game': {'ids': list(LABELS)}}
    if cfg.get('requestedModules'):
        groups = {group: spec for group, spec in groups.items() if group in cfg['requestedModules']}
    if cfg.get('gameIconStyle') != 'color':
        groups = {group: spec for group, spec in groups.items() if group != 'game'}
    vectors = export_game_vectors(references / 'SVG', color='#9CA3AF') if 'game' in groups else {}
    mapping = json.loads(Path(__file__).with_name('slice-names.json').read_text(encoding='utf-8-sig'))
    bottom = BottomIconSpec(cfg.get('bottomIconSpec', 'default')) if 'bottom' in groups else None
    middle = MidIconSpec() if any(group in groups for group in ('mid', 'message', 'sidebar')) else None
    items, destinations = [], {}
    for group, spec in groups.items():
        for name in spec['ids']:
            for state in states(group):
                key = f'{group}:{name}:{state}'
                legacy = f'{group}-{name}-{state}'
                production = mapping.get(legacy) or mapping.get(f'mid-{name}-{state}')
                if group == 'game':
                    source = Path(vectors[name]); glyph = render_svg(source); filename = source.stem + '.png'
                else:
                    filename = Path(production[0]).name if production else f'{group}-{name}-{state}.png'
                    glyph = bottom.reference(Path(filename).stem) if group == 'bottom' else middle.reference(name)
                    if glyph is None:
                        reference = cfg.get('homepageIconReferences', {}).get(legacy, {})
                        if reference.get('asset') and (root / reference['asset']).is_file():
                            with Image.open(root / reference['asset']) as image: glyph = image.convert('RGBA')
                    if glyph is None: raise ValueError('缺少灰色语义模板源图：' + key + '；保留提示词任务，不能自行绘制彩色替代品')
                size = ICON_SIZES[group]
                glyph = ImageOps.contain(glyph.convert('RGBA'), size)
                gray = Image.new('RGBA', size)
                patch = Image.new('RGBA', glyph.size, '#9CA3AF')
                patch.putalpha(glyph.getchannel('A'))
                gray.alpha_composite(patch, ((size[0]-glyph.width)//2, (size[1]-glyph.height)//2))
                png = references / (group + '-' + filename); gray.save(png)
                items.append({'key': key, 'id': name, 'module': group, 'state': state,
                    'label': cfg.get('iconLabels', {}).get(name, LABELS.get(name, name)),
                    'path': png.relative_to(root).as_posix(), 'size': list(size),
                    'method': '灰色规范语义模板，非彩色成品'})
                destinations[key] = '待生成/' + filename
    if not items: raise ValueError('本次图标清单为空；不能把空交付标为成品')
    cfg.setdefault('iconStyleReferences', {})
    export_prompts(dict(cfg, gameIconStyle='color'), root, output, items, destinations)
    checked = validate_delivery(output)
    write_report(output / '提示词校验.json', checked)
    if not checked['ok']: raise ValueError('待生成提示词校验未通过：' + '；'.join(checked['errors']))
    status = {'status': 'awaiting-owner-generation', 'reason': reason,
              'colorIconsGenerated': False, 'referenceKind': 'gray-semantic-templates',
              'next': '选择第三方图片生成平台，上传批次语义模板和画风参考，复制整合版生成后回传验收。'}
    write_report(output / '生成状态.json', status)
    (output / '使用说明.md').write_text(
        '# 彩色图标待生成\n\n本次未提交彩色生图。已提供完整提示词、灰色语义模板和现有画风参考，'
        '尚未生成彩色成品。语义模板不代表彩色设计。\n\n'
        '在第三方平台选择1:1，上传对应批次模板与画风参考，粘贴整合版及负面提示词，输出PNG图片。'
        '生成后回传原图与平台名称，再切图、去背并验收。\n', encoding='utf-8')
    cfg['generationFallback'] = dict(status, root=str(output))
    return dict(status, directory=str(output))
