"""Regression checks for missing extensions, mandatory vectors and uniform fitting."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageDraw
from preview_layout import ROOT, WIDTH, preview_inventory, build_module_preview, _optical_fit
from game_type_vectors import export_game_vectors


class PreviewLayoutTests(unittest.TestCase):
    def test_source_bottom_order_and_both_styles(self):
        for style in ('default','solid'):
            sections=preview_inventory('bottom',ROOT/'assets/bottom-icon-spec'/style,style)
            self.assertEqual([len(s.entries) for s in sections],[22,13])
            self.assertEqual(sections[0].entries[0].label,'首页')
            self.assertEqual(sections[1].entries[0].label,'首页')

    def test_delivered_extensions_not_dropped(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            import json
            mapping=json.loads((ROOT/'scripts/slice-names.json').read_text(encoding='utf-8'))
            for key in ['bottom-home-idle','bottom-home-active','bottom-my-results-active','bottom-software-recommendations-active']:
                file=folder/Path(mapping[key][0]).name
                image=Image.new('RGBA',(70,70)); ImageDraw.Draw(image).rectangle((10,10,60,60),fill='white')
                image.save(file)
            sections=preview_inventory('bottom',folder,'solid')
            self.assertEqual([len(s.entries) for s in sections],[1,3])
            self.assertEqual({e.label for e in sections[1].entries},{'首页','我的战绩','软件推荐'})
            source_hash=hashlib.sha256((folder/'icon_btm_sy.png').read_bytes()).hexdigest()
            result=build_module_preview('bottom',folder,folder/'preview.png','solid')
            with Image.open(result) as preview:
                self.assertEqual(preview.width,WIDTH)
            self.assertEqual(hashlib.sha256((folder/'icon_btm_sy.png').read_bytes()).hexdigest(),source_hash)

    def test_game_vectors_cannot_be_replaced_by_color(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            export_game_vectors(folder)
            sections=preview_inventory('game',folder)
            self.assertEqual(len(sections),1)
            self.assertEqual(len(sections[0].entries),13)
            vector=folder/'icon_dtfl_rm_0.svg'
            held=folder/'held.svg'; vector.replace(held)
            with self.assertRaises(ValueError): preview_inventory('game',folder)

    def test_optical_fit_keeps_aspect_ratio(self):
        source=Image.new('RGBA',(100,76))
        ImageDraw.Draw(source).rectangle((10,18,89,57),fill='white')
        result=_optical_fit(source)
        self.assertEqual(result.size,(86,43))


if __name__=='__main__': unittest.main()
