"""BWIKI（MediaWiki + Semantic MediaWiki）访问层：只做请求与原始返回，不碰业务结构。"""

import asyncio

from gsuid_core.logger import logger
import httpx

from ..lanyuan_config.lanyuan_config import cfg_str
from .models import SmwRow

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
WIKITEXT_BATCH = 50
_RETRY_STATUS = (429, 503, 567)
_TIMEOUT = httpx.Timeout(30.0, connect=10.0)


class WikiError(Exception):
    """BWIKI 返回异常或解析不出结构时抛出，由上层转成用户可见提示。"""


def wiki_origin() -> str:
    base = cfg_str("wiki_base").strip() or "https://wiki.biligame.com/ap/"
    return base if base.endswith("/") else f"{base}/"


def wiki_api() -> str:
    return f"{wiki_origin()}api.php"


def _headers() -> dict[str, str]:
    return {
        "User-Agent": USER_AGENT,
        "Referer": wiki_origin(),
        "Accept": "application/json,text/plain,*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }


async def wiki_json(params: dict[str, str], retries: int = 3) -> dict[str, object]:
    last: Exception | None = None
    async with httpx.AsyncClient(timeout=_TIMEOUT, headers=_headers(), follow_redirects=True) as client:
        for attempt in range(retries):
            if attempt:
                await asyncio.sleep(0.8 * attempt)
            resp = await client.get(wiki_api(), params=params)
            if resp.status_code == 200:
                data = resp.json()
                if not isinstance(data, dict):
                    raise WikiError("图鉴接口返回了非预期数据")
                return data
            last = WikiError(f"图鉴接口返回 HTTP {resp.status_code}")
            if resp.status_code not in _RETRY_STATUS:
                raise last
    raise last if last is not None else WikiError("图鉴接口请求失败")


def dig(obj: object, *keys: str) -> object:
    """按路径取嵌套字段；任意一层不是 dict 就返回空 dict，交给调用方守卫。"""
    cur: object = obj
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return {}
        cur = cur[key]
    return cur


def as_dict_list(obj: object) -> list[dict[str, object]]:
    if not isinstance(obj, list):
        return []
    return [item for item in obj if isinstance(item, dict)]


async def smw_ask(query: str, limit: int = 50, offset: int = 0) -> dict[str, dict[str, object]]:
    full = query.replace("|limit=", "|nolimit=") if "|limit=" in query else query
    full = f"{full}|limit={limit}"
    if offset:
        full = f"{full}|offset={offset}"
    data = await wiki_json({"action": "ask", "query": full, "format": "json"})
    results = dig(data, "query", "results")
    if not isinstance(results, dict):
        return {}
    return {str(k): v for k, v in results.items() if isinstance(v, dict)}


async def smw_ask_all(query: str, page_size: int = 50) -> list[SmwRow]:
    rows: list[SmwRow] = []
    offset = 0
    while True:
        batch = await smw_ask(query, limit=page_size, offset=offset)
        if not batch:
            break
        for page, row in batch.items():
            printouts = row.get("printouts", {})
            meta: dict[str, str] = {}
            if isinstance(printouts, dict):
                for key, val in printouts.items():
                    meta[str(key)] = first_text(val)
            rows.append(
                {
                    "page": str(row.get("fulltext", page)),
                    "id": meta.get("Id", "") or meta.get("id", ""),
                    "meta": meta,
                }
            )
        if len(batch) < page_size:
            break
        offset += page_size
    return rows


async def category_members(category_title: str, page_size: int = 500) -> list[str]:
    titles: list[str] = []
    cont: str = ""
    while True:
        params = {
            "action": "query",
            "list": "categorymembers",
            "cmtitle": category_title,
            "cmlimit": str(page_size),
            "format": "json",
        }
        if cont:
            params["cmcontinue"] = cont
        data = await wiki_json(params)
        members = as_dict_list(dig(data, "query", "categorymembers"))
        titles.extend(str(item.get("title", "")) for item in members if item.get("title"))
        nxt = dig(data, "continue", "cmcontinue")
        if not isinstance(nxt, str) or not nxt:
            break
        cont = nxt
    return titles


_NS_ALIASES = {"template": "模板", "file": "文件", "module": "模块", "category": "分类", "user": "用户"}


def _title_key(title: str) -> str:
    """英文命名空间前缀会被服务端换成中文，回填时按命名空间别名对齐。"""
    text = title.replace("_", " ").strip()
    if ":" not in text:
        return text.lower()
    prefix, rest = text.split(":", 1)
    canon = _NS_ALIASES.get(prefix.strip().lower(), prefix.strip())
    return f"{canon}:{rest.strip()}".lower()


async def wikitext_batch(titles: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    uniq = [t for t in dict.fromkeys(titles) if t]
    async with httpx.AsyncClient(timeout=_TIMEOUT, headers=_headers(), follow_redirects=True) as client:
        for i in range(0, len(uniq), WIKITEXT_BATCH):
            chunk = uniq[i : i + WIKITEXT_BATCH]
            requested = {_title_key(title): title for title in chunk}
            params = {
                "action": "query",
                "titles": "|".join(chunk),
                "prop": "revisions",
                "rvprop": "content",
                "rvslots": "main",
                "format": "json",
                "formatversion": "2",
            }
            resp = await client.get(wiki_api(), params=params)
            if resp.status_code != 200:
                raise WikiError(f"图鉴页面拉取失败（HTTP {resp.status_code}）")
            data = resp.json()
            for page in as_dict_list(dig(data, "query", "pages")):
                if page.get("missing"):
                    continue
                revisions = as_dict_list(page.get("revisions"))
                content = ""
                if revisions:
                    content = first_text(dig(revisions[0], "slots", "main", "content"))
                canonical = str(page.get("title", ""))
                mapping[canonical] = content
                alias = requested[_title_key(canonical)] if _title_key(canonical) in requested else None
                if alias is not None:
                    mapping[alias] = content
    return mapping


def _file_key(title: str) -> str:
    """MediaWiki 会把首字母大写、下划线转空格，回查时统一成小写空格形式再对齐。"""
    name = title.removeprefix("File:").removeprefix("文件:")
    return name.replace("_", " ").strip().lower()


async def wiki_image_urls(names: list[str]) -> dict[str, str]:
    """批量查 File: 的直链，一次 50 个。按传入名返回，查不到的不会出现在结果里。"""
    found: dict[str, str] = {}
    uniq = [n for n in dict.fromkeys(names) if n]
    wanted = {_file_key(n): n for n in uniq}
    async with httpx.AsyncClient(timeout=_TIMEOUT, headers=_headers(), follow_redirects=True) as client:
        for i in range(0, len(uniq), WIKITEXT_BATCH):
            chunk = uniq[i : i + WIKITEXT_BATCH]
            params = {
                "action": "query",
                "titles": "|".join(f"File:{name}" for name in chunk),
                "prop": "imageinfo",
                "iiprop": "url",
                "format": "json",
                "formatversion": "2",
            }
            resp = await client.get(wiki_api(), params=params)
            if resp.status_code != 200:
                logger.warning(f"[蓝原图鉴] 图片地址查询失败：HTTP {resp.status_code}")
                continue
            data = resp.json()
            for page in as_dict_list(dig(data, "query", "pages")):
                key = _file_key(str(page.get("title", "")))
                if key not in wanted:
                    continue
                infos = as_dict_list(page.get("imageinfo"))
                if not infos:
                    continue
                url = infos[0].get("url")
                if isinstance(url, str) and url:
                    found[wanted[key]] = url
    return found


def first_text(value: object) -> str:
    """SMW printout 可能是字符串、列表或带 fulltext 的对象，统一取一个字符串。"""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else ""
    if isinstance(value, int | float):
        return str(value)
    if isinstance(value, list):
        return first_text(value[0]) if value else ""
    if isinstance(value, dict):
        for key in ("fulltext", "text", "title"):
            inner = value.get(key)
            if isinstance(inner, str):
                return inner
    return ""


def join_meta(value: object, sep: str = "、") -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = [first_text(item) for item in value]
        return sep.join([p for p in parts if p])
    return first_text(value)
