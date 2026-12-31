# -*- coding: utf-8 -*-
"""图形界面入口：只打开纯局部新版 Qt 前台。

旧版逐拍细胞画布和旧 ``跑起来.py`` 子进程链已移除。
"""
import qt_app


if __name__ == "__main__":
    qt_app.main()
