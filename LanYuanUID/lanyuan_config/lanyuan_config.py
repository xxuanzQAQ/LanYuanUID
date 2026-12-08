from gsuid_core.utils.plugins_config.gs_config import StringConfig
from gsuid_core.utils.plugins_config.models import (
    GSC,
    GsBoolConfig,
    GsDivider,
    GsIntConfig,
    GsStrConfig,
)

from ..utils.resource.RESOURCE_PATH import MAIN_PATH

CONFIG_DEFAULT: dict[str, GSC] = {
    "wiki_base": GsStrConfig(
        title="图鉴数据源",
        desc="蓝色星原 BWIKI 的站点地址，一般无需修改",
        data="https://wiki.biligame.com/ap/",
    ),
    "auto_update_hours": GsIntConfig(
        title="自动更新间隔",
        desc="启动后每隔多少小时在后台刷新一次图鉴数据，填 0 关闭",
        data=168,
        max_value=8760,
    ),
    "img_max_size": GsIntConfig(
        title="图片上传上限",
        desc="单张角色图片允许的最大体积（MB）",
        data=10,
        max_value=50,
    ),
    "img_up_pm": GsIntConfig(
        title="上传图片权限",
        desc="6 所有人可上传；3 仅群管及以上；0 仅主人",
        data=6,
        max_value=6,
    ),
    "img_del_pm": GsIntConfig(
        title="删除图片权限",
        desc="6 所有人可删除；3 仅群管及以上；0 仅主人",
        data=6,
        max_value=6,
    ),
    "split": GsDivider(title="渲染", desc="", data="渲染"),
    "render_workers": GsIntConfig(
        title="同时渲染数量",
        desc="同时进行的页面渲染任务上限，过高会吃内存",
        data=2,
        max_value=8,
    ),
    "render_scale": GsIntConfig(
        title="渲染清晰度倍数",
        desc="1 为标准清晰度，2 为高清（图片体积约翻倍）",
        data=1,
        max_value=3,
    ),
    "render_timeout": GsIntConfig(
        title="单张渲染超时",
        desc="页面渲染最长等待秒数，超时返回文字提示",
        data=60,
        max_value=180,
    ),
    "cache_hours": GsIntConfig(
        title="图片缓存有效期",
        desc="图鉴图片缓存多少小时后失效，刷新数据时会全部清空",
        data=72,
        max_value=720,
    ),
}

lanyuan_config = StringConfig("蓝原图鉴", MAIN_PATH / "config.json", CONFIG_DEFAULT)


def cfg_str(key: str) -> str:
    config = lanyuan_config.get_config(key)
    if isinstance(config, GsStrConfig):
        return config.data
    return ""


def cfg_int(key: str) -> int:
    config = lanyuan_config.get_config(key)
    if isinstance(config, GsIntConfig):
        return config.data
    return 0


def cfg_bool(key: str) -> bool:
    config = lanyuan_config.get_config(key)
    if isinstance(config, GsBoolConfig):
        return config.data
    return False


def cfg_pm(key: str) -> tuple[int, str]:
    pm = max(0, min(6, cfg_int(key)))
    return pm, str(pm)
