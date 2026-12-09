import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import workflow
from codex_delivery_hook import handle
from test_icon_style import analysis_fixture
from PIL import Image


def answered(mode='assistant'):
    return {'generationQuestion':{'id':'fixture-question','text':'你希望怎样生成？','presented':True},
            'generationMethod':{'mode':mode,'sourceUtterance':'本轮选择 '+mode,'questionId':'fixture-question'}}


class GatewayWorkflowTests(unittest.TestCase):
    def test_run_flag_and_old_assistant_choice_cannot_skip_the_question(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'job.json'
            file.write_text(json.dumps({'generationMethod':{'mode':'assistant','sourceUtterance':'直接生成'}}),encoding='utf-8')
            for action in ('page','icons'):
                for flag in ([],['--run']):
                    with patch.object(sys,'argv',['workflow.py',action,str(file),*flag]), \
                         patch.object(workflow,'bridge') as gateway,patch.object(workflow,'icons') as icons:
                        with self.assertRaisesRegex(ValueError,'强制提问'): workflow.main()
                        gateway.assert_not_called();icons.assert_not_called()

    def test_gateway_discovery_runs_without_waiting_for_run_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            Image.new('RGB', (32,32), '#CCE0FA').save(Path(tmp)/'reference.png')
            file = Path(tmp) / 'job.json'
            file.write_text(json.dumps({'reference':'reference.png', 'iconStyleReferences':{'game':{'image':'reference.png', 'analysisSupplement':analysis_fixture()}}, 'gameIconStyle': 'color', **answered()}), encoding='utf-8')
            with patch.object(sys, 'argv', ['workflow.py', 'icons', str(file)]), \
                 patch.object(workflow, 'bridge', return_value={'imageModels': ['gpt-image-2.5-flare']}) as gateway, \
                 patch.object(workflow, 'icons', return_value={'planned': True}) as icons:
                self.assertTrue(workflow.main()['planned'])
                gateway.assert_called_once_with('gateway-status')
                self.assertEqual(icons.call_args.args[0]['model'], 'gpt-image-2.5-flare')

    def test_no_engine_returns_prompts_and_never_calls_color_production(self):
        with tempfile.TemporaryDirectory() as tmp:
            Image.new('RGB', (32,32), '#CCE0FA').save(Path(tmp)/'reference.png')
            file = Path(tmp) / 'job.json'
            file.write_text(json.dumps({'reference':'reference.png', 'iconStyleReferences':{'game':{'image':'reference.png', 'analysisSupplement':analysis_fixture()}}, 'gameIconStyle': 'color', **answered()}), encoding='utf-8')
            with patch.object(sys, 'argv', ['workflow.py', 'icons', str(file), '--run']), \
                 patch.object(workflow, 'bridge', return_value={'imageModels': []}) as gateway, \
                 patch.object(workflow, 'icons', side_effect=AssertionError('Must not draw color icons')):
                result = workflow.main()
                self.assertFalse(result['colorIconsGenerated'])
                self.assertEqual(result['status'], 'awaiting-owner-generation')
                gateway.assert_called_once_with('gateway-status')

    def test_owner_platform_choice_does_not_call_gateway(self):
        with tempfile.TemporaryDirectory() as tmp:
            Image.new('RGB', (32,32), '#CCE0FA').save(Path(tmp)/'reference.png')
            file = Path(tmp) / 'job.json'
            file.write_text(json.dumps({'reference':'reference.png', 'iconStyleReferences':{'game':{'image':'reference.png', 'analysisSupplement':analysis_fixture()}}, 'gameIconStyle': 'color', **answered('owner-platform')}), encoding='utf-8')
            with patch.object(sys, 'argv', ['workflow.py', 'icons', str(file), '--run']), \
                 patch.object(workflow, 'bridge', side_effect=AssertionError('Must retain owner platform')):
                self.assertFalse(workflow.main()['colorIconsGenerated'])

    def test_stop_blocks_drawn_color_icons_even_when_prompt_format_is_fixed(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'AI_CUSTOM_DESIGN_HOOK_STATE_DIR': tmp}):
            root = Path(tmp)
            payload = {'cwd': tmp, 'session_id': 'color', 'turn_id': 'turn'}
            handle(dict(payload, hook_event_name='UserPromptSubmit'))
            folder = root / '游戏类型'; folder.mkdir()
            (folder / 'icon_dtfl_rm_0.png').write_bytes(b'locally-drawn-fixture')
            result = handle(dict(payload, hook_event_name='Stop', last_assistant_message='已完成彩色图标 [交付包](' + root.as_posix() + ')'))
            self.assertEqual(result['decision'], 'block')
            self.assertIn('生图来源', result['reason'])


    def test_navigation_fallback_preserves_requested_scope_and_both_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            Image.new('RGB', (32,32), '#CCE0FA').save(Path(tmp)/'reference.png')
            file = Path(tmp) / 'job.json'
            file.write_text(json.dumps({'reference':'reference.png', 'iconStyleReferences':{'bottom':{'image':'reference.png', 'analysisSupplement':analysis_fixture()}}, 'gameIconStyle': 'monochrome', 'colorIconModules': ['bottom'],
                'requestedModules': ['bottom'], 'icons': {'bottom': {'ids': ['home']}},
                **answered()}), encoding='utf-8')
            with patch.object(sys, 'argv', ['workflow.py', 'icons', str(file), '--run']), \
                 patch.object(workflow, 'bridge', return_value={'imageModels': []}):
                result = workflow.main()
                templates = list((Path(result['directory']) / '参考资料/语义模板').glob('*.png'))
                self.assertEqual(len(templates), 2)
                self.assertFalse(result['colorIconsGenerated'])

if __name__ == '__main__': unittest.main()
