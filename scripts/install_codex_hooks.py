"""Install scoped delivery hooks, preserving existing user hooks and their trust."""
import argparse
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path


def install(target, dry_run=False):
    target = Path(target).resolve()
    document = json.loads(target.read_text(encoding='utf-8-sig')) if target.is_file() else {}
    script = Path(__file__).with_name('codex_delivery_hook.py').resolve().as_posix()
    command = 'python -X utf8 "' + script + '"'
    groups = document.setdefault('hooks', {})
    for event in ('UserPromptSubmit', 'PostToolUse', 'Stop'):
        entries = groups.setdefault(event, [])
        if any(handler.get('command') == command for entry in entries for handler in entry.get('hooks', [])):
            continue
        handler = {'type': 'command', 'command': command, 'timeout': 10,
                   'onFailure': 'block' if event == 'Stop' else 'continue'}
        entry = {'hooks': [handler]}
        if event == 'PostToolUse': entry['matcher'] = '.*'
        entries.append(entry)
    if not dry_run:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            shutil.copy2(target, target.with_name(target.name + '.' + stamp + '.bak'))
        temporary = target.with_suffix('.json.tmp')
        temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding='utf-8')
        temporary.replace(target)
    return {'path': str(target), 'dryRun': dry_run, 'events': list(groups),
            'trust': 'Review and trust the configured hooks in Codex before first use; this installer does not bypass trust.'}


def main():
    parser = argparse.ArgumentParser()
    home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    parser.add_argument('--target', type=Path, default=home / 'hooks.json')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    print(json.dumps(install(args.target, args.dry_run), ensure_ascii=False, indent=2))


if __name__ == '__main__': main()
