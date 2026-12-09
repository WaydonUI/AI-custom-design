import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import workflow
from page_layout_audit import audit_image
from reference_cards import catalog, resolve, ratio_words
from corrected_layout import correct_layout
from test_page_layout import job, observed_fixture


def reference(kind, size, **details):
    return dict(id=kind, face=kind + '-face', kind=kind, referenceFaceSize=size, **details)


class ReferenceCardTests(unittest.TestCase):
    def test_cropped_reference_uses_full_same_group_card_instead_of_visible_ratio(self):
        card=reference('games',[84,54],referencePageWidth=388,referenceClipped=True,
                       clippedEdges=['top'],referenceCompleteFaceSize=[84,84],
                       referenceCompletionBasis='同组下一排完整方卡',shape='rectangle',titlePlacement='outside-below')
        cards,lines=resolve([card]);result=cards[0]
        self.assertEqual(result['matchedStyles'],['G2'])
        self.assertEqual(result['assetSize'],[180,180])
        self.assertEqual(result['faceSize'],[162,162])
        self.assertEqual(result['referenceFaceSize'],[84,54])
        self.assertEqual(result['referenceVisibleFaceSize'],[84,54])
        self.assertEqual(result['referenceCompleteFaceSize'],[84,84])
        self.assertIn('生成完整卡面',lines[0])
        self.assertEqual(resolve([result])[0][0],result)

    def test_clipped_faces_use_identified_spec_and_the_uncropped_axis(self):
        cases=[('games',[100,40],{'style':'G3','clippedEdges':['bottom']},[100,133],[300,400]),
               ('games',[40,100],{'style':'G2','clippedEdges':['right']},[100,100],[180,180]),
               ('platforms',[260,40],{'imageSide':'right','clippedEdges':['top']},[260,102],[520,203])]
        for kind,size,evidence,display,asset in cases:
            with self.subTest(kind=kind,evidence=evidence):
                cards,_=resolve([reference(kind,size,referenceClipped=True,**evidence)])
                self.assertEqual(cards[0]['faceSize'],display)
                self.assertEqual(cards[0]['assetSize'],asset)

    def test_cropped_visible_ratio_cannot_silently_choose_a_horizontal_spec(self):
        with self.assertRaisesRegex(ValueError,'不能用可见部分'):
            resolve([reference('games',[100,40],referenceClipped=True,clippedEdges=['top'],shape='rectangle')])
        with self.assertRaisesRegex(ValueError,'推断依据'):
            resolve([reference('games',[100,40],referenceClipped=True,referenceCompleteFaceSize=[100,100])])

    def test_twelve_specs_match_the_supplied_table(self):
        expected = {'games':[(300,400),(180,180),(300,400),(300,300),(300,300),(400,250)],
                    'platforms':[(300,400),(520,203),(520,203),(400,400),(300,300),(495,246)]}
        for kind, pool in catalog().items():
            self.assertEqual([v[1:] for v in pool.values()], expected[kind])
            for key, (_, w, h) in pool.items():
                cards, _ = resolve([reference(kind, [w,h], style=key)])
                self.assertEqual(cards[0]['matchedStyles'], [key])
                self.assertEqual(cards[0]['assetSize'], [w,h])
                self.assertEqual(cards[0]['faceSize'], [w,h])

    def test_match_by_category_ratio_type_and_evidence(self):
        cases = [
            ('games', [390,245], {}, ['G6']),
            ('platforms', [390,200], {}, ['T6']),
            ('games', [170,169], {'shape':'rectangle'}, ['G2']),
            ('games', [292,287], {'shape':'rectangle'}, ['G4']),
            ('games', [165,163], {'shape':'circle'}, ['G5']),
            ('platforms', [190,190], {'shape':'circle'}, ['T4']),
            ('platforms', [510,200], {'imageSide':'right'}, ['T3']),
            ('platforms', [510,200], {'imageSide':'left'}, ['T2']),
            ('platforms', [510,200], {}, ['T2','T3']),
            ('games', [290,392], {}, ['G1','G3']),
            ('games', [290,392], {'titlePlacement':'outside-below'}, ['G3']),
            ('games', [351,352], {'shape':'rectangle', 'referencePageWidth':1500}, ['G2']),
        ]
        for kind, size, evidence, keys in cases:
            with self.subTest(kind=kind, size=size, evidence=evidence):
                cards, _ = resolve([reference(kind, size, **evidence)])
                self.assertEqual(cards[0]['matchedStyles'], keys)
        with self.assertRaisesRegex(ValueError,'没有款式'):
            resolve([reference('games',[510,200],style='T2')])

    def test_prompt_only_and_both_gateway_states_get_same_targets(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg = job(root)
            measured = reference('platforms',[1020,400],referencePageWidth=1500,
                                 displayWidth=260,imageSide='right')
            cfg['layoutSpec'] = {'cards':[measured]}
            job_path = root/'job.json'
            job_path.write_text(json.dumps(cfg),encoding='utf-8')
            command = [sys.executable,'-X','utf8',str(Path(__file__).with_name('reference_cards.py')),str(job_path)]
            line = subprocess.check_output(command,encoding='utf-8').strip()
            for state in ('loggedOut','loggedIn'):
                cfg['authState'] = state
                if state == 'loggedIn':
                    cfg['authTemplate'] = dict(topbar=['Logo'], midnav=['Deposit'], bottomnav=['Home'], account='Player')
                workflow.page(cfg,root,root/'out',False)
                prompt = (root/'out/page/planned-prompt.txt').read_text(encoding='utf-8')
                self.assertIn(line,prompt)
                self.assertIn('520×203px',line)
                self.assertIn('260×102px',line)
                self.assertNotIn('510×200',prompt)
                self.assertNotIn('exact banner slots, card aspect ratios',prompt)
                self.assertEqual(cfg['layoutSpec']['cards'][0]['faceSize'],[260,102])
            previous = cfg['layoutSpec']['cards'][0]
            self.assertEqual(previous['referenceFaceSize'],[1020,400])
            self.assertEqual(resolve([previous])[0][0],previous)

    def test_wireframe_and_style_reference_use_current_card_targets(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg = job(root)
            cfg.update(artwork='prototype.png',
                       layout={'platform':'h5','fixed':{'topbar':'T2','bottomnav':'BN2','float':None},'blocks':[]},
                       geometry={'sourceWidth':750,'sourceHeight':1303,'modules':[{
                           'module':'bottomnav','option':'BN2',
                           'rect':{'x':0,'y':1179,'width':750,'height':124},'cells':[]}]},
                       layoutSpec={'cards':[reference('games',[390,245],shape='rectangle')]})
            workflow.page(cfg,root,root/'out',False)
            prompt = (root/'out/page/planned-prompt.txt').read_text(encoding='utf-8')
            self.assertIn('400×250px',prompt)
            self.assertIn('Use the specified card target proportions.',prompt)
            self.assertNotIn('grid, card proportions and control placement',prompt)

    def test_native_fallback_and_owner_source_precedence(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg = job(root)
            manifest = {'geometry':{'sourceHeight':1303, 'sourceWidth':750, 'modules':[
                {'module':'games','source':'67944:20716','rect':dict(x=20,y=100,width=710,height=662)},
                {'module':'platforms','id':'right','rect':dict(x=20,y=800,width=710,height=200)}]}}
            source = Path(__file__).resolve().parents[1]/'assets/template-modules'
            index = json.loads((source/'index.json').read_text(encoding='utf-8'))
            with Image.open(source/index['modules']['67944:20716']['path']) as img:
                manifest['geometry']['modules'][0]['rect']['height'] = img.height
            (root/'prototype.json').write_text(json.dumps(manifest),encoding='utf-8')
            cfg['layoutSpec'] = {'cards':[reference('platforms',[510,200],imageSide='right',moduleId='right')]}
            def render(dest, action, payload):
                Image.new('RGB',(payload['width'],payload['height']),'white').save(dest/'original',format='PNG')
                return {'format':'png'}
            with patch.object(workflow,'paid',side_effect=render):
                workflow.page(cfg,root,root/'out',True)
            prompt = (root/'out/page/prompt.txt').read_text(encoding='utf-8')
            for term in ('520×203px','180×180px','4列×3行'):
                self.assertIn(term,prompt)
            targets = cfg['pageLayoutTargets']['home:loggedOut']['layoutSpec']['cards']
            self.assertEqual(len(targets),2)
            self.assertEqual(targets[1]['faceSize'],[126,126])
            workflow.page(cfg,root,root/'out',False)
            self.assertEqual(len(cfg['layoutSpec']['cards']),2)

    def test_owner_dimensions_and_legacy_inputs(self):
        card = reference('platforms', [510,200], ownerAssetSize=[600,240],displayWidth=250)
        result, lines = resolve([card])
        self.assertEqual(result[0]['faceSize'],[250,100])
        self.assertIn('业主指定卡面素材 600×240px',lines[0])
        legacy = {'id':'first','face':'firstFace','faceSize':[68,43]}
        self.assertEqual(resolve([legacy]),([legacy],[]))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg = job(root)
            cfg.update(referenceLayout='non-h5',promptVariant='A',promptVariants={
                k:'prompt.md' for k in 'ABCD'})
            cfg['layoutSpec'] = {'cards':[card]}
            workflow.page(cfg,root,root/'out',False)
            prompt = (root/'out/page/planned-prompt.txt').read_text(encoding='utf-8')
            self.assertNotIn('卡面素材',prompt)
            self.assertNotIn('assetSize',cfg['layoutSpec']['cards'][0])

    def test_external_image_review_uses_page_target(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg,obs = observed_fixture(root)
            card = cfg['layoutSpec']['cards'][0]
            del card['aspectRatio'], card['faceSize']
            card.update(kind='games', referenceFaceSize=[390,245], displayWidth=68)
            cfg.update(referenceLayout='h5',workflowMode='reference-direct')
            report = audit_image(cfg,root,obs)
            self.assertTrue(report['ok'],report['errors'])
            self.assertTrue(any(m['label']=='first height' and m['target']==43 for m in report['measurements']))
            card['displayWidth'] = 90
            self.assertFalse(audit_image(cfg,root,obs)['ok'])

    def test_generation_question_lists_three_methods_in_chat(self):
        skill = (Path(__file__).resolve().parents[1]/'SKILL.md').read_text(encoding='utf-8')
        section = skill.split('## 提示词完成后询问生成方式', 1)[1].split('\n## ', 1)[0]
        message = re.search(r'```markdown\n(.*?)\n```', section, re.S).group(1)
        self.assertEqual(message.splitlines(), [
            '**你希望怎样生成？**', '',
            '1. **由AI生成**，选好方案后由 AI 生图。',
            '2. **自己在其他平台生成**，填写方案和平台名。',
            '3. **暂时只保存提示词**。',
        ])
        self.assertNotIn('request_user_input', section)


class CorrectedLayoutTests(unittest.TestCase):
    def test_truncated_row_expands_to_full_cards_and_moves_lower_content(self):
        image=Image.new('RGBA',(750,300),(20,20,40,255));image.paste((255,0,0,255),(0,180,750,190))
        rects=[dict(x=x,y=50,width=160,height=90) for x in (20,200,380)]
        cards,_=resolve([reference('games',[160,90],style='G2',referenceClipped=True,
                                  clippedEdges=['top'],referenceRects=rects)])
        result,changes=correct_layout(image,cards)
        self.assertEqual(changes[0]['newHeight'],160)
        self.assertEqual(result.height,370)
        self.assertEqual(result.getpixel((5,250)),(255,0,0,255))

    def test_horizontal_completion_cannot_overlap_or_extend_outside_the_layout(self):
        image=Image.new('RGBA',(750,300),(20,20,40,255))
        for rects in ([dict(x=710,y=50,width=40,height=100)],
                      [dict(x=x,y=50,width=40,height=100) for x in (20,80)]):
            cards,_=resolve([reference('games',[40,100],style='G2',referenceClipped=True,
                                      clippedEdges=['right'],referenceRects=rects)])
            with self.assertRaises(ValueError): correct_layout(image,cards)

    def test_ratio_words_are_simple_for_models(self):
        self.assertEqual(ratio_words(400,250), '8:5（横版卡，宽约为高的 1.6 倍）')
        self.assertEqual(ratio_words(300,300), '1:1（正方形卡）')
        self.assertEqual(ratio_words(300,400), '3:4（竖版卡，高约为宽的 1.3 倍）')
        self.assertIn('宽约为高的 2.6 倍', ratio_words(520,203))
        self.assertTrue(ratio_words(520,203).startswith('约 '))

    def test_prompt_line_drops_raw_ratio_and_gives_page_share(self):
        _, lines = resolve([reference('games',[390,245],displayWidth=345)])
        self.assertIn('8:5', lines[0])
        self.assertIn('约占页面宽度 46%', lines[0])
        self.assertNotIn('宽高比', lines[0])

    def test_reference_rows_are_redrawn_at_spec_ratio(self):
        image = Image.new('RGBA', (750, 600), (20, 20, 40, 255))
        marker = (255, 0, 0, 255)
        image.paste(marker, (0, 500, 750, 510))
        rects = [dict(x=20, y=100, width=345, height=300), dict(x=385, y=100, width=345, height=300)]
        cards, _ = resolve([reference('games',[345,300],style='G6',referenceRects=rects)])
        result, changes = correct_layout(image, cards)
        new_height = round(345 * 250 / 400)
        self.assertEqual(changes[0]['newHeight'], new_height)
        self.assertEqual(result.height, 600 + new_height - 300)
        self.assertEqual(result.getpixel((5, 500 + new_height - 300)), marker)
        self.assertEqual(result.getpixel((100, new_height // 2 + 100))[:3], (217, 217, 217))

    def test_matching_ratio_keeps_original_layout(self):
        image = Image.new('RGBA', (750, 400), (0, 0, 0, 255))
        rects = [dict(x=20, y=50, width=400, height=250)]
        cards, _ = resolve([reference('games',[400,250],style='G6',referenceRects=rects)])
        result, changes = correct_layout(image, cards)
        self.assertEqual(changes, [])
        self.assertEqual(result.size, (750, 400))

    def test_workflow_uploads_and_saves_corrected_reference(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg = job(root)
            with Image.open(root/cfg['prototype']) as proto:
                prototype_height=proto.height
            rects = [dict(x=20, y=100, width=345, height=300)]
            cfg['layoutSpec'] = {'cards':[reference('games',[345,300],style='G6',referenceRects=rects)]}
            workflow.page(cfg,root,root/'out',False)
            with Image.open(root/'out/page/corrected-layout-reference.png') as saved:
                self.assertEqual(saved.height, prototype_height + round(345*250/400) - 300)
            self.assertEqual(cfg['correctedLayoutReference']['changes'][0]['cards'], ['games'])
            prompt = (root/'out/page/planned-prompt.txt').read_text(encoding='utf-8')
            self.assertIn('修正版参考图', prompt)
