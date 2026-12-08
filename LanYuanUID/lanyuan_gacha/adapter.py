"""把「手机采集 APP / 导出 JSON」的文档转成插件内部 payload。

手机端（蓝色星原小助手等采集器）导出的文档格式：

    {
      "format": "lsxy-gacha",
      "schema_version": 1,
      "account": {"uid": "...", "server_id": "...", "time_zone_raw": null},
      "categories": [{"gacha_type": 1, "complete_for_server_window": true}],
      "records": [
        {"record_id": ..., "reward_index": ..., "gacha_type": 1, "pool_id": 1001,
         "item_type": 1, "item_id": 101003, "gacha_time_raw": 1795898018,
         "item_num": 1, "stars": 4, "name": "寒悠悠", "pool_name": "桃笺为契"}
      ]
    }

老版本客户端可能把 records 存成数组：
    [gacha_time_raw, "gacha_type:pool_id", "item_type:item_id", reward_index, record_id, item_num?]
"""

from __future__ import annotations

import datetime as _dt
import zlib
from typing import Any

GACHA_TYPE_NAMES = {
    1: "弦定观测",
    2: "羁点观测",
    8: "新手观测",
    9: "角色常驻",
    10: "灵子常驻",
}

_SOURCE = "手机采集"


def is_lsxy_document(payload: Any) -> bool:
    if not isinstance(payload, dict):
        return False
    if payload.get("format") == "lsxy-gacha":
        return True
    # 兜底：只看结构
    return (
        isinstance(payload.get("records"), list)
        and isinstance(payload.get("account"), dict)
        and "gacha" not in payload
    )


def _as_int(value: Any, default: int = 0) -> int:
    try:
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, (int, float)):
            return int(value)
        text = str(value).strip()
        if not text:
            return default
        if text.isdigit():
            return int(text)
        return int(float(text))
    except (TypeError, ValueError):
        return default


def _stable_id(text: str) -> int:
    return zlib.crc32(text.encode("utf-8")) & 0x7FFFFFFF


def _pool_key(raw: Any) -> tuple[str, int]:
    """'1:1001' 这种键拆成 (gacha_type, pool_id)。"""
    if isinstance(raw, (list, tuple)) and len(raw) >= 2:
        return str(raw[0]), _as_int(raw[1])
    text = str(raw if raw is not None else "")
    if ":" in text:
        head, tail = text.split(":", 1)
        return head, _as_int(tail, _stable_id(text))
    return "1", _as_int(text, _stable_id(text))


def _time_text(raw_ts: int, iso: str = "") -> str:
    if isinstance(iso, str) and len(iso) >= 10:
        head = iso[:16].replace("T", " ")
        return head
    if raw_ts <= 0:
        return ""
    try:
        dt = _dt.datetime.utcfromtimestamp(raw_ts) + _dt.timedelta(hours=8)
        return dt.strftime("%Y-%m-%d %H:%M")
    except (OverflowError, OSError, ValueError):
        return ""


def _record_of(rec: Any, items: dict[str, list[Any]], pools: dict[str, str], index: int) -> dict[str, Any] | None:
    if isinstance(rec, (list, tuple)):
        if len(rec) < 5:
            return None
        ts = _as_int(rec[0])
        gacha_type, pool_id = _pool_key(rec[1])
        item_key = str(rec[2])
        item_type, item_id = _pool_key(item_key)
        reward_index = _as_int(rec[3])
        record_id = _as_int(rec[4], index)
        item_num = _as_int(rec[5], 1) if len(rec) > 5 else 1
        name, stars = items.get(item_key, ["", 0])
        pool_name = pools.get(f"{gacha_type}:{pool_id}") or pools.get(str(rec[1])) or ""
        display = ""
    elif isinstance(rec, dict):
        ts = _as_int(rec.get("gacha_time_raw"))
        gacha_type = str(rec.get("gacha_type") or "1")
        pool_id = _as_int(rec.get("pool_id"), _stable_id(str(rec.get("pool_id"))))
        item_type = str(rec.get("item_type") or "1")
        item_id = _as_int(rec.get("item_id"), _stable_id(str(rec.get("item_id"))))
        reward_index = _as_int(rec.get("reward_index"))
        record_id = _as_int(rec.get("record_id"), index)
        item_num = _as_int(rec.get("item_num"), 1)
        name = str(rec.get("name") or "")
        stars = _as_int(rec.get("stars"))
        pool_name = str(rec.get("pool_name") or "")
        display = str(rec.get("display_time_utc8") or "")
    else:
        return None

    pool_key = f"{gacha_type}:{pool_id}"
    rid = f"{record_id}-{reward_index}"
    item_name = name or f"物品 {item_id}"
    return {
        "recordId": rid,
        "gachaTime": ts,
        "timeText": _time_text(ts, display),
        "poolId": pool_id,
        "poolName": pool_name or f"卡池 {pool_id}",
        "gachaType": gacha_type,
        "itemCount": 1,
        "items": [
            {
                "itemId": f"{item_type}:{item_id}",
                "itemName": item_name,
                "stars": stars,
                "num": item_num if item_num > 0 else 1,
            }
        ],
    }


def to_payload(doc: dict[str, Any]) -> dict[str, Any]:
    """把采集器文档转成插件内部 payload（schemaVersion 1）。"""
    account = doc.get("account") or {}
    uid = str(account.get("uid") or doc.get("uid") or "").strip()
    server_id = str(account.get("server_id") or "").strip()
    if not uid:
        raise ValueError("文档里没有游戏 UID")

    items: dict[str, list[Any]] = {}
    for key, value in (doc.get("items") or {}).items():
        if isinstance(value, (list, tuple)):
            name = str(value[0]) if len(value) > 0 else ""
            stars = _as_int(value[1]) if len(value) > 1 else 0
        elif isinstance(value, dict):
            name = str(value.get("name") or "")
            stars = _as_int(value.get("stars") or value.get("display_stars"))
        else:
            name, stars = "", 0
        items[str(key)] = [name, stars]

    pools: dict[str, str] = {}
    for key, value in (doc.get("pools") or {}).items():
        if isinstance(value, dict):
            pools[str(key)] = str(value.get("name") or "")
        else:
            pools[str(key)] = str(value or "")

    buckets: dict[str, list[dict[str, Any]]] = {}
    for index, rec in enumerate(doc.get("records") or []):
        item = _record_of(rec, items, pools, index)
        if not item:
            continue
        buckets.setdefault(item.pop("gachaType"), []).append(item)

    types = []
    for gacha_type in sorted(buckets, key=lambda x: _as_int(x)):
        key = _as_int(gacha_type, 0)
        types.append(
            {
                "gachaType": key,
                "typeName": GACHA_TYPE_NAMES.get(key, f"观测类型 {gacha_type}"),
                "records": buckets[gacha_type],
            }
        )

    return {
        "schemaVersion": 1,
        "source": _SOURCE,
        "collectedAt": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "player": {
            "uid": uid,
            "name": str(account.get("nickname") or account.get("name") or ""),
            "level": _as_int(account.get("level")),
            # 手机端 server_id 是 "cn" 这类渠道名，不是区服 ID；不是纯数字就留空，
            # 让 store.merge 保留电脑采集器写进来的真实区服
            "zoneId": server_id if server_id.isdigit() else "",
        },
        "account": {},
        "gacha": {"uid": uid, "types": types},
    }
