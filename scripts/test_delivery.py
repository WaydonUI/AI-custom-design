"""Offline regression checks; no image generation, network or Figma writes."""
import tempfile
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
import delivery_support as d
import workflow as w
from game_type_vectors import export_game_vectors
import game_type_vectors as game_vectors
from test_icon_style import analysis_fixture

def png(path,size,color='white'):
    image=Image.new('RGBA',size)
    ImageDraw.Draw(image).rounded_rectangle((8,8,size[0]-9,size[1]-9),radius=4,fill=color)
    image.save(path)
    return path

class DeliveryTests(unittest.TestCase):
    def setUp(self):
        # Offline tests supply vision responses; never call a real gateway.
        analyze = patch('icon_style.analyze_reference', side_effect=analysis_fixture)
        analyze.start(); self.addCleanup(analyze.stop)
        # These delivery fixtures start after the required dialogue. The actual
        # preflight is exercised separately in test_selection_hook/gateway_workflow.
        choice=patch.object(w,'require_generation_choice',return_value={'mode':'assistant'})
        choice.start();self.addCleanup(choice.stop)

    def test_prompt_export_includes_measured_completed_page_crop(self):
        from icon_prompt_delivery import export_prompts
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);output=root/'delivery'
            Image.new('RGB',(200,180),'#7543AB').save(root/'page.png')
            file=png(root/'icon.png',(70,70),'white')
            cfg={'colors':{},'iconStyleReferences':{'bottom':{
                'image':'page.png','rect':[30,40,60,50],'analysis':'页面淡紫轮廓'}}}
            item={'key':'bottom:home:idle','id':'home','module':'bottom','state':'idle',
                  'path':'icon.png','label':'首页','method':'local','size':[70,70]}
            files=export_prompts(cfg,root,output,[item],{item['key']:'底部导航/icon.png'})
            plan=json.loads((output/'模板图/图标/批次清单.json').read_text(encoding='utf-8'))
            path=plan[0]['页面图标参考'][0]
            self.assertIn(path,files)
            with Image.open(output/path) as crop:
                self.assertEqual(crop.size,(60,50))
                self.assertEqual(crop.getpixel((10,10)),(117,67,171))
            text=(output/'AI生图提示词/底部导航图标提示词.md').read_text(encoding='utf-8')
            self.assertIn('首要视觉依据',text)
            self.assertIn('页面淡紫轮廓', text.split('**材质提示词：**')[1].split('**渲染风格提示词：**')[0])
            combined = text.split('**整合版：**')[1].split('**负面提示词：**')[0]
            for detail in ('页面淡紫轮廓', '首页', '未选中', '70×70px', '第1行第1列', '背景'):
                self.assertIn(detail, combined)

    def test_lottery_batch_carries_subject_and_style_into_the_combined_prompt(self):
        from icon_prompt_delivery import export_prompts
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            png(root/'game.png', (100,76))
            cfg = {'gameIconStyle':'color', 'iconMeanings':{'lottery':'徽章球体中央为立体白色数字“7”'},
                   'iconStyleReferences':{'game':{'image':'game.png','rect':[0,0,100,76],
                       'material':'钴蓝色半透明树脂，外层包裹镀铬框架。',
                       'rendering':'柔和棚拍光，悬浮居中，轻微俯视。','negative':'数字错误，框架断裂。'}}}
            item = {'key':'game:lottery:default','module':'game','state':'default','path':'game.png',
                    'label':'彩票','method':'local','size':[100,76]}
            export_prompts(cfg,root,root/'delivery',[item],{item['key']:'游戏类型/game.png'})
            text = (root/'delivery/AI生图提示词/游戏类型图标提示词.md').read_text(encoding='utf-8')
            combined, negative = text.split('**整合版：**')[1].split('**负面提示词：**')
            for term in ('数字“7”','钴蓝色半透明树脂','银白镀铬金属','柔和棚拍光','轻微俯视','背景','100×76px'):
                self.assertIn(term, combined)
            self.assertIn('数字错误，框架断裂', negative)
            self.assertNotIn('渐变背景', combined)
            self.assertNotIn('SVG', text)
            self.assertIn('输出PNG图标素材板', combined)

    def test_gateway_uses_the_four_sections_and_observed_style_for_one_icon(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            png(root/'page.png', (100,100))
            cfg = {'finished':'page.png', 'iconStyleReferences':{'message':{
                'image':'page.png', 'rect':[0,0,80,70], 'material':'深蓝等宽描边。',
                'rendering':'正视平涂，圆头线帽。', 'negative':'封口粘连。'}}}
            with patch.object(w, 'paid', side_effect=RuntimeError('offline capture')) as capture:
                with self.assertRaisesRegex(RuntimeError, 'offline capture'):
                    w.icons(cfg, root, root/'out', 'sample', True)
            prompt = capture.call_args.args[2]['prompt']
            document = (capture.call_args.args[0].parent/'提示词.md').read_text(encoding='utf-8')
            self.assertEqual([line.strip() for line in document.splitlines() if line.startswith('**')],
                             ['**材质提示词：**', '**渲染风格提示词：**', '**整合版：**', '**负面提示词：**'])
            combined, negative = document.split('**整合版：**')[1].split('**负面提示词：**')
            for term in ('信封', '80×70px', '深蓝等宽描边', '正视平涂', '背景'):
                self.assertIn(term, combined)
            self.assertIn('封口粘连', negative)
            self.assertNotIn('树脂', prompt)

    def test_portable_prompt_plan_separates_messages_and_aligns_bottom_states(self):
        from icon_prompt_delivery import plan_batches
        catalog,_=w.required_icons(); rows=[]
        for module in ('message','mid','bottom','game'):
            for name in catalog[module]:
                for state in (('idle','active') if module=='bottom' else ('default',)):
                    rows.append({'key':f'{module}:{name}:{state}','id':name,'module':module,
                                 'state':state,'path':f'{module}-{name}-{state}.png'})
        for number in range(19):
            rows.append({'key':f'sidebar:entry-{number}:default','id':f'entry-{number}',
                         'module':'sidebar','state':'default','path':f'sidebar-{number}.png'})
        for name in catalog['game']:
            rows.append({'key':f'game:{name}:vector','id':name,'module':'game',
                         'state':'vector','path':name+'.svg'})
        batches=plan_batches(rows)
        self.assertEqual([len(batch) for _,batch in batches],[4,20,15,21,21,13,19])
        keys=[item['key'] for _,batch in batches for item in batch]
        self.assertEqual(len(keys),113)
        self.assertEqual(len(set(keys)),113)
        self.assertEqual([i['id'] for i in batches[4][1]],[i['id'] for i in batches[3][1]])
        self.assertEqual([i['id'] for i in batches[4][1]][:5],['home','promos','deposit','withdraw','profile'])

    def test_full_scope_covers_all_groups_and_both_bottom_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/'out'
            Image.new('RGB',(750,1334),'#242525').save(root/'home.png')
            cfg={'finished':'home.png','icons':{'bottom':{'rect':[0,0,750,124],'ids':['home']}},
                 'gameIconStyle':'color', 'sidebarIconIds':['tasks','support']}
            with patch.object(w,'paid') as paid:
                report=w.icons(cfg,root,out,'remaining',False,'spec')
                paid.assert_not_called()
            bottom=[key for key in report['items'] if key.startswith('bottom-')]
            mid=[key for key in report['items'] if key.startswith('mid-')]
            game=[key for key in report['items'] if key.startswith('game-')]
            self.assertEqual(len(bottom),42)
            self.assertEqual(len(mid),35)
            self.assertEqual(sum(k.startswith('message-') for k in report['items']),4)
            self.assertEqual(len(game),13)
            self.assertIn('bottom-withdraw-active',bottom)
            self.assertIn('bottom-my-records-active',bottom)
            self.assertIn('mid-more-default',mid)
            self.assertIn('sidebar-tasks-default',report['items'])
            self.assertIn('sidebar-support-default',report['items'])
            self.assertEqual(report['totalVectors'],13)

    def test_visible_union_ignores_retired_catalog_entries_and_empty_modules(self):
        from icon_scope import icon_groups, resolve_scope
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            Image.new('RGB',(150,150)).save(root/'page.png')
            cfg = {'finished':'page.png', 'iconScope':'spec', 'scopeAuthorization':'生成图标',
                   'midnav':None, 'sidebar':{'enabled':False}, 'icons':{
                       'sidebar':{'ids':['support']}, 'mid':{'ids':['vip','message-read']},
                       'bottom':{'ids':['vip'], 'idsByAuth':{
                           'loggedOut':['home','trial','signup','login','profile'],
                           'loggedIn':['home','promos','deposit','withdraw','profile']}}}}
            plan = w.icons(cfg,root,root/'work','remaining',False)
            self.assertEqual(plan['scope'],'visible')
            self.assertEqual(plan['totalVectors'],13)
            self.assertEqual(plan['total'],20)
            self.assertEqual(sum(key.startswith('bottom-') for key in plan['items']),16)
            self.assertNotIn('bottom-vip-idle',plan['items'])
            self.assertFalse(any(key.startswith(('sidebar-','mid-')) for key in plan['items']))
            self.assertFalse((root/'work').exists())
            cfg.update(specScopeRequest='按规范全量补齐底部功能',excludedModules=['sidebar','mid'])
            groups = icon_groups(cfg,resolve_scope(cfg))
            self.assertEqual(len(groups['bottom']['ids']),21)
            self.assertEqual(set(groups),{'bottom','message'})

    def test_linear_state_reuses_approved_alpha_and_detects_filled_interior(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            Image.new('RGB',(150,150),'navy').save(root/'page.png')
            base=Image.new('RGBA',(70,70))
            ImageDraw.Draw(base).rounded_rectangle((10,12,59,57),radius=5,outline='cyan',width=3)
            base.save(root/'home.png')
            refs={'bottom-home-active':{'asset':'home.png'}}
            for name in w.MESSAGE_ICONS:
                png(root/(name+'.png'),(80,70))
                refs['mid-'+name+'-default']={'asset':name+'.png'}
            cfg={'finished':'page.png','icons':{'bottom':{'ids':['home']}},
                 'iconVisualStyle':{'bottom':'linear'},'bottomStateColors':{'idle':'#ABCDEF','active':'#00FFFF'},
                 'homepageIconReferences':refs,
                 'iconStyleReferences':{group:{'image':'page.png','rect':[0,0,60,50],'analysis':'线性'}
                                        for group in ('bottom','message')},
                 'iconsBatchAuthorized':True,'scopeAuthorization':'生成图标'}
            with patch.object(w,'paid',side_effect=AssertionError('Unexpected gateway call')):
                w.icons(cfg,root,root/'work','sample',True)
                w.icons(cfg,root,root/'work','remaining',True)
            self.assertTrue(d.audit(cfg,root,True)['ok'])
            self.assertFalse((root/'中部导航').exists())
            self.assertFalse((root/'侧边栏').exists())
            self.assertEqual(len(list((root/'消息图标').glob('*.png'))),4)
            idle=next(item for item in cfg['deliveryItems'] if item['key']=='bottom:home:idle')
            self.assertEqual(idle['method'],'local-state-recolor')
            with Image.open(root/idle['path']) as image:
                self.assertEqual(image.getpixel((10,25)),(171,205,239,255))
                self.assertEqual(image.getchannel('A').tobytes(),base.getchannel('A').tobytes())
                wrong=image.copy()
            ImageDraw.Draw(wrong).rectangle((20,22,49,47),fill='white')
            wrong.save(root/idle['path'])
            d.register(cfg,root,idle['key'],root/idle['path'],'bottom','首页','idle',size=(70,70))
            self.assertTrue(any('镂空不同' in e for e in d.audit(cfg,root,True)['errors']))

    def test_full_inventory_audit_requires_each_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);file=png(root/'home-idle.png',(70,70))
            cfg={'requiredIconKeys':['bottom:home:idle','bottom:home:active']}
            d.register(cfg,root,'bottom:home:idle',file,'bottom','首页','idle','local',size=(70,70))
            report=d.audit(cfg,root,structural_only=True)
            self.assertFalse(report['ok'])
            self.assertTrue(any('bottom:home:active' in error for error in report['errors']))

    def test_geometry_observation_does_not_complete_style_or_semantic_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            file=png(root/'envelope.png',(80,70))
            cfg={}
            item=d.register(cfg,root,'message:message-read:default',file,'message','已读')
            manifest=root/'job.json'
            d.save(manifest,cfg)
            subprocess.run([sys.executable,'-X','utf8',str(Path(__file__).with_name('task_delivery.py')),
                            'review',str(manifest),'--key',item['key'],'--aspect','geometry',
                            '--note','检查主体边界及留白'],capture_output=True,check=True)
            reviewed=d.load(manifest)['deliveryItems'][0]
            self.assertEqual(reviewed['reviewEvidence']['subjectBounds'],[8,8,72,62])
            self.assertEqual(set(reviewed['reviewEvidence']['observations']),{'geometry'})
            self.assertEqual(reviewed['visualReview'],'pending')
            self.assertEqual(reviewed['semanticReview'],'pending')

    def test_reference_confirmation_tracks_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); file=root/'reference.md'; file.write_text('layout A',encoding='utf-8')
            cfg={'referencePrompt':'reference.md'}
            with self.assertRaises(ValueError): d.require_confirmation(cfg,root,'referencePrompt')
            d.confirm_field(cfg,root,'referencePrompt','确认')
            d.require_confirmation(cfg,root,'referencePrompt')
            file.write_text('layout B',encoding='utf-8')
            with self.assertRaises(ValueError): d.require_confirmation(cfg,root,'referencePrompt')

    def test_cache_accepts_new_stage_and_rejects_changed_design(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'source.json'
            d.merge_cache(file,'design',{'bottom':'b'},{'home':'h'})
            record=d.merge_cache(file,'design',{'bottom':'b','message':'m'},{'home':'h','read':'r'})
            self.assertEqual(set(record['groups']),{'bottom','message'})
            with self.assertRaises(ValueError): d.merge_cache(file,'design',{'bottom':'changed'})
            with self.assertRaises(ValueError): d.merge_cache(file,'other',{})
            with self.assertRaises(ValueError): d.merge_cache(file,'design',{}, {'home':'changed'})

    def test_subject_scaling_preserves_aspect(self):
        source=Image.new('RGBA',(100,50),'white')
        output=d.fit_subject(source,(80,70))
        x,y,xx,yy=output.getchannel('A').getbbox()
        self.assertAlmostEqual((xx-x)/(yy-y),2,delta=.08)

    def test_lottery_mask_is_compatible_without_changing_geometry(self):
        import xml.etree.ElementTree as ET
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=game_vectors.ASSETS/'vectors/icon_dtfl_cp_0.svg'
            original=ET.parse(source).getroot()
            target=root/'fixed.svg'
            report=game_vectors.normalize_svg_compatibility(source,target)
            fixed=ET.parse(target).getroot()
            self.assertEqual(len(report['convertedMasks']),1)
            self.assertEqual(game_vectors._path_geometry(original),game_vectors._path_geometry(fixed))
            self.assertFalse(any(node.tag.endswith('}mask') for node in fixed.iter()))
            self.assertTrue(any(node.tag.endswith('}clipPath') for node in fixed.iter()))
            semi=root/'semi.svg'
            mask=next(node for node in original.iter() if node.tag.endswith('}mask'))
            mask.set('style','mask-type:luminance;opacity:0.5')
            ET.ElementTree(original).write(semi,encoding='utf-8')
            preserved=root/'preserved.svg'
            self.assertEqual(game_vectors.normalize_svg_compatibility(semi,preserved)['convertedMasks'],[])
            self.assertEqual(semi.read_bytes(),preserved.read_bytes())

    def test_demo_auth_is_a_proposal_and_keeps_existing_functions(self):
        cfg={'authTemplate':{'topbar':['菜单','Logo','登录','注册','搜索'],
                            'midnav':['VIP','推广','客服'],'bottomnav':['首页','大厅','充值','活动','我的']}}
        d.propose_account(cfg)
        self.assertEqual(cfg['authTemplate']['topbar'],['菜单','Logo','账户','消息','搜索'])
        self.assertEqual(cfg['authTemplate']['midnav'],['VIP','推广','客服'])
        self.assertTrue(cfg['accountData']['isDemo'])
        with self.assertRaises(ValueError): d.require_confirmation(cfg,Path('.'),'authTemplate')

    def test_sample_to_remaining_reuses_assets_and_adds_vectors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); out=root/'generated'; out.mkdir()
            Image.new('RGB',(750,1334),'#242525').save(root/'home.png')
            ids=[('game','fishing','default'),('mid','vip','default'),('bottom','home','idle'),('bottom','home','active')]
            ids.extend(('mid',name,'default') for name in w.MESSAGE_ICONS)
            refs={}
            for group,name,state in ids:
                key=f'{group}-{name}-{state}'
                png(root/(key+'.png'),w.SIZES[group])
                refs[key]={'asset':key+'.png'}
            cfg={'finished':'home.png','model':'gpt-image-2.5-sunburst','bottomIconSpec':'solid','gameIconStyle':'color',
                 'icons':{'game':{'rect':[0,100,100,100],'ids':['fishing']},
                          'mid':{'rect':[0,200,100,100],'ids':['vip']},
                          'bottom':{'rect':[0,1100,750,100],'ids':['home']}},
                 'homepageIconReferences':refs,
                 'iconStyleReferences':{group:{'image':'home.png','rect':[0,0,50,50],'analysis':'offline fixture'}
                                        for group in ('game','mid','bottom','message')}}
            with patch.object(w,'paid',side_effect=AssertionError('Network must not run')):
                self.assertEqual(w.icons(cfg,root,out,'sample',True,'visible')['count'],4)
                with self.assertRaises(ValueError): w.icons(cfg,root,out,'remaining',True,'visible')
                d.confirm_field(cfg,root,'iconSamples','可以')
                result=w.icons(cfg,root,out,'remaining',True,'visible')
            self.assertEqual(result['count'],21)
            self.assertEqual(len(list((root/'游戏类型').glob('*.svg'))),13)
            self.assertTrue((root/'切图命名对照.json').is_file())
            self.assertEqual(len(cfg['deliveryItems']),21)
            self.assertIn('message',d.load(out/'icons/source.json')['groups'])

    def test_package_has_sibling_modules_and_one_prompt_per_module(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); cfg={'deliveryItems':[], 'gameIconStyle':'color', 'colors':{key:'#CCCCCC' for key,_ in d.COLOR_ROLES}}
            png(root/'reference.png', (80,70))
            cfg['reference'] = 'reference.png'
            for module,name in [('mid','vip'),('bottom','home'),('game','fishing'),('sidebar','tasks')]:
                file=png(root/(module+'.png'),d.ICON_SIZES[module])
                d.register(cfg,root,f'{module}:{name}:default',file,module,name,size=d.ICON_SIZES[module])
                if module == 'game':
                    import hashlib, json
                    source = root/'engine-original.png'; source.write_bytes(file.read_bytes())
                    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
                    receipt = root/'engine-receipt.json'
                    receipt.write_text(json.dumps({'result': {'imageSha256': source_hash,
                        'modelCheck': {'model': 'test-image-engine', 'source': 'user-gateway'}}}), encoding='utf-8')
                    cfg['deliveryItems'][-1]['generationEvidence'] = {'route': 'gateway',
                        'receipt': receipt.name, 'source': source.name, 'sourceFingerprint': source_hash}

            vectors=export_game_vectors(root/'vectors')
            for name,path in vectors.items(): d.register(cfg,root,f'game:{name}:vector',path,'game',name,'vector','native-svg-design')
            for module in ('home','sidebar-page'):
                for state,color in [('loggedOut','red'),('loggedIn','blue')]:
                    folder=root/module/state; folder.mkdir(parents=True)
                    file=folder/'homepage.png'; Image.new('RGB',(50,60),color).save(file)
                    d.register(cfg,root,f'{module}:{state}',file,module,'首页' if module=='home' else '侧栏',state)
            for item in cfg['deliveryItems']: item.update(semanticReview='passed',visualReview='passed')
            with patch.object(d,'build_previews',return_value=[]): output=Path(d.package(cfg,root))
            self.assertEqual(output.name,'AI定制生成-交付包')
            self.assertTrue((output/'侧边栏').is_dir())
            self.assertFalse((output/'中部导航/侧边栏').exists())
            self.assertEqual(len(list((output/'AI生图提示词').glob('*.md'))),6)
            # All local/asset-only icons receive usable prompts and real batch templates.
            import json
            plans=json.loads((output/'模板图/图标/批次清单.json').read_text(encoding='utf-8'))
            self.assertTrue(plans)
            self.assertEqual(sum(p['数量'] for p in plans),4)  # One color design plus three navigation groups
            for batch in plans:
                template=output/batch['模板原图']
                self.assertTrue(template.is_file())
                with Image.open(template) as template_image:
                    self.assertEqual(template_image.size,(1536,1536))
            for module in ('中部导航','底部导航','游戏类型','侧边栏'):
                text=(output/'AI生图提示词'/(module+'图标提示词.md')).read_text(encoding='utf-8')
                for batch_text in text.split('## 第')[1:]:
                    headings = [line.strip() for line in batch_text.splitlines()
                                if line.startswith('**')][:4]
                    self.assertEqual(headings, ['**材质提示词：**', '**渲染风格提示词：**', '**整合版：**', '**负面提示词：**'])
                self.assertIn('1:1',text)
                self.assertNotIn('SVG',text)
            self.assertTrue((output/'制作说明/游戏类型SVG制作说明.md').is_file())
            self.assertTrue((output/'图标生成说明.md').is_file())
            pages=list((output/'AI首页设计图').glob('*.png'))
            self.assertEqual(len(pages),4)
            self.assertEqual(len({p.read_bytes() for p in pages}),2)

    def test_monochrome_game_package_omits_raster_assets_batches_and_color_preview(self):
        from icon_prompt_delivery import plan_batches
        from preview_layout import build_overview
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            cfg={'gameIconStyle':'monochrome','colors':{key:'#CCCCCC' for key,_ in d.COLOR_ROLES}}
            vectors=export_game_vectors(root/'vectors', '#A8D9FF')
            for name,path in vectors.items():
                d.register(cfg,root,f'game:{name}:vector',path,'game',name,'vector','native-svg-design')
            stale=png(root/'icon_dtfl_by_0.png',(100,76),'#A8D9FF')
            d.register(cfg,root,'game:fishing:default',stale,'game','捕鱼')
            for item in cfg['deliveryItems']:
                item.update(semanticReview='passed',visualReview='passed')
            cfg['requiredIconKeys']=[item['key'] for item in cfg['deliveryItems']]
            for style in ('monochrome', None):
                if style is None: cfg.pop('gameIconStyle')
                self.assertTrue(d.audit(cfg,root)['ok'])
                self.assertEqual(len(d.exported_items(cfg)),13)
            legacy_prompt=root/'AI定制生成-交付包/AI生图提示词/游戏类型图标提示词.md'
            legacy_prompt.parent.mkdir(parents=True)
            legacy_prompt.write_text('# 游戏类型图标提示词\n交付SVG路径',encoding='utf-8')
            output=Path(d.package(cfg,root))
            self.assertEqual(len(list((output/'游戏类型').iterdir())),13)
            self.assertFalse(list((output/'游戏类型').glob('*.png')))
            self.assertFalse(list((output/'模板图/图标').glob('*.png')))
            self.assertEqual(len(d.load(output/'切图命名对照.json')),13)
            self.assertEqual(plan_batches(cfg['deliveryItems'],include_color=False),[])
            self.assertFalse((output/'AI生图提示词/游戏类型图标提示词.md').exists())
            vector_text = (output/'制作说明/游戏类型SVG制作说明.md').read_text(encoding='utf-8')
            combined = vector_text.split('**整合版：**')[1].split('**负面提示词：**')[0]
            for term in ('13枚', 'fishing', 'lottery', '100×76px', '可编辑SVG'):
                self.assertIn(term, combined)
            self.assertNotIn('透明PNG', vector_text)
            # A standalone re-preview must also honor the recorded style if an old PNG is nearby.
            (output/'游戏类型'/stale.name).write_bytes(stale.read_bytes())
            with patch('preview_layout._render',return_value='preview') as render:
                build_overview(output,output/'图标总览.png')
                sections=render.call_args.args[2]
            self.assertEqual([len(section.entries) for section in sections],[13])

    def test_sidebar_ready_assets_are_published_to_independent_module(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); out=root/'generated'; out.mkdir()
            Image.new('RGB',(750,1334),'#242525').save(root/'home.png')
            ids=[('sidebar','tasks','default')]+[('mid',name,'default') for name in w.MESSAGE_ICONS]
            refs={}
            for group,name,state in ids:
                key=f'{group}-{name}-{state}'
                png(root/(key+'.png'),w.SIZES[group])
                refs[key]={'asset':key+'.png'}
            cfg={'finished':'home.png','sidebar':{'enabled':True,'style':'S2'},
                 'icons':{'sidebar':{'image':'home.png','rect':[0,100,100,100],'ids':['tasks']}},
                 'iconFiles':{'sidebar-tasks-default':'icon_sidebar_tasks.png'},
                 'homepageIconReferences':refs,
                 'iconStyleReferences':{group:{'image':'home.png','rect':[0,0,50,50],'analysis':'offline fixture'}
                                        for group in ('sidebar','message')}}
            with patch.object(w,'paid',side_effect=AssertionError('Network must not run')):
                result=w.icons(cfg,root,out,'remaining',True,'visible')
            self.assertEqual(result['count'],18)  # Four messages, one sidebar PNG and 13 game SVGs.
            self.assertTrue((root/'侧边栏/icon_sidebar_tasks.png').is_file())
            self.assertFalse((root/'中部导航/侧边栏').exists())

    def test_audit_catches_missing_sidebar_and_vectors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); cfg={'sidebar':{'enabled':True},'deliveryItems':[]}
            file=png(root/'fish.png',(100,76))
            d.register(cfg,root,'game:fishing:default',file,'game','捕鱼')
            report=d.audit(cfg,root,True)
            self.assertFalse(report['ok'])
            self.assertTrue(any('13类' in error for error in report['errors']))
            self.assertTrue(any('侧栏' in error for error in report['errors']))

    def test_single_replacement_only_resets_target_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); cfg={'deliveryItems':[]}
            for module,name in [('sidebar','tasks'),('mid','vip')]:
                file=png(root/(name+'.png'),(80,70),'white')
                d.register(cfg,root,f'{module}:{name}:default',file,module,name)
                d.confirm_artifact(cfg,root,f'{module}:{name}:default','确认')
            replacement=png(root/'replacement.png',(80,70),'gold')
            manifest=root/'job.json'; d.save(manifest,cfg)
            result=subprocess.run([sys.executable,'-X','utf8',str(Path(__file__).with_name('task_delivery.py')),
                                   'replace',str(manifest),'--key','sidebar:tasks:default','--asset',str(replacement)],
                                  capture_output=True,text=True,encoding='utf-8')
            self.assertEqual(result.returncode,0,result.stderr)
            final=d.load(manifest)
            task=next(i for i in final['deliveryItems'] if i['module']=='sidebar')
            vip=next(i for i in final['deliveryItems'] if i['module']=='mid')
            self.assertEqual(task['version'],2)
            self.assertEqual(task['status'],'draft')
            self.assertEqual(vip['version'],1)
            self.assertEqual(vip['status'],'confirmed')
            self.assertTrue(any((root/'revisions').rglob('previous.png')))

if __name__=='__main__': unittest.main()
