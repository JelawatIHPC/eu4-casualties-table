"""
pywebview 窗口创建与启动模块

开发者运行方式：
    pip install pywebview numpy Pillow nuitka
    python app.py
"""

import os

import webview

from eu4ct.api import Api
from eu4ct.paths import get_web_dir


def create_window():
    """创建主窗口与后端 API 实例"""
    api = Api()

    index_path = os.path.join(get_web_dir(), 'index.html')

    window = webview.create_window(
        title='EU4 CASUALTIES TABLE',
        url=index_path,
        js_api=api,
        width=1024,
        height=640,
        min_size=(900, 600),
        text_select=True,
        frameless=True,
        easy_drag=False
    )
    api.window = window
    # 阻止 pywebview 的 get_functions() 递归进入 window 对象
    # 否则会递归到 WinForms native 对象导致 maximum recursion depth exceeded
    # 实测影响：不设置时 API 代理创建时间从 ~26ms 飙升到 ~5400ms
    type(window)._serializable = False

    return window


def main():
    """应用入口：创建窗口并启动事件循环"""
    create_window()
    webview.start(debug=False)
