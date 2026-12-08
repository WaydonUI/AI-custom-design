"""Historical Pillow annotations of cached Figma wireframe exports.

The current workflow uses actual Figma native exports; these local annotations
do not replace native editing or current previews. This script is deterministic
and makes no AI/gateway calls. Source module IDs and measured slots live in
assets/core-layouts/source-slots.json.
"""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1] / "assets/core-layouts"
SOURCE = ROOT / "source"
OUT = ROOT / "annotated"
INK = "#F1F1F4"
MUTED = "#C2C2CA"
BG = "#1D1D20"

SOURCES = {
    "topbar": ["65826:450927", "65826:450930", "65826:450933", "65826:450936",
               "65826:450939", "65826:450942", "65826:450945", "65826:450948"],
    "banner": ["66229:408874", "66229:408884", "66229:408894", "66229:408904"],
    "notice": ["65826:451010", "65826:451013", "65826:451016", "65826:451019"],
    "midnav": ["65826:451283", "65826:451286", "65826:451289", "65826:451292", "65826:451295", "65826:451298"],
    "gamemenu": ["65826:451442", "65826:451445", "65826:451448", "65826:451451"],
    "bottomnav": ["65827:16787", "65827:16790"],
    "extra": ["65826:451027", "65826:451464", "65826:451331", "65826:451334",
              "65826:452558", "65827:16642", "65827:16645"],
}
LABELS = {
    "topbar": ["T1-未登录", "T1-已登录", "T2-未登录", "T2-已登录",
               "T3-未登录", "T3-已登录", "T4-未登录", "T4-已登录"],
    "banner": ["B1", "B2", "B3", "B4"],
    "notice": ["N1", "N2", "N3", "N4"],
    "midnav": ["M1-未登录", "M1-已登录", "M2-未登录", "M2-已登录", "M3-未登录", "M3-已登录"],
    "gamemenu": ["G1", "G2", "G3", "G4"],
    "bottomnav": ["BN1", "BN2"],
    "extra": ["S1", "P1", "J1", "J2", "R1", "D1", "D2"],
}
MENU = ["热门", "棋牌", "捕鱼", "电子", "区块链", "真人", "客服", "彩票"]
MENU_ICONS = ["star-fill", "diamonds-four-fill", "fish-fill", "game-controller-fill",
              "cube-fill", "user-circle-fill", "headset-fill", "ticket-fill"]


def font(size):
    return ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", size)


def icon(canvas, key, rect):
    path = ROOT / "icons" / (key + ".png")
    if not path.exists():
        return
    x, y, w, h = map(round, rect)
    obj = Image.open(path).convert("RGBA")
    obj = ImageOps.contain(obj, (max(1, min(w-6, 48)), max(1, min(h-6, 48))), Image.Resampling.LANCZOS)
    canvas.alpha_composite(obj, (x+(w-obj.width)//2, y+(h-obj.height)//2))


def put_text(draw, rect, value, *, size=18, center=False, clear=True, fill=INK, limit=None):
    x, y, w, h = rect
    if not value:
        return
    if clear:
        draw.rectangle((round(x), round(y), round(x+w+2), round(y+h+2)), fill=BG)
    for current in range(size, 11, -1):
        f = font(current)
        box = draw.textbbox((0, 0), value, font=f)
        if box[2]-box[0] <= (limit or w+28):
            break
    xx = x+(w-(box[2]-box[0]))/2 if center else x
    yy = y+(h-(box[3]-box[1]))/2-box[1]
    draw.text((round(xx), round(yy)), value, font=f, fill=fill)


def annotate(group, label, node):
    image = Image.open(SOURCE / (node["id"].replace(":", "-") + ".png")).convert("RGBA")
    overflow = 36 if group == "bottomnav" and label == "BN1" else 0
    if image.size != (round(node["width"]), round(node["height"])+overflow):
        raise ValueError(f"Figma export changed size: {node['id']}")
    d = ImageDraw.Draw(image)
    slots = [dict(s, y=s["y"]+overflow) for s in node["slots"]]
    # Remove the source's internal number tag. The board supplies the correct
    # owner-facing number outside the component (Banner source tags were all B3).
    d.rectangle((0, overflow, 58 if group != "bottomnav" else 70, overflow+46), fill=image.getpixel((min(image.width-1,80),overflow)))
    if group == "topbar":
        state = "已登录" in label
        for s in slots:
            r = (s["x"],s["y"],s["w"],s["h"])
            if s["name"] == "Logo":
                put_text(d,r,"LOGO",size=22,center=True,clear=False)
            elif s["name"] == "文字条" and s["parent"] == "余额框":
                put_text(d,r,"¥ 8,888",size=16,clear=True)
            elif s["name"] == "币": put_text(d,r,"¥",size=16,center=True,clear=False)
            elif s["name"] == "充值+": put_text(d,r,"+",size=20,center=True,clear=False)
            elif s["name"] == "图标":
                group_icons = ["headset-fill", "globe"] if label.startswith("T3") else ["bell-fill", "headset-fill", "globe"]
                which = len([p for p in slots if p["name"] == "图标" and p["x"] < s["x"]])
                icon(image,group_icons[which],r)
            elif s["name"] == "文字条" and s["parent"] == "入口":
                which = len([p for p in slots if p["name"] == "文字条" and p["parent"] == "入口" and p["x"] < s["x"]])
                put_text(d,r,["客服","语言"][which],size=12,center=True,clear=True)
    elif group == "banner":
        imgs = [s for s in slots if s["name"].startswith("Banner图")]
        for i,s in enumerate(imgs):
            value = "Banner" + (f" {i+1}" if len(imgs)>1 else "")
            put_text(d,(s["x"],s["y"]+s["h"]*.35,s["w"],40),value,size=26,center=True,clear=False)
    elif group == "notice":
        for s in slots:
            r=(s["x"],s["y"],s["w"],s["h"])
            if s["name"] == "文字条" and s["parent"] != "域名标签":
                put_text(d,r,"平台公告：精彩活动持续更新",size=17,clear=True)
            elif s["name"] == "文字条": put_text(d,r,"官网入口",size=15,center=True,clear=True)
            elif s["name"] == "喇叭": icon(image,"bell-fill",r)
            elif s["name"] == "信封": icon(image,"receipt-fill",r)
    elif group == "midnav":
        version = label.split("-")[0]
        state = "已登录" in label
        options = {"M1":(["优惠","VIP","更多"],["存款","提现","更多"]),
                   "M2":(["优惠","VIP","分享赚钱","客服","","更多"],["利息宝","VIP","分享赚钱","存款","提现","更多"]),
                   "M3":(["优惠","VIP","分享赚钱","客服","更多"],["利息宝","VIP","分享赚钱","更多",""])}
        names = options[version][int(state)]
        icons = {"优惠":"gift-fill","VIP":"crown-fill","更多":"dots-nine-fill","存款":"wallet-fill",
                 "提现":"arrow-up","分享赚钱":"arrow-u-up-right","客服":"headset-fill",
                 "利息宝":"currency-cny-fill"}
        glyphs=[s for s in slots if s["name"] in ("图标","图标底")]
        captions=[s for s in slots if s["name"] == "文字条" and s["parent"] == "入口"]
        for i,(s,name) in enumerate(zip(glyphs,names)):
            if not name:
                continue
            icon(image,icons[name],(s["x"],s["y"],s["w"],s["h"]))
        for s,name in zip(captions,names):
            put_text(d,(s["x"],s["y"],s["w"],s["h"]),name,size=16,center=True,clear=True,limit=s["w"]+32)
        account = [s for s in slots if s["name"] == "文字条" and s["parent"] in ("列","账户文字","余额")]
        for i,s in enumerate(account):
            words = (["账户信息","¥ 8,888"] if state else ["登录后查看账户","登录 / 注册"])
            put_text(d,(s["x"],s["y"],s["w"],s["h"]),words[min(i,1)],size=18 if s["h"]>18 else 15,clear=True,limit=220)
    elif group == "gamemenu":
        pics=[s for s in slots if s["name"] in ("页签图","分类图","图标")]
        captions=[s for s in slots if s["name"] == "文字条"]
        labels = MENU[:len(pics)]
        for s,key in zip(pics,MENU_ICONS): icon(image,key,(s["x"],s["y"],s["w"],s["h"]))
        for s,name in zip(captions,labels):
            put_text(d,(s["x"],s["y"],s["w"],s["h"]),name,size=17,center=True,clear=True,limit=s["w"]+26)
        if label == "G3":
            lower=[s for s in captions if s["parent"] == "列"]
            for s,name in zip(lower,["真人","进入","客服","进入","彩票","进入"]):
                put_text(d,(s["x"],s["y"],s["w"],s["h"]),name,size=17 if s["h"]>14 else 12,center=False,clear=True)
    elif group == "bottomnav":
        names=["首页","优惠","存款","注册","我的"]
        keys=["house-fill","gift-fill","wallet-fill","user-plus-fill","user-circle-fill"]
        glyphs=[s for s in slots if s["name"] == "图标"]
        captions=[s for s in slots if s["name"] == "文字条"]
        for i,(s,key) in enumerate(zip(glyphs,keys)):
            if label=="BN1" and i==2:continue
            icon(image,key,(s["x"],s["y"],s["w"],s["h"]))
        if label=="BN1":icon(image,keys[2],(329,12,92,92))
        for s,name in zip(captions,names):put_text(d,(s["x"],s["y"],s["w"],s["h"]),name,size=17,center=True,clear=True)
    else:
        for s in slots:
            r=(s["x"],s["y"],s["w"],s["h"])
            if label=="S1":
                if s["name"]=="放大镜":icon(image,"magnifying-glass",r)
                elif s["name"]=="文字条":put_text(d,r,"搜索游戏或平台",size=18)
            elif label=="P1":
                if s["name"]=="文字条":put_text(d,r,"探索精彩活动" if s["h"]>20 else "查看最新优惠",size=24 if s["h"]>20 else 16)
            elif label.startswith("J"):
                if s["name"]=="奖杯":icon(image,"trophy-fill",r)
                elif s["name"]=="文字条":put_text(d,r,"彩金池" if s["h"]>18 else "幸运大奖",size=27 if s["h"]>30 else 18,center=s["w"]>=300)
                elif s["name"]=="数字":put_text(d,r,"8",size=30,center=True,clear=False)
            elif label=="R1":
                if s["name"]=="图标":icon(image,"trophy-fill",r)
                elif s["name"]=="文字条" and s["parent"]=="榜头":
                    put_text(d,r,"热门榜" if s["x"]<350 else "本周榜",size=20)
                elif s["name"]=="文字条":put_text(d,r,"示意数据" if s["h"]>=16 else "玩家示例",size=14)
                elif s["name"]=="名次":put_text(d,r,"1" if "1" in s["parent"] else "2" if "2" in s["parent"] else "3",size=18,center=True,clear=False)
            elif label.startswith("D"):
                if s["name"] in ("图标",):icon(image,"device-mobile",r)
                elif s["name"]=="文字条":
                    value="APP下载" if s["h"]>=28 else "随时畅玩，快速进入"
                    put_text(d,r,value,size=23 if s["h"]>=28 else 16,center=s["w"]>200)
                elif s["name"]=="大图":put_text(d,(s["x"],s["y"]+s["h"]*.45,s["w"],40),"APP 引导图",size=24,center=True,clear=False)
    OUT.mkdir(parents=True,exist_ok=True)
    path=OUT/(label+".png")
    image.save(path)
    return path


def board(group, labels, title, *, width=600):
    rows=[]
    for label in labels:
        im=Image.open(OUT/(label+".png")).convert("RGB")
        im=ImageOps.contain(im,(width,820),Image.Resampling.LANCZOS)
        rows.append((label,im))
    height=70+sum(im.height+56 for _,im in rows)
    result=Image.new("RGB",(width+40,height),"#16161A")
    d=ImageDraw.Draw(result)
    put_text(d,(20,18,width,30),title,size=26,clear=False)
    y=68
    for label,im in rows:
        put_text(d,(20,y,width,28),label,size=22,clear=False)
        y+=32
        result.paste(im,(20,y))
        y+=im.height+24
    result.save(ROOT/(group+"-options.png"))


def extras_board():
    labels=[("S1","搜索栏","magnifying-glass"),("P1","推广横幅","images-square-fill"),
            ("J1 / J2","彩金池","sparkle-fill"),("R1","排行榜","trophy-fill"),
            ("D1 / D2","APP 下载","download-simple"),("F1 / F2 / F3","页脚","rows-fill"),
            ("back-to-top","置顶按钮","back-to-top")]
    board=Image.new("RGBA",(750,24+70*len(labels)),"#1D1D20")
    d=ImageDraw.Draw(board)
    for i,(code,name,glyph) in enumerate(labels):
        y=16+i*70
        if glyph == "back-to-top":
            button=Image.open(ROOT / 'native/65827-16801.png').convert('RGBA')
            button.thumbnail((36,36),Image.Resampling.LANCZOS)
            board.alpha_composite(button,(20,y+5))
        else:
            icon(board,glyph,(20,y+5,36,36))
        put_text(d,(70,y,420,48),name,size=25,clear=False)
        d.rounded_rectangle((645,y+4,724,y+43),radius=18,fill="#393940")
        put_text(d,(653,y+4,62,39),"0/1",size=18,center=True,clear=False,fill=MUTED)
    board.convert("RGB").save(ROOT/"additional-modules.png")
    (ROOT/"additional-modules.json").write_text(json.dumps({
        "askAfter":"core-layout-and-auth-states", "ask":"还有其他需要添加的模块吗？",
        "layoutSelection":"on-owner-feedback", "layoutDefault":"confirmed-or-current-demo",
        "choices":[{"id":code,"label":name,"optional":True,"defaultSelected":False} for code,name,_ in labels],
        "sourceFileKey":"rXSM0ZWfi1HNssfYeEaeE4","pageNodeId":"65826:371840",
        "backToTopSource":"65827:16805","backToTopExportDefault":False},ensure_ascii=False,indent=2),encoding="utf-8")


def topbar_board():
    cache = ROOT.parent / "template-modules"
    result = Image.new("RGB", (1650, 600), BG)
    draw = ImageDraw.Draw(result)
    put_text(draw, (24, 16, 750, 46), "顶部栏", size=34, clear=False)
    for x, label in [(94, "未登录"), (874, "已登录")]:
        put_text(draw, (x, 68, 750, 36), label, size=24, clear=False)
    OUT.mkdir(exist_ok=True)
    for index, (node_id, label) in enumerate(zip(SOURCES["topbar"], LABELS["topbar"])):
        row, column = divmod(index, 2)
        x, y = 94 + column * 780, 118 + row * 116
        with Image.open(cache / (node_id.replace(":", "-") + ".png")) as image:
            image.save(OUT / (label + ".png"))
            result.paste(image.convert("RGB"), (x, y))
        if column == 0:
            put_text(draw, (20, y + 24, 66, 40), f"T{row + 1}", size=27, clear=False)
    for name in ["topbar-options.png", "topbar-auth-options.png"]:
        result.save(ROOT / name)


def build():
    data=json.loads((ROOT/"source-slots.json").read_text(encoding="utf-8-sig"))
    modules={m["id"]:m for m in data["modules"]}
    for group,ids in SOURCES.items():
        if group == "topbar":
            continue
        for node_id,label in zip(ids,LABELS[group]):
            if group in ("midnav", "gamemenu"):
                cached = ROOT.parent / "template-modules" / (node_id.replace(":", "-") + ".png")
                OUT.mkdir(exist_ok=True)
                with Image.open(cached) as image:
                    image.save(OUT / (label + ".png"))
                continue
            if node_id in modules:
                node=modules[node_id]
            else:
                # Bottom nav slots are small and fixed in the source component.
                positions=[63.8,207.4,351,494.6,638.2]
                node={"id":node_id,"width":750,"height":124,"slots":[]}
                for x in positions:
                    node["slots"].extend([{"name":"图标","x":x,"y":30,"w":48,"h":48},
                                          {"name":"文字条","x":x-4,"y":86,"w":56,"h":14}])
            annotate(group,label,node)
    for group,names,title in [
        ("banner",LABELS["banner"],"Banner · B1–B4"),
        ("notice",LABELS["notice"],"公告栏 · N1–N4"),
        ("midnav",LABELS["midnav"][::2],"中部导航 · M1–M3"),
        ("gamemenu",LABELS["gamemenu"],"游戏菜单 · G1–G4"),
        ("bottomnav",LABELS["bottomnav"],"底部导航 · BN1–BN2"),
        ("extra",LABELS["extra"],"可选补充模块")]:
        board(group,names,title)
    topbar_board()
    board("midnav-auth",LABELS["midnav"],"中部导航 · 未登录与已登录")
    extras_board()
    (ROOT/"index.json").write_text(json.dumps({
        "sourceFileKey":"rXSM0ZWfi1HNssfYeEaeE4","sourceNodeId":"65826:371840",
        "coreOrder":["customizationLevel","banner","cards","sidebar-if-needed"],
        "layoutChoicesOnOwnerFeedback":["topbar","notice","midnav","gamemenu","bottomnav"],
        "authStage":["topbar","midnav","bottomnav","sidebar-if-needed"],
        "additionalModules":["search","promo","jackpot","rank","app-download","footer"],
        "additionalLayoutChoicesOnOwnerFeedback":["search","promo","jackpot","rank","app-download","footer"],
        "additionalLayoutDefault":"confirmed-or-current-demo",
        "colorAndStyleAfterAdditionalModules":True,"groups":{**LABELS,"topbar":["T1","T2","T3","T4"]},
        "note":"The 33 source exports retain Figma dimensions. Annotated icons and copy are semantic suggestions; owner choices prevail."},ensure_ascii=False,indent=2),encoding="utf-8")
    print("Built annotated core and optional layout choices")


if __name__ == "__main__":
    build()
