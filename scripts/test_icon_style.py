"""Offline style-lock/compatibility/retry tests; raster images are test fixtures only."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from icon_style import (STYLE_FIELDS, create_preset, save_preset, load_preset, image_data,
    prepare_preset, compose_prompt, submission_prompt, retry_payload, validate_review, ensure_module_preset, style_text, prompt_style_text, prompt_uses_style, GatewayCallError, NEGATIVE_FIXED)
from icon_series import generate_one


def analysis_fixture(image=None, legacy=None):
    legacy = legacy or {}
    material = legacy.get('material') or legacy.get('analysis') or '光滑树脂与镜面金属。'
    material = material.replace('外层包裹镀铬框架', '银白镀铬金属')
    style = dict(rendering=legacy.get('rendering', '清晰精致3D产品渲染。'), material=material,
        lighting='左上方柔光，适中条带高光与柔和接触阴影。', color={'description':'蓝色点缀，银色与白色分别记录。',
            'proportions':[{'color':'蓝色','percent':15},{'color':'银色','percent':55},{'color':'白色','percent':30}],
            'basis':'subject-visible-area','tolerance':3},
        outline='细薄浅灰蓝轮廓，无黑色粗描边。', composition='轻微俯视的3/4视角，主体占比85%，四周留白。',
        background='均匀浅冰蓝背景。')
    return {'style': style, 'transferability': {'checks': [
        {'field': key, 'passes': True, 'reason': '该项描述画法，可以用于不同造型。'} for key in STYLE_FIELDS],
        'removed': [{'field': 'reference', 'feature': '中心印刷数字', 'negative': '不移植参考图的编号数字',
            'reason': '编号是参考物体的专属特征。'}]}}


class IconStyleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name); self.reference = self.root/'reference.png'
        Image.new('RGB', (32,32), '#CCE0FA').save(self.reference)
        reference, _ = image_data(self.reference)
        self.preset = create_preset('彩票球风格 v1', reference, analysis_fixture())

    def test_chest_trophy_diamond_share_exact_style_and_four_chinese_sections(self):
        for subject in ('长方体宝箱与矩形锁扣', '深杯型奖杯与双把手及底座', '多边形切面钻石与尖底'):
            prompt = compose_prompt({'subject': subject}, self.preset)
            self.assertEqual([line.strip() for line in prompt.splitlines() if line.startswith('**')],
                ['**材质提示词：**', '**渲染风格提示词：**', '**整合版：**', '**负面提示词：**'])
            combined = prompt.split('**整合版：**')[1].split('**负面提示词：**')[0]
            for key, value in self.preset['style'].items(): self.assertIn(prompt_style_text(key, value), combined)
            self.assertIn(subject, combined); self.assertNotIn('负面要求', combined); self.assertIn('1:1', combined)
            self.assertEqual(prompt.count(NEGATIVE_FIXED), 1)
            self.assertLess(combined.index(subject), combined.index('渲染方式'))

    def test_single_input_submission_keeps_negatives_once_and_accepts_legacy_documents(self):
        extra = '不添加宝箱之外的奖杯'
        document = compose_prompt({'subject':'长方体宝箱', 'negative_auto':[extra,extra]},self.preset)
        request = submission_prompt(document)
        self.assertIn('长方体宝箱',request)
        self.assertEqual(request.count(NEGATIVE_FIXED),1)
        self.assertEqual(request.count(extra),1)
        negative=document.split('**负面提示词：**')[1].strip()
        legacy=document.replace('**负面提示词：**','负面要求：'+negative+'\n\n**负面提示词：**')
        self.assertEqual(submission_prompt(legacy),request)
        with self.assertRaises(ValueError): submission_prompt(document+'\n'+document)

    def test_color_analysis_is_not_copied_into_generation_instructions(self):
        analysis=analysis_fixture()
        analysis['style']['color']['description']='蓝色像素检查28.53%，依据原图估算；记录文件指纹。'
        preset=create_preset('记录与提示词分离',self.preset['reference'],analysis)
        before=copy.deepcopy(preset)
        document=compose_prompt({'subject':'奖杯'},preset)
        for internal in ('像素检查','文件指纹','允许误差','28.53'):
            self.assertNotIn(internal,document)
        for ratio in ('蓝色15%','银色55%','白色30%'):
            self.assertIn(ratio,document)
        self.assertEqual(preset,before)
        self.assertTrue(prompt_uses_style(document,preset['style']))
        self.assertFalse(prompt_uses_style(document.replace('蓝色15%','蓝色35%'),preset['style']))
        analysis['style']['color']['description']='钴蓝色透明表面配反光银色。蓝色像素检查28.53%，依据原图估算。'
        preset=create_preset('色调保留',self.preset['reference'],analysis)
        document=compose_prompt({'subject':'奖杯'},preset)
        self.assertIn('钴蓝色透明表面配反光银色',document)
        self.assertNotIn('像素检查',document)

    def test_concise_background_keeps_legacy_requests_valid(self):
        analysis=analysis_fixture()
        analysis['style']['background']='独立图标使用真实Alpha透明PNG背景，与原参考透明背景一致；无底板。'
        preset=create_preset('透明背景',self.preset['reference'],analysis)
        document=compose_prompt({'subject':'奖杯'},preset)
        self.assertIn('透明PNG背景；无底板',document)
        self.assertNotIn('真实Alpha',document)
        historical='\n'.join(style_text(k,v) for k,v in preset['style'].items())
        self.assertTrue(prompt_uses_style(historical,preset['style']))
        self.assertTrue(prompt_uses_style(document,preset['style']))

    def test_missing_subject_fails_before_analysis(self):
        with patch('icon_style.analyze_reference') as analyze:
            with self.assertRaisesRegex(ValueError, '目标主体'):
                prepare_preset({'reference': str(self.reference)}, self.root/'preset.json')
            analyze.assert_not_called()

    def test_legacy_four_fields_are_completed_once_and_reused(self):
        payload = {'reference': str(self.reference), 'subject': '宝箱', 'material': '蓝色树脂。',
            'rendering': '清晰3D。', 'negative': '无水印。'}
        with patch('icon_style.analyze_reference', side_effect=analysis_fixture) as analyze:
            one = prepare_preset(payload, self.root/'preset.json')
            two = prepare_preset(dict(payload, subject='奖杯'), self.root/'preset.json')
            self.assertEqual(analyze.call_count, 1); self.assertEqual(one, two)
            self.assertEqual(set(one['style']), set(STYLE_FIELDS))

    def test_mutated_style_or_reference_invalidates_preset(self):
        save_preset(self.root/'preset.json', self.preset)
        altered = copy.deepcopy(self.preset); altered['style']['material'] = '其他材质'
        with self.assertRaisesRegex(ValueError, '发生变化'): compose_prompt({'subject': '宝箱'}, altered)
        Image.new('RGB', (32,32), '#000000').save(self.reference)
        with self.assertRaisesRegex(ValueError, '参考图片已变化'): load_preset(self.root/'preset.json')

    def test_per_icon_style_and_fixed_negative_overrides_are_rejected(self):
        for payload in ({'subject': '宝箱', 'material': '木材'}, {'subject': '宝箱', 'negative_fixed': '允许文字'}):
            with self.assertRaises(ValueError): compose_prompt(payload, self.preset)

    def test_reference_shape_leak_and_failed_transfer_check_are_rejected(self):
        for change in ('shape', 'review', 'removed'):
            analysis = analysis_fixture()
            if change == 'shape': analysis['style']['material'] += '球形主体'
            if change == 'review': analysis['transferability']['checks'][0]['passes'] = False
            if change == 'removed': analysis['transferability']['removed'][0]['feature'] = '镜面金属'
            with self.assertRaises(ValueError): create_preset('坏预设', self.preset['reference'], analysis)

    def test_module_reuse_never_reanalyzes_reference(self):
        cfg = {'iconStyleReferences': {'game': {'image': str(self.reference), 'material': '银白金属'}}}
        with patch('icon_style.analyze_reference', side_effect=analysis_fixture) as analyze:
            first = ensure_module_preset(cfg, 'game', self.root, '宝箱')
            second = ensure_module_preset(cfg, 'game', self.root, '钻石')
            self.assertEqual(first['styleSha256'], second['styleSha256']); analyze.assert_called_once()

    def generator(self, request):
        path = Path(request['dest']); Image.new('RGB', (32,32), '#CCE0FA').save(path)
        return {'imageSha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'modelCheck': {'source': 'user-gateway', 'model': 'fixture-engine'}}

    def review(self, request, passed=True):
        checked = {'checks': {key: {'passes': passed, 'observation': '实际图片观察的测试夹具。'}
            for key in (*STYLE_FIELDS, 'subject', 'reference_features_absent', 'fixed_constraints')},
            'retry': {'subject': '修正后的长方体宝箱，锁扣清楚。', 'negative_auto': ['不移植参考编号。']}}
        checked['checks']['color']['measuredProportions'] = copy.deepcopy(request['style']['color']['proportions'])
        return checked

    def test_success_and_review_bind_actual_image_hash(self):
        requests=[]
        def generate(request):
            requests.append(request)
            return self.generator(request)
        result = generate_one({'name': '宝箱', 'subject': '长方体宝箱'}, self.preset, self.root/'result',
            'fixture-engine', generate, self.review)
        self.assertEqual(result['status'], 'passed'); self.assertEqual(result['attempts'], 1)
        self.assertEqual(requests[0]['prompt'].count(NEGATIVE_FIXED),1)
        self.assertIn('不移植参考图的编号数字',requests[0]['prompt'])
        file = Path(result['image']); checked = json.loads((file.parent/'验收.json').read_text(encoding='utf-8'))
        self.assertTrue(validate_review(checked, self.preset, file))
        Image.new('RGB', (32,32), 'black').save(file)
        with self.assertRaisesRegex(ValueError, '图片指纹'): validate_review(checked, self.preset, file)

    def test_two_retries_keep_style_and_never_deliver_failed_result(self):
        requests = []; reviewed_targets=[]
        def generate(request): requests.append(request); return self.generator(request)
        result = generate_one({'name': '宝箱', 'subject': '长方体宝箱'}, self.preset, self.root/'failed',
            'fixture-engine', generate, lambda request: (reviewed_targets.append(request['subject']) or self.review(request, False)))
        self.assertEqual(result['status'], 'failed-review'); self.assertEqual(len(requests), 3)
        self.assertEqual(reviewed_targets, ['长方体宝箱']*3)
        for request in requests:
            self.assertNotIn('reference', request)
            for key, value in self.preset['style'].items(): self.assertIn(prompt_style_text(key, value), request['prompt'])
        self.assertNotIn('image', result)

    def test_upstream_failure_is_never_automatically_resubmitted(self):
        with patch('icon_style.gateway_call'):
            calls = []
            def fail(request): calls.append(request); raise ValueError('上游状态不明')
            for _ in range(2):
                with self.assertRaises((ValueError, FileExistsError)):
                    generate_one({'name': '宝箱', 'subject': '长方体宝箱'}, self.preset, self.root/'pending',
                        'fixture-engine', fail, self.review)
            self.assertEqual(len(calls), 1)

    def test_color_ratios_must_sum_to_100_and_exclude_background(self):
        for error in ('sum', 'background', 'duplicate'):
            analysis = analysis_fixture()
            if error == 'sum': analysis['style']['color']['proportions'][0]['percent'] = 20
            if error == 'background': analysis['style']['color']['basis'] = 'whole-image'
            if error == 'duplicate': analysis['style']['color']['proportions'][0]['color'] = '银色'
            with self.assertRaises(ValueError): create_preset('错误占比', self.preset['reference'], analysis)

    def test_excess_blue_fails_even_when_vision_returns_passed(self):
        def bad_review(request):
            result = self.review(request)
            result['checks']['color']['measuredProportions'] = [{'color':'蓝色','percent':35}, {'color':'银色','percent':35}, {'color':'白色','percent':30}]
            return result
        result = generate_one({'name':'宝箱', 'subject':'长方体宝箱'}, self.preset, self.root/'blue-too-large',
            'fixture-engine', self.generator, bad_review)
        self.assertEqual(result['status'], 'failed-review'); self.assertEqual(result['attempts'], 3)

    def test_independent_blue_area_catches_visual_model_false_pass(self):
        from PIL import ImageDraw
        image = Image.new('RGB',(100,100),'white')
        draw=ImageDraw.Draw(image); draw.rectangle((10,10,89,89),fill='#AAAAAA')
        draw.rectangle((10,10,49,89),fill='#0077FF')
        path=self.root/'excess-blue.png';image.save(path)
        review=self.review({'style':self.preset['style']})
        review.update(styleSha256=self.preset['styleSha256'], imageSha256=hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertFalse(validate_review(review,self.preset,path))
        self.assertGreater(review['checks']['color']['pixelCoverage']['bluePercent'],40)

    def test_blue_area_check_does_not_assume_colored_background_is_subject(self):
        from color_coverage import blue_coverage
        Image.new('RGB',(32,32),'#0066FF').save(self.root/'blue-background.png')
        self.assertFalse(blue_coverage(self.root/'blue-background.png')['supported'])

    def test_known_preflight_failure_can_resume_without_duplicate_image_submission(self):
        def preflight(request): raise GatewayCallError('模型列表查询失败；未提交', 'not-submitted')
        folder=self.root/'preflight'
        with self.assertRaises(GatewayCallError):
            generate_one({'name':'宝箱','subject':'长方体宝箱'}, self.preset, folder, 'fixture-engine', preflight, self.review)
        self.assertFalse((folder/'attempt-0/submitted.json').exists())
        self.assertTrue((folder/'attempt-0/preflight-failure-0.json').exists())
        result=generate_one({'name':'宝箱','subject':'长方体宝箱'}, self.preset, folder, 'fixture-engine', self.generator, self.review)
        self.assertEqual(result['attempts'],1)

    def test_legacy_single_icon_input_is_accepted(self):
        from icon_series import prepare
        file=self.root/'legacy.json'
        file.write_text(json.dumps({'reference':str(self.reference), 'subject':'长方体宝箱',
            'material':'银色金属', 'rendering':'高光3D', 'negative':'无多余物体'}),encoding='utf-8')
        with patch('icon_style.analyze_reference',side_effect=analysis_fixture): result=prepare(file,self.root/'legacy')
        self.assertEqual(result['subjects'][0]['subject'],'长方体宝箱')
        self.assertTrue((self.root/'legacy/系列提示词.md').exists())
        self.assertFalse(result['generationQuestion']['presented'])
        self.assertFalse((self.root/'legacy/单枚图标/提示词.md').exists())
        from icon_series import single_prompt
        self.assertIn('长方体宝箱', single_prompt(self.root/'legacy', '单枚图标'))
        with self.assertRaisesRegex(ValueError, '没有主体'): single_prompt(self.root/'legacy', '不存在')

    def test_preparing_an_existing_series_requires_a_new_question_and_blocks_gateway(self):
        from icon_series import prepare, generate_series
        file=self.root/'input.json'
        file.write_text(json.dumps({'reference':str(self.reference),'subject':'长方体宝箱','analysisSupplement':analysis_fixture()}),encoding='utf-8')
        folder=self.root/'series'
        first=prepare(file,folder)
        first['generationQuestion']['presented']=True
        first['generationMethod']={'mode':'assistant','sourceUtterance':'1','questionId':first['generationQuestion']['id']}
        (folder/'系列状态.json').write_text(json.dumps(first),encoding='utf-8')
        second=prepare(file,folder)
        self.assertNotEqual(first['generationQuestion']['id'],second['generationQuestion']['id'])
        self.assertFalse(second['generationQuestion']['presented'])
        with patch('icon_series.gateway_call') as gateway:
            with self.assertRaisesRegex(ValueError,'强制提问'): generate_series(folder)
            gateway.assert_not_called()

    def test_opaque_checkerboard_cannot_pass_a_transparent_preset(self):
        analysis=analysis_fixture();analysis['style']['background']='透明PNG，无实体背景'
        preset=create_preset('透明版本',self.preset['reference'],analysis)
        result=generate_one({'name':'宝箱','subject':'长方体宝箱'},preset,self.root/'opaque-result',
            'fixture-engine',self.generator,self.review)
        self.assertEqual(result['status'],'failed-review');self.assertEqual(result['attempts'],3)

    def test_retry_cannot_change_locked_style(self):
        review = {'retry': {'subject': '长方体宝箱', 'negative_auto': [], 'material': '木材'}}
        with self.assertRaisesRegex(ValueError, '仅可修正'): retry_payload({'subject': '宝箱'}, self.preset, review, 0)
        with self.assertRaisesRegex(ValueError, '最多2次'): retry_payload({'subject': '宝箱'}, self.preset, review, 2)


if __name__ == '__main__': unittest.main()
