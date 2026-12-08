"""Derive compact 750x1334 sidebar wireframes from the four supplied Figma layouts."""
from pathlib import Path
import json
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets/sidebar-styles"
W, H = 750, 1334
HEADER_H = 90


def font(size, bold=False):
    candidates = [
        Path("C:/Windows/Fonts") / ("msyhbd.ttc" if bold else "msyh.ttc"),
        Path("/System/Library/Fonts/PingFang.ttc"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    ]
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size)
    raise RuntimeError("Rebuilding these Chinese wireframes requires a local CJK font")


def text(d, xy, value, size=24, color="#DDDEE3", bold=False):
    d.text(xy, value, font=font(size, bold), fill=color)


def centered(d, box, value, size=24, color="#DDDEE3"):
    f = font(size)
    b = d.textbbox((0, 0), value, font=f)
    d.text(((box[0] + box[2] - b[2] + b[0]) / 2, (box[1] + box[3] - b[3] + b[1]) / 2 - b[1]), value, font=f, fill=color)


def row(d, x, y, width, label, height=62, filled=True, light=False, arrow=False, fill_color=None):
    fill, ink = ("#F0F0F2", "#343439") if light else ("#38383E", "#DDDDE3")
    fill = fill_color or fill
    if filled:
        d.rounded_rectangle((x, y, x + width, y + height), radius=12, fill=fill)
    d.rounded_rectangle((x + 16, y + (height - 28) // 2, x + 44, y + (height + 28) // 2), radius=5, fill="#B9BAC2" if light else "#777881")
    text(d, (x + 58, y + (height - 34) // 2), label, 24, ink)
    if arrow:
        cx, cy = x + width - 27, y + height // 2
        d.line((cx - 7, cy - 3, cx, cy + 4, cx + 7, cy - 3), fill=ink, width=3)


def grid(d, x, y, width, cols, labels, cell_height=104, gap=10, light=False):
    cell_width = (width - gap * (cols - 1)) / cols
    ink = "#33343A" if light else "#DBDCE2"
    fill = "#F0F0F2" if light else "#393940"
    for i, label in enumerate(labels):
        left = int(x + i % cols * (cell_width + gap))
        top = y + i // cols * (cell_height + gap)
        d.rounded_rectangle((left, top, left + int(cell_width), top + cell_height), radius=10, fill=fill)
        icon = min(40, int(cell_width) - 18)
        cx = left + int(cell_width) // 2
        d.rounded_rectangle((cx - icon // 2, top + 14, cx + icon // 2, top + 14 + icon), radius=8, fill="#A6A7B0" if light else "#787984")
        centered(d, (left, top + 58, left + int(cell_width), top + cell_height - 2), label, 21, ink)


def backdrop(state, panel_width):
    source = ROOT / f"assets/auth-templates/B2-3/{state}-prototype.png"
    im = Image.open(source).convert("RGB")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 90), fill="#2A2A2F")
    for yy in (30, 43, 56):
        d.rounded_rectangle((22, yy, 50, yy + 4), radius=2, fill="#D0D1D8")
    centered(d, (74, 20, 322, 70), "LOGO", 28)
    labels = ["登录", "注册"] if state == "loggedOut" else ["消息", "我的", "客服"]
    start = 750 - 24 - len(labels) * 94
    for i, label in enumerate(labels):
        x = start + 94 * i
        d.rounded_rectangle((x, 23, x + 82, 67), radius=14, fill="#42424A")
        centered(d, (x, 23, x + 82, 67), label, 21)
    header = im.crop((0, 0, W, HEADER_H))
    im = Image.blend(im, Image.new("RGB", im.size, "#08080B"), .63)
    im.paste(header, (0, 0))
    return im


def below_header(panel, state, width):
    im = backdrop(state, width)
    im.paste(panel.crop((0, 0, width, H - HEADER_H)), (0, HEADER_H))
    return im


def s1(state):
    im = backdrop(state, 300)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 299, H - 1), fill="#25252B")
    row(d, 15, 20, 270, "语言", 64, arrow=True)
    row(d, 15, 98, 270, "搜索游戏", 54)
    grid(d, 15, 166, 270, 2, ["热门", "棋牌", "捕鱼", "真人", "电子", "体育"], 88)
    centered(d, (15, 466, 285, 494), "更多分类 ···", 20, "#AEAFBA")
    row(d, 15, 506, 270, "CNY", 56, arrow=True)
    row(d, 15, 574, 270, "发现", 54)
    row(d, 15, 638, 270, "分享赚钱", 54)
    text(d, (15, 710), "优惠中心", 23)
    grid(d, 15, 752, 270, 2, ["活动", "任务", "VIP", "利息宝"], 86)
    row(d, 15, 946, 270, "APP / 客服", 54, filled=False)
    if state == "loggedOut":
        row(d, 15, 1012, 270, "快捷登录", 56)
        row(d, 15, 1078, 270, "官方频道", 50)
    else:
        row(d, 15, 1012, 270, "官方频道", 56)
    text(d, (15, 1150), "平台标准时间", 22)
    text(d, (15, 1188), "UTC+8", 22, "#AEAFBA")
    return below_header(im, state, 300)


def s2(state):
    im = backdrop(state, 430)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 429, H - 1), fill="#252529")
    d.ellipse((175, 32, 255, 112), fill="#A4A4AD")
    if state == "loggedOut":
        centered(d, (20, 127, 410, 168), "欢迎来到游戏平台", 25)
        for x, label in [(86, "登录"), (231, "注册")]:
            d.rounded_rectangle((x, 180, x + 113, 228), radius=10, fill="#55555D")
            centered(d, (x, 180, x + 113, 228), label, 24)
    else:
        centered(d, (20, 125, 410, 165), "用户昵称 · VIP", 25)
        centered(d, (20, 169, 410, 207), "ID：用户编号", 23, "#B4B4BF")
    for y, label in [(254, "发现"), (336, "投注记录"), (418, "分享赚钱")]:
        row(d, 20, y, 390, label, 66)
    d.rounded_rectangle((20, 510, 410, 1002), radius=12, fill="#323238")
    centered(d, (20, 522, 410, 564), "优惠中心", 27)
    grid(d, 40, 580, 350, 2, ["活动", "任务", "VIP", "利息宝", "待领取", "折扣券"], 116, 14)
    for y, label in [(1020, "APP下载"), (1080, "联系客服"), (1140, "常见问题")]:
        row(d, 20, y, 390, label, 48, filled=False)
    text(d, (20, 1204), "平台标准时间 · UTC+8", 22, "#B4B4BF")
    return below_header(im, state, 430)


def s3(state):
    im = backdrop(state, 535)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 534, H - 1), fill="#25252B")
    row(d, 20, 20, 495, "搜索", 72)
    sections = [(122, "游戏类型", ["热门", "棋牌", "捕鱼", "电子", "真人", "体育", "彩票", "区块链"]),
                (517, "支持中心", ["有奖反馈", "常见问题", "联系客服"]),
                (761, "优惠中心", ["优惠", "返水", "待领取", "VIP"]),
                (1005, "官方频道", ["TG", "Facebook", "LINE"])]
    for y, heading, labels in sections:
        text(d, (20, y), heading, 27, "#DDDEE3")
        d.line((20, y + 48, 515, y + 48), fill="#4C4C56", width=2)
        grid(d, 20, y + 70, 495, 4, labels, 130, 21)
    return below_header(im, state, 535)


def s4(state):
    im = backdrop(state, 750)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 749, H - 1), fill="#1A1A1E")
    for yy in (32, 46, 60):
        d.rounded_rectangle((25, yy, 55, yy + 4), radius=2, fill="#C0C1C8")
    centered(d, (85, 23, 340, 78), "LOGO", 29)
    labels = ["登录", "注册"] if state == "loggedOut" else ["消息", "我的"]
    for x, label in zip([492, 610], labels):
        d.rounded_rectangle((x, 27, x + 105, 73), radius=10, fill="#424348")
        centered(d, (x, 27, x + 105, 73), label, 23)
    groups = [("娱乐城", ["WG原创", "热门", "电子", "棋牌", "真人"], 56),
              ("体育", ["足球", "网球", "篮球"], 60),
              ("支持中心", ["客服", "常见问题", "关于我们"], 60)]
    y = 120  # 100px top bar + 20px block gap.
    for heading, entries, pitch in groups:
        panel_h = 74 + len(entries) * pitch
        d.rounded_rectangle((30, y, 720, y + panel_h), radius=16, fill="#28282E")
        row(d, 30, y, 690, heading, 68, arrow=True, fill_color="#4B4B54")
        for i, label in enumerate(entries):
            row(d, 45, y + 74 + i * pitch, 660, label, pitch - 4, filled=False)
        y += panel_h + 20
    row(d, 30, y, 690, "语言", 64, arrow=True)
    y += 64 + 20
    row(d, 30, y, 690, "CNY", 64, arrow=True)
    d.rectangle((0, 1210, 750, 1334), fill="#35363B")
    for i, label in enumerate(["侧边栏", "首页", "最近", "收藏", "试玩"]):
        cx = 75 + i * 150
        d.rounded_rectangle((cx - 22, 1230, cx + 22, 1274), radius=6, fill="#8B8C96")
        centered(d, (i * 150, 1284, (i + 1) * 150, 1320), label, 24)
    return im


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    shapes = [("S1", 300, "left-drawer", s1), ("S2", 430, "left-drawer", s2), ("S3", 535, "left-drawer", s3), ("S4", 750, "full-screen-menu", s4)]
    index = {"canvas": [750, 1334], "detail": "major-layout-only", "theme": "dark", "excludedModules": ["jackpot"], "sourceIndex": "source/index.json", "styles": []}
    for sid, width, placement, painter in shapes:
        states = {}
        for state in ("loggedOut", "loggedIn"):
            name = f"{sid}-{state}.png"
            painter(state).save(OUT / name)
            states[state] = name
        entry = {"id": sid, "width": width, "placement": placement, "prototypes": states, "sourceAuthVariants": sid in ("S1", "S2"), "simplified": True}
        if sid == "S4":
            entry["hierarchyFills"] = {"ground": "#1A1A1E", "primaryMenu": "#4B4B54", "secondaryMenu": "#28282E"}
            entry["blockGap"] = 20
            entry["blocks"] = [{"label": label, "rect": rect} for label, rect in [
                ("顶部栏", [0, 0, 750, 100]), ("娱乐城", [30, 120, 690, 354]),
                ("体育", [30, 494, 690, 254]), ("支持中心", [30, 768, 690, 254]),
                ("语言", [30, 1042, 690, 64]), ("币种", [30, 1126, 690, 64]),
                ("底部导航", [0, 1210, 750, 124])]]
        else:
            entry.update(top=HEADER_H, height=H - HEADER_H, closeButton=False)
        if sid == "S3":
            entry["sections"] = [
                {"label": "游戏类型", "entries": ["热门", "棋牌", "捕鱼", "电子", "真人", "体育", "彩票", "区块链"]},
                {"label": "支持中心", "entries": ["有奖反馈", "常见问题", "联系客服"]},
                {"label": "优惠中心", "entries": ["优惠", "返水", "待领取", "VIP"]},
                {"label": "官方频道", "entries": ["TG", "Facebook", "LINE"]}]
        index["styles"].append(entry)
    for state in ("loggedOut", "loggedIn"):
        board = Image.new("RGB", (1680, 812), "#18181C")
        d = ImageDraw.Draw(board)
        for i, (sid, *_) in enumerate(shapes):
            x = 20 + i * 420
            text(d, (x, 14), sid, 28, "#DDDEE3", True)
            board.paste(Image.open(OUT / f"{sid}-{state}.png").resize((400, 711), Image.Resampling.LANCZOS), (x, 63))
        board.save(OUT / f"options-{state}.png")
    detail = Image.new("RGB", (1560, 1420), "#18181C")
    d = ImageDraw.Draw(detail)
    for x, state, label in [(20, "loggedOut", "未登录"), (790, "loggedIn", "已登录")]:
        text(d, (x, 12), label, 28, "#DDDEE3")
        detail.paste(Image.open(OUT / f"S3-{state}.png"), (x, 63))
    detail.save(OUT / "S3-two-states.png")
    (OUT / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Built 8 source-derived sidebar prototypes at 750x1334, plus two comparison boards")


if __name__ == "__main__":
    build()
