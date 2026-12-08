"""Unpack assets-bundle.tar.gz for packages that ship assets as one archive.

claude.ai limits an uploaded skill to 200 files, so the Claude package ships
assets/ as a single archive. Run this once before any other script:

    python3 scripts/bootstrap_assets.py

It prints the skill folder to run scripts from. When the installed skill folder
is read-only, the skill is copied to a writable temp folder first.
"""
import hashlib
import os
import stat
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
BUNDLE = 'assets-bundle.tar.gz'


def ready(root):
    return (root / 'assets' / 'default-starters' / 'index.json').is_file()


def extract(root, bundle):
    with tarfile.open(bundle) as tar:
        for member in tar.getmembers():
            target = (root / member.name).resolve()
            if not target.is_relative_to(root.resolve()) or member.issym() or member.islnk():
                raise SystemExit('素材包含不安全路径：' + member.name)
        tar.extractall(root)


def main():
    if ready(SKILL):
        print(SKILL); return
    bundle = SKILL / BUNDLE
    if not bundle.is_file():
        raise SystemExit('缺少 assets/ 与 ' + BUNDLE + '，请重新安装技能')
    try:
        extract(SKILL, bundle)
        print(SKILL); return
    except OSError:
        pass  # Installed read-only: work from a writable copy.
    digest = hashlib.sha256(bundle.read_bytes()).hexdigest()[:12]
    copy = Path(tempfile.gettempdir()) / f'ai-custom-design-{digest}'
    if not ready(copy):
        shutil.copytree(SKILL, copy, dirs_exist_ok=True, copy_function=shutil.copyfile)
        for folder, _, _ in os.walk(copy):  # copytree keeps read-only folder modes
            os.chmod(folder, os.stat(folder).st_mode | stat.S_IWUSR)
        extract(copy, copy / BUNDLE)
    print(copy)


if __name__ == '__main__':
    sys.exit(main())
