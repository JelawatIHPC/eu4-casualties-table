# 实际应用启动流程计时分析报告

**测试日期**: 2026-07-10  
**测试环境**: Windows 11, Python 3.13, pywebview 5.x (WinForms/EdgeChromium/WebView2)  
**测试方式**: 向实际应用 `app.py` 和 `app.js` 注入计时代码，12 次独立冷启动

## 1. 测量方法

### Python 侧注入点

| 标记 | 注入位置 | 含义 |
|------|---------|------|
| T0 | `app.py` 首行（所有 import 前） | 进程启动 |
| T1 | 所有 import 完成 | 模块导入耗时 |
| T2 | `Api()` 构造完成 | API 对象创建 |
| T3 | `create_window()` 返回 | 窗口对象创建 |
| T4 | `window.events.shown` | 窗口可见（WebView2 已初始化） |
| T5 | `window.events.before_load` | 页面加载完成，即将注入 JS |
| T6 | `window.events._pywebviewready` | Python 侧 API 代理就绪 |
| T7 | `window.events.loaded` | 全部注入完成 |

### JS 侧注入点

| 标记 | 注入位置 | 含义 |
|------|---------|------|
| JS_T0 | `app.js` 首行 `performance.now()` | JS 脚本开始执行 |
| JS_T1 | `pywebviewready` 事件回调 | JS 侧 API 就绪 |
| JS_T2 | 加载遮罩 `overlay.remove()` 后 | 用户可交互 |

### 技术实现

- Python 侧：`time.monotonic()` 记录各阶段绝对时间戳，写入 `_tmp_startup_timing.log`
- JS 侧：`performance.now()` 记录时间戳，通过 `pywebview.api.reportJsTiming()` 主动上报给 Python
- 每次运行在 `loaded` 事件后收集数据，自动关闭窗口
- 15 秒超时保护

### 发现的关键 Bug

测试过程中发现 **pywebview `get_functions()` 递归遍历 `api.window` 对象**，深入 WinForms `native` 属性导致 `maximum recursion depth exceeded` 错误。这导致 API 代理创建时间从正常的 ~26ms 飙升到 ~5400ms。

修复：在 `app.py` 中设置 `type(window)._serializable = False`，阻止 pywebview 递归遍历 Window 对象。

**此 Bug 存在于原始代码中**——原始 `api.window = window` 赋值始终存在，pywebview 每次启动都会触发递归错误（只是被 try/except 捕获后静默忽略，导致启动时间增加约 4 秒）。

## 2. 测试结果

### 12 次运行全部通过（有效数据 12/12）

### Python 侧各阶段耗时

| 阶段 | 中位数 | 最小值 | 最大值 | 标准差 | 占比 |
|------|--------|--------|--------|--------|------|
| **T0→T1 模块导入** | 181ms | 173ms | 209ms | 9ms | 13% |
| T1→T2 Api()构造 | <1ms | — | — | — | <0.1% |
| T1→T3 create_window | <1ms | — | — | — | <0.1% |
| **T0→T4 WebView2初始化** | 879ms | 860ms | 932ms | 27ms | 65% |
| **T4→T5 页面加载** | 446ms | 415ms | 470ms | 17ms | 33% |
| T5→T6 JS注入+代理创建 | 26ms | 22ms | 32ms | 3ms | 2% |
| T6→T7 事件设置 | <1ms | — | — | — | <0.1% |
| **T0→T6 总启动(pywebviewready)** | **1347ms** | **1312ms** | **1424ms** | **36ms** | 100% |
| T0→T7 总启动(loaded) | 1347ms | 1313ms | 1424ms | 36ms | — |

### JS 侧各阶段耗时

| 阶段 | 中位数 | 最小值 | 最大值 | 标准差 |
|------|--------|--------|--------|--------|
| JS_T0 JS脚本开始 | 117ms | 102ms | 149ms | 15ms |
| JS_T1 JS侧API就绪 | 165ms | 151ms | 198ms | 15ms |
| **JS_T2 加载遮罩移除** | **524ms** | **504ms** | **553ms** | 15ms |
| JS_T0→JS_T1 API代理创建 | 49ms | 40ms | 51ms | 3ms |
| JS_T1→JS_T2 遮罩淡出 | 356ms | 351ms | 362ms | 3ms |

### 用户感知时间

| 指标 | 中位数 | 最小值 | 最大值 | 标准差 |
|------|--------|--------|--------|--------|
| 窗口显示→遮罩移除 | **1724ms** | 1693ms | 1811ms | 37ms |

## 3. 分析

### 3.1 启动耗时分解

```
用户感知总等待 ~1724ms
├── 窗口显示前（不可见）     879ms  (51%)  ← WebView2 运行时初始化
├── 页面加载+渲染             446ms  (26%)  ← HTML+CSS+JS 资源加载
├── JS注入+API代理创建         26ms  (2%)   ← pywebview 注入
├── 模块导入                  181ms  (11%)  ← Python 模块加载
└── 加载遮罩淡出              356ms  (20%)  ← CSS transition 350ms + 余量
```

### 3.2 瓶颈排序

| 排名 | 因素 | 耗时 | 可优化性 | 说明 |
|------|------|------|---------|------|
| 1 | **WebView2 运行时初始化** | 879ms | ❌ 不可控 | 依赖 WebView2 Runtime 启动速度 |
| 2 | **前端页面加载** | 446ms | ⚠️ 有限 | 含 html2canvas.min.js(198KB) 解析 |
| 3 | **Python 模块导入** | 181ms | ⚠️ 有限 | parser/analyzer/tag_names 等 |
| 4 | **加载遮罩淡出动画** | 356ms | ✅ 可调 | CSS transition 0.3s + overlay.remove 延迟 |
| 5 | **JS 注入+代理创建** | 26ms | ❌ 不可控 | pywebview 内部机制，已是亚秒级 |

### 3.3 意外发现：`_serializable` Bug

在测试过程中发现，pywebview 的 `get_functions()` 会递归遍历 API 对象的所有非 `_` 开头且具有 `__module__` 属性的子对象。当 `api.window = window` 被设置后，`get_functions()` 会递归进入 Window 对象及其 `native`（WinForms Form）属性，触发大量 `maximum recursion depth exceeded` 错误。

**影响**：在未设置 `_serializable = False` 的情况下，API 代理创建时间从 ~26ms 飙升到 ~5400ms（增加 ~200 倍）。

**修复**：`type(window)._serializable = False` 一行代码即可。

**此问题可能影响所有在 API 类中持有 pywebview Window 引用的项目。**

### 3.4 JS 侧视角

从 JS `performance.now()` 视角看：
- 页面导航后 ~117ms：app.js 开始执行
- 再过 ~49ms：`pywebviewready` 事件触发（API 可用）
- 再过 ~356ms：加载遮罩完全消失（用户可交互）

API 代理创建仅 49ms，遮罩淡出动画 356ms 比代理创建慢 7 倍。

### 3.5 稳定性分析

12 次运行中：
- 总启动时间(T0→T6)标准差仅 36ms（变异系数 2.7%）
- 各阶段标准差均 <30ms
- 无挂起、无超时
- 启动时间非常稳定和可预测

## 4. 优化建议

### 4.1 已发现并修复的问题

| 问题 | 修复 | 影响 |
|------|------|------|
| `_serializable` 递归 Bug | `type(window)._serializable = False` | 减少启动时间 ~4s |

### 4.2 可实施的优化

| 优化 | 预期效果 | 实施难度 |
|------|---------|---------|
| **html2canvas 按需加载** | 减少 ~25ms 页面加载时间 | 低：替换 `<script>` 为动态加载 |
| **缩短遮罩淡出动画** | 减少 50-100ms 用户等待 | 低：将 transition 从 0.3s 改为 0.15s |
| **模块预加载提示** | 减少用户感知等待 | 中：在启动前显示控制台信息 |

### 4.3 不建议的优化

| 方案 | 原因 |
|------|------|
| 减少 API 方法数 | 0~9 方法差异 <1ms，无效果 |
| 懒导入模块 | 仅首次冷启动有影响（~180ms），且已很小 |
| 内联 HTML | 仅节省 ~20ms，牺牲可维护性 |
| 修改 WebView2 启动 | 不可控 |

## 5. 结论

实际应用的完整启动流程中，`pywebviewready` 事件在 **1312~1424ms**（中位数 1347ms）内触发，用户感知的遮罩消失时间约 **1724ms**。启动时间非常稳定（标准差 36ms），不存在偶发性挂起。

最大瓶颈是 WebView2 运行时初始化（879ms，占 65%），这是不可控的基线。实际可优化的空间有限：修复 `_serializable` Bug 可减少 ~4s（已验证），html2canvas 按需加载可减少 ~25ms，缩短遮罩动画可减少 ~50ms。
