"""Compose A–D starter prototypes using native module PNGs at their exported size."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from fonts import cjk_font
from compose_template import BG, CACHE, overlay_back_to_top, read_module, save_json
from card_geometry import manifest_card_geometry
from selection_hook import require_selection

STARTERS = {
    'A': ('65827:133784', 'T1', 'M1', 'G1', 'BN1', 'top banner notice mid menu cards jackpot spacer bottom'),
    'B': ('65827:134194', 'T3', None, 'G3', 'BN1', 'top banner promo jackpot notice menu cards spacer bottom'),
    'C': ('65827:134442', 'T2', None, 'G2', 'BN2', 'top banner notice search menu cards app bottom'),
    'D': ('65827:134742', 'T4', 'M3', 'G4', 'BN2', 'top banner notice mid menu cards bottom'),
}
TOP = {'T1': ('65826:450927','65826:450930'), 'T2': ('65826:450933','65826:450936'),
       'T3': ('65826:450939','65826:450942'), 'T4': ('65826:450945','65826:450948')}
MID = {'M1': ('65826:451283','65826:451286'), 'M2': ('65826:451289','65826:451292'),
       'M3': ('65826:451295','65826:451298')}
BANNER = dict(zip(('B1','B2','B3','B4'), ('66229:408874','66229:408884','66229:408894','66229:408904')))
MENU = dict(zip(('G1','G2','G3','G4'), ('65826:451442','65826:451445','65826:451448','65826:451451')))
NOTICE = dict(zip(('A','B','C','D'), ('65826:451010','65826:451013','65826:451016','65826:451019')))
SEARCH = {'S1':'65826:451027', 'S2':'67914:20901'}
FIRST_ROW = {"65826:452478":264,"67944:20653":359,"67944:20716":224,"67944:20794":297,"67944:20872":247,"67944:20950":237,"67952:20473":292,"67954:20467":368,"67954:20531":303,"67954:20610":300,"67954:20689":312,"67954:20753":364}

def data(filename):
    return json.loads((CACHE / filename).read_text(encoding='utf8'))

def card_modules(selection, narrow, starter):
    variants = data('card-layouts-596.json')
    small = {e['wideSourceId']:node for node,e in variants.items()}
    result = []
    def add(name, key, wide):
        node = small[wide] if narrow else key
        image = read_module(node)
        if name == 'games' and starter == 'C' and not narrow and wide in FIRST_ROW:
            image = image.crop((0,0,image.width,FIRST_ROW[wide]))
        result.append((name,node,image))
    game = selection.get('game')
    if game and game != '不使用':
        style = data('game-style-source.json')[game]
        choices = [style,*style.get('variants',[])]
        explicit = selection.get('gameZone')
        if explicit:
            wide = variants.get(explicit,{}).get('wideSourceId',explicit)
        else:
            cols = selection.get('gameCols',style['columns'])
            match = next((item for item in choices if item['columns']==cols),None)
            if not match:
                raise ValueError(f'{game} 没有 {cols} 列布局')
            wide = match['sourceId']
        if narrow and wide not in small:
            raise ValueError(f'{wide} 缺少596px游戏分区')
        add('games',wide,wide)
    platform = selection.get('platform')
    if platform and platform != '不使用':
        wide = next(m['sourceId'] for m in data('platform-source.json')['modules'] if m['key']==platform)
        for _ in range(2 if starter=='C' else 1):
            add('platforms','platform-'+platform,wide)
    return result

def render(job, starter, state):
    require_selection(job, 'prototype', native=True)
    selection = job['selection']
    edits = selection.get('starterOverrides',{})
    if starter == 'custom':
        custom = job['customLayout']
        order = custom['order']
        if not isinstance(order,list) or not order or len(set(order)) != len(order):
            raise ValueError('自定义布局需要依参考图提供有序的模块名称')
        source = custom['reference']
        top,mid,menu,bottom = (custom.get(key,default) for key,default in
                               [('topbar','T3'),('midnav','M3'),('gameMenu','G3'),('bottomnav','BN2')])
        order = ' '.join(order)
    else:
        source, top, mid, menu, bottom, order = STARTERS[starter]
    top,mid,menu,bottom = (edits.get(k,v) for k,v in
                            [('topbar',top),('midnav',mid),('gameMenu',menu),('bottomnav',bottom)])
    order = order.split()
    if menu is None:
        order = [name for name in order if name != 'menu']
    if 'midnav' in edits and mid and 'mid' not in order:
        order.insert(next((i for i,n in enumerate(order) if n in ('menu','cards','bottom')),len(order)),'mid')
    if 'search' in edits and 'search' not in order:
        order.insert(next((i for i,n in enumerate(order) if n in ('menu','cards','bottom')),len(order)),'search')
    narrow = menu=='G4'
    cards = card_modules(selection,narrow,starter)
    index = int(state=='loggedIn')
    keymap = {'top':TOP[top][index], 'banner':BANNER[selection['banner']], 'notice':NOTICE.get(starter,'65826:451010'),
              'bottom':bottom+'-'+state, 'promo':'65826:451464',
              'jackpot':'65826:451334' if starter=='A' else '65826:451331', 'app':'65827:16645',
              'search':SEARCH[edits.get('search','S1')]}
    if mid: keymap['mid']=MID[mid][index]
    if menu: keymap['menu']=MENU[menu]
    blocks = []
    placed = []
    y = 0
    def put(name,key,image,x,at):
        placed.append((image,x,at))
        blocks.append(dict(module=name,source=key,rect=dict(x=x,y=at,width=image.width,height=image.height)))
    def append(name,key,image):
        nonlocal y
        put(name,key,image,(750-image.width)//2,y)
        y+=image.height+20
    for name in order:
        if name=='menu' and narrow:
            continue
        if name=='cards':
            if narrow:
                rail=read_module(MENU['G4'])
                put('menu',MENU['G4'],rail,20,y)
                yy=y
                for label,key,img in cards:
                    put(label,key,img,134,yy)
                    yy+=img.height+20
                y=max(y+rail.height+20,yy)
            else:
                for label,key,img in cards: append(label,key,img)
        elif name=='spacer':
            y+=44
        else:
            if name=='bottom':
                for extra in dict.fromkeys(job.get('additionalModules',[])):
                    if extra == 'back-to-top':
                        continue
                    key=keymap.get(extra,extra)
                    if key not in {b['source'] for b in blocks}:
                        append(extra,key,read_module(key))
            key=keymap.get(name,name)
            img=read_module(key)
            if name=='bottom' and bottom=='BN1':
                y-=36  # native PNG includes the 36px protrusion above the logical bar
            append(name,key,img)
    page=Image.new('RGBA',(750,y-20),BG)
    for image,x,at in placed:
        page.alpha_composite(image,(x,at))
    overlay_back_to_top(job, page, blocks)
    manifest = dict(starter=starter,source=source,authState=state,topbar=top,midnav=mid,
                     bottomnav=bottom,gameMenu=menu,selection=selection,
                     geometry=dict(sourceWidth=750,sourceHeight=page.height,modules=blocks))
    manifest['cardGeometry'] = manifest_card_geometry(manifest)
    for block, card in zip((b for b in blocks if b['module'] in ('games', 'platforms')), manifest['cardGeometry']):
        block['cardGeometry'] = card
    return page, manifest

def sidebar_view(page,style,state):
    source=read_module(style+'-'+state)
    if style=='S4':
        return source
    width={'S1':300,'S2':430,'S3':535}[style]
    view=Image.new('RGBA',source.size,BG)
    view.alpha_composite(page.crop((0,0,750,min(page.height,view.height))))
    view.alpha_composite(Image.new('RGBA',(750,view.height-90),(0,0,0,130)),(0,90))
    view.alpha_composite(source.crop((0,90,width,source.height)),(0,90))
    return view

def compose_starters(job_path, choice=None):
    path=Path(job_path).resolve()
    job=json.loads(path.read_text(encoding='utf-8-sig'))
    selection=job.get('selection')
    selection=selection if isinstance(selection,dict) else {}
    selected=choice or selection.get('starter')
    if selected:
        job={**job,'selection':{**selection,'starter':selected}}
    require_selection(job, 'prototype', native=True)
    out=(path.parent/job.get('output','template')/'starters').resolve()
    if selected:
        if selected not in (*STARTERS,'custom'):
            raise ValueError('起始原型须为 A、B、C 或 D')
        out=out/selected
    out.mkdir(parents=True,exist_ok=True)
    pages=[]
    for starter in ([selected] if selected else STARTERS):
        for state in (['loggedOut','loggedIn'] if selected else ['loggedOut']):
            page,manifest=render(job,starter,state)
            stem=state if selected else starter
            page.convert('RGB').save(out/(stem+'.png'))
            manifest.update(prototype=stem+'.png',status='template-awaiting-confirmation' if selected else 'starter-option')
            if selected:
                drawer=out/('sidebar-'+state+'.png')
                options=job.get('sidebar') or {}
                style=job['selection'].get('starterOverrides',{}).get('sidebar',
                    job['selection'].get('sidebar') or options.get('style'))
                wants_drawer=options.get('enabled', bool(style) or manifest['topbar'] in ('T1','T4'))
                if wants_drawer and style != '不使用':
                    if style:
                        sidebar_view(page,style,state).convert('RGB').save(drawer)
                        manifest['sidebar']={'style':style,'prototype':drawer.name}
                    else:
                        manifest['sidebar']={'style':None,'status':'awaiting-style-selection',
                            'options':str(CACHE.parent / 'sidebar-styles' / ('options-'+state+'.png')),
                            'choices':['S1','S2','S3','S4']}
                        if drawer.exists():
                            drawer.unlink()
                elif drawer.exists():
                    drawer.unlink()
            save_json(out/(stem+'.json'),manifest)
            thumb=page.convert('RGB')
            thumb.thumbnail((375,10000),Image.Resampling.LANCZOS)
            pages.append((stem,thumb))
    board=Image.new('RGB',(395*len(pages),max(i.height for _,i in pages)+64),BG)
    draw=ImageDraw.Draw(board)
    for i,(stem,im) in enumerate(pages):
        x=10+i*395
        title={'loggedOut':'未登录','loggedIn':'已登录'}.get(stem,stem)
        draw.text((x,8),title,font=cjk_font(29),fill='#eeeeef')
        board.paste(im,(x,54))
    board.save(out/'comparison.png')
    return out

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--job',required=True)
    parser.add_argument('--starter',choices=[*STARTERS,'custom'])
    args=parser.parse_args()
    print(compose_starters(args.job,args.starter))

