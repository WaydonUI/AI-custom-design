import tempfile
import unittest
from pathlib import Path

from PIL import Image
from upload_package import build, split_states

PROMPT = """# 方案A 首页提示词
共用说明：9:21 竖版。

## 未登录状态
未登录内容

## 已登录状态
已登录内容
"""


class UploadPackageTests(unittest.TestCase):
    def test_split_keeps_shared_notes_in_both_states(self):
        states = split_states(PROMPT)
        self.assertIn('共用说明', states['loggedOut'])
        self.assertIn('未登录内容', states['loggedOut'])
        self.assertNotIn('已登录内容', states['loggedOut'])
        self.assertIn('已登录内容', states['loggedIn'])
        with self.assertRaisesRegex(ValueError, '分节'):
            split_states('# 只有一段提示词')

    def test_numbered_files_in_usage_order(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'p.md').write_text(PROMPT, encoding='utf-8')
            Image.new('RGB', (10, 10)).save(root / 'layout.png')
            Image.new('RGB', (10, 10)).save(root / 'style.jpg')
            files = build(root / 'pkg', '方案A', root / 'p.md', root / 'layout.png', root / 'style.jpg')
            self.assertEqual(files, ['0-先看我.txt', '1-上传-布局图.png', '2-上传-画风图.jpg',
                                     '3-复制-未登录提示词.txt', '4-复制-已登录提示词.txt'])
            guide = (root / 'pkg/0-先看我.txt').read_text(encoding='utf-8')
            self.assertIn('9:21', guide)
            self.assertIn('1、2 号图片', guide)

    def test_palette_only_and_sidebar(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'p.md').write_text(PROMPT, encoding='utf-8')
            for name in ('layout.png', 'so.png', 'si.png'):
                Image.new('RGB', (10, 10)).save(root / name)
            sidebar = {'prompt': root / 'p.md', 'prototypes': {'loggedOut': root / 'so.png', 'loggedIn': root / 'si.png'}}
            files = build(root / 'pkg', '方案D', root / 'p.md', root / 'layout.png', sidebar=sidebar)
            self.assertNotIn('2-上传-画风图.png', files)
            self.assertIn('5-侧边栏/', files)
            self.assertEqual(sorted(p.name for p in (root / 'pkg/5-侧边栏').iterdir()),
                             ['1-上传-未登录侧边栏布局图.png', '2-复制-未登录侧边栏提示词.txt',
                              '3-上传-已登录侧边栏布局图.png', '4-复制-已登录侧边栏提示词.txt'])
            guide = (root / 'pkg/0-先看我.txt').read_text(encoding='utf-8')
            self.assertIn('上传 1 号图片', guide)
            self.assertIn('5-侧边栏', guide)


if __name__ == '__main__':
    unittest.main()
