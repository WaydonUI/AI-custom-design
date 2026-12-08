// Module descriptions, structure, card sizing and acceptance rules from prototype/js/customtpl.js.
import fs from 'node:fs';
const copy=JSON.parse(fs.readFileSync(new URL('./prompt-copy.json',import.meta.url),'utf8'));
export function layoutPrompt(input) {
  const {layout,locale='zh-Hans'}=input;
  const idx=['zh-Hans','zh-Hant','en','vi'].indexOf(locale);
  const t=(key,vars={})=>{
    const value=copy[key]?.[idx];
    if(typeof value!=='string') throw Error('Missing localized prompt: '+key);
    return value.replace(/\{(\w+)\}/g,(token,k)=>vars[k] ?? token);
  };
  const doc={blocks:layout.blocks.map(b=>({m:b.module,o:b.option,p:{h:'H1',...b.params}})),
    fixed:Object.fromEntries(Object.entries(layout.fixed).map(([m,o])=>[m,{m,o,p:{},hid:!o}]))};
  doc.fixed.float ??= {m:'float',hid:true,p:{}};
const OPT_P = { C1a: { cols: 4, rows: 3 }, C1b: { cols: 3, rows: 3 }, C2: { cols: 4 }, C5: { rows: 3 }, C6: { rows: 3 } };
const RPX = { sm: 6, md: 14, lg: 26 }, GPX = { tight: 12, std: 20, loose: 30 };
const modName = (m) => t('ct/m-' + m);
const cwOf = (tag) => t('ct/cw-' + ('custom')).split('|');
  const fillCw = (s, tag) => s.replace(/\{([pcsat])\}/g, (x, r) => cwOf(tag)['pcsat'.indexOf(r)] || '');
  const menuLabels = () => t('ct/game-menu-labels').split('|');
  const mpDef = (o, tag = 'custom') => {
    const body = fillCw(t('ct/mp-' + o), tag);
    if (!/^G[1-4]$/.test(o)) return body;
    const labels = menuLabels().slice(0, o === 'G4' ? 6 : 5);
    return body + ' ' + t('ct/game-menu-order', {labels:labels.join(' / ')});
  };
  const mpOf = (b, tag) => (typeof b.pr === 'string' ? b.pr : mpDef(b.o, tag));
  // 提示词开头的模块名（「顶部栏 Logo+登录注册 · 750×90：…」）在汇总里已经是段标题，正文去掉它：返回 [去掉的开头, 正文]
  const mpSplit = (s, m) => { const n = modName(m); if (!s.startsWith(n)) return ['', s]; const r = s.slice(n.length).replace(/^[\s,，、]+/, ''); return [s.slice(0, s.length - r.length), r]; };
  const mpBody = (b, tag) => mpSplit(mpOf(b, tag), b.m)[1];
  const brk = (x) => (/^zh/.test(locale) ? `【${x}】` : `[${x}]`);
  // 汇总顺序 = 画布顺序：顶部栏 → 可见内容区块 → 底部导航 → 悬浮层
  const mpBlocks = (d) => [d.fixed.topbar].concat(d.blocks.filter((b) => !b.hid), [d.fixed.bottomnav], d.fixed.float.hid ? [] : [d.fixed.float]);
  // 每段标题 = 左栏模块名（不用 T1 / G4 这类代号）；同一种模块放了两个 → 第二个标「模块名 2」
  // 11-30 16:31 Waydon：外部生图有时把模块排到左右 → 段标题带序号（【1 · 顶部栏】），前面再加【页面结构】写明从上到下单列排
  const mpName = (d) => { const n = {}; return (b) => { n[b.m] = (n[b.m] || 0) + 1; return modName(b.m) + (n[b.m] > 1 ? ' ' + n[b.m] : ''); }; };
  function mpTitles(d) { const nm = mpName(d); return mpBlocks(d).map((b, i) => ({ b, title: brk(`${i + 1} · ${nm(b)}`) })); }
  function structPart(d) {
    const bl = mpBlocks(d), nm = mpName(d), names = bl.map((b) => nm(b));
    const flow = bl.map((b, i) => ({ b, s: `${i + 1} ${names[i]}` })).filter((x) => x.b.m !== 'float');
    const g4 = d.blocks.some((b) => !b.hid && b.o === 'G4');
    return [t('ct/struct', { n: flow.length, list: flow.map((x) => x.s).join(' → ') }), g4 ? t('ct/struct-g4') : '', bl.some((b) => b.m === 'float') ? t('ct/struct-float') : ''].filter(Boolean).join('\n');
  }
  // 11-30 游戏分区段最后自动加一行卡片规格（形状 / 宽高比 / 每张尺寸 / 圆角 / 列行数），按左栏选的卡片样式和张数算（Figma ct/agg-c1）；
  // 这行不进模块提示词（b.pr），改整段时也会被认出来去掉（ct/card-pre 开头）
  const CARD_AR = { classic: [1, 1, '1:1', 16], western: [3, 4, '3:4', 28], portrait: [3, 4, '3:4', 16], square: [1, 1, '1:1', 12], round: [1, 1, '1:1', 0], landscape: [8, 5, '8:5', 10] };
  const CARD_W = { classic: 0.765, western: 1, portrait: 0.88, square: 0.906, round: 0.88, landscape: 1 };
  function cardSpec(b, doc) {
    // Native measured geometry supersedes older style-ratio approximations.
    if (input.cardGeometryPrompt) return '';
    if (!b || b.m !== 'zone' || !/^C(1a|1b|2|5)$/.test(b.o)) return '';
    const cs = cardOf(b), [aw, ah, ar, r] = CARD_AR[cs], p = Object.assign({}, OPT_P[b.o], b.p), G = GPX[p.g] || 20;
    const visible = doc?.blocks.filter(block => !block.hid) || [];
    let before = visible.indexOf(b) - 1;
    while (before >= 0 && visible[before].m === 'zone') before--;
    const W = visible[before]?.o === 'G4' ? 710 - 94 - 14 : 710;
    const o = { pre: t('ct/card-pre'), shape: t('ct/card-shape-' + cs), ar, not: t('ct/card-not-' + cs), rad: r ? t('ct/card-rad', { r }) : '' };
    if (b.o === 'C5') {
      const [w, h] = cs === 'landscape' ? [160, 100] : [104, 104];
      return t('ct/card-spec-c5', Object.assign(o, { ar: cs === 'landscape' ? ar : '1:1', w, h, lay: t('ct/card-lay-c5', { r: p.rows, n: 2 * p.rows }), fill: t('ct/card-fill-c5') }));
    }
    const cw = b.o === 'C2' ? (W - p.cols * G) / (p.cols + 0.3) : (W - G * (p.cols - 1)) / p.cols;
    const artWidth = cw * CARD_W[cs];
    const w = Math.round(artWidth), h = Math.round(artWidth * ah / aw);
    const lay = b.o === 'C2' ? t('ct/card-lay-hs', { c: p.cols }) : t('ct/card-lay-grid', { c: p.cols, r: p.rows, n: p.cols * p.rows });
    return t('ct/card-spec', Object.assign(o, { w, h, lay, fill: t('ct/card-fill') }));
  }
const mpBodyFull = (b, tag, doc) => {
    const parts = [cardSpec(b, doc)];
    if (b.m === 'zone') {
      let spec = t('ct/zone-heading-' + b.p.h);
      if (b.o === 'C6') spec += ' · ' + t('ct/card-lay-grid', {c:1, r:b.p.rows, n:b.p.rows});
      parts.push(t('ct/card-pre') + spec);
    }
    return parts.concat(mpBody(b, tag)).filter(Boolean).join('\n');
  }; // 卡片规格放在段首：生图模型更看重前面的字
  const mpSection = (d, tag) => mpTitles(d).map(({ b, title }) => title + '\n' + mpBodyFull(b, tag, d)).join('\n\n');
const CARDS = ['classic', 'western', 'portrait', 'square', 'round', 'landscape'];
  const CARD_OPTS = { classic: ['C1a', 'C1b', 'C2'], western: ['C1b', 'C2', 'C3'], portrait: ['C1b', 'C2', 'C3'], square: ['C1a', 'C1b', 'C2', 'C3', 'C4'], round: ['C1a', 'C1b', 'C2'], landscape: ['C5', 'C6', 'C4'] };
  // 没存过卡片样式（旧存档、起始线框）：按布局取第一个支持它的样式
  const cardOf = (b) => (CARD_OPTS[b.p.card] && CARD_OPTS[b.p.card].includes(b.o) ? b.p.card : CARDS.find((x) => CARD_OPTS[x].includes(b.o)) || 'classic');
const consCard = (d) => {
    const cs = [...new Set(mpBlocks(d).filter((b) => cardSpec(b,d)).map(cardOf))];
    return !cs.length ? '' : cs.length > 1 ? '\n' + t('ct/cons-card-n') : '\n' + t('ct/cons-card', { shape: t('ct/card-shape-' + cs[0]), not: t('ct/card-not-' + cs[0]) });
  };
  const consPart = (tag, d) => t('ct/cons-sec') + '\n' + t('ct/cons-' + (tag && copy['ct/cons-' + tag] ? tag : 'custom')) + '\n' + t('ct/cons-mobile') + '\n' + t('ct/copy-language') + consCard(d || doc);
  const middle=doc.blocks.find(b=>b.m==='account');
  const shortcuts={M1:['利息宝','VIP','分享'],M2:['利息宝','VIP','分享赚钱','充值','优惠','更多'],M3:['存款','利息宝','VIP','分享','更多']};
  const labels=shortcuts[middle?.o];
  return [t('ct/intro').split('\n')[0],input.cardGeometryPrompt,input.prompt,structPart(doc),mpSection(doc,'custom'),consPart('custom',doc),
    labels && 'Required middle shortcuts, in order (localize labels to the requested page language): '+labels.join(' / ')+'. This exact list supersedes illustrative examples.',
    input.styleReference && 'Treat lettering in image 2 as a typographic reference only. Never use sample-board captions such as “UI kit” as the site name or UI copy unless the user explicitly requests that text.'].filter(Boolean).join('\n\n');
}
