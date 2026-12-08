"""在线版采集脚本模板：地址不写死，按配置动态生成 bat。"""

from __future__ import annotations

BAT_TEMPLATE = """@echo off
setlocal enabledelayedexpansion
title 蓝色星原 抽卡一键同步
chcp 65001 >nul
set "CORE={CORE}"
set "ZIPURL={ZIPURL}"
set "WORK=%TEMP%\\LanYuanGachaSync"
cls
echo ==================================================
echo    蓝色星原：旅谣 - 抽卡数据一键同步
echo ==================================================
echo.
echo  第 1 步：群里发送「ly抽卡绑定」，拿到 6 位采集码
echo  第 2 步：把 6 位数字输在下面，回车，剩下交给它
echo.
echo  说明：只读取你本机官方客户端的登录态，不碰账号密码
echo        同步前请先关闭游戏
echo.
if not "%~1"=="" (set "CODE=%~1") else (set /p "CODE=请输入 6 位采集码：")
set "CODE=%CODE: =%"
if "%CODE%"=="" goto empty

if exist "%WORK%\\node.exe" goto run

echo.
echo 第一次使用，正在下载运行组件（约 33MB，只有这一次）...
if not exist "%WORK%" mkdir "%WORK%" >nul 2>nul
set "ZIP=%WORK%\\pkg.zip"
where curl.exe >nul 2>nul
if errorlevel 1 goto dl_ps
curl.exe -L --fail -# --retry 2 -o "%ZIP%" "%ZIPURL%"
goto unpack

:dl_ps
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; try {{ Invoke-WebRequest -Uri '%ZIPURL%' -OutFile '%ZIP%' -UseBasicParsing }} catch {{ exit 1 }}"
if errorlevel 1 goto dl_fail

:unpack
if not exist "%ZIP%" goto dl_fail
echo.
echo 正在解压...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath '%ZIP%' -DestinationPath '%WORK%' -Force"
if not exist "%WORK%\\node.exe" goto dl_fail
del /q "%ZIP%" >nul 2>nul

:run
echo.
echo 正在读取本机登录态并拉取抽卡记录，请稍候（约 5-10 秒）...
echo --------------------------------------------------
"%WORK%\\node.exe" "%WORK%\\app\\index.js" --upload %CORE% --code %CODE%
echo --------------------------------------------------
echo.
echo 出现「已上传」就成功了：回群里发 ly抽卡统计 看图片卡
echo 如果提示失败，把上面这段截图发给主人喵~
echo.
pause
exit /b 0

:empty
echo.
echo 没有输入采集码，已退出。
pause
exit /b 1

:dl_fail
echo.
echo 组件下载失败：请检查网络后重试，或找主人要离线整包。
pause
exit /b 1
"""


def render_bat(core: str, zip_url: str) -> bytes:
    """生成 Windows 批处理（UTF-8 无 BOM + CRLF，兼容 chcp 65001）。"""
    text = BAT_TEMPLATE.replace("{CORE}", core.rstrip("/")).replace("{ZIPURL}", zip_url.rstrip("/"))
    text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    return text.encode("utf-8")
