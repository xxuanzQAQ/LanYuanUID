"""抽卡/角色数据的本地存储（纯标准库，便于单独测试）。

目录结构（相对插件数据目录）：

    gacha/
    ├── bindings.json        # { codes: {code: {user_id, expire}}, users: {user_id: uid} }
    └── <uid>.json           # 采集器上传的原始 payload（按 recordId 合并去重）
"""

from __future__ import annotations

import json
import os
import secrets
import string
import time
from pathlib import Path
from typing import Any

CODE_TTL = 600  # 绑定码有效期（秒）
CODE_LEN = 6
_ALPHABET = string.digits


class GachaStore:
    """一个插件数据目录对应一个实例；所有写操作都是「临时文件 + 原子替换」。"""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.bind_path = self.root / "bindings.json"

    # ------------------------------------------------------------------ 基础
    def _read_json(self, path: Path) -> dict[str, Any]:
        try:
            with path.open("r", encoding="utf-8") as fp:
                data = json.load(fp)
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _write_json(self, path: Path, data: dict[str, Any]) -> None:
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=1)
        os.replace(tmp, path)

    # ------------------------------------------------------------------ 绑定
    def create_code(self, user_id: str) -> str:
        data = self._read_json(self.bind_path)
        codes: dict[str, Any] = data.setdefault("codes", {})
        now = time.time()
        for key in [k for k, v in codes.items() if float(v.get("expire", 0)) < now]:
            codes.pop(key, None)
        for key in [k for k, v in codes.items() if str(v.get("user_id")) == str(user_id)]:
            codes.pop(key, None)
        code = "".join(secrets.choice(_ALPHABET) for _ in range(CODE_LEN))
        while code in codes:
            code = "".join(secrets.choice(_ALPHABET) for _ in range(CODE_LEN))
        codes[code] = {"user_id": str(user_id), "expire": now + CODE_TTL}
        self._write_json(self.bind_path, data)
        return code

    def bind_by_code(self, code: str, uid: str) -> tuple[bool, str]:
        code = code.strip()
        uid = str(uid).strip()
        if not code:
            return False, "缺少绑定码"
        if not uid:
            return False, "数据里没有游戏 UID"
        data = self._read_json(self.bind_path)
        codes: dict[str, Any] = data.setdefault("codes", {})
        item = codes.get(code)
        if not item:
            return False, "绑定码无效，请重新发送「抽卡绑定」"
        if float(item.get("expire", 0)) < time.time():
            codes.pop(code, None)
            self._write_json(self.bind_path, data)
            return False, "绑定码已过期，请重新发送「抽卡绑定」"
        users: dict[str, str] = data.setdefault("users", {})
        users[str(item["user_id"])] = uid
        codes.pop(code, None)
        self._write_json(self.bind_path, data)
        return True, "ok"

    def uid_of(self, user_id: str) -> str | None:
        data = self._read_json(self.bind_path)
        uid = data.get("users", {}).get(str(user_id))
        return str(uid) if uid else None

    def unbind(self, user_id: str) -> str | None:
        data = self._read_json(self.bind_path)
        users: dict[str, str] = data.get("users", {})
        uid = users.pop(str(user_id), None)
        self._write_json(self.bind_path, data)
        return str(uid) if uid else None

    def bindings(self) -> dict[str, str]:
        data = self._read_json(self.bind_path)
        users = data.get("users", {})
        return {str(k): str(v) for k, v in users.items()}

    # ------------------------------------------------------------ 群成员记录
    def touch_group(self, group_id: str, user_id: str) -> None:
        """记录「这个人在这个群里用过抽卡功能」，用于群内欧非榜。"""
        if not group_id:
            return
        data = self._read_json(self.bind_path)
        groups: dict[str, dict[str, int]] = data.setdefault("groups", {})
        members = groups.setdefault(str(group_id), {})
        members[str(user_id)] = int(time.time())
        self._write_json(self.bind_path, data)

    def group_members(self, group_id: str) -> list[str]:
        data = self._read_json(self.bind_path)
        groups = data.get("groups", {}) or {}
        return [str(uid) for uid in (groups.get(str(group_id)) or {})]

    # ------------------------------------------------------------------ 数据
    def path_of(self, uid: str) -> Path:
        safe = "".join(ch for ch in str(uid) if ch.isalnum() or ch in "_-")
        if not safe:
            raise ValueError("非法 UID")
        return self.root / f"{safe}.json"

    def load(self, uid: str) -> dict[str, Any] | None:
        path = self.path_of(uid)
        if not path.exists():
            return None
        data = self._read_json(path)
        return data or None

    def payload_for(self, uid: str) -> dict[str, Any] | None:
        data = self.load(uid)
        if not data:
            return None
        return data

    def merge(self, payload: dict[str, Any]) -> tuple[str, int]:
        """把采集器的 payload 合并进本地存档，返回 (uid, 新增条数)。"""
        player = payload.get("player") or {}
        gacha = payload.get("gacha") or {}
        uid = str(player.get("uid") or gacha.get("uid") or "").strip()
        if not uid:
            raise ValueError("数据缺少 uid")

        old = self.load(uid) or {}
        types: dict[str, Any] = {str(t.get("gachaType")): t for t in (old.get("gacha") or {}).get("types", [])}
        inserted = 0
        for t in gacha.get("types", []) or []:
            key = str(t.get("gachaType"))
            box = types.get(key) or {"gachaType": t.get("gachaType"), "typeName": t.get("typeName", ""), "records": []}
            box["typeName"] = t.get("typeName") or box.get("typeName", "")
            seen = {str(r.get("recordId")) for r in box.get("records", [])}
            for rec in t.get("records", []) or []:
                rid = str(rec.get("recordId"))
                if rid in seen:
                    continue
                box["records"].append(rec)
                seen.add(rid)
                inserted += 1
            box["records"].sort(key=lambda r: int(r.get("gachaTime") or 0), reverse=True)
            types[key] = box

        # 玩家信息按字段合并：手机采集只有 UID，别把电脑采集到的昵称/等级/区服冲掉
        player_merged: dict[str, Any] = dict(old.get("player") or {})
        for k, v in (player or {}).items():
            if v not in ("", 0, None, {}):
                player_merged[k] = v
        player_merged["uid"] = uid

        merged: dict[str, Any] = {
            "schemaVersion": payload.get("schemaVersion", 1),
            "source": payload.get("source", ""),
            "collectedAt": payload.get("collectedAt", ""),
            "player": player_merged,
            "account": payload.get("account") or old.get("account") or {},
            "gacha": {
                "uid": uid,
                "types": sorted(types.values(), key=lambda x: int(x.get("gachaType") or 0)),
            },
            "roster": payload.get("roster") or old.get("roster"),
            "updatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        self._write_json(self.path_of(uid), merged)
        return uid, inserted

    def delete(self, uid: str) -> bool:
        path = self.path_of(uid)
        if not path.exists():
            return False
        path.unlink()
        return True

    def all_uids(self) -> list[str]:
        return sorted(p.stem for p in self.root.glob("*.json") if p.stem != "bindings")
