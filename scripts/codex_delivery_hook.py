"""Codex adapter: check changed icon deliverables and limit repair continuations."""
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from prompt_guard import is_icon_prompt, local_link, validate_document, write_report, LINK
from icon_provenance import check_color_file, multicolor_png

SKILL_ROOT = Path(__file__).resolve().parents[1]


def state_file(payload):
    home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    identity = str(payload.get('session_id') or payload.get('thread_id') or payload.get('cwd', 'unknown'))
    name = hashlib.sha256(identity.encode()).hexdigest()[:24]
    state_root = Path(os.environ.get('AI_CUSTOM_DESIGN_HOOK_STATE_DIR') or home / 'hook-state/ai-custom-design')
    return state_root / (name + '.json')


def candidate_paths(value, cwd):
    found = set()
    if isinstance(value, dict):
        for item in value.values(): found.update(candidate_paths(item, cwd))
    elif isinstance(value, list):
        for item in value: found.update(candidate_paths(item, cwd))
    elif isinstance(value, str) and len(value) < 200000:
        text = value.replace('\\\\', '\\')
        tokens = LINK.findall(text)
        tokens.extend(re.findall(r"[\"']([^\"'\n]+\.(?:md|json|png))[\"']", text))
        tokens.extend(re.findall(r"(?:[A-Za-z]:[\\/]|/)[^\n\"'<>]+?\.(?:md|json|png)(?=[\s\"')]|$)", text))
        if '\n' not in text and len(text) < 1000: tokens.append(text.strip())
        for token in tokens:
            try:
                path = local_link(token, cwd)
                if path is not None and path.exists(): found.add(path)
            except (OSError, ValueError): pass
    return found


def eligible(path, started):
    path = Path(path).resolve()
    if path.is_relative_to(SKILL_ROOT) or any(part in ('.git', 'node_modules', '__pycache__') for part in path.parts): return False
    return path.is_file() and path.stat().st_mtime >= started - 1 and (is_icon_prompt(path) or path.suffix.lower() == '.png' and (path.parent.name == '游戏类型' or path.stem.startswith('icon_dtfl_') or path.parent.name in ('中部导航', '底部导航', '消息图标', '侧边栏') and multicolor_png(path)) and not any(part in ('参考资料', '模板图') for part in path.parts))


def handle(payload):
    event = payload.get('hook_event_name', '')
    cwd = Path(payload.get('cwd') or os.getcwd()).resolve()
    state_path = state_file(payload)
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.is_file() else {'started': time.time(), 'observed': [], 'attempts': {}}
    if event == 'UserPromptSubmit':
        write_report(state_path, {'started': time.time(), 'observed': [], 'attempts': {}})
        return {}
    if event == 'PostToolUse':
        paths = candidate_paths(payload.get('tool_input', {}), cwd) | candidate_paths(payload.get('tool_response', payload.get('tool_result', {})), cwd)
        selected = set(state.get('observed', [])); errors = []
        for path in paths:
            if path.is_dir():
                files = list((path / 'AI生图提示词').glob('*图标*.md'))
                for group in ('游戏类型', '中部导航', '底部导航', '消息图标', '侧边栏'):
                    files += list((path / group).glob('*.png'))
                    files += list((path / 'AI定制生成-交付包' / group).glob('*.png'))
                for document in files:
                    if eligible(document, state['started']): selected.add(str(document.resolve()))
            elif eligible(path, state['started']):
                selected.add(str(path))
                if path.suffix.lower() != '.png': errors.extend(validate_document(path)['errors'])
        state['observed'] = sorted(selected); write_report(state_path, state)
        if errors:
            return {'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'additionalContext':
                    '图标提示词校验发现：' + '；'.join(errors[:8]) + '。请修复实际文件，最终Stop检查会重新读取文件。'}}
        return {}
    if event != 'Stop': return {}
    final = payload.get('last_assistant_message') or ''
    linked = candidate_paths(final, cwd)
    selected = {path for path in linked if eligible(path, state['started'])}
    for directory in [path for path in linked if path.is_dir()]:
        files = list((directory / 'AI生图提示词').glob('*图标*.md'))
        for group in ('游戏类型', '中部导航', '底部导航', '消息图标', '侧边栏'):
            files += list((directory / group).glob('*.png'))
        selected.update(path for path in files if eligible(path, state['started']))
    if not selected and re.search(r'已完成|已生成|已交付|交付完成|已同步', final):
        selected = {Path(path) for path in state.get('observed', []) if eligible(Path(path), state['started'])}
    if not selected: return {}
    if re.search(r'样张|预览', final) and not re.search(r'完整交付|交付完成', final):
        selected = {path for path in selected if path.suffix.lower() != '.png'}
    checks = [{'path': str(path), 'errors': check_color_file(path), 'files': {str(path): hashlib.sha256(path.read_bytes()).hexdigest()}} if path.suffix.lower() == '.png' else validate_document(path) for path in sorted(selected)]
    errors = [Path(check['path']).name + '：' + error for check in checks for error in check['errors']]
    report = {'ok': not errors, 'errors': errors, 'documents': checks,
              'files': {name: digest for check in checks for name, digest in check['files'].items()},
              'turn_id': payload.get('turn_id'), 'checkedAt': time.time()}
    write_report(state_path.with_name(state_path.stem + '-validation.json'), report)
    if not errors: return {}
    turn = str(payload.get('turn_id') or 'current')
    attempts = state.setdefault('attempts', {}); attempts[turn] = attempts.get(turn, 0) + 1
    write_report(state_path, state)
    if attempts[turn] >= 3 and final.lstrip().startswith('交付校验未通过'): return {}
    reason = '图标交付校验未通过：' + '；'.join(errors[:10])
    if attempts[turn] >= 3:
        reason += '。已连续检查失败，请以“交付校验未通过”开头报告问题与未完成项，不宣称完成。'
    else:
        reason += '。请修复实际文件，并通过prompt_guard.py检查后重新交付。不要仅修改完成状态或校验报告。'
    return {'decision': 'block', 'reason': reason}


def main():
    payload = json.load(sys.stdin)
    try: result = handle(payload)
    except (OSError, ValueError, KeyError) as error:
        result = {'decision': 'block', 'reason': '图标交付校验器运行失败：' + type(error).__name__ + '。请检查配置，不能标记交付通过。'} if payload.get('hook_event_name') == 'Stop' else {}
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__': raise SystemExit(main())
