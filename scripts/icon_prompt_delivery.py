"""Portable, batched regeneration prompts for every icon production route."""
import json
import math
from pathlib import Path
from PIL import Image, ImageOps

from icon_scope import ICON_DIRS, has_color_game_design
from icon_style import ensure_module_preset, compose_prompt

TITLES = ICON_DIRS


def prompt_title(module):
    return "消息图标" if module == "message" else TITLES[module] + "图标"


def plan_batches(items, limit=20, *, include_color=True):
    """Plan raster batches. Native game vectors are delivered separately."""
    if not isinstance(limit,int) or not 1 <= limit <= 20:
        raise ValueError('iconPromptBatchSize需为1–20的整数')
    groups = {}
    for module in TITLES:
        chosen = {}
        for item in items:
            if item['module'] != module: continue
            if module == 'game' and (not include_color or Path(item['path']).suffix.lower() != '.png'):
                continue
            identity = (item.get('id',item['key'].split(':')[1]), item['state'])
            if module == 'game': identity = (identity[0], 'default')
            if identity not in chosen or Path(item['path']).suffix.lower() == '.png':
                chosen[identity] = item
        groups[module] = list(chosen.values())
    plans = []
    for module, entries in groups.items():
        if module == 'bottom':
            priority = {'home':0,'promos':1,'deposit':2,'withdraw':3,'profile':4}
            # Both states share a stable function order even with differently ordered inputs.
            order = {item.get('id',item['key'].split(':')[1]):i for i,item in enumerate(entries)}
            entries.sort(key=lambda i:(priority.get(i.get('id'),5),order[i.get('id',i['key'].split(':')[1])]))
            states = list(dict.fromkeys(['idle','active']+[i['state'] for i in entries]))
            for state in states:
                subset = [i for i in entries if i['state']==state]
                cap = 21 if limit == 20 else limit
                plans.extend((module, subset[j:j+cap]) for j in range(0,len(subset),cap))
        else:
            plans.extend((module,entries[j:j+limit]) for j in range(0,len(entries),limit))
    return plans


def format_icon_prompt(material, rendering, subject, negative):
    """Keep the combined prompt usable when copied apart from the other sections."""
    combined = subject + '\n\n' + material + '\n' + rendering
    parts = (('材质提示词', material), ('渲染风格提示词', rendering),
             ('整合版', combined), ('负面提示词', negative))
    return '\n\n'.join(f'**{heading}：**  \n{body}' for heading, body in parts)


def raster_icon_prompt(cfg, module, subject, background=None, *, root=None, batch_constraints=None):
    """Legacy material/rendering inputs are completed once from the real image."""
    if root is None: raise ValueError('组合图标提示词需要任务根目录以读取真实参考图')
    preset = ensure_module_preset(cfg, module, Path(root), subject)
    ref = cfg.get('iconStyleReferences', {}).get(module, {})
    return compose_prompt({'subject': subject, 'negative_auto': ref.get('negative_auto', []),
                           'negative': ref.get('negative', '')}, preset, batch_constraints=batch_constraints)


def export_prompts(cfg, root, output, items, destinations):
    from delivery_support import semantic_requirements
    root=Path(root); output=Path(output)
    promptdir=output/'AI生图提示词'; promptdir.mkdir(parents=True,exist_ok=True)
    refdir=output/'模板图/图标'
    plans=plan_batches(items,cfg.get('iconPromptBatchSize',20),include_color=has_color_game_design(cfg))
    if plans:
        refdir.mkdir(parents=True,exist_ok=True)
    sections={}; files=[]; manifest=[]; guide=[]
    presets = {}
    for module, batch in plans:
        if module not in presets:
            presets[module] = ensure_module_preset(cfg, module, root, '；'.join(item['label'] for item in batch))
            target = output/'参考资料/风格预设'/(module+'.json')
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(presets[module], ensure_ascii=False, indent=2), encoding='utf-8')
            files.append(target.relative_to(output).as_posix())
    # The completed page supplies visual authority; the batch board supplies placement.
    page_refs={}
    active_modules = {module for module, _ in plans}
    for group,source in cfg.get('iconStyleReferences',{}).items():
        if group not in active_modules: continue
        image_path=source.get('image') or cfg.get('finished') or cfg.get('reference')
        if not image_path: continue
        image_path=root/image_path
        if not image_path.is_file(): continue
        with Image.open(image_path) as page:
            x,y,width,height=source.get('rect', [0,0,page.width,page.height])
            if min(x,y)<0 or min(width,height)<=0 or x+width>page.width or y+height>page.height:
                raise ValueError('页面图标参考局部超出图片范围：'+group)
            crop=page.crop((round(x),round(y),round(x+width),round(y+height)))
        target=output/'参考资料/页面图标'/(group+'.png')
        target.parent.mkdir(parents=True,exist_ok=True);crop.save(target)
        path=target.relative_to(output).as_posix();files.append(path);page_refs[group]=path
    palette='、'.join(f'{k} {v}' for k,v in cfg.get('colors',{}).items())
    for number,(module,batch) in enumerate(plans,1):
        title=TITLES[module]; count=len(batch); cols=math.ceil(math.sqrt(count))
        canvas=Image.new('RGBA',(1536,1536)); cell=1536/cols
        rows=[]; descriptions=[]
        for index,item in enumerate(batch):
            file=root/item['path']
            if file.suffix.lower()=='.svg':
                from icon_preview import render_svg
                glyph=render_svg(file)
            else:
                with Image.open(file) as im: glyph=im.convert('RGBA')
            glyph=ImageOps.contain(glyph,(round(cell*.6),round(cell*.6)),Image.Resampling.LANCZOS)
            canvas.alpha_composite(glyph,(round((index%cols+.5)*cell-glyph.width/2),round((index//cols+.5)*cell-glyph.height/2)))
            name=item.get('id',item['key'].split(':')[1])
            state={'idle':'未选中','active':'选中','vector':'默认'}.get(item['state'],'默认')
            pos=f'第{index//cols+1}行第{index%cols+1}列'
            meaning=cfg.get('iconMeanings',{}).get(name,semantic_requirements(name))
            if (module,name)==('mid','promos'): meaning='带缺口的优惠券，不画礼盒'
            elif name=='promos': meaning='礼盒，盒身、蝴蝶结与丝带分开'
            elif name=='share': meaning='分享赚钱，多人群像，不用立即分享箭头'
            elif name=='share-now': meaning='立即分享，向外分享箭头，不用多人群像'
            size=item.get('size',[100,76] if module=='game' else [70,70] if module=='bottom' else [80,70])
            descriptions.append(f'{pos}：{item["label"]}，{state}。{meaning}。切图{size[0]}×{size[1]}px。')
            rows.append({'key':item['key'],'位置':pos,'功能':item['label'],'状态':state,
                         '尺寸':size,'交付路径':destinations[item['key']],'制作方式':item['method']})
        reference=refdir/f'{number:02d}-{title}.png'; canvas.save(reference)
        relative=reference.relative_to(output).as_posix(); files.append(relative)
        visual_refs=[page_refs[module]] if module in page_refs else []
        authority=('已生成页面中的图标局部是首要视觉依据，决定轮廓、配色、材质、线宽、镂空和状态。页面已出现的功能沿用其实际图标；页面未出现的功能按同组页面画风补齐自身语义。批次模板只决定功能清单和网格位置，不能覆盖页面画风。' if visual_refs else '本任务缺少已生成页面的图标局部；请补充对应页面或其图标局部作为首要视觉参考，当前模板只供功能和位置参考，不冒称页面取样。')
        subject = (f'制作{count}枚{prompt_title(module)}，输出PNG图标素材板。1:1正方形素材板，建议2048×2048px，平台受限时用1536×1536px。'
                   f'按{cols}行×{cols}列隐形网格排列。每枚等比居中，控制在格子宽高的60%内。')
        if cols * cols > count:
            subject += f'最后{cols * cols - count}格留空。'
        subject += '\n' + authority + '\n' + '\n'.join(descriptions)
        # Color and its proportions come exclusively from the locked group preset.
        subject += '\n逐格核对数量、功能和状态，保留主体要求的字形或数字，素材彼此分离。'
        if module == 'game':
            subject += '鱼形只用于捕鱼。'
        prompt = raster_icon_prompt(cfg, module, subject,
                                    root=root, batch_constraints='整张素材板为1:1；数量、网格及空格按主体清单；每格一个完整图标，等比居中，素材彼此分离，不画网格线。')
        section=f'\n## 第{number:02d}批 · {count}枚 · 1:1\n\n[本批模板原图]({reference.resolve().as_posix()}) · 模板同时提供排布和画风参考；位置与状态按下表对应。\n\n| 位置 | 功能 | 状态 | 切图尺寸 | 文件名 |\n|---|---|---|---|---|\n'
        if visual_refs:
            section=section.replace(' · 模板同时提供排布和画风参考；位置与状态按下表对应。',' · 模板用于清单与位置；页面图标决定画风。\n\n页面图标参考：'+ '、'.join(f'[局部 {i+1}]({(output/path).resolve().as_posix()})' for i,path in enumerate(visual_refs)))
        section+=''.join(f'| {r["位置"]} | {r["功能"]} | {r["状态"]} | {r["尺寸"][0]}×{r["尺寸"][1]}px | {Path(r["交付路径"]).name} |\n' for r in rows)
        section+='\n[锁定风格预设]('+(output/'参考资料/风格预设'/(module+'.json')).resolve().as_posix()+')\n'
        # Production methods stay in 批次清单.json; the copyable file keeps only what a platform needs.
        section+='\n'+prompt+'\n'
        sections.setdefault(module,[]).append(section)
        manifest.append({'批次':number,'模块':module,'数量':count,'比例':'1:1','模板原图':relative,'参考图':relative,'页面图标参考':visual_refs,'风格预设':'参考资料/风格预设/'+module+'.json','风格指纹':presets[module]['styleSha256'],'清单':rows})
        promptfile=promptdir/(prompt_title(module)+'提示词.md')
        guide.append(f'| {number:02d} · {title} · {count}枚 | [模板原图]({reference.resolve().as_posix()}) | [提示词]({promptfile.resolve().as_posix()}) |\n')
    for module,body in sections.items():
        file=promptdir/(prompt_title(module)+'提示词.md')
        file.write_text('# '+prompt_title(module)+'分批提示词\n\n所有制作路线均提供本文件。每次复制一批，上传已生成页面图标局部和对应批次模板。以下为可复用重生成提示词，不代表每枚曾调用过网关。\n'+''.join(body),encoding='utf-8')
        files.append(file.relative_to(output).as_posix())
    vectors = [item for item in items if item['module']=='game' and Path(item['path']).suffix.lower()=='.svg']
    if vectors:
        vector_doc = output/'制作说明/游戏类型SVG制作说明.md'
        vector_doc.parent.mkdir(parents=True, exist_ok=True)
        color = cfg.get('gameVectorColor') or '定稿中同类图标的单色'
        material = f'使用{color}填充。沿用原生矢量轮廓、镂空与蒙版。'
        rendering = '正视平面矢量，等比居中，每枚使用100×76px透明画布，交付可编辑SVG路径。'
        names = '、'.join(item['label'] for item in vectors)
        subject = f'逐类制作{len(vectors)}枚单色游戏图标：{names}。保留各自识别符号及路径比例。'
        negative = '位图嵌入，三维挤出，投影，非等比拉伸，镂空填死，蒙版失效，多余背景。'
        instructions = ('# 游戏类型SVG本地制作说明\n\n'
                        '本文件供AI或技术人员使用本地矢量工具制作，不复制到第三方图片生成平台。'
                        '第三方平台只生成PNG；本地制作的矢量文件另行交付。\n\n'
                        '## 单色矢量制作\n\n') + format_icon_prompt(material, rendering, subject, negative) + '\n\n'
        instructions += ''.join(f'- {item["label"]} · `{destinations[item["key"]]}`\n' for item in vectors)
        vector_doc.write_text(instructions, encoding='utf-8')
        files.append(vector_doc.relative_to(output).as_posix())
        if 'game' not in sections:
            # Repackaging a monochrome delivery removes the old mixed-purpose prompt.
            legacy_prompt = promptdir/'游戏类型图标提示词.md'
            if legacy_prompt.is_file(): legacy_prompt.unlink()
    if plans:
        note=output/'图标生成说明.md'
        note.write_text('# 图标模板与分批重生成\n\n共'+str(len(plans))+'批。每批同时交付真实PNG模板原图与提示词，模板确定网格排布与功能清单，已生成页面图标决定轮廓、颜色、材质和状态。提示词位于AI生图提示词，模板位于模板图/图标。每批仅含本次范围内的功能和状态，第三方平台只生成PNG。\n\n生成备注：选择1:1，上传对应批次模板与页面图标局部，复制该批「整合版」，平台设有负面提示词栏时单独粘贴「负面提示词」，单输入框平台将负面要求接在整合版后；建议2048×2048px，尺寸受限时使用1536×1536px。\n\n每批生成后检查数量与语义；漏图或错误仅补受影响单枚。分切后等比放入规定尺寸，不将整批图片缩成一枚。\n\n| 批次 | 模板原图 | 提示词 |\n|---|---|---|\n'+''.join(guide),encoding='utf-8')
        files.append(note.relative_to(output).as_posix())
        with note.open('a',encoding='utf-8') as guide_file:
            guide_file.write('\n页面图标是首要视觉参考，批次模板决定清单与位置。上传对应模板时，一并上传该批提示词中链接的页面图标局部，延续已生成页面的轮廓、配色、材质与状态。\n')
            if vectors:
                guide_file.write('\n本地矢量交付另见[游戏类型SVG制作说明]('+vector_doc.resolve().as_posix()+')，不复制到图片生成平台。\n')
        planfile=refdir/'批次清单.json'; planfile.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
        files.append(planfile.relative_to(output).as_posix())
    return files
