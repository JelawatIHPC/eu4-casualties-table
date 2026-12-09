/**
 * EU4 战损与国家信息 - 前端交互逻辑
 * 负责侧栏导航、存档导入、战争统计与共享工具
 */

// ============================================================================
// 全局状态
// ============================================================================

let saveReady = false;         // 存档是否已成功解析
let saveBusy = false;          // 是否正在解析存档
let saveInfo = null;           // 当前存档基本信息
let warOptions = [];           // 可选战争列表
let selectedWarId = null;      // 当前选中的战争
let warSummary = null;         // 当前战争摘要
let attackerTags = [];         // 攻击方 TAG 列表（按战损降序）
let defenderTags = [];         // 防守方 TAG 列表（按战损降序）
let tagNames = {};             // TAG→中文名映射（含动态 TAG）
let duplicateNames = {};       // 中文名重复的 TAG 映射 {name: [tag1, tag2]}
let selectorScope = {          // TAG 选择器的可选范围（仅战争参加者）
    attacker: null,
    defender: null
};
let selectedTag = {            // 当前选中项
    attacker: -1,
    defender: -1
};
let tagSelectorSide = null;    // TAG 选择器打开时的目标方
let debounceTimer = null;      // 防抖定时器
let isRedBlueSwapped = false;  // 红蓝方切换状态（默认：攻击方=红，防守方=蓝）

// ============================================================================
// 共享工具
// ============================================================================

function callApi(name, ...args) {
    if (!window.pywebview || !window.pywebview.api || typeof window.pywebview.api[name] !== 'function') {
        return Promise.reject(new Error('后端接口尚未就绪，请稍后重试'));
    }
    return window.pywebview.api[name](...args);
}

function showError(message) {
    document.getElementById('error-message').textContent = message || '未知错误';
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

let toastTimer = null;

function showToast(message) {
    const el = document.getElementById('toast');
    if (!el) return;
    el.textContent = message;
    el.classList.remove('hidden', 'fade-out');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
        el.classList.add('fade-out');
        setTimeout(() => el.classList.add('hidden'), 260);
    }, 3800);
}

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

    try { await callApi('set_theme', theme); } catch (e) {}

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

updateThemeButton(currentTheme);

// ============================================================================
// 窗口控制
// ============================================================================

function minimizeWindow() {
    callApi('minimize_window').catch(() => {});
}

function closeWindow() {
    callApi('close_window').catch(() => {});
}

// ============================================================================
// 侧栏导航
// ============================================================================

function setTabsEnabled(enabled) {
    for (const tab of ['table', 'war']) {
        const btn = document.querySelector(`.nav-item[data-tab="${tab}"]`);
        if (!btn) continue;
        btn.classList.toggle('disabled', !enabled);
        btn.setAttribute('aria-disabled', enabled ? 'false' : 'true');
        btn.title = enabled ? (tab === 'table' ? '表格' : '战争') : '导入存档后可用';
    }
}

function switchTab(tab) {
    // 未完成存档解析时，表格 / 战争页不可进入；即使被强行调用也不切换
    if (tab !== 'save' && !saveReady) return;

    document.querySelectorAll('.nav-item').forEach(btn => {
        btn.classList.toggle('active', btn.getAttribute('data-tab') === tab);
    });
    document.querySelectorAll('.page').forEach(page => {
        page.classList.toggle('active', page.id === 'page-' + tab);
    });

    if (tab === 'table') {
        renderTable();
    } else if (tab === 'war' && saveReady && warSummary) {
        // 页面可见后重新渲染，以便正确计算标题宽度
        updatePreview();
    }
}

// ============================================================================
// API 就绪检测
// ============================================================================

window.addEventListener('pywebviewready', async function() {
    try {
        const savedTheme = await pywebview.api.get_theme();
        if (savedTheme && THEMES.includes(savedTheme)) {
            currentTheme = savedTheme;
            document.documentElement.setAttribute('data-theme', savedTheme);
            updateThemeButton(savedTheme);
        }
    } catch (e) {}

    const overlay = document.getElementById('loading-overlay');
    if (overlay) {
        overlay.classList.add('fade-out');
        setTimeout(() => { overlay.remove(); }, 200);
    }

    setTabsEnabled(false);
    searchGameDirectory();
});

// ============================================================================
// 游戏路径
// ============================================================================

let gamePath = '';
let gameInstalled = false;
let gameInstalling = false;

function showGameSearching(searching) {
    const search = document.getElementById('game-search');
    const panel = document.getElementById('game-path-panel');
    if (search) search.classList.toggle('hidden', !searching);
    if (panel) panel.classList.toggle('hidden', searching);
}

function setGameStatus(html, className) {
    const el = document.getElementById('game-status');
    if (!el) return;
    el.className = 'game-status' + (className ? ' ' + className : '');
    el.innerHTML = html;
}

function gameReadyStatus() {
    return '<span class="game-status-ok">✓ 资源已就绪</span>'
        + '<span class="game-status-hint">地图与旗帜文件已安装</span>';
}

function setGamePath(path) {
    gamePath = path || '';
    const input = document.getElementById('game-path');
    if (input) {
        input.value = gamePath;
        input.title = gamePath;
    }
}

async function searchGameDirectory() {
    showGameSearching(true);
    setGameStatus('');

    try {
        // 至少展示一小段搜索动画，避免启动时状态一闪而过
        const [result] = await Promise.all([
            callApi('search_game_directory'),
            new Promise(resolve => setTimeout(resolve, 500)),
        ]);
        setGamePath(result && result.path);
        gameInstalled = !!(result && result.installed);
        showGameSearching(false);

        if (gameInstalled) {
            setGameStatus(gameReadyStatus());
        } else if (gamePath) {
            await installGameResources();
        } else {
            setGameStatus('未找到《欧陆风云4》，请手动选择包含 eu4.exe 的游戏目录。', 'game-status-warn');
        }
    } catch (e) {
        showGameSearching(false);
        setGameStatus(escapeHtml(e.message || String(e)), 'game-status-error');
    }
}

async function browseGameDir() {
    if (gameInstalling) return;

    try {
        const dirPath = await callApi('select_game_directory');
        if (!dirPath) return;
        setGamePath(dirPath);

        if (gameInstalled) {
            setGameStatus(gameReadyStatus());
        } else {
            await installGameResources();
        }
    } catch (e) {
        setGameStatus(escapeHtml(e.message || String(e)), 'game-status-error');
    }
}

async function installGameResources() {
    if (!gamePath || gameInstalling) return;

    const selectBtn = document.getElementById('btn-select-game');
    gameInstalling = true;
    if (selectBtn) selectBtn.disabled = true;
    setGameStatus('<span class="spinner"></span><span>正在复制游戏资源……</span>');

    try {
        const result = await callApi('perform_installation', gamePath);
        if (result && result.success) {
            gameInstalled = true;
            setGameStatus(gameReadyStatus());
        } else {
            gameInstalled = false;
            const message = (result && result.error) || '安装资源文件失败';
            setGameStatus(
                '<span class="game-status-error">' + escapeHtml(message) + '</span>' +
                '<button class="game-status-retry" onclick="installGameResources()">重试</button>'
            );
        }
    } catch (e) {
        gameInstalled = false;
        setGameStatus(
            '<span class="game-status-error">' + escapeHtml(e.message || String(e)) + '</span>' +
            '<button class="game-status-retry" onclick="installGameResources()">重试</button>'
        );
    } finally {
        gameInstalling = false;
        if (selectBtn) selectBtn.disabled = false;
    }
}

// ============================================================================
// 存档操作
// ============================================================================

function showParsing(show) {
    const parsing = document.getElementById('save-parsing');
    const empty = document.getElementById('save-empty');
    const info = document.getElementById('save-info');
    const selectBtn = document.getElementById('btn-select-save');
    const closeBtn = document.getElementById('btn-close-save');

    parsing.classList.toggle('hidden', !show);
    selectBtn.disabled = show;
    if (closeBtn) closeBtn.disabled = show || !saveReady;

    if (show) {
        empty.classList.add('hidden');
        info.classList.add('hidden');
    } else if (saveReady) {
        empty.classList.add('hidden');
        info.classList.remove('hidden');
    } else {
        empty.classList.remove('hidden');
        info.classList.add('hidden');
    }
}

async function selectSaveFile() {
    if (saveBusy) return;
    try {
        const filepath = await callApi('select_save_file');
        if (!filepath) return;
        await loadSave(filepath);
    } catch (e) {
        showError(e.message || String(e));
    }
}

async function loadSave(filepath) {
    if (saveBusy) return;
    saveBusy = true;
    saveReady = false;
    setTabsEnabled(false);
    showParsing(true);

    try {
        const data = await callApi('load_save', filepath);
        if (!data || data.error) {
            await resetSaveState(true);
            showParsing(false);
            showError((data && data.error) ? data.error : '解析存档失败');
            return;
        }
        await applySavePayload(data);
        showParsing(false);
    } catch (e) {
        await resetSaveState(true);
        showParsing(false);
        showError(e.message || String(e));
    } finally {
        saveBusy = false;
    }
}

async function applySavePayload(data) {
    saveInfo = data.save || {};
    warOptions = data.wars || [];
    selectedWarId = data.selectedWarId || null;

    applyTableData(data.table);
    renderSaveInfo();

    saveReady = true;
    setTabsEnabled(true);
    renderWarOptions();

    if (data.war) {
        await applyWarSummary(data.war);
    } else {
        clearWarView();
    }
}

function renderSaveInfo() {
    const box = document.getElementById('save-info');
    if (!box || !saveInfo) return;

    const s = saveInfo;
    const mods = Array.isArray(s.mods) ? s.mods.length : 0;
    const elapsed = s.elapsedMs ? (s.elapsedMs / 1000).toFixed(2) + 's' : '—';
    const warText = `${s.warCount || 0} 场（活跃 ${s.activeWarCount || 0} / 历史 ${s.historyWarCount || 0}）`;

    box.innerHTML = `
        <div class="save-info-title">
            <span class="save-info-date">${escapeHtml(s.date || '—')}</span>
            <span class="chip chip-green">${s.playerCount || 0} 名玩家</span>
        </div>
        <div class="save-file-row">
            <span class="save-file-name" title="${escapeHtml(s.path || '')}">${escapeHtml(s.filename || '')}</span>
        </div>
        <div class="save-info-grid">
            <div class="info-item"><span class="info-label">版本</span><span class="info-value">${escapeHtml(s.version || '—')}</span></div>
            <div class="info-item"><span class="info-label">模式</span><span class="info-value">${s.multiplayer ? '多人' : '单人'}</span></div>
            <div class="info-item"><span class="info-label">模组</span><span class="info-value">${mods ? mods + ' 个' : '无'}</span></div>
            <div class="info-item"><span class="info-label">可选战争</span><span class="info-value">${escapeHtml(warText)}</span></div>
            <div class="info-item"><span class="info-label">解析耗时</span><span class="info-value">${escapeHtml(elapsed)}</span></div>
        </div>
    `;
    box.classList.remove('hidden');
    document.getElementById('save-empty').classList.add('hidden');
    document.getElementById('btn-close-save').disabled = false;
}

async function resetSaveState(notifyBackend) {
    saveReady = false;
    saveInfo = null;
    warOptions = [];
    selectedWarId = null;

    if (notifyBackend) {
        try { await callApi('close_save'); } catch (e) {}
    }

    setTabsEnabled(false);
    showParsing(false);

    const info = document.getElementById('save-info');
    info.classList.add('hidden');
    info.innerHTML = '';
    document.getElementById('save-empty').classList.remove('hidden');
    document.getElementById('btn-close-save').disabled = true;

    clearTableData();
    clearWarView();
}

async function closeSave() {
    if (!saveReady && !saveInfo) return;
    await resetSaveState(true);
    switchTab('save');
}

// ============================================================================
// 战争选择
// ============================================================================

function renderWarOptions() {
    const select = document.getElementById('war-select');
    select.innerHTML = '';

    if (!warOptions.length) {
        const opt = document.createElement('option');
        opt.value = '';
        opt.textContent = '没有双方均有玩家参战的战争';
        select.appendChild(opt);
        select.value = '';
        select.disabled = true;
        return;
    }

    select.disabled = false;
    const groups = { active: [], history: [] };
    for (const war of warOptions) {
        (war.type === 'history' ? groups.history : groups.active).push(war);
    }

    const addGroup = (label, items) => {
        if (!items.length) return;
        const og = document.createElement('optgroup');
        og.label = label;
        for (const war of items) {
            const opt = document.createElement('option');
            opt.value = war.id;
            let text = war.name;
            if (war.type === 'history' && war.start_date) {
                text = `${war.name}（${war.start_date.split('.')[0]}）`;
            }
            opt.textContent = text;
            og.appendChild(opt);
        }
        select.appendChild(og);
    };

    addGroup('活跃战争', groups.active);
    addGroup('历史战争', groups.history);

    if (selectedWarId) {
        select.value = selectedWarId;
    }
}

function renderWarMeta() {
    const el = document.getElementById('war-meta');
    const subtitle = document.getElementById('war-subtitle');
    if (!warSummary) {
        el.textContent = '';
        subtitle.textContent = '选择一场活跃或历史战争统计战损';
        return;
    }

    const s = warSummary;
    const typeText = s.type === 'history' ? '历史战争' : '活跃战争';
    const dateText = (s.start_date && s.end_date)
        ? `${s.start_date} ~ ${s.end_date}`
        : (s.start_date || '');
    const lossText = Number(s.casualties || 0).toLocaleString('zh-CN');

    el.innerHTML = `
        <span class="chip chip-green">${typeText}</span>
        ${dateText ? `<span class="chip">${escapeHtml(dateText)}</span>` : ''}
        <span class="chip">玩家 ${s.attackers.length} vs ${s.defenders.length}</span>
        <span class="chip">总战损 ${escapeHtml(lossText)}</span>
    `;
    subtitle.textContent = s.name || '';
}

async function onWarSelectChange() {
    const select = document.getElementById('war-select');
    const warId = select.value;
    if (!saveReady || !warId) return;

    select.disabled = true;
    try {
        const summary = await callApi('select_war', warId);
        selectedWarId = warId;
        await applyWarSummary(summary);
    } catch (e) {
        showError(e.message || String(e));
        select.value = selectedWarId || '';
    } finally {
        select.disabled = warOptions.length === 0;
    }
}

async function applyWarSummary(summary) {
    warSummary = summary;
    duplicateNames = summary.duplicate_names || {};

    try {
        tagNames = await callApi('get_tag_names');
    } catch (e) {
        tagNames = summary.display_names || {};
    }

    attackerTags = (summary.attackers || []).slice();
    defenderTags = (summary.defenders || []).slice();
    selectorScope.attacker = summary.all_attacker_tags ? new Set(summary.all_attacker_tags) : null;
    selectorScope.defender = summary.all_defender_tags ? new Set(summary.all_defender_tags) : null;
    selectedTag.attacker = -1;
    selectedTag.defender = -1;

    const select = document.getElementById('war-select');
    if (summary.id) {
        selectedWarId = summary.id;
        select.value = summary.id;
    }

    renderTagList('attacker');
    renderTagList('defender');
    renderWarMeta();
    updatePreview();
}

function clearWarView() {
    warSummary = null;
    attackerTags = [];
    defenderTags = [];
    tagNames = {};
    duplicateNames = {};
    selectorScope.attacker = null;
    selectorScope.defender = null;
    selectedTag.attacker = -1;
    selectedTag.defender = -1;

    renderWarOptions();
    renderTagList('attacker');
    renderTagList('defender');
    renderWarMeta();

    document.getElementById('table-container').innerHTML =
        '<div class="placeholder">选择战争后，战损表将在此显示</div>';
    document.getElementById('btn-war-export').disabled = true;
    document.getElementById('btn-war-export-map').disabled = true;
}

// ============================================================================
// 红蓝方切换
// ============================================================================

function toggleRedBlueSide() {
    isRedBlueSwapped = !isRedBlueSwapped;
    const toggleEl = document.getElementById('side-toggle');
    const labelEl = document.getElementById('side-toggle-label');
    toggleEl.classList.toggle('swapped', isRedBlueSwapped);
    if (isRedBlueSwapped) {
        labelEl.innerHTML = '<span class="side-toggle-blue">蓝</span><span class="side-toggle-slash">/</span><span class="side-toggle-red">红</span>';
    } else {
        labelEl.innerHTML = '<span class="side-toggle-red">红</span><span class="side-toggle-slash">/</span><span class="side-toggle-blue">蓝</span>';
    }
    debouncedUpdatePreview();
}

// ============================================================================
// TAG 列表管理
// ============================================================================

function renderTagList(side) {
    const listEl = document.getElementById(side + '-list');
    if (!listEl) return;
    const tags = side === 'attacker' ? attackerTags : defenderTags;

    listEl.innerHTML = '';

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
        selectedTag[side] = -1;
    } else {
        selectedTag[side] = index;
    }
    renderTagList(side);
}

function removeSelectedTag(side) {
    const index = selectedTag[side];
    if (index < 0) return;
    if (!saveReady) return;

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
    if (!saveReady || !warSummary) return;
    tagSelectorSide = side;
    const modal = document.getElementById('tag-selector-modal');
    const title = document.getElementById('tag-selector-title');
    title.textContent = side === 'attacker' ? '添加攻击方 TAG' : '添加防守方 TAG';

    document.getElementById('tag-search').value = '';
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

    const scope = tagSelectorSide ? selectorScope[tagSelectorSide] : null;
    let entries = Object.entries(tagNames);

    if (scope) {
        entries = entries.filter(([tag]) => scope.has(tag));
    }

    let filtered = entries;
    if (searchText) {
        filtered = entries.filter(([tag, name]) => {
            return name.toLowerCase().includes(searchText) ||
                   tag.toLowerCase().includes(searchText);
        });
    }

    filtered.sort((a, b) => a[1].localeCompare(b[1], 'zh-CN'));

    const usedTags = new Set([...attackerTags, ...defenderTags]);

    listEl.innerHTML = '';
    filtered.forEach(([tag, name]) => {
        const item = document.createElement('div');
        item.className = 'tag-selector-item';

        if (usedTags.has(tag)) {
            item.classList.add('disabled');
        }

        const nameSpan = document.createElement('span');
        nameSpan.className = 'selector-name';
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

        if (!usedTags.has(tag)) {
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
    const container = document.getElementById('table-container');
    const exportBtn = document.getElementById('btn-war-export');
    const mapBtn = document.getElementById('btn-war-export-map');

    // 未完成解析或未选择战争时，即使页面被强行打开也不显示任何数据
    if (!saveReady || !warSummary) {
        container.innerHTML = '<div class="placeholder">选择战争后，战损表将在此显示</div>';
        if (exportBtn) exportBtn.disabled = true;
        if (mapBtn) mapBtn.disabled = true;
        return;
    }

    if (attackerTags.length === 0 || defenderTags.length === 0) {
        container.innerHTML = '<div class="placeholder">请配置攻击方和防守方 TAG 列表</div>';
        exportBtn.disabled = true;
        mapBtn.disabled = true;
        return;
    }

    try {
        const result = await callApi('calculate_casualties', attackerTags, defenderTags);

        attackerTags = result.sorted_attacker_tags;
        defenderTags = result.sorted_defender_tags;
        selectedTag.attacker = -1;
        selectedTag.defender = -1;
        renderTagList('attacker');
        renderTagList('defender');

        renderCasualtiesTable(result);

        exportBtn.disabled = false;
        mapBtn.disabled = false;
    } catch (e) {
        showError(e.message || String(e));
    }
}

function renderCasualtiesTable(result) {
    if (!saveReady || !warSummary) return;

    const containerEl = document.getElementById('table-container');
    const { attacker_data, defender_data, attacker_total, defender_total } = result;
    const warName = warSummary.name || '';

    const attMaxContribution = attacker_data.length ? Math.max(...attacker_data.map(d => d.contribution)) : 0;
    const defMaxContribution = defender_data.length ? Math.max(...defender_data.map(d => d.contribution)) : 0;

    let html = '';
    html += `<div class="war-title" id="war-title-el">${escapeHtml(warName)}</div>`;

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

    // 动态计算战争标题字号：一行能放下时放大到 [16px, 24px]
    const titleEl = document.getElementById('war-title-el');
    if (titleEl) {
        const containerWidth = containerEl.clientWidth - 16;
        const baseFontSize = 16;
        const maxFontSize = 24;

        const canvas = document.createElement('canvas');
        const ctx = canvas.getContext('2d');
        ctx.font = `700 ${baseFontSize}px "Microsoft YaHei", "PingFang SC", sans-serif`;
        const textWidth = ctx.measureText(titleEl.textContent).width;

        if (textWidth > 0 && containerWidth > 0) {
            if (textWidth <= containerWidth) {
                const fitFontSize = (containerWidth / textWidth) * baseFontSize;
                const clamped = Math.min(maxFontSize, Math.max(baseFontSize, fitFontSize));
                titleEl.style.fontSize = clamped + 'px';
            } else {
                titleEl.style.fontSize = baseFontSize + 'px';
            }
        }
    }
}

// ============================================================================
// 导出
// ============================================================================

async function exportTableImage() {
    if (!saveReady || !warSummary) return;

    try {
        const container = document.getElementById('table-container');
        if (!container) {
            showError('表格区域不存在');
            return;
        }

        const titleEl = container.querySelector('.war-title');
        if (titleEl) {
            const accentColor = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim();
            titleEl.style.setProperty('background', 'none', 'important');
            titleEl.style.setProperty('-webkit-text-fill-color', accentColor, 'important');
            titleEl.style.setProperty('color', accentColor, 'important');
        }

        const canvas = await html2canvas(container, {
            backgroundColor: getComputedStyle(document.documentElement).getPropertyValue('--bg-secondary').trim(),
            scale: 2,
            useCORS: true,
            logging: false
        });

        if (titleEl) {
            titleEl.style.removeProperty('background');
            titleEl.style.removeProperty('-webkit-text-fill-color');
            titleEl.style.removeProperty('color');
        }

        const dataUrl = canvas.toDataURL('image/png');
        const base64Data = dataUrl.split(',')[1];

        const savedPath = await callApi('save_screenshot');
        if (!savedPath) return;

        await callApi('save_base64_image', base64Data, savedPath);
        showInfo('导出成功', '已保存至: ' + savedPath);
    } catch (e) {
        showError(e.message || String(e));
    }
}

async function exportMap() {
    if (!saveReady || !warSummary) return;

    try {
        const savedPath = await callApi('export_map');
        if (savedPath) {
            showInfo('导出成功', '地图已保存至: ' + savedPath);
        }
    } catch (e) {
        showError(e.message || String(e));
    }
}

// ============================================================================
// 键盘快捷键
// ============================================================================

document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        closeError();
        closeInfo();
        closeTagSelector();
        closeCountryModal();
        closeColumnModal();
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'o') {
        e.preventDefault();
        selectSaveFile();
    }
});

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
    div.textContent = text == null ? '' : text;
    return div.innerHTML;
}
