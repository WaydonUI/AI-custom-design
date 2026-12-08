/** Pure request rules; the server loads trusted catalogue/specification. */
export const MOBILE_PAGE_CANVAS = Object.freeze({ width:1152, height:2048 });
const PAGE_FRAMING = `OUTPUT CANVAS: exactly 1152 x 2048 pixels, portrait 9:16. Render the mobile webpage itself as a flat, front-facing, full-bleed UI screenshot. The webpage root occupies the ENTIRE canvas from x=0 to x=1152 and y=0 to y=2048. Page content is NOT an inset card or a narrow screenshot placed on another background. Header touches the top edge; bottom navigation touches the bottom edge. Use the chosen page background only inside the actual interface. No phone/device frame, mockup, presentation board, outer border, external drop shadow, room, tabletop, wallpaper, decorative surround, fabric, waves, rays, halo, or blank margins behind/around the page. Do not shrink a long webpage onto a backdrop. Adapt density and spacing to a real mobile 9:16 viewport, keep selected modules readable, and do not crop away navigation. Normal internal component padding is allowed; an external display background is forbidden. Existing source-design dimensions are layout references; scale them to this output canvas. These output and framing rules override any conflicting source-specification canvas or user style/background wording.`;
// Source pixels on the 750px wireframe. B8 has three simultaneously visible slots.
const pageLanguages = new Map([['zh-Hans','Simplified Chinese'],['zh-Hant','Traditional Chinese'],['en','English'],['vi','Vietnamese']]);
const bannerArrangement = {
  B5: 'One 750x340 full-width square-corner poster, with indicators inside the bottom edge.',
  B6: 'One 750x221 full-width square-corner poster, with indicators inside the bottom edge.',
  B7: 'One inset 710x209 rounded poster at x=20, with indicators inside the bottom edge.',
  B8: 'Exactly three independent 230x146 rounded posters visible simultaneously in ONE row, starting at x=20, 260 and 500, with two open 10px gutters. Keep all three separate edges visible. Give each tile its own focal artwork and short title contained inside it. No continuous panorama, spanning headline, single hero, shared CTA or pagination dots.'
};
const cardIds={classic:'A1',western:'A3',portrait:'A4',square:'A5',round:'A6',landscape:'A7'};
// Group identical slots so a dense grid costs one line rather than one JSON object per cell.
function pageGeometryPrompt(g, revised) {
  const lines = [`PROTOTYPE LAYOUT: source ${g.sourceWidth}x${g.sourceHeight}. Coordinates describe the source wireframe. ${revised ? 'Use the current layout and authentication rules for changed regions. Preserve the remaining module order, shapes and positions.' : 'Preserve the measured module geometry, counts and card shapes.'} Adjacent rectangles share a row. Floating controls are overlays. Render placeholder bars as text. Omit production guides.`];
  for (const module of g.modules) {
    const r = module.rect;
    lines.push(`${module.module} ${module.option}: x=${r.x} y=${r.y} w=${r.width} h=${r.height}. Internal slots (width x height, positions relative to module):`);
    const groups = new Map();
    const slots = [...module.cells.map(cell=>({...cell, kind:'cell'})), ...(module.parts || [])];
    for (const slot of slots) {
      const radius = slot.radius && slot.radius !== '0px' ? ' r='+slot.radius : '';
      const key = `${slot.kind} ${slot.width}x${slot.height}${radius}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(`${slot.x-r.x},${slot.y-r.y}`);
    }
    for (const [key, positions] of groups) lines.push(`${key} @ ${positions.join(' ')}`);
  }
  return lines.join('\n');
}
function cardSpec(data,style){
  const card=data.specification.gameCards.generic.find(c=>c.id===cardIds[style]);
  if(!card)throw new Error('无效的游戏卡片样式');
  return {width:card.width,height:card.height,style};
}
function homeGround(color){
  return `LOCKED home_bg: exposed page ground, outer margins and gutters must use the single exact flat sRGB colour ${color}. Keep gradients, textures, lighting and illustrations inside deliberate components only. This page-ground rule takes priority over all style directions.`;
}
export function demoRules(data) {
  return input => {
    if(!input || typeof input.prompt!=='string' || !input.prompt.trim() || (!['custom-page','custom-modules'].includes(input.kind) && input.prompt.length>16000))throw new Error('请填写有效提示词');
    if(!['icon','banner','design','module','asset','page-background','custom-page','custom-modules'].includes(input.kind))throw new Error('生成类型无效');
    if(!Number.isInteger(input.count)||input.count<1||input.count>40)throw new Error('生成数量必须为1–40');
    const out={kind:input.kind,prompt:input.prompt.trim(),count:input.count,engine:input.engine==='alternate'?'alternate':'default',width:1024,height:1024};
    if(['midnav','bottomnav','gametype'].includes(input.historyType))out.historyType=input.historyType;
    if(input.home_bg!==undefined && !/^#[0-9a-f]{6}$/i.test(input.home_bg))throw new Error('首页背景色无效');
    if(input.kind==='design'&&input.home_bg)out.home_bg=input.home_bg;
    if(input.kind==='page-background'){
      if(input.count!==1||!/^[a-f0-9-]{36}$/.test(input.parent||''))throw new Error('背景任务无效');
      out.parent=input.parent;
    }
    if(input.kind==='custom-page'||input.kind==='custom-modules') {
      const l=input.layout,known=data.modules;
      if(!l || l.platform!=='h5'||!Array.isArray(l.blocks)||l.blocks.length>60||!l.fixed)throw new Error('页面排版无效');
      for(const [name,choice] of Object.entries(l.fixed))if(!['topbar','bottomnav','float'].includes(name)||choice!==null&&!known[name]?.includes(choice))throw new Error('固定布局选项无效');
      if(!known.topbar.includes(l.fixed.topbar)||!known.bottomnav.includes(l.fixed.bottomnav))throw new Error('固定模块不可缺少');
      const ids=new Set();for(const b of l.blocks){if(!b||typeof b.id!=='string'||ids.has(b.id)||!known[b.module]?.includes(b.option)||['topbar','bottomnav','float'].includes(b.module))throw new Error('模块布局选项无效');ids.add(b.id);}
      const colorInput=Array.isArray(input.colors)?Object.fromEntries(data.specification.colors.entries.map((e,i)=>[e.key,input.colors[i]])):input.colors||{};
      if(Object.keys(colorInput).length>12)throw new Error('配色不能超过12项');
      const colors={};for(const [key,val] of Object.entries(colorInput)){if(!(data.keys||data.specification.colors.entries.map(e=>e.key)).includes(key)||!/^#[0-9a-f]{6}$/i.test(val))throw new Error('配色无效');colors[key]=val;}
      out.layout={platform:'h5',fixed:l.fixed,blocks:l.blocks.map(b=>({id:b.id,module:b.module,option:b.option,params:b.params||{}}))};out.colors=colors;
      out.home_bg=input.home_bg||colors.home_bg||colors.bg_1||'#FFFFFF';
      if(input.geometry){
        const g=input.geometry;
        if(g.sourceWidth!==750||!Number.isFinite(g.sourceHeight)||g.sourceHeight<1||!Array.isArray(g.modules)||g.modules.length>64)throw new Error('原型尺寸数据无效');
        const validRect=r=>r&&['x','y','width','height'].every(k=>Number.isFinite(r[k]))&&r.width>0&&r.height>0;
        if(g.modules.some(m=>!known[m.module]?.includes(m.option)||!validRect(m.rect)||!Array.isArray(m.cells)||m.cells.some(r=>!validRect(r))||m.parts!==undefined&&(!Array.isArray(m.parts)||m.parts.length>2048||m.parts.some(r=>!validRect(r)))))throw new Error('原型模块坐标无效');
        out.geometry=g;
      }
      if(input.kind==='custom-modules'){
        if(!out.geometry)throw new Error('按模块生成需要原型的实际尺寸');
        const selected=Array.isArray(input.moduleIds)?input.moduleIds:null;
        const modules=out.geometry.modules.filter(m=>!selected||selected.includes(m.id));
        if(!modules.length||modules.length!==input.count||modules.length>40)throw new Error('模块数量与确认数量不一致');
        out.modules=modules.map(m=>{const x=Math.round(m.rect.x),y=Math.round(m.rect.y),width=Math.round(m.rect.x+m.rect.width)-x,height=Math.round(m.rect.y+m.rect.height)-y;if(width<1||height<1||width>4096||height>4096)throw new Error('模块尺寸超出可处理范围');return{...m,label:String(m.label||m.module).slice(0,80),width,height,rect:{x,y,width,height}};});
        for(const m of out.modules){
          delete m.card;
          if(m.module!=='zone'||!m.parts?.some(p=>p.kind==='img'))continue;
          const slots=m.parts.filter(p=>p.kind==='img');
          if(slots.length>120)throw new Error('游戏卡片数量超出范围');
          const style=out.layout.blocks.find(b=>b.id===m.id)?.params.card||m.params?.card;
          m.card={...cardSpec(data,style),slots};
        }
        out.single=!!selected;
        out.moduleStyle=typeof input.stylePrompt==='string'?input.stylePrompt:input.prompt;
      }else {
        Object.assign(out,MOBILE_PAGE_CANVAS,{requiresExactSize:true});
        if(out.geometry){
          const {sourceWidth,sourceHeight}=out.geometry;
          if(!Number.isSafeInteger(sourceHeight)||sourceHeight>32768)throw new Error('原型高度超出长图导出范围');
          out.width=sourceWidth;out.height=sourceHeight;
          const scale=Math.min(1152/sourceWidth,4096/Math.max(sourceWidth,sourceHeight));
          const align=n=>Math.max(16,Math.round(n*scale/16)*16);
          out.renderSize={width:align(sourceWidth),height:align(sourceHeight)};
          if(input.renderSize){
            const {width,height}=input.renderSize;
            if(![width,height].every(v=>Number.isSafeInteger(v)&&v>0))throw Error('无效的生成画布');
            out.renderSize={width,height};
          }
        }
      }
      out.prompt=`Create one complete H5 gaming homepage visual. Respect exactly the visible module sequence and selected layouts below. Top bar at top, bottom navigation at bottom, floating layer overlays content. User style cannot override these rules. Return a raster preview, not native layers.\nTRUSTED SPECIFICATION:\n${JSON.stringify(data.specification)}\nSELECTED LAYOUT:\n${JSON.stringify(out.layout)}\nROLE COLORS:\n${JSON.stringify(colors)}\nSTYLE:\n${out.prompt}`;
    }else if(input.kind==='design'){
      Object.assign(out,MOBILE_PAGE_CANVAS,{requiresExactSize:true});out.prompt=`Create a complete H5 gaming homepage design image. Header, banner, account, navigation, game categories/cards and bottom navigation. Raster visual concept only.\n${out.prompt}\nPreferences: ${JSON.stringify(input.preferences||{})}`;
    }else if(input.kind==='asset'&&input.cardStyle){
      const card=cardSpec(data,input.cardStyle);
      out.card=card;
      const scale=card.width===card.height?1024/card.width:card.width>card.height?1280/card.width:1152/card.width;
      out.width=Math.round(card.width*scale);out.height=Math.round(card.height*scale);
      out.prompt=`One full-bleed game cover, ${card.style}, delivery ${card.width}x${card.height}. Keep the complete subject within this aspect ratio. ${out.prompt}`;
    }else if(['banner','asset'].includes(input.kind)){
      const [w,h]=input.target?.split('x').map(Number)||[];
      if(!Number.isInteger(w)||!Number.isInteger(h)||w<1||h<1||w>4096||h>4096)throw new Error('素材尺寸无效');
      out.target=input.target;const ratio=w/h;
      [out.width,out.height]=ratio>2?[1536,512]:ratio>1.2?[1536,1024]:ratio<.8?[1024,1536]:[1024,1024];
      out.prompt=`Create a standalone ${input.kind==='banner'?'banner':'image asset'} for target ${input.target}. Keep subject complete with safe margins.\n${out.prompt}`;
    }else if(input.kind==='icon')out.prompt=`Create one standalone navigation icon, centered with complete edges; no contact sheet.\n${out.prompt}`;
    if(input.kind==='custom-page'){
      if(input.count!==1||!input.reference)throw new Error('整页生成需要一张原型参考图');
      const cardLayout = input.fittedReferenceCards
        ? 'Match the visible module order, row and column counts and alignment. Use the current card targets for face dimensions and aspect ratios.'
        : 'Match the visible module order, card shapes, row and column counts, alignment and relative sizes.';
      out.prompt=input.prompt+'\nRole colors: '+JSON.stringify(out.colors)+'. Render only the finished customer-facing interface. Never print specification names, module IDs, dimensions, guide labels or side notes. The mobile page occupies the entire output width.\nUse the attached full-page wireframe as the visual layout reference. Render one coherent finished mobile page in one image. '+cardLayout+' Replace wireframe placeholders with styled interface content using the selected palette and brief.';
      if(input.styleReference!==undefined){
        if(typeof input.styleReference!=='string'||input.styleReference.length>5000000||!/^data:image\/jpeg;base64,[A-Za-z0-9+/]+=*$/.test(input.styleReference))throw new Error('Invalid style reference image');
        out.styleReference=input.styleReference;
        const wireframeRules = input.fittedReferenceCards
          ? 'defines module order, grid and control placement. Use the specified card target proportions.'
          : 'defines module geometry, order, grid, card proportions and control placement.';
        out.prompt+='\nImage 1 (wireframe.png) '+wireframeRules+' Its placeholder art, example promotions and colors have no artistic authority. Image 2 (artwork.jpeg) is the visual source for all artwork. Carry over its identifiable subjects, silhouettes, lettering treatment, patterns, border construction, lighting and background-to-accent color relationships. Adapt its scene and focal subject to the existing banner, distribute distinct recognizable motifs across the existing game cards, and echo its edge details on controls while keeping their labels legible. Preserve the page structure, functional copy and specified UI role colors. Where template examples suggest unrelated seasons, mascots, rewards or a different illustration style, replace that stock imagery with subjects visible in image 2. Do not render the reference sheet, sample captions or the wireframe itself.';
        out.prompt+='\nFUNCTIONAL ICONS: Draw one coherent family of small glyphs for the header utilities, account shortcuts, game category tabs or sidebar, and bottom navigation wherever present in image 1. Apply image 2 to the glyph artwork itself: derive its contour weight, edge treatment, fill and accent placement from a visible symbol, letter or illustrated object. Echo one recognizable detail at icon scale; simplify fine patterns so counters and silhouettes stay clear. For example keep the headset arch and earcups recognizable and the wallet flap distinct while rendering their edges and faces in the reference treatment. Keep functional meanings, labels, order, sizes, alignment and touch targets from the prototype. Template descriptions of stock line icons, gray glyphs, generic 3D or colorful circular badges are placeholders for appearance. Carry the same drawing treatment through selected and idle states; distinguish them by emphasis and contrast. Do not merely recolor the button behind an unchanged stock glyph.';
      }
      const banners=out.layout.blocks.flatMap((block,i)=>block.module==='banner' && bannerArrangement[block.option]
        ? [`Body block ${i+1} (${block.option}): ${bannerArrangement[block.option]}`] : []);
      if(banners.length && !input.currentLayout)out.prompt+='\nBANNER LAYOUT from the selected wireframe (750px source width; scale proportionally). This overrides banner composition in any style brief or artwork reference. Use the reference subjects and palette inside each slot.\n'+banners.join('\n');
    }
    if(out.geometry && out.kind==='custom-page')out.prompt+='\n\n'+pageGeometryPrompt(out.geometry,input.currentLayout);
    else if(out.geometry)out.prompt+='\n\nPROTOTYPE GEOMETRY CONTRACT (source pixels, immutable):\n'+JSON.stringify(out.geometry)+'\nKeep every module option, pixel rectangle, card cell rectangle, row count and column count from the prototype. Do not reorganize, add, omit, merge, or resize modules to fit all long-page content into one phone screen. Style changes may change colours, materials and image content only; never the layout geometry.';
    if(out.renderSize){
      const {width,height}=out.renderSize;
      out.prompt=`OUTPUT CANVAS: ${width}x${height}. Full-page mobile UI based on the ${out.width}x${out.height} source wireframe. Render every module. Preserve asset proportions. Use the current specification for card captions and spacing.\n\n`+out.prompt;
    }else if(out.requiresExactSize)out.prompt=PAGE_FRAMING+'\n\n'+out.prompt+'\n\nFINAL FRAMING CHECK: 1152x2048, exact 9:16, edge-to-edge mobile webpage only. No background or presentation surface behind the page.';
    if(input.items){if(!Array.isArray(input.items)||input.items.length!==input.count||input.items.some(s=>typeof s!=='string'||s.length>1000))throw new Error('素材条目无效');out.items=input.items;}
    if(input.reference){if(typeof input.reference!=='string'||!/^data:image\/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$/.test(input.reference)||input.reference.length>12000000)throw new Error('参考图格式无效');out.reference=input.reference;}
    if(out.home_bg)out.prompt+='\n'+homeGround(out.home_bg);
    if(out.kind==='custom-page'){
      out.locale=pageLanguages.has(input.locale)?input.locale:'zh-Hans';
      const language=pageLanguages.get(out.locale);
      out.prompt+='\nPAGE COPY: Write all visible interface text in '+language+', including banner headlines, promotions, calls to action, notices, greetings, account actions, game categories, illustrative game-card titles and every navigation label. Translate example and reference-image text into '+language+'. Preserve only proper brand names, URLs, currency codes and numerals as needed. The technical instructions are never printed.';
      if (Array.isArray(input.bottomEntries) || input.workflowMode==='reference-direct') {
        out.prompt+='\nUse the functional labels and glyphs of the requested authentication state.';
        if (Array.isArray(input.bottomEntries)) out.prompt+=' Bottom navigation in order: '+JSON.stringify(input.bottomEntries)+'.';
        return out;
      }
      const middle=out.layout.fixed.bottomnav==='BN1'?'Share & Earn: a share arrow in the raised button':'Deposit: a wallet with a visible clasp';
      out.prompt+='\nBottom navigation left to right, pair each glyph with its own localized label as shown in the wireframe: 1 Home: house; 2 Promos: ribbon-wrapped gift box with a bow; 3 '+middle+'; 4 Sign up: person silhouette with a clearly visible plus sign; 5 Me: a single profile without a plus. The gift is reserved for Promos. Keep each icon directly above its matching label and preserve these silhouettes when applying the reference treatment. The grayscale pictograms in the wireframe specify identity and position only. Art-direct the actual glyph faces, secondary details and edges using the selected style or artwork palette: for example distinguish the ribbon from the gift box and the clasp from the wallet body. Where the style uses painted motifs, contrasting inlays, relief, textured edges or highlights, translate a legible detail into each icon. Where it uses flat shapes, follow that treatment. Keep idle icons in the same material family and retain their theme hues. Show Home selected on this homepage and the other four unselected. Carry an active accent, stronger edge contrast or a small highlight on Home; use quieter theme colors on the other four without automatically desaturating them to gray.';
    }
    return out;
  };
}
