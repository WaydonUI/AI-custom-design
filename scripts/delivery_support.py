"""Local task state, stage-independent icon cache and module delivery helpers."""
import hashlib
import json
from pathlib import Path
from PIL import Image
from icon_scope import (ICON_DIRS, ICON_SIZES, MESSAGE_ICONS, canonical_key, color_only,
                        has_color_game_design, icon_groups, planned_keys, resolve_scope)

MODULES = {'home':'首页', 'sidebar-page':'侧边栏', 'message':'消息图标', 'mid':'中部导航图标',
           'bottom':'底部导航图标', 'game':'游戏类型图标', 'sidebar':'侧边栏图标'}
AUTH_LABELS = {'登录','注册','登入','註冊','login','register','signup','sign-up'}

COLOR_ROLES = (
    ('primary','主题色值'), ('lead','主级色值'), ('neutral_1','次级色值'),
    ('neutral_2','较弱色值'), ('border','描边色值'), ('bg_1','背景色值'),
    ('bg_2','底板色值'), ('accent_1','辅助色01'), ('accent_2','辅助色02'),
    ('accent_3','辅助色03'), ('text_primary','主按钮字体色'),
)
BACK_TO_TOP_RESOURCE = '置顶按钮/comm_btn_top.png'

def is_back_to_top(item):
    return (item.get('module') == 'back-to-top'
            or item.get('key') in ('common-back-to-top','common:back-to-top','common:back-to-top:default')
            or Path(item.get('path','')).name == 'comm_btn_top.png')

def back_to_top_export_file(cfg,root,*,required=True):
    """A visible button or legacy file never authorizes a cutout export."""
    enabled=cfg.get('backToTopExport',False)
    if not isinstance(enabled,bool): raise ValueError('backToTopExport 需为明确布尔值')
    if not enabled: return None
    name=cfg.get('backToTopFile') or cfg.get('commonButtonFiles',{}).get('back-to-top')
    if not name:
        if required: raise ValueError('已明确导出置顶切图，请填写 backToTopFile')
        return None
    file=Path(root)/name
    if not file.is_file(): raise ValueError('置顶切图文件不存在：'+str(file))
    with Image.open(file) as im:
        if im.format!='PNG' or im.size!=(100,100) or im.mode!='RGBA' or im.getchannel('A').getextrema()!=(0,255):
            raise ValueError('置顶切图应为100×100透明PNG')
    return file

def exported_items(cfg):
    enabled=cfg.get('backToTopExport',False)
    if not isinstance(enabled,bool): raise ValueError('backToTopExport 需为明确布尔值')
    selected = []
    allowed = planned_keys(icon_groups(cfg, resolve_scope(cfg))) if 'icons' in cfg else None
    for item in cfg.get('deliveryItems', []):
        if not enabled and is_back_to_top(item):
            continue
        if item['module'] == 'game' and Path(item['path']).suffix.lower() == '.png' and not has_color_game_design(cfg):
            continue
        if item['module'] in ICON_DIRS:
            key = canonical_key(item['key'])
            module = 'message' if key.startswith('message:') else item['module']
            item = dict(item, module=module, key=key)
        if (allowed is not None and item['module'] in ICON_DIRS and item['state'] != 'vector'
                and canonical_key(item['key']) not in allowed):
            continue
        selected.append(item)
    return selected

def validate_colors(cfg):
    import re
    colors=cfg.get('colors',{})
    errors=[key for key,_ in COLOR_ROLES if not isinstance(colors.get(key),str)
            or not re.fullmatch(r'#[0-9A-Fa-f]{6}',colors[key])]
    if errors: raise ValueError('交付说明需包含已确认的11个六位HEX色值，缺失或无效：'+', '.join(errors))
    return colors

def naming_rows(items,paths=None):
    rows=[]
    for item in items:
        module=item['module']
        if module not in ICON_DIRS and not is_back_to_top(item) and module!='topbar': continue
        width,height=item.get('size',ICON_SIZES.get(module,(100,100) if is_back_to_top(item) else (46,46)))
        rows.append({'名称':item['label'],'内部标识':item['key'],'模块':module,'状态':item['state'],
                     '宽':width,'高':height,'交付路径':str((paths or {}).get(item['key'],item['path'])).replace('\\','/'),
                     '制作方式':item['method']})
    return rows

def write_naming_json(path,items,paths=None):
    save(path,naming_rows(items,paths))
    return str(path)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode('utf-8')).hexdigest()

def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def save(path,value):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    temp.replace(path)

def field_value(cfg,root,field):
    if field=='starterSelection':
        from selection_hook import check_selection, starter_snapshot
        result=check_selection(cfg,stage='extract')
        if not result['selectionReady']: raise ValueError('；'.join(result['errors']))
        return starter_snapshot(cfg)
    if field=='initialSelection':
        from selection_hook import check_selection, selection_snapshot
        result=check_selection(cfg,require_confirmed=False)
        if not result['ok']: raise ValueError('；'.join(result['errors']))
        return selection_snapshot(cfg)
    value=cfg[field]
    if field=='referencePrompt':
        return (Path(root)/value).read_text(encoding='utf-8-sig')
    if field=='iconSamples':
        return [{'key':item['key'],'fingerprint':hashlib.sha256((Path(root)/item['path']).read_bytes()).hexdigest()} for item in value]
    return value

def confirm_field(cfg,root,field,utterance):
    if not utterance.strip(): raise ValueError('必须记录用户实际确认回复')
    value=field_value(cfg,root,field)
    cfg.setdefault('confirmations',{})[field]={'status':'confirmed','fingerprint':digest(value),'utterance':utterance}
    if field=='iconSamples':
        for item in cfg['iconSamples']: confirm_artifact(cfg,root,item['key'],utterance)

def require_confirmation(cfg,root,field):
    record=cfg.get('confirmations',{}).get(field,{})
    if record.get('status')!='confirmed' or record.get('fingerprint')!=digest(field_value(cfg,root,field)):
        raise ValueError(f'{field} 尚未确认或已修改，请展示当前版本并记录用户确认')

def propose_account(cfg):
    """An explicit demo proposal; caller must obtain confirmation before rendering."""
    template=cfg.get('authTemplate',{})
    proposal={key:list(template.get(key,[])) for key in ('topbar','midnav','bottomnav')}
    for key in proposal:
        proposal[key]=[('账户' if value.lower() in ('登录','登入','login') else '消息')
                       if value.lower() in AUTH_LABELS else value for value in proposal[key]]
    proposal['account']='示例头像、昵称“玩家”、VIP 1、余额 **** 与隐藏金额开关；示例数据非真实账户'
    cfg.update(authState='loggedIn',authTemplate=proposal,accountDefault=True,
               accountData={'nickname':'玩家','vip':'VIP 1','balance':'****','isDemo':True})
    cfg.setdefault('confirmations',{}).pop('authTemplate',None)
    return proposal

def merge_cache(path,base,groups,items=None):
    """New stage/groups are additive; changes to an existing design remain blocked."""
    path=Path(path)
    record=load(path) if path.exists() else {'version':2,'base':base,'groups':{}}
    if not isinstance(record,dict) or record.get('version')!=2:
        raise ValueError('旧缓存格式不具备分阶段来源记录，请使用新输出目录，保留旧回执')
    if record['base']!=base: raise ValueError('设计来源已改变，请使用新输出目录')
    for group,value in groups.items():
        if group in record['groups'] and record['groups'][group]!=value:
            raise ValueError(f'{group} 已确认的图标来源已改变，请使用新输出目录或单图修改入口')
    record['groups'].update(groups)
    record.setdefault('items',{})
    for key,value in (items or {}).items():
        if key in record['items'] and record['items'][key]!=value:
            raise ValueError(f'{key} 来源已改变，请使用单图修改入口或新输出目录')
    record['items'].update(items or {})
    save(path,record)
    return record

def semantic_requirements(name):
    required={'search':'单一放大镜，圆环与斜柄，不加入皇冠',
              'bet-history':'投注记录单据/清单，不用游戏手柄替代',
              'message-read':'打开的信封，明确露出信纸及文字线',
              'message-unread':'闭合信封，清楚的封口折线',
              'announcement':'公告喇叭', 'notification':'通知气泡',
              'table-games':'扇形扑克牌与花色', 'lottery':'彩票球与数字',
              'slots':'老虎机转轮和数字7', 'sports':'足球或体育球类',
              'esports':'电竞耳机', 'popular':'火焰', 'favorites':'五角收藏星',
              'recent':'时钟和指针', 'trial':'游戏手柄', 'blockchain':'相连区块',
              'rooster':'公鸡', 'live-casino':'真人荷官', 'fishing':'鱼或鲨鱼',
              'tasks':'任务清单与清楚的勾选', 'vip':'皇冠', 'support':'客服耳机'}
    return required.get(name,'对应功能的清楚图形，避免其他功能混入')

def fit_subject(image,size,padding=4):
    from PIL import ImageOps
    image=image.convert('RGBA')
    bounds=image.getchannel('A').getbbox()
    if not bounds: raise ValueError('图形为空')
    subject=ImageOps.contain(image.crop(bounds),(size[0]-2*padding,size[1]-2*padding),Image.Resampling.LANCZOS)
    output=Image.new('RGBA',size)
    output.alpha_composite(subject,((size[0]-subject.width)//2,(size[1]-subject.height)//2))
    return output

def register(cfg,root,key,path,module,label,state='default',method='generated',prompt_file=None,size=None):
    path=Path(path).resolve(); root=Path(root).resolve()
    if not path.is_relative_to(root): raise ValueError('成品写入范围必须位于本任务目录')
    fingerprint=hashlib.sha256(path.read_bytes()).hexdigest()
    canonical = canonical_key(key)
    if canonical.startswith('message:'):
        module = 'message'
    existing=next((item for item in cfg.get('deliveryItems',[]) if canonical_key(item['key'])==canonical),None)
    if existing and existing.get('fingerprint')==fingerprint:
        existing.update(path=str(path.relative_to(root)),module=module)
        return existing
    key = existing['key'] if existing else canonical
    item={'key':key,'path':str(path.relative_to(root)),'module':module,'label':label,'state':state,
          'method':method,'fingerprint':fingerprint,'version':(existing or {}).get('version',0)+1,
          'status':'draft','semanticReview':'pending','visualReview':'pending'}
    if module in ICON_DIRS:
        if ':' not in key and not key.startswith(module+'-'): raise ValueError('图标key需为模块:功能:状态')
        item['id']=key.split(':')[1] if ':' in key else key.split('-',1)[1].rsplit('-',1)[0]
    if size: item['size']=list(size)
    if prompt_file: item['promptFile']=str(Path(prompt_file).resolve().relative_to(root))
    cfg['deliveryItems']=[i for i in cfg.get('deliveryItems',[]) if i['key']!=key]+[item]
    return item

def confirm_artifact(cfg,root,key,utterance):
    if not utterance.strip(): raise ValueError('必须记录用户实际确认回复')
    item=next(i for i in cfg['deliveryItems'] if i['key']==key)
    actual=hashlib.sha256((Path(root)/item['path']).read_bytes()).hexdigest()
    if actual!=item['fingerprint']: raise ValueError('成品内容已变化，请先登记新版本')
    item.update(status='confirmed',confirmation={'utterance':utterance,'fingerprint':actual})

def check_state_masks(idle, active, name):
    with Image.open(idle) as first, Image.open(active) as second:
        if first.getchannel('A').tobytes() != second.getchannel('A').tobytes():
            raise ValueError(f'底部 {name} 两态仅改色，但透明轮廓或镂空不同')


def audit(cfg,root,structural_only=False):
    from xml.etree import ElementTree as ET
    root=Path(root); errors=[]; seen=set(); counts={}
    items=exported_items(cfg)
    if not items: errors.append('缺少deliveryItems清单')
    for item in items:
        key=canonical_key(item['key']); file=root/item['path']; module=item['module']
        if not file.resolve().is_relative_to(root.resolve()):
            errors.append(f'成品超出本任务目录：{key}'); continue
        if key in seen: errors.append(f'重复键：{key}')
        seen.add(key); counts[module]=counts.get(module,0)+1
        if not file.is_file(): errors.append(f'缺失：{key}'); continue
        if hashlib.sha256(file.read_bytes()).hexdigest()!=item.get('fingerprint'):
            errors.append(f'版本不一致：{key}')
        if module in ICON_DIRS:
            if file.suffix.lower()=='.png':
                with Image.open(file) as im:
                    if im.size!=ICON_SIZES[module] or im.mode!='RGBA': errors.append(f'尺寸/格式：{key}')
                    elif im.getchannel('A').getextrema()!=(0,255) or im.getchannel('A').getpixel((0,0))!=0:
                        errors.append(f'透明背景：{key}')
            elif module=='game' and file.suffix.lower()=='.svg':
                svg=ET.parse(file).getroot()
                if svg.get('viewBox','').split()!=['0','0','100','76'] or any(n.tag.rsplit('}',1)[-1] in ('image','foreignObject') for n in svg.iter()):
                    errors.append(f'矢量画布/位图：{key}')
            else: errors.append(f'不支持图标格式：{key}')
        if not structural_only and (item.get('semanticReview')!='passed' or item.get('visualReview')!='passed'):
            errors.append(f'尚未完成语义/视觉检查：{key}')
        if item.get('promptFile') and not (root/item['promptFile']).is_file(): errors.append(f'缺少实际提示词：{key}')
        from icon_provenance import requires_image_engine, check_origin
        if requires_image_engine(cfg, item, root): errors.extend(check_origin(item, root))
    if 'icons' in cfg:
        required = planned_keys(icon_groups(cfg,resolve_scope(cfg)))
    else:
        required = {canonical_key(key) for key in cfg.get('requiredIconKeys', [])}
        if not has_color_game_design(cfg):
            required = {k for k in required if not (k.startswith('game:') and k.endswith(':default'))}
    for key in sorted(required - seen):
        errors.append('本次清单漏图标状态：'+key)
    if not structural_only and (cfg.get('pageLayoutReviewRequired') or cfg.get('layoutSpec')
                                or cfg.get('pageLayoutTargets') or cfg.get('pageReviews')):
        from page_layout_audit import require_page_reviews
        errors.extend(require_page_reviews(cfg, root, items))
    if color_only(cfg):
        pairs = {}
        for item in items:
            if item['module'] == 'bottom':
                pairs.setdefault(item['id'], {})[item['state']] = root/item['path']
        for name, pair in pairs.items():
            if all(pair.get(state) and pair[state].is_file() for state in ('idle', 'active')):
                try:
                    check_state_masks(pair['idle'], pair['active'], name)
                except ValueError as exc:
                    errors.append(str(exc))
    if cfg.get('sidebar',{}).get('enabled') and 'sidebar' not in cfg.get('excludedModules',[]) and not any(i['module']=='sidebar' for i in items):
        errors.append('侧栏已启用但缺少侧栏图标清单')
    if 'icons' in cfg or any(i['module']=='game' for i in cfg.get('deliveryItems', [])):
        from game_type_vectors import LABELS
        vectors=[i for i in items if i['module']=='game' and Path(i['path']).suffix.lower()=='.svg']
        if len(vectors)!=13 or {i.get('id') for i in vectors}!=set(LABELS):
            errors.append('游戏类型必须完整提供规范13类纯矢量设计')
    return {'ok':not errors,'errors':errors,'counts':counts,'total':len(items)}

def package(cfg,root):
    import shutil
    colors=validate_colors(cfg)
    button=back_to_top_export_file(cfg,root)
    report=audit(cfg,root)
    if not report['ok']: raise ValueError('\n'.join(report['errors']))
    root=Path(root).resolve(); output=root/cfg.get('deliveryFolder','AI定制生成-交付包')
    if not output.resolve().is_relative_to(root): raise ValueError('交付目录必须位于本任务目录')
    items=exported_items(cfg)
    # A narrowed or regrouped delivery gets its own directory; the previous package is a revision.
    expected_icons = {f"{ICON_DIRS[i['module']]}/{Path(i['path']).name}" for i in items if i['module'] in ICON_DIRS}
    base = output
    version = 1
    while output.is_dir():
        existing_icons = {p.relative_to(output).as_posix() for folder in ICON_DIRS.values()
                          for p in (output/folder).glob('*') if p.is_file() and p.suffix.lower() in ('.png','.svg')}
        if existing_icons.issubset(expected_icons):
            break
        version += 1
        output = base.with_name(f'{base.name}-v{version}')
    output.mkdir(parents=True,exist_ok=True)
    modules={}; names=[]; destinations={}
    for item in items:
        source=root/item['path']; module=item['module']
        if is_back_to_top(item):
            dest=output/BACK_TO_TOP_RESOURCE
        else:
            group=ICON_DIRS.get(module,'顶部栏' if module=='topbar' else 'AI首页设计图')
            destname = source.name if module in ICON_DIRS or module=='topbar' else item['label']+'-'+item['state']+source.suffix
            dest=output/group/destname
        dest.parent.mkdir(exist_ok=True)
        if source.resolve()!=dest.resolve(): shutil.copy2(source,dest)
        relative=dest.relative_to(output).as_posix(); names.append(relative); destinations[item['key']]=relative
        text=f"\n## {item['label']} · {item['state']}\n\n交付：`{relative}`\n\n"
        if item.get('promptFile'):
            text+='实际生图提示词：\n\n```text\n'+(root/item['promptFile']).read_text(encoding='utf-8-sig').strip()+'\n```\n'
        else: text+='制作方式：'+item['method']+'。本项未额外调用生图。\n'
        # Extra glyph/cutout sources stay in the naming table, not misleading homepage prompt sections.
        if module in MODULES: modules.setdefault(module,[]).append(text)
    if button is not None:
        dest=output/BACK_TO_TOP_RESOURCE;dest.parent.mkdir(exist_ok=True)
        if button.resolve()!=dest.resolve(): shutil.copy2(button,dest)
        if BACK_TO_TOP_RESOURCE not in names: names.append(BACK_TO_TOP_RESOURCE)
        if not any(is_back_to_top(item) for item in items):
            items=items+[{'key':'common:back-to-top','path':str(button),'module':'back-to-top',
                         'label':'置顶按钮','state':'default','size':[100,100],'method':'业主明确要求的置顶切图'}]
            destinations['common:back-to-top']=BACK_TO_TOP_RESOURCE
            report['counts']['back-to-top']=report['counts'].get('back-to-top',0)+1
            report['total']+=1
    archive_legacy_deliverables(root,output,export_button=button is not None)
    promptdir=output/'AI生图提示词'; promptdir.mkdir(exist_ok=True)
    for module,sections in modules.items():
        if module in ICON_DIRS:
            continue  # Icons always receive portable batched prompts, including extracted/SVG assets.
        filename=MODULES[module]+'提示词.md'
        (promptdir/filename).write_text('# '+MODULES[module]+'提示词\n'+''.join(sections),encoding='utf-8')
        names.append('AI生图提示词/'+filename)
    from icon_prompt_delivery import export_prompts
    names.extend(export_prompts(cfg,root,output,items,destinations))
    from prompt_guard import validate_delivery, write_report
    prompt_report = validate_delivery(output)
    write_report(output/'提示词校验.json', prompt_report)
    if not prompt_report['ok']:
        raise ValueError('图标提示词校验未通过：\n'+'\n'.join(prompt_report['errors']))
    names.append('提示词校验.json')
    from icon_provenance import requires_image_engine
    color_items = [dict(item, deliveryPath=destinations[item['key']]) for item in items if requires_image_engine(cfg, item, root)]
    if color_items:
        save(output/'图标生成来源.json', {'taskRoot': str(root), 'items': color_items})
        names.append('图标生成来源.json')
    write_naming_json(output/'切图命名对照.json',items,destinations)
    names.append('切图命名对照.json')
    names.extend(build_previews(cfg,root,output))
    png_count=sum(Path(item['path']).suffix.lower()=='.png' for item in items if item['module'] in ICON_DIRS or item['module']=='topbar' or is_back_to_top(item))
    svg_count=sum(Path(item['path']).suffix.lower()=='.svg' for item in items if item['module'] in ICON_DIRS)
    color_table='\n'.join('| '+label+' | '+key+' | '+colors[key].upper()+' |' for key,label in COLOR_ROLES)
    note=('# 交付说明\n\n本包按本次可见入口与已确认版式交付。图标只提供一张总览，'
          f'本次共交付 {png_count} 枚PNG、{svg_count} 枚SVG图标。命名、状态、尺寸和文件路径见切图命名对照.json。\n\n'
          '## 版式11色\n\n| 角色 | Key | HEX |\n|---|---|---|\n'+color_table+
          '\n\nhome_bg 默认沿用 bg_1；neutral_3 默认 #CCCCCC，均不增加用户选色数量。'
          '\n置顶按钮切图仅在 backToTopExport=true 时交付，单独放在置顶按钮文件夹。\n')
    (output/'交付说明.md').write_text(note,encoding='utf-8');names.append('交付说明.md')
    save(output/'final-delivery.json',{'status':'complete','counts':report['counts'],'files':names,'packageName':output.name,'gameIconStyle':cfg.get('gameIconStyle','monochrome'),'colors':{key:colors[key] for key,_ in COLOR_ROLES}})
    cfg['finalDelivery']={'root':str(output),'files':names,'status':'complete'}
    return str(output)

def archive_legacy_deliverables(root,output,*,export_button=False):
    """Preserve retired generated files outside the final package; never recurse/delete user files."""
    import shutil
    root=Path(root).resolve();output=Path(output).resolve()
    if not output.is_relative_to(root): raise ValueError('交付目录必须位于本任务目录')
    retired=['切图命名对照.csv','中部导航预览.png','底部导航预览.png','游戏类型预览.png',
             '侧边栏图标预览.png','13类游戏矢量预览.png',
             'x-1-1/common/common/comm_btn_top.png','ID-1-1/common/common/comm_btn_top.png']
    if not export_button: retired.append(BACK_TO_TOP_RESOURCE)
    for relative in retired:
        file=(output/relative).resolve()
        if not file.is_relative_to(output): raise ValueError('无效旧交付路径')
        if not file.is_file(): continue
        dest=root/'work/delivery-archive'/hashlib.sha256(file.read_bytes()).hexdigest()[:12]/relative
        dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.exists(): file.unlink()
        else: shutil.move(str(file),str(dest))
    # Remove only these verified empty legacy directories.
    for relative in ['x-1-1/common/common','x-1-1/common','x-1-1',
                     'ID-1-1/common/common','ID-1-1/common','ID-1-1','置顶按钮']:
        folder=(output/relative).resolve()
        if folder.is_relative_to(output) and folder.is_dir() and not any(folder.iterdir()): folder.rmdir()

def build_previews(cfg,root,output):
    from preview_layout import build_overview
    output=Path(output)
    if not any((output/folder).is_dir() for folder in ICON_DIRS.values()): return []
    build_overview(output,output/'图标总览.png',style=cfg.get('bottomIconSpec','default'),
                   include_color=has_color_game_design(cfg))
    return ['图标总览.png']
