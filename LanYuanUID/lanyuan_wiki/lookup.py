"""元素 / 职业 / 阵营 / 奇波标签的图标查表。基础表由 Icon 模块刷新后注入。"""

from .lua import LuaValue
from .models import ElementData, IconRow, TagData

ELEMENT_COLORS: dict[str, str] = {
    "火": "#d25556",
    "风": "#d2915d",
    "地": "#a68b5b",
    "木": "#6fad5e",
    "冰": "#6eb8d4",
    "水": "#5a9fd4",
    "雷": "#9b7bd4",
    "光": "#d4b85a",
    "暗": "#7a5a8a",
    "无": "#888888",
}

KIBO_TAG_ICONS: dict[str, str] = {
    "独猎": "tex_battle_tag_kibo_1.png",
    "侵扰": "tex_battle_tag_kibo_2.png",
    "守护": "tex_battle_tag_kibo_3.png",
}


class _BaseTables:
    def __init__(self) -> None:
        self.element: list[IconRow] = []
        self.groups: list[IconRow] = []
        self.profession: list[IconRow] = []

    def set(self, element: list[IconRow], groups: list[IconRow], profession: list[IconRow]) -> None:
        self.element = element
        self.groups = groups
        self.profession = profession


BASE = _BaseTables()


def _first_icon(row: IconRow | None, index: int = 0) -> str:
    if row is None or index >= len(row["icon"]):
        return ""
    return row["icon"][index]


def lookup_element(name: str) -> ElementData:
    key = name.split(",")[0].split("、")[0].strip()
    found: IconRow | None = None
    for row in BASE.element:
        if row["name"] == key:
            found = row
            break
    return {
        "name": key,
        "id": found["id"] if found is not None else "0",
        "petElem": _first_icon(found, 3),
        "skillElem": _first_icon(found, 0),
        "elementColor": ELEMENT_COLORS.get(key, "#888888"),
    }


def lookup_elements(text: str) -> list[ElementData]:
    parts = [p.strip() for p in text.replace("、", ",").split(",")]
    return [lookup_element(p) for p in parts if p]


def _find(rows: list[IconRow], name: str) -> IconRow | None:
    for row in rows:
        if row["name"] == name:
            return row
    return None


def lookup_profession(name: str) -> IconRow | None:
    return _find(BASE.profession, name)


def lookup_group(name: str) -> IconRow | None:
    if not name:
        return None
    exact = _find(BASE.groups, name)
    if exact is not None:
        return exact
    for row in BASE.groups:
        if row["name"] and (row["name"] in name or name in row["name"]):
            return row
    return None


def lookup_kibo_tag(tag: str) -> TagData:
    return {
        "title": tag,
        "battle": KIBO_TAG_ICONS.get(tag, "tex_battle_tag_kibo_1.png"),
    }


def parse_icon_rows(raw: list[dict[str, LuaValue]]) -> list[IconRow]:
    """把 Lua 模块解析出来的原始列表收敛成 IconRow；缺名字的条目按上游规则丢弃。"""
    rows: list[IconRow] = []
    for item in raw:
        name = item["name"] if "name" in item else ""
        if not isinstance(name, str) or not name:
            continue
        icons_raw = item["icon"] if "icon" in item else None
        icons = [icon for icon in icons_raw if isinstance(icon, str)] if isinstance(icons_raw, list) else []
        row_id = item["id"] if "id" in item else ""
        rows.append(
            {
                "id": str(row_id) if isinstance(row_id, (int, float, str)) else "",
                "name": name,
                "icon": icons,
            }
        )
    return rows
