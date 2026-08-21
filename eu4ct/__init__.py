"""EU4 Casualties Table 主包

模块布局：
    eu4ct.paths           资源路径解析（兼容源码运行与 Nuitka 编译运行）
    eu4ct.window          pywebview 窗口创建与启动
    eu4ct.api             前后端 API 桥接层
    eu4ct.installer       EU4 游戏资源安装逻辑
    eu4ct.core            存档解析与数据分析
    eu4ct.render          Markdown 报告 / 地图 / 旗帜渲染
    eu4ct.data            自动生成的静态数据字典
"""

__version__ = '2.0.0'
