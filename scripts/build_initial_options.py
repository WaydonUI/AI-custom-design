"""Combine approved Banner and card previews without AI generation or Figma edits."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'

def build():
    banner = Image.open(ASSETS / 'initial-options/banner-options.png').convert('RGB')
    cards = Image.open(ASSETS / 'card-styles.png').convert('RGB')
    # Replace only the artwork slots on the approved platform option row.
    for number, center_x in enumerate((177, 453, 729, 1005, 1281, 1557), start=1):
        left, top = center_x - 115, 636
        cards.paste('white', (left, top, left + 230, top + 192))
        path = ASSETS / 'initial-options/platform-components' / f'T{number}.png'
        with Image.open(path) as component:
            preview = ImageOps.contain(component.convert('RGBA'), (230, 192), Image.Resampling.LANCZOS)
        cards.paste(preview, (center_x - preview.width // 2, top + (192 - preview.height) // 2), preview)
    # Retain both complete option rows, omit the old separate-question header
    # and accessory customization footer from the first-round combined sheet.
    cards = cards.crop((0, 165, cards.width, 965))
    width = cards.width
    banner = banner.resize((width, round(banner.height * width / banner.width)), Image.Resampling.LANCZOS)
    header, gap, bottom = 82, 24, 24
    board = Image.new('RGB', (width, header + banner.height + gap + cards.height + bottom), '#EDF2F6')
    draw = ImageDraw.Draw(board)
    font_path = Path('C:/Windows/Fonts/msyhbd.ttc')
    title = ImageFont.truetype(str(font_path), 40)
    draw.text((32, 15), '请选择Banner和游戏卡片样式', font=title, fill='#192E46')
    board.paste(banner, (0, header))
    board.paste(cards, (0, header + banner.height + gap))
    output = ASSETS / 'initial-style-options.png'
    board.save(output)
    print(f'{output} ({board.width}x{board.height})')
    return output

if __name__ == '__main__':
    build()
