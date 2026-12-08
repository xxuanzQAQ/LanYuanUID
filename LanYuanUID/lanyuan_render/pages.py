"""把图鉴数据组装成模板上下文，并产出图片字节。所有对外页面都在这里收口。"""

import hashlib
from pathlib import Path

from gsuid_core.sv import SL, get_plugin_available_prefix

from ..lanyuan_wiki.data import GAME
from ..lanyuan_wiki.models import AccessoryDict, HeroDict, ItemDict, PetDict, SpiritDict, SuitFull
from ..lanyuan_wiki.normalize import build_accessory_atlas_context
from .engine import base_context, fixture_uri, render_page, res_uri

HELP_GROUPS: list[tuple[str, list[tuple[str, str, str]]]] = [
    (
        "星原图鉴",
        [
            ("角色图鉴", "全部角色一览", "tex_icon_hero_m_default.png"),
            ("奇波图鉴", "全部奇波一览", "tex_icon_pet_500001.png"),
            ("灵子图鉴", "全部灵子一览", "tex_icon_soulessences_107002_133.png"),
            ("物品图鉴", "物品列表，可翻页", "tex_icon_item_antidotebottle.png"),
            ("装备图鉴", "装备一览 / 单件详情", "tex_icon_equipment_item_suit25_1.png"),
            ("套装图鉴", "套装效果与组成", "tex_icon_equipment_item_suit25_5.png"),
        ],
    ),
    (
        "角色查询",
        [
            ("寒悠悠图鉴", "角色详情（可换名）", "tex_hero_head_104001.png"),
            ("寒悠悠技能", "查看角色技能", "tex_icon_skill_104001_05.png"),
            ("寒悠悠星赐", "查看角色星赐", "tex_icon_item_gift_mat_55.png"),
            ("寒悠悠语音", "查看角色语音", "tex_icon_item_driftbottle.png"),
            ("寒悠悠专武", "专属灵子一览", "tex_icon_soulessences_107002_133.png"),
        ],
    ),
    (
        "角色图片与别名",
        [
            ("寒悠悠图片", "随机一张角色图", "tex_icon_item_souvenir07.png"),
            ("寒悠悠图片列表", "查看该角色图库", "tex_icon_item_textile05.png"),
            ("上传寒悠悠图片", "引用消息上传图片", "tex_icon_item_lens03.png"),
            ("删除寒悠悠图片1", "按序号删除图片", "tex_icon_item_woodmaterial07.png"),
            ("寒悠悠设置别名XX", "设置可触发的昵称", "tex_icon_skill_104001_05.png"),
            ("寒悠悠删除别名XX", "删除角色昵称", "tex_icon_item_driftbottle.png"),
        ],
    ),
    (
        "抽卡与数据",
        [
            ("抽卡绑定", "拿绑定码 + 一键同步包下载", "tex_icon_currency_home.png"),
            ("抽卡统计", "图片卡：官网立绘 + 五星抽数墙", "tex_icon_item_souvenir07.png"),
            ("抽卡记录", "图片卡：最近十连明细", "tex_icon_item_driftbottle.png"),
            ("我的角色", "角色墙（官网头像+立绘）/ 单角色详情", "tex_icon_hero_m_default.png"),
            ("欧非排行", "本群欧非榜，按平均出金", "tex_icon_item_gift_mat_55.png"),
            ("抽卡帮助", "抽卡与角色功能的完整用法", "tex_icon_item_lens03.png"),
        ],
    ),
    (
        "插件管理",
        [
            ("更新图鉴数据", "从 Wiki 刷新全部图鉴（主人）", "tex_icon_item_skillup02.png"),
            ("图鉴状态", "查看数据与缓存状态（主人）", "tex_icon_currency_home.png"),
        ],
    ),
]


def prefix() -> str:
    if "LanYuanUID" in SL.plugins:
        text = get_plugin_available_prefix("LanYuanUID")
        if text:
            return text
    return "ly"


def _ctx(**kwargs: object) -> dict[str, object]:
    context = base_context()
    context["PREFIX"] = prefix()
    context["COPYRIGHT"] = (
        '蓝原图鉴 <span class="copyright-value">v1.0.0</span> '
        '<span class="copyright-sep">|</span> 数据源 <span class="copyright-value">BWIKI</span>'
    )
    context["BG"] = res_uri("common/pet/background.png")
    context.update(kwargs)
    return context


# ── 列表页 ──
async def hero_list() -> bytes:
    heros = GAME.all_heros()
    return await render_page("hero/list.html", _ctx(heros=heros), cache_key="list/hero")


async def pet_list() -> bytes:
    pets = sorted(GAME.public_pets(), key=lambda p: int(p["id"]) if p["id"].isdigit() else 0)
    return await render_page("pet/list.html", _ctx(pets=pets), cache_key="list/pet")


async def spirit_list() -> bytes:
    return await render_page("spirit/list.html", _ctx(spirits=GAME.all_spirits()), cache_key="list/spirit")


async def item_list(page: int, page_size: int = 300) -> bytes:
    items = GAME.all_items()
    total_pages = max(1, (len(items) + page_size - 1) // page_size)
    current = min(max(1, page), total_pages)
    start = (current - 1) * page_size
    chunk = items[start : start + page_size]
    return await render_page(
        "item/list.html",
        _ctx(
            items=chunk,
            length=len(items),
            page=current,
            total_pages=total_pages,
            next_page=current + 1 if current < total_pages else "",
            prev_page=current - 1 if current > 1 else "",
        ),
        cache_key=f"list/item/{current}",
    )


async def accessory_list() -> bytes:
    return await render_page(
        "accessory/list.html", _ctx(accessories=GAME.all_accessories()), cache_key="list/accessory"
    )


async def suit_list() -> bytes:
    return await render_page("accessory/suit-list.html", _ctx(suits=GAME.get_suit_sets()), cache_key="list/suit")


# ── 角色 ──
async def hero_atlas(hero: HeroDict, types: list[str], show_intro: bool = False) -> bytes:
    nicknames = GAME.nicknames[hero["id"]] if hero["id"] in GAME.nicknames else []
    key = f"hero/{hero['id']}/{'|'.join(types)}"
    return await render_page(
        "hero/atlas.html",
        _ctx(
            hero=hero,
            types=types,
            nicknames=nicknames,
            show_intro=show_intro,
            elem_color=GAME.hero_color(hero),
        ),
        cache_key=key,
    )


async def hero_imgs(hero_name: str, imgs: list[str]) -> bytes:
    urls = [fixture_uri(Path(i)) for i in imgs]
    return await render_page("hero/imgs.html", _ctx(hero_name=hero_name, hero_imgs=urls))


# ── 奇波 / 灵子 / 物品 / 装备 ──
async def pet_atlas(pet: PetDict) -> bytes:
    ele_color = pet["elements"][0]["elementColor"] if pet["elements"] else "#888888"
    return await render_page("pet/atlas.html", _ctx(pet=pet, ele_color=ele_color), cache_key=f"pet/{pet['id']}")


async def spirit_atlas(spirit: SpiritDict) -> bytes:
    return await render_page("spirit/atlas.html", _ctx(spirit=spirit), cache_key=f"spirit/{spirit['id']}")


async def hero_spirits(hero_name: str, spirits: list[SpiritDict]) -> bytes:
    # 缓存名要 ASCII：中文角色名会被引擎清洗成下划线，同长度不同名会撞车
    tag = hashlib.sha1(hero_name.encode("utf-8")).hexdigest()[:10]
    return await render_page(
        "spirit/hero-spirits.html",
        _ctx(hero_name=hero_name, spirits=spirits),
        cache_key=f"spirit/hero/{tag}",
    )


async def item_atlas(item: ItemDict) -> bytes:
    return await render_page("item/atlas.html", _ctx(item=item), cache_key=f"item/{item['id']}")


def _related_pet(name: str) -> dict[str, str]:
    if not name:
        return {"relatedPetName": "", "relatedPetIcon": ""}
    pet_id = GAME.get_pet_id(name)
    if pet_id is None or pet_id not in GAME.pets:
        return {"relatedPetName": name, "relatedPetIcon": ""}
    pet = GAME.pets[pet_id]
    return {"relatedPetName": pet["name"], "relatedPetIcon": pet["petIcon"]}


async def accessory_atlas(accessory: AccessoryDict) -> bytes:
    suits: list[SuitFull] = GAME.get_suit_sets()
    context = build_accessory_atlas_context(accessory, suits, GAME.accessories)
    related = _related_pet(context["relatedPet"])
    context["relatedPetName"] = related["relatedPetName"]
    context["relatedPetIcon"] = related["relatedPetIcon"]
    return await render_page("accessory/atlas.html", _ctx(acc=context), cache_key=f"accessory/{accessory['id']}")


# ── 帮助 ──
async def help_page() -> bytes:
    return await render_page("help/index.html", _ctx(groups=HELP_GROUPS, BG=""), cache_key="help")


def hero_count() -> int:
    return len(GAME.heros)


__all__ = [
    "HELP_GROUPS",
    "accessory_atlas",
    "accessory_list",
    "hero_atlas",
    "hero_count",
    "hero_imgs",
    "hero_list",
    "hero_spirits",
    "help_page",
    "item_atlas",
    "item_list",
    "pet_atlas",
    "pet_list",
    "prefix",
    "spirit_atlas",
    "spirit_list",
    "suit_list",
]
