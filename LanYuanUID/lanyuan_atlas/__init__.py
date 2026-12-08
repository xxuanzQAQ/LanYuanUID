"""图鉴总入口：列表页、物品翻页、单条目详情与专属灵子。"""

import re

from gsuid_core.bot import Bot
from gsuid_core.models import Event
from gsuid_core.sv import SV

from ..lanyuan_render import pages
from ..lanyuan_wiki.data import GAME, parse_spirit_hero_query
from ..lanyuan_wiki.knowledge import COVERS_CATALOG
from ..lanyuan_wiki.models import SpiritDict
from ..utils.tips import UNKNOWN_ENTITY, prepare_data, reply_image

sv_atlas = SV("蓝原图鉴", pm=6, priority=5, area="ALL")
sv_atlas_ai = SV("蓝原图鉴AI", pm=6, priority=5, area="ALL")

_DETAIL_RE = re.compile(r"^(?P<name>.{1,10}?)(?P<suffix>图鉴|卡片|专武|专属灵子)$")
_LIST_WORDS = frozenset({"角色", "奇波", "宠物", "灵子", "物品", "装备", "套装"})


@sv_atlas_ai.on_command(
    ("角色图鉴", "角色列表", "全部角色", "所有角色"),
    block=True,
    to_ai="查询蓝色星原旅谣全部角色图鉴",
    covers=COVERS_CATALOG,
)
async def hero_list(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    await reply_image(bot, pages.hero_list)


@sv_atlas_ai.on_command(
    ("奇波图鉴", "奇波列表", "全部奇波", "所有奇波", "宠物图鉴"),
    block=True,
    to_ai="查询蓝色星原旅谣全部奇波图鉴",
    covers=COVERS_CATALOG,
)
async def pet_list(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    await reply_image(bot, pages.pet_list)


@sv_atlas_ai.on_command(
    ("灵子图鉴", "灵子列表", "全部灵子", "所有灵子"),
    block=True,
    to_ai="查询蓝色星原旅谣全部灵子图鉴",
    covers=COVERS_CATALOG,
)
async def spirit_list(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    await reply_image(bot, pages.spirit_list)


@sv_atlas_ai.on_command(
    ("装备图鉴", "装备列表", "全部装备"),
    block=True,
    to_ai="查询蓝色星原旅谣装备图鉴",
    covers=COVERS_CATALOG,
)
async def accessory_list(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    await reply_image(bot, pages.accessory_list)


@sv_atlas_ai.on_command(
    ("套装图鉴", "套装列表", "全部套装"),
    block=True,
    to_ai="查询蓝色星原旅谣套装效果与组成",
    covers=COVERS_CATALOG,
)
async def suit_list(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    await reply_image(bot, pages.suit_list)


@sv_atlas.on_regex(r"^(?:物品图鉴|物品列表|全部物品|所有物品)(?P<page>\d{1,3})?页?$", block=True)
async def item_list(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    raw = ev.regex_dict["page"] if "page" in ev.regex_dict else ""
    page = int(raw) if raw.isdigit() else 1
    await reply_image(bot, lambda: pages.item_list(page))


async def _hero_spirits(bot: Bot, name: str) -> None:
    query = parse_spirit_hero_query(name) or name
    ids = GAME.get_spirit_ids_by_hero(f"{query}专武")
    hero_id = GAME.get_hero_id(query)
    if not ids:
        official = GAME.heros[hero_id]["name"] if hero_id else query
        await bot.send(f"未找到【{official}】的相关灵子")
        return
    hero_name = GAME.heros[hero_id]["name"] if hero_id else query
    spirits: list[SpiritDict] = [GAME.spirits[sp_id] for sp_id in ids if sp_id in GAME.spirits]
    if len(spirits) == 1:
        await reply_image(bot, lambda: pages.spirit_atlas(spirits[0]))
        return
    await reply_image(bot, lambda: pages.hero_spirits(hero_name, spirits))


async def _detail(bot: Bot, name: str) -> None:
    hero_id = GAME.get_hero_id(name)
    if hero_id is not None:
        await reply_image(bot, lambda: pages.hero_atlas(GAME.heros[hero_id], ["skill"], show_intro=True))
        return
    pet_id = GAME.get_pet_id(name)
    if pet_id is not None:
        await reply_image(bot, lambda: pages.pet_atlas(GAME.pets[pet_id]))
        return
    spirit_id = GAME.get_spirit_id(name)
    if spirit_id is not None:
        await reply_image(bot, lambda: pages.spirit_atlas(GAME.spirits[spirit_id]))
        return
    item_id = GAME.get_item_id(name)
    if item_id is not None:
        await reply_image(bot, lambda: pages.item_atlas(GAME.items[item_id]))
        return
    accessory_id = GAME.get_accessory_id(name)
    if accessory_id is not None:
        accessory = GAME.get_accessory(accessory_id)
        if accessory is not None:
            await reply_image(bot, lambda: pages.accessory_atlas(accessory))
            return
    await bot.send(UNKNOWN_ENTITY.format(name))


@sv_atlas.on_regex(_DETAIL_RE.pattern)
async def detail(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    name = ev.regex_dict["name"].strip() if "name" in ev.regex_dict else ""
    suffix = ev.regex_dict["suffix"] if "suffix" in ev.regex_dict else ""
    if not name or name in _LIST_WORDS:
        return
    if suffix in ("专武", "专属灵子"):
        await _hero_spirits(bot, f"{name}{suffix}")
        return
    await _detail(bot, name)
