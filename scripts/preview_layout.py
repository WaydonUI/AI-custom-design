"""One readable, consistent layout for delivered icon previews.

Only presentation images are written. PNG/SVG assets and source geometry stay intact.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps
from icon_preview import render_svg

ROOT = Path(__file__).resolve().parents[1]
WIDTH = 1400
MARGIN = 56
COLUMNS = 8
ROW_HEIGHT = 188
HEADER_HEIGHT = 160
SECTION_HEADING = 64
SECTION_GAP = 44
CELL_WIDTH = (WIDTH - 2*MARGIN) / COLUMNS
ICON_BOX = (86, 78)
BACKGROUND = '#191A1B'
SURFACE = '#222326'
INK = '#F7F7F8'
SECONDARY = '#C1C4CA'
MUTED = '#A7ABB2'
from icon_scope import ICON_DIRS as FOLDERS, MESSAGE_ICONS as MESSAGE_IDS

PREVIEW_NAMES = {'message':'消息图标预览.png','mid':'中部导航预览.png','bottom':'底部导航预览.png','game':'游戏类型预览.png','sidebar':'侧边栏图标预览.png'}
TITLES = {'message':'消息图标','mid':'中部导航图标','bottom':'底部导航图标','game':'游戏类型图标','sidebar':'侧边栏图标'}
GAME_LABELS = {'popular':'热门','table-games':'棋牌','fishing':'捕鱼','live-casino':'真人',
               'slots':'电子','sports':'体育','esports':'电竞','rooster':'斗鸡','lottery':'彩票',
               'trial':'试玩','blockchain':'区块链','recent':'最近','favorites':'收藏'}
EXTRA_LABELS = {'search':'搜索','my-results':'我的战绩','software-recommendations':'软件推荐'}
SIDE_LABELS = {'discover':'发现','bet_history':'投注记录','share':'分享赚钱','promos':'活动',
               'tasks':'任务','vip':'VIP','savings':'利息宝','pending_rewards':'待领取',
               'coupon':'折扣券','app_download':'APP下载','support':'联系客服','faq':'常见问题'}


@dataclass(frozen=True)
class Entry:
    id: str
    label: str
    path: Path
    state: str = 'default'


@dataclass
class Section:
    title: str
    entries: list[Entry]
    detail: str = ''


def _json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def _font(size):
    for file in [Path('C:/Windows/Fonts/msyh.ttc'), Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')]:
        if file.exists():
            return ImageFont.truetype(str(file), size)
    return ImageFont.load_default(size=size)


def _label_lookup(directory):
    directory=Path(directory).resolve();result={}
    for parent in [directory.parent,directory.parent/'icons']:
        legacy=parent/'切图命名对照.csv'
        if legacy.exists():
            with legacy.open(encoding='utf-8-sig',newline='') as stream:
                for row in csv.DictReader(stream):
                    if row.get('交付路径') and row.get('名称'):result[Path(row['交付路径']).stem]=row['名称']
    for parent in [directory.parent,directory.parent/'icons']:
        current=parent/'切图命名对照.json'
        if not current.exists():continue
        value=_json(current)
        rows=value if isinstance(value,list) else value.get('items',value.get('assets',[]))
        for row in rows:
            resource=row.get('交付路径',row.get('relativePath',row.get('path','')))
            label=row.get('名称',row.get('label',''))
            if resource and label:result[Path(resource).stem]=label
    return result

def _find(directory, stem, extension=None):
    for suffix in [extension] if extension else ['.png','.svg']:
        file = Path(directory)/(stem+suffix)
        if file.is_file():
            return file
    return None


def _extra_entries(module, directory, used, names, labels):
    """Preserve delivered extensions, including the two extra selected bottom icons."""
    entries = []
    mapping = _json(ROOT/'scripts/slice-names.json')
    for key, value in mapping.items():
        if not key.startswith(module+'-'):
            continue
        stem = Path(value[0]).stem
        if stem in used:
            continue
        name, state = key[len(module)+1:].rsplit('-',1)
        if names is not None and name not in names:
            continue
        file = _find(directory,stem)
        if file:
            entries.append(Entry(name,labels.get(stem,EXTRA_LABELS.get(name,name)),file,state))
            used.add(stem)
    for file in sorted(Path(directory).glob('*.png')):
        if file.stem not in used:
            name=file.stem
            identity=name
            if name.startswith(module+'-'):
                identity=name[len(module)+1:]
                if identity.endswith(('-default','-idle','-active')):
                    identity=identity.rsplit('-',1)[0]
            label=labels.get(name)
            if module=='sidebar':
                label=label or SIDE_LABELS.get(identity.replace('-','_'))
            # Custom names need explicit CSV labels; avoid exposing resource keys on the board.
            if not label or names is not None and identity not in names:
                continue
            entries.append(Entry(identity,label,file))
            used.add(name)
    return entries


def _bottom_sections(directory, style, names):
    if style not in ('default','solid'):
        raise ValueError('Bottom style must be default or solid')
    layout = _json(ROOT/'assets/bottom-icon-spec/layout.json')[style]
    stem_ids={Path(value[0]).stem:key[len('bottom-'):].rsplit('-',1)[0]
              for key,value in _json(ROOT/'scripts/slice-names.json').items() if key.startswith('bottom-')}
    lookup = _label_lookup(directory)
    result = []
    used=set()
    for state,title in [('idle','未选中'),('active','选中')]:
        entries=[]
        for slot in sorted([s for s in layout['slots'] if s['state']==state],key=lambda s:s['rect'][0]):
            file=_find(directory,slot['stem'])
            if not file:
                continue
            if names is not None and slot['stem'] not in names and slot['label'] not in names and stem_ids.get(slot['stem']) not in names:
                continue
            entries.append(Entry(slot['stem'],lookup.get(slot['stem'],slot['label']),file,state))
            used.add(slot['stem'])
        result.append(Section(title,entries,'70×70 px'))
    extras=_extra_entries('bottom',directory,used,names,lookup)
    for extra in extras:
        result[1 if extra.state=='active' else 0].entries.append(extra)
    return [section for section in result if section.entries]


def _mid_sections(directory, names):
    slots=_json(ROOT/'assets/mid-icon-spec/layout.json')
    lookup=_label_lookup(directory)
    used=set(); messages=[]; features=[]
    labels={
        'message-read':'消息已读','message-unread':'消息未读','announcement':'公告','notification':'通知',
        'audit':'稽核','bet-history':'投注记录','security':'安全中心','savings':'利息宝','vip':'VIP',
        'support':'客服','tasks':'任务','rebate':'返水','deposit':'存款','withdraw':'提现',
        'app-download':'APP下载','credit-loan':'信用借款','share':'分享赚钱','favorites':'收藏',
        'recent':'最近','trial':'试玩','assisted-deposit':'客服代充','share-now':'立即分享',
        'pending-rewards':'待领取','claim-history':'领取记录','account-details':'账户明细',
        'withdrawal-management':'提现管理','reward-feedback':'有奖反馈','balance-recovery':'找回余额',
        'promos':'优惠','personal-info':'个人资料','personal-report':'个人报表','language':'语言',
        'more':'更多','provident-fund':'公积金','self-exclusion':'自我禁止','find-us':'找到我们',
        'sports-news':'赛事资讯','my-records':'我的记录'}
    for name,slot in slots.items():
        if names is not None and name not in names:
            continue
        stem=Path(slot['file']).stem
        file=_find(directory,stem)
        if not file:
            continue
        entry=Entry(name,lookup.get(stem,labels[name]),file)
        (messages if name in MESSAGE_IDS else features).append(entry)
        used.add(stem)
    features.extend(_extra_entries('mid',directory,used,names,lookup))
    sections=[]
    if messages: sections.append(Section('消息中心',messages,'4种消息状态 · 80×70 px'))
    if features: sections.append(Section('功能入口',features,'80×70 px'))
    return sections


def _game_sections(directory, include_color, names):
    slots=_json(ROOT/'assets/game-icon-spec/layout.json')
    vectors=[]; colors=[]
    for name,label in GAME_LABELS.items():
        stem=slots[name]['stem']
        vector=_find(directory,stem,'.svg')
        if not vector:
            raise ValueError('Mandatory game vector is missing: '+name)
        vectors.append(Entry(name,label,vector,'vector'))
        color=_find(directory,stem,'.png') if include_color and (names is None or name in names) else None
        if color:
            colors.append(Entry(name,label,color,'color'))
    result=[Section('矢量设计',vectors,'必需交付 · 100×76 px SVG')]
    if colors:
        result.append(Section('彩色设计',colors,'按版式需要交付 · 100×76 px PNG'))
    return result


def _sidebar_sections(directory, names):
    lookup=_label_lookup(directory); entries=[]; used=set()
    for name,label in SIDE_LABELS.items():
        stem='icon_sidebar_'+name
        file=_find(directory,stem)
        if names is not None and name not in names:
            continue
        if file:
            entries.append(Entry(name,lookup.get(stem,label),file))
            used.add(stem)
    entries.extend(_extra_entries('sidebar',directory,used,names,lookup))
    return [Section('侧栏功能',entries,'两态共用 · 80×70 px')] if entries else []


def preview_inventory(module,directory,style='default',names=None,include_color=True):
    directory=Path(directory).resolve()
    names=set(names) if names is not None else None
    if module=='bottom': sections=_bottom_sections(directory,style,names)
    elif module=='message':
        selected = set(MESSAGE_IDS) if names is None else names.intersection(MESSAGE_IDS)
        sections = _mid_sections(directory,selected)
    elif module=='mid': sections=_mid_sections(directory,names)
    elif module=='game': sections=_game_sections(directory,include_color,names)
    elif module=='sidebar': sections=_sidebar_sections(directory,names)
    else: raise ValueError('Unknown module: '+module)
    return sections


def _asset(file):
    if file.suffix.lower()=='.svg':
        return render_svg(file)
    with Image.open(file) as source:
        return source.convert('RGBA')


def _optical_fit(image):
    image=image.convert('RGBA')
    bounds=image.getchannel('A').getbbox()
    if not bounds:
        raise ValueError('Empty preview glyph')
    # Crop transparent canvas only; never crop the contour or alter its aspect ratio.
    return ImageOps.contain(image.crop(bounds),ICON_BOX,Image.Resampling.LANCZOS)


def _label_lines(draw,label,font):
    if draw.textlength(label,font=font)<=CELL_WIDTH-10:
        return [label]
    lines=[]; line=''
    for character in label:
        if line and draw.textlength(line+character,font=font)>CELL_WIDTH-10:
            lines.append(line); line=character
        else: line+=character
    if line: lines.append(line)
    if len(lines)>2:
        raise ValueError('Label needs more than two readable lines: '+label)
    return lines


def _render(title,summary,sections,output_path):
    sections=[s for s in sections if s.entries]
    if not sections:
        raise ValueError('No delivered glyphs to preview')
    title_font,section_font,label_font,meta_font=_font(36),_font(26),_font(24),_font(22)
    height=HEADER_HEIGHT+sum(SECTION_HEADING+math.ceil(len(s.entries)/COLUMNS)*ROW_HEIGHT+SECTION_GAP for s in sections)+60
    board=Image.new('RGB',(WIDTH,height),BACKGROUND)
    draw=ImageDraw.Draw(board)
    draw.text((MARGIN,38),title,font=title_font,fill=INK)
    draw.text((MARGIN,94),summary,font=meta_font,fill=SECONDARY)
    y=HEADER_HEIGHT
    for section in sections:
        rows=math.ceil(len(section.entries)/COLUMNS)
        draw.rectangle((MARGIN-20,y-10,WIDTH-MARGIN+20,y+SECTION_HEADING+rows*ROW_HEIGHT),fill=SURFACE)
        draw.text((MARGIN,y+7),section.title,font=section_font,fill=INK)
        meta=f'{len(section.entries)}枚 · {section.detail}'
        draw.text((WIDTH-MARGIN-draw.textlength(meta,font=meta_font),y+12),meta,font=meta_font,fill=SECONDARY)
        for index,entry in enumerate(section.entries):
            center=MARGIN+(index%COLUMNS+.5)*CELL_WIDTH
            row_y=y+SECTION_HEADING+(index//COLUMNS)*ROW_HEIGHT
            glyph=_optical_fit(_asset(entry.path))
            board.paste(glyph,(round(center-glyph.width/2),row_y+24+(ICON_BOX[1]-glyph.height)//2),glyph)
            for line_index,line in enumerate(_label_lines(draw,entry.label,label_font)):
                draw.text((round(center-draw.textlength(line,font=label_font)/2),row_y+120+line_index*29),line,font=label_font,fill=SECONDARY)
        y+=SECTION_HEADING+rows*ROW_HEIGHT+SECTION_GAP
    draw.text((MARGIN,height-42),'图形按原比例展示，透明边缘与内部镂空保持完整。',font=meta_font,fill=MUTED)
    output=Path(output_path).resolve(); output.parent.mkdir(parents=True,exist_ok=True)
    board.save(output)
    return str(output)


def build_module_preview(module,directory,output_path,style='default',names=None,include_color=True):
    """Render one module, keeping Figma order and every delivered extension."""
    sections=preview_inventory(module,directory,style,names,include_color)
    title=TITLES[module]
    if module=='bottom': title+=' · '+('面性' if style=='solid' else '默认')
    png=sum(entry.path.suffix.lower()=='.png' for section in sections for entry in section.entries)
    svg=sum(entry.path.suffix.lower()=='.svg' for section in sections for entry in section.entries)
    summary=' · '.join([f'{count}枚{format}' for count,format in [(png,'PNG'),(svg,'SVG')] if count])
    return _render(title,summary,sections,output_path)


def build_overview(package_dir,output_path,style='default',include_color=None):
    """Render one overview of all delivered icon modules, including optional top/back-to-top assets."""
    package=Path(package_dir).resolve();sections=[];module_count=0
    if include_color is None:
        manifest = package/'final-delivery.json'
        style_record = _json(manifest).get('gameIconStyle') if manifest.is_file() else None
        include_color = style_record in (None, 'color')
    for module,folder in FOLDERS.items():
        directory=package/folder
        if not directory.is_dir():continue
        module_count+=1
        for section in preview_inventory(module,directory,style,include_color=include_color):
            sections.append(Section(TITLES[module]+' · '+section.title,section.entries,section.detail))
    for folder,title in [('顶部栏','顶部栏图标'),('置顶按钮','置顶按钮')]:
        directory=package/folder
        if not directory.is_dir():continue
        labels=_label_lookup(directory);entries=[]
        for file in sorted(directory.glob('*.png')):
            label=labels.get(file.stem, '置顶按钮' if folder=='置顶按钮' else file.stem)
            entries.append(Entry(file.stem,label,file))
        if entries:sections.append(Section(title,entries));module_count+=1
    png=sum(e.path.suffix.lower()=='.png' for s in sections for e in s.entries)
    svg=sum(e.path.suffix.lower()=='.svg' for s in sections for e in s.entries)
    return _render('AI定制图标总览',f'{png}枚PNG · {svg}枚SVG · {module_count}个模块',sections,output_path)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('module',choices=[*FOLDERS,'all','overview'])
    parser.add_argument('directory',type=Path)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--output-dir',type=Path)
    parser.add_argument('--style',choices=['default','solid'],default='default')
    parser.add_argument('--no-color',action='store_true')
    parser.add_argument('--module-previews',action='store_true',help='Explicit inspection mode: render module previews into a work directory')
    args=parser.parse_args()
    if args.module in ('all','overview'):
        output=args.output_dir or args.directory
        if args.module=='all' and args.module_previews:
            for module,folder in FOLDERS.items():
                if (args.directory/folder).is_dir():
                    build_module_preview(module,args.directory/folder,output/PREVIEW_NAMES[module],args.style,include_color=not args.no_color)
        result=build_overview(args.directory,args.output or output/'图标总览.png',args.style,
                              include_color=False if args.no_color else None)
    else:
        if not args.output: parser.error('--output is required for a single module')
        result=build_module_preview(args.module,args.directory,args.output,args.style,include_color=not args.no_color)
    print(json.dumps({'preview':result},ensure_ascii=False))


if __name__=='__main__':
    main()
