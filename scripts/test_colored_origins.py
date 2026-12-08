import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageDraw
import delivery_support as delivery
from icon_provenance import multicolor_png, requires_image_engine


class ColoredOriginsTests(unittest.TestCase):
    def test_multicolor_navigation_cannot_bypass_origin_by_omitting_color_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); file = root / 'icon.png'
            image = Image.new('RGBA', (70, 70))
            draw = ImageDraw.Draw(image)
            draw.rectangle((10, 10, 30, 60), fill='#1678C8')
            draw.rectangle((31, 10, 60, 60), fill='#F2F6FA')
            image.save(file)
            cfg = {}
            item = delivery.register(cfg, root, 'bottom:home:idle', file, 'bottom', '首页', 'idle')
            self.assertTrue(requires_image_engine(cfg, item, root))
            self.assertTrue(any('生图引擎原图' in error for error in delivery.audit(cfg, root, True)['errors']))

    def test_single_theme_vector_render_is_monochrome(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'icon.png'
            image = Image.new('RGBA', (70, 70))
            ImageDraw.Draw(image).rectangle((10, 10, 60, 60), fill='#1678C8')
            image.save(file)
            self.assertFalse(multicolor_png(file))

    def test_three_dimensional_style_requires_origin_even_if_pixels_are_gray(self):
        cfg = {'iconStyleReferences': {'bottom': {'material': '三维银色金属'}}}
        self.assertTrue(requires_image_engine(cfg, {'module': 'bottom', 'path': 'icon.png'}))


if __name__ == '__main__': unittest.main()
