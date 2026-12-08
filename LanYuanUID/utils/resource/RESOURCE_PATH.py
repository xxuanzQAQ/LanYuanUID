from pathlib import Path

from gsuid_core.data_store import get_res_path

PLUGIN_ROOT = Path(__file__).parent.parent.parent.parent
RES_DIR = PLUGIN_ROOT / "resources"

MAIN_PATH = get_res_path("LanYuanUID")
DATA_PATH = MAIN_PATH / "data"
CACHE_PATH = MAIN_PATH / "cache"
RENDER_CACHE_PATH = CACHE_PATH / "render"
HERO_IMG_PATH = MAIN_PATH / "hero_img"
GUIDE_PATH = MAIN_PATH / "guide"
LOG_PATH = MAIN_PATH / "logs"

for _p in (MAIN_PATH, DATA_PATH, CACHE_PATH, RENDER_CACHE_PATH, HERO_IMG_PATH, GUIDE_PATH, LOG_PATH):
    _p.mkdir(parents=True, exist_ok=True)
