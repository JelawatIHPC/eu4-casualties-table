#!/usr/bin/env bash
# EU4 Casualties Table - Linux Nuitka 打包脚本
#
# 用法（在项目根目录执行）:
#   bash scripts/build_linux.sh              # 标准构建
#   bash scripts/build_linux.sh --skip-assets # 跳过复制 assets
#
# 产物: dist/app.dist/app
#
# 前置系统依赖（Debian/Ubuntu 示例，pywebview GTK 后端）:
#   sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1 libgirepository1.0-dev gcc
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENTRY_FILE="$ROOT_DIR/app.py"
SKIP_ASSETS=0
for arg in "$@"; do
    case "$arg" in
        --skip-assets) SKIP_ASSETS=1 ;;
        *) echo "未知参数: $arg"; exit 1 ;;
    esac
done

echo "======================================================================"
echo "EU4 Casualties Table - Linux 打包 (Nuitka standalone)"
echo "======================================================================"

# --- 检查 Python ---
if ! command -v python3 >/dev/null 2>&1; then
    echo "[错误] 未找到 python3，请先安装 Python 3.10+" >&2
    exit 1
fi
echo "[信息] Python 版本: $(python3 --version 2>&1)"

# --- 检查依赖 ---
if ! python3 -c "import webview, numpy, PIL" >/dev/null 2>&1; then
    echo "[信息] 正在安装运行时依赖..."
    python3 -m pip install -r "$ROOT_DIR/requirements.txt"
fi

if ! python3 -c "import nuitka" >/dev/null 2>&1; then
    echo "[信息] 未安装 nuitka，正在安装..."
    python3 -m pip install nuitka
fi

# --- 编译 ---
echo ""
echo "[信息] 开始编译（首次编译需要较长时间，请耐心等待）..."
echo ""

NUITKA_ARGS=(
    --standalone
    --disable-plugin=pywebview
    --include-package=webview.platforms
    --include-data-dir=web=web
    --assume-yes-for-downloads
    --output-dir=dist
)

# --- 程序图标 ---
if [ -f "$ROOT_DIR/icon.ico" ]; then
    NUITKA_ARGS+=("--linux-icon=$ROOT_DIR/icon.ico")
    echo "[信息] 使用图标: $ROOT_DIR/icon.ico"
else
    echo "[警告] 未找到 icon.ico，产物将不带自定义图标"
fi

cd "$ROOT_DIR"
python3 -m nuitka "${NUITKA_ARGS[@]}" "$ENTRY_FILE"

OUTPUT_DIR="$ROOT_DIR/dist/app.dist"

# --- 复制资源文件 ---
if [ "$SKIP_ASSETS" -eq 0 ]; then
    if [ -d "$ROOT_DIR/assets" ]; then
        echo "[信息] 复制资源目录到产物..."
        cp -r "$ROOT_DIR/assets" "$OUTPUT_DIR/"
    else
        echo "[警告] 项目根目录未找到 assets/，最终用户首次启动时需在 GUI 中完成安装"
    fi
fi

echo ""
echo "======================================================================"
echo "打包完成: $OUTPUT_DIR/app"
echo "======================================================================"
