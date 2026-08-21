/**
 * EU4 活跃战争伤亡统计 - 前端交互逻辑
 */

// ============================================================================
// 全局状态
// ============================================================================

let attackerTags = [];       // 攻击方 TAG 列表（按战损降序）
let defenderTags = [];       // 防守方 TAG 列表（按战损降序）
let tagNames = {};           // TAG→中文名映射（含动态 TAG）
let duplicateNames = {};     // 中文名重复的 TAG 映射 {name: [tag1, tag2]}
let saveData = null;         // 存档解析结果
let selectorScope = {       // TAG 选择器的可选范围（仅战争参加者）
    attacker: null,         // null 表示无限制（所有 TAG）
    defender: null
};
let selectedTag = {          // 当前选中项
    attacker: -1,
    defender: -1
};
let tagSelectorSide = null;  // TAG 选择器打开时的目标方
let debounceTimer = null;    // 防抖定时器
let isRedBlueSwapped = false; // 红蓝方切换状态（默认：攻击方=红，防守方=蓝）

// ============================================================================
// 主题切换
// ============================================================================

const THEMES = ['snow', 'foxtea', 'midnight', 'parchment'];
const THEME_NAMES = { snow: '雪原行军', foxtea: '狐耳茶会', midnight: '暗夜指挥', parchment: '羊皮纸档案' };
let currentTheme = 'snow';

async function applyTheme(theme, animate) {
    currentTheme = theme;
    const root = document.documentElement;

    if (animate) {
        root.classList.add('theme-transitioning');
    }

    root.setAttribute('data-theme', theme);
    localStorage.setItem('theme', theme);
    updateThemeButton(theme);

    // 保存到后端配置文件
    try { await pywebview.api.set_theme(theme); } catch(e) {}

    if (animate) {
        setTimeout(() => root.classList.remove('theme-transitioning'), 350);
    }
}

function cycleTheme() {
    const idx = THEMES.indexOf(currentTheme);
    const next = THEMES[(idx + 1) % THEMES.length];
    applyTheme(next, true);
}

function updateThemeButton(theme) {
    const dots = document.querySelectorAll('.theme-dot');
    const btn = document.getElementById('titlebar-theme');
    dots.forEach(dot => {
        dot.classList.toggle('active', dot.getAttribute('data-theme-id') === theme);
    });
    if (btn) {
        btn.title = '当前主题 - ' + THEME_NAMES[theme];
    }
}

// 页面加载时同步按钮状态
updateThemeButton(currentTheme);

// ============================================================================
// 红蓝方切换
// ============================================================================

function toggleRedBlueSide() {
    isRedBlueSwapped = !isRedBlueSwapped;
    const toggleEl = document.getElementById('side-toggle');
    const labelEl = document.getElementById('side-toggle-label');
    toggleEl.classList.toggle('swapped', isRedBlueSwapped);
    // 更新文字顺序：默认"红/蓝"，切换后"蓝/红"
    const redEl = labelEl.querySelector('.side-toggle-red');
    const blueEl = labelEl.querySelector('.side-toggle-blue');
    const slashEl = labelEl.querySelector('.side-toggle-slash');
    if (isRedBlueSwapped) {
        labelEl.innerHTML = '<span class="side-toggle-blue">蓝</span><span class="side-toggle-slash">/</span><span class="side-toggle-red">红</span>';
    } else {
        labelEl.innerHTML = '<span class="side-toggle-red">红</span><span class="side-toggle-slash">/</span><span class="side-toggle-blue">蓝</span>';
    }
    debouncedUpdatePreview();
}

// ============================================================================
// 窗口控制
// ============================================================================

function minimizeWindow() {
    try { pywebview.api.minimize_window(); } catch(e) {}
}

function closeWindow() {
    try { pywebview.api.close_window(); } catch(e) {}
}

// ============================================================================
// 标题栏拖拽（由 pywebview 的 .pywebview-drag-region 类自动处理）
// ============================================================================

// ============================================================================
// API 就绪检测
// ============================================================================

window.addEventListener('pywebviewready', async function() {
    // 从后端读取上次保存的主题
    try {
        const savedTheme = await pywebview.api.get_theme();
        if (savedTheme && THEMES.includes(savedTheme)) {
            currentTheme = savedTheme;
            document.documentElement.setAttribute('data-theme', savedTheme);
            updateThemeButton(savedTheme);
        }
    } catch(e) {}

    const overlay = document.getElementById('loading-overlay');
    if (overlay) {
        overlay.classList.add('fade-out');
        setTimeout(() => { overlay.remove(); }, 200);
    }
    // 检查是否需要安装
    checkInstallation();
});

// ============================================================================
// 安装界面
// ============================================================================

let _installGameDir = null;

async function checkInstallation() {
    try {
        const installed = await pywebview.api.check_installed();
        if (!installed) {
            showInstallOverlay();
        }
    } catch (e) {
        // ignore
    }
}

function showInstallOverlay() {
    const overlay = document.getElementById('install-overlay');
    if (overlay) {
        overlay.classList.remove('hidden');
    }
}

function hideInstallOverlay() {
    const overlay = document.getElementById('install-overlay');
    if (overlay) {
        overlay.classList.add('fade-out');
        setTimeout(() => { overlay.remove(); }, 350);
    }
}

async function browseGameDir() {
    try {
        const dirPath = await pywebview.api.select_game_directory();
        if (dirPath) {
            _installGameDir = dirPath;
            document.getElementById('install-path').value = dirPath;
            document.getElementById('install-btn').disabled = false;
        }
    } catch (e) {
        showError(e.message || String(e));
    }
}

async function startInstall() {
    if (!_installGameDir) return;

    const btn = document.getElementById('install-btn');
    const browseBtn = document.getElementById('install-browse-btn');
    const progress = document.getElementById('install-progress');
    const statusEl = document.getElementById('install-status');

    btn.disabled = true;
    browseBtn.disabled = true;
    progress.classList.remove('hidden');
    statusEl.textContent = '正在复制资源文件...';

    try {
        const result = await pywebview.api.perform_installation(_installGameDir);
        if (result.success) {
            statusEl.textContent = '安装完成！';
            setTimeout(() => {
                hideInstallOverlay();
            }, 800);
        } else {
            statusEl.textContent = '';
            progress.classList.add('hidden');
            btn.disabled = false;
            browseBtn.disabled = false;
            showError(result.error || '安装失败');
        }
    } catch (e) {
        statusEl.textContent = '';
        progress.classList.add('hidden');
        btn.disabled = false;
        browseBtn.disabled = false;
        showError(e.message || String(e));
    }
}

// ============================================================================
// 存档操作
// ============================================================================

async function selectSaveFile() {
    try {
        const filepath = await pywebview.api.select_save_file();
        if (!filepath) return;

        // 显示加载状态
        showLoading(true);
        document.getElementById('save-info').classList.add('hidden');

        const data = await pywebview.api.load_save(filepath);

        // 存储解析结果
        saveData = data;
        tagNames = data.display_names;
        duplicateNames = data.duplicate_names;

        // 更新界面
        document.getElementById('filename').textContent = data.filename;
        document.getElementById('player-count').textContent = data.player_count + ' 个';

        document.getElementById('save-info').classList.remove('hidden');
        showLoading(false);

        // 自动填充 TAG 列表
        attackerTags = data.attackers.slice();
        defenderTags = data.defenders.slice();

        // 设置选择器范围：有存档时仅限战争参加者
        selectorScope.attacker = data.all_attacker_tags ? new Set(data.all_attacker_tags) : null;
        selectorScope.defender = data.all_defender_tags ? new Set(data.all_defender_tags) : null;

        // 刷新 TAG 名称映射（含动态 TAG）
        tagNames = await pywebview.api.get_tag_names();

        renderTagList('attacker');
        renderTagList('defender');

        // 触发预览更新
        updatePreview();

    } catch (e) {
        showLoading(false);
        const msg = (e && e.message) ? e.message : String(e);
        showError(msg);
    }
}

function showLoading(show) {
    document.getElementById('loading-indicator').classList.toggle('hidden', !show);
    document.getElementById('btn-select-save').disabled = show;
}

// ============================================================================
// TAG 列表管理
// ============================================================================

function renderTagList(side) {
    const listEl = document.getElementById(side + '-list');
    const tags = side === 'attacker' ? attackerTags : defenderTags;

    listEl.innerHTML = '';

    // 空列表提示
    if (tags.length === 0) {
        const placeholder = document.createElement('div');
        placeholder.className = 'tag-item';
        placeholder.style.color = 'var(--text-muted)';
        placeholder.style.fontStyle = 'italic';
        placeholder.style.cursor = 'default';
        placeholder.textContent = '点击 [＋] 添加';
        listEl.appendChild(placeholder);
        return;
    }

    tags.forEach((tag, index) => {
        const item = document.createElement('div');
        item.className = 'tag-item';
        if (selectedTag[side] === index) {
            item.classList.add('selected');
        }

        const nameSpan = document.createElement('span');
        nameSpan.className = 'tag-name';
        nameSpan.textContent = getDisplayName(tag);

        item.appendChild(nameSpan);

        // 如果同名冲突，显示 TAG 后缀
        if (isDuplicateName(tag)) {
            const suffix = document.createElement('span');
            suffix.className = 'tag-suffix';
            suffix.textContent = tag;
            item.appendChild(suffix);
        }

        item.onclick = () => selectTagItem(side, index);
        listEl.appendChild(item);
    });
}

function selectTagItem(side, index) {
    if (selectedTag[side] === index) {
        selectedTag[side] = -1; // 取消选中
    } else {
        selectedTag[side] = index;
    }
    renderTagList(side);
}

function removeSelectedTag(side) {
    const index = selectedTag[side];
    if (index < 0) return;

    const tags = side === 'attacker' ? attackerTags : defenderTags;
    tags.splice(index, 1);
    selectedTag[side] = -1;

    renderTagList(side);
    debouncedUpdatePreview();
}

// ============================================================================
// TAG 显示名
// ============================================================================

function getDisplayName(tag) {
    return tagNames[tag] || tag;
}

function isDuplicateName(tag) {
    const name = getDisplayName(tag);
    return duplicateNames[name] && duplicateNames[name].length > 1;
}

// ============================================================================
// TAG 选择器
// ============================================================================

function openTagSelector(side) {
    tagSelectorSide = side;
    const modal = document.getElementById('tag-selector-modal');
    const title = document.getElementById('tag-selector-title');
    title.textContent = side === 'attacker' ? '添加攻击方 TAG' : '添加防守方 TAG';

    // 清空搜索
    document.getElementById('tag-search').value = '';

    // 渲染列表
    renderTagSelectorList();

    modal.classList.remove('hidden');
    document.getElementById('tag-search').focus();
}

function closeTagSelector() {
    document.getElementById('tag-selector-modal').classList.add('hidden');
    tagSelectorSide = null;
}

function filterTagList() {
    renderTagSelectorList();
}

function renderTagSelectorList() {
    const listEl = document.getElementById('tag-selector-list');
    const searchText = document.getElementById('tag-search').value.toLowerCase().trim();

    // 构建列表：根据选择范围过滤
    const scope = tagSelectorSide ? selectorScope[tagSelectorSide] : null;
    let entries = Object.entries(tagNames);

    // 限制为各自战争的参加者 TAG
    if (scope) {
        entries = entries.filter(([tag]) => scope.has(tag));
    }

    // 搜索过滤
    let filtered = entries;
    if (searchText) {
        filtered = entries.filter(([tag, name]) => {
            return name.toLowerCase().includes(searchText) ||
                   tag.toLowerCase().includes(searchText);
        });
    }

    // 按中文名拼音排序
    filtered.sort((a, b) => a[1].localeCompare(b[1], 'zh-CN'));

    // 已使用的 TAG
    const usedTags = new Set([...attackerTags, ...defenderTags]);

    listEl.innerHTML = '';
    filtered.forEach(([tag, name]) => {
        const item = document.createElement('div');
        item.className = 'tag-selector-item';

        const isUsed = usedTags.has(tag);
        if (isUsed) {
            item.classList.add('disabled');
        }

        const nameSpan = document.createElement('span');
        nameSpan.className = 'selector-name';
        // 如果同名冲突，显示 TAG 后缀
        if (duplicateNames[name] && duplicateNames[name].length > 1) {
            nameSpan.textContent = name + ' (' + tag + ')';
        } else {
            nameSpan.textContent = name;
        }

        const tagSpan = document.createElement('span');
        tagSpan.className = 'selector-tag';
        tagSpan.textContent = tag;

        item.appendChild(nameSpan);
        item.appendChild(tagSpan);

        if (!isUsed) {
            item.onclick = () => addTagFromSelector(tag);
        }

        listEl.appendChild(item);
    });
}

function addTagFromSelector(tag) {
    if (!tagSelectorSide) return;

    const tags = tagSelectorSide === 'attacker' ? attackerTags : defenderTags;
    if (!tags.includes(tag)) {
        tags.push(tag);
        renderTagList(tagSelectorSide);
        debouncedUpdatePreview();
    }

    closeTagSelector();
}

// ============================================================================
// 预览更新
// ============================================================================

function debouncedUpdatePreview() {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(updatePreview, 300);
}

async function updatePreview() {
    if (!saveData || attackerTags.length === 0 || defenderTags.length === 0) {
        document.getElementById('table-container').innerHTML =
            '<div class="placeholder">请配置攻击方和防守方 TAG 列表</div>';
        document.getElementById('btn-export').disabled = true;
        document.getElementById('btn-export-map').disabled = true;
        return;
    }

    try {
        const result = await pywebview.api.calculate_casualties(attackerTags, defenderTags);

        // 按 calculate_casualties 返回的排序重排 TAG 列表
        attackerTags = result.sorted_attacker_tags;
        defenderTags = result.sorted_defender_tags;
        selectedTag.attacker = -1;
        selectedTag.defender = -1;
        renderTagList('attacker');
        renderTagList('defender');

        // 渲染表格
        renderCasualtiesTable(result);

        document.getElementById('btn-export').disabled = false;
        document.getElementById('btn-export-map').disabled = false;
    } catch (e) {
        const msg = (e && e.message) ? e.message : String(e);
        showError(msg);
    }
}

function renderCasualtiesTable(result) {
    const containerEl = document.getElementById('table-container');

    const { attacker_data, defender_data, attacker_total, defender_total } = result;

    // 战争标题
    const warName = saveData ? saveData.war_name : '';

    // 攻击方名称列表
    const attackerNames = attacker_data.map(d => d.name).join('、');
    const defenderNames = defender_data.map(d => d.name).join('、');

    // 查找最高贡献
    const attMaxContribution = Math.max(...attacker_data.map(d => d.contribution));
    const defMaxContribution = Math.max(...defender_data.map(d => d.contribution));

    let html = '';

    // 标题和双方信息
    html += `<div class="war-title" id="war-title-el">${escapeHtml(warName)}</div>`;

    // 表格
    html += '<table class="casualties-table">';
    html += '<thead><tr>';
    const attackerHeaderText = isRedBlueSwapped ? '蓝方' : '红方';
    const defenderHeaderText = isRedBlueSwapped ? '红方' : '蓝方';
    html += `<th class="side-header">${attackerHeaderText}</th><th>伤亡</th><th>损耗</th><th>战损</th><th>贡献</th>`;
    html += `<th class="col-separator side-header">${defenderHeaderText}</th><th>伤亡</th><th>损耗</th><th>战损</th><th>贡献</th>`;
    html += '</tr></thead><tbody>';

    const maxRows = Math.max(attacker_data.length, defender_data.length);

    for (let i = 0; i < maxRows; i++) {
        const att = attacker_data[i];
        const def = defender_data[i];

        html += '<tr>';

        // 攻击方
        if (att) {
            const nameClass = isRedBlueSwapped ? 'defender-name' : 'attacker-name';
            const isBestContrib = att.contribution === attMaxContribution && attMaxContribution > 0;
            html += `<td class="${nameClass}">${escapeHtml(att.name)}</td>`;
            html += `<td>${formatNumber(att.war_loss)}</td>`;
            html += `<td>${formatNumber(att.manpower_lost)}</td>`;
            html += `<td class="casualties-value">${formatNumber(att.casualties)}</td>`;
            html += `<td class="${isBestContrib ? 'contribution-best' : ''}">${att.contribution}%</td>`;
        } else {
            html += '<td></td><td></td><td></td><td></td><td></td>';
        }

        // 防守方
        if (def) {
            const nameClass = isRedBlueSwapped ? 'attacker-name col-separator' : 'defender-name col-separator';
            const isBestContrib = def.contribution === defMaxContribution && defMaxContribution > 0;
            html += `<td class="${nameClass}">${escapeHtml(def.name)}</td>`;
            html += `<td>${formatNumber(def.war_loss)}</td>`;
            html += `<td>${formatNumber(def.manpower_lost)}</td>`;
            html += `<td class="casualties-value">${formatNumber(def.casualties)}</td>`;
            html += `<td class="${isBestContrib ? 'contribution-best' : ''}">${def.contribution}%</td>`;
        } else {
            html += '<td class="col-separator"></td><td></td><td></td><td></td><td></td>';
        }

        html += '</tr>';
    }

    // 合计行
    html += '<tr class="total-row">';
    const attackerTotalClass = isRedBlueSwapped ? 'defender-name' : 'attacker-name';
    const defenderTotalClass = isRedBlueSwapped ? 'attacker-name col-separator' : 'defender-name col-separator';
    const attackerTotalText = isRedBlueSwapped ? '蓝方总计' : '红方总计';
    const defenderTotalText = isRedBlueSwapped ? '红方总计' : '蓝方总计';
    html += `<td class="${attackerTotalClass}">${attackerTotalText}</td>`;
    html += `<td>${formatNumber(attacker_total.war_loss)}</td>`;
    html += `<td>${formatNumber(attacker_total.manpower_lost)}</td>`;
    html += `<td>${formatNumber(attacker_total.casualties)}</td>`;
    html += '<td></td>';
    html += `<td class="${defenderTotalClass}">${defenderTotalText}</td>`;
    html += `<td>${formatNumber(defender_total.war_loss)}</td>`;
    html += `<td>${formatNumber(defender_total.manpower_lost)}</td>`;
    html += `<td>${formatNumber(defender_total.casualties)}</td>`;
    html += '<td></td>';
    html += '</tr>';

    html += '</tbody></table>';

    containerEl.innerHTML = html;

    // 动态计算战争标题字号：一行能放下时放大到 [16px, 24px]，否则保持 16px 自动换行
    const titleEl = document.getElementById('war-title-el');
    if (titleEl) {
        const containerWidth = containerEl.clientWidth - 16; // 减去 padding
        const baseFontSize = 16;
        const maxFontSize = 24;

        // 用 canvas 测量文字在基础字号下的宽度
        const canvas = document.createElement('canvas');
        const ctx = canvas.getContext('2d');
        ctx.font = `700 ${baseFontSize}px "Microsoft YaHei", "PingFang SC", sans-serif`;
        const textWidth = ctx.measureText(titleEl.textContent).width;

        if (textWidth > 0 && containerWidth > 0) {
            if (textWidth <= containerWidth) {
                // 一行能放下，放大字号
                const fitFontSize = (containerWidth / textWidth) * baseFontSize;
                const clamped = Math.min(maxFontSize, Math.max(baseFontSize, fitFontSize));
                titleEl.style.fontSize = clamped + 'px';
            } else {
                // 一行放不下，保持基础字号让文字自动换行
                titleEl.style.fontSize = baseFontSize + 'px';
            }
        }
    }
}

// ============================================================================
// 导出
// ============================================================================

async function exportTableImage() {
    if (!saveData) return;

    try {
        // 使用 html2canvas 截取 table-container
        const container = document.getElementById('table-container');
        if (!container) {
            showError('表格区域不存在');
            return;
        }

        // html2canvas 不支持 CSS 渐变文字（-webkit-text-fill-color: transparent 会导致文字不可见）
        // 直接用 style.setProperty 覆盖 CSS 类中的属性
        const titleEl = container.querySelector('.war-title');
        if (titleEl) {
            const accentColor = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim();
            titleEl.style.setProperty('background', 'none', 'important');
            titleEl.style.setProperty('-webkit-text-fill-color', accentColor, 'important');
            titleEl.style.setProperty('color', accentColor, 'important');
        }

        const canvas = await html2canvas(container, {
            backgroundColor: getComputedStyle(document.documentElement).getPropertyValue('--bg-secondary').trim(),
            scale: 2,  // 高分辨率
            useCORS: true,
            logging: false
        });

        // 恢复标题渐变样式
        if (titleEl) {
            titleEl.style.removeProperty('background');
            titleEl.style.removeProperty('-webkit-text-fill-color');
            titleEl.style.removeProperty('color');
        }

        // 转为 base64 PNG
        const dataUrl = canvas.toDataURL('image/png');
        const base64Data = dataUrl.split(',')[1];

        // 打开保存对话框
        const savedPath = await pywebview.api.save_screenshot();
        if (!savedPath) return;

        // 传给后端保存
        await pywebview.api.save_base64_image(base64Data, savedPath);
        showInfo('导出成功', '已保存至: ' + savedPath);
    } catch (e) {
        const msg = (e && e.message) ? e.message : String(e);
        showError(msg);
    }
}

async function exportMap() {
    if (!saveData) return;

    try {
        const savedPath = await pywebview.api.export_map();
        if (savedPath) {
            showInfo('导出成功', '地图已保存至: ' + savedPath);
        }
    } catch (e) {
        const msg = (e && e.message) ? e.message : String(e);
        showError(msg);
    }
}

// ============================================================================
// 弹窗
// ============================================================================

function showError(message) {
    document.getElementById('error-message').textContent = message;
    document.getElementById('error-modal').classList.remove('hidden');
}

function closeError() {
    document.getElementById('error-modal').classList.add('hidden');
}

function showInfo(title, message) {
    document.getElementById('info-title').textContent = title;
    document.getElementById('info-message').textContent = message;
    document.getElementById('info-modal').classList.remove('hidden');
}

function closeInfo() {
    document.getElementById('info-modal').classList.add('hidden');
}

// ============================================================================
// 工具函数
// ============================================================================

function formatNumber(num) {
    if (num >= 1000) {
        return Math.floor(num / 1000) + 'k';
    }
    return String(num);
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}
