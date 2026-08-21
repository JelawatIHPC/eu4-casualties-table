"""
EU4 活跃战争伤亡统计 - 应用入口

项目定位：
    本项目使用 Python 开发，Nuitka 打包成可执行文件直接交付终端用户使用，
    目标人群为不具备 Python 开发基础的 EU4 玩家。

开发者运行方式：
    pip install pywebview numpy Pillow nuitka
    python app.py

打包命令：
    Windows: powershell -ExecutionPolicy Bypass -File scripts\\build_windows.ps1
    Linux:   bash scripts/build_linux.sh
"""

from eu4ct.window import main

if __name__ == '__main__':
    main()
