"""Local task operations. Only the explicit redraw action can call the gateway."""
import argparse
import hashlib
import shutil
import uuid
from pathlib import Path
from PIL import Image
import delivery_support as d
from icon_scope import bottom_style_prompt, canonical_key, icon_groups, resolve_scope, states

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['account-default','register','confirm','review','inventory','audit','package','replace','redraw'])
    parser.add_argument('manifest',type=Path)
    parser.add_argument('--key')
    parser.add_argument('--field',choices=['initialSelection','starterSelection','referencePrompt','authTemplate','iconSamples'])
    parser.add_argument('--utterance')
    parser.add_argument('--note')
    parser.add_argument('--aspect', action='append', choices=['semantic','style','geometry'],
                        help='仅登记本次实际核对的项目；可重复指定，省略表示本次三项均已查看')
    parser.add_argument('--asset',type=Path)
    parser.add_argument('--prompt-file',type=Path)
    parser.add_argument('--generation-evidence',type=Path,help='真实网关回执或第三方平台回传来源JSON')
    parser.add_argument('--module',choices=list(d.MODULES))
    parser.add_argument('--label')
    parser.add_argument('--state',default='default')
    parser.add_argument('--structural-only',action='store_true')
    args=parser.parse_args(); path=args.manifest.resolve(); root=path.parent
    cfg=d.load(path)
    if args.action=='account-default': result=d.propose_account(cfg)
    elif args.action=='register':
        if not all((args.key,args.asset,args.module,args.label)): parser.error('register需要--key、--asset、--module、--label')
        asset=(root/args.asset).resolve()
        size=d.ICON_SIZES.get(args.module)
        prompt=(root/args.prompt_file).resolve() if args.prompt_file else None
        result=d.register(cfg,root,args.key,asset,args.module,args.label,args.state,'existing-approved-asset',prompt,size)
        if args.generation_evidence: result['generationEvidence']=d.load(root/args.generation_evidence)
    elif args.action=='confirm':
        if not args.utterance: parser.error('confirm需要--utterance记录真实用户回复')
        if args.field: d.confirm_field(cfg,root,args.field,args.utterance)
        elif args.key:
            item=next(i for i in cfg['deliveryItems'] if canonical_key(i['key'])==canonical_key(args.key))
            d.confirm_artifact(cfg,root,item['key'],args.utterance)
        else: parser.error('confirm需要--field或--key')
        result={'confirmed':args.field or args.key}
    elif args.action=='review':
        if not args.key or not args.note: parser.error('review需要--key与实际视觉检查--note')
        item=next(i for i in cfg['deliveryItems'] if canonical_key(i['key'])==canonical_key(args.key))
        file = root/item['path']
        fingerprint = hashlib.sha256(file.read_bytes()).hexdigest()
        if fingerprint != item['fingerprint']:
            raise ValueError('文件已变更，请先登记当前版本再记录验收')
        evidence = dict(item.get('reviewEvidence', {}))
        observations = evidence.setdefault('observations', {})
        for aspect in args.aspect or ('semantic','style','geometry'):
            observations[aspect] = args.note
        evidence.update(note=args.note, fingerprint=fingerprint)
        if item['module'] in d.ICON_DIRS and file.suffix.lower() == '.png':
            with Image.open(file) as icon:
                evidence['canvas'] = list(icon.size)
                evidence['subjectBounds'] = icon.convert('RGBA').getchannel('A').getbbox()
        if 'semantic' in observations:
            item['semanticReview'] = 'passed'
        if 'style' in observations and 'geometry' in observations:
            item['visualReview'] = 'passed'
        item.update(reviewNote=args.note,reviewEvidence=evidence)
        result={'reviewed':args.key}
    elif args.action=='inventory':
        scope = resolve_scope(cfg)
        inventory = [{'module':group, 'id':name, 'states':list(states(group)), 'size':list(d.ICON_SIZES[group])}
                     for group,spec in icon_groups(cfg,scope).items() for name in spec['ids']]
        cfg['iconInventory'] = inventory
        visible = [{'module':group,'id':name,'size':list(d.ICON_SIZES[group])}
                   for group,spec in icon_groups(cfg,'visible').items() for name in spec['ids']]
        result = {'scope':scope,'visible':visible,'inventory':inventory,'mandatoryGameVectors':13}
    elif args.action=='audit':
        result=d.audit(cfg,root,args.structural_only)
        if not result['ok']:
            print(__import__('json').dumps(result,ensure_ascii=False,indent=2)); return 1
    elif args.action=='package': result={'directory':d.package(cfg,root)}
    else:
        if not args.key: parser.error('replace/redraw需要--key定位单枚图标')
        item=next(i for i in cfg['deliveryItems'] if canonical_key(i['key'])==canonical_key(args.key))
        if item['module'] not in d.ICON_DIRS: raise ValueError('本入口只修改单枚图标')
        target=(root/item['path']).resolve()
        if not target.is_relative_to(root): raise ValueError('目标必须位于任务目录')
        revision=root/'revisions'/args.key.replace(':','-')/uuid.uuid4().hex[:12]
        revision.mkdir(parents=True)
        shutil.copy2(target,revision/('previous'+target.suffix))
        d.save(revision/'previous-record.json',item)
        asset=args.asset
        promptfile=args.prompt_file
        if args.action=='redraw':
            import workflow as w
            board=Image.new('RGB',(512,512),'#333333')
            reference=w.load_image(target)
            w.fit(board,reference,(30,30,452,452))
            group = canonical_key(item['key']).split(':')[0]
            page_ref = cfg.get('iconStyleReferences', {}).get(group, {})
            image_path = page_ref.get('image') or cfg.get('finished')
            page_instruction = ''
            if page_ref.get('rect') and image_path:
                x,y,width,height = page_ref['rect']
                source = w.load_image(root/image_path)
                if min(x,y)<0 or min(width,height)<=0 or x+width>source.width or y+height>source.height:
                    raise ValueError('页面风格取样超出边界：'+group)
                board = Image.new('RGB',(1024,512),'#333333')
                w.fit(board,reference,(16,16,480,480))
                w.fit(board,source.crop((x,y,x+width,y+height)),(528,16,480,480))
                page_instruction = '左图定位待修功能，右图为定稿画风依据。' + page_ref.get('analysis','')
            required=d.semantic_requirements(item.get('id',item['label']))
            prompt=(promptfile.read_text(encoding='utf-8-sig') if promptfile else
                    f"重绘单枚{item['label']}图标。必需特征：{required}。")
            prompt+='\n独立图形，保留当前配色、原比例与镂空，主体居中，纯#FF00FF背景与镂空，无文字、底板、棋盘格或其他类别主体。'
            prompt += '\n' + page_instruction
            if group == 'message' and item.get('id') in ('message-read','message-unread'):
                prompt += '按定稿保持信封主体外接框比例及四周留白，检查封口和露纸。'
            if item['module'] == 'bottom':
                prompt += '\n' + bottom_style_prompt(cfg)
            promptfile=revision/'actual-prompt.txt'; promptfile.write_text(prompt,encoding='utf-8')
            w.paid(revision/'generation','image',dict(prompt=prompt,reference=w.encoded(board,'PNG'),width=1024,height=1024,imageModel=cfg.get('model',w.DEFAULT_MODEL)))
            asset=revision/'redrawn.png'
            w.cutout(revision/'generation/original',asset,d.ICON_SIZES[item['module']])
        if not asset: parser.error('replace需要--asset')
        with Image.open(asset) as image:
            if image.size!=d.ICON_SIZES[item['module']] or image.mode!='RGBA' or image.getchannel('A').getextrema()!=(0,255):
                raise ValueError('替换图标必须符合该模块尺寸和透明PNG格式')
        shutil.copy2(asset,target)
        if promptfile and not promptfile.resolve().is_relative_to(root):
            shutil.copy2(promptfile,revision/'actual-prompt.txt'); promptfile=revision/'actual-prompt.txt'
        registered = d.register(cfg,root,item['key'],target,item['module'],item['label'],item['state'],
                   'gateway-redraw' if args.action=='redraw' else 'local-replacement',promptfile,d.ICON_SIZES[item['module']])
        if args.action == 'redraw':
            source = revision/'generation/original'
            registered['generationEvidence'] = {'route': 'gateway', 'receipt': str((revision/'generation/receipt.json').relative_to(root)),
                'source': str(source.relative_to(root)), 'sourceFingerprint': hashlib.sha256(source.read_bytes()).hexdigest()}
        result={'updated':str(target),'version':next(i['version'] for i in cfg['deliveryItems'] if canonical_key(i['key'])==canonical_key(args.key)),
                'next':'展示新版并确认；完成语义/视觉检查后package会更新模块提示词和预览'}
    d.save(path,cfg)
    print(__import__('json').dumps(result,ensure_ascii=False,indent=2))
    return 0

if __name__=='__main__':
    try: raise SystemExit(main())
    except (OSError,KeyError,StopIteration,ValueError) as error: raise SystemExit(str(error))
