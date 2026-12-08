"""抽卡统计卡 / 欧非榜 / 角色数据卡的图片渲染（复用图鉴的 Jinja2 + chromium 引擎）。

视觉上按「官网立绘 + 鸣潮抽卡卡的排版」来：顶部场景立绘做横幅，下面是数据胶囊、
卡池统计、五星抽数墙和最近十连；角色卡则用官网圆形头像／徽记 + BWIKI 立绘。
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ..lanyuan_render import official
from ..lanyuan_render.engine import render_page
from ..lanyuan_render.pages import _ctx
from ..lanyuan_wiki.data import GAME
from ..lanyuan_wiki.models import HeroDict
from .analysis import stats_of

# 游戏星级 -> 稀有度底图编号（resources/common/rarity/rarity-N.png）
_RARITY_CLASS = {1: 0, 2: 1, 3: 2, 4: 3, 5: 4}
_STAR_TEXT = {1: "★", 2: "★★", 3: "★★★", 4: "★★★★", 5: "★★★★★"}
# 卡片里值得展示的属性（顺序即展示顺序，0 值/缺失自动跳过）
_ATTR_ORDER = (
    "超限强度",
    "破韧值",
    "弱点值上限",
    "Break韧性",
    "移动速度",
    "每秒能量回复",
    "能量自动回复值（后台）",
    "击飞等级",
    "重量",
    "威胁值",
)


def _fmt_num(value: int) -> str:
    if value >= 100_000_000:
        return f"{value / 100_000_000:.2f}亿"
    if value >= 10_000:
        text = f"{value / 10_000:.1f}万"
        return text.replace(".0万", "万")
    return f"{value:,}"


def _element_of(hero_id: str) -> dict[str, str]:
    hero = GAME.heros.get(hero_id) or {}
    zh = str(hero.get("element") or "").split("、")[0]
    return {"name": zh, "icon": official.element_icon(zh)} if zh else {"name": "", "icon": ""}


def _item_cell(item: dict[str, Any]) -> dict[str, Any]:
    """抽卡掉落的一格：角色给立绘/半身像，灵子给图标。"""
    name = str(item.get("itemName") or f"#{item.get('itemId')}")
    stars = int(item.get("stars") or 0)
    hero_id = str(GAME.hero_ids.get(name) or "")
    spirit_id = str(GAME.spirit_ids.get(name) or "")
    cell: dict[str, Any] = {
        "name": name,
        "kind": str(item.get("itemTypeName") or ""),
        "stars": stars,
        "starsText": _STAR_TEXT.get(stars, f"{stars}星"),
        "rarityClass": _RARITY_CLASS.get(stars, 2),
        "count": int(item.get("count") or 1),
        "isNew": bool(item.get("firstGet")),
        "art": "",
        "bust": "",
        "icon": "",
        "element": {"name": "", "icon": ""},
        "initial": name[:1],
    }
    if hero_id:
        hero = GAME.heros.get(hero_id) or {}
        cell["art"] = official.hero_art(hero_id)
        cell["bust"] = official.hero_bust(hero_id)
        cell["element"] = _element_of(hero_id)
        cell["profession"] = str(hero.get("profession") or "")
        cell["professionIcon"] = official.profession_icon(cell["profession"])
    elif spirit_id:
        spirit = GAME.spirits.get(spirit_id) or {}
        cell["icon"] = str(spirit.get("image2") or spirit.get("image") or "")
        cell["kind"] = "灵子"
    return cell


def _all_records(payload: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for t in (payload.get("gacha") or {}).get("types", []) or []:
        for rec in t.get("records", []) or []:
            out.append(rec)
    out.sort(key=lambda r: int(r.get("gachaTime") or 0), reverse=True)
    return out


def _gold_wall(payload: dict[str, Any], limit: int = 12) -> list[dict[str, Any]]:
    """按池子正序数抽数，得到每个金「第几抽出」，再倒序取最近的。"""
    found: list[dict[str, Any]] = []
    for t in (payload.get("gacha") or {}).get("types", []) or []:
        records = sorted(t.get("records", []) or [], key=lambda r: int(r.get("gachaTime") or 0))
        counter = 0
        for rec in records:
            for item in rec.get("items", []) or []:
                counter += 1
                if int(item.get("stars") or 0) < 5:
                    continue
                cell = _item_cell(item)
                cell.update(
                    {
                        "pity": counter,
                        "ts": int(rec.get("gachaTime") or 0),
                        "time": str(rec.get("timeText") or "")[5:16],
                        "pool": rec.get("poolName") or f"池#{rec.get('poolId')}",
                        "hot": "hot" if counter >= 70 else ("warm" if counter >= 50 else "cool"),
                    }
                )
                found.append(cell)
                counter = 0
    found.sort(key=lambda c: int(c.get("ts") or 0), reverse=True)
    return found[:limit]


def _player_ctx(payload: dict[str, Any]) -> dict[str, Any]:
    player = payload.get("player") or {}
    return {
        "name": player.get("name") or "未知旅行者",
        "uid": player.get("uid") or (payload.get("gacha") or {}).get("uid") or "?",
        "level": player.get("level") or 0,
        "zone": player.get("zoneId") or "?",
    }


def _banner(payload: dict[str, Any], prefer: str = "") -> dict[str, Any]:
    """给卡片挑一张官网场景立绘：优先这次抽到的金，其次已拥有的角色。"""
    roster = (payload.get("roster") or {}).get("heroes") or []
    owned = sorted(roster, key=lambda h: int(h.get("stars") or 0), reverse=True)
    names: list[str] = []
    if prefer:
        names.append(prefer)
    names.extend(str(c.get("name") or "") for c in _gold_wall(payload, 6))
    names.extend(str(h.get("name") or "") for h in owned)
    for name in names:
        art = official.role(name)
        if art["splash"]:
            return art
    pool = official.splash_pool()
    if not pool:
        return {"name": "", "splash": official.ui("kv"), "emblem": "", "avatar": "", "elements": [], "position": ""}
    uid = str(_player_ctx(payload)["uid"] or "")
    index = int(hashlib.sha1(uid.encode("utf-8")).hexdigest()[:8], 16) % len(pool)
    return pool[index]


def _cache_key(prefix: str, payload: dict[str, Any]) -> str:
    """缓存文件名只用 ASCII：中文前缀（卡池名/角色名）会被引擎的清洗规则抹成下划线，
    同长度不同名的两次请求就会撞到同一张图，所以把前缀也算进哈希里。"""
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha1((prefix + "\x00" + raw).encode("utf-8")).hexdigest()[:16]
    tag = hashlib.sha1(prefix.encode("utf-8")).hexdigest()[:6]
    parts = prefix.split("/")
    name = "-".join(part for part in parts[:2] if part and part.isascii()) or "gacha"
    return f"{name}/{tag}-{digest}"


async def gacha_card(
    payload: dict[str, Any],
    subtitle: str = "抽卡统计",
    badge: str = "官方 Gate 数据",
    record_limit: int = 5,
) -> bytes:
    stats = stats_of(payload)
    player = _player_ctx(payload)

    pools = []
    for p in stats["pools"]:
        rate = (p["ssr"] / p["pulls"] * 100) if p["pulls"] else 0
        pools.append(
            {
                "name": p["poolName"],
                "pulls": p["pulls"],
                "ssr": p["ssr"],
                "sr": p["sr"],
                "ssrCost": p["ssrCost"],
                "rate": f"{rate:.1f}",
                "rateWidth": min(100, max(2, round(rate))),
            }
        )

    golds = _gold_wall(payload)

    records: list[dict[str, Any]] = []
    for rec in _all_records(payload)[: max(1, record_limit)]:
        drops = [_item_cell(it) for it in (rec.get("items") or [])]
        records.append(
            {
                "time": str(rec.get("timeText") or "")[5:16],
                "pool": rec.get("poolName") or f"池#{rec.get('poolId')}",
                "count": int(rec.get("itemCount") or len(drops)),
                "drops": drops,
                "hasGold": any(d["stars"] >= 5 for d in drops),
            }
        )

    context = _ctx(
        page="gacha",
        banner=_banner(payload),
        player=player,
        subtitle=subtitle,
        badge=badge,
        stats=stats,
        pools=pools,
        golds=golds,
        records=records,
        updated=str(payload.get("updatedAt") or payload.get("collectedAt") or "")[:16],
    )
    blob = await render_page(
        "gacha/card.html",
        context,
        cache_key=_cache_key(f"gacha/card/v2/{player['uid']}/{subtitle}/{record_limit}", payload),
    )
    return blob


async def rank_card(
    rows: list[dict[str, Any]],
    scope: str = "本群",
    subtitle: str = "平均出金越少越欧",
) -> bytes:
    context = _ctx(
        page="gacha",
        banner=_banner({}),
        rows=rows,
        scope=scope,
        subtitle=subtitle,
        updated="",
    )
    return await render_page("gacha/rank.html", context, cache_key=_cache_key("gacha/rank/v2", {"rows": rows}))


def _hero_cell(hero: dict[str, Any]) -> dict[str, Any]:
    name = str(hero.get("name") or "?")
    stars = int(hero.get("stars") or 0)
    hero_id = str(GAME.hero_ids.get(name) or "") or str(hero.get("confId") or "")
    wiki = GAME.heros.get(hero_id) or {}
    elements = []
    for elem in (wiki.get("elements") or [])[:2]:
        elements.append(
            {"name": str(elem.get("name") or ""), "icon": official.element_icon(str(elem.get("name") or ""))}
        )
    profession = str(wiki.get("profession") or "")
    return {
        "name": name,
        "initial": name[:1],
        "stars": stars,
        "starsText": _STAR_TEXT.get(stars, f"{stars}星"),
        "rarityClass": _RARITY_CLASS.get(stars, 2),
        "art": official.hero_art(hero_id),
        "bust": official.hero_bust(hero_id),
        "elements": elements,
        "profession": profession,
        "professionIcon": official.profession_icon(profession),
        "group": str(wiki.get("group") or ""),
        "weapon": str(wiki.get("weapon") or ""),
        "race": str(wiki.get("race") or ""),
        "attrs": _hero_attrs(hero, wiki),
        "attrTotal": len(hero.get("attrs") or []),
    }


def _hero_attrs(hero: dict[str, Any], wiki: dict[str, Any]) -> list[dict[str, str]]:
    raw = {str(a.get("name") or ""): int(a.get("value") or 0) for a in (hero.get("attrs") or [])}
    out = [{"name": name, "value": _fmt_num(raw[name])} for name in _ATTR_ORDER if raw.get(name, 0) > 0][:8]
    if len(out) < 4:
        # 兜底：按数值大小取前几个还能看懂的属性
        extra = sorted(
            (
                (k, v)
                for k, v in raw.items()
                if v > 0 and k not in _ATTR_ORDER and not k.startswith("属性") and "弱点" not in k
            ),
            key=lambda kv: -kv[1],
        )
        for name, value in extra[: 4 - len(out)]:
            out.append({"name": name, "value": _fmt_num(value)})
    return out


async def roster_card(payload: dict[str, Any], name: str = "") -> bytes:
    """角色数据卡：不带名字=按星级分组的角色墙，带名字=单角色详情。"""
    roster = payload.get("roster") or {}
    heroes = roster.get("heroes") or []
    player = _player_ctx(payload)

    hero_ctx: dict[str, Any] | None = None
    groups: list[dict[str, Any]] = []
    counts = {
        "heroes": len(heroes),
        "star5": sum(1 for h in heroes if int(h.get("stars") or 0) >= 5),
        "star4": sum(1 for h in heroes if int(h.get("stars") or 0) == 4),
        "pets": int(roster.get("pets") or 0),
        "handbook": int(roster.get("petHandbook") or 0),
    }

    if name:
        matched = [h for h in heroes if name in str(h.get("name") or "")]
        if matched:
            hero_ctx = _hero_cell(matched[0])
            hero_ctx["official"] = official.role(hero_ctx["name"])

    if not hero_ctx:
        buckets: dict[int, list[dict[str, Any]]] = {}
        for hero in heroes:
            buckets.setdefault(int(hero.get("stars") or 0), []).append(_hero_cell(hero))
        for stars in sorted(buckets, reverse=True):
            groups.append(
                {
                    "title": f"{_STAR_TEXT.get(stars, str(stars) + '星')} · {len(buckets[stars])} 名",
                    "stars": stars,
                    "heroes": sorted(buckets[stars], key=lambda c: c["name"]),
                }
            )

    pools = [
        {
            "name": p.get("poolName") or f"池#{p.get('poolId')}",
            "drawCount": int(p.get("drawCount") or 0),
            "upCount": int(p.get("upHeroCount") or 0),
            "pity": next((int(x.get("count") or 0) for x in (p.get("pity") or []) if int(x.get("count") or 0) > 0), 0),
        }
        for p in (roster.get("pools") or [])
        if int(p.get("drawCount") or 0) > 0
    ]

    banner = _banner(payload, prefer=hero_ctx["name"] if hero_ctx else "")
    context = _ctx(
        page="gacha",
        banner=banner,
        player=player,
        subtitle="角色详情" if hero_ctx else "角色数据",
        badge=(hero_ctx["name"] if hero_ctx else f"已拥有 {len(heroes)} 名"),
        hero=hero_ctx,
        groups=groups,
        counts=counts,
        pools=pools,
        updated=str(payload.get("updatedAt") or payload.get("collectedAt") or "")[:16],
    )
    key = _cache_key(f"gacha/roster/v2/{player['uid']}/{name or 'all'}", payload)
    return await render_page("gacha/roster.html", context, cache_key=key)


# ── 角色面板（参考星临档案排版：角色卡 + 灵子共鸣与星轨装备）──
# 客户端属性 id（global-metadata 属性表）：扁平值 /1000 取整，比率值 /100 得百分比。
_PANEL_STATS: tuple[tuple[str, int, bool], ...] = (
    ("生命", 5, False),
    ("攻击", 1, False),
    ("防御", 3, False),
    ("伤害增幅", 21, True),
    ("暴击率", 7, True),
    ("暴击伤害", 8, True),
    ("超限强度", 229, False),
    ("破韧值", 230, False),
    ("能量回复", 226, True),
    ("治疗加成", 23, True),
)
_SKILL_SLOTS = ("普攻", "星鸣", "星决", "星痕", "星期")
_EQUIP_SLOTS: tuple[tuple[int, str], ...] = ((1, "武器"), (2, "上装"), (3, "下装"), (4, "耳环"), (5, "戒指"))


def _panel_stat(value: int, ratio: bool) -> str:
    if ratio:
        return f"{value / 100:.1f}%"
    return f"{round(value / 1000):,}"


def _panel_skills(hero: dict[str, Any], wiki: HeroDict | dict[Any, Any]) -> list[dict[str, Any]]:
    levels = hero.get("skillLevels") or []
    out: list[dict[str, Any]] = []
    for i, skill in enumerate((wiki.get("skills") or [])[:5]):
        lv = int(levels[i]) if i < len(levels) else int(skill.get("level") or 1)
        out.append(
            {
                "label": _SKILL_SLOTS[i] if i < len(_SKILL_SLOTS) else str(skill.get("name") or ""),
                "icon": str(skill.get("icon") or ""),
                "level": lv,
                "width": min(100, max(6, round(lv / 12 * 100))),
            }
        )
    return out


def _panel_spirit(hero: dict[str, Any], wiki_hero: HeroDict | dict[Any, Any]) -> dict[str, Any] | None:
    raw = hero.get("spirit") or {}
    sid = str(raw.get("id") or "")
    spirit = GAME.spirits.get(sid) if sid else None
    owned = bool(spirit)
    if spirit is None:
        # 没采到佩戴灵子时，退回该角色的专属灵子（relatedHero 存的是角色名）
        name = str(wiki_hero.get("name") or "")
        spirit = next((s for s in GAME.spirits.values() if s.get("relatedHero") == name), None)
    if spirit is None:
        return None
    attrs = []
    for a in (spirit.get("attrs") or [])[:4]:
        lv1, lv80 = str(a.get("lv1") or ""), str(a.get("lv80") or "")
        attrs.append({"name": str(a.get("name") or ""), "text": f"{lv1} ~ {lv80}" if lv80 else lv1})
    refine = int(raw.get("refine") or 1)
    level = int(raw.get("level") or 100)
    return {
        "name": spirit["name"],
        "stars": spirit["rarityStars"],
        "starsText": _STAR_TEXT.get(spirit["rarityStars"], ""),
        "rarityClass": spirit["rarityClass"],
        "profession": spirit["profession"],
        "professionIcon": official.profession_icon(spirit["profession"]),
        "refine": refine,
        "levelText": f"Lv.1-{level}",
        "image": str(spirit.get("image2") or spirit.get("image") or ""),
        "attrs": attrs,
        "skillDesc": str(spirit.get("skillDesc") or ""),
        "owned": owned,
    }


def _panel_equips(hero: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    raw_list = hero.get("equips") or []
    acc_by_id = {acc["id"]: acc for acc in GAME.accessories}
    by_type: dict[int, dict[str, Any]] = {}
    for e in raw_list:
        acc = acc_by_id.get(str(e.get("id") or ""))
        if acc is not None:
            by_type[int(acc["type"])] = {"acc": acc, "raw": e}
    slots: list[dict[str, Any]] = []
    filled = 0
    for type_id, label in _EQUIP_SLOTS:
        entry = by_type.get(type_id)
        if entry is None:
            slots.append({"slot": label, "empty": True})
            continue
        filled += 1
        acc, raw = entry["acc"], entry["raw"]
        mains = [
            {"name": str(m.get("name") or ""), "text": f"+{m.get('base')} ~ {m.get('max')}"}
            for m in (acc.get("mainAttrs") or [])
        ]
        subs = [
            {"name": str(s.get("name") or ""), "text": str(s.get("value") or "")} for s in (raw.get("subAttrs") or [])
        ]
        slots.append(
            {
                "slot": label,
                "empty": False,
                "name": acc["name"],
                "stars": acc["rarity"],
                "starsText": _STAR_TEXT.get(acc["rarity"], ""),
                "rarityClass": acc["rarityClass"],
                "image": str(acc.get("image") or ""),
                "suitName": str(acc.get("suitName") or ""),
                "enhanceText": f"+0~{acc['maxEnhance']}",
                "maxEnhance": acc["maxEnhance"],
                "mains": mains,
                "subs": subs,
            }
        )
    return slots, filled


def _panel_suits(slots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for s in slots:
        name = str(s.get("suitName") or "")
        if name and not s.get("empty"):
            counts[name] = counts.get(name, 0) + 1
    suits = GAME.get_suit_sets()
    out: list[dict[str, Any]] = []
    for name, count in counts.items():
        suit = next((x for x in suits if x["name"] == name), None)
        if suit is None:
            continue
        text = str(suit.get("skillDesc") or suit.get("effect2") or "")
        effect2, effect4 = str(suit.get("effect2") or ""), str(suit.get("effect4") or "")
        if "4件套" in text:
            head, tail = text.split("4件套", 1)
            effect2 = head.replace("2件套", "").strip(" ：:\n")
            effect4 = tail.strip(" ：:\n")
        elif "2件套" in text:
            effect2 = text.split("2件套", 1)[1].strip(" ：:\n")
        out.append(
            {
                "name": name,
                "count": count,
                "active": count >= 2,
                "status": f"{count}件 · {'已激活' if count >= 2 else '未激活'}",
                "effect2": effect2,
                "effect4": effect4,
            }
        )
    return out


def _panel_ctx(payload: dict[str, Any], hero: dict[str, Any]) -> dict[str, Any]:
    name = str(hero.get("name") or "?")
    hero_id = str(GAME.hero_ids.get(name) or "") or str(hero.get("confId") or "")
    wiki = GAME.heros.get(hero_id) or {}
    attr_map = {int(a.get("id") or 0): int(a.get("value") or 0) for a in (hero.get("attrs") or [])}
    stats = [{"name": label, "text": _panel_stat(attr_map.get(aid, 0), ratio)} for label, aid, ratio in _PANEL_STATS]
    elements = [
        {"name": str(e.get("name") or ""), "icon": official.element_icon(str(e.get("name") or ""))}
        for e in (wiki.get("elements") or [])[:2]
    ]
    profession = str(wiki.get("profession") or "")
    spirit = _panel_spirit(hero, wiki)
    equips, filled = _panel_equips(hero)
    stars = int(hero.get("stars") or wiki.get("rarityStars") or 0)
    return {
        "name": name,
        "en": str(wiki.get("englishName") or ""),
        "stars": stars,
        "starsText": "✦" * stars,
        "level": int(hero.get("level") or 0),
        "elements": elements,
        "profession": profession,
        "professionIcon": official.profession_icon(profession),
        "weapon": str(wiki.get("weapon") or ""),
        "group": str(wiki.get("group") or "").replace("-", "·"),
        "portrait": str(wiki.get("portraitIcon") or wiki.get("listIcon") or ""),
        "skills": _panel_skills(hero, wiki),
        "stats": stats,
        "spirit": spirit,
        "spiritCount": 1 if spirit and spirit["owned"] else 0,
        "equips": equips,
        "equipCount": filled,
        "suits": _panel_suits(equips),
    }


async def panel_card(payload: dict[str, Any], name: str = "") -> bytes:
    """单角色面板：角色卡（技能/属性）+ 灵子共鸣与星轨装备，排版参考星临档案。"""
    heroes = (payload.get("roster") or {}).get("heroes") or []
    matched = [h for h in heroes if name and name in str(h.get("name") or "")]
    if not matched:
        return await roster_card(payload, name)
    player = _player_ctx(payload)
    context = _ctx(
        page="gacha",
        player=player,
        panel=_panel_ctx(payload, matched[0]),
        updated=str(payload.get("updatedAt") or payload.get("collectedAt") or "")[:16],
    )
    key = _cache_key(f"gacha/panel/v2/{player['uid']}/{name}", payload)
    return await render_page("gacha/panel.html", context, cache_key=key)
