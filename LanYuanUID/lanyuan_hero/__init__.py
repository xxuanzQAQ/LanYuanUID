"""角色子页面（技能 / 星赐 / 语音 / 别名）与别名维护。"""

import re

from gsuid_core.bot import Bot
from gsuid_core.models import Event
from gsuid_core.sv import SV

from ..lanyuan_render import pages
from ..lanyuan_render.engine import clear_cache
from ..lanyuan_wiki.data import GAME
from ..lanyuan_wiki.knowledge import COVERS_CATALOG
from ..utils.tips import prepare_data, reply_image

sv_hero = SV("蓝原角色查询", pm=6, priority=5, area="ALL")
sv_hero_alias = SV("蓝原角色别名", pm=6, priority=5, area="ALL")

_NO_KW = r"(?:(?!设置|添加|删除|查看).)"
_HERO_PART_RE = re.compile(r"^(?P<name>.{1,10}?)(?P<part>技能|星赐|台词|语音|文本)(?:图鉴)?$")
_SET_ALIAS_RE = re.compile(
    rf"^(?:设置|添加)?(?P<name>{_NO_KW}{{1,10}}?)(?:设置|添加)?(?:别名|昵称|称号|外号)(?P<nick>.{{1,10}})$"
)
_DEL_ALIAS_RE = re.compile(
    rf"^(?:删除)?(?P<name>{_NO_KW}{{1,10}}?)(?:删除)?(?:别名|昵称|称号|外号)(?P<nick>.{{1,10}})$"
)
_GET_ALIAS_RE = re.compile(rf"^(?:查看)?(?P<name>{_NO_KW}{{1,10}}?)(?:查看)?(?:别名|昵称|称号|外号)$")

PART_TYPES = {"技能": "skill", "星赐": "talent", "语音": "voice", "台词": "voice", "文本": "voice"}


@sv_hero.on_regex(_HERO_PART_RE.pattern, to_ai="查询蓝色星原旅谣角色技能星赐语音", covers=COVERS_CATALOG)
async def hero_info(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    name = ev.regex_dict["name"].strip() if "name" in ev.regex_dict else ""
    part = ev.regex_dict["part"] if "part" in ev.regex_dict else ""
    hero_id = GAME.get_hero_id(name)
    if hero_id is None:
        return
    types = [PART_TYPES[part]] if part in PART_TYPES else ["skill"]
    await reply_image(bot, lambda: pages.hero_atlas(GAME.heros[hero_id], types))


@sv_hero_alias.on_regex(_GET_ALIAS_RE.pattern)
async def get_alias(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    name = ev.regex_dict["name"].strip() if "name" in ev.regex_dict else ""
    hero_id = GAME.get_hero_id(name)
    if hero_id is None:
        return
    await reply_image(bot, lambda: pages.hero_atlas(GAME.heros[hero_id], ["nickname"]))


@sv_hero_alias.on_regex(_SET_ALIAS_RE.pattern)
async def set_alias(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    name = ev.regex_dict["name"].strip() if "name" in ev.regex_dict else ""
    nick = ev.regex_dict["nick"].strip() if "nick" in ev.regex_dict else ""
    hero_id = GAME.get_hero_id(name)
    if hero_id is None or not nick:
        return
    if len(nick) > 10:
        await bot.send("昵称长度不能超过10位！")
        return
    current = GAME.nicknames[hero_id] if hero_id in GAME.nicknames else []
    if nick not in current:
        current.append(nick)
    GAME.nicknames[hero_id] = current
    await GAME.save_nicknames()
    clear_cache()
    await bot.send(f"别名设置成功，现在可以发送「{pages.prefix()}{nick}图鉴」了")


@sv_hero_alias.on_regex(_DEL_ALIAS_RE.pattern)
async def del_alias(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    name = ev.regex_dict["name"].strip() if "name" in ev.regex_dict else ""
    nick = ev.regex_dict["nick"].strip() if "nick" in ev.regex_dict else ""
    hero_id = GAME.get_hero_id(name)
    if hero_id is None:
        await bot.send("未找到此角色")
        return
    current = GAME.nicknames[hero_id] if hero_id in GAME.nicknames else []
    if nick not in current:
        await bot.send(f"{GAME.heros[hero_id]['name']} 没有「{nick}」这个别名")
        return
    current.remove(nick)
    GAME.nicknames[hero_id] = current
    await GAME.save_nicknames()
    clear_cache()
    await bot.send(f"已删除别名「{nick}」")
