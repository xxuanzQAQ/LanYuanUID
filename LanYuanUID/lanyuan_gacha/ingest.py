"""采集器上传接口：POST /lanyuan/gacha/ingest（同时兼容 /api/ingest）。

支持两种 payload：
1. 桌面采集包 / azur-station 的原生 payload（player + gacha.types）
2. 手机采集 APP（蓝色星原小助手等）导出的文档（format=lsxy-gacha），自动转换
"""

from __future__ import annotations

import json
import os
from typing import Any

from gsuid_core.config import core_config
from gsuid_core.logger import logger
from gsuid_core.web_app import app
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response

from ..utils.resource.RESOURCE_PATH import MAIN_PATH
from .adapter import is_lsxy_document, to_payload
from .store import GachaStore

GACHA_ROOT = MAIN_PATH / "gacha"
store = GachaStore(GACHA_ROOT)
TOKEN = os.environ.get("LANYUAN_GACHA_TOKEN", "")

# 对外地址：默认指向部署机，可用环境变量覆盖
PUBLIC_BASE = os.environ.get("LANYUAN_PUBLIC_BASE", "").rstrip("/")
DEFAULT_PUBLIC_BASE = "https://gs.xiaoan.site"
# 一键包文件名：历史版本叫 azur-collector.zip，现在的离线运行包叫 LanYuanGachaSync.zip
DOWNLOAD_NAMES = ("LanYuanGachaSync.zip", "azur-collector.zip")
DOWNLOAD_NAME = DOWNLOAD_NAMES[0]
DOWNLOAD_PATH = GACHA_ROOT / DOWNLOAD_NAME
BAT_NAME = "LanYuanGachaSync_online.bat"
BAT_PATH = GACHA_ROOT / BAT_NAME
ONLINE_BAT_NAME = BAT_NAME
ONLINE_BAT_PATH = BAT_PATH
TOOLS_NAME = "LanYuanGachaSync.zip"
TOOLS_PATH = GACHA_ROOT / TOOLS_NAME
APK_NAME = "LanYuanGacha-0.1.16-arm64.apk"
APK_PATH = GACHA_ROOT / APK_NAME


def base_url() -> str:
    if PUBLIC_BASE:
        return PUBLIC_BASE
    host = str(core_config.get_config("HOST") or "")
    port = str(core_config.get_config("PORT") or "8765")
    if host in ("0.0.0.0", "0.0.0.0:", "", "None", "127.0.0.1", "localhost"):
        return DEFAULT_PUBLIC_BASE
    if host.startswith("http"):
        return host.rstrip("/")
    return f"http://{host}:{port}".rstrip("/")


def download_package():
    """返回实际存在的一键包路径（优先新版运行包），都没有则 None。"""
    for name in DOWNLOAD_NAMES:
        path = GACHA_ROOT / name
        if path.exists():
            return path
    return None


def ingest_url() -> str:
    base = base_url()
    return f"{base}/lanyuan/gacha/ingest" if base else ""


def download_url() -> str:
    base = base_url()
    return f"{base}/lanyuan/gacha/download" if base else ""


def bat_url() -> str:
    base = base_url()
    return f"{base}/lanyuan/gacha/download/bat" if base else ""


def apk_url() -> str:
    base = base_url()
    return f"{base}/lanyuan/gacha/download/apk" if base else ""


def _uid_from_payload(payload: dict[str, Any]) -> str:
    player = payload.get("player") or {}
    gacha = payload.get("gacha") or {}
    return str(player.get("uid") or gacha.get("uid") or "").strip()


def _cors_headers(request: Request) -> dict[str, str]:
    origin = request.headers.get("origin") or "*"
    return {
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, X-Api-Token, Authorization",
        "Access-Control-Max-Age": "86400",
        "Vary": "Origin",
    }


async def _body_of(request: Request) -> Any:
    """兼容 application/json 与 text/plain（手机 WebView 直连时用 text/plain 免预检）。"""
    raw = await request.body()
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        return None


async def _ingest(request: Request) -> JSONResponse:
    if TOKEN:
        given = request.headers.get("x-api-token") or request.query_params.get("token") or ""
        if given != TOKEN:
            return JSONResponse({"ok": False, "error": "无效的访问令牌"}, status_code=401, headers=_cors_headers(request))

    body = await _body_of(request)
    if not isinstance(body, dict):
        return JSONResponse({"ok": False, "error": "请求体不是合法 JSON"}, status_code=400, headers=_cors_headers(request))

    payload = body.get("payload")
    if not isinstance(payload, dict) or not payload:
        return JSONResponse({"ok": False, "error": "缺少 payload"}, status_code=400, headers=_cors_headers(request))

    # 手机采集 APP 的文档（format=lsxy-gacha）自动转成插件内部结构
    if is_lsxy_document(payload):
        try:
            payload = to_payload(payload)
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400, headers=_cors_headers(request))

    code = str(body.get("code") or request.query_params.get("code") or "").strip()
    if not code:
        return JSONResponse(
            {"ok": False, "error": "缺少绑定码，请先在机器人里发送「抽卡绑定」"},
            status_code=400,
            headers=_cors_headers(request),
        )

    uid = _uid_from_payload(payload)
    if not uid:
        return JSONResponse({"ok": False, "error": "数据里没有游戏 UID"}, status_code=400, headers=_cors_headers(request))

    # 先校验绑定码，避免无效绑定码也把数据写进磁盘
    ok, msg = store.bind_by_code(code, uid)
    if not ok:
        return JSONResponse({"ok": False, "error": msg}, status_code=400, headers=_cors_headers(request))

    try:
        merged_uid, inserted = store.merge(payload)
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400, headers=_cors_headers(request))

    player = payload.get("player") or {}
    logger.info(f"[LanYuanGacha] 上传成功 uid={merged_uid} 新增={inserted} 来源={(body.get('source') or 'collector')}")
    return JSONResponse(
        {
            "ok": True,
            "uid": merged_uid,
            "inserted": inserted,
            "nickname": player.get("name") or "",
        },
        headers=_cors_headers(request),
    )


@app.post("/lanyuan/gacha/ingest")
async def lanyuan_gacha_ingest(request: Request) -> JSONResponse:
    return await _ingest(request)


@app.post("/api/ingest")
async def lanyuan_gacha_ingest_alias(request: Request) -> JSONResponse:
    """兼容 azur-station / 手机采集器默认的 /api/ingest 路径。"""
    return await _ingest(request)


@app.options("/lanyuan/gacha/ingest")
@app.options("/api/ingest")
async def lanyuan_gacha_ingest_options(request: Request) -> JSONResponse:
    return JSONResponse({"ok": True}, headers=_cors_headers(request))


@app.get("/lanyuan/gacha/health")
async def lanyuan_gacha_health() -> JSONResponse:
    return JSONResponse({"ok": True, "uids": len(store.all_uids())})


# ---------------------------------------------------------------- 手机 APP 的杂项接口
# 手机采集 APP 会被改指向本服务：这两个接口让它别提示「有新版本」，其余接口返回空数据即可


@app.get("/api/client/version/check")
async def lanyuan_client_version_check() -> JSONResponse:
    return JSONResponse({"code": 200, "data": {"has_update": False}}, headers={"Access-Control-Allow-Origin": "*"})


@app.post("/api/client/update-events")
async def lanyuan_client_update_events() -> JSONResponse:
    return JSONResponse({"code": 200, "data": {}}, headers={"Access-Control-Allow-Origin": "*"})


@app.get("/lanyuan/gacha/download")
async def lanyuan_gacha_download() -> Response:
    """一键同步包（内置运行环境，双击即用）。"""
    pkg = download_package()
    if pkg is None:
        return JSONResponse({"ok": False, "error": "采集包还没上传到服务器"}, status_code=404)
    return FileResponse(
        pkg,
        media_type="application/zip",
        filename="LanYuanGachaSync.zip",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/lanyuan/gacha/download/apk")
async def lanyuan_gacha_download_apk() -> Response:
    """手机采集 APP（已改成直传本插件）。"""
    if not APK_PATH.exists():
        return JSONResponse({"ok": False, "error": "手机采集 APP 还没上传到服务器"}, status_code=404)
    return FileResponse(
        APK_PATH,
        media_type="application/vnd.android.package-archive",
        filename=APK_NAME,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/lanyuan/gacha/download/bat")
async def lanyuan_gacha_download_bat() -> Response:
    """按当前配置动态生成采集脚本（2KB），地址可随时换。"""
    from .battpl import render_bat

    core = base_url()
    if not core:
        return JSONResponse({"ok": False, "error": "未配置服务地址"}, status_code=404)
    zip_url = f"{core}/lanyuan/gacha/download"
    body = render_bat(core, zip_url)
    return Response(
        content=body,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": 'attachment; filename="LanYuanGachaSync.bat"',
            "Cache-Control": "no-store",
        },
    )
