"""抽卡/角色数据的统计与文字渲染（纯标准库，便于单独测试）。"""

from __future__ import annotations

from typing import Any

_STAR = {5: "★★★★★", 4: "★★★★", 3: "★★★", 2: "★★", 1: "★"}


def _records(payload: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for t in (payload.get("gacha") or {}).get("types", []) or []:
        for rec in t.get("records", []) or []:
            item = dict(rec)
            item["gachaType"] = t.get("gachaType")
            item["typeName"] = t.get("typeName", "")
            out.append(item)
    out.sort(key=lambda r: int(r.get("gachaTime") or 0), reverse=True)
    return out


def _stars_of(rec: dict[str, Any]) -> list[int]:
    return [int(i.get("stars") or 0) for i in rec.get("items", []) or []]


def stats_of(payload: dict[str, Any]) -> dict[str, Any]:
    recs = _records(payload)
    pulls = sum(int(r.get("itemCount") or 0) for r in recs)
    ssr = sum(1 for r in recs for s in _stars_of(r) if s >= 5)
    sr = sum(1 for r in recs for s in _stars_of(r) if s == 4)

    pools: dict[int, dict[str, Any]] = {}
    for rec in recs:
        key = int(rec.get("poolId") or 0)
        cur = pools.setdefault(
            key,
            {"poolId": key, "poolName": rec.get("poolName") or f"池#{key}", "pulls": 0, "records": 0, "ssr": 0, "sr": 0, "last": 0},
        )
        cur["pulls"] += int(rec.get("itemCount") or 0)
        cur["records"] += 1
        cur["ssr"] += sum(1 for s in _stars_of(rec) if s >= 5)
        cur["sr"] += sum(1 for s in _stars_of(rec) if s == 4)
        cur["last"] = max(cur["last"], int(rec.get("gachaTime") or 0))

    pool_list = sorted(pools.values(), key=lambda p: p["last"], reverse=True)
    for p in pool_list:
        p["ssrCost"] = round(p["pulls"] / p["ssr"], 1) if p["ssr"] else None

    types = [
        {
            "gachaType": t.get("gachaType"),
            "typeName": t.get("typeName", ""),
            "records": len(t.get("records", []) or []),
            "pulls": sum(int(r.get("itemCount") or 0) for r in t.get("records", []) or []),
        }
        for t in (payload.get("gacha") or {}).get("types", []) or []
        if t.get("records")
    ]

    return {
        "records": len(recs),
        "pulls": pulls,
        "ssr": ssr,
        "sr": sr,
        "ssrCost": round(pulls / ssr, 1) if ssr else None,
        "types": types,
        "pools": pool_list,
        "latest": recs[:1],
    }


def _player_line(payload: dict[str, Any]) -> str:
    player = payload.get("player") or {}
    name = player.get("name") or "未知"
    uid = player.get("uid") or (payload.get("gacha") or {}).get("uid") or "?"
    level = player.get("level") or 0
    zone = player.get("zoneId") or "?"
    return f"【{name}】UID {uid} · 区服 {zone} · Lv.{level}"


def render_stats(payload: dict[str, Any]) -> str:
    s = stats_of(payload)
    if not s["records"]:
        return "还没有抽卡记录喵～\n先发送「抽卡绑定」拿绑定码，再到电脑上跑采集器上传吧"
    lines = [_player_line(payload), ""]
    lines.append(f"观测 {s['records']} 条 / 共 {s['pulls']} 抽")
    if s["ssrCost"]:
        lines.append(f"五星 {s['ssr']} · 四星 {s['sr']} · 平均出金 {s['ssrCost']} 抽")
    else:
        lines.append(f"五星 0 · 四星 {s['sr']}（还没出过金，抱抱）")
    for t in s["types"]:
        lines.append(f"· {t['typeName'] or '类型' + str(t['gachaType'])}：{t['records']} 条 / {t['pulls']} 抽")
    lines.append("")
    for p in s["pools"]:
        tail = f"（{p['ssrCost']} 抽/金）" if p["ssrCost"] else ""
        lines.append(f"池「{p['poolName']}」{p['pulls']} 抽 · 金 {p['ssr']} · 紫 {p['sr']}{tail}")
    updated = payload.get("updatedAt") or payload.get("collectedAt") or ""
    if updated:
        lines.append("")
        lines.append(f"数据时间：{updated}")
    return "\n".join(lines)


def render_records(payload: dict[str, Any], limit: int = 5, keyword: str = "") -> str:
    recs = _records(payload)
    if keyword:
        recs = [r for r in recs if keyword in str(r.get("poolName") or "") or keyword in str(r.get("typeName") or "")]
    if not recs:
        return "没有找到符合条件的抽卡记录喵～"
    limit = max(1, min(limit, 15))
    lines = [f"最近 {min(limit, len(recs))} 条（共 {len(recs)} 条）"]
    for rec in recs[:limit]:
        items = []
        for it in rec.get("items", []) or []:
            stars = int(it.get("stars") or 0)
            tag = _STAR.get(stars, "")
            items.append(f"{it.get('itemName') or '#' + str(it.get('itemId'))}{tag}")
        when = str(rec.get("timeText") or "")[5:16]
        pool = rec.get("poolName") or f"池#{rec.get('poolId')}"
        lines.append(f"· {when} 「{pool}」{rec.get('itemCount')} 抽：{'、'.join(items)}")
    return "\n".join(lines)


def render_roster(payload: dict[str, Any], name: str = "") -> str:
    roster = payload.get("roster") or {}
    heroes = roster.get("heroes") or []
    if not heroes:
        return "还没有角色数据喵～\n同步时需要采集器带 `--no-roster` 以外的默认参数"

    if name:
        hit = [h for h in heroes if name in str(h.get("name") or "")]
        if not hit:
            return f"没找到名字里带「{name}」的角色"
        lines = []
        for hero in hit:
            stars = int(hero.get("stars") or 0)
            lines.append(f"· {hero.get('name')} {_STAR.get(stars, '')}")
            attrs = [a for a in (hero.get("attrs") or []) if int(a.get("value") or 0) > 0]
            if attrs:
                lines.append("  " + "  ".join(f"{a.get('name') or '属性' + str(a.get('id'))} {a.get('value')}" for a in attrs[:8]))
        return "\n".join(lines)

    buckets: dict[int, list[str]] = {}
    for hero in heroes:
        buckets.setdefault(int(hero.get("stars") or 0), []).append(str(hero.get("name") or "?"))
    lines = [_player_line(payload), f"角色 {len(heroes)} 名"]
    for star in sorted(buckets, reverse=True):
        names = buckets[star]
        lines.append(f"· {_STAR.get(star, str(star) + '星')}（{len(names)}）：{'、'.join(names)}")

    extra = []
    if roster.get("pets"):
        extra.append(f"奇波 {roster['pets']}")
    if roster.get("petHandbook"):
        extra.append(f"奇波图鉴 {roster['petHandbook']}")
    if roster.get("achievements"):
        extra.append(f"成就 {roster['achievements']}")
    if extra:
        lines.append("、".join(extra))
    pools = [p for p in (roster.get("pools") or []) if int(p.get("drawCount") or 0) > 0]
    if pools:
        lines.append("卡池水位：" + "，".join(f"{p.get('poolName') or '池#' + str(p.get('poolId'))} {p.get('drawCount')} 抽" for p in pools))
    return "\n".join(lines)


def render_tool_help(prefix: str, has_tool: bool = True) -> str:
    head = (
        "【蓝色星原 · 抽卡数据导出】"
        if has_tool
        else "【蓝色星原 · 抽卡数据导出】\n（采集器暂未上传到服务器，请联系主人）"
    )
    lines = [
        head,
        "",
        "① 把我上面发的压缩包解压到电脑任意位置",
        "   （不要直接在压缩包里双击里面的文件）",
        "② 双击「一键同步.bat」，等它跑完（约 10 秒）",
        "   只读取你本机游戏客户端的登录信息，不会上传任何东西",
        "③ 桌面会生成「LanYuan抽卡数据.json」",
        "④ 把这个 json 文件拖进群里发给我，自动入库",
        f"⑤ 发「{prefix}抽卡统计」「{prefix}我的角色」看图片卡",
        "",
        "· 电脑要先装过《蓝色星原：旅谣》官方客户端并登录过一次",
        "· 导出时请先关闭游戏",
    ]
    if not has_tool:
        lines.append("· 没收到压缩包可以发「" + prefix + "抽卡工具」重发")
    return "\n".join(lines)


def render_bind_help(prefix: str, code: str) -> str:
    return "\n".join(
        [
            f"采集码：{code}（10 分钟内有效，只输这一次）；",
            "",
            "【手机党·最省事】",
            f"① 发送「{prefix}抽卡工具」获取下载链接，下载对应的手机 apk 应用",
            "② 在 APP 里「获取最新抽卡记录」，采集完把上面 6 位数字填进去",
            "③ 点「上传到机器人」，看到成功就行",
            "",
            "【电脑党】",
            f"① 发送「{prefix}抽卡工具」获取下载链接，下载好后放到桌面",
            "② 双击它，把上面 6 位数字粘进去，回车",
            "   第一次会自动下载运行组件（约 33MB），之后不再下载",
            "",
            "然后回群里发：",
            f"· 「{prefix}抽卡统计」",
            f"· 「{prefix}我的角色」",
            "",
            "· 电脑采集要先装过官方客户端并登录过一次，同步前关掉游戏",
        ]
    )


def render_help(prefix: str) -> str:
    return "\n".join(
        [
            "【蓝色星原：抽卡与角色数据】",
            f"{prefix}抽卡绑定      拿 6 位采集码 + 手机/电脑两种用法",
            f"{prefix}抽卡工具      拿手机 APP / 电脑脚本的下载链接",
            f"{prefix}抽卡统计      图片卡：官网立绘横幅 + 总抽/出金/各池/五星抽数墙",
            f"{prefix}抽卡记录 [N]  图片卡：最近 N 条十连明细（可带池子名筛选）",
            f"{prefix}我的角色 [名] 图片卡：角色墙（官网头像+立绘）/ 单角色详情",
            f"{prefix}欧非排行      本群欧非榜（按平均出金）",
            f"{prefix}抽卡解绑      解除当前 QQ 与游戏号的绑定",
            f"{prefix}抽卡删除      删除本机已同步的抽卡与角色数据",
            "",
            "统计/记录/角色/排行都是图片卡，前缀默认 ly",
        ]
    )


_FEELS: list[tuple[float, str, str]] = [
    (40.0, "欧皇", "eu"),
    (60.0, "小欧", "eu"),
    (75.0, "正常", "normal"),
    (90.0, "小非", "non"),
    (10**9, "非酋", "non"),
]


def rank_rows(entries: list[dict[str, Any]], limit: int = 15) -> list[dict[str, Any]]:
    """把 [{payload}] 转成欧非榜行：平均出金越少越欧，无金者垫底。"""
    rows: list[dict[str, Any]] = []
    for item in entries:
        payload = item.get("payload") or {}
        stats = stats_of(payload)
        if not stats["records"]:
            continue
        player = payload.get("player") or {}
        name = str(player.get("name") or item.get("nickname") or "神秘旅行者")
        if stats["ssr"] and stats["ssrCost"]:
            cost = float(stats["ssrCost"])
            feel, feel_class = next((label, cls) for limit_v, label, cls in _FEELS if cost <= limit_v)
            cost_text = f"{cost:g}"
        else:
            cost = 10**9
            feel, feel_class = "无金", "non"
            cost_text = "—"
        rows.append(
            {
                "name": name,
                "uid": player.get("uid") or (payload.get("gacha") or {}).get("uid") or "?",
                "pulls": stats["pulls"],
                "ssr": stats["ssr"],
                "sr": stats["sr"],
                "ssrCost": cost_text,
                "feel": feel,
                "feelClass": feel_class,
                "_sort": cost,
            }
        )
    rows.sort(key=lambda r: (r["_sort"], -r["pulls"]))
    for idx, row in enumerate(rows, start=1):
        row["rank"] = idx
    return rows[:limit]
