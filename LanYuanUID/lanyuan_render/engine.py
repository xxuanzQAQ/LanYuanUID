"""模板渲染：Jinja2 出 HTML，chromium 截图出图，图标按需从 BWIKI 缓存到本地。"""

import asyncio
from collections.abc import Iterable
from io import BytesIO
from pathlib import Path
import re
import time

import aiofiles
from gsuid_core.logger import logger
from gsuid_core.pool import to_thread
import httpx
from jinja2 import Environment, FileSystemLoader, select_autoescape
from PIL import Image
from playwright.async_api import Browser, Playwright, async_playwright

from ..lanyuan_config.lanyuan_config import cfg_int
from ..lanyuan_wiki.client import USER_AGENT, wiki_image_urls
from ..utils.resource.RESOURCE_PATH import CACHE_PATH, MAIN_PATH, RES_DIR

UI_PATH = MAIN_PATH / "ui"
PAGE_PATH = CACHE_PATH / "pages"
RENDER_PATH = CACHE_PATH / "render"
PLACEHOLDER = RES_DIR / "common" / "hero" / "icon.png"
PAGE_WIDTH = 830
UI_SCHEME = "ui://"
_UI_NAME_RE = re.compile(r"ui://([^\"'\s)]+)")
_ICON_RE = re.compile(r"^(tex_[A-Za-z0-9_]+\.(?:png|jpe?g|gif))$")

for _p in (UI_PATH, PAGE_PATH, RENDER_PATH):
    _p.mkdir(parents=True, exist_ok=True)

_ENV = Environment(
    loader=FileSystemLoader(str(RES_DIR)),
    autoescape=select_autoescape(["html"]),
    trim_blocks=False,
    lstrip_blocks=False,
)


def res_uri(rel: str) -> str:
    return (RES_DIR / rel).as_uri()


def fixture_uri(path: Path) -> str:
    return path.as_uri()


def base_context() -> dict[str, object]:
    return {
        "RES": RES_DIR.as_uri(),
        "AP": (RES_DIR / "ap").as_uri(),
        "UI": UI_SCHEME,
        "LOGO": res_uri("common/theme/logo_c.png"),
        "BG": res_uri("common/pet/background.png"),
    }


# ── 图标缓存 ──
async def _download_icons(names: list[str]) -> None:
    urls = await wiki_image_urls(names)
    if not urls:
        return
    semaphore = asyncio.Semaphore(8)
    timeout = httpx.Timeout(20.0, connect=10.0)

    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:

        async def _one(name: str, url: str) -> None:
            async with semaphore:
                resp = await client.get(url)
                if resp.status_code != 200:
                    return
                async with aiofiles.open(UI_PATH / name, "wb") as f:
                    await f.write(resp.content)

        await asyncio.gather(*(_one(name, url) for name, url in urls.items()))


def _clean_name(raw: str) -> str:
    return raw.strip().lstrip("/")


async def ensure_icons(names: Iterable[str]) -> None:
    missing = [
        n for n in (raw.strip().lstrip("/") for raw in names) if _ICON_RE.match(n) and not (UI_PATH / n).exists()
    ]
    if not missing:
        return
    try:
        await _download_icons(missing)
    except (httpx.HTTPError, OSError):
        logger.warning(f"[蓝原图鉴] {len(missing)} 个图标下载失败，本次用占位图渲染")


def _replace_ui(html: str) -> str:
    placeholder = PLACEHOLDER.as_uri()
    base = UI_PATH.as_uri()

    def _sub(match: re.Match[str]) -> str:
        name = _clean_name(match.group(1))
        if (UI_PATH / name).exists():
            return f"{base}/{name}"
        return placeholder

    return _UI_NAME_RE.sub(_sub, html)


async def _prepare_html(template: str, context: dict[str, object]) -> str:
    html = _ENV.get_template(template).render(**context)
    await ensure_icons(_UI_NAME_RE.findall(html))
    return _replace_ui(html)


# ── 浏览器 ──
_playwright: Playwright | None = None
_browser: Browser | None = None
_browser_lock = asyncio.Lock()
_render_semaphore: asyncio.Semaphore | None = None
_semaphore_size = 0


def _semaphore() -> asyncio.Semaphore:
    global _render_semaphore, _semaphore_size
    size = max(1, min(8, cfg_int("render_workers") or 2))
    if _render_semaphore is None or size != _semaphore_size:
        _render_semaphore = asyncio.Semaphore(size)
        _semaphore_size = size
    return _render_semaphore


async def _get_browser() -> Browser:
    global _playwright, _browser
    async with _browser_lock:
        if _browser is not None and _browser.is_connected():
            return _browser
        _playwright = await async_playwright().start()
        _browser = await _playwright.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--font-render-hinting=none"],
        )
        return _browser


async def shutdown() -> None:
    global _playwright, _browser
    if _browser is not None:
        await _browser.close()
        _browser = None
    if _playwright is not None:
        await _playwright.stop()
        _playwright = None


async def _shoot(html: str) -> bytes:
    page_file = PAGE_PATH / f"page-{int(time.time() * 1000)}.html"
    async with aiofiles.open(page_file, "w", encoding="utf-8") as f:
        await f.write(html)
    scale = max(1, min(3, cfg_int("render_scale") or 1))
    browser = await _get_browser()
    context = await browser.new_context(
        viewport={"width": PAGE_WIDTH, "height": 900},
        device_scale_factor=scale,
    )
    try:
        page = await context.new_page()
        await page.goto(page_file.as_uri(), wait_until="load")
        await page.wait_for_function(
            "() => Array.from(document.images).every(img => img.complete) && document.fonts.status === 'loaded'",
            timeout=20000,
        )
        # 视口高度固定 900，短页面 full_page 会留下大片底色；按 body 真实高度再裁一刀。
        height = await page.evaluate("() => Math.ceil(document.body.scrollHeight)")
        height = max(160, min(int(height or 0), 12000))
        png = await page.screenshot(type="png", full_page=True)
    finally:
        await context.close()
        page_file.unlink(missing_ok=True)
    with Image.open(BytesIO(png)) as img:
        keep = min(img.height, height * scale)
        if keep < img.height - 2:
            out = BytesIO()
            img.crop((0, 0, img.width, keep)).save(out, format="PNG")
            return out.getvalue()
    return png


@to_thread
def _encode_jpeg(png: bytes) -> bytes:
    with Image.open(BytesIO(png)) as img:
        rgb = img.convert("RGB")
        buf = BytesIO()
        rgb.save(buf, format="JPEG", quality=92, optimize=True)
        return buf.getvalue()


# ── 缓存 ──
def _cache_file(key: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", key)
    return RENDER_PATH / f"{safe}.jpg"


def _read_cache(key: str) -> bytes | None:
    path = _cache_file(key)
    if not path.exists():
        return None
    hours = max(1, cfg_int("cache_hours") or 72)
    if time.time() - path.stat().st_mtime > hours * 3600:
        return None
    try:
        return path.read_bytes()
    except OSError:
        return None


async def _write_cache(key: str, data: bytes) -> None:
    async with aiofiles.open(_cache_file(key), "wb") as f:
        await f.write(data)


def clear_cache() -> None:
    for child in RENDER_PATH.glob("*.jpg"):
        child.unlink(missing_ok=True)


# ── 对外入口 ──
async def render_page(template: str, context: dict[str, object], cache_key: str = "") -> bytes:
    if cache_key:
        cached = _read_cache(cache_key)
        if cached is not None:
            return cached
    async with _semaphore():
        html = await _prepare_html(template, context)
        png = await _shoot(html)
        data = await _encode_jpeg(png)
    if cache_key:
        await _write_cache(cache_key, data)
    return data


def count_ui_cache() -> int:
    return sum(1 for _ in UI_PATH.glob("*.png"))


def cache_size_mb() -> float:
    total = sum(f.stat().st_size for f in RENDER_PATH.glob("*.jpg") if f.is_file())
    return round(total / 1024 / 1024, 1)


__all__ = [
    "base_context",
    "cache_size_mb",
    "clear_cache",
    "count_ui_cache",
    "fixture_uri",
    "render_page",
    "res_uri",
    "shutdown",
]
