"""Headless homepage and matching icon workflow. Python 3.10+, Pillow, Node 18+."""
import argparse
import csv
import base64
import hashlib
import io
import json
import re
import subprocess
import sys
import threading
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bottom_icon_spec import BottomIconSpec
from mid_icon_spec import MidIconSpec
from game_icon_spec import GameIconSpec
from PIL import Image, ImageDraw, ImageOps
import delivery_support as delivery
from icon_scope import (ICON_DIRS as ICON_FOLDERS, ICON_SIZES as SIZES, MESSAGE_ICONS,
                        bottom_style, color_only, icon_groups,
                        has_color_game_design, required_icons, resolve_scope, states)
from game_type_vectors import export_game_vectors, normalize_svg_compatibility
from icon_prompt_delivery import prompt_title, raster_icon_prompt
from icon_style import ensure_module_preset, load_preset, validate_review
from icon_series import generate_one
from card_geometry import manifest_card_geometry, card_prompt_lines
from reference_cards import native_references, resolve as resolve_reference_cards
from corrected_layout import correct_layout
from selection_hook import require_selection, is_direct_design, require_direct_generation, require_generation_choice
from page_layout import resolve_canvases, layout_prompt, state_base
from runtime_check import require_node

BRIDGE = Path(__file__).with_name("bridge.mjs")
PRESETS = Path(__file__).resolve().parents[1] / "assets" / "layouts"
DEFAULT_MODEL = "gpt-image-2.5-sunburst"
DEFAULT_BANNER_SIZES = {'A': (750, 340), 'B': (710, 210), 'C': (710, 210), 'D': (750, 340)}
LANG = {"zh-Hans": "Simplified Chinese", "zh-Hant": "Traditional Chinese", "en": "English", "vi": "Vietnamese"}
ICONS = {
    "popular": "热门 flame", "table-games": "棋牌 playing cards", "fishing": "捕鱼 fish",
    "slots": "电子 slot reels", "blockchain": "区块链 linked blocks", "live-casino": "真人 live dealer",
    "savings": "利息宝 savings jar with coin", "vip": "VIP jeweled crown", "share": "分享赚钱 outgoing share arrow",
    "deposit": "存款 wallet with a distinct clasp and inward arrow", "withdraw": "提现 wallet with outward arrow",
    "promos": "优惠 ribbon-wrapped gift box", "more": "更多 three dots", "home": "首页 house",
    "signup": "注册 person with plus", "profile": "我的 single user without plus",
}

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def write(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)

def bridge(action, data=None):
    require_node()
    r = subprocess.run(["node", str(BRIDGE), action], input=json.dumps(data).encode(),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if r.returncode:
        raise ValueError(r.stderr.decode("utf8", "replace").strip())
    return json.loads(r.stdout)

def load_image(path):
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert("RGBA")

def encoded(image, fmt):
    buff = io.BytesIO()
    image.save(buff, fmt)
    return "data:image/" + fmt.lower() + ";base64," + base64.b64encode(buff.getvalue()).decode()

def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()

def paid(folder, action, payload):
    folder.mkdir(parents=True, exist_ok=True)
    receipt = folder / "receipt.json"
    digest = fingerprint(payload)
    if receipt.exists():
        saved = read(receipt)
        if saved["input"] != digest:
            raise ValueError(f"输入已变化，请使用新输出目录：{folder}")
        return saved["result"]
    lock = folder / "submitted"
    try:
        with lock.open("x") as file:
            file.write(digest)
    except FileExistsError:
        raise ValueError(f"上次请求状态未确认，请核对上游账单与本地原图：{folder}")
    request = dict(payload)
    if action == "image":
        if folder.name == 'page':
            (folder / 'prompt.txt').write_text(payload['prompt'], encoding='utf8')
        request["dest"] = str(folder / "original")
    result = bridge(action, request)
    write(receipt, {"input": digest, "result": result})
    return result

def style_image(path):
    im = load_image(path).convert("RGB")
    im.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    return im

def analyze(cfg, root, out, run):
    im = style_image(root / cfg["artwork"])
    thumb = im.copy()
    thumb.thumbnail((192, 192))
    palette = thumb.quantize(colors=32).convert("RGB").getcolors()
    swatches = ["#%02X%02X%02X" % rgb for _, rgb in sorted(palette, reverse=True)]
    payload = {"image": encoded(im, "JPEG"), "swatches": swatches, "locale": cfg["locale"]}
    if not run:
        return {"sampled": swatches}
    return paid(out / "analysis", "analyze", payload)

def validate_page_size(model, size):
    if not model.startswith("gpt-image-2"):
        return
    width, height = size["width"], size["height"]
    if (width % 16 or height % 16 or max(width, height) > 3840
            or max(width, height) > 3 * min(width, height)
            or not 655360 <= width * height <= 8294400):
        raise ValueError(
            f"{model} 请求尺寸 {width}×{height} 超限。需为16的倍数，最长边3840，"
            "长短比最多3:1，总像素655360–8294400。请按模块分段生成并等比拼接完整页面。"
        )


def page(cfg, root, out, run):
    if run:
        require_generation_choice(cfg, assistant_only=True)
    require_selection(cfg, 'page')
    direct_design = is_direct_design(cfg)
    if run and direct_design:
        require_direct_generation(cfg, root)
    reference_branch = bool(cfg.get("referencePrompt"))
    if run and reference_branch and not direct_design:
        delivery.require_confirmation(cfg, root, "referencePrompt")
    if run and cfg.get("accountDefault") and not direct_design:
        delivery.require_confirmation(cfg, root, "authTemplate")
    customization_level = cfg.get("customizationLevel")
    if customization_level not in (None, "normal", "advanced", "comprehensive"):
        raise ValueError("定制等级只支持 normal（普通）、advanced（高级）、comprehensive（全方位）")
    jackpot = cfg.get("jackpot")
    if jackpot is not None:
        if not isinstance(jackpot, dict) or not isinstance(jackpot.get("enabled"), bool):
            raise ValueError("jackpot 需包含 enabled 和 style，或明确选择不添加")
        if jackpot["enabled"] and jackpot.get("style") not in ("J1", "J2"):
            raise ValueError("添加彩金池时需选择 J1 或 J2 布局")
        if not jackpot["enabled"] and jackpot.get("style") not in (None, ""):
            raise ValueError("不添加彩金池时 style 需为空")
    elif run and not reference_branch and not direct_design:
        raise ValueError("请先选择彩金池布局，或明确选择不添加")
    footer = cfg.get("footer")
    if footer is not None:
        if not isinstance(footer, dict) or not isinstance(footer.get("enabled"), bool):
            raise ValueError("footer 需包含 enabled 和 style")
        if footer["enabled"] and footer.get("style") not in ("F1", "F2", "F3"):
            raise ValueError("页脚模板需选择 F1、F2 或 F3")
        if not footer["enabled"] and footer.get("style") not in (None, ""):
            raise ValueError("不添加页脚时 style 需为空")
    auth_state = cfg.get("authState")
    if auth_state not in (None, "loggedOut", "loggedIn"):
        raise ValueError("authState 只支持 loggedOut（未登录）或 loggedIn（已登录）")
    if run and not auth_state:
        raise ValueError("请先区分已登录和未登录模板，填写 authState、authTemplate 并使用对应状态原型")
    auth_template = cfg.get("authTemplate", {})
    if auth_state:
        if not isinstance(auth_template, dict) or any(
            not isinstance(auth_template.get(key), list)
            or any(not isinstance(value, str) or not value.strip() for value in auth_template[key])
            for key in ("topbar", "midnav", "bottomnav")
        ) or not isinstance(auth_template.get("account"), str) or not auth_template["account"].strip():
            raise ValueError("authTemplate 需分别包含 topbar、midnav、bottomnav 入口列表和 account 展示规则")
        if auth_state == "loggedIn" and any(
            value.lower() in ("登录", "注册", "登入", "註冊", "login", "register", "signup", "sign-up")
            for key in ("topbar", "midnav", "bottomnav") for value in auth_template.get(key, [])
        ):
            raise ValueError("已登录模板不能保留登录或注册入口，请先确认替代功能")
    view = cfg.get("view", "home")
    if view not in ("home", "sidebar"):
        raise ValueError("view 只支持 home（首页）或 sidebar（侧边栏展开）")
    sidebar = cfg.get("sidebar", {})
    if not isinstance(sidebar, dict):
        raise ValueError("sidebar 需为包含 enabled、style 和 prototypes 的对象")
    has_sidebar_trigger = any(
        any(term in value.lower() for term in ("侧边栏", "侧栏", "菜单", "sidebar", "menu"))
        for value in auth_template.get("topbar", [])
    )
    if has_sidebar_trigger and not sidebar.get("enabled"):
        cfg.setdefault("pending", {})["sidebar"] = ("由AI沿用参考图或选择适配侧栏，补齐两态展开原型" if direct_design else "首页菜单入口已保留，首页确认后集中选择S1–S4并补齐两态侧栏")
    sidebar_path = None
    if sidebar.get("enabled"):
        if sidebar.get("style") not in ("S1", "S2", "S3", "S4"):
            raise ValueError("侧边栏样式需从已提供的 S1–S4 中选择")
        prototypes = sidebar.get("prototypes", {})
        if not isinstance(prototypes, dict):
            raise ValueError("sidebar.prototypes 需按 loggedOut / loggedIn 指向对应原型")
        sidebar_path = prototypes.get(auth_state)
        if not isinstance(sidebar_path, str) or not sidebar_path:
            raise ValueError("请提供与 authState 对应的侧边栏展开原型，不能只提供首页截图")
        sidebar_image = load_image(root / sidebar_path)
        if sidebar_image.width != 750 or not 1 <= sidebar_image.height <= 32768:
            raise ValueError("侧边栏原型需宽750 px，高度按内容扩展（最大32768 px）")
        if view == "sidebar" and (root / cfg["prototype"]).resolve() != (root / sidebar_path).resolve():
            raise ValueError("生成侧边栏展开稿时 prototype 必须使用该状态的侧边栏原型")
    elif view == "sidebar":
        raise ValueError("侧边栏展开视图需先启用并选择侧边栏样式")
    wire = load_image(root / cfg["prototype"])
    if wire.width != 750:
        raise ValueError('首页原型需为750px宽H5布局；不能直接缩放桌面参考图作为首页原型')
    height = round(wire.height * 750 / wire.width)
    if not 1 <= height <= 32768:
        raise ValueError("原型高度不在支持范围")
    wire = wire.resize((750, height), Image.Resampling.LANCZOS)
    canvases = resolve_canvases(cfg, height)
    generation_height = canvases['generationCanvas'][1]
    card_geometry = []
    card_constraints = ""
    corrected_reference = None
    normalized_cards = False
    layout_spec = cfg.get('layoutSpec', {})
    current_layout = layout_prompt(layout_spec)
    if view == "home":
        custom_h5 = direct_design and cfg.get('referenceLayout') == 'h5'
        cards = layout_spec.get('cards', [])
        modules = []
        manifest = cfg if cfg.get("geometry", {}).get("modules") else None
        manifest_path = root / cfg.get("prototypeManifest", str(Path(cfg["prototype"]).with_suffix(".json")))
        if manifest is None and manifest_path.is_file():
            manifest = read(manifest_path)
        if manifest and manifest.get("geometry", {}).get("modules"):
            dimensions = manifest["geometry"]
            if (dimensions.get("sourceWidth"), dimensions.get("sourceHeight")) != (750, height):
                raise ValueError("原型几何与当前页面尺寸不一致，请重新拼接或量测后生成提示词")
            card_geometry = manifest_card_geometry(manifest)
            modules = [m for m in dimensions['modules'] if m.get('module') in ('games', 'platforms')]
            if card_geometry:
                cfg['cardGeometry'] = card_geometry
        unresolved = [g for g in card_geometry if g.get('status') != 'resolved']
        if custom_h5 and (not cards or any('referenceFaceSize' in c for c in cards)):
            cards, unresolved = native_references(cards, modules, card_geometry)
            if cards:
                targets, lines = resolve_reference_cards(cards)
                cfg['layoutSpec'] = dict(layout_spec, cards=targets)
                current_layout = layout_prompt(cfg['layoutSpec'])
                card_constraints = '【卡面素材与首页显示目标】\n' + '\n'.join(lines)
                normalized_cards = bool(lines)
                # The uploaded layout must show the specification ratio; text alone loses to the picture.
                wire, layout_changes = correct_layout(wire, targets)
                if layout_changes:
                    height = wire.height
                    canvases = resolve_canvases(cfg, height)
                    generation_height = canvases['generationCanvas'][1]
                    corrected_reference = wire
                    cfg['correctedLayoutReference'] = {'file': 'page/corrected-layout-reference.png',
                                                       'changes': layout_changes}
                    card_constraints += ('\n上传的布局参考图已把卡面改画为规范比例的灰色占位框；'
                                         '卡面比例以修正版参考图和上述条款为准，不沿用原始布局图的卡形。')
            if unresolved:
                card_constraints += '\n' + '\n'.join(f"{g['source']} 待补参考卡面实测。" for g in unresolved)
        elif card_geometry:
            manifest = dict(manifest, cardGeometry=card_geometry)
            card_constraints = "【卡面实际显示几何】以下尺寸、比例、卡面位置及间距优先于示例与上传规格。\n" + "\n".join(card_prompt_lines(manifest))
        if unresolved and run:
            raise ValueError("卡面准确尺寸尚未识别：" + "; ".join(g.get("reason", g["source"]) for g in unresolved))
    ref = encoded(wire, "PNG")
    model = cfg.get("model", DEFAULT_MODEL)
    longest_edge = 3840 if model.startswith("gpt-image-2") else 4096
    scale = min(1152 / 750, longest_edge / max(750, generation_height))
    size = {key: max(16, round(value * scale / 16) * 16)
            for key, value in (("width", 750), ("height", generation_height))}
    if 'renderSize' in cfg:
        supplied = cfg['renderSize']
        if (not isinstance(supplied, dict) or any(not isinstance(supplied.get(k), int)
                or isinstance(supplied[k], bool) or supplied[k] <= 0 for k in ('width', 'height'))):
            raise ValueError('renderSize需包含width与height正整数')
        size = {k: supplied[k] for k in ('width', 'height')}
        if abs((size['width']/size['height'])/(750/generation_height)-1) > .025:
            raise ValueError('renderSize与generationCanvas比例不一致')
    validate_page_size(model, size)
    base_path = state_base(cfg, root)
    module_gap = cfg.get('moduleGap', 20)
    if type(module_gap) is not int or module_gap <= 0:
        raise ValueError('moduleGap需为正整数像素')
    style = {}
    if cfg.get("useAnalysis"):
        style = analyze(cfg, root, out, run)
        if not run and (out / "analysis/receipt.json").exists():
            style = read(out / "analysis/receipt.json")["result"]
    colors = {"neutral_3": "#CCCCCC"} | style.get("colors", {}) | cfg.get("colors", {})
    required_colors = {"primary", "lead", "neutral_1", "neutral_2", "border", "bg_1", "bg_2",
                       "accent_1", "accent_2", "accent_3", "text_primary"}
    if run and required_colors - colors.keys():
        raise ValueError("请先补齐已确认的11色：" + ", ".join(sorted(required_colors - colors.keys())))
    ground = cfg.get("home_bg", colors.get("bg_1", "#FFFFFF"))
    if not all(re.fullmatch("#[0-9A-Fa-f]{6}", c) for c in [ground, *colors.values()]):
        raise ValueError("配色需要六位十六进制 RGB")
    # Raw reference analysis may describe a desktop device, poster or framing.
    # Direct workflows use the authored H5 prompt and an optional adapted visual brief.
    visual_brief = cfg.get("h5VisualPrompt")
    if not visual_brief and not direct_design:
        visual_brief = style.get("prompt")
    brief = "\n".join(filter(None, [cfg.get("prompt"), visual_brief]))
    if not brief:
        if run: raise ValueError("需要风格提示词或参考图分析结果")
        brief = "Use reference artwork for visual style."
    artwork_path = base_path or (root / cfg['artwork'] if cfg.get('artwork') else None)
    art = encoded(style_image(artwork_path), 'JPEG') if artwork_path else None
    if "layout" in cfg:
        geometry = cfg.get("geometry")
        if not geometry or not geometry["modules"] or (geometry["sourceWidth"],geometry["sourceHeight"]) != (750,height):
            raise ValueError("排版数据需配套提供与原型图一致的 750 宽实测 geometry")
        spec = dict(kind="custom-page", count=1, prompt=brief, reference=ref, geometry=geometry,
                    layout=cfg["layout"], colors=colors, locale=cfg["locale"], home_bg=ground,
                    renderSize=size, workflowMode=cfg.get('workflowMode'),
                    currentLayout=bool(current_layout or cfg.get('layoutOverridePrompt') or direct_design),
                    fittedReferenceCards=normalized_cards, bottomEntries=auth_template.get('bottomnav'))
        if card_constraints:
            spec["cardGeometryPrompt"] = card_constraints
        if art: spec["styleReference"] = art
        rules = bridge("rules", spec)
        prompt = rules["prompt"]
        if rules['renderSize'] != size:
            raise ValueError('排版提示词与网关请求尺寸不一致')
    else:
        if "geometry" in cfg: raise ValueError("geometry 缺少配套 layout")
        wireframe_rules = ("Use the specified card targets. Match the header, module order, banner slots, counts, gaps and footer. "
                           if normalized_cards else "Match its header, module order, exact banner slots, card aspect ratios, visible counts, gaps and footer. ")
        prompt = (f"Generate one edge-to-edge finished H5 homepage corresponding to wireframe image 1, 750x{generation_height}. "
                  f"{wireframe_rules}No device frame, external backdrop or extra modules. Translate functional labels into " + LANG[cfg["locale"]] +
                  ". Apply the style to glyph faces, edges and lighting. Keep idle and active icons in the same color family. "
                  "Use the glyphs specified for the selected layout and authentication state. "
                  + ("Use image 2 for the artwork, materials and palette. " if art else "")
                  + f"Use flat {ground} on exposed Home_bg and gutters. Role colors: {json.dumps(colors)}.\n" + brief)
    if card_constraints and card_constraints not in prompt:
        prompt = card_constraints + "\n\n" + prompt
    spacing = (f"Keep {module_gap}px between independent modules, vertically and horizontally. "
               "Measure visible module/plate edges, not text baselines or floating ornaments. "
               "Keep internal card gaps and proportions; do not enlarge module gaps or empty account plates "
               "to fill the generation canvas. Do not crop modules or stretch cards.")
    prompt += (f"\nCURRENT PAGE CANVAS: render on 750x{generation_height}, "
               f"prototype content height {height}px, delivery content height {canvases['deliveryCanvas'][1]}px. "
               "Generation and compact delivery sizes are separate. Preserve all content and original asset ratios. "
               f"{spacing} Show bottom navigation once. Extra generation background must not become final module spacing.")
    out.mkdir(parents=True, exist_ok=True)
    dest = out / "page"
    dest.mkdir(exist_ok=True)
    if corrected_reference is not None:
        corrected_reference.save(dest / "corrected-layout-reference.png")
    prompt += ("\nKeep the complete reference logo at its original aspect ratio, without stretching or cropping." if reference_branch or direct_design else "\nFor the header logo, fit the complete 600 x 100 px (6:1) artwork proportionally inside its reserved slot, without stretching or cropping.")
    prompt += "\nTreat avatars, glyphs and their plates as separate elements. Avatars must remain circular, glyphs uniformly scaled; never stretch an entire account block to resize its drawer."
    if customization_level:
        prompt += "\nCustomization level: " + customization_level + ". This request renders only the selected homepage or side-menu view; do not add other pages from the tier's broader scope."
    if jackpot is not None and view == "home":
        if jackpot["enabled"]:
            prompt += "\nThe homepage includes the confirmed " + jackpot["style"] + " jackpot slot shown in the adapted wireframe. J1 is a compact title/amount strip; J2 is a large illustration/title/amount panel. Preserve the prepared slot and the rest of the layout. This is a public prize pool, not the user's personal balance."
        else:
            prompt += "\nNo jackpot module is selected. Do not add a jackpot banner, amount strip, or prize-pool section."
    if footer is not None and view == "home":
        if footer["enabled"]:
            footer_groups = {
                "F1": "the complete source footer: three entry columns (娱乐城 15 links, 游戏 6 links, 支持 5 links), licence/responsibility area, four contact channels, three official channels, operating/licence description, two rows of authentic partner/compliance marks, and contact emails/copyright. Preserve the selected full-height wireframe and its grayscale palette; source WG/188.com/licence details are reference examples and must follow the owner's confirmed content",
                "F2": "an about-us paragraph flowing across the full available width, followed by a four-column two-row partner logo grid; use the same grayscale palette as F1 and F3",
                "F3": "three accordion rows followed by the site logo, description/copyright and two responsibility marks",
            }
            prompt += "\nConfirmed footer template " + footer["style"] + ": " + footer_groups[footer["style"]] + ". Follow the adapted wireframe, after the last content module and before the single end-of-page bottom navigation, with 20px major-module gaps. Keep authentic partner logos supplied in the wireframe at their original aspect ratio, colors and letterforms. Do not replace them with initials, LOGO placeholders, or invented/redrawn marks. Use only the provided footer content; example text does not authorize inventing brand, copyright or certification details."
        else:
            prompt += "\nNo footer is selected. Do not add a footer, partner logo grid or footer links."
    if auth_state:
        prompt += "\nAuthentication template: " + auth_state + ". Follow this state-specific wireframe and these exact region rules: " + json.dumps(auth_template, ensure_ascii=False) + "."
        if auth_state == "loggedOut":
            prompt += "\nThis is a logged-out visitor. Show login/register entry points; never show a personal nickname, balance amount (including a fake zero), VIP level, unread personal messages, or individual income. Only use the listed public mid-navigation entries. Account actions require login."
        else:
            prompt += "\nThis is a logged-in user. Replace login/register with the listed account tools. Do not show a login or registration entry anywhere, including the bottom navigation. Show account information only in the designated region. Do not combine the two authentication states."
    if sidebar.get("enabled"):
        prompt += "\nThe selected side-menu layout is " + sidebar["style"] + ". Its paired expanded-state wireframe has been prepared separately."
        if view == "sidebar":
            top = sidebar.get("top", 90)
            prompt += f" Render the expanded side-menu view shown in wireframe image 1. S1/S2/S3 use their original-width left drawer starting at y={top} below the complete homepage header over a dimmed homepage; preserve the whole top bar and do not add a close button. S3 has no explanatory footer text. S4 uses the full-screen accordion menu with 20px gaps between every major block and a distinctly lighter primary-menu heading plate than its secondary-menu plate. Show all selected entries clearly without shrinking the long list into unreadable text."
        else:
            prompt += " This image is the closed-menu homepage: keep the menu trigger in the specified top bar; do not draw an expanded side menu or add its content to the homepage flow."
    if direct_design and view == 'home':
        starter = cfg.get('promptVariant') or cfg.get('selection', {}).get('starter')
        banner_size = cfg.get('bannerDisplaySize')
        if banner_size is not None:
            if not isinstance(banner_size, dict) or any(
                not isinstance(banner_size.get(key), int) or isinstance(banner_size.get(key), bool)
                or banner_size[key] <= 0 for key in ('width', 'height')
            ):
                raise ValueError('bannerDisplaySize需包含正整数width和height')
            banner_dimensions = (banner_size['width'], banner_size['height'])
        else:
            banner_dimensions = DEFAULT_BANNER_SIZES.get(starter)
        if banner_dimensions:
            banner_width, banner_height = banner_dimensions
            prompt += (f"\nBANNER DISPLAY SIZE: Use {banner_width}x{banner_height}px on the 750px-wide design. "
                       "This size takes priority over the initial wireframe's older banner slot. "
                       "Keep this banner size and fit other regions within the canvas; do not shrink the banner.")
    layout_override = cfg.get('layoutOverridePrompt')
    if layout_override:
        if not isinstance(layout_override, str):
            raise ValueError('layoutOverridePrompt需为业主要求的布局调整文字')
        prompt += ("\nLATEST OWNER LAYOUT REQUIREMENTS: The following changes take priority over the initial wireframe, "
                   "its measured card geometry, module order and earlier preservation instructions. Use image 1 as "
                   "the starting layout reference; apply these changes directly and keep all unaffected content. "
                   "Any new dimensions are design targets, not measurements of a rebuilt wireframe.\n" + layout_override)
    if current_layout:
        prompt += '\nCURRENT LAYOUT SPECIFICATION (overrides old gap/count clauses):\n' + current_layout
    if base_path:
        prompt += ('\nImage 2 is the completed ' + cfg['stateBase']['authState'] +
                   ' homepage. Preserve its artwork and icon geometry in these unchanged regions: ' +
                   ', '.join(cfg['stateBase']['preserveRegions']) +
                   '. Change only the requested authentication controls/regions, following image 1 and the current specification.')
    validate_page_size(model, size)
    payload = dict(prompt=prompt, reference=ref, **size, imageModel=model)
    if art: payload["styleReference"] = art
    if run:
        cached = (dest / 'receipt.json').is_file()
        result = paid(dest, "image", payload)
        if not (dest / 'prompt.txt').is_file():
            (dest / 'prompt.txt').write_text(prompt, encoding='utf8')
        page_key = f"{view}:{auth_state}"
        receipt_path = str((dest/'receipt.json').relative_to(root))
        previous_target = cfg.get('pageLayoutTargets', {}).get(page_key, {})
        if (cached and previous_target.get('generationReceipt') == receipt_path
                and any(item.get('key') == page_key for item in cfg.get('deliveryItems', []))):
            # Reusing this receipt must not overwrite a later locally reflowed/registered page.
            if (dest / 'homepage.png').is_file():
                return result
        im = load_image(dest / "original")
        if abs((im.width / im.height) / (750 / generation_height) - 1) > .025:
            raise ValueError(f"已保留网关原图 {im.size}，与生成画布750×{generation_height}比例不符，请人工核对。")
        scaled_height = round(im.height * 750 / im.width)
        im.resize((750, scaled_height), Image.Resampling.LANCZOS).save(dest / "homepage.png")
        canvases['generatedAt750'] = [750, scaled_height]
        canvases['reflowRequired'] = canvases['generatedAt750'] != canvases['deliveryCanvas']
        delivery.register(cfg, root, page_key, dest / "homepage.png", "home" if view == "home" else "sidebar-page", "首页" if view == "home" else "侧边栏", auth_state, "gateway-generated", dest / "prompt.txt", (750,scaled_height))
        if direct_design or cfg.get('layoutSpec'):
            cfg['pageLayoutReviewRequired'] = True
            cfg.setdefault('pageLayoutTargets', {})[f'{view}:{auth_state}'] = {
                'layoutSpec': cfg.get('layoutSpec', {}), 'deliveryCanvas': canvases['deliveryCanvas'],
                'stateBase': cfg.get('stateBase'), 'generationReceipt': receipt_path}
        cfg.setdefault('pending', {})[f'{view}:{auth_state}:layout'] = (
            '需按deliveryCanvas重排并登记最终图；不能把生成图非等比缩放为紧凑页面。'
            if canvases['reflowRequired'] else '需在最终图片测量间距、卡面、文本与遮挡后验收。')
        write(dest / 'layout-status.json', dict(canvases, status='pending-final-image-review'))
        return result
    (dest / "planned-prompt.txt").write_text(prompt, encoding="utf8")
    report = {"render":size,"delivery":canvases['deliveryCanvas'],"generationCanvas":canvases['generationCanvas'],
              "contentHeight":canvases['contentHeight'], "reflowRequired":canvases['reflowRequired'],
              "references":1+int(bool(art)), "model":payload["imageModel"], "authState":auth_state, "view":view,
              "layoutReview":"pending-final-image-measurement"}
    if card_geometry:
        report["cardGeometry"] = card_geometry
    report["customizationLevel"] = customization_level
    report["jackpot"] = jackpot
    report["footer"] = footer
    if sidebar_path:
        report["sidebarStyle"] = sidebar["style"]
        report["sidebarPrototype"] = str(root / sidebar_path)
    missing = []
    if direct_design and not cfg.get('layoutSpec'):
        missing.append('交付前需从本次要求和原型补录layoutSpec，再测量最终图')
    if not customization_level and not direct_design:
        missing.append("尚未确认定制等级")
    if jackpot is None and not direct_design:
        missing.append("尚未选择彩金池布局或不添加")
    if footer is None and view == "home" and not direct_design:
        missing.append("尚未记录页脚模板F1/F2/F3或不添加，添加时先展示页脚选型图")
    if not auth_state:
        missing.append("尚未区分已登录和未登录模板，实际生图前需补齐状态与对应原型")
    if missing:
        report["warning"] = "；".join(missing)
    return report

def fit(board, im, box):
    x,y,w,h = box
    im = ImageOps.contain(im, (w,h), Image.Resampling.LANCZOS).convert("RGBA")
    board.paste(im, (x+(w-im.width)//2, y+(h-im.height)//2), im)

CUTOUT_HELP = ("本机没有本地去背工具，无法把这张图去背：{raw}。"
               "请重新生成透明背景的图片（网关路线会自动请求透明背景），"
               "或在任务虚拟环境安装 rembg 并下载 u2net 模型后重试。")
_cutout_lock = threading.Lock()
_cutout_session = None

def local_subject(im,raw):
    global _cutout_session
    if not (Path(os.environ.get("U2NET_HOME",Path.home()/".u2net"))/"u2net.onnx").is_file():
        raise ValueError(CUTOUT_HELP.format(raw=raw))
    with _cutout_lock:
        try:
            from rembg import new_session,remove
        except ImportError:
            raise ValueError(CUTOUT_HELP.format(raw=raw)) from None
        if _cutout_session is None:
            os.environ.setdefault("OMP_NUM_THREADS","2")
            _cutout_session=new_session("u2net",providers=["CPUExecutionProvider"])
        result=remove(im,session=_cutout_session).convert("RGBA")
    alpha=result.getchannel("A").point(lambda v:0 if v<45 else 255 if v>210 else round((v-45)*255/165))
    if not alpha.getbbox() or alpha.histogram()[0]<.04*im.width*im.height:
        raise ValueError(f"请检查本地去背结果：{raw}")
    result.putalpha(alpha)
    return result

def cutout(raw, dest, size):
    im = load_image(raw)
    # Remove only edge-connected chroma matte. Interior light fills survive.
    mask = im.convert("RGB").point(lambda n:n)
    r,g,b = mask.split()
    from PIL import ImageChops
    def threshold(channel, value):
        return channel.point(lambda v:255 if v >= value else 0)
    matte = ImageChops.multiply(threshold(ImageChops.subtract(r,g),100),threshold(ImageChops.subtract(b,g),100))
    padded = ImageOps.expand(matte, border=1, fill=255)
    ImageDraw.floodfill(padded,(0,0),128)
    keep = padded.crop((1,1,im.width+1,im.height+1)).point(lambda n:0 if n==128 else 255)
    # A keyed background can also show through enclosed holes in rings and handles.
    if keep.histogram()[0] > im.width*im.height*.04:
        chroma=ImageChops.darker(ImageChops.subtract(r,g),ImageChops.subtract(b,g))
        key=chroma.point(lambda n:255 if n<100 else max(0,255-(n-100)*4))
        keep=ImageChops.darker(keep,key)
    alpha = ImageChops.multiply(im.getchannel("A"),keep)
    bbox = alpha.getbbox()
    if not bbox or alpha.histogram()[0] < .04*im.width*im.height:
        im=local_subject(im,raw)
        alpha=im.getchannel("A")
        bbox=alpha.getbbox()
    im.putalpha(alpha)
    canvas = Image.new("RGBA",size)
    obj = ImageOps.contain(im.crop(bbox),(size[0]-4,size[1]-4),Image.Resampling.LANCZOS)
    canvas.alpha_composite(obj,((size[0]-obj.width)//2,(size[1]-obj.height)//2))
    temporary = dest.with_suffix(".part")
    canvas.save(temporary, format="PNG")
    temporary.replace(dest)

def icon_resource(key, name):
    group = key.split("-", 1)[0]
    return (Path(ICON_FOLDERS[group]) / Path(name).name).as_posix() if group in ICON_FOLDERS else name

def publish_layout_icons(directory, files, *, monochrome=False):
    """Merge deliveries under the layout root using the mapped project resource paths."""
    directory.mkdir(parents=True, exist_ok=True)
    batch = {}
    for name, data in files:
        resource = Path(name)
        if resource.anchor or ".." in resource.parts or not (directory/resource).resolve().is_relative_to(directory.resolve()):
            raise ValueError(f"无效资源路径：{name}")
        if resource.suffix.lower() == ".svg" and resource.name.startswith("icon_dt_"):
            continue
        if monochrome and resource.name.startswith("icon_dtfl_") and resource.suffix.lower() == ".png":
            continue
        if resource in batch and batch[resource] != data:
            raise ValueError(f"资源路径重复：{name}")
        batch[resource] = data
    for resource, data in batch.items():
        target = directory / resource
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(target.suffix + ".part")
        temp.write_bytes(data)
        temp.replace(target)
    return directory

def icons(cfg,root,out,stage,run,scope=None):
    if run:
        require_generation_choice(cfg, assistant_only=True)
    override = scope
    scope = resolve_scope(cfg, override)
    if run and override is not None:
        cfg["iconScope"] = scope
        cfg["iconScopeSource"] = "explicit-scope"
    if run and stage == "remaining" and cfg.get("iconSamples") and not (cfg.get("iconsBatchAuthorized") and cfg.get("scopeAuthorization")):
        try:
            delivery.require_confirmation(cfg,root,"iconSamples")
        except ValueError:
            confirmed = {item['key']:item for item in cfg.get('deliveryItems',[]) if item.get('status')=='confirmed'}
            if not all(sample['key'] in confirmed and confirmed[sample['key']].get('confirmation',{}).get('fingerprint') == hashlib.sha256((root/sample['path']).read_bytes()).hexdigest() for sample in cfg['iconSamples']):
                raise ValueError("样张尚未确认或已修改，请展示样张并记录用户确认后再铺量")
    if run and stage == "remaining" and cfg.get("backToTopExport",False):
        delivery.back_to_top_export_file(cfg,root)
    page_path = root / cfg["finished"] if cfg.get("finished") else out / "page/homepage.png"
    im = load_image(page_path)
    mapping = read(BRIDGE.with_name("slice-names.json"))
    for key,filename in cfg.get("iconFiles",{}).items():
        mapping[key] = [filename,"本项目按模块扩展命名"]
    items, labels = required_icons()
    selected_only = {"my-results": "我的战绩", "software-recommendations": "软件推荐"}
    labels["discover"] = "发现"
    labels.update(selected_only)
    jobs = []
    meanings = labels | ICONS | {"faq":"常见问题", "coupon":"折扣券", "discover":"发现"} | cfg.get("iconMeanings", {})
    for name in MESSAGE_ICONS:
        legacy_key = f"mid-{name}-default"
        mapping.setdefault(f"message-{name}-default", mapping[legacy_key])
    groups = icon_groups(cfg, scope)
    for group, spec in groups.items():
        x, y, rw, rh = spec.get("rect", (0, 0, im.width, im.height))
        group_image = load_image(root / spec["image"]) if spec.get("image") else im
        if min(x,y)<0 or min(rw,rh)<=0 or x+rw>group_image.width or y+rh>group_image.height:
            raise ValueError(f"{group} 模块超出成品边界")
        ids = spec["ids"]
        if len(set(ids))!=len(ids): raise ValueError("图标 ID 重复")
        for name in ids:
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",name) or not meanings.get(name):
                raise ValueError("图标 ID 需为英文短横线名称，新增入口请在 iconMeanings 填写语义")
            for state in states(group):
                jobs.append((group,name,state,(x,y,x+rw,y+rh)))
    if not jobs: raise ValueError("缺少可见图标清单")
    samples = []
    for group, preferred in [("game","fishing"),("mid","deposit"),("bottom","home"),("sidebar","tasks")]:
        entries=[j for j in jobs if j[0]==group]
        if entries:
            name=next((j[1] for j in entries if j[1]==preferred),entries[0][1])
            samples.extend(j for j in entries if j[1]==name)
    if "mid" not in groups:
        samples.extend(job for job in jobs if job[0] == "message")
    folder=out / "icons"
    if run:
        folder.mkdir(parents=True,exist_ok=True)
    def stem(j): return "-".join(j[:3])
    def png(j): return folder / (stem(j)+".png")
    plan=samples if stage=="sample" else jobs
    if stage == 'remaining':
        cfg['requiredIconKeys'] = [f'{group}:{name}:{state}' for group, name, state, _ in plan]
    vector_files = cfg.get("gameTypeVectors", {})
    need_vectors = stage == "remaining"
    if need_vectors and run:
        if not vector_files:
            vector_files = export_game_vectors(root / "游戏类型", cfg.get("gameVectorColor", "#FFFFFF"))
            cfg["gameTypeVectors"] = vector_files
        if set(vector_files) != set(items["game"]):
            raise ValueError("游戏类型必须提供规范13类纯矢量SVG设计，彩色PNG不能替代")
        compatible_files = {}
        for name,source_path in vector_files.items():
            target = root / "游戏类型" / Path(mapping["game-"+name+"-default"][0]).with_suffix(".svg").name
            normalize_svg_compatibility(root/source_path,target)
            compatible_files[name] = str(target.resolve())
        vector_files = compatible_files
        cfg["gameTypeVectors"] = vector_files
        from xml.etree import ElementTree
        for name, path in vector_files.items():
            svg = ElementTree.parse(root / path).getroot()
            if (svg.tag != "{http://www.w3.org/2000/svg}svg"
                    or svg.get("viewBox", "").split() != ["0", "0", "100", "76"]
                    or any(node.tag.rsplit('}',1)[-1] in ('image','foreignObject') for node in svg.iter())):
                raise ValueError(f"{name} 类型 SVG 需要100×76画布")
    on_page = dict(cfg.get("homepageIconReferences", {}))
    for name in MESSAGE_ICONS:
        legacy_key = f"mid-{name}-default"
        if legacy_key in on_page:
            on_page.setdefault(f"message-{name}-default", on_page[legacy_key])
    owner_solid = cfg.get("bottomIconSpec") == "solid" and cfg.get("bottomIconSpecSource") == "owner"
    ready = {}
    for job in plan:
        key = stem(job)
        entry = on_page.get(key, {})
        if entry.get("asset") and not (owner_solid and job[0] == "bottom"):
            file = root / entry["asset"]
            with Image.open(file) as asset:
                if asset.format != "PNG" or asset.size != SIZES[job[0]] or "A" not in asset.getbands():
                    raise ValueError(f"成品切图尺寸或透明格式有误：{file}")
            ready[key] = file
    plan.sort(key=lambda job: (stem(job) not in ready, stem(job) not in on_page))
    if not run:
        return {"stage": stage, "total": len(plan),
                "missing": sum(not png(j).exists() and stem(j) not in ready for j in plan),
                "onPage": [stem(j) for j in plan if stem(j) in on_page],
                "supplement": [stem(j) for j in plan if stem(j) not in on_page],
                "items": [stem(j) for j in plan],
                "scope": scope, "vectors": sorted(items["game"]) if need_vectors else [],
                "totalVectors": 13 if need_vectors else 0}
    # Each generated family uses a measured crop and written analysis of the approved artwork.
    references = cfg.get("iconStyleReferences", {})
    reference_images = {}
    reference_signatures = {}
    for group in sorted({j[0] for j in plan}):
        ref = references.get(group, {})
        ensure_module_preset(cfg, group, root, '；'.join(meanings[j[1]] for j in plan if j[0] == group))
        if not ref.get("rect"):
            raise ValueError(f"请记录 {group} 的参考区域 rect")
        image = load_image(root / ref["image"]) if ref.get("image") else im
        x, y, w, h = ref["rect"]
        if min(x, y) < 0 or min(w, h) <= 0 or x+w > image.width or y+h > image.height:
            raise ValueError(f"{group} 图标风格参考超出成品边界")
        crop = image.crop((x, y, x+w, y+h))
        reference_images[group] = crop
        reference_signatures[group] = [ref, hashlib.sha256(crop.tobytes()).hexdigest()]
    identity=[hashlib.sha256(page_path.read_bytes()).hexdigest(),cfg.get("model",DEFAULT_MODEL),
              cfg.get("colors",{}),cfg.get("bottomIconSpec","default"),cfg.get("gameIconStyle")]
    bottom_spec = BottomIconSpec(cfg.get("bottomIconSpec", "default")) if any(job[0] == "bottom" for job in plan) else None
    mid_spec = MidIconSpec()
    game_spec = GameIconSpec()
    bottom_prompts = read(BRIDGE.parents[1] / "assets/bottom-icon-spec/default-prompts.json") if cfg.get("bottomIconSpec", "default") == "default" else {}
    reference_index = read(BRIDGE.parents[1] / "assets/icon-reference-index.json")
    reference_hashes = {
        entry["file"]: hashlib.sha256((BRIDGE.parents[1] / "assets" / entry["file"]).read_bytes()).hexdigest()
        for entry in reference_index["icons"]
    }
    identity.extend([mid_spec.prompts, bottom_prompts, owner_solid, reference_hashes])
    identity.extend([game_spec.slots, bottom_style(cfg), cfg.get("stateVariation"), cfg.get("bottomStateColors")])
    manifest=folder/"source.json"
    item_sources = {}
    for job in plan:
        entry = on_page.get(stem(job), {})
        signature = [entry, meanings[job[1]]]
        if entry.get("asset"):
            signature.append(hashlib.sha256((root / entry["asset"]).read_bytes()).hexdigest())
        elif entry.get("image") and entry.get("rect"):
            x,y,w,h = entry["rect"]
            signature.append(hashlib.sha256(load_image(root/entry["image"]).crop((x,y,x+w,y+h)).tobytes()).hexdigest())
        item_sources[stem(job)] = fingerprint(signature)
    delivery.merge_cache(manifest, fingerprint(identity), reference_signatures, item_sources)
    for key, file in ready.items():
        dest = folder / (key + ".png")
        if dest.resolve() != file.resolve():
            temp = dest.with_suffix(".part")
            temp.write_bytes(file.read_bytes())
            temp.replace(dest)
    if stage=="remaining" and any(not png(j).exists() for j in samples):
        raise ValueError("请先生成并检查样图")
    same_geometry = color_only(cfg)
    state_colors = cfg.get("bottomStateColors", {})
    def render(job):
        group,name,state,rect=job
        if png(job).exists(): return
        dest=folder/stem(job)
        if group == "bottom" and same_geometry:
            other = "active" if state == "idle" else "idle"
            paired = folder / f"bottom-{name}-{other}.png"
            if paired.is_file():
                color = state_colors.get(state)
                if not color or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                    raise ValueError(f"请从定稿底栏取色，填写 bottomStateColors.{state} 以复用同一轮廓")
                with Image.open(paired) as base:
                    recolored = Image.new("RGBA", base.size, color)
                    recolored.putalpha(base.getchannel("A"))
                target = png(job)
                dest.mkdir(parents=True, exist_ok=True)
                delivery.save(dest/"state-source.json", {"source": paired.name, "color": color})
                recolored.save(target.with_suffix(".part"), format="PNG")
                target.with_suffix(".part").replace(target)
                return
        if (dest/"receipt.json").is_file() and (dest/"original").is_file():
            review_file = dest/"style-review.json"
            preset = ensure_module_preset(cfg, group, root, meanings[name])
            if not review_file.is_file() or not validate_review(read(review_file), preset, dest/"original"):
                raise ValueError('旧原图缺少锁定风格验收；先验收，不能直接标记完成：' + stem(job))
            cutout(dest/"original",png(job),SIZES[group])
            return
        meaning = "带缺口的优惠券" if (group,name)==("mid","promos") else meanings[name]
        state_label = {"idle":"未选中", "active":"选中", "default":"默认"}[state]
        width, height = SIZES[group]
        preset = ensure_module_preset(cfg, group, root, meaning)
        # The locked preset is the only style input. A semantic silhouette is subject data.
        subject = f'一枚{meaning}，{state_label}状态；最终等比切图{width}×{height}px。' + delivery.semantic_requirements(name)
        def request_image(request):
            stage = Path(request['dest']).parent
            payload = {key: value for key, value in request.items() if key != 'dest'}
            result = paid(stage/'gateway', 'image', payload)
            Path(request['dest']).write_bytes((stage/'gateway/original').read_bytes())
            return result
        generated = generate_one({'name': stem(job), 'subject': subject,
            'negative_auto': references[group].get('negative_auto', []), 'negative': references[group].get('negative', '')}, preset, dest,
            cfg.get('model', DEFAULT_MODEL), generate=request_image)
        if generated['status'] != 'passed': raise ValueError('达到重试上限，图标未通过验收：' + stem(job))
        actual = Path(generated['image']); attempt_dir = actual.parent
        (dest/'original').write_bytes(actual.read_bytes())
        write(dest/'receipt.json', {'result': read(attempt_dir/'receipt.json')})
        write(dest/'style-review.json', read(attempt_dir/'验收.json'))
        (dest/'prompt.txt').write_bytes((attempt_dir/'提示词.md').read_bytes())
        cutout(dest/'original', png(job), SIZES[group])
    if stage=="remaining" and scope=="spec":
        # Process each idle/active pair in order. The approved homepage icons
        # provide a stable family reference across independent items.
        pairs={}
        for job in plan:
            pairs.setdefault(job[:2],[]).append(job)
        def render_pair(pair):
            for job in pair: render(job)
        with ThreadPoolExecutor(max_workers=4) as pool:
            page_jobs = [job for job in plan if stem(job) in on_page]
            for job in page_jobs:
                render(job)
            remaining_pairs = [[job for job in pair if stem(job) not in on_page] for pair in pairs.values()]
            for _ in pool.map(render_pair, (pair for pair in remaining_pairs if pair)):
                pass
    else:
        for job in plan: render(job)
    if same_geometry:
        for name in {j[1] for j in plan if j[0] == "bottom"}:
            delivery.check_state_masks(folder/f"bottom-{name}-idle.png", folder/f"bottom-{name}-active.png", name)
    directory = root
    resources = []
    if stage=="remaining":
        entries=[(stem(job),png(job),cfg.get("iconLabels",{}).get(job[1],labels.get(job[1],meanings[job[1]]))) for job in plan]
        top_labels={"message":"消息","notification":"通知","settings":"设置","personal-info":"个人资料","support":"客服","language":"语言"}
        for key,path in cfg.get("topbarFiles",{}).items():
            entries.append(("top-"+key, root/path, top_labels[key]))
        for key,plate in cfg.get("plateFiles",{}).items():
            if key not in mapping: raise ValueError("底板切图缺少命名映射 "+key)
            entries.append((key,root/plate["path"],plate["label"]))
        report=[]
        for key,file,label in entries:
            resource,source=mapping.get(key,[file.name,"本项目按模块扩展命名"])
            resource=icon_resource(key,resource)
            with Image.open(file) as img:
                report.append([label,key,*img.size,resource,source])
            resources.append((resource, file.read_bytes()))
        vector_files=cfg.get("gameTypeVectors",{})
        if vector_files and set(vector_files)!=set(items["game"]):
            raise ValueError("单色类型 SVG 需覆盖规范内的 13 个类型")
        for key,source_path in vector_files.items():
            from xml.etree import ElementTree
            file=root/source_path
            svg=ElementTree.parse(file).getroot()
            if svg.tag!="{http://www.w3.org/2000/svg}svg" or svg.get("viewBox","").split()!=["0","0","100","76"]:
                raise ValueError("类型 SVG 需要 100×76 画布")
            color_path=Path(mapping["game-"+key+"-default"][0])
            resource=icon_resource("game-"+key,color_path.with_suffix(".svg").name)
            resources.append((resource, file.read_bytes()))
            report.append([labels[key],"game-"+key+"-solid",100,76,resource,"对应彩色类型图的实心白色矢量版"])
        delivery.save(folder/"切图命名对照.json",[
            {'名称':label,'内部标识':key,'宽':width,'高':height,'交付路径':resource,'命名依据':source}
            for label,key,width,height,resource,source in report
        ])
    else:
        resources = [(icon_resource(stem(job), mapping.get(stem(job), [png(job).name])[0]), png(job).read_bytes()) for job in plan]
    if stage == "remaining" and cfg.get("backToTopExport",False):
        file=delivery.back_to_top_export_file(cfg,root)
        resources.append((delivery.BACK_TO_TOP_RESOURCE,file.read_bytes()))
    publish_layout_icons(directory, resources, monochrome=not has_color_game_design(cfg))
    if stage == "remaining" and cfg.get("backToTopExport",False):
        delivery.register(cfg,root,"common:back-to-top",directory/delivery.BACK_TO_TOP_RESOURCE,
                          "back-to-top","置顶按钮","default","approved-asset",size=(100,100))
    for job in plan:
        group,name,state,_ = job
        resource = icon_resource(stem(job), mapping.get(stem(job), [png(job).name])[0])
        prompt_file = folder/stem(job)/"prompt.txt"
        label = cfg.get("iconLabels",{}).get(name,labels.get(name,meanings[name]))
        method = "approved-asset" if stem(job) in ready else "gateway-generated"
        if stem(job) not in ready and (folder/stem(job)/"state-source.json").is_file():
            method = "local-state-recolor"
        registered = delivery.register(cfg,root,f"{group}:{name}:{state}",root/resource,group,label,state,
                          method,
                          prompt_file if prompt_file.exists() else None,SIZES[group])
        receipt_file = folder/stem(job)/'receipt.json'
        source_file = folder/stem(job)/'original'
        if receipt_file.is_file() and source_file.is_file():
            registered['generationEvidence'] = {'route': 'gateway', 'receipt': str(receipt_file.relative_to(root)),
                'source': str(source_file.relative_to(root)), 'sourceFingerprint': hashlib.sha256(source_file.read_bytes()).hexdigest()}
            review_file = folder/stem(job)/'style-review.json'
            if review_file.is_file():
                registered['generationEvidence']['styleReview'] = str(review_file.relative_to(root))
                registered['generationEvidence']['stylePreset'] = references[group]['stylePreset']
        elif name in cfg.get('colorIconEvidence', {}):
            registered['generationEvidence'] = cfg['colorIconEvidence'][name]
    if need_vectors:
        for name,path in vector_files.items():
            delivery.register(cfg,root,f"game:{name}:vector",root/path,"game",labels[name],"vector","native-svg-design",size=(100,76))
    if stage == "sample":
        sample_keys={f"{group}:{name}:{state}" for group,name,state,_ in plan}
        cfg["iconSamples"]=[{'key':item['key'],'path':item['path']} for item in cfg['deliveryItems'] if delivery.canonical_key(item['key']) in sample_keys]
    if stage == "remaining":
        delivery.write_naming_json(root/"切图命名对照.json",delivery.exported_items(cfg))
    inspection=out/"inspection"
    inspection.mkdir(parents=True,exist_ok=True)
    from preview_layout import build_module_preview
    for group in ICON_FOLDERS:
        names = {job[1] for job in plan if job[0] == group}
        if stage == "sample" and group != "bottom":
            continue
        if not names and not (group == "game" and need_vectors):
            continue
        title = ICON_FOLDERS[group]
        build_module_preview(group, directory/title, inspection/(title+"预览.png"),
                             style=cfg.get("bottomIconSpec", "default"), names=names)
    return {"directory": str(directory), "count": len(resources)}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["layouts","models","analyze","page","icons"])
    parser.add_argument("manifest",type=Path,nargs="?")
    parser.add_argument("--run",action="store_true")
    parser.add_argument("--stage",choices=["sample","remaining"],default="sample")
    parser.add_argument("--scope",choices=["spec","visible"],default=None)
    args=parser.parse_args()
    if args.action=="layouts": return read(PRESETS / "index.json")
    if args.action=="models": return bridge("models")
    if not args.manifest: parser.error("缺少项目 JSON 文件")
    root=args.manifest.resolve().parent
    cfg=read(args.manifest)
    cfg.setdefault("locale","zh-Hans")
    if cfg["locale"] not in LANG: raise ValueError("无效语言")
    out=root / cfg.get("output","generated")
    if args.action=="analyze": return analyze(cfg,root,out,args.run)
    color_requested = cfg.get('gameIconStyle') == 'color' or bool(cfg.get('colorIconModules')) or any(
        re.search(r'三维|3D|树脂|水晶|宝石|CG渲染', ' '.join(str(reference.get(key, '')) for key in ('material', 'rendering', 'analysis')), re.I)
        for reference in cfg.get('iconStyleReferences', {}).values())
    if args.action in ('page', 'icons') and (args.run or cfg.get('generationMethod')):
        require_generation_choice(cfg)
    if args.action == 'icons' and color_requested and cfg.get('generationMethod', {}).get('mode') in ('owner-platform', 'prompt-only'):
        from color_prompt_fallback import prepare_game_prompts
        result = prepare_game_prompts(cfg, root, '沿用用户已选择的第三方平台或仅保存提示词路线')
        write(args.manifest, cfg)
        return result
    if args.action in ('page', 'icons') and args.run:
        require_generation_choice(cfg, assistant_only=True)
    if args.action in ('page', 'icons') and (args.run or cfg.get('generationMethod', {}).get('mode') == 'assistant'):
        try:
            discovered = bridge('gateway-status')
            cfg['gatewayDiscovery'] = discovered
            chosen = cfg.get('model')
            available = discovered['imageModels']
            if not chosen:
                chosen = next((name for name in (DEFAULT_MODEL, 'gpt-image-2.5-flare', 'gpt-image-2') if name in available), available[0] if available else None)
                if chosen: cfg['model'] = chosen
            if not available or chosen not in available:
                raise ValueError('用户网关没有本次可用的AI图片生成模型')
        except ValueError as error:
            if args.action == 'icons' and color_requested:
                from color_prompt_fallback import prepare_game_prompts
                result = prepare_game_prompts(cfg, root, str(error))
                write(args.manifest, cfg)
                return result
            raise
    if args.action=="page":
        require_selection(cfg, 'page')
        if "preset" in cfg:
            preset=cfg["preset"]
            if preset not in read(PRESETS / "index.json"):
                raise ValueError("未知排版，请用 layouts 查看内置原型")
            if any(k in cfg for k in ("prototype","layout","geometry")):
                raise ValueError("请选择内置 preset 或提供自己的原型与排版数据")
            cfg.update(read(PRESETS / (preset+".json")))
            cfg["prototype"]=str(PRESETS / (preset+".png"))
        if not cfg.get("prototype"):
            raise ValueError("请先选首页排版，填写 preset 或 prototype")
        result = page(cfg,root,out,args.run)
        if args.run: write(args.manifest,cfg)
        return result
    result = icons(cfg,root,out,args.stage,args.run,args.scope)
    if args.run: write(args.manifest,cfg)
    return result

if __name__=="__main__":
    try: print(json.dumps(main(),ensure_ascii=False,indent=2))
    except (OSError,KeyError,ValueError) as e: sys.exit(str(e))

