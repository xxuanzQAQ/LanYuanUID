"""蓝色星原：抽卡记录 / 角色数据（一键同步包上传 + 图片卡查询 + 欧非榜）。

数据来源：用户在自己电脑上双击「一键同步包」，读取本机官方客户端登录态，
直连官方 Gate 拉取 9705/9706 抽卡历史与进服推送帧，再上传到本插件的 HTTP 接口。
"""

from __future__ import annotations

import json
from typing import Any

from gsuid_core.bot import Bot
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.segment import MessageSegment
from gsuid_core.sv import SV

from ..lanyuan_render.pages import prefix
from .adapter import is_lsxy_document, to_payload
from .analysis import (
    rank_rows,
    render_bind_help,
    render_help,
    render_records,
    render_roster,
    render_stats,
    render_tool_help,
)
from .ingest import (
    ONLINE_BAT_NAME,
    ONLINE_BAT_PATH,
    TOOLS_NAME,
    TOOLS_PATH,
    apk_url,
    bat_url,
    ingest_url,
    store,
)
from .render import gacha_card, panel_card, rank_card

sv_gacha_help = SV("蓝原抽卡帮助")
sv_gacha_bind = SV("蓝原抽卡绑定")
sv_gacha_tool = SV("蓝原抽卡工具")
sv_gacha_record = SV("蓝原抽卡记录")
sv_gacha_stats = SV("蓝原抽卡统计")
sv_gacha_roster = SV("蓝原角色数据")
sv_gacha_rank = SV("蓝原欧非排行")
sv_gacha_unbind = SV("蓝原抽卡解绑")
sv_gacha_delete = SV("蓝原抽卡删除")
sv_gacha_import = SV("蓝原抽卡导入")

_NOT_BOUND = "还没有绑定游戏账号喵～\n发送「{p}抽卡绑定」拿导出工具，跑完把 json 拖回群里就行"


_TOOL_MESSAGE: object | None = None


def _tool_message() -> object | None:
    """优先发 2.3KB 的在线 bat（用户自己双击，组件由它自己拉），没有再发 33MB 整包。"""
    global _TOOL_MESSAGE
    if _TOOL_MESSAGE is None:
        if ONLINE_BAT_PATH.exists():
            _TOOL_MESSAGE = MessageSegment.file(ONLINE_BAT_PATH, ONLINE_BAT_NAME)
        elif TOOLS_PATH.exists():
            _TOOL_MESSAGE = MessageSegment.file(TOOLS_PATH, TOOLS_NAME)
    return _TOOL_MESSAGE


async def _send_tool(bot: Bot) -> bool:
    """把采集脚本当文件发过去，聊天里不出现任何地址。"""
    msg = _tool_message()
    if msg is None:
        return False
    try:
        await bot.send(msg)
        return True
    except Exception as exc:  # noqa: BLE001 - 部分适配器不支持发大文件
        logger.warning(f"[LanYuanGacha] 发送采集脚本失败: {exc}")
        return False


def _need_bind(p: str) -> str:
    return _NOT_BOUND.format(p=p)


def _touch(ev: Event) -> None:
    """记下「这个人在这个群用过抽卡功能」，供群内欧非榜统计。"""
    if ev.group_id:
        store.touch_group(str(ev.group_id), str(ev.user_id))


def _payload_of(user_id: str) -> dict[str, Any] | None:
    uid = store.uid_of(user_id)
    if not uid:
        return None
    return store.payload_for(uid)


async def _send_card(bot: Bot, ev: Event, payload: dict[str, Any], text_factory: Any, **kwargs: Any) -> None:
    """图片优先，渲染失败就回落文字，保证功能永远可用。"""
    try:
        image = await gacha_card(payload, **kwargs)
        await bot.send(image)
    except Exception as exc:  # noqa: BLE001 - 渲染链路的任何异常都回落文字
        logger.warning(f"[LanYuanGacha] 图片渲染失败，回落文字: {exc}")
        await bot.send(text_factory())


@sv_gacha_help.on_fullmatch(
    ("抽卡帮助", "ckbz"),
    block=True,
    to_ai="""返回蓝色星原抽卡记录/角色数据功能的用法说明。

当用户问「蓝原抽卡怎么用 / 抽卡记录怎么绑定 / ly抽卡帮助」时调用。
""",
)
async def gacha_help(bot: Bot, ev: Event) -> None:
    await bot.send(render_help(prefix()))


@sv_gacha_bind.on_fullmatch(
    ("抽卡绑定", "绑定抽卡", "ckbd"),
    block=True,
    to_ai="""给出「蓝色星原抽卡数据导出」的完整流程：机器人回一个 6 位采集码（10 分钟内有效），
用户发「抽卡工具」拿手机 APP / 电脑脚本的下载链接，采集完在 APP 或脚本里填采集码上传，
再回群发「抽卡统计」「我的角色」看图片卡。

当用户问「怎么绑定抽卡 / 我要上传抽卡记录 / 抽卡工具怎么用」时调用。
""",
)
async def gacha_bind(bot: Bot, ev: Event) -> None:
    if not (ONLINE_BAT_PATH.exists() or ingest_url()):
        # 既没有在线脚本、主日也没配地址：退化成「本地导出 + 文件回传」
        await bot.send(render_tool_help(prefix(), has_tool=TOOLS_PATH.exists()))
        return
    code = store.create_code(ev.user_id)
    await bot.send(render_bind_help(prefix(), code))


@sv_gacha_tool.on_fullmatch(
    ("抽卡工具", "导出工具", "ckgj"),
    block=True,
    to_ai="""返回蓝色星原抽卡采集工具的下载链接：手机 APP 与电脑脚本各一条。

当用户问「抽卡工具在哪 / 采集脚本下载 / APP 下载 / bat 文件链接」时调用。
""",
)
async def gacha_tool(bot: Bot, ev: Event) -> None:
    p = prefix()
    apk = apk_url()
    bat = bat_url()
    if apk or bat:
        lines = ["【蓝色星原 · 抽卡采集工具】", ""]
        if apk:
            lines += ["手机（安卓）下载安装：", apk, ""]
        if bat:
            lines += ["电脑下载同步脚本（2KB，双击运行）：", bat, ""]
        lines += [
            "用法：",
            f"① 群里发「{p}抽卡绑定」拿 6 位采集码",
            "② 手机：装 APP →「获取最新抽卡记录」→ 采集完把采集码填进「上传到机器人」→ 点上传",
            "   电脑：脚本放桌面 → 双击 → 粘采集码 → 回车（第一次会自动下运行组件，约 33MB）",
            f"③ 回群里发「{p}抽卡统计」「{p}我的角色」看图片卡",
        ]
        await bot.send("\n".join(lines))
        return
    sent = await _send_tool(bot)
    if sent:
        await bot.send("采集脚本已发给你喵～双击它，把群里拿到的 6 位采集码粘进去，回车就行")
    else:
        await bot.send("脚本暂时取不到，请稍后再试或联系主人喵～")


@sv_gacha_stats.on_fullmatch(
    ("抽卡统计", "cktj"),
    block=True,
    to_ai="""用图片卡展示用户已同步的蓝色星原抽卡统计：总抽数、五星/四星、平均出金、各卡池、最近抽卡。

当用户问「我的抽卡统计 / 我多少抽出金 / 蓝原抽卡数据分析」时调用。
""",
)
async def gacha_stats(bot: Bot, ev: Event) -> None:
    payload = _payload_of(ev.user_id)
    if not payload:
        await bot.send(_need_bind(prefix()))
        return
    _touch(ev)
    await _send_card(
        bot,
        ev,
        payload,
        lambda: render_stats(payload),
        subtitle="抽卡统计",
        badge="官方 Gate 数据",
        record_limit=3,
    )


@sv_gacha_record.on_command(
    ("抽卡记录", "ckjl"),
    block=True,
    to_ai="""用图片卡展示用户最近的蓝色星原抽卡明细，可带数量（默认 5 条）或卡池名关键词。

当用户问「我的抽卡记录 / 最近抽了什么 / 桃笺为契抽卡记录」时调用。
""",
)
async def gacha_record(bot: Bot, ev: Event) -> None:
    payload = _payload_of(ev.user_id)
    if not payload:
        await bot.send(_need_bind(prefix()))
        return
    _touch(ev)
    text = (ev.text or "").strip()
    limit, keyword = 5, ""
    if text:
        parts = text.split(maxsplit=1)
        if parts[0].isdigit():
            limit = int(parts[0])
            keyword = parts[1].strip() if len(parts) > 1 else ""
        else:
            keyword = text
    await _send_card(
        bot,
        ev,
        payload,
        lambda: render_records(payload, limit, keyword),
        subtitle=f"最近 {min(max(limit, 1), 15)} 条记录",
        badge=keyword or "抽卡明细",
        record_limit=min(max(limit, 1), 10),
    )


@sv_gacha_roster.on_command(
    ("我的角色", "抽卡角色", "wujs"),
    block=True,
    to_ai="""查询用户已同步的蓝色星原角色卡（按星级分组），或带角色名查询单个角色属性。

当用户问「我有哪些角色 / 我的角色列表 / 莉莉的属性」时调用。
""",
)
async def gacha_roster(bot: Bot, ev: Event) -> None:
    payload = _payload_of(ev.user_id)
    if not payload:
        await bot.send(_need_bind(prefix()))
        return
    _touch(ev)
    name = (ev.text or "").strip()
    try:
        image = await panel_card(payload, name)
        await bot.send(image)
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"[LanYuanGacha] 角色卡渲染失败，回落文字: {exc}")
        await bot.send(render_roster(payload, name))


@sv_gacha_rank.on_fullmatch(
    ("欧非排行", "抽卡排行", "ofph"),
    block=True,
    to_ai="""展示欧非排行榜（按平均出金抽数排序，越少越欧）。在群里发送时统计本群成员，私聊时统计全服。

当用户问「群里谁最欧 / 欧非排行 / 谁最非」时调用。
""",
)
async def gacha_rank(bot: Bot, ev: Event) -> None:
    group_id = str(ev.group_id or "")
    if group_id:
        candidates = {str(store.uid_of(member) or ""): member for member in store.group_members(group_id)}
        scope = "本群"
    else:
        candidates = {uid: member for member, uid in store.bindings().items()}
        scope = "全服"

    entries: list[dict[str, Any]] = []
    for uid in candidates:
        if not uid:
            continue
        payload = store.payload_for(uid)
        if payload:
            entries.append({"payload": payload})

    rows = rank_rows(entries, limit=15)
    if not rows:
        await bot.send("这个范围还没有人同步过抽卡记录喵～\n先发「" + prefix() + "抽卡绑定」把数据传上来吧")
        return

    try:
        image = await rank_card(rows, scope=scope, subtitle="平均出金越少越欧")
        await bot.send(image)
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"[LanYuanGacha] 排行图渲染失败，回落文字: {exc}")
        lines = [f"【{scope}欧非榜】"]
        for row in rows:
            lines.append(f"{row['rank']}. {row['name']} {row['ssrCost']} 抽/金（{row['feel']}）· {row['pulls']} 抽")
        await bot.send("\n".join(lines))


@sv_gacha_unbind.on_fullmatch(
    ("抽卡解绑", "解绑抽卡"),
    block=True,
    to_ai="解除当前 QQ 与蓝色星原游戏账号的绑定关系（已上传的数据保留）。",
)
async def gacha_unbind(bot: Bot, ev: Event) -> None:
    uid = store.unbind(ev.user_id)
    if not uid:
        await bot.send("当前没有绑定记录喵～")
        return
    await bot.send(f"已解除与 UID {uid} 的绑定，已同步的数据仍保留在本机")


@sv_gacha_delete.on_fullmatch(
    ("抽卡删除", "删除抽卡记录"),
    block=True,
    to_ai="删除本机上该用户已同步的蓝色星原抽卡与角色数据。",
)
async def gacha_delete(bot: Bot, ev: Event) -> None:
    uid = store.uid_of(ev.user_id)
    if not uid:
        await bot.send("当前没有绑定记录喵～")
        return
    ok = store.delete(uid)
    await bot.send(f"已删除 UID {uid} 的本地存档喵～" if ok else f"UID {uid} 没有找到存档")


@sv_gacha_import.on_file("json")
async def gacha_import_file(bot: Bot, ev: Event) -> None:
    """兜底方案：直接把采集包导出的 JSON 文件发给机器人。"""
    raw = ev.file
    if raw is None:
        return
    try:
        text = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
        payload = json.loads(text)
    except (UnicodeDecodeError, ValueError):
        await bot.send("这个文件不是合法的 JSON 喵～")
        return
    if is_lsxy_document(payload):
        try:
            payload = to_payload(payload)
        except ValueError:
            await bot.send("这个文件里没有游戏 UID 喵～")
            return
    elif not isinstance(payload, dict) or "gacha" not in payload:
        await bot.send("这个 JSON 里没有抽卡数据喵～")
        return

    player = payload.get("player") or {}
    uid = str(player.get("uid") or (payload.get("gacha") or {}).get("uid") or "")
    if not uid:
        await bot.send("JSON 里没有游戏 UID 喵～")
        return

    try:
        merged_uid, inserted = store.merge(payload)
    except (ValueError, OSError) as exc:
        logger.warning(f"[LanYuanGacha] 导入失败: {exc}")
        await bot.send("导入失败了，请稍后再试喵～")
        return

    if store.uid_of(ev.user_id) != merged_uid:
        data = store._read_json(store.bind_path)  # noqa: SLF001 - 同模块内部使用
        data.setdefault("users", {})[str(ev.user_id)] = merged_uid
        store._write_json(store.bind_path, data)  # noqa: SLF001

    await bot.send(f"导入成功喵～UID {merged_uid} 新增 {inserted} 条记录\n发送「{prefix()}抽卡统计」查看图片统计")
