import builtins
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
import icon_preview
from icon_preview import SVG_CACHE, render_svg, svg_key

ROOT = Path(__file__).resolve().parents[1]
real_import = builtins.__import__


def no_resvg(name, *args, **kwargs):
    if name == 'resvg_py':
        raise ImportError(name)
    return real_import(name, *args, **kwargs)


class SvgCacheTests(unittest.TestCase):
    def test_every_bundled_svg_is_prerendered(self):
        missing = [str(p.relative_to(ROOT)) for p in (ROOT / 'assets').rglob('*.svg')
                   if not (SVG_CACHE / (svg_key(p.read_text(encoding='utf-8-sig')) + '.png')).is_file()]
        self.assertEqual(missing, [], '新增或修改随包SVG后运行 scripts/build_svg_cache.py')

    def test_bundled_svg_renders_without_resvg(self):
        svg = next((ROOT / 'assets/game-icon-spec/vectors').glob('*.svg'))
        with patch('builtins.__import__', no_resvg):
            image = render_svg(svg)
        self.assertEqual(image.mode, 'RGBA')
        self.assertTrue(image.getchannel('A').getbbox())

    def test_unknown_svg_without_resvg_explains_install(self):
        with tempfile.TemporaryDirectory() as folder:
            svg = Path(folder) / 'owner.svg'
            svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"><rect width="2" height="2" fill="red"/></svg>', encoding='utf-8')
            with patch('builtins.__import__', no_resvg), patch.object(icon_preview, 'DERIVED_CACHE', Path(folder) / 'none'):
                with self.assertRaisesRegex(RuntimeError, 'pip install resvg-py'):
                    render_svg(svg)

    def test_recolored_game_vectors_render_without_resvg(self):
        from game_type_vectors import export_game_vectors
        with tempfile.TemporaryDirectory() as folder, patch('builtins.__import__', no_resvg), \
                patch.object(icon_preview, 'DERIVED_CACHE', Path(folder) / 'cache'):
            vectors = export_game_vectors(Path(folder) / 'v', color='#FF0000')
            image = render_svg(Path(next(iter(vectors.values()))))
            self.assertEqual(image.size, (300, 228))
            box = image.getchannel('A').getbbox()
            self.assertEqual(image.getpixel(((box[0] + box[2]) // 2, (box[1] + box[3]) // 2))[:3], (255, 0, 0))


if __name__ == '__main__':
    unittest.main()
