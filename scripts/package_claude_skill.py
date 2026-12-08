"""Build ai-custom-design.skill for upload to Claude (claude.ai / desktop app).

Claude accepts at most 200 files per skill, so assets/ is packed into one
assets-bundle.tar.gz that scripts/bootstrap_assets.py unpacks on first use.

    python3 scripts/package_claude_skill.py [output.skill]
"""
import io
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = 'ai-custom-design'
SKIP = {'.git', '__pycache__', '.venv', 'node_modules'}
LIMIT = 200


def files(base):
    for path in sorted(base.rglob('*')):
        if path.is_file() and not SKIP.intersection(path.relative_to(ROOT).parts):
            yield path


def main():
    output = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT.parent / (NAME + '.skill'))
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz') as tar:
        for path in files(ROOT / 'assets'):
            tar.add(path, arcname=path.relative_to(ROOT).as_posix())
    count = 0
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as package:
        for path in files(ROOT):
            relative = path.relative_to(ROOT)
            if relative.parts[0] == 'assets':
                continue
            package.write(path, f'{NAME}/{relative.as_posix()}'); count += 1
        package.writestr(f'{NAME}/assets-bundle.tar.gz', buffer.getvalue()); count += 1
    if count > LIMIT:
        output.unlink()
        raise SystemExit(f'共 {count} 个文件，超过 Claude 的 {LIMIT} 个上限')
    print(f'{output}（{count} 个文件，{output.stat().st_size / 1e6:.1f} MB）')


if __name__ == '__main__':
    main()
