"""
EU4 资源文件安装逻辑

从 EU4 游戏本体复制必要资源文件到项目 assets 目录：
    - map/provinces.bmp   省份底图
    - map/heightmap.bmp   高度图
    - gfx/flags/*.tga     国家旗帜（打包为 FlagsTGA.zip）

命令行用法:
    python install.py <eu4_game_path>

示例:
    python install.py "D:\\Steam\\steamapps\\common\\Europa Universalis IV"
"""

import os
import sys
import shutil
import zipfile


def validate_game_path(game_path):
    """验证游戏路径是否有效（必须包含 eu4.exe）"""
    eu4_exe = os.path.join(game_path, 'eu4.exe')
    if not os.path.exists(eu4_exe):
        print(f"错误: 路径 '{game_path}' 中未找到 eu4.exe")
        print(f"请提供包含 eu4.exe 的EU4游戏根目录路径")
        return False
    return True


def setup_assets_directory(project_dir):
    """创建 assets 目录"""
    assets_dir = os.path.join(project_dir, 'assets')
    if os.path.exists(assets_dir):
        print(f"assets 目录已存在: {assets_dir}")
    else:
        os.makedirs(assets_dir)
        print(f"✓ 已创建 assets 目录: {assets_dir}")
    return assets_dir


def copy_bmp_files(game_path, assets_dir):
    """复制 provinces.bmp 和 heightmap.bmp"""
    map_dir = os.path.join(game_path, 'map')

    # 检查 map 目录是否存在
    if not os.path.exists(map_dir):
        print(f"错误: 未找到 map 目录: {map_dir}")
        return False

    # 复制 provinces.bmp
    provinces_src = os.path.join(map_dir, 'provinces.bmp')
    provinces_dst = os.path.join(assets_dir, 'provinces.bmp')
    if os.path.exists(provinces_src):
        shutil.copy2(provinces_src, provinces_dst)
        print(f"✓ 已复制 provinces.bmp ({os.path.getsize(provinces_dst) / 1024 / 1024:.1f} MB)")
    else:
        print(f"错误: 未找到 provinces.bmp: {provinces_src}")
        return False

    # 复制 heightmap.bmp
    heightmap_src = os.path.join(map_dir, 'heightmap.bmp')
    heightmap_dst = os.path.join(assets_dir, 'heightmap.bmp')
    if os.path.exists(heightmap_src):
        shutil.copy2(heightmap_src, heightmap_dst)
        print(f"✓ 已复制 heightmap.bmp ({os.path.getsize(heightmap_dst) / 1024 / 1024:.1f} MB)")
    else:
        print(f"错误: 未找到 heightmap.bmp: {heightmap_src}")
        return False

    return True


def pack_flags_zip(game_path, assets_dir):
    """将旗帜目录打包成 FlagsTGA.zip"""
    flags_dir = os.path.join(game_path, 'gfx', 'flags')

    # 检查 flags 目录是否存在
    if not os.path.exists(flags_dir):
        print(f"错误: 未找到 flags 目录: {flags_dir}")
        return False

    # 统计 tga 文件数量
    tga_files = [f for f in os.listdir(flags_dir) if f.endswith('.tga')]
    if not tga_files:
        print(f"错误: flags 目录中未找到任何 .tga 文件")
        return False

    print(f"找到 {len(tga_files)} 个旗帜文件...")

    # 打包成 FlagsTGA.zip
    zip_path = os.path.join(assets_dir, 'FlagsTGA.zip')
    print(f"正在打包旗帜文件到 FlagsTGA.zip...")

    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for tga_file in tga_files:
            tga_path = os.path.join(flags_dir, tga_file)
            zf.write(tga_path, tga_file)

    zip_size = os.path.getsize(zip_path) / 1024 / 1024
    print(f"✓ 已创建 FlagsTGA.zip ({zip_size:.1f} MB, 包含 {len(tga_files)} 个旗帜)")

    return True


def create_installed_marker(assets_dir):
    """创建安装标记文件"""
    marker_path = os.path.join(assets_dir, '.installed')
    with open(marker_path, 'w', encoding='utf-8') as f:
        f.write("EU4 资源文件已安装\n")
        f.write("此文件标记项目已完成首次安装配置\n")
    print(f"✓ 已创建安装标记文件: {marker_path}")


def check_already_installed(project_dir):
    """检查是否已经安装"""
    assets_dir = os.path.join(project_dir, 'assets')
    marker_path = os.path.join(assets_dir, '.installed')

    if os.path.exists(marker_path):
        print("=" * 80)
        print("EU4 资源文件已安装")
        print("=" * 80)
        print(f"安装目录: {assets_dir}")

        # 检查文件是否存在
        provinces = os.path.join(assets_dir, 'provinces.bmp')
        heightmap = os.path.join(assets_dir, 'heightmap.bmp')
        flags_zip = os.path.join(assets_dir, 'FlagsTGA.zip')

        print(f"\n已安装的资源文件:")
        if os.path.exists(provinces):
            print(f"  ✓ provinces.bmp ({os.path.getsize(provinces) / 1024 / 1024:.1f} MB)")
        if os.path.exists(heightmap):
            print(f"  ✓ heightmap.bmp ({os.path.getsize(heightmap) / 1024 / 1024:.1f} MB)")
        if os.path.exists(flags_zip):
            print(f"  ✓ FlagsTGA.zip ({os.path.getsize(flags_zip) / 1024 / 1024:.1f} MB)")

        print(f"\n如需重新安装，请删除 {marker_path} 后重新运行此脚本")
        return True
    return False


def main():
    print("=" * 80)
    print("EU4 资源文件安装脚本")
    print("=" * 80)

    project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # 检查是否已安装
    if check_already_installed(project_dir):
        return

    # 检查参数
    if len(sys.argv) < 2:
        print("\n用法: python install.py <eu4_game_path>")
        print("\n示例:")
        print("  python install.py \"D:\\Steam\\steamapps\\common\\Europa Universalis IV\"")
        print("\n请提供包含 eu4.exe 的EU4游戏根目录路径")
        sys.exit(1)

    game_path = sys.argv[1]

    # 验证游戏路径
    print(f"\n验证游戏路径: {game_path}")
    if not validate_game_path(game_path):
        sys.exit(1)

    print(f"✓ 找到 eu4.exe，路径有效")

    # 创建 assets 目录
    print(f"\n创建 assets 目录...")
    assets_dir = setup_assets_directory(project_dir)

    # 复制 BMP 文件
    print(f"\n复制地图文件...")
    if not copy_bmp_files(game_path, assets_dir):
        sys.exit(1)

    # 打包旗帜文件
    print(f"\n打包旗帜文件...")
    if not pack_flags_zip(game_path, assets_dir):
        sys.exit(1)

    # 创建安装标记
    create_installed_marker(assets_dir)

    print("\n" + "=" * 80)
    print("安装完成！")
    print("=" * 80)
    print(f"\n资源文件已安装到: {assets_dir}")
    print(f"\n现在可以启动应用了:")
    print(f"  python app.py")


if __name__ == '__main__':
    main()
