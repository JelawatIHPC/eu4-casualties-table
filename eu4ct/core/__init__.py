"""核心分析与数据层

    patterns       预编译正则表达式、名称缓存、格式化工具
    text_encoding  EU4 本地化文本特殊编码解码
    analyzer       伤亡数据分析与战争合并
    metrics        国家信息表格指标计算与列定义
    cache          用户配置缓存（.cache）

存档读取与全部解析能力统一由模块级 ``eu4ct.parser.SaveParser`` 提供。
"""
