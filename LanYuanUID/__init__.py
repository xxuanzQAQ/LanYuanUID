"""蓝原图鉴：蓝色星原：旅谣的图鉴、角色查询与图片库。"""

from gsuid_core.sv import Plugins

Plugins(
    name="LanYuanUID",
    force_prefix=["ly"],
    allow_empty_prefix=False,
    area="ALL",
    priority=5,
)
