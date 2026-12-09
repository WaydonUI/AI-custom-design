import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image, ImageDraw
import workflow
import delivery_support as delivery
from page_layout import resolve_canvases, layout_prompt, state_base
from page_layout_audit import audit_image, require_page_reviews


def job(root):
    Image.new('RGB', (750, 1303), 'white').save(root/'prototype.png')
    (root/'prompt.md').write_text('自定义两态首页完整提示词', encoding='utf-8')
    return dict(workflowMode='reference-direct', designTarget='h5-client', referenceLayout='h5',
                designInput={'references':['prototype.png'], 'sourceUtterance':'沿用参考图'},
                promptVariants={'custom':'prompt.md'}, promptsPresented=True,
                generationQuestion={'id':'fixture-question','text':'你希望怎样生成？','presented':True},
                generationMethod={'mode':'assistant','sourceUtterance':'1','questionId':'fixture-question'}, promptVariant='custom',
                prototype='prototype.png', locale='en', prompt='红金色，保留卡面比例',
                authState='loggedOut', authTemplate={'topbar':['Logo'], 'midnav':['Log in','Register'],
                'bottomnav':['HOME','PROMO','MINE'], 'account':'Welcome, Log in, Register'},
                colors={key:'#775533' for key,_ in delivery.COLOR_ROLES})


def observed_fixture(root):
    cfg={'deliveryCanvas':[750,300], 'layoutSpec':{
        'notice':{'containers':1,'visibleRows':1},
        'cardText':{'topGap':8,'bottomGap':14,'lineHeight':28},
        'gaps':[{'from':'notice','to':'account','target':20},
                {'from':'account','to':'games','target':20},
                {'from':'games','to':'bottomPlate','target':20}],
        'cards':[{'id':'first','face':'firstFace','label':'firstLabel','next':'nextFace',
                  'faceSize':[68,43],'aspectRatio':[68,43]}],
        'counts':{'gameCards':2}}}
    boxes={'notice':[0,10,100,20], 'account':[0,50,100,20], 'games':[0,90,750,140],
           'bottomPlate':[0,250,750,30], 'firstFace':[200,90,68,43],
           'firstLabel':[200,141,68,28], 'nextFace':[200,183,68,43]}
    image=Image.new('RGB',(750,300),'black')
    draw=ImageDraw.Draw(image)
    for i,box in enumerate(boxes.values()):
        x,y,w,h=box
        draw.rectangle((x,y,x+w-1,y+h-1),fill=(20+i*25,80,100))
    path=root/'finished.png'; image.save(path)
    observations={'image':'finished.png','imageSHA256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'method':'rendered-layer-bounds','coordinateSpace':'image-pixels',
        'notes':'合成渲染夹具，每个可见区域边界与实际绘制层对应。',
        'rects':boxes, 'counts':{'gameCards':2},'notice':{'containers':1,'visibleRows':1},
        'visualChecks':{key:{'status':'passed','notes':'测试夹具无文字遮挡或浮动控件；矩形边缘清楚。'}
                        for key in ('readability','occlusion','repairEdges','floatingControls')}}
    return cfg, observations


class PageLayoutTests(unittest.TestCase):
    def test_geometry_bridge_uses_actual_canvas_palette_and_state(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg = job(root)
            cfg['authState'] = 'loggedIn'
            cfg['authTemplate'] = {'topbar':['Logo'], 'midnav':['Deposit'], 'bottomnav':['HOME','MINE'], 'account':'Player'}
            cfg['layout'] = {'platform':'h5','fixed':{'topbar':'T2','bottomnav':'BN2','float':None},'blocks':[]}
            cfg['geometry'] = {'sourceWidth':750,'sourceHeight':1303,'modules':[{
                'module':'bottomnav','option':'BN2','rect':{'x':0,'y':1179,'width':750,'height':124},'cells':[]}]}
            cfg['layoutSpec'] = {'cards':[{'id':'Pusoy Go','face':'first','aspectRatio':[68,43]}]}
            report = workflow.page(cfg,root,root/'out',False)
            prompt = (root/'out/page/planned-prompt.txt').read_text(encoding='utf-8')
            self.assertEqual(report['render'], {'width':1152,'height':2688})
            self.assertIn('OUTPUT CANVAS: 1152x2688',prompt)
            self.assertNotIn('OUTPUT CANVAS: 1152x2000',prompt)
            self.assertIn('Pusoy Go (first): aspect ratio 68:43',prompt)
            self.assertNotIn('4 Sign up:',prompt)

    def test_fixed_delivery_must_fit_content(self):
        with self.assertRaisesRegex(ValueError,'固定交付高度'):
            resolve_canvases({'deliveryMode':'fixed','generationCanvas':[750,1750],
                              'deliveryCanvas':[750,900]},1303)

    def test_long_content_uses_its_height_when_canvas_is_unspecified(self):
        plan = resolve_canvases({'workflowMode':'reference-direct'},2029)
        self.assertEqual(plan['generationCanvas'],[750,2029])
        self.assertEqual(plan['deliveryCanvas'],[750,2029])

    def test_empty_evidence_does_not_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg,obs = observed_fixture(Path(folder))
            obs['notice']['visibleRows'] = True
            obs['visualChecks']['occlusion']['notes'] = None
            obs['notes'] = []
            self.assertEqual(len(audit_image(cfg,folder,obs)['errors']),3)

    def test_partial_caption_spec_checks_only_requested_spacing(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg,obs = observed_fixture(Path(folder))
            cfg['layoutSpec']['cardText'] = {'bottomGap':14}
            self.assertTrue(audit_image(cfg,folder,obs)['ok'])
            del cfg['layoutSpec']['cards'][0]['next']
            self.assertFalse(audit_image(cfg,folder,obs)['ok'])

    def test_cli_and_delivery_reject_stale_per_state_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg,obs = observed_fixture(root)
            key = 'home:loggedOut'
            cfg['authState'] = 'loggedOut'
            cfg['pageLayoutTargets'] = {key:{'layoutSpec':copy.deepcopy(cfg['layoutSpec'])}}
            cfg['pageReviews'] = {key:'observed.json'}
            cfg['layoutSpec']['gaps'][0]['target'] = 30
            p = root/'observed.json'
            p.write_text(json.dumps(obs),encoding='utf-8')
            j = root/'job.json'
            j.write_text(json.dumps(cfg),encoding='utf-8')
            cli = [sys.executable,'-X','utf8',str(Path(__file__).with_name('page_layout_audit.py')),str(j),str(p)]
            run = subprocess.run(cli,capture_output=True)
            self.assertEqual(run.returncode,2)
            self.assertTrue(require_page_reviews(cfg,root,[{'module':'home','key':key,'path':'finished.png'}]))
            # In a merged job the state-specific target governs both entry points.
            cfg.pop('authState')
            cfg['pageLayoutTargets']['home:loggedIn'] = {'layoutSpec':cfg['layoutSpec']}
            j.write_text(json.dumps(cfg),encoding='utf-8')
            self.assertEqual(subprocess.run(cli,capture_output=True).returncode,0)
            self.assertEqual(require_page_reviews(cfg,root,[{'module':'home','key':key,'path':'finished.png'}]),[])

    def test_cache_replay_preserves_registered_reflow_and_actual_aspect(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg = job(root)
            def first_call(action, request):
                Image.new('RGB',(1152,2672),'white').save(request['dest'],format='PNG')
                return {'format':'png'}
            with patch.object(workflow,'bridge',side_effect=first_call) as bridge:
                workflow.page(cfg,root,root/'out',True)
                generated = root/'out/page/homepage.png'
                with Image.open(generated) as image:
                    self.assertEqual(image.size,(750,1740))
                final = root/'compact.png'
                Image.new('RGB',(750,1303),'gray').save(final)
                delivery.register(cfg,root,'home:loggedOut',final,'home','首页','loggedOut')
                workflow.page(cfg,root,root/'out',True)
                self.assertEqual(bridge.call_count,1)
                self.assertEqual(cfg['deliveryItems'][0]['path'],'compact.png')

    def test_short_prototype_uses_explicit_generation_canvas(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); cfg=job(root)
            cfg['generationCanvas']=[750,1750]
            report=workflow.page(cfg,root,root/'out',False)
            self.assertEqual(report['render'],{'width':1152,'height':2688})
            self.assertEqual(report['delivery'],[750,1303])
            self.assertTrue(report['reflowRequired'])

    def test_direct_defaults_and_legacy_canvas_are_distinct(self):
        direct=resolve_canvases({'workflowMode':'reference-direct'},1303)
        self.assertEqual(direct['generationCanvas'],[750,1750])
        self.assertEqual(direct['deliveryCanvas'],[750,1303])
        self.assertEqual(resolve_canvases({},1303)['generationCanvas'],[750,1303])
        fixed=resolve_canvases({'workflowMode':'reference-direct','deliveryMode':'fixed'},1303)
        self.assertEqual(fixed['deliveryCanvas'],[750,1750])

    def test_invalid_or_conflicting_canvas_does_not_submit(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); cfg=job(root)
            cfg['renderSize']={'width':1024,'height':1024}
            with patch.object(workflow,'paid') as paid:
                with self.assertRaisesRegex(ValueError,'比例不一致'):
                    workflow.page(cfg,root,root/'out',True)
                paid.assert_not_called()
        for value in ([640,1750],[750,False],[750,-1]):
            with self.assertRaises(ValueError): resolve_canvases({'generationCanvas':value},1303)
        with self.assertRaises(ValueError):
            resolve_canvases({'deliveryMode':'content','contentHeight':1451,'deliveryCanvas':[750,1750]},1303)
        with self.assertRaises(ValueError):
            resolve_canvases({'generationCanvas':[750,1750],'contentHeight':2000},1303)

    def test_generated_canvas_is_never_squashed_into_compact_delivery(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); cfg=job(root)
            cfg.update(generationCanvas=[750,1750], contentHeight=1451, deliveryCanvas=[750,1451])
            def synthetic_gateway(dest,action,payload):
                Image.new('RGB',(payload['width'],payload['height']),'white').save(dest/'original',format='PNG')
                return {'format':'png'}
            with patch.object(workflow,'paid',side_effect=synthetic_gateway):
                workflow.page(cfg,root,root/'out',True)
            with Image.open(root/'out/page/homepage.png') as image:
                self.assertEqual(image.size,(750,1750))
            self.assertTrue(cfg['pageLayoutReviewRequired'])
            self.assertIn('重排',cfg['pending']['home:loggedOut:layout'])
            self.assertTrue((root/'out/page/prompt.txt').is_file())

    def test_current_counts_and_text_gaps_reach_gateway_prompt(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); cfg=job(root)
            cfg['layoutSpec']={'notice':{'containers':1,'visibleRows':1},
                              'cardText':{'topGap':8,'bottomGap':14,'lineHeight':28}}
            workflow.page(cfg,root,root/'out',False)
            text=(root/'out/page/planned-prompt.txt').read_text(encoding='utf-8')
            self.assertIn('1 independent container(s)',text)
            self.assertIn('8px from face bottom',text)
            self.assertIn('14px from line-box',text)
            self.assertNotIn('600 x 100 px',text)

    def test_measured_20_8_14_gaps_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg,observations=observed_fixture(Path(folder))
            report=audit_image(cfg,folder,observations)
            self.assertTrue(report['ok'],report['errors'])
            self.assertTrue(all(m['passed'] for m in report['measurements']))

    def test_wrong_gap_card_ratio_and_notice_count_fail(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg,observations=observed_fixture(Path(folder))
            observations['rects']['account'][1]=60
            observations['rects']['firstFace'][3]=55
            observations['notice']['containers']=2
            report=audit_image(cfg,folder,observations)
            self.assertFalse(report['ok'])
            self.assertTrue(any('公告' in e for e in report['errors']))
            self.assertTrue(any('label top' in e for e in report['errors']))

    def test_target_selfcheck_and_unobserved_visual_pass_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg,observations=observed_fixture(Path(folder))
            observations['method']='target-layout'
            observations['visualChecks']['occlusion']['notes']=''
            report=audit_image(cfg,folder,observations)
            self.assertFalse(report['ok'])
            self.assertTrue(any('目标坐标' in e for e in report['errors']))

    def test_image_change_invalidates_review(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); cfg,observations=observed_fixture(root)
            image=Image.open(root/'finished.png').convert('RGB')
            image.putpixel((749,299),(255,0,0)); image.save(root/'finished.png')
            self.assertFalse(audit_image(cfg,root,observations)['ok'])

    def test_package_review_is_bound_to_delivered_file_and_current_spec(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); cfg,observations=observed_fixture(root)
            p=root/'observations.json'; p.write_text(json.dumps(observations),encoding='utf-8')
            cfg['pageReviews']={'home:loggedOut':p.name}
            items=[{'key':'home:loggedOut','module':'home','path':'finished.png'}]
            self.assertEqual(require_page_reviews(cfg,root,items),[])
            cfg['layoutSpec']['gaps'][0]['target']=30
            self.assertTrue(require_page_reviews(cfg,root,items))
            cfg['layoutSpec']['gaps'][0]['target']=20
            items[0]['path']='other.png'
            self.assertTrue(require_page_reviews(cfg,root,items))

    def test_full_delivery_audit_requires_observations_even_with_visual_pass_flags(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); cfg,observations=observed_fixture(root)
            cfg['pageLayoutReviewRequired']=True
            cfg['deliveryItems']=[{'key':'home:loggedOut','module':'home','path':'finished.png',
                'fingerprint':observations['imageSHA256'],'semanticReview':'passed','visualReview':'passed'}]
            self.assertTrue(delivery.audit(cfg,root,structural_only=True)['ok'])
            self.assertFalse(delivery.audit(cfg,root)['ok'])
            (root/'observations.json').write_text(json.dumps(observations),encoding='utf-8')
            cfg['pageReviews']={'home:loggedOut':'observations.json'}
            self.assertTrue(delivery.audit(cfg,root)['ok'])

    def test_state_base_change_and_region_drift_are_detected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); cfg,observations=observed_fixture(root)
            base = root/'other-state.png'
            with Image.open(root/'finished.png') as frame:
                frame.putpixel((50,52),(90,40,30))
                frame.save(base)
            base_hash = hashlib.sha256(base.read_bytes()).hexdigest()
            cfg['stateBase']={'path':base.name,'sha256':base_hash,
                              'authState':'loggedOut','preserveRegions':['games']}
            self.assertEqual(state_base(cfg,root),base)
            observations['stateComparison']={'imageSHA256':base_hash,
                'rects':{'games':copy.deepcopy(observations['rects']['games'])},
                'visualChecks':{k:{'status':'passed','notes':'合成夹具未变区域相同。'} for k in ('artwork','icons')}}
            self.assertTrue(audit_image(cfg,root,observations)['ok'])
            observations['stateComparison']['rects']['games'][0]=5
            self.assertFalse(audit_image(cfg,root,observations)['ok'])
            cfg['stateBase']['sha256']='stale'
            with self.assertRaises(ValueError): state_base(cfg,root)

    def test_malformed_card_ratio_does_not_divide_by_zero(self):
        with self.assertRaises(ValueError):
            layout_prompt({'cards':[{'id':'one','face':'face','aspectRatio':[1,0]}]})


if __name__=='__main__': unittest.main()
