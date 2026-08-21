# EU4 Casualties Table - Windows Nuitka 打包脚本
#
# 用法（在项目根目录执行）:
#   powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1              # 发布版（隐藏控制台）
#   powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -Debug       # 调试版（显示控制台）
#   powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -SkipAssets  # 跳过复制 assets
#
# 产物: dist\app.dist\app.exe
#
# 编码说明: 本脚本为 GBK(ANSI) 编码，适配中文系统 PowerShell 5.1 的默认解码；
#           如需转为 UTF-8，必须带 BOM 保存，否则会导致语法错误。
#Requires -Version 5.1
param(
    [switch]$Debug,        # 构建调试版本（保留控制台窗口，便于查看日志）
    [switch]$SkipAssets    # 不将 assets/ 复制到产物目录
)

$ErrorActionPreference = 'Stop'
$RootDir = Split-Path -Parent $PSScriptRoot
$EntryFile = Join-Path $RootDir 'app.py'

Write-Host "============================================================"
Write-Host "EU4 Casualties Table - Windows 打包 (Nuitka standalone)"
Write-Host "============================================================"

# --- 检查 Python ---
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Write-Host "[错误] 未找到 python，请先安装 Python 3.10+ 并加入 PATH" -ForegroundColor Red
    exit 1
}
Write-Host "[信息] Python 版本: $(python --version 2>&1)"

# --- 检查依赖 ---
python -c "import webview, numpy, PIL" 2>$null
if (-not $?) {
    Write-Host "[信息] 正在安装运行时依赖..."
    python -m pip install -r (Join-Path $RootDir 'requirements.txt')
    if (-not $?) { Write-Host "[错误] 依赖安装失败" -ForegroundColor Red; exit 1 }
}

python -c "import nuitka" 2>$null
if (-not $?) {
    Write-Host "[信息] 未安装 nuitka，正在安装..."
    python -m pip install nuitka
    if (-not $?) { Write-Host "[错误] nuitka 安装失败" -ForegroundColor Red; exit 1 }
}

# --- 编译参数 ---
if ($Debug) {
    $ConsoleFlag = '--windows-console-mode=force'
    Write-Host "[信息] 构建模式: 调试（显示控制台）"
} else {
    $ConsoleFlag = '--windows-console-mode=disable'
    Write-Host "[信息] 构建模式: 发布（隐藏控制台）"
}

# --- 程序图标 ---
$IconFile = Join-Path $RootDir 'icon.ico'
$NuitkaArgs = @(
    '--standalone',
    '--disable-plugin=pywebview',
    '--include-package=webview.platforms',
    $ConsoleFlag,
    '--include-data-dir=web=web',
    '--assume-yes-for-downloads',
    '--output-dir=dist'
)
if (Test-Path $IconFile) {
    $NuitkaArgs += "--windows-icon-from-ico=$IconFile"
    Write-Host "[信息] 使用图标: $IconFile"
} else {
    Write-Host "[警告] 未找到 icon.ico，产物将不带自定义图标" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "[信息] 开始编译（首次编译需要较长时间，请耐心等待）..."
Write-Host ""

Push-Location $RootDir
try {
    # 注意: pywebview 插件会导致编译产物无法启动，必须禁用并手动包含平台后端
    python -m nuitka @NuitkaArgs $EntryFile
    if (-not $?) { Write-Host "[错误] 编译失败" -ForegroundColor Red; exit 1 }

    $OutputDir = Join-Path $RootDir 'dist\app.dist'

    # --- 复制资源文件 ---
    if (-not $SkipAssets) {
        $AssetsDir = Join-Path $RootDir 'assets'
        if (Test-Path $AssetsDir) {
            Write-Host "[信息] 复制资源目录到产物..."
            Copy-Item -Path $AssetsDir -Destination $OutputDir -Recurse -Force
        } else {
            Write-Host "[警告] 项目根目录未找到 assets/，最终用户首次启动时需在 GUI 中完成安装" -ForegroundColor Yellow
        }
    }

    Write-Host ""
    Write-Host "============================================================"
    Write-Host "打包完成: $OutputDir\app.exe"
    Write-Host "============================================================"
}
finally {
    Pop-Location
}
