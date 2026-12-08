"""Find a Chinese-capable font on Windows, macOS or Linux.

Set AI_CUSTOM_DESIGN_FONT to a .ttf/.ttc/.otf path to choose a specific font.
"""
import os
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

WINDOWS = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
CANDIDATES = [
    WINDOWS / 'msyh.ttc', WINDOWS / 'msyh.ttf', WINDOWS / 'simhei.ttf', WINDOWS / 'simsun.ttc',
    Path('/System/Library/Fonts/PingFang.ttc'),
    Path('/System/Library/Fonts/Hiragino Sans GB.ttc'),
    Path('/System/Library/Fonts/STHeiti Medium.ttc'),
    Path('/System/Library/Fonts/STHeiti Light.ttc'),
    Path('/Library/Fonts/Arial Unicode.ttf'),
    Path('/System/Library/Fonts/Supplemental/Arial Unicode.ttf'),
    Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'),
    Path('/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc'),
    Path('/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc'),
    Path('/usr/share/fonts/truetype/wqy/wqy-microhei.ttc'),
    Path('/usr/share/fonts/wqy-microhei/wqy-microhei.ttc'),
]


BOLD = [WINDOWS / 'msyhbd.ttc', WINDOWS / 'msyhbd.ttf',
        Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'),
        Path('/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc')]


@lru_cache(maxsize=None)
def font_path(bold=False):
    override = os.environ.get('AI_CUSTOM_DESIGN_FONT')
    if override:
        if not Path(override).is_file():
            raise RuntimeError(f'AI_CUSTOM_DESIGN_FONT 指向的字体不存在：{override}')
        return override
    for path in (BOLD if bold else []) + CANDIDATES:
        if path.is_file():
            return str(path)
    raise RuntimeError('本机找不到可显示中文的字体（如微软雅黑、苹方、Noto Sans CJK）。'
                       '请安装其中一种，或用环境变量 AI_CUSTOM_DESIGN_FONT 指定字体文件路径。')


def cjk_font(size, bold=False):
    return ImageFont.truetype(font_path(bold), size)
