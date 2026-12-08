"""命令层统一的话术与出错处理。"""

from collections.abc import Awaitable, Callable

from gsuid_core.bot import Bot
import httpx

from ..lanyuan_wiki.client import WikiError
from ..lanyuan_wiki.data import GAME

DATA_NOT_READY = "图鉴数据还在准备中，稍后再试试～"
DATA_FETCH_FAILED = "图鉴数据拉取失败了，请稍后再试，或联系主人执行「ly更新图鉴数据」"
RENDER_FAILED = "图片渲染失败了，请稍后再试～"
UNKNOWN_ENTITY = "图鉴里没有找到「{}」"


async def prepare_data(bot: Bot) -> bool:
    if GAME.is_ready():
        return True
    try:
        ready = await GAME.ensure_ready()
    except (WikiError, httpx.HTTPError):
        await bot.send(DATA_FETCH_FAILED)
        return False
    if not ready:
        await bot.send(DATA_NOT_READY)
        return False
    return True


async def reply_image(bot: Bot, factory: Callable[[], Awaitable[bytes]]) -> None:
    try:
        data = await factory()
    except TimeoutError:
        await bot.send(RENDER_FAILED)
        return
    await bot.send(data)
