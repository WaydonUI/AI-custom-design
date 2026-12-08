"""Resolve the same page-backed icon inventory for production, review and packaging."""
import json
from pathlib import Path

MESSAGE_ICONS = ("message-read", "message-unread", "announcement", "notification")
ICON_DIRS = {"message": "消息图标", "mid": "中部导航", "bottom": "底部导航", "game": "游戏类型", "sidebar": "侧边栏"}
ICON_SIZES = {"message": (80, 70), "mid": (80, 70), "bottom": (70, 70), "game": (100, 76), "sidebar": (80, 70)}


def required_icons():
    ids = {
        "热门":"popular", "棋牌":"table-games", "捕鱼":"fishing", "真人":"live-casino", "电子":"slots",
        "体育":"sports", "电竞":"esports", "斗鸡":"rooster", "彩票":"lottery", "试玩":"trial",
        "区块链":"blockchain", "最近":"recent", "收藏":"favorites", "消息已读":"message-read",
        "消息未读":"message-unread", "公告":"announcement", "通知":"notification", "稽核":"audit",
        "投注记录":"bet-history", "安全中心":"security", "利息宝":"savings", "VIP":"vip", "客服":"support",
        "任务":"tasks", "返水":"rebate", "存款":"deposit", "提现":"withdraw", "APP下载":"app-download",
        "信用借款":"credit-loan", "分享赚钱":"share", "客服代充":"assisted-deposit", "立即分享":"share-now",
        "待领取":"pending-rewards", "领取记录":"claim-history", "账户明细":"account-details",
        "提现管理":"withdrawal-management", "有奖反馈":"reward-feedback", "找回余额":"balance-recovery",
        "优惠":"promos", "个人资料":"personal-info", "个人报表":"personal-report", "语言":"language",
        "更多":"more", "搜索":"search", "公积金":"provident-fund", "自我禁止":"self-exclusion",
        "找到我们":"find-us", "赛事资讯":"sports-news", "我的记录":"my-records", "首页":"home",
        "我的":"profile", "注册":"signup", "登录":"login"
    }
    catalog = json.loads(Path(__file__).with_name("demo-gateway-layout.json").read_text(encoding="utf-8-sig"))["specification"]["iconSets"]
    groups = {"gameType":"game", "midNav.message":"message", "midNav.feature":"mid", "bottomNav":"bottom"}
    items = {group:[] for group in ICON_SIZES}
    for spec in catalog:
        group = groups[spec["id"]]
        if (spec["width"],spec["height"]) != ICON_SIZES[group] or spec["count"] != len(spec["names"]):
            raise ValueError("规范中的数量或尺寸与图标定义不一致")
        items[group].extend(ids[name] for name in spec["names"])
    return items, {key:name for name,key in ids.items()}


def resolve_scope(cfg, override=None):
    scope = override or cfg.get("iconScope", "visible")
    if scope not in ("visible", "spec"):
        raise ValueError("iconScope 应为 visible 或 spec")
    # Older manifests wrote spec automatically even for a plain request to make icons.
    if scope == "spec" and not override and not cfg.get("specScopeRequest") and cfg.get("iconScopeSource") != "explicit-scope":
        return "visible"
    return scope


def page_ids(spec):
    by_auth = spec.get("idsByAuth")
    if by_auth is None:
        return list(dict.fromkeys(spec.get("ids", [])))
    return list(dict.fromkeys(name for state in ("loggedOut", "loggedIn")
                              for name in by_auth.get(state, [])))


def has_color_game_design(cfg):
    return cfg.get("gameIconStyle") == "color"


def icon_groups(cfg, scope):
    catalog, _ = required_icons()
    sources = cfg.get("icons", {})
    unknown = sources.keys() - ICON_DIRS.keys()
    if unknown:
        raise ValueError("未知图标模块：" + ", ".join(sorted(unknown)))
    excluded = set(cfg.get("excludedModules", cfg.get("iconScopeOverride", {}).get("excludedModules", [])))
    if "mid-features" in excluded:
        excluded.add("mid")
    groups = {}
    for group in ICON_DIRS:
        source = sources.get(group, {})
        ids = page_ids(source)
        if group == "message":
            ids = list(MESSAGE_ICONS)
        elif group in excluded:
            continue
        elif group == "sidebar":
            if scope == "spec":
                ids = list(dict.fromkeys(ids + cfg.get("sidebarIconIds", [])))
            elif cfg.get("sidebar", {}).get("enabled") is False:
                continue
            if cfg.get("sidebar", {}).get("enabled") and not ids:
                raise ValueError("侧栏已启用，请补录两态侧栏实际入口")
        elif group == "game" and not has_color_game_design(cfg):
            continue
        elif scope == "spec":
            ids = list(dict.fromkeys(catalog[group] + ids))
        if group == "mid":
            ids = [name for name in ids if name not in MESSAGE_ICONS]
            if scope == "visible":
                if cfg.get("midnav", True) in (None, False):
                    continue
                if not cfg.get("hasMoreMenu", "more" in ids):
                    ids = [name for name in ids if name != "more"]
        if ids:
            groups[group] = dict(source, ids=ids)
    return groups


def states(group):
    return ("idle", "active") if group == "bottom" else ("default",)


def planned_keys(groups):
    return {f"{group}:{name}:{state}" for group, spec in groups.items()
            for name in spec["ids"] for state in states(group)}


def canonical_key(key):
    if ":" not in key:
        group, _, rest = key.partition("-")
        name, separator, state = rest.rpartition("-")
        if group in ICON_DIRS and separator and state in ("idle", "active", "default", "vector"):
            key = f"{group}:{name}:{state}"
    parts = key.split(":")
    if len(parts) == 3 and parts[0] == "mid" and parts[1] in MESSAGE_ICONS:
        return "message:" + ":".join(parts[1:])
    return key


def bottom_style(cfg):
    if cfg.get("bottomIconSpecSource") == "owner" and cfg.get("bottomIconSpec") == "solid":
        return "solid"
    return cfg.get("iconVisualStyle", {}).get("bottom", cfg.get("bottomIconStyle", ""))


def color_only(cfg):
    return cfg.get("stateVariation", {}).get("bottom",
        "color-only" if bottom_style(cfg) in ("linear", "line-only") else "as-page") == "color-only"


def bottom_style_prompt(cfg):
    parts = ["底栏选中与未选中分别取自页面同组图标，登录态只决定有哪些入口。"]
    if bottom_style(cfg) in ("linear", "line-only"):
        parts.append("使用首页同款线性描边，匹配线宽、端点、圆角及内部透明镂空。")
    if color_only(cfg):
        parts.append("两态共用同一轮廓和透明遮罩，仅改变状态颜色。")
    else:
        parts.append("状态处理沿用定稿中实测的变化。")
    return "".join(parts)
