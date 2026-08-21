# EU4 Casualties Table

从 Europa Universalis IV 多人存档中提取战争伤亡数据，生成可视化统计报告。

## 功能概览

本项目专为 EU4 多人局复盘与分析设计，提供直观的图形化界面：

### 核心功能

- **战争伤亡统计** — 解析存档中的 `active_war` 与 `previous_war` 数据块，按红方 / 蓝方分栏显示伤亡人数、损耗人数、战斗损失及贡献百分比。活跃战争优先展示，历史战争按伤亡总数排序。
- **活跃战争合并** — 多人局中同一阵营常同时参与多场战争，采用并查集（Union-Find）算法自动识别并合并关联战争。
- **智能玩家识别** — 基于 `was_player=yes` 标识 + `changed_tag_from` 递归演变链，可识别存档时已退出但仍参与战争的玩家国家。
- **动态国家支持** — 自动识别并处理特殊释放扮演国家（TAG 格式为 `E\d{2}`，如 E00、E01 等）。
- **红蓝方切换** — 一键切换攻击方/防守方对应的红/蓝颜色显示，灵活适配不同阵营视角。
- **多套主题** — 提供四套外观主题：雪原行军、狐耳茶会、暗夜指挥、羊皮纸档案。

### 导出功能

- **导出地图** — 以 EU4 的 `provinces.bmp` 为底图，绘制省份占领条纹、战役标记和参战方旗帜，输出为 PNG 图像。
- **导出表格** — 将战损统计表格导出为图片，方便分享到群聊或论坛。

## 界面预览

### 主界面

- 无边框圆角窗口，自定义标题栏
- 左侧：存档信息显示
- 右侧：攻击方/防守方 TAG 列表配置
- 下半部分：战损表实时预览

### 主题切换

- 标题栏右上角药丸形主题按钮
- 四个主题色圆点，当前主题以大圆点高亮显示
- 悬浮显示当前主题名称

### 红蓝方切换

- 预览区上方的切换开关
- 左侧显示"红/蓝"或"蓝/红"文字
- 点击切换后，表格标题、列头、合计行均同步更新

## 环境要求

### 终端用户

直接运行打包好的可执行文件，无需安装任何依赖。

### 开发者

- Python 3.10+
- 依赖库：`pywebview`, `numpy`, `Pillow`, `nuitka`

```bash
pip install pywebview numpy Pillow nuitka
```

## 使用方法

### 1. 首次启动

1. 双击运行 `app.exe`
2. 首次使用会显示安装界面，点击"浏览"选择 EU4 游戏目录（包含 `eu4.exe` 的文件夹）
3. 点击"开始安装"，等待资源文件复制完成
4. 安装完成后自动进入主界面

### 2. 导入存档

1. 点击"选择存档文件"按钮
2. 在文件选择器中选择 `.eu4` 存档文件
3. 存档解析后自动显示存档信息和玩家数量

### 3. 配置 TAG 列表

- **自动填充**：加载存档后，攻击方/防守方列表会自动填充存档中的战争参与方
- **手动添加**：点击列表下方的 `[＋]` 按钮，在弹出的选择器中搜索并添加 TAG
- **删除 TAG**：选中列表中的 TAG，点击 `[－]` 按钮删除
- **调整顺序**：TAG 按战损降序排列，不可手动拖拽

### 4. 切换红蓝方

- 默认：攻击方显示为红色，防守方显示为蓝色
- 点击"红/蓝"开关可交换颜色对应
- 切换后表格中的"红方/蓝方"文字同步更新

### 5. 导出结果

- **导出地图**：生成战场分布地图 PNG
- **导出表格**：生成战损统计表格图片

导出文件保存在存档文件所在目录。

### 6. 切换主题

点击标题栏右上角的主题按钮，循环切换四套主题：

1. 雪原行军（哑光冷白）
2. 狐耳茶会（暖奶油 + 木质棕）
3. 暗夜指挥（深色）
4. 羊皮纸档案（哑光暖白）

主题设置会自动保存，下次启动时恢复。

## 项目结构

```
eu4-casualties-table/
├── app.py                      # 应用入口（Nuitka 编译目标）
├── install.py                  # 资源安装命令行入口
├── eu4ct/                      # 主包
│   ├── paths.py                # 资源路径解析（兼容源码与编译运行）
│   ├── window.py               # pywebview 窗口创建与启动
│   ├── api.py                  # 前后端 API 桥接层
│   ├── installer.py            # EU4 游戏资源安装逻辑
│   ├── core/                   # 核心解析与分析层
│   │   ├── patterns.py         # 预编译正则表达式、名称缓存
│   │   ├── text_encoding.py    # EU4 本地化文本编码转换
│   │   ├── parser.py           # 存档解析：省份、玩家、战争、战役
│   │   └── analyzer.py         # 伤亡数据生成、战争合并
│   ├── render/                 # 渲染层
│   │   ├── report_renderer.py  # Markdown 战损表格生成
│   │   ├── map_renderer.py     # 地图渲染：占领条纹与战役标记
│   │   └── flag_loader.py      # 国家旗帜加载器
│   └── data/                   # 自动生成的静态数据字典（勿手工编辑）
│       ├── tag_names.py        # TAG → 国家中文名
│       ├── prov_names.py       # 省份 ID → 省份中文名
│       ├── tag_to_color.py     # TAG → 国家颜色
│       ├── color_to_prov_id.py # 像素颜色 → 省份 ID
│       ├── prov_id_to_position.py # 省份 ID → 地图坐标
│       ├── prov_terrain.py     # 省份 ID → 地形类型
│       └── unit_type_categories.py # 单位名称 → 兵种分类
├── web/                        # 前端资源
│   ├── index.html              # 主页面结构
│   ├── style.css               # 样式表（含四套主题）
│   ├── app.js                  # 前端交互逻辑
│   └── html2canvas.min.js      # 表格导出图片库
├── scripts/                    # 打包脚本
│   ├── build_windows.ps1       # Windows Nuitka 打包（.bat 为双击入口）
│   └── build_linux.sh          # Linux Nuitka 打包
├── assets/                     # 资源文件目录（首次使用安装）
│   ├── provinces.bmp           # 省份底图
│   ├── heightmap.bmp           # 高度图
│   ├── FlagsTGA.zip            # 国家旗帜素材包
│   └── .installed              # 安装标记文件
└── requirements.txt            # Python 依赖清单
```

## 开发指南

### 运行开发版本

```bash
pip install pywebview numpy Pillow nuitka
python app.py
```

### 打包可执行文件

**Windows**（PowerShell）：

```powershell
# 发布版本（隐藏控制台）
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1

# 调试版本（显示控制台）
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -Debug
```

也可直接双击 `scripts\build_windows.bat`。

**Linux**（bash）：

```bash
bash scripts/build_linux.sh
```

脚本会自动检查并安装 nuitka，执行 Nuitka standalone 编译，并将 `assets/` 复制到产物目录。

打包产物：
- Windows: `dist/app.dist/app.exe`
- Linux: `dist/app.dist/app`

> Linux 下 pywebview 使用 GTK 后端，需先安装系统依赖：
> `sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1 libgirepository1.0-dev gcc`

### 自动发布（CI）

推送任意新 tag 会自动触发 GitHub Actions（`windows-latest`）执行 Nuitka 打包，并创建附带压缩包的 **Draft Release**：

```bash
git tag v1.0.0
git push origin v1.0.0
```

CI 产物不含 `assets/`（该目录需从本地 EU4 游戏安装），最终用户首次启动时在 GUI 中选择游戏目录完成安装即可。

## 常见问题

### Q: 首次启动提示找不到资源文件

首次使用需在 GUI 中选择 EU4 游戏目录进行安装。确保游戏目录包含 `eu4.exe`。

### Q: 存档解析失败

确保输入的 `.eu4` 文件是完整的 EU4 存档（ZIP 格式，内含 `gamestate` 文件）。铁人模式存档和普通存档均可使用。

### Q: 报告中显示 E00、E01 等动态 TAG

这些是特殊释放扮演国家 TAG。程序会自动识别并从存档中提取其国家名称。

### Q: 某位玩家未出现在报告中

该玩家可能未参与任何双方均有玩家参战的战争。程序基于 `was_player=yes` 标识识别玩家，即使存档时玩家已退出游戏也能正确识别。

### Q: 活跃战争的合并逻辑是什么

当多场活跃战争中存在同一玩家国家同时出现在不同阵营时，程序使用并查集（Union-Find）算法自动合并：

- 同阵营方向的战争直接合并
- 跨阵营方向的战争翻转后合并
- 合并后的伤亡数据按规则累加（战损累加、损耗取最大值）

## 许可证

Unlicense
