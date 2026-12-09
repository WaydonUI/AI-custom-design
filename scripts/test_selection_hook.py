"""Offline checks for workflow transitions; no generation or external writes."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import delivery_support as delivery
import selection_hook as hook
import workflow
from PIL import Image
from compose_starters import compose_starters
from compose_template import compose


def selected(starter=None, layout='non-h5'):
    cfg = {'designTarget':'h5-client', 'referenceLayout':layout,
           'customizationLevel':'normal',
           'selection':{'banner':'B2', 'game':'G3', 'platform':'不使用'}}
    delivery.confirm_field(cfg, Path('.'), 'initialSelection', '普通定制，B2，G3，平台不使用')
    if starter:
        cfg['selection']['starter'] = starter
        delivery.confirm_field(cfg, Path('.'), 'starterSelection', '选择'+starter)
    return cfg


class SelectionHookTests(unittest.TestCase):
    def direct(self, **source):
        return {'workflowMode': 'reference-direct', 'designTarget': 'h5-client',
                'designInput': {'sourceUtterance': '结合这个参考或配色制作首页', **source}}

    def test_direct_input_proceeds_without_selections_or_confirmations(self):
        for source in ({'references': ['desktop.png']}, {'palette': {'primary': '#7755FF'}},
                       {'paletteDescription': '黑金'}):
            cfg = self.direct(**source)
            cfg['referenceLayout'] = 'non-h5'
            for stage in ('continue', 'prototype', 'page'):
                self.assertTrue(hook.check_selection(cfg, stage)['ok'])
            self.assertNotIn('confirmations', cfg)

    def test_direct_missing_or_invalid_input_and_wrong_target_are_blocked(self):
        for source in ({}, {'paletteDescription': '  '}, {'references': 'image.png'},
                       {'palette': {'primary': 'purple'}}, {'sourceUtterance': ''}):
            self.assertFalse(hook.check_selection(self.direct(**source), 'page')['ok'])
        cfg = self.direct(paletteDescription='蓝紫')
        cfg['designTarget'] = 'desktop'
        self.assertFalse(hook.check_selection(cfg, 'page')['ok'])

    def test_direct_native_composer_requires_ai_module_ids_only(self):
        cfg = self.direct(paletteDescription='蓝紫')
        with self.assertRaises(ValueError):
            hook.require_selection(cfg, 'prototype', native=True)
        cfg['selection'] = {'banner': 'B2', 'game': 'G3', 'platform': '不使用', 'starter': 'A'}
        self.assertTrue(hook.require_selection(cfg, 'prototype', native=True)['ok'])
        self.assertNotIn('confirmations', cfg)

    def ready_prompts(self, cfg, root):
        cfg['promptVariants'] = {}
        for starter in hook.prompt_starters(cfg):
            filename = starter + '.md'
            (root / filename).write_text('完整首页提示词，未登录与已登录分节', encoding='utf-8')
            cfg['promptVariants'][starter] = filename
        cfg['promptsPresented'] = True
        cfg['generationQuestion'] = {'id':'fixture-question','text':hook.GENERATION_QUESTION,'presented':True}
        cfg['generationMethod'] = {'mode': 'assistant', 'sourceUtterance': '由当前助手生成','questionId':'fixture-question'}
        cfg['promptVariant'] = hook.prompt_starters(cfg)[0]

    def test_layout_routes_to_one_custom_or_all_four_default_prompts(self):
        for layout, expected in (('h5', ['custom']), ('non-h5', list('ABCD')),
                                 ('unclear', list('ABCD')), ('none', list('ABCD'))):
            cfg = self.direct(references=['reference.png'])
            cfg['referenceLayout'] = layout
            self.assertEqual(hook.check_selection(cfg)['promptStarters'], expected)

    def test_direct_generation_requires_complete_prompts_and_owner_method(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for layout in ('h5', 'non-h5'):
                cfg = self.direct(references=['reference.png'])
                cfg['referenceLayout'] = layout
                with self.assertRaises(ValueError): hook.require_direct_generation(cfg, root)
                self.ready_prompts(cfg, root)
                hook.require_direct_generation(cfg, root)
                cfg['promptsPresented'] = False
                with self.assertRaises(ValueError): hook.require_direct_generation(cfg, root)
                cfg['promptsPresented'] = True
                for mode in ('owner-platform', 'prompt-only', None):
                    cfg['generationMethod']['mode'] = mode
                    with self.assertRaises(ValueError): hook.require_direct_generation(cfg, root)
                cfg['generationMethod']['mode'] = 'assistant'
                cfg['generationMethod']['sourceUtterance'] = ''
                with self.assertRaises(ValueError): hook.require_direct_generation(cfg, root)

    def test_team_default_never_skips_question_even_when_enabled(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg = self.direct(references=['reference.png'])
            cfg['referenceLayout'] = 'h5'
            self.ready_prompts(cfg, root)
            cfg['generationMethod'] = {'mode': 'assistant', 'source': 'team-default'}
            with patch.object(hook, 'SETTINGS', root / 'missing.json'):
                with self.assertRaisesRegex(ValueError, '本轮'):
                    hook.require_direct_generation(cfg, root)
                (root / 'team-settings.json').write_text('{"defaultGenerationMethod": null}', encoding='utf-8')
                with self.assertRaises(ValueError): hook.require_direct_generation(cfg, root)
                (root / 'team-settings.json').write_text('{"defaultGenerationMethod": "assistant"}', encoding='utf-8')
                with self.assertRaises(ValueError): hook.require_direct_generation(cfg, root)
                cfg['generationMethod'] = {'mode': 'owner-platform', 'source': 'team-default'}
                with self.assertRaises(ValueError): hook.require_direct_generation(cfg, root)

    def test_shipped_team_settings_keep_asking_by_default(self):
        self.assertIsNone(hook.team_settings().get('defaultGenerationMethod'))

    def test_old_reply_explicit_generation_and_missing_display_cannot_replace_question(self):
        for method in ({'mode':'assistant','sourceUtterance':'直接由AI生成'},
                       {'mode':'assistant','sourceUtterance':'1','questionId':'old-question'}):
            cfg={'generationQuestion':{'id':'new-question','text':hook.GENERATION_QUESTION,'presented':True},'generationMethod':method}
            with self.assertRaises(ValueError): hook.require_generation_choice(cfg)
        cfg={'generationQuestion':{'id':'new-question','text':hook.GENERATION_QUESTION,'presented':False},
             'generationMethod':{'mode':'assistant','sourceUtterance':'1','questionId':'new-question'}}
        with self.assertRaises(ValueError): hook.require_generation_choice(cfg)
        cfg['generationQuestion']['presented']=True
        self.assertEqual(hook.require_generation_choice(cfg)['mode'],'assistant')

    def test_direct_legacy_page_and_icon_entrypoints_stop_before_work_when_unanswered(self):
        for entry in (lambda cfg:workflow.page(cfg,Path('.'),Path('.'),True),
                      lambda cfg:workflow.icons(cfg,Path('.'),Path('.'),'remaining',True)):
            with patch.object(workflow,'load_image') as load,patch.object(workflow,'paid') as paid:
                with self.assertRaisesRegex(ValueError,'强制提问'): entry({'generationMethod':{'mode':'assistant','sourceUtterance':'生成'}})
                load.assert_not_called();paid.assert_not_called()

    def test_direct_page_does_not_generate_before_method_choice(self):
        cfg = self.direct(paletteDescription='黑金')
        with patch.object(workflow, 'load_image') as load, patch.object(workflow, 'paid') as paid:
            with self.assertRaises(ValueError): workflow.page(cfg, Path('.'), Path('.'), True)
            load.assert_not_called()
            paid.assert_not_called()

    def test_missing_one_default_prompt_or_missing_file_blocks_generation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg = self.direct(paletteDescription='黑金')
            self.ready_prompts(cfg, root)
            del cfg['promptVariants']['D']
            with self.assertRaises(ValueError): hook.require_direct_generation(cfg, root)
            self.ready_prompts(cfg, root)
            (root / 'A.md').write_text('', encoding='utf-8')
            with self.assertRaises(ValueError): hook.require_direct_generation(cfg, root)

    def test_direct_page_reaches_generation_without_analysis_or_account_confirmation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            Image.new('RGB', (750, 1334), 'white').save(root / 'prototype.png')
            cfg = self.direct(paletteDescription='蓝紫')
            self.ready_prompts(cfg, root)
            cfg.update(prototype='prototype.png', locale='zh-Hans',
                       referencePrompt='analysis.md', accountDefault=True,
                       authState='loggedIn', authTemplate={'topbar': ['Logo', '账户'],
                       'midnav': ['优惠'], 'bottomnav': ['首页', '我的'], 'account': '示例账户，隐藏余额'},
                       colors={key: '#7755FF' for key, _ in delivery.COLOR_ROLES},
                       prompt='蓝紫配色，简洁圆角图形', useAnalysis=True,
                       h5VisualPrompt='深紫H5界面，Banner内放卡通插画')
            with patch.object(delivery, 'require_confirmation') as confirmation, \
                 patch.object(workflow, 'analyze', return_value={'prompt': '中心斜放桌面设备与右侧聊天栏'}) as analysis, \
                 patch.object(workflow, 'paid', side_effect=RuntimeError('offline generation boundary')) as paid:
                with self.assertRaisesRegex(RuntimeError, 'offline generation boundary'):
                    workflow.page(cfg, root, root / 'out', True)
                confirmation.assert_not_called()
                analysis.assert_called_once()
                paid.assert_called_once()
                actual_prompt = paid.call_args.args[2]['prompt']
                self.assertIn(cfg['h5VisualPrompt'], actual_prompt)
                self.assertNotIn('中心斜放桌面设备与右侧聊天栏', actual_prompt)

    def test_reference_confirmation_cannot_replace_selection(self):
        cfg={'referencePrompt':'reference.md','confirmations':{'referencePrompt':{'status':'confirmed'}}}
        result=hook.check_selection(cfg)
        self.assertFalse(result['ok'])
        self.assertEqual(result['nextStage'],'initial-selection')
        self.assertEqual(len(result['errors']),5)

    def test_extraction_reports_missing_without_authorizing_continuation(self):
        result=hook.check_selection({},'extract')
        self.assertTrue(result['ok'])
        self.assertFalse(result['selectionReady'])
        self.assertFalse(hook.check_selection({})['ok'])

    def test_confirming_incomplete_choices_is_rejected(self):
        with self.assertRaises(ValueError):
            delivery.confirm_field({},Path('.'),'initialSelection','确认')

    def test_candidates_allowed_but_page_waits_for_starter_choice(self):
        cfg=selected()
        self.assertTrue(hook.check_selection(cfg,'prototype')['ok'])
        self.assertEqual(hook.check_selection(cfg,'page')['nextStage'],'starter-selection')
        cfg['selection']['starter']='A'
        self.assertFalse(hook.check_selection(cfg,'page')['ok'])
        delivery.confirm_field(cfg,Path('.'),'starterSelection','选A')
        self.assertTrue(hook.check_selection(cfg,'page')['ok'])

    def test_all_levels_use_same_h5_starter_gate(self):
        for level in ('normal','advanced','comprehensive'):
            cfg=selected()
            cfg['customizationLevel']=level
            delivery.confirm_field(cfg,Path('.'),'initialSelection','选择'+level+'，B2，G3，平台不使用')
            self.assertFalse(hook.check_selection(cfg,'page')['ok'])

    def test_changed_style_invalidates_only_initial_selection(self):
        cfg=selected('B')
        cfg['selection']['game']='G4'
        self.assertFalse(hook.check_selection(cfg,'page')['ok'])
        delivery.confirm_field(cfg,Path('.'),'initialSelection','游戏改G4，其余沿用')
        self.assertTrue(hook.check_selection(cfg,'page')['ok'])
        cfg['selection']['starter']='C'
        self.assertFalse(hook.check_selection(cfg,'page')['ok'])

    def test_later_modules_do_not_invalidate_initial_choices(self):
        cfg=selected('A')
        cfg['selection']['sidebar']='S2'
        cfg['additionalModules']=['search']
        self.assertTrue(hook.check_selection(cfg,'page')['ok'])

    def test_desktop_or_unclear_cannot_use_custom(self):
        for layout in ('non-h5','unclear','none'):
            cfg=selected(layout=layout)
            cfg['selection']['starter']='custom'
            with self.assertRaises(ValueError):
                delivery.confirm_field(cfg,Path('.'),'starterSelection','自定义')
            self.assertFalse(hook.check_selection(cfg,'prototype')['ok'])
        self.assertTrue(hook.check_selection(selected('custom','h5'),'page')['ok'])

    def test_target_change_and_fake_confirmation_are_rejected(self):
        cfg=selected('A')
        cfg['designTarget']='desktop'
        self.assertFalse(hook.check_selection(cfg,'page')['ok'])
        cfg=selected('A')
        cfg['confirmations']['initialSelection']['utterance']=''
        self.assertFalse(hook.check_selection(cfg,'page')['ok'])

    def test_explicit_custom_style_never_enters_fixed_composer(self):
        cfg=selected('custom','h5')
        cfg['selection']['banner']='参考图'
        delivery.confirm_field(cfg,Path('.'),'initialSelection','Banner沿用参考图')
        self.assertTrue(hook.check_selection(cfg,'page')['ok'])
        with self.assertRaises(ValueError): hook.require_selection(cfg,'prototype',native=True)

    def test_page_blocked_before_loading_assets_or_gateway(self):
        with patch.object(workflow,'load_image') as load, patch.object(workflow,'paid') as paid:
            with self.assertRaises(ValueError): workflow.page({},Path('.'),Path('.'),True)
            load.assert_not_called()
            paid.assert_not_called()

    def test_composers_do_not_create_output_for_missing_choices(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            job=root/'job.json'
            for cfg in ({'output':'out'}, {'selection':{},'output':'out'}):
                job.write_text(json.dumps(cfg),encoding='utf-8')
                for action in (compose_starters,compose):
                    with self.assertRaises(ValueError): action(job)
                    self.assertFalse((root/'out').exists())

    def test_cli_starter_override_cannot_bypass_confirmation(self):
        with tempfile.TemporaryDirectory() as folder:
            job=Path(folder)/'job.json'
            job.write_text(json.dumps(selected('A')),encoding='utf-8')
            with self.assertRaises(ValueError): compose_starters(job,'B')
            self.assertFalse((Path(folder)/'template').exists())

    def test_cli_exit_status(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'job.json'
            for cfg, expected in (({},2),(selected('A'),0)):
                path.write_text(json.dumps(cfg),encoding='utf-8')
                result=subprocess.run([sys.executable,'-X','utf8',hook.__file__,str(path),'--stage','page'],
                                      capture_output=True,text=True,encoding='utf-8')
                self.assertEqual(result.returncode,expected,result.stderr)


if __name__=='__main__': unittest.main()
