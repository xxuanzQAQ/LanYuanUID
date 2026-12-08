"""角色图片库：随机取图、列表、引用消息上传、按序删除。"""

import asyncio
import base64
from pathlib import Path
import random
import re
import time

import aiofiles
from gsuid_core.bot import Bot
from gsuid_core.models import Event
from gsuid_core.sv import SV
import httpx

from ..lanyuan_config.lanyuan_config import cfg_int, cfg_pm
from ..lanyuan_render import pages
from ..lanyuan_wiki.data import GAME
from ..utils.resource.RESOURCE_PATH import HERO_IMG_PATH
from ..utils.tips import prepare_data

sv_img = SV("蓝原角色图片", pm=6, priority=5, area="ALL")
sv_img_manage = SV("蓝原图片管理", pm=6, priority=6, area="ALL")

IMG_WORD = r"(?:图片?|照片|美图|美照)"
IMG_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}

_IMG_LIST_RE = re.compile(rf"^(?P<name>.{{1,10}}){IMG_WORD}(?:列表|表列|合集|集合)$")
_IMG_GET_RE = re.compile(rf"^(?!上传|添加|删除)(?P<name>.{{0,5}}){IMG_WORD}(?P<index>\d{{1,4}})?$")
_IMG_UP_RE = re.compile(rf"^(?:上传|添加)(?P<name>.{{0,10}}){IMG_WORD}$")
_IMG_DEL_RE = re.compile(rf"^删除(?P<name>.{{1,10}}?){IMG_WORD}(?P<select>[0-9,， ]+)$")


def _hero_dir(hero_id: str) -> Path:
    path = HERO_IMG_PATH / hero_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def _hero_imgs(hero_id: str) -> list[Path]:
    folder = _hero_dir(hero_id)
    files = [f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in IMG_SUFFIXES]
    return sorted(files, key=lambda f: f.name)


def _hero_name(hero_id: str) -> str:
    return GAME.heros[hero_id]["name"] if hero_id in GAME.heros else hero_id


async def _send_file(bot: Bot, path: Path) -> None:
    async with aiofiles.open(path, "rb") as f:
        data = await f.read()
    await bot.send(data)


@sv_img.on_regex(_IMG_GET_RE.pattern)
async def get_hero_img(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    name = ev.regex_dict["name"].strip() if "name" in ev.regex_dict else ""
    raw_index = ev.regex_dict["index"] if "index" in ev.regex_dict else ""
    hero_id = GAME.get_hero_id(name) if name else None
    if hero_id is None:
        return
    imgs = _hero_imgs(hero_id)
    hero_name = _hero_name(hero_id)
    if not imgs:
        await bot.send(f"还没有{hero_name}的图片，请「{pages.prefix()}上传{hero_name}图片」")
        return
    index = int(raw_index) if raw_index.isdigit() else random.randint(1, len(imgs))
    if index < 1 or index > len(imgs):
        await bot.send(f"未找到图片{index}，当前共 {len(imgs)} 张，先发「{pages.prefix()}{hero_name}图片列表」看看")
        return
    await _send_file(bot, imgs[index - 1])


@sv_img.on_regex(_IMG_LIST_RE.pattern)
async def hero_img_list(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    name = ev.regex_dict["name"].strip() if "name" in ev.regex_dict else ""
    hero_id = GAME.get_hero_id(name) if name else None
    if hero_id is None:
        return
    imgs = _hero_imgs(hero_id)
    hero_name = _hero_name(hero_id)
    if not imgs:
        await bot.send(f"什么都没查到呢~\n请「{pages.prefix()}上传{hero_name}图片」")
        return
    await bot.send(await pages.hero_imgs(hero_name, [str(p) for p in imgs]))


def _image_sources(ev: Event) -> list[str]:
    sources: list[str] = []
    for item in ev.image_list:
        if isinstance(item, str) and item:
            sources.append(item)
            continue
        if isinstance(item, dict):
            for key in ("url", "file", "data"):
                value = item[key] if key in item else None
                if isinstance(value, str) and value:
                    sources.append(value)
                    break
    if not sources and ev.image:
        sources.append(ev.image)
    return sources


async def _fetch_bytes(source: str) -> bytes | None:
    limit = max(1, cfg_int("img_max_size")) * 1024 * 1024
    if source.startswith("base64://"):
        raw = base64.b64decode(source.removeprefix("base64://"))
        return raw if len(raw) <= limit else None
    url = source if source.startswith("http") else f"https://{source}"
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(30.0), follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}
        ) as client:
            async with client.stream("GET", url) as resp:
                if resp.status_code != 200:
                    return None
                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.aiter_bytes():
                    total += len(chunk)
                    if total > limit:
                        return None
                    chunks.append(chunk)
                return b"".join(chunks)
    except httpx.HTTPError:
        return None


@sv_img_manage.on_regex(_IMG_UP_RE.pattern)
async def upload_hero_img(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    pm, pm_text = cfg_pm("img_up_pm")
    if ev.user_pm > pm:
        await bot.send(f"上传图片需要权限 {pm_text} 以上的用户")
        return
    name = ev.regex_dict["name"].strip() if "name" in ev.regex_dict else ""
    hero_id = GAME.get_hero_id(name) if name else None
    if hero_id is None:
        await bot.send(f"请写明上传到哪个角色，例如「{pages.prefix()}上传寒悠悠图片」")
        return
    sources = _image_sources(ev)
    if not sources:
        await bot.send("请引用一条带图片的消息，再发送本指令")
        return
    folder = _hero_dir(hero_id)
    saved = 0
    for source in sources:
        data = await _fetch_bytes(source)
        if data is None:
            continue
        target = folder / f"{int(time.time() * 1000)}-{saved}.jpg"
        async with aiofiles.open(target, "wb") as f:
            await f.write(data)
        saved += 1
        await asyncio.sleep(0.01)
    if saved:
        await bot.send(f"{_hero_name(hero_id)}图片上传成功 {saved} 张")
    else:
        await bot.send("图片都没能下载下来，换个引用消息再试试")


@sv_img_manage.on_regex(_IMG_DEL_RE.pattern)
async def del_hero_img(bot: Bot, ev: Event) -> None:
    if not await prepare_data(bot):
        return
    pm, pm_text = cfg_pm("img_del_pm")
    if ev.user_pm > pm:
        await bot.send(f"删除图片需要权限 {pm_text} 以上的用户")
        return
    name = ev.regex_dict["name"].strip() if "name" in ev.regex_dict else ""
    raw_select = ev.regex_dict["select"] if "select" in ev.regex_dict else ""
    hero_id = GAME.get_hero_id(name) if name else None
    if hero_id is None:
        return
    imgs = _hero_imgs(hero_id)
    indexes = sorted({int(i) for i in re.split(r"[,， ]+", raw_select) if i.isdigit()}, reverse=True)
    removed: list[int] = []
    for index in indexes:
        if 1 <= index <= len(imgs) and imgs[index - 1].exists():
            imgs[index - 1].unlink(missing_ok=True)
            removed.append(index)
    if removed:
        names = "、".join(str(i) for i in sorted(removed))
        await bot.send(f"{_hero_name(hero_id)}图片{names}已删除")
    else:
        await bot.send("没有找到要删除的图片，先发图片列表看看序号吧")
