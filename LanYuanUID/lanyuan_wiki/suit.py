"""[蓝原图鉴] 套装 wiki 页不是 infobox，而是模板里的 #switch 分支；单独拆出来解析。

奇波套装写在「Template:装备图鉴/套装」，装备套装的效果只出现在「装备一览」的表格里，
两边合并后才是完整的套装列表。
"""

import re

from .models import SuitDict

SUIT_TEMPLATE = "Template:装备图鉴/套装"
EQUIP_LIST_PAGE = "装备一览"


def _switch_block(wikitext: str, label: str) -> str:
    reg = re.compile(r"\|" + re.escape(label) + r"=\{\{#switch:[\s\S]*?\n([\s\S]*?)\n\}\}")
    match = reg.search(wikitext)
    return match.group(1) if match is not None else ""


def _split_effects(raw: str) -> dict[str, str]:
    parts = re.split(r"<br\s*/?>\s*4件套：", raw)
    effect2 = re.sub(r"^2件套：", "", parts[0]).strip()
    effect4 = parts[1].strip() if len(parts) > 1 else ""
    lines = [f"2件套：{effect2}"] if effect2 else []
    if effect4:
        lines.append(f"4件套：{effect4}")
    return {"effect2": effect2, "effect4": effect4, "skillDesc": "\n".join(lines)}


def parse_suit_template(wikitext: str) -> list[SuitDict]:
    names = {m.group(1): m.group(2).strip() for m in re.finditer(r"\|(\d+)=(.+)", _switch_block(wikitext, "名字"))}
    skills = {
        m.group(1): _split_effects(m.group(2).strip())
        for m in re.finditer(r"\|(\d+)\|[^=]+=(.+)", _switch_block(wikitext, "技能描述"))
    }
    pets = {
        m.group(1): m.group(2).strip() for m in re.finditer(r"\|(\d+)\|[^=]+=(.+)", _switch_block(wikitext, "相关奇波"))
    }
    empty = {"effect2": "", "effect4": "", "skillDesc": ""}
    return [
        {
            "id": int(key),
            "name": name,
            "effect2": skills[key]["effect2"] if key in skills else empty["effect2"],
            "effect4": skills[key]["effect4"] if key in skills else empty["effect4"],
            "skillDesc": skills[key]["skillDesc"] if key in skills else empty["skillDesc"],
            "relatedPet": pets[key] if key in pets else "",
        }
        for key, name in sorted(names.items(), key=lambda kv: int(kv[0]))
    ]


def parse_suit_table(wikitext: str) -> dict[str, dict[str, str]]:
    """「装备一览」里的 套装 / 套装技能 表：`<tr><td>套装名</td><td>2件套…<br>4件套…</td></tr>`。"""
    result: dict[str, dict[str, str]] = {}
    for match in re.finditer(r"<tr[^>]*><td[^>]*>([^<]+)</td><td[^>]*>([\s\S]*?)</td></tr>", wikitext):
        name = match.group(1).strip()
        if not name:
            continue
        body = re.sub(r"<br\s*/?>", "\n", match.group(2))
        body = re.sub(r"<[^>]+>", "", body)
        effect = _split_effects(body.strip())
        if effect["effect2"] or effect["effect4"]:
            result[name] = effect
    return result
