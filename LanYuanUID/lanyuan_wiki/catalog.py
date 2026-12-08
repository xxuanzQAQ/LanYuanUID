"""按图鉴类型拉取：SMW 列表 -> 页面 wikitext -> 模板参数 -> 规范化条目。"""

from pathlib import Path

from gsuid_core.logger import logger
import msgspec

from . import normalize as N
from .client import category_members, smw_ask_all, wiki_image_urls, wikitext_batch
from .lookup import lookup_profession, parse_icon_rows
from .lua import parse_module_list
from .models import AccessoryDict, HeroDict, IconRow, ItemDict, PetDict, SmwRow, SpiritDict, SuitDict
from .parser import parse_template
from .suit import EQUIP_LIST_PAGE, SUIT_TEMPLATE, parse_suit_table, parse_suit_template

CATALOG_QUERY: dict[str, str] = {
    "Hero": ("[[分类:角色]]|?名称|?稀有度|?元素|?职业|?阵营|?种族|?介绍|?id|sort=阵营,稀有度,id|order=desc,desc,asc"),
    "Kibo": "[[分类:奇波]]|?名称|?id|?元素|?种族|?阶段|?标签|?进化下级|sort=id|order=asc",
    "Spirit": "[[分类:灵子]]|?名称|?id|?稀有度|?职业|?属性|?图片|sort=id|order=asc",
    "Accessory": "[[分类:装备]]|?名称|?id|?稀有度|?类型|?图片|?描述|?套装|sort=id|order=asc",
    "Item": "[[分类:物品]]|?名称|?id|?稀有度|?类型|?图片|sort=id|order=asc",
}

CATALOG_CATEGORY: dict[str, str] = {
    "Hero": "分类:角色",
    "Kibo": "分类:奇波",
    "Spirit": "分类:灵子",
    "Accessory": "分类:装备",
    "Item": "分类:物品",
}

CATALOG_TEMPLATE: dict[str, str] = {
    "Hero": "角色图鉴",
    "Kibo": "奇波图鉴",
    "Spirit": "灵子图鉴",
    "Accessory": "装备图鉴",
    "Item": "物品图鉴",
}

ICON_MODULES: dict[str, str] = {
    "element": "模块:Icon/element",
    "groups": "模块:Icon/groups",
    "profession": "模块:Icon/profession",
}

CatalogRows = list[tuple[SmwRow, dict[str, str]]]


async def _catalog_rows(kind: str) -> list[SmwRow]:
    page_size = 100 if kind == "Item" else 50
    rows = await smw_ask_all(CATALOG_QUERY[kind], page_size)
    if rows:
        return rows
    logger.warning(f"[蓝原图鉴] {kind} 的语义查询为空，改用分类成员")
    titles = await category_members(CATALOG_CATEGORY[kind])
    return [{"page": title, "id": "", "meta": {}} for title in titles]


async def _fetch_params(kind: str) -> CatalogRows:
    rows = await _catalog_rows(kind)
    logger.info(f"[蓝原图鉴] {kind} 列表 {len(rows)} 条，开始拉取详情页")
    mapping = await wikitext_batch([row["page"] for row in rows])
    template_name = CATALOG_TEMPLATE[kind]
    parsed: CatalogRows = []
    for row in rows:
        title = row["page"]
        wikitext = mapping[title] if title in mapping else ""
        parsed.append((row, parse_template(wikitext, template_name)))
    return parsed


async def fetch_heroes() -> dict[str, HeroDict]:
    result: dict[str, HeroDict] = {}
    for row, params in await _fetch_params("Hero"):
        hero = N.normalize_hero(params, row)
        if not hero["id"] or hero["id"] == "199002":
            continue
        if hero["id"] == "199001":
            hero["name"] = "星临者"
        result[hero["id"]] = hero
    # 一部分新角色没有半身头像，列表页退回用立绘，避免整格占位图
    heads = await wiki_image_urls([hero["headIcon"] for hero in result.values()])
    for hero in result.values():
        if hero["headIcon"] not in heads:
            hero["listIcon"] = hero["portraitIcon"]
    logger.info(f"[蓝原图鉴] 角色解析完成，共 {len(result)} 条")
    return result


async def fetch_pets() -> dict[str, PetDict]:
    result: dict[str, PetDict] = {}
    for row, params in await _fetch_params("Kibo"):
        pet = N.normalize_kibo(params, row)
        if pet["id"]:
            result[pet["id"]] = pet
    N.build_kibo_evolution_chains(result)
    logger.info(f"[蓝原图鉴] 奇波解析完成，共 {len(result)} 条")
    return result


def _spirit_supplement() -> dict[str, SpiritDict]:
    """客户端已实装但 BWIKI 尚未收录的灵子，用解包数据兜底，避免新灵子查不到。"""
    path = Path(__file__).parent / "client_supplement.json"
    if not path.exists():
        return {}
    return msgspec.json.decode(path.read_bytes(), type=dict[str, SpiritDict])


async def fetch_spirits() -> dict[str, SpiritDict]:
    result: dict[str, SpiritDict] = {}
    for row, params in await _fetch_params("Spirit"):
        spirit = N.normalize_spirit(params, row)
        if spirit["id"]:
            result[spirit["id"]] = spirit
    for sid, spirit in _spirit_supplement().items():
        if sid not in result:
            spirit["professionData"] = lookup_profession(spirit["profession"])
            result[sid] = spirit
    logger.info(f"[蓝原图鉴] 灵子解析完成，共 {len(result)} 条")
    return result


async def fetch_items() -> dict[str, ItemDict]:
    result: dict[str, ItemDict] = {}
    for row, params in await _fetch_params("Item"):
        item = N.normalize_item(params, row)
        if item["id"]:
            result[item["id"]] = item
    logger.info(f"[蓝原图鉴] 物品解析完成，共 {len(result)} 条")
    return result


async def fetch_accessories() -> list[AccessoryDict]:
    result: list[AccessoryDict] = []
    for row, params in await _fetch_params("Accessory"):
        accessory = N.normalize_accessory(params, row)
        if accessory["id"]:
            result.append(accessory)
    logger.info(f"[蓝原图鉴] 装备解析完成，共 {len(result)} 件")
    return result


async def fetch_icon_module(name: str) -> list[IconRow]:
    title = ICON_MODULES[name]
    mapping = await wikitext_batch([title])
    lua = mapping[title] if title in mapping else ""
    if not lua:
        return []
    return parse_icon_rows(parse_module_list(lua, "data"))


async def fetch_suits() -> list[SuitDict]:
    """奇波套装来自模板分支，装备套装效果只在「装备一览」的表格里，两处合并成一张表。"""
    mapping = await wikitext_batch([SUIT_TEMPLATE, EQUIP_LIST_PAGE])
    template_text = mapping[SUIT_TEMPLATE] if SUIT_TEMPLATE in mapping else ""
    suits = parse_suit_template(template_text)
    table = parse_suit_table(mapping[EQUIP_LIST_PAGE] if EQUIP_LIST_PAGE in mapping else "")
    by_name = {suit["name"]: suit for suit in suits}
    next_id = max((suit["id"] for suit in suits), default=0) + 1
    for name, effect in table.items():
        if name in by_name:
            suit = by_name[name]
            suit["effect2"] = suit["effect2"] or effect["effect2"]
            suit["effect4"] = suit["effect4"] or effect["effect4"]
            suit["skillDesc"] = suit["skillDesc"] or effect["skillDesc"]
            continue
        suits.append(
            {
                "id": next_id,
                "name": name,
                "effect2": effect["effect2"],
                "effect4": effect["effect4"],
                "skillDesc": effect["skillDesc"],
                "relatedPet": "",
            }
        )
        next_id += 1
    logger.info(f"[蓝原图鉴] 套装解析完成，共 {len(suits)} 套")
    return suits
