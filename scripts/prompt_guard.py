"""Inspect delivered icon prompts and their real files without any gateway calls."""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path
from urllib.parse import unquote

HEADINGS = ('材质提示词', '渲染风格提示词', '整合版', '负面提示词')
HEADING = re.compile(r'^[ \t]*\*\*(材质提示词|渲染风格提示词|整合版|负面提示词)[ \t]*[：:]\*\*[ \t]*(.*)$', re.M)
LINK = re.compile(r'\]\((<[^>]+>|[^)\n]+)\)')
MODULES = {'message': '消息图标', 'mid': '中部导航图标', 'bottom': '底部导航图标',
           'game': '游戏类型图标', 'sidebar': '侧边栏图标'}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def local_link(target, parent):
    target = unquote(target.strip().strip('<>')).split('#')[0]
    if re.match(r'^[a-z][a-z0-9+.-]*://', target, re.I): return None
    target = re.sub(r':\d+(?::\d+)?$', '', target)
    return (Path(parent) / target).resolve() if target else None


def is_icon_prompt(path):
    path = Path(path)
    if not path.is_file() or path.suffix.lower() != '.md' or path.name in ('README.md', 'SKILL.md'): return False
    if path.stat().st_size > 2 * 1024 * 1024: return False
    text = path.read_text(encoding='utf-8-sig')
    title = next((line for line in text.splitlines() if line.startswith('# ')), '')
    if any(word in title for word in ('排查', '检查', '优化建议', '教程', '流程')): return False
    return ('图标' in title and ('提示词' in title or '完整批次' in title)
            or '图标' in title and 'icon_dtfl_' in text and ('网格' in text or 'SVG' in text))


def is_vector_instructions(path):
    path = Path(path)
    return path.parent.name == '制作说明' and path.name == '游戏类型SVG制作说明.md'


def validate_document(path):
    path = Path(path).resolve()
    result = {'ok': False, 'path': str(path), 'errors': [], 'files': {}, 'groups': 0}
    errors = result['errors']
    if not path.is_file(): errors.append('提示词文件不存在'); return result
    if path.stat().st_size > 2 * 1024 * 1024: errors.append('提示词文件超过2MB'); return result
    text = path.read_text(encoding='utf-8-sig')
    result['files'][str(path)] = digest(path)
    matches = list(HEADING.finditer(text))
    if not matches: errors.append('缺少四段提示词：' + '、'.join(HEADINGS))
    elif len(matches) % 4: errors.append('每批及矢量制作说明必须包含完整四段提示词')
    for index, match in enumerate(matches):
        if match.group(1) != HEADINGS[index % 4]: errors.append('标题顺序错误，应为' + HEADINGS[index % 4])
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = (match.group(2) + '\n' + text[match.end():end]).strip()
        body = re.split(r'^\s*(?:##\s|实际制作记录[：:]|\|)', body, maxsplit=1, flags=re.M)[0].strip('`\n\\ ').strip()
        if not body or re.fullmatch(r'待补|待填写|占位|TODO|TBD|\.\.\.|…', body, re.I):
            errors.append(match.group(1) + '正文为空或仍为占位文字')
        if not is_vector_instructions(path) and re.search(r'svg|viewbox|可编辑(?:的)?矢量路径', body, re.I):
            errors.append(match.group(1) + '含SVG或可编辑路径要求；图片平台提示词仅输出PNG，矢量要求移到本地制作说明')
        if not is_vector_instructions(path) and re.search(r'styleSha256|presetSha256|sourceFingerprint|modelCheck|negative_auto|允许误差\s*±|像素检查|网关回执|文件指纹', body):
            errors.append(match.group(1) + '含内部分析或验收内容；移到工作记录，提示词只保留生图指令')
        if match.group(1) == '负面提示词' and index:
            combined = matches[index - 1].group(2) + '\n' + text[matches[index - 1].end():match.start()]
            normalized_negative = re.sub(r'\s+', '', body)
            if (re.search(r'^[ \t]*(?:负面要求|负面提示词)[：:]', combined, re.M)
                    or len(normalized_negative) >= 8 and normalized_negative in re.sub(r'\s+', '', combined)):
                errors.append('负面内容重复：只保留独立负面提示词段，整合版仅写正向内容')
            if re.search(r'VS|V\s*与\s*S', combined) and re.search(r'(?:不出现|不要|禁止|无)\s*(?:任何)?(?:文字|字母)', body):
                errors.append('VS语义与禁止全部文字/字母冲突')
            if '777' in combined and re.search(r'(?:不出现|不要|禁止|无)\s*(?:任何)?数字', body):
                errors.append('777语义与禁止全部数字冲突')
    result['groups'] = len(matches) // 4
    for target in LINK.findall(text):
        linked = local_link(target, path.parent)
        if linked is None: continue
        if not linked.is_file(): errors.append('模板、参考或文件链接不存在：' + str(linked))
        else: result['files'][str(linked)] = digest(linked)
    if re.search(r'(?:三个|3个)\s*(?:斜体\s*)?777', text): errors.append('“三个777”含义不清，应明确为三个数字7，合计777')
    result['ok'] = not errors
    return result


def validate_delivery(output):
    output = Path(output).resolve()
    documents = sorted((output / 'AI生图提示词').glob('*图标*.md'))
    report = {'ok': True, 'errors': [], 'documents': [], 'vectorInstructions': [], 'files': {}}
    for document in documents:
        check = validate_document(document)
        report['documents'].append(check)
        report['errors'].extend(document.name + '：' + error for error in check['errors'])
        report['files'].update(check['files'])
    folders = ('消息图标', '中部导航', '底部导航', '游戏类型', '侧边栏')
    icon_files = [file for folder in folders for file in (output / folder).rglob('*') if file.is_file()]
    vector_doc = output / '制作说明/游戏类型SVG制作说明.md'
    vector_files = list((output / '游戏类型').glob('*.svg'))
    if vector_doc.is_file():
        check = validate_document(vector_doc)
        report['vectorInstructions'].append(check)
        report['errors'].extend(vector_doc.name + '：' + error for error in check['errors'])
        report['files'].update(check['files'])
    elif vector_files:
        report['errors'].append('游戏矢量交付缺少独立的本地SVG制作说明')
    vector_only = bool(icon_files) and all(file.parent == output / '游戏类型' and file.suffix.lower() == '.svg' for file in icon_files)
    if icon_files and not documents and not (vector_only and vector_doc.is_file()):
        report['errors'].append('已有图标交付，但缺少图标提示词文件')
    plan_file = output / '模板图/图标/批次清单.json'
    if plan_file.is_file():
        report['files'][str(plan_file)] = digest(plan_file)
        for batch in json.loads(plan_file.read_text(encoding='utf-8-sig')):
            count, rows = batch.get('数量'), batch.get('清单', [])
            if not isinstance(count, int) or count <= 0 or count != len(rows):
                report['errors'].append('批次数量与清单不一致'); continue
            cols = math.ceil(math.sqrt(count))
            positions = [f'第{i // cols + 1}行第{i % cols + 1}列' for i in range(count)]
            if [row.get('位置') for row in rows] != positions: report['errors'].append('批次位置与网格不一致')
            document = output / 'AI生图提示词' / (MODULES.get(batch.get('模块'), '') + '提示词.md')
            if not document.is_file(): report['errors'].append('批次缺少对应模块提示词')
            else:
                text = document.read_text(encoding='utf-8-sig')
                for row in rows:
                    if row.get('功能') not in text or row.get('位置') not in text:
                        report['errors'].append('提示词漏列功能或位置：' + row.get('功能', ''))
                    if not row.get('交付路径'):
                        report['errors'].append('批次清单缺少切图命名映射：' + row.get('功能', ''))
            if batch.get('风格预设'):
                try:
                    from icon_style import load_preset, prompt_uses_style
                    preset_file = output / batch['风格预设']
                    preset = load_preset(preset_file)
                    if batch.get('风格指纹') != preset['styleSha256']: raise ValueError('批次风格指纹不符')
                    if not document.is_file() or not prompt_uses_style(text, preset['style']):
                        raise ValueError('提示词未完整复用锁定风格块与颜色占比')
                    report['files'][str(preset_file.resolve())] = digest(preset_file)
                except (ValueError, OSError, KeyError, TypeError) as error:
                    report['errors'].append('锁定风格校验失败：' + str(error))
            for name in [batch.get('模板原图'), *batch.get('页面图标参考', [])]:
                if not name or not (output / name).is_file(): report['errors'].append('批次模板或参考图不存在：' + str(name))
                else: report['files'][str((output / name).resolve())] = digest(output / name)
    report['ok'] = not report['errors']
    return report


def write_report(path, report):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('path', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    result = validate_delivery(args.path) if args.path.is_dir() else validate_document(args.path)
    if args.report: write_report(args.report, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__': raise SystemExit(main())
