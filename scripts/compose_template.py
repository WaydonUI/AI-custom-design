"""Cache fixed module exports and compose confirmation PNGs locally, without API calls."""
import argparse
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from selection_hook import require_selection

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'
CACHE = ASSETS / 'template-modules'
FONT = 'C:/Windows/Fonts/msyh.ttc'
BG = '#1C1C1E'

def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def cache(board_path, manifest_path):
    board = Image.open(board_path).convert('RGBA')
    metadata = json.loads(Path(manifest_path).read_text(encoding='utf-8'))
    assert board.size == (metadata['width'], metadata['height']), 'Export must be at native resolution'
    CACHE.mkdir(parents=True, exist_ok=True)
    entries = {}
    for module in metadata['modules']:
        x, y = round(module['x']), round(module['y'])
        width, height = round(module['logicalWidth']), round(module['logicalHeight'])
        if module['sourceId'] == '65827:16787':
            y -= 36
            height += 36
        out = CACHE / (module['sourceId'].replace(':', '-') + '.png')
        if module['sourceId'] == '65827:16645':
            # D2's social channels were updated after the fixed-module board export.
            with Image.open(ASSETS / 'core-layouts/native' / out.name) as latest:
                width, height = latest.size
                latest.save(out)
        else:
            board.crop((x, y, x + width, y + height)).save(out)
        entries[module['sourceId']] = {**module, 'path': out.name, 'width': width, 'height': height}
    game_styles = json.loads((CACHE / 'game-style-source.json').read_text(encoding='utf-8'))
    layouts = [layout for style in game_styles.values()
               for layout in [style, *style.get('variants', [])]]
    for style in layouts:
        key = style['sourceId']
        if key not in entries:
            file = CACHE / (key.replace(':', '-') + '.png')
            with Image.open(file) as image:
                entries[key] = dict(sourceId=key, name=style['name'], path=file.name,
                                    width=image.width, height=image.height)
    # S2 was exported individually after the original fixed-module board.
    search_file = ASSETS / 'core-layouts/native/67914-20901.png'
    if '67914:20901' not in entries:
        with Image.open(search_file) as search:
            search.save(CACHE / search_file.name)
            entries['67914:20901'] = {
                'sourceId': '67914:20901', 'name': '布局=S2 全宽输入框（右侧放大镜）',
                'source': 'core-layouts/native/67914-20901.png', 'path': search_file.name,
                'width': search.width, 'height': search.height,
            }
    # Fixed card faces are the already-approved samples, not newly generated art.
    sheet = Image.open(ASSETS / 'card-styles.png').convert('RGBA')
    boxes = {
        'G1': (104,233,249,425), 'G2': (362,239,542,419),
        'G3': (657,233,801,425), 'G4': (909,233,1101,425),
        'G5': (1185,233,1377,425), 'G6': (1442,257,1672,401),
        'T1': (132,672,222,792), 'T2': (409,714,498,749),
        'T3': (685,714,774,749), 'T4': (961,687,1050,776),
        'T5': (1237,687,1326,776), 'T6': (1513,709,1602,754),
    }
    for key, box in boxes.items():
        path = CACHE / (key + '.png')
        sheet.crop(box).save(path)
        entries[key] = {'path': path.name, 'kind':'approved-card-sample'}
    # Reuse the complete established footer, sidebar and more-menu previews.
    extras = {'F1':'footer-layouts/F1.png','F2':'footer-layouts/F2.png',
              'F3':'core-layouts/native/67854-14365.png',
              'more':'core-layouts/native/more-menu.png'}
    for number in range(1,5):
        for state in ['loggedOut','loggedIn']:
            extras[f'S{number}-{state}'] = f'sidebar-styles/S{number}-{state}.png'
    for key, relative in extras.items():
        source = ASSETS / relative
        if source.exists():
            image = Image.open(source).convert('RGBA')
            path = CACHE / (key + '.png')
            image.save(path)
            entries[key] = {'path':path.name,'source':relative,'width':image.width,'height':image.height}
    entries.update(json.loads((CACHE / 'card-layouts-596.json').read_text(encoding='utf-8')))
    cache_bottom_navigation(entries)
    save_json(CACHE / 'index.json', {'source':'Figma native fixed module exports and approved sample assets','boardId':metadata['boardId'],'modules':entries})
    print(f'Cached {len(entries)} fixed modules and samples')

def cache_bottom_navigation(entries):
    native = ASSETS / 'core-layouts/native'
    variants = json.loads((native / 'bottomnav-states.json').read_text(encoding='utf-8'))
    for key, node_id in variants.items():
        filename = node_id.replace(':', '-') + '.png'
        with Image.open(native / filename) as image:
            image.save(CACHE / filename)
            image.save(CACHE / (key + '.png'))
            entry = dict(sourceId=node_id, width=image.width, height=image.height)
        entries[node_id] = {**entries.get(node_id, {}), **entry, 'path': filename}
        entries[key] = {**entry, 'path': key + '.png', 'status': 'native-auth-template'}

def read_module(key):
    index = json.loads((CACHE / 'index.json').read_text(encoding='utf-8'))['modules']
    return Image.open(CACHE / index[key]['path']).convert('RGBA')

def overlay_back_to_top(job, canvas, geometry):
    if 'back-to-top' not in job.get('additionalModules', []):
        return
    styles = {'round': '65827-16801', 'horizontal': '67961-125283'}
    style = job['selection'].get('backToTopStyle', 'round')
    if style not in styles:
        raise ValueError('置顶按钮样式应为 round 或 horizontal')
    source = styles[style]
    with Image.open(ASSETS / 'core-layouts/native' / (source + '.png')) as button:
        bottom = next((b['rect']['y'] for b in geometry if b['module'] in ('bottom','bottomnav')), canvas.height)
        x, y = canvas.width-button.width-20, bottom-button.height-20
        canvas.alpha_composite(button.convert('RGBA'), (x, y))
        geometry.append({'module':'back-to-top','source':source.replace('-',':'),'style':style,
                         'rect':{'x':x,'y':y,'width':button.width,'height':button.height}})

def cache_platform(sheet_path, manifest_path):
    sheet = Image.open(sheet_path).convert('RGBA')
    metadata = json.loads(Path(manifest_path).read_text(encoding='utf-8'))
    path = CACHE / 'index.json'
    index = json.loads(path.read_text(encoding='utf-8'))
    # Figma section screenshots include a 40px outer margin on every side.
    offset = 40
    for module in metadata['modules']:
        x, y = round(module['x']) + offset, round(module['y']) + offset
        width = round(module['width'])
        height = module.get('exportHeight', round(module['height']))
        name = 'platform-' + module['key']
        image = sheet.crop((x,y,x+width,y+height))
        # Fractional Figma frame bounds can include one row of the section's
        # white backing; retain the logical height without adding a seam.
        for edge in [0,image.height-1]:
            pixels=[image.getpixel((column,edge)) for column in range(image.width)]
            if sum(min(pixel[:3])>245 for pixel in pixels)>image.width*.95:
                ImageDraw.Draw(image).line((0,edge,image.width-1,edge),fill=BG)
        file = CACHE / (name + '.png')
        image.save(file)
        index['modules'][name] = {**module, 'path':file.name,'kind':'native-platform-module'}
    index['platformSectionId'] = metadata['sectionId']
    save_json(path,index)
    save_json(CACHE / 'platform-source.json', metadata)
    # A fixed two-column board for inspection; composition uses the individual
    # exports above at their original sizes, never this reduced board.
    output = Image.new('RGB',(1490,1040),BG)
    draw = ImageDraw.Draw(output)
    for i,module in enumerate(metadata['modules']):
        x=20+(i%2)*750; y=20+(i//2)*340
        draw.text((x,y),module['key'],font=ImageFont.truetype(FONT,26),fill='#C2C2CA')
        image=read_module('platform-'+module['key'])
        image.thumbnail((710,295),Image.Resampling.LANCZOS)
        output.paste(image.convert('RGB'),(x,y+42))
    output.save(ASSETS / 'platform-module-options.png')
    print('Cached six native platform modules')

def compose(job_path):
    path=Path(job_path).resolve()
    job=json.loads(path.read_text(encoding='utf-8-sig'))
    require_selection(job, 'continue', native=True)
    selected=job['selection']
    game_zone = selected.get('gameZone')
    if selected.get('game') and selected['game'] != '不使用':
        game_styles = json.loads((CACHE / 'game-style-source.json').read_text(encoding='utf-8'))
        style = game_styles[selected['game']]
        layouts = [style, *style.get('variants', [])]
        if game_zone:
            layout = next((item for item in layouts if item['sourceId'] == game_zone), None)
        else:
            columns = selected.get('gameCols', style['columns'])
            layout = next((item for item in layouts if item['columns'] == columns), None)
            if layout is None:
                raise ValueError(f"游戏卡片 {selected['game']} 没有 {columns} 列布局")
        if layout:
            game_zone = layout['sourceId']
            job.update(gameCols=layout['columns'], gameRows=layout['rows'])
    platform_style = selected.get('platform')
    if platform_style in ('T1', 'T2', 'T3', 'T4', 'T5', 'T6'):
        platform_index = json.loads((CACHE / 'platform-source.json').read_text(encoding='utf-8'))
        module = next(entry for entry in platform_index['modules'] if entry['key'] == platform_style)
        job.update(platformCols=module['columns'], platformRows=1)
    output=(path.parent/job.get('output','template')).resolve()
    output.mkdir(parents=True,exist_ok=True)
    banner={'B1':'66229:408874','B2':'66229:408884','B3':'66229:408894','B4':'66229:408904'}
    tops={'T1':['65826:450927','65826:450930'],'T2':['65826:450933','65826:450936'],
          'T3':['65826:450939','65826:450942'],'T4':['65826:450945','65826:450948']}
    mids={'M1':['65826:451283','65826:451286'],'M2':['65826:451289','65826:451292'],'M3':['65826:451295','65826:451298']}
    menus={'G1':'65826:451442','G2':'65826:451445','G3':'65826:451448'}
    pages=[]
    states=job.get('authStates',['loggedOut','loggedIn'])
    for state in states:
        index=0 if state=='loggedOut' else 1
        items=[('topbar',read_module(tops[selected.get('topbar','T3')][index])),
               ('banner',read_module(banner[selected['banner']])),
               ('notice',read_module('65826:451010')),
               ('midnav',read_module(mids[selected.get('midnav','M3')][index])),
               ('gameMenu',read_module(menus[selected.get('gameMenu','G3')]))]
        if selected.get('game') and selected['game']!='不使用':
            items.append(('games',read_module(game_zone)))
        if selected.get('platform') and selected['platform']!='不使用':
            items.append(('platforms',read_module('platform-'+selected['platform'])))
        for key in job.get('additionalModules',[]):
            if key == 'back-to-top':
                continue
            module_id = key
            if key == 'search':
                search_variants = {'S1': '65826:451027', 'S2': '67914:20901'}
                module_id = search_variants[selected.get('search', 'S1')]
            items.append((key,read_module(module_id)))
        bottom=read_module(selected.get('bottomnav','BN2')+'-'+state)
        items.append(('bottomnav',bottom))
        gap=20
        height=sum(img.height for _,img in items)+gap*(len(items)-1)
        canvas=Image.new('RGBA',(750,height),BG)
        y=0; geometry=[]
        for name,image in items:
            x=(750-image.width)//2
            canvas.alpha_composite(image,(x,y))
            geometry.append({'module':name,'rect':{'x':x,'y':y,'width':image.width,'height':image.height}})
            y+=image.height+gap
        overlay_back_to_top(job, canvas, geometry)
        file=output/f'{state}.png'
        canvas.convert('RGB').save(file)
        save_json(output/f'{state}.json',{**job,'authState':state,'status':'template-awaiting-confirmation','prototype':str(file),'geometry':{'sourceWidth':750,'sourceHeight':height,'modules':geometry}})
        pages.append((state,canvas))
    board=Image.new('RGB',(750*len(pages)+40*(len(pages)-1),max(img.height for _,img in pages)+70),BG)
    draw=ImageDraw.Draw(board)
    for index,(state,image) in enumerate(pages):
        x=index*790
        draw.text((x+20,12),'未登录' if state=='loggedOut' else '已登录',font=ImageFont.truetype(FONT,30),fill='#C2C2CA')
        board.paste(image.convert('RGB'),(x,70))
    board.save(output/'comparison.png')
    print(f'Composed locally: {output / "comparison.png"}')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--cache-board',type=Path)
    parser.add_argument('--manifest',type=Path)
    parser.add_argument('--job',type=Path)
    parser.add_argument('--platform-sheet',type=Path)
    parser.add_argument('--platform-manifest',type=Path)
    args=parser.parse_args()
    if args.cache_board:
        cache(args.cache_board,args.manifest)
    if args.platform_sheet:
        cache_platform(args.platform_sheet,args.platform_manifest)
    if args.job:
        compose(args.job)
