import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fonts
import runtime_check

SCRIPTS = Path(__file__).resolve().parent


class PortabilityTests(unittest.TestCase):
    def test_no_script_hardcodes_a_windows_font(self):
        offenders = [p.name for p in SCRIPTS.glob('*.py')
                     if p.name not in ('fonts.py', Path(__file__).name) and 'Windows/Fonts' in p.read_text(encoding='utf-8-sig')]
        self.assertEqual(offenders, [])

    def test_font_override_and_missing_font_message(self):
        fonts.font_path.cache_clear()
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(fonts, 'CANDIDATES', [Path(folder) / 'none.ttc']), patch.dict(os.environ, {}, clear=False):
                os.environ.pop('AI_CUSTOM_DESIGN_FONT', None)
                with self.assertRaisesRegex(RuntimeError, 'AI_CUSTOM_DESIGN_FONT'):
                    fonts.font_path()
                fonts.font_path.cache_clear()
                with patch.dict(os.environ, {'AI_CUSTOM_DESIGN_FONT': str(Path(folder) / 'x.ttf')}):
                    with self.assertRaisesRegex(RuntimeError, '不存在'):
                        fonts.font_path()
        fonts.font_path.cache_clear()

    def test_missing_or_old_node_is_explained(self):
        runtime_check.require_node.cache_clear()
        with patch('shutil.which', return_value=None):
            with self.assertRaisesRegex(RuntimeError, 'Node.js 18'):
                runtime_check.require_node()
        runtime_check.require_node.cache_clear()
        fake = type('R', (), {'stdout': 'v16.20.0\n'})()
        with patch('shutil.which', return_value='/usr/bin/node'), patch('subprocess.run', return_value=fake):
            with self.assertRaisesRegex(RuntimeError, 'v16.20.0'):
                runtime_check.require_node()
        runtime_check.require_node.cache_clear()


if __name__ == '__main__':
    unittest.main()
