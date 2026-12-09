"""One reference -> one locked preset -> subject-only generation, QA and two retries."""
import argparse
import hashlib
import json
from pathlib import Path
from icon_style import (prepare_preset, load_preset, compose_prompt, submission_prompt, gateway_call, image_data,
    validate_review, retry_payload, require_text, negative_list, NEGATIVE_FIXED, CONSTRAINTS, prompt_uses_style, GatewayCallError)
from selection_hook import new_generation_question, require_generation_choice


def save(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8'); temporary.replace(path)


def prepare(input_file, output):
    input_file = Path(input_file).resolve(); output = Path(output).resolve()
    payload = json.loads(input_file.read_text(encoding='utf-8-sig'))
    subjects = payload.get('subjects')
    if subjects is None and payload.get('subject'):
        subjects = [{'name': payload.get('name', '单枚图标'), 'subject': payload['subject'],
                     'negative': payload.get('negative', ''), 'negative_auto': payload.get('negative_auto', [])}]
    if not isinstance(subjects, list) or not subjects: raise ValueError('请询问用户需要的目标主体，不能自行假设')
    names = []
    for entry in subjects:
        name = require_text(entry.get('name'), '目标主体名称')
        if name in names or any(ch in name for ch in '/\\:') or name in ('.', '..'): raise ValueError('目标主体名称须唯一且不能含路径字符')
        names.append(name); require_text(entry.get('subject'), '目标主体的具体造型')
    output.mkdir(parents=True, exist_ok=True)
    existing = output/'系列状态.json'
    if existing.is_file():
        prior = json.loads(existing.read_text(encoding='utf-8-sig'))
        if prior['subjects'] != subjects: raise ValueError('系列主体输入已变化，使用新工作目录')
    preset = prepare_preset(dict(payload, subject=subjects[0]['subject']), output/'风格预设.json', input_file.parent)
    # One shared prompt plus a subject list; full per-icon prompts are produced only on request.
    (output/'系列提示词.md').write_text(series_prompt(subjects, preset), encoding='utf-8')
    status = {'status': 'awaiting-generation', 'preset': '风格预设.json', 'styleSha256': preset['styleSha256'],
        'subjects': subjects, 'model': payload.get('model'), 'input': str(input_file), 'maxRetries': 2,
        'generationQuestion': new_generation_question()}
    existing = output/'系列状态.json'
    if existing.is_file():
        prior = json.loads(existing.read_text(encoding='utf-8-sig'))
        if prior['subjects'] != subjects or prior['styleSha256'] != preset['styleSha256']:
            raise ValueError('系列输入已变化，使用新工作目录，不能覆盖原生图记录')
        prior['generationQuestion'] = new_generation_question()
        save(existing, prior)
        return prior
    save(existing, status)
    return status


PLACEHOLDER = '【替换为下方主体清单中的一项】'


def series_prompt(subjects, preset):
    shared = compose_prompt({'subject': PLACEHOLDER}, preset)
    rows = []
    for entry in subjects:
        extra = negative_list(entry.get('negative_auto')) + negative_list(entry.get('negative'))
        rows.append('- **' + entry['name'] + '**：' + entry['subject'] + ('（额外禁项：' + '；'.join(extra) + '）' if extra else ''))
    return ('# 系列图标提示词\n\n复制「整合版」，把' + PLACEHOLDER + '换成要生成的主体；平台有负面提示词栏时单独粘贴「负面提示词」，单输入框平台将该段接在整合版后一次，'
            '有额外禁项的主体把禁项接在负面要求后。需要某一枚的完整提示词时告诉AI即可。\n\n'
            + shared + '\n\n## 主体清单\n\n' + '\n'.join(rows) + '\n')


def single_prompt(output, name):
    """Full four-section prompt for one subject, provided only when the user asks."""
    output = Path(output)
    status = json.loads((output/'系列状态.json').read_text(encoding='utf-8-sig'))
    entry = next((item for item in status['subjects'] if item['name'] == name), None)
    if entry is None: raise ValueError('系列中没有主体：' + name)
    preset = load_preset(output/status['preset'])
    return '# ' + name + '图标提示词\n\n' + compose_prompt(entry, preset) + '\n'


def generate_one(entry, preset, folder, model, generate=None, review=None):
    generate = generate or (lambda request: gateway_call('image', request))
    review = review or (lambda request: gateway_call('review-icon', request))
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True); payload = dict(entry)
    identity = folder/'input.json'
    if identity.is_file() and json.loads(identity.read_text(encoding='utf-8-sig')) != entry:
        raise ValueError('主体输入已变化，请使用新系列工作目录')
    if not identity.is_file(): save(identity, entry)
    for attempt in range(3):
        prompt = compose_prompt(payload, preset)
        stage = folder/f'attempt-{attempt}'; stage.mkdir(parents=True, exist_ok=True)
        original = stage/'original.png'; receipt = stage/'receipt.json'
        request = {'prompt': submission_prompt(prompt),
            'width': 1024, 'height': 1024, 'requiresExactSize': True, 'imageModel': model, 'dest': str(original.resolve())}
        if '透明' in preset['style']['background'] and model.startswith('gpt-image-'):
            request.update(background='transparent', outputFormat='png')
        # Style was extracted once. Use text-to-image so the source object's geometry
        # cannot become an edit canvas and override the target subject.
        if not receipt.is_file():
            with (stage/'submitted.json').open('x', encoding='utf-8') as lock: json.dump(request, lock, ensure_ascii=False)
            (stage/'提示词.md').write_text('# ' + entry['name'] + '图标提示词\n\n' + prompt + '\n', encoding='utf-8')
            try:
                result = generate(request)  # Unknown/failed upstream request NEVER retries.
            except GatewayCallError as error:
                if error.submission_state == 'not-submitted':
                    count = len(list(stage.glob('preflight-failure-*.json')))
                    (stage/'submitted.json').replace(stage/f'preflight-failure-{count}.json')
                raise
            save(receipt, result)
        result = json.loads(receipt.read_text(encoding='utf-8-sig'))
        stored_request = json.loads((stage/'submitted.json').read_text(encoding='utf-8-sig'))
        if not prompt_uses_style(stored_request['prompt'], preset['style']):
            raise ValueError('原请求未使用本次锁定风格，不能复用回执')
        if stored_request.get('reference') != request.get('reference') or stored_request['imageModel'] != model:
            raise ValueError('原请求参考图或模型已变化，不能复用回执')
        # A previous attempt retains its actual prompt even when a later QA policy is stricter.
        payload['subject'] = stored_request['prompt'].split('主体：', 1)[1].split('\n\n渲染方式：', 1)[0]
        if result.get('sizeError'): raise ValueError(result['sizeError'])
        if result.get('imageSha256') != hashlib.sha256(original.read_bytes()).hexdigest(): raise ValueError('生图回执与原图不符')
        if result.get('modelCheck', {}).get('model') != model or result.get('modelCheck', {}).get('source') != 'user-gateway': raise ValueError('缺少用户网关模型检查回执')
        _, image = image_data(original)
        checkfile = stage/'验收.json'
        if checkfile.is_file(): checked = json.loads(checkfile.read_text(encoding='utf-8-sig'))
        else:
            checked = review({'image': image, 'subject': entry['subject'], 'executionSubject': payload['subject'], 'style': preset['style'],
                'negative_auto': [row['negative'] for row in preset['transferability']['removed']] + negative_list(payload.get('negative_auto')),
                'fixed_constraints': CONSTRAINTS + NEGATIVE_FIXED, 'imageFacts': image_data(original)[0]})
            checked.update(styleSha256=preset['styleSha256'], imageSha256=hashlib.sha256(original.read_bytes()).hexdigest())
            save(checkfile, checked)
        passed = validate_review(checked, preset, original)
        save(checkfile, checked)
        if passed:
            save(folder/'结果.json', {'status': 'passed', 'attempts': attempt+1,
                'image': original.relative_to(folder).as_posix(), 'review': checkfile.relative_to(folder).as_posix(),
                'styleSha256': preset['styleSha256'], 'imageSha256': checked['imageSha256']})
            return {'name': entry['name'], 'status': 'passed', 'attempts': attempt+1, 'image': str(original.resolve())}
        if attempt < 2: payload = retry_payload(payload, preset, checked, attempt)
    failed = {'name': entry['name'], 'status': 'failed-review', 'attempts': 3}
    save(folder/'结果.json', failed)
    return failed


def generate_series(output):
    output = Path(output).resolve(); status = json.loads((output/'系列状态.json').read_text(encoding='utf-8-sig'))
    require_generation_choice(status, assistant_only=True)
    preset = load_preset(output/'风格预设.json')
    gateway = gateway_call('gateway-status', {})
    candidates = [status.get('model')] if status.get('model') else ['gpt-image-2.5-sunburst', 'gpt-image-2.5-flare', 'gpt-image-2']
    model = next((name for name in candidates if name in gateway['imageModels']), None)
    if not model:
        status.update(status='awaiting-owner-generation', reason='用户网关无可用的所选生图引擎；提供中文提示词与真实风格参考，去第三方平台生成后回传')
        save(output/'系列状态.json', status); return status
    results = []
    for entry in status['subjects']: results.append(generate_one(entry, preset, output/entry['name'], model))
    status.update(status='passed' if all(item['status'] == 'passed' for item in results) else 'failed-review', results=results, model=model)
    save(output/'系列状态.json', status)
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__); sub = parser.add_subparsers(dest='action', required=True)
    prep = sub.add_parser('prepare'); prep.add_argument('--input', required=True); prep.add_argument('--output', required=True)
    gen = sub.add_parser('generate'); gen.add_argument('--output', required=True)
    one = sub.add_parser('prompt', help='用户要求时输出某一枚的完整四段提示词')
    one.add_argument('--output', required=True); one.add_argument('--name', required=True)
    args = parser.parse_args()
    try:
        if args.action == 'prompt':
            print(single_prompt(args.output, args.name)); return
        result = prepare(args.input, args.output) if args.action == 'prepare' else generate_series(args.output)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, FileExistsError) as error: parser.exit(1, str(error) + '\n')


if __name__ == '__main__': main()
