# LanYuanUID

<p align="center">
  <img src="ICON.png" width="160" height="160" alt="LanYuanUID">
</p>

<h1 align="center">蓝原图鉴 · LanYuanUID</h1>

<p align="center">《蓝色星原：旅谣》图鉴插件，移植自 <a href="https://github.com/ZyeAlex/yoyo-plugin">ZyeAlex/yoyo-plugin</a>，数据源 BWIKI。</p>

<p align="center">命令前缀 <code>ly</code></p>

## 丨功能

| 命令 | 说明 |
| --- | --- |
| `ly角色图鉴` | 全部角色一览（稀有度 → 编号排序） |
| `ly奇波图鉴` | 全部奇波一览，带属性与战斗标签 |
| `ly灵子图鉴` | 全部灵子一览 |
| `ly物品图鉴` / `ly物品图鉴3` | 物品列表，每页 300 条，可翻页 |
| `ly装备图鉴` | 装备一览 |
| `ly套装图鉴` | 奇波套装的套装效果与组成 |
| `ly寒悠悠图鉴` | 角色详情（介绍 + 技能） |
| `ly寒悠悠技能` / `星赐` / `语音` | 单独查看某一部分 |
| `ly寒悠悠专武` | 该角色的专属灵子（多个时一图一卡） |
| `ly迅狼图鉴` | 奇波详情（技能、成长链、种族信息） |
| `ly灵子名图鉴` / `ly物品名图鉴` / `ly装备名图鉴` | 对应条目详情，名称会按角色 → 奇波 → 灵子 → 物品 → 装备的顺序查 |
| `ly寒悠悠图片` / `ly寒悠悠图片列表` | 随机一张 / 列出该角色所有图片 |
| `ly上传寒悠悠图片` | 引用一条带图消息后发送，批量入库（需要权限） |
| `ly删除寒悠悠图片1` | 按列表序号删除，可写 `1,2,3` |
| `ly寒悠悠设置别名小姨妈` | 设置可触发的别名 |
| `ly寒悠悠删除别名小姨妈` | 删除别名 |
| `ly寒悠悠别名` | 查看别名卡片 |
| `ly抽卡绑定` / `ly抽卡工具` | 抽卡记录与角色数据的采集、上传（见下方专节） |
| `ly抽卡统计` / `ly抽卡记录` / `ly我的角色` / `ly欧非排行` | 抽卡与角色的图片卡 |
| `ly帮助` | 帮助图 |
| `ly更新图鉴数据` | 从 BWIKI 全量刷新（主人） |
| `ly图鉴状态` | 数据量、缓存与自动更新状态（主人） |

`ly寒悠悠图鉴` 与 `ly寒悠悠技能` 之外，任意 `ly` 前缀的叫法都支持别名命中。

## 丨安装

插件目录放进 core 的 `gsuid_core/plugins/` 下，重启 core 即可。首次查询会自动从 BWIKI 拉取全部图鉴数据（约 1 分钟），
之后从 `data/LanYuanUID/data/*.json` 读取缓存，并按 `自动更新间隔` 定时刷新。

渲染依赖 playwright 的 chromium。core 所在机器上需要先装好浏览器：

```sh
uv run playwright install chromium
```

没装浏览器时命令会提示渲染失败，其余数据相关功能不受影响。

## 丨配置

WebConsole → 插件配置 → 蓝原图鉴：

| 配置 | 默认 | 说明 |
| --- | --- | --- |
| 图鉴数据源 | `https://wiki.biligame.com/ap/` | BWIKI 站点根地址 |
| 自动更新间隔 | `168` | 小时；`0` 关闭自动更新 |
| 上传图片大小上限 | `10` | MB |
| 上传/删除图片所需权限 | `6` / `6` | 数值越小权限越高 |
| 渲染并发 / 缩放 | `2` / `1` | chromium 同时渲染数、出图倍率 |
| 图片缓存时长 | `72` | 小时；图鉴图按模板 + 数据缓存 |

## 丨目录

```
LanYuanUID/
├── lanyuan_wiki/      # BWIKI 拉取、wikitext 解析、规范化、磁盘缓存
├── lanyuan_render/    # Jinja2 模板上下文 + chromium 截图 + 出图缓存
├── lanyuan_atlas/     # 列表页、详情页、专属灵子
├── lanyuan_hero/      # 技能 / 星赐 / 语音 / 别名
├── lanyuan_img/       # 角色图片库
├── lanyuan_gacha/     # 抽卡记录 / 角色数据：绑定码、上传接口、图片卡、采集器模板
├── lanyuan_admin/     # 帮助、刷新、状态、启停钩子
└── utils/             # 资源路径与话术
resources/             # 上游 CSS / 字体 / 稀有度底图与 Jinja2 页面模板
```

## 丨与上游的差异

- 改用 Jinja2 + chromium 渲染，图标按需从 BWIKI 缓存到 `data/LanYuanUID/ui`，缺图自动退化到占位图。
- 数据解析按当前 BWIKI 实际字段重写：装备副属性读 `词条N`，主属性读 `主属性N初始/满级`，
  套装的「档位」按部位（武器 / 上装 / 下装 / 耳环 / 戒指）分组，装备套装效果取自「装备一览」的表格。
- 未移植：群聊钓鱼 / AI 聊天大脑、签到、面板与 UID 登录、插件自更新、网页面板与表情包。
  当前 BWIKI 角色模板里没有语音字段，`lyXXX语音` 会显示暂无收录。
  抽卡记录与角色数据改由自建采集器（azur-station）提供，见下节。

## 丨抽卡记录与角色数据

游戏官方没有开放抽卡查询接口，本插件采用「本机采集 + 上传」的方式，全程面向小白。**手机和电脑两条路都通**，两条路的入口都是：

1. 群里发 `ly抽卡绑定` → 机器人回 **6 位采集码**（10 分钟内有效，只输这一次）
2. 群里发 `ly抽卡工具` → 机器人回**两条下载链接**：安卓 APP 与 2KB 的电脑 bat
3. 采集完（APP / 脚本里填采集码 → 上传），看到「已上传 / 成功」
4. 回群里发 `ly抽卡统计` / `ly我的角色` 出**图片卡**

### 手机：蓝色星原小助手（推荐，安卓手机）

发 `ly抽卡工具` 拿 **`LanYuanGacha-0.1.16-arm64.apk`** 的下载链接（主人也可以直接发群文件）：

1. 下载安装 APP（装过原版小助手的要先卸载）
2. 打开 APP → 「获取最新抽卡记录」→ 按提示退出游戏、允许 VPN、回到游戏正常登录，
   APP 会自动读完抽卡历史
3. 采集完成后，APP 首页多出来的「上传到我的机器人」面板里填 **6 位采集码** → 点上传
4. 回群里发 `ly抽卡统计` / `ly我的角色` 出**图片卡**

> 这个 APK 是把《蓝色星原小助手》0.1.16 改成指向本插件：内嵌前端追加了上传面板，
> `account_api_origin`、CSP 都换成了本插件地址，导出 JSON 仍然可用。
> 因为签名换了，装之前要先卸载原来的小助手。

### 电脑：一键同步脚本

1. 发 `ly抽卡工具` 拿 **2KB 的 bat**（`LanYuanGachaSync_online.bat`）的下载链接，下载后放到桌面
2. 双击它 → 粘贴 **6 位采集码** → 回车；首次自动下载运行组件（约 33MB）到 `%TEMP%\LanYuanGachaSync`，之后复用
3. 看到「已上传」后，回群里发 `ly抽卡统计` / `ly我的角色` 出**图片卡**
4. 电脑采集要先装过官方客户端并登录过一次，同步前关掉游戏

> 地址出现在哪里：`ly抽卡工具` 回 `…/lanyuan/gacha/download/apk` 与 `…/lanyuan/gacha/download/bat`，
> bat 文件里也写着服务地址（`LANYUAN_PUBLIC_BASE` 可改）。想完全不出现地址就把群文件换成
> 「离线导出包」，用户跑完把 json 拖回群即可（此时 `ly抽卡绑定` 会自动退化成写入文件的说明）。

| 指令 | 说明 |
| --- | --- |
| `ly抽卡绑定` | 拿绑定码 + 手机 APP / 电脑脚本的用法 |
| `ly抽卡工具` | 回**两条下载链接**：手机 APP（`/lanyuan/gacha/download/apk`）与电脑脚本（`/lanyuan/gacha/download/bat`），不发文件 |
| `ly抽卡统计` | 图片卡：官网立绘横幅 + 总抽/五星/四星/平均出金 + 卡池统计 + 五星抽数墙 + 最近十连 |
| `ly抽卡记录 [N] [池名]` | 图片卡：最近 N 条明细（默认 5，可带卡池名筛选） |
| `ly我的角色 [名]` | 图片卡：角色墙（官网圆头像 + 立绘 + 属性角标），或单角色详情（立绘 + 属性/职业/阵营 + 数值） |
| `ly欧非排行` | 图片卡：本群欧非榜，按平均出金升序（私聊=全服） |
| `ly抽卡解绑` / `ly抽卡删除` | 解除绑定 / 删除本机存档 |
| `ly抽卡帮助` | 完整用法 |

图片卡的素材：官方站（`azurpromilia.manjuu.com`）的角色头像 / 阵营徽记 / 场景立绘 / 属性与职业图标 / 白色 LOGO
抓下来放在 `resources/ap/`（`index.json` 记录名字到文件的对应），角色大立绘仍走 BWIKI 的
`tex_icon_hero_get_*` 与 `tex_icon_hero_m_*`，由渲染引擎按需缓存到 `data/LanYuanUID/ui/`。
官网没公开的角色自动只留 BWIKI 那部分，不会渲染失败。

接口与部署：

- 上传：`POST /lanyuan/gacha/ingest`（兼容 `/api/ingest`），返回 `{ok, uid, inserted}`
  - 原生 payload（`player` + `gacha.types`）直接入库
  - 手机采集 APP 的 `format=lsxy-gacha` 文档自动转换（`lanyuan_gacha/adapter.py`）
- 健康检查：`GET /lanyuan/gacha/health`，返回已入库的 uid 数
- 下载：`GET /lanyuan/gacha/download/apk`（手机 APP）、`GET /lanyuan/gacha/download/bat`（按配置动态生成的 2KB 脚本）、
  `GET /lanyuan/gacha/download`（内置运行环境的一键包）
- 对外地址：`LANYUAN_PUBLIC_BASE` 优先，没配就按 core 的 `HOST` / `PORT` 拼；`LANYUAN_GACHA_TOKEN` 设置了就校验上传口令
- 手机 APP 的 `/api/client/version/check`、`/api/client/update-events` 返回「无更新」，避免客户端提示升级
- 采集器与用户数据都放在 `data/LanYuanUID/gacha/`（APK / 一键包 / 脚本 / 各 uid 的抽卡与角色存档）

## 丨其他

- 本项目仅供学习使用，请勿用于商业用途
- 数据与图片版权归《蓝色星原：旅谣》官方及 BWIKI 贡献者所有
- [GPL-3.0 License](LICENSE)
