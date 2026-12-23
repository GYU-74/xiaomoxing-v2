@echo off
chcp 65001 >nul
title 小模型 本地版 v1 - 图形界面
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo 没有找到 python。
  echo 请到 python.org 下载安装 Python 3.6 以上版本，
  echo 安装时务必勾选 "Add Python to PATH"，装完重开这个窗口。
  echo.
  pause
  exit /b 1
)

python "点我_图形界面.py"
if errorlevel 1 (
  echo.
  echo 启动失败：多半是缺少 tkinter。
  echo Windows 官方 python.org 安装包自带 tkinter；
  echo 若用 Microsoft Store 版 Python，请改装 python.org 版。
  echo.
  pause
)
