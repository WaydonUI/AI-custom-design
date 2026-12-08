"""Build a numbered upload package for owners who generate on their own platform.

Files are named in the order they are used, so a beginner never has to work out
which picture or prompt goes where:

    0-先看我.txt
    1-上传-布局图.png          (corrected layout reference when one exists)
    2-上传-画风图.<ext>        (omitted when only a palette was given)
    3-复制-未登录提示词.txt
    4-复制-已登录提示词.txt
    5-侧边栏/                  (A/D schemes only)
"""
import argparse
import re
import shutil
from pathlib import Path

STATES = (('loggedOut', '未登录'), ('loggedIn', '已登录'))


def split_states(text):
    """Split a page prompt file into its logged-out and logged-in sections.

    Sections start at a Markdown heading that names the state. Text before the first
    state heading (shared notes) is kept at the top of both sections.
    """
    headings = [(m.start(), m.group(0)) for m in re.finditer(r'(?m)^#{1,3} .*$', text)]
    starts = {}
    for key, word in STATES:
        hit = next((pos for pos, line in headings if word in line), None)
        if hit is not None:
            starts[key] = hit
    if len(starts) != 2:
        raise ValueError('提示词文件需用含「未登录」「已登录」的标题分节，才能拆成上传包')
    first, second = sorted(starts, key=starts.get)
    shared = text[:starts[first]].strip()
    parts = {first: text[starts[first]:starts[second]], second: text[starts[second]:]}
    return {key: (shared + '\n\n' + body.strip() if shared else body.strip()) + '\n'
            for key, body in parts.items()}


def guide(scheme, has_style, has_sidebar, ratio):
    style = '、2' if has_style else ''
    lines = [
        f'{scheme} 上传包：按文件编号操作即可。',
        '',
        '1. 打开生图平台，进入「图片生成」或「参考图」入口。',
        f'2. 依次上传 1{style} 号图片。',
        f'3. 打开 3 号文件，复制全部内容粘贴到提示词框，比例选 {ratio}，生成未登录页面。',
        f'4. 用同样的图片，换成 4 号文件的提示词，生成已登录页面。',
    ]
    if has_sidebar:
        lines.append('5. 打开「5-侧边栏」文件夹，按里面的编号同样生成两态侧边栏。')
    lines += ['', '把生成结果发回给AI验收。第一版是初稿，一般需要 1–2 轮调整，AI 会给你修改建议。']
    return '\n'.join(lines) + '\n'


def build(out, scheme, prompt, layout, style=None, sidebar=None, ratio='9:21'):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    states = split_states(Path(prompt).read_text(encoding='utf-8-sig'))
    files = []

    def put(name, source=None, text=None):
        target = out / name
        if text is not None:
            target.write_text(text, encoding='utf-8')
        else:
            shutil.copyfile(source, target)
        files.append(name)

    put('1-上传-布局图' + Path(layout).suffix, layout)
    if style:
        put('2-上传-画风图' + Path(style).suffix, style)
    put('3-复制-未登录提示词.txt', text=states['loggedOut'])
    put('4-复制-已登录提示词.txt', text=states['loggedIn'])
    if sidebar:

        sub = out / '5-侧边栏'
        sub.mkdir(exist_ok=True)
        side_states = split_states(Path(sidebar['prompt']).read_text(encoding='utf-8-sig'))
        for index, (key, word) in enumerate(STATES):
            image = Path(sidebar["prototypes"][key])
            shutil.copyfile(image, sub / f'{index * 2 + 1}-上传-{word}侧边栏布局图{image.suffix}')
            (sub / f'{index * 2 + 2}-复制-{word}侧边栏提示词.txt').write_text(side_states[key], encoding='utf-8')
        files.append('5-侧边栏/')
    put('0-先看我.txt', text=guide(scheme, bool(style), bool(sidebar), ratio))
    return sorted(files)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='为自己在平台生成的业主制作编号上传包')
    parser.add_argument('--scheme', required=True, help='方案名，例如 方案A 或 自定义方案')
    parser.add_argument('--prompt', required=True, type=Path, help='含未登录/已登录分节的首页提示词文件')
    parser.add_argument('--layout', required=True, type=Path, help='要上传的布局图；有修正版布局参考图时用修正版')
    parser.add_argument('--style', type=Path, help='画风参考图；只有配色时省略')
    parser.add_argument('--sidebar-prompt', type=Path)
    parser.add_argument('--sidebar-logged-out', type=Path)
    parser.add_argument('--sidebar-logged-in', type=Path)
    parser.add_argument('--ratio', default='9:21')
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    sidebar = None
    if args.sidebar_prompt:
        sidebar = {'prompt': args.sidebar_prompt,
                   'prototypes': {'loggedOut': args.sidebar_logged_out, 'loggedIn': args.sidebar_logged_in}}
    for name in build(args.out, args.scheme, args.prompt, args.layout, args.style, sidebar, args.ratio):
        print(name)
