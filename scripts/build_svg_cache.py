"""Pre-render every bundled SVG to assets/svg-cache/<sha256>.png at zoom 3.

Run after adding or changing bundled SVGs. Uses resvg-py when installed,
otherwise the rsvg-convert command line tool.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

from icon_preview import SVG_CACHE, svg_key

ROOT = Path(__file__).resolve().parents[1]


def render(text, target):
    try:
        from resvg_py import svg_to_bytes
        target.write_bytes(bytes(svg_to_bytes(svg_string=text, zoom=3, skip_system_fonts=True)))
        return
    except ImportError:
        pass
    if not shutil.which('rsvg-convert'):
        raise SystemExit('需要 resvg-py 或 rsvg-convert 才能生成缓存')
    with tempfile.NamedTemporaryFile('w', suffix='.svg', encoding='utf-8', delete=False) as tmp:
        tmp.write(text)
    try:
        subprocess.run(['rsvg-convert', '-z', '3', tmp.name, '-o', str(target)], check=True)
    finally:
        Path(tmp.name).unlink()


def main():
    SVG_CACHE.mkdir(parents=True, exist_ok=True)
    wanted = {}
    for svg in sorted((ROOT / 'assets').rglob('*.svg')):
        text = svg.read_text(encoding='utf-8-sig')
        wanted[svg_key(text) + '.png'] = text
    for name, text in wanted.items():
        target = SVG_CACHE / name
        if not target.is_file():
            render(text, target)
    stale = [p for p in SVG_CACHE.glob('*.png') if p.name not in wanted]
    for path in stale:
        path.unlink()
    print(f'{len(wanted)} 个随包SVG已缓存，清理 {len(stale)} 个过期缓存')


if __name__ == '__main__':
    main()
