# -*- coding: utf-8 -*-
"""纯局部新版客户端入口。

默认打开当前 Qt 前台；``--serve`` 只启动当前接口总线。
旧 Tk 细胞训练界面已移除，不再提供第二套运行或训练链。
"""
import os
import sys


def main():
    if "--serve" in sys.argv:
        import importlib.util
        src = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        spec = importlib.util.spec_from_file_location(
            "bus_service", os.path.join(src, "接口总线服务.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.serve(int(os.environ.get("XIAOMOXING_PORT") or 8765))
        return
    import qt_app
    qt_app.main()


if __name__ == "__main__":
    main()
