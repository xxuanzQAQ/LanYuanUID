"""官网（azurpromilia.manjuu.com）素材索引。

官网只给已公开角色放了「圆形头像 / 阵营徽记 / 场景立绘」，奇波页还有每只奇波的画像，
属性与职业则是独立的图标件。这些图和 BWIKI 的角色大图（tex_icon_hero_get_*.png）
拼在一起，供抽卡卡与角色卡共用；官网没覆盖到的角色就只留 BWIKI 那部分，模板照常渲染。
"""

from __future__ import annotations

from functools import lru_cache
import json

from ..utils.resource.RESOURCE_PATH import RES_DIR

AP_DIR = RES_DIR / "ap"

ELEMENT_KEY = {
    "风": "wind",
    "光": "light",
    "暗": "dark",
    "水": "water",
    "木": "wood",
    "雷": "thunder",
    "火": "fire",
    "冰": "ice",
    "地": "earth",
}
PROFESSION_KEY = {
    "猛攻": "assault",
    "爆发": "burst",
    "破坏": "destroy",
    "增幅": "amplify",
    "赋予": "grant",
}
_EMPTY: dict[str, dict[str, object]] = {"roles": {}, "kibos": {}, "elements": {}, "professions": {}}


@lru_cache(maxsize=1)
def index() -> dict[str, dict[str, object]]:
    try:
        raw = json.loads((AP_DIR / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(_EMPTY)
    if not isinstance(raw, dict):
        return dict(_EMPTY)
    return {key: raw.get(key) or {} for key in _EMPTY}


def uri(rel: object) -> str:
    return (AP_DIR / str(rel)).as_uri() if rel else ""


def hero_art(hero_id: str) -> str:
    """BWIKI 的角色大图（抽卡立绘），走 ui:// 由引擎按需缓存。"""
    return f"tex_icon_hero_get_{hero_id}.png" if hero_id else ""


def hero_bust(hero_id: str) -> str:
    """BWIKI 的角色半身像，缩略图用它最清晰。"""
    return f"tex_icon_hero_m_{hero_id}.png" if hero_id else ""


def role(name: str) -> dict[str, object]:
    """官网角色素材；没有公开素材时返回空字段，模板里照常渲染。"""
    raw = index()["roles"].get(name) or {}
    return {
        "name": name,
        "slug": raw.get("id", ""),
        "avatar": uri(raw.get("avatar")),
        "splash": uri(raw.get("splash")),
        "emblem": uri(raw.get("emblem")),
        "elements": list(raw.get("elements") or []),
        "position": raw.get("position", ""),
    }


def kibo(name: str) -> dict[str, object]:
    raw = index()["kibos"].get(name) or {}
    return {
        "name": name,
        "art": uri(raw.get("art")),
        "detail": uri(raw.get("detail")),
    }


def element_icon(name: str) -> str:
    rel = index()["elements"].get(ELEMENT_KEY.get(name, ""))
    return uri(rel)


def profession_icon(name: str) -> str:
    rel = index()["professions"].get(PROFESSION_KEY.get(name, ""))
    return uri(rel)


def ui(name: str) -> str:
    return uri(index()["ui"].get(name))


def splash_pool() -> list[dict[str, object]]:
    """全部带场景立绘的官网角色，用来给卡片挑一张背景。"""
    return [role(name) for name in index()["roles"] if role(name)["splash"]]


__all__ = [
    "ELEMENT_KEY",
    "PROFESSION_KEY",
    "element_icon",
    "hero_art",
    "hero_bust",
    "index",
    "kibo",
    "profession_icon",
    "role",
    "splash_pool",
    "ui",
    "uri",
]
