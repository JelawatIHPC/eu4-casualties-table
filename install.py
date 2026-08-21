"""EU4 资源文件安装脚本（命令行入口）

用法:
    python install.py <eu4_game_path>

示例:
    python install.py "D:\\Steam\\steamapps\\common\\Europa Universalis IV"
"""

from eu4ct.installer import main

if __name__ == '__main__':
    main()
