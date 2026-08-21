# pywebviewready 挂起原因调查报告

**测试日期**: 2026-07-10  
**测试环境**: Windows 11, Python 3.13, pywebview 5.x (WinForms/EdgeChromium/WebView2)  
**目的**: 主动构造可能导致 `pywebviewready` 事件卡住/延迟的场景，找出根因并给出防御建议

## 1. 源码分析：启动序列与卡住点

### 完整启动序列

```
webview.start()
  └─ STA Thread → BrowserForm() → EdgeChrome()
       └─ EnsureCoreWebView2Async()          ← WebView2 运行时初始化
            └─ on_webview_ready()            ← 初始化完成回调
                 └─ load_url / load_html
                      └─ on_navigation_completed()
                           └─ inject_pywebview()
                                ├─ before_load.set()
                                ├─ load_js_files()               ← 读磁盘 JS 文件
                                └─ Thread → generate_js_object()  ← 异步线程
                                     ├─ run_js(api.js)            ← Semaphore(0).acquire() 阻塞
                                     ├─ with _expose_lock:
                                     │  ├─ run_js(finish.js)     ← _createApi + dispatchEvent
                                     │  ├─ _pywebviewready.set()
                                     │  └─ loaded.set()
```

### 5 个卡住风险点

| # | 风险点 | 机制 | 理论影响 |
|---|--------|------|---------|
| 1 | WebView2 初始化失败 | `EnsureCoreWebView2Async` 不完成 → 全链路中断 | 无事件通知，无法检测 |
| 2 | `run_js` 信号量无超时 | `Semaphore(0).acquire()` 无限等待 | JS 阻塞时永久挂起 |
| 3 | `_expose_lock` 争用 | `expose()` 与 `generate_js_object` 竞争同一把锁 | 理论上不会死锁，但可能增加延迟 |
| 4 | `load_html` 清除事件 | `_pywebviewready.clear()` 与 `.set()` 竞态 | 事件可能被清除后不再触发 |
| 5 | JS 异常阻断事件 | `_createApi` 或 `JSON.parse` 异常 → JS 事件不 dispatch | Python 侧 ready 仍触发，但 JS 侧不触发 |

## 2. 测试方案

### 方法

- **子进程隔离**：每个测试用例在独立子进程中运行，通过 `subprocess.run(timeout=N)` 检测挂起
- **输出协议**：子进程向 stdout 输出 `RESULT:{json}` 行

### 测试用例

| # | 测试名 | 目的 | 重复 | 超时 |
|---|--------|------|------|------|
| 1 | normal_startup_baseline | 正常启动基线，识别偶发挂起 | 20 | 10s |
| 2 | blocking_api_constructor | `Api.__init__` 中 `sleep(3)` | 3 | 15s |
| 3 | js_infinite_loop | HTML 内嵌 `while(true){}` | 3 | 15s |
| 4 | expose_lock_contention | shown 事件中调用 `expose()` | 3 | 10s |
| 5 | rapid_navigation_before_ready | shown 后立即 `load_html()` | 3 | 10s |
| 6 | js_error_in_proxy_creation | 注入无效 JSON 到 finish.js | 3 | 10s |
| 7 | detailed_phase_timing | 4 阶段计时 | 10 | 10s |
| 8 | warm_start_stability | 同进程 10 次创建/销毁 | 1 | 120s |
| 9 | stress_50_runs | 50 次正常启动 | 50 | 10s |

## 3. 测试结果

### 3.1 测试1：正常启动基线（20次）

| 指标 | 值 |
|------|-----|
| 通过率 | 20/20 (100%) |
| 挂起次数 | 0 |
| 中位数 | 951ms |
| 最小值 | 940ms |
| 最大值 | 1012ms |
| 标准差 | 18ms |
| P95 | 1012ms |

**结论**：正常启动非常稳定，标准差仅 18ms，无偶发挂起。

### 3.2 测试2：阻塞式 API 构造函数（3次）

| 指标 | 值 |
|------|-----|
| 构造函数耗时 | ~3000ms（`sleep(3)`） |
| `pywebviewready` 耗时 | 965~976ms |
| 通过率 | 3/3 |

**结论**：`Api.__init__()` 中的阻塞操作不影响 `pywebviewready` 时序，因为构造函数在 `create_window()` 之前执行。

### 3.3 测试3：JS 无限循环（3次）

| 指标 | 值 |
|------|-----|
| `pywebviewready` 触发 | **否**（0/3） |
| 窗口关闭恢复 | **是**（3/3，`DESTROYED`） |
| 进程是否挂起 | **否**（5秒后 `window.destroy()` 成功释放 semaphore） |

**结论**：JS 无限循环会阻止 `pywebviewready` 事件触发，但 `on_close` 中的 `js_result_semaphore.release()` 能正确释放 `run_js` 的阻塞，使进程正常退出。**这是最可能导致用户感知"卡住"的场景**——加载遮罩永远不消失。

### 3.4 测试4：_expose_lock 争用（3次）

| 指标 | 值 |
|------|-----|
| 通过率 | 3/3 |
| `pywebviewready` 耗时 | 965~973ms |
| `expose()` 完成 | 是（全部） |
| 死锁 | **无** |

**结论**：`shown` 事件中调用 `expose()` 不会导致死锁。`expose()` 在 `loaded` 未设置时只更新 `_functions` 字典，不调用 `run_js`，因此与 `generate_js_object` 的锁竞争不会产生循环等待。

### 3.5 测试5：ready 前快速导航（3次）

| 指标 | 值 |
|------|-----|
| 通过率 | 3/3 |
| `pywebviewready` 触发 | 是（3/3，来自第二次导航的注入） |
| 第二次 ready 事件 | 否 |
| `pywebviewready` 耗时 | 953~965ms |

**结论**：`shown` 后立即 `load_html()` 不会导致挂起。`load_html` 触发新的导航→`on_navigation_completed`→重新注入→`pywebviewready`。旧的注入可能被新导航覆盖，但不会卡住。

### 3.6 测试6：API 代理创建期间 JS 错误（3次）

| 指标 | 值 |
|------|-----|
| Python 侧 `_pywebviewready` | **触发**（3/3） |
| JS 侧 `pywebviewready` 事件 | **不触发**（`JSON.parse` 异常阻断 `dispatchEvent`） |
| `pywebview.api` 对象存在 | 是（`window.pywebview` 已在 `api.js` 中创建） |
| `pywebview.api` 方法可用 | 否（`_createApi` 中的异常阻止了代理函数创建） |

**结论**：这是一个**危险的半失败状态**——Python 侧认为 ready 已触发，但 JS 侧事件未 dispatch，且 `pywebview.api` 方法不可用。如果用户代码依赖 JS 侧的 `pywebviewready` 事件，将永远等不到；如果依赖 `pywebview.api.xxx()` 调用，将得到 "is not a function" 错误。

### 3.7 测试7：分阶段计时（10次）

| 阶段 | 中位数 | 最小值 | 最大值 | 含义 |
|------|--------|--------|--------|------|
| `shown` | 598ms | 590ms | 605ms | WebView2 初始化 + 窗口显示 |
| `before_load` | 930ms | 915ms | 936ms | 页面加载完成 |
| `pywebviewready` | 949ms | 937ms | 955ms | API 代理创建 + 事件触发 |
| `loaded` | 950ms | 937ms | 955ms | 全部完成 |

**阶段增量**：

| 阶段间隔 | 中位数 | 占比 | 含义 |
|----------|--------|------|------|
| → `shown` | 598ms | 63% | WebView2 运行时初始化（不可控基线） |
| `shown` → `before_load` | 332ms | 35% | 页面加载 + 渲染 |
| `before_load` → `ready` | 20ms | 2% | JS 注入 + API 代理创建 |
| `ready` → `loaded` | <1ms | <0.1% | 事件设置 |

**结论**：JS 注入阶段仅占 20ms，不是瓶颈。63% 的时间花在 WebView2 初始化，35% 在页面加载。

### 3.8 测试8：暖启动稳定性（1次，10轮）

| 轮次 | 耗时 |
|------|------|
| 第1轮（冷启动） | 961ms |
| 第2-10轮（暖启动） | 361~376ms |
| 趋势斜率 | -32ms/轮（仅因首次冷启动拉高） |

**结论**：同进程内连续创建/销毁窗口，暖启动耗时稳定在 ~365ms，无递增趋势，**无资源泄漏**。

### 3.9 测试9：压力测试（50次）

| 指标 | 值 |
|------|-----|
| 通过率 | 50/50 (100%) |
| 挂起次数 | 0 |
| 中位数 | 954ms |
| 最小值 | 930ms |
| 最大值 | 1031ms |
| 标准差 | 21ms |
| P95 | 1007ms |

**结论**：50 次独立冷启动全部成功，零挂起，耗时分布非常集中。

## 4. 影响因素分析

### 4.1 已确认的卡住场景

| 场景 | 严重性 | 是否可恢复 | 根因 |
|------|--------|-----------|------|
| JS 主线程阻塞 | **高** | 进程可退出，但 API 永远不可用 | `run_js` 的 `Semaphore(0).acquire()` 无超时 |
| JS 代理创建异常 | **中** | Python 侧 ready 触发，但 JS 侧方法不可用 | `finish.js` 中异常阻断 `dispatchEvent` |

### 4.2 未确认的卡住场景（理论存在但未复现）

| 场景 | 理论可能性 | 未复现原因 |
|------|-----------|-----------|
| WebView2 初始化失败 | 低 | 需 WebView2 运行时损坏或缺失 |
| `_expose_lock` 死锁 | **已排除** | 实测无死锁 |
| `load_html` 事件竞态 | **已排除** | 实测正常触发 |
| `evaluate_js` 信号量永不释放 | 低 | 仅在窗口非正常关闭时可能发生 |

### 4.3 正常场景的耗时构成

```
总计 ~950ms
├── WebView2 初始化    598ms (63%) ← 不可控
├── 页面加载+渲染      332ms (35%) ← 取决于前端复杂度
├── JS 注入+代理创建    20ms  (2%) ← 几乎无影响
└── 事件设置           <1ms (<0.1%)
```

## 5. 结论：什么会导致"长时间不 ready"

### 最可能的根因：**前端 JS 阻塞**

当 HTML 中嵌入的 JS 代码（包括第三方库）执行时间过长或存在无限循环时：
1. `on_navigation_completed` 正常触发
2. `inject_pywebview` 调用 `run_js(api.js)` — 因为 JS 主线程被占用，`ExecuteScriptAsync` 的回调无法执行
3. `Semaphore(0).acquire()` 阻塞，`generate_js_object` 线程挂起
4. `pywebviewready` 永远不触发
5. 加载遮罩永远不消失

**恢复机制**：窗口关闭时 `on_close` 释放 `js_result_semaphore`，解除 `run_js` 阻塞，进程可正常退出。

### 次可能的根因：**大型 JS 库的同步执行**

虽然不会"无限卡住"，但 html2canvas（198KB）等大型 JS 库的同步解析执行会增加页面加载阶段的耗时（+25ms），在极端情况下（如多个大型库、低端设备）可能导致感知延迟。

### 不太可能的根因

- ❌ API 方法数量（0~9 方法差异 <1ms）
- ❌ `_expose_lock` 死锁（实测无死锁）
- ❌ `load_html` 事件竞态（实测正常）
- ❌ 资源泄漏（暖启动10轮无递增趋势）

## 6. 防御建议

### 6.1 前端加载遮罩增强（推荐实施）

当前实现已有加载遮罩，但缺乏**超时兜底**。建议增加：

```javascript
// 在 app.js 中添加超时保护
const READY_TIMEOUT = 15000; // 15秒超时
setTimeout(function() {
    if (document.getElementById('loading-overlay')) {
        const textEl = document.getElementById('loading-text');
        if (textEl) textEl.textContent = '加载超时，请尝试重启应用';
    }
}, READY_TIMEOUT);
```

### 6.2 延迟加载大型 JS 库（推荐实施）

html2canvas（198KB）当前在页面加载时同步加载，增加了 ~25ms 的启动延迟。改为按需加载：

```javascript
// 替换 <script src="html2canvas.min.js"> 为按需加载
async function exportTableImage() {
    if (!window.html2canvas) {
        const script = document.createElement('script');
        script.src = 'html2canvas.min.js';
        document.head.appendChild(script);
        await new Promise(resolve => { script.onload = resolve; });
    }
    // ... 原有截图逻辑
}
```

### 6.3 Python 侧超时检测（可选）

在 `shown` 事件后启动一个定时器，如果 `pywebviewready` 在合理时间内未触发，通过 `evaluate_js` 检查 JS 执行状态：

```python
def on_shown(window):
    def timeout_check():
        if not window.events._pywebviewready.wait(10):
            logger.error('pywebviewready not fired after 10s')
            # 可选：通过 window.evaluate_js 检查 JS 状态
    threading.Thread(target=timeout_check, daemon=True).start()
```

### 6.4 避免前端 JS 阻塞（开发规范）

- 避免在页面加载时执行同步的长时间计算
- 使用 `async/await` 或 `setTimeout` 分割长任务
- 确保 `DOMContentLoaded` 和 `load` 事件不被阻塞

## 7. 测试数据汇总

| 测试 | 运行次数 | 通过 | 挂起 | 异常 | 耗时中位数 |
|------|---------|------|------|------|-----------|
| T1 正常基线 | 20 | 20 | 0 | 0 | 951ms |
| T2 阻塞构造函数 | 3 | 3 | 0 | 0 | 972ms |
| T3 JS 无限循环 | 3 | 0 | 0 | 3 | N/A |
| T4 锁争用 | 3 | 3 | 0 | 0 | 970ms |
| T5 快速导航 | 3 | 3 | 0 | 0 | 960ms |
| T6 JS 异常 | 3 | 0 | 0 | 3 | 944ms |
| T7 分阶段计时 | 10 | 10 | 0 | 0 | 949ms |
| T8 暖启动 | 10轮 | 10 | 0 | 0 | 365ms(暖) |
| T9 压力测试 | 50 | 50 | 0 | 0 | 954ms |
| **总计** | **105** | **99** | **0** | **6** | — |

**注**：6 次"异常"均为预期的非 PASS 状态（T3: JS 阻塞导致 ready 不触发；T6: JS 异常导致半失败状态），这些是设计意图的验证。
