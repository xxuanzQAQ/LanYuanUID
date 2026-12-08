"""帮助、数据刷新、状态查询与启停期钩子。"""

import asyncio
from pathlib import Path
import time

from gsuid_core.bot import Bot
from gsuid_core.help.utils import register_help
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.server import on_core_shutdown, on_core_start
from gsuid_core.sv import SV
import httpx
from PIL import Image

from ..lanyuan_config.lanyuan_config import cfg_int
from ..lanyuan_help.get_help import get_help_img, get_help_text
from ..lanyuan_render.engine import cache_size_mb, count_ui_cache, shutdown as shutdown_browser
from ..lanyuan_render.pages import prefix
from ..lanyuan_wiki.client import WikiError
from ..lanyuan_wiki.data import GAME
from ..utils.tips import DATA_FETCH_FAILED

ICON_PATH = Path(__file__).resolve().parents[2] / "ICON.png"

sv_help = SV("蓝原帮助", pm=6, priority=5, area="ALL")
sv_admin = SV("蓝原管理", pm=0, priority=5, area="ALL")


@sv_help.on_fullmatch(("帮助", "菜单", "指令", "图鉴帮助"), block=True)
async def send_help(bot: Bot, ev: Event) -> None:
    try:
        await bot.send(await asyncio.wait_for(get_help_img(), timeout=90))
    except (TimeoutError, RuntimeError, OSError):
        logger.warning("[蓝原图鉴] 帮助图渲染失败，改为文字版")
        await bot.send(get_help_text())


def _auto_update_text() -> str:
    hours = cfg_int("auto_update_hours")
    return "关闭" if hours <= 0 else f"每 {hours} 小时"


@sv_admin.on_fullmatch(("更新图鉴数据", "更新图鉴", "刷新图鉴", "更新数据"), block=True)
async def update_data(bot: Bot, ev: Event) -> None:
    if GAME.refreshing:
        await bot.send("图鉴数据正在更新中，请稍等片刻～")
        return
    await bot.send("开始从 BWIKI 更新图鉴数据，可能要几分钟，完成后会通知你～")
    started = time.time()
    try:
        await GAME.refresh()
    except (WikiError, httpx.HTTPError):
        logger.exception("[蓝原图鉴] 手动更新失败")
        await bot.send(DATA_FETCH_FAILED)
        return
    cost = round(time.time() - started, 1)
    await bot.send(
        f"图鉴数据更新完毕（{cost}s）\n"
        f"角色 {len(GAME.heros)} / 奇波 {len(GAME.pets)} / 灵子 {len(GAME.spirits)} / "
        f"物品 {len(GAME.items)} / 装备 {len(GAME.accessories)}"
    )


@sv_admin.on_fullmatch(("图鉴状态", "蓝原状态"))
async def status(bot: Bot, ev: Event) -> None:
    updated = time.strftime("%Y-%m-%d %H:%M", time.localtime(GAME.updated_at)) if GAME.updated_at else "本次启动未刷新"
    lines: list[str] = [
        "【蓝原图鉴状态】",
        f"角色 {len(GAME.heros)} · 奇波 {len(GAME.pets)} · 灵子 {len(GAME.spirits)}",
        f"物品 {len(GAME.items)} · 装备 {len(GAME.accessories)} · 套装 {len(GAME.suits)}",
        f"已缓存图标 {count_ui_cache()} 个 · 图片缓存 {cache_size_mb()} MB",
        f"自动更新：{_auto_update_text()}",
        f"最近刷新：{updated}",
    ]
    await bot.send("\n".join(lines))


def _register_help() -> None:
    if not ICON_PATH.exists():
        return
    with Image.open(ICON_PATH) as icon:
        register_help("LanYuanUID", f"{prefix()}帮助", icon.convert("RGBA"))


@on_core_start
async def warmup() -> None:
    _register_help()
    ready = await GAME.ensure_ready()
    if ready:
        GAME.start_auto_update()
        logger.info(f"[蓝原图鉴] 数据就绪，角色 {len(GAME.heros)} 条")
        return
    logger.warning("[蓝原图鉴] 启动时未能加载图鉴数据，首次查询时会重试")


@on_core_shutdown
async def close_browser() -> None:
    await shutdown_browser()
