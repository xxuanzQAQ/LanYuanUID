"""图鉴数据的运行时容器：磁盘 JSON 缓存、内存查表、别名、刷新与自动更新。"""

import asyncio
from pathlib import Path
import time
from typing import TypedDict

import aiofiles
from gsuid_core.logger import logger
import msgspec

from ..lanyuan_config.lanyuan_config import cfg_int
from ..lanyuan_render.engine import clear_cache
from ..utils.resource.RESOURCE_PATH import DATA_PATH, MAIN_PATH
from . import catalog
from .lookup import BASE, lookup_element, lookup_elements, lookup_group, lookup_kibo_tag, lookup_profession
from .models import (
    AccessoryDict,
    GameData,
    HeroDict,
    IconRow,
    ItemDict,
    PetDict,
    SpiritDict,
    SuitDict,
    SuitFull,
)
from .normalize import build_kibo_evolution_chains, enrich_suit_sets

NICKNAME_PATH = MAIN_PATH / "nickname.json"
SPIRIT_HERO_SUFFIXES = ("专属灵子图鉴", "专武图鉴", "专属灵子", "专武")
ORDER: tuple[str, ...] = ("element", "groups", "profession", "hero", "pet", "spirit", "item", "accessory", "suit")
CACHE_SCHEMA = "2"


class CacheEnvelope(TypedDict):
    schema: str
    data: object


def data_file(part: str) -> Path:
    return DATA_PATH / f"{part}.json"


def read_part(part: str) -> object | None:
    """缓存文件可能被手工改坏或只写了一半，读不出来就当作没有缓存。"""
    path = data_file(part)
    if not path.exists():
        return None
    try:
        payload = msgspec.json.decode(path.read_bytes(), type=CacheEnvelope)
    except (OSError, msgspec.DecodeError, msgspec.ValidationError):
        logger.warning(f"[蓝原图鉴] 缓存 {path.name} 无法读取，将重新拉取")
        return None
    if payload["schema"] != CACHE_SCHEMA:
        return None
    return payload["data"]


async def write_part(part: str, data: object) -> None:
    envelope = CacheEnvelope(schema=CACHE_SCHEMA, data=data)
    async with aiofiles.open(data_file(part), "wb") as f:
        await f.write(msgspec.json.encode(envelope))


class GameStore:
    def __init__(self) -> None:
        self.element: list[IconRow] = []
        self.groups: list[IconRow] = []
        self.profession: list[IconRow] = []
        self.heros: dict[str, HeroDict] = {}
        self.pets: dict[str, PetDict] = {}
        self.spirits: dict[str, SpiritDict] = {}
        self.items: dict[str, ItemDict] = {}
        self.accessories: list[AccessoryDict] = []
        self.suits: list[SuitDict] = []
        self.nicknames: dict[str, list[str]] = {}
        self.hero_ids: dict[str, str] = {}
        self.pet_ids: dict[str, str] = {}
        self.spirit_ids: dict[str, str] = {}
        self.item_ids: dict[str, str] = {}
        self.accessory_ids: dict[str, str] = {}
        self.updated_at: float = 0.0
        self.refreshing = False
        self.auto_started = False
        self._lock = asyncio.Lock()

    def is_ready(self) -> bool:
        return bool(self.heros)

    def bind_tables(self) -> None:
        BASE.set(self.element, self.groups, self.profession)

    def _rebuild_ids(self) -> None:
        self.hero_ids = {hero["name"]: hid for hid, hero in self.heros.items() if hero["name"]}
        self.pet_ids = {}
        for pid, pet in self.pets.items():
            if pet["name"] and "特殊" not in pet["page"]:
                self.pet_ids[pet["name"]] = pid
        self.spirit_ids = {sp["name"]: sid for sid, sp in self.spirits.items() if sp["name"]}
        self.item_ids = {it["name"]: iid for iid, it in self.items.items() if it["name"]}
        self.accessory_ids = {acc["name"]: acc["id"] for acc in self.accessories if acc["name"]}

    def _rebuild_lookups(self) -> None:
        self.bind_tables()
        self._rebuild_ids()

    # ── 缓存读写 ──
    def load_from_cache(self) -> bool:
        parsed: dict[str, object] = {}
        for part in ORDER:
            value = read_part(part)
            if value is None:
                return False
            parsed[part] = value
        try:
            self.element = msgspec.convert(parsed["element"], list[IconRow])
            self.groups = msgspec.convert(parsed["groups"], list[IconRow])
            self.profession = msgspec.convert(parsed["profession"], list[IconRow])
            heros = msgspec.convert(parsed["hero"], dict[str, HeroDict])
            pets = msgspec.convert(parsed["pet"], dict[str, PetDict])
            spirits = msgspec.convert(parsed["spirit"], dict[str, SpiritDict])
            items = msgspec.convert(parsed["item"], dict[str, ItemDict])
            accessories = msgspec.convert(parsed["accessory"], list[AccessoryDict])
            suits = msgspec.convert(parsed["suit"], list[SuitDict])
        except msgspec.ValidationError:
            logger.warning("[蓝原图鉴] 本地缓存字段与当前版本不符，等待重新拉取")
            return False
        if not heros:
            return False
        self.heros = heros
        self.pets = pets
        self.spirits = spirits
        self.items = items
        self.accessories = accessories
        self.suits = suits
        build_kibo_evolution_chains(self.pets)
        self._rebuild_lookups()
        self.load_nicknames()
        return True

    # ── 刷新 ──
    async def refresh(self) -> bool:
        """并发调用会排队：先进来的拉完数据，后面的直接复用结果。"""
        async with self._lock:
            self.refreshing = True
            try:
                await self._refresh_impl()
            finally:
                self.refreshing = False
        return self.is_ready()

    async def _refresh_impl(self) -> None:
        logger.info("[蓝原图鉴] 开始从 BWIKI 刷新图鉴数据")
        element = await catalog.fetch_icon_module("element")
        groups = await catalog.fetch_icon_module("groups")
        profession = await catalog.fetch_icon_module("profession")
        if element or groups or profession:
            self.element = element or self.element
            self.groups = groups or self.groups
            self.profession = profession or self.profession
            await write_part("element", self.element)
            await write_part("groups", self.groups)
            await write_part("profession", self.profession)
            BASE.set(self.element, self.groups, self.profession)

        heros = await catalog.fetch_heroes()
        if heros:
            self.heros = heros
            await write_part("hero", self.heros)
        pets = await catalog.fetch_pets()
        if pets:
            self.pets = pets
            await write_part("pet", self.pets)
        spirits = await catalog.fetch_spirits()
        if spirits:
            self.spirits = spirits
            await write_part("spirit", self.spirits)
        items = await catalog.fetch_items()
        if items:
            self.items = items
            await write_part("item", self.items)
        accessories = await catalog.fetch_accessories()
        if accessories:
            self.accessories = accessories
            await write_part("accessory", self.accessories)
        suits = await catalog.fetch_suits()
        if suits:
            self.suits = suits
            await write_part("suit", self.suits)

        self._rebuild_lookups()
        self.updated_at = time.time()
        clear_cache()
        logger.info(
            f"[蓝原图鉴] 刷新完成：角色 {len(self.heros)} / 奇波 {len(self.pets)} / "
            f"灵子 {len(self.spirits)} / 物品 {len(self.items)} / 装备 {len(self.accessories)}"
        )

    async def ensure_ready(self) -> bool:
        if self.is_ready():
            return True
        if self.load_from_cache():
            return True
        await self.refresh()
        return self.is_ready()

    # ── 别名 ──
    def load_nicknames(self) -> None:
        merged: dict[str, list[str]] = {k: list(v) for k, v in default_nicknames().items()}
        extra = read_extra_nicknames()
        for hid, names in extra.items():
            merged.setdefault(hid, [])
            for name in names:
                if name not in merged[hid]:
                    merged[hid].append(name)
        self.nicknames = merged

    async def save_nicknames(self) -> None:
        async with aiofiles.open(NICKNAME_PATH, "wb") as f:
            await f.write(msgspec.json.encode(self.nicknames))

    # ── 查表 ──
    def get_hero_id(self, name: str) -> str | None:
        query = name.strip()
        if not query:
            return None
        if query in self.heros:
            return query
        if query in self.hero_ids:
            return self.hero_ids[query]
        for hid, names in self.nicknames.items():
            if query in names:
                return hid
        return None

    def is_public_pet(self, pet: PetDict | None) -> bool:
        return pet is not None and bool(pet["id"]) and "特殊" not in pet["page"]

    def get_pet_id(self, name: str) -> str | None:
        query = name.strip()
        if query in self.pets:
            return query if self.is_public_pet(self.pets[query]) else None
        pid = self.pet_ids[query] if query in self.pet_ids else None
        return pid if pid and self.is_public_pet(self.pets[pid]) else None

    def get_spirit_ids_by_hero(self, query: str) -> list[str]:
        hero_name = parse_spirit_hero_query(query)
        if not hero_name:
            return []
        hero_id = self.get_hero_id(hero_name)
        if not hero_id or hero_id not in self.heros:
            return []
        official = self.heros[hero_id]["name"]
        matched = [sp for sp in self.spirits.values() if sp["relatedHero"] == official]
        return [sp["id"] for sp in sorted(matched, key=lambda s: num_key(s["id"]))]

    def get_spirit_id(self, name: str) -> str | None:
        query = name.strip()
        if query in self.spirits:
            return query
        if query in self.spirit_ids:
            return self.spirit_ids[query]
        ids = self.get_spirit_ids_by_hero(query)
        return ids[0] if len(ids) == 1 else None

    def get_item_id(self, name: str) -> str | None:
        query = name.strip()
        if query in self.items:
            return query
        return self.item_ids[query] if query in self.item_ids else None

    def get_accessory_id(self, name: str) -> str | None:
        query = name.strip()
        if not query:
            return None
        for acc in self.accessories:
            if acc["id"] == query:
                return acc["id"]
        if query in self.accessory_ids:
            return self.accessory_ids[query]
        for acc in self.accessories:
            if acc["name"] == query or acc["page"] == query:
                return acc["id"]
        return None

    def get_accessory(self, id_or_name: str) -> AccessoryDict | None:
        acc_id = self.get_accessory_id(id_or_name)
        if not acc_id:
            return None
        for acc in self.accessories:
            if acc["id"] == acc_id:
                return acc
        return None

    def get_suit_sets(self) -> list[SuitFull]:
        return enrich_suit_sets(self.suits, self.accessories)

    def public_pets(self) -> list[PetDict]:
        return [p for p in self.pets.values() if p["petIcon"] and p["name"].strip() and self.is_public_pet(p)]

    def hero_color(self, hero: HeroDict) -> str:
        color = hero["elementData"]["elementColor"]
        return color if color else lookup_element(hero["element"])["elementColor"]

    def all_heros(self) -> list[HeroDict]:
        return sorted(self.heros.values(), key=lambda h: (-h["rarityStars"], num_key(h["id"])))

    def all_spirits(self) -> list[SpiritDict]:
        return sorted(self.spirits.values(), key=lambda s: (-s["rarityStars"], num_key(s["id"])))

    def all_items(self) -> list[ItemDict]:
        return sorted(self.items.values(), key=lambda i: num_key(i["id"]))

    def all_accessories(self) -> list[AccessoryDict]:
        return sorted(self.accessories, key=lambda a: (-a["rarity"], num_key(a["id"])))

    # ── 自动更新 ──
    def start_auto_update(self) -> None:
        if self.auto_started:
            return
        hours = cfg_int("auto_update_hours")
        if hours <= 0:
            return
        loop = asyncio.get_running_loop()
        self.auto_started = True
        loop.create_task(self._auto_loop(hours))

    async def _auto_loop(self, hours: int) -> None:
        while True:
            await asyncio.sleep(hours * 3600)
            await self.refresh()


def num_key(value: str) -> int:
    return int(value) if value.isdigit() else 0


def read_extra_nicknames() -> dict[str, list[str]]:
    if not NICKNAME_PATH.exists():
        return {}
    try:
        return msgspec.json.decode(NICKNAME_PATH.read_bytes(), type=dict[str, list[str]])
    except (OSError, msgspec.DecodeError, msgspec.ValidationError):
        logger.warning("[蓝原图鉴] nickname.json 无法读取，暂时只用内置别名")
        return {}


def parse_spirit_hero_query(query: str) -> str | None:
    q = query.strip()
    for suffix in SPIRIT_HERO_SUFFIXES:
        if q.endswith(suffix):
            name = q[: -len(suffix)].strip()
            if name:
                return name
    return None


def default_nicknames() -> dict[str, list[str]]:
    path = Path(__file__).parent / "nickname_default.json"
    if not path.exists():
        return {}
    return msgspec.json.decode(path.read_bytes(), type=dict[str, list[str]])


GAME = GameStore()


def snapshot() -> GameData:
    return {
        "element": GAME.element,
        "groups": GAME.groups,
        "profession": GAME.profession,
        "heros": GAME.heros,
        "pets": GAME.pets,
        "spirits": GAME.spirits,
        "items": GAME.items,
        "accessories": GAME.accessories,
        "suits": GAME.suits,
    }


__all__ = [
    "GAME",
    "lookup_element",
    "lookup_elements",
    "lookup_group",
    "lookup_kibo_tag",
    "lookup_profession",
    "parse_spirit_hero_query",
    "snapshot",
]
