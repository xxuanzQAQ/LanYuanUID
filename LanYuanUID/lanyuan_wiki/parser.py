"""wikitext 解析：模板参数、技能描述富文本、稀有度、列表切分。与 yoyo-plugin 的解析规则一致。"""

import re

_TAG_RE = re.compile(r"<[^>]+>")
_BR_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
_P_RE = re.compile(r"</(?:p|div)>", re.IGNORECASE)
_BLANK_RE = re.compile(r"\n{3,}")
_COLOR_TAG_RE = re.compile(r"<color=([#a-zA-Z0-9]+)>", re.IGNORECASE)
_COLOR_CLOSE_RE = re.compile(r"</color>", re.IGNORECASE)
_SPAN_RE = re.compile(r"<\s*span([^>]*)>", re.IGNORECASE)
_SPAN_COLOR_RE = re.compile(r"color:\s*(#[a-fA-F0-9]+)", re.IGNORECASE)
_KEEP_TAG_RE = re.compile(r"<(?!\/?(?:span|br)\b)[^>]+>", re.IGNORECASE)
_STYLE_BREAK_RE = re.compile(r"\n\s*(?=style=\"color:)")
_PLACEHOLDER_RE = re.compile(r"\{(\d+)\}")


def strip_html(text: str = "") -> str:
    out = _BR_RE.sub("\n", str(text))
    out = _P_RE.sub("\n", out)
    out = _TAG_RE.sub("", out)
    return _BLANK_RE.sub("\n\n", out).strip()


def parse_rich_text(text: str = "") -> str:
    """保留 <span style=color> / <br> 的高亮富文本，其余标签一律剥掉，防止注入到渲染页。"""
    out = str(text).replace("\r\n", "\n")
    out = _COLOR_TAG_RE.sub(r'<span style="color:\1">', out)
    out = _COLOR_CLOSE_RE.sub("</span>", out)
    out = _SPAN_RE.sub(lambda m: _keep_color(m.group(1)), out)
    out = _BR_RE.sub("<br/>", out)
    out = _KEEP_TAG_RE.sub("", out)
    out = _STYLE_BREAK_RE.sub(" ", out)
    return out.replace("\n", "").strip()


def _keep_color(attrs: str) -> str:
    match = _SPAN_COLOR_RE.search(attrs)
    if match is None:
        return ""
    return f'<span style="color:{match.group(1)}">'


def fill_skill_template(template: str = "", values: list[str] | None = None) -> str:
    vals = values or []

    def _sub(match: re.Match[str]) -> str:
        idx = int(match.group(1))
        return vals[idx] if idx < len(vals) else match.group(0)

    return _PLACEHOLDER_RE.sub(_sub, str(template))


def build_skill_desc_html(template: str = "", max_level: list[str] | None = None) -> str:
    if not template:
        return ""
    return parse_rich_text(fill_skill_template(template, max_level))


def parse_template(wikitext: str, template_name: str) -> dict[str, str]:
    escaped = re.escape(template_name)
    reg = re.compile(r"\{\{" + escaped + r"\s*([\s\S]*?)\}\}", re.IGNORECASE)
    match = reg.search(wikitext)
    if match is None:
        return {}
    params: dict[str, str] = {}
    for line in match.group(1).split("\n"):
        kv = re.match(r"^\|([^=]+)=(.*)$", line)
        if kv is not None:
            params[kv.group(1).strip()] = kv.group(2).strip()
    return params


def parse_rarity_stars(rarity: str = "") -> int:
    raw = str(rarity).strip()
    digit = re.search(r"(\d+)星", raw)
    if digit is not None:
        return int(digit.group(1))
    upper = raw.upper()
    if "SSR" in upper:
        return 5
    if "SR" in upper:
        return 4
    if upper == "R":
        return 3
    return 0


def rarity_class(stars: int) -> int:
    if stars >= 5:
        return 4
    if stars >= 4:
        return 3
    if stars >= 3:
        return 2
    if stars >= 2:
        return 1
    return 0


def split_list(text: str = "", sep: str = r"[,、]") -> list[str]:
    return [s.strip() for s in re.split(sep, str(text)) if s.strip()]


def split_levels(text: str = "") -> list[list[str]]:
    return [[v.strip() for v in level.split(",")] for level in str(text).split("/")]
