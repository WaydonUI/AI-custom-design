import hashlib
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from prompt_guard import validate_document, validate_delivery
from icon_prompt_delivery import format_icon_prompt
from icon_provenance import check_origin, check_color_file
from codex_delivery_hook import handle
from color_prompt_fallback import prepare_game_prompts
from install_codex_hooks import install
from test_icon_style import analysis_fixture
from PIL import Image


def valid_prompt():
    return '# 游戏类型图标提示词\n\n' + format_icon_prompt('宝石蓝与银白材质', '正视，透明PNG', '一枚电竞VS图标，主体完整', '清单外文字或编号，结构断裂')


class QualityGatesTests(unittest.TestCase):
    def test_user_prompt_rejects_internal_audit_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'图标.md'
            for internal in ('styleSha256=abc','蓝色像素检查28.53%','允许误差±6个百分点','网关回执和文件指纹'):
                file.write_text(valid_prompt().replace('宝石蓝与银白材质','宝石蓝与银白材质；'+internal),encoding='utf-8')
                self.assertFalse(validate_document(file)['ok'])

    def test_duplicate_negative_block_is_rejected_and_separate_block_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'图标.md'
            text=valid_prompt()
            negative=text.split('**负面提示词：**')[1].strip()
            for duplicate in ('负面要求：'+negative,negative):
                file.write_text(text.replace('**负面提示词：**',duplicate+'\n\n**负面提示词：**'),encoding='utf-8')
                report=validate_document(file)
                self.assertTrue(any('负面内容重复' in error for error in report['errors']))
            file.write_text(text,encoding='utf-8')
            self.assertTrue(validate_document(file)['ok'])

    def test_missing_empty_and_reordered_sections_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / '图标.md'
            for text in ['# 游戏类型图标\n生成13个图标', valid_prompt().replace('宝石蓝与银白材质', ''),
                         valid_prompt().replace('**材质提示词：**', '**整合版：**')]:
                file.write_text(text, encoding='utf-8')
                self.assertFalse(validate_document(file)['ok'])

    def test_missing_reference_and_symbol_conflict_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / '图标.md'
            file.write_text(valid_prompt() + '\n[参考](missing.png)', encoding='utf-8')
            self.assertFalse(validate_document(file)['ok'])
            file.write_text(valid_prompt().replace('清单外文字或编号', '禁止文字'), encoding='utf-8')
            self.assertFalse(validate_document(file)['ok'])

    def test_image_platform_prompts_reject_vector_output_requirements(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/'游戏类型图标提示词.md'
            for requirement in ('另配套交付13类纯矢量SVG', '交付可编辑SVG路径',
                                'output svg', 'viewBox为0 0 100 76', '输出可编辑矢量路径'):
                file.write_text(valid_prompt().replace('一枚电竞VS图标，主体完整', requirement), encoding='utf-8')
                report = validate_document(file)
                self.assertFalse(report['ok'], requirement)
                self.assertTrue(any('SVG或可编辑路径' in error for error in report['errors']))
            file.write_text(valid_prompt(), encoding='utf-8')
            self.assertTrue(validate_document(file)['ok'])

    def test_vector_only_delivery_uses_separate_local_instructions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); game=root/'游戏类型'; game.mkdir()
            (game/'icon_dtfl_rm_0.svg').write_text('<svg/>',encoding='utf-8')
            self.assertFalse(validate_delivery(root)['ok'])
            note=root/'制作说明/游戏类型SVG制作说明.md'; note.parent.mkdir()
            note.write_text('# 游戏类型SVG本地制作说明\n\n' +
                format_icon_prompt('实色填充', '正视，透明画布', '交付可编辑SVG路径', '路径变形'),encoding='utf-8')
            report=validate_delivery(root)
            self.assertTrue(report['ok'],report['errors'])
            self.assertEqual(report['documents'],[])
            self.assertEqual(len(report['vectorInstructions']),1)
            (game/'icon_dtfl_rm_0.png').write_bytes(b'raster')
            self.assertFalse(validate_delivery(root)['ok'])

    def test_stop_blocks_actual_file_then_accepts_repair(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'AI_CUSTOM_DESIGN_HOOK_STATE_DIR': tmp}):
            root = Path(tmp); payload = {'cwd': tmp, 'session_id': 'test', 'turn_id': 'turn'}
            handle(dict(payload, hook_event_name='UserPromptSubmit'))
            file = root / '游戏类型图标.md'
            file.write_text('# 游戏类型图标｜13 类完整批次\n生成13类', encoding='utf-8')
            final = '已完成 [提示词](' + file.as_posix() + ')'
            self.assertEqual(handle(dict(payload, hook_event_name='Stop', last_assistant_message=final))['decision'], 'block')
            file.write_text(valid_prompt(), encoding='utf-8')
            self.assertEqual(handle(dict(payload, hook_event_name='Stop', last_assistant_message=final)), {})
            file.write_text(file.read_text(encoding='utf-8') + '\n[模板](missing.png)', encoding='utf-8')
            self.assertEqual(handle(dict(payload, hook_event_name='Stop', last_assistant_message=final))['decision'], 'block')

    def test_reading_old_prompt_does_not_block(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'AI_CUSTOM_DESIGN_HOOK_STATE_DIR': tmp}):
            file = Path(tmp) / '游戏类型图标.md'
            file.write_text('# 游戏类型图标｜13 类完整批次\n生成13类', encoding='utf-8')
            os.utime(file, (time.time() - 60, time.time() - 60))
            payload = {'cwd': tmp, 'session_id': 'old'}
            handle(dict(payload, hook_event_name='UserPromptSubmit'))
            self.assertEqual(handle(dict(payload, hook_event_name='Stop', last_assistant_message='排查 [文件](' + file.as_posix() + ')')), {})

    def test_color_source_requires_engine_and_original_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / 'original.png'; source.write_bytes(b'engine-original')
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            item = {'key': 'game:popular:default', 'generationEvidence': {'source': source.name, 'sourceFingerprint': digest, 'route': 'local-drawing'}}
            self.assertTrue(check_origin(item, root))
            receipt = root / 'receipt.json'
            receipt.write_text(json.dumps({'result': {'imageSha256': digest, 'modelCheck': {'model': 'image-engine', 'source': 'user-gateway'}}}), encoding='utf-8')
            item['generationEvidence'].update(route='gateway', receipt=receipt.name)
            self.assertEqual(check_origin(item, root), [])
            source.write_bytes(b'changed-original')
            self.assertTrue(check_origin(item, root))

    def test_color_file_without_origin_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / '游戏类型/icon_dtfl_rm_0.png'; file.parent.mkdir(); file.write_bytes(b'local-drawing')
            self.assertTrue(check_color_file(file))

    def test_no_engine_fallback_only_produces_gray_references_and_prompts(self):
        with tempfile.TemporaryDirectory() as tmp:
            Image.new('RGB', (32,32), '#CCE0FA').save(Path(tmp)/'reference.png')
            cfg = {'gameIconStyle': 'color', 'reference': 'reference.png'}
            with patch('icon_style.analyze_reference', side_effect=analysis_fixture):
                result = prepare_game_prompts(cfg, Path(tmp), '用户网关没有图片模型')
            root = Path(result['directory'])
            self.assertEqual(result['status'], 'awaiting-owner-generation')
            self.assertFalse(result['colorIconsGenerated'])
            self.assertTrue(validate_document(root / 'AI生图提示词/游戏类型图标提示词.md')['ok'])
            self.assertEqual(len(list((root / '参考资料/语义模板').glob('*.png'))), 13)
            prompt=(root/'AI生图提示词/游戏类型图标提示词.md').read_text(encoding='utf-8')
            self.assertNotIn('SVG',prompt)
            self.assertIn('输出PNG图标素材板',prompt)
            self.assertFalse((root / '游戏类型').exists())

    def test_hook_install_is_idempotent_and_preserves_other_hooks(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'hooks.json'
            file.write_text(json.dumps({'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'existing'}]}]}}), encoding='utf-8')
            install(file); install(file)
            data = json.loads(file.read_text(encoding='utf-8'))
            self.assertEqual(len(data['hooks']['Stop']), 2)
            self.assertEqual(data['hooks']['Stop'][0]['hooks'][0]['command'], 'existing')


if __name__ == '__main__': unittest.main()
