/* ============================================================================
   EU4 国家信息表格 — 表格页逻辑
   ============================================================================ */

const GROUP_SLUG = {
    '经济': 'econ',
    '发展': 'dev',
    '军事': 'mil',
    '点数': 'points',
    '外交': 'diplo',
    '科技': 'tech',
    '其他': 'misc',
};

const GROUP_ORDER = ['经济', '发展', '军事', '点数', '外交', '科技', '其他'];

const tableState = {
    data: null,
    catalog: [],
    columnMap: new Map(),
    columnIndex: new Map(),
    columns: [],
    tagSet: new Set(),
    countryMap: new Map(),
    sortKey: 'development',
    sortDir: 'desc',
};

/* ============================================================================
   工具
   ============================================================================ */

function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;',
    }[ch]));
}

/* ============================================================================
   数据应用 / 清空
   ============================================================================ */

function applyTableData(result) {
    tableState.data = result;
    tableState.catalog = Array.isArray(result.columns) ? result.columns : [];
    tableState.columnMap = new Map(tableState.catalog.map((c) => [c.key, c]));
    tableState.columnIndex = new Map(tableState.catalog.map((c, i) => [c.key, i]));

    const saved = Array.isArray(result.savedColumns)
        ? result.savedColumns.filter((key) => tableState.columnMap.has(key))
        : null;

    if (saved !== null) {
        tableState.columns = saved;
    } else {
        tableState.columns = [...(result.defaultColumns || [])];
        // 首次使用：把默认列写入 .cache，方便后续在文件中扩展配置
        persistColumns();
    }

    tableState.tagSet = new Set(result.defaultTags || []);
    tableState.countryMap = new Map((result.countries || []).map((c) => [c.tag, c]));
    tableState.sortKey = 'development';
    tableState.sortDir = 'desc';

    document.getElementById('btn-countries').disabled = false;
    document.getElementById('btn-columns').disabled = false;
    document.getElementById('btn-table-export').disabled = false;

    renderSaveSummary();
    renderTable();
}

function clearTableData() {
    tableState.data = null;
    tableState.catalog = [];
    tableState.columnMap = new Map();
    tableState.columnIndex = new Map();
    tableState.columns = [];
    tableState.tagSet = new Set();
    tableState.countryMap = new Map();

    document.getElementById('btn-countries').disabled = true;
    document.getElementById('btn-columns').disabled = true;
    document.getElementById('btn-table-export').disabled = true;

    document.getElementById('table-title').textContent = '国家信息表';
    document.getElementById('table-subtitle').textContent = '导入存档后自动生成';
    document.getElementById('table-stats').innerHTML = '';
    document.getElementById('table-footer-info').textContent = '等待导入存档';
    document.getElementById('table-head').innerHTML = '';
    document.getElementById('table-body').innerHTML = '';
    document.getElementById('data-table').classList.add('hidden');
    setEmptyState();
}

function persistColumns() {
    callApi('save_columns', tableState.columns)
        .then((res) => {
            if (res && res.error) showToast(res.error);
        })
        .catch(() => {
            /* 后端未就绪时忽略（例如浏览器预览） */
        });
}

/* ============================================================================
   顶部摘要
   ============================================================================ */

function renderSaveSummary() {
    const data = tableState.data;
    const box = document.getElementById('table-stats');
    if (!data) {
        box.innerHTML = '';
        return;
    }

    const save = data.save || {};
    const rows = visibleRows();
    document.getElementById('table-subtitle').textContent = save.filename || '已载入存档';

    box.innerHTML = `
        <span class="chip chip-green">${rows.length} 个国家</span>
        <span class="chip">${tableState.columns.length} 列</span>
        ${save.multiplayer ? '<span class="chip">多人局</span>' : '<span class="chip">单人局</span>'}
    `;
}

/* ============================================================================
   表格渲染
   ============================================================================ */

function setEmptyState() {
    const el = document.getElementById('empty-state');
    if (!el) return;
    el.innerHTML = '<button class="btn btn-primary" onclick="switchTab(\'save\')">前往存档页导入</button>';
}

function visibleRows() {
    if (!tableState.data) return [];
    const rows = [];
    for (const tag of tableState.tagSet) {
        const country = tableState.countryMap.get(tag);
        if (country) rows.push(country);
    }
    sortRows(rows);
    return rows;
}

function sortRows(rows) {
    const key = tableState.sortKey;
    const dir = tableState.sortDir === 'asc' ? 1 : -1;

    rows.sort((a, b) => {
        if (!key || key === 'name') {
            return dir * String(a.name).localeCompare(String(b.name), 'zh-CN');
        }
        if (key === 'tag') {
            return dir * String(a.tag).localeCompare(String(b.tag));
        }
        const va = a.metrics ? Number(a.metrics[key]) : 0;
        const vb = b.metrics ? Number(b.metrics[key]) : 0;
        const na = Number.isFinite(va) ? va : -Infinity;
        const nb = Number.isFinite(vb) ? vb : -Infinity;
        if (na === nb) return 0;
        return dir * (na < nb ? -1 : 1);
    });
}

function sortBy(key) {
    if (!tableState.columnMap.has(key)) return;
    if (tableState.sortKey === key) {
        tableState.sortDir = tableState.sortDir === 'desc' ? 'asc' : 'desc';
    } else {
        tableState.sortKey = key;
        tableState.sortDir = 'desc';
    }
    renderTable();
}

function formatValue(kind, value) {
    if (value === null || value === undefined || value === '') return '—';
    const num = Number(value);
    switch (kind) {
        case 'int':
            return Number.isFinite(num) ? Math.round(num).toLocaleString('zh-CN') : '—';
        case 'float0':
            return Number.isFinite(num) ? Math.round(num).toLocaleString('zh-CN') : '—';
        case 'float1':
            return Number.isFinite(num)
                ? num.toLocaleString('zh-CN', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
                : '—';
        case 'float2':
            return Number.isFinite(num)
                ? num.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
                : '—';
        case 'men':
            return Number.isFinite(num) ? Math.round(num).toLocaleString('zh-CN') : '—';
        case 'percent1':
            return Number.isFinite(num) ? num.toFixed(1) + '%' : '—';
        case 'rank':
            return ({ 1: '公国', 2: '王国', 3: '帝国' }[Math.round(num)] || Math.round(num));
        default:
            return esc(value);
    }
}

function cellClass(key, country) {
    const value = country.metrics ? Number(country.metrics[key]) : 0;
    if (value === null || value === undefined || Number.isNaN(value)) return 'cell-muted';
    if (key === 'debt' && value > 0) return 'cell-danger';
    if (key === 'monthly_income' && value < 0) return 'cell-danger';
    if (key === 'war_exhaustion' && value >= 5) return 'cell-warn';
    if (key === 'corruption' && value >= 3) return 'cell-warn';
    if (key === 'overextension' && value >= 100) return 'cell-danger';
    if (key === 'manpower' && value <= 0) return 'cell-warn';
    return '';
}

function groupSlug(group) {
    return GROUP_SLUG[group] || 'misc';
}

function renderTable() {
    const table = document.getElementById('data-table');
    const empty = document.getElementById('empty-state');
    const head = document.getElementById('table-head');
    const body = document.getElementById('table-body');

    if (!tableState.data) {
        setEmptyState();
        empty.classList.remove('hidden');
        table.classList.add('hidden');
        document.getElementById('table-footer-info').textContent = '等待导入存档';
        document.getElementById('table-stats').innerHTML = '';
        return;
    }

    const rows = visibleRows();
    if (rows.length === 0) {
        setEmptyState();
        empty.classList.remove('hidden');
        table.classList.add('hidden');
        document.getElementById('table-footer-info').textContent =
            `已载入 ${tableState.data.save.filename}，尚未选择国家`;
        document.getElementById('table-stats').innerHTML =
            `<span class="chip">${tableState.columns.length} 列</span>`;
        return;
    }

    empty.classList.add('hidden');
    table.classList.remove('hidden');

    const wrap = document.getElementById('table-wrap');
    const scrollTop = wrap.scrollTop;
    const scrollLeft = wrap.scrollLeft;

    // 表头
    let headHtml = '<tr><th class="col-country"><span class="th-label">国家</span></th>';
    for (const key of tableState.columns) {
        const col = tableState.columnMap.get(key);
        if (!col) continue;
        const sorted = tableState.sortKey === key;
        const arrow = sorted ? (tableState.sortDir === 'asc' ? '▲' : '▼') : '▼';
        headHtml += `<th class="grp-${groupSlug(col.group)}${sorted ? ' sorted' : ''}" data-key="${key}" title="${esc(col.tooltip || '')}" onclick="sortBy('${key}')">
            <span class="th-label">${esc(col.label)}<span class="sort-arrow">${arrow}</span></span>
        </th>`;
    }
    headHtml += '</tr>';
    head.innerHTML = headHtml;

    // 表体
    const parts = [];
    for (const country of rows) {
        const color = Array.isArray(country.color) ? country.color : [128, 128, 128];
        const [r, g, b] = color;
        const darker = `rgb(${Math.round(r * 0.72)}, ${Math.round(g * 0.72)}, ${Math.round(b * 0.72)})`;
        const lighter = `rgb(${Math.min(255, Math.round(r + (255 - r) * 0.28))}, ${Math.min(255, Math.round(g + (255 - g) * 0.28))}, ${Math.min(255, Math.round(b + (255 - b) * 0.28))})`;

        const playerText = country.playerName
            ? `<span class="player-name" title="${esc(country.playerName)}">${esc(country.playerName)}</span>`
            : (country.isPlayer ? '<span class="player-name">玩家</span>' : '');

        const cells = [];
        for (const key of tableState.columns) {
            const col = tableState.columnMap.get(key);
            if (!col) continue;
            const value = country.metrics ? country.metrics[key] : null;
            cells.push(`<td class="${cellClass(key, country)}">${formatValue(col.kind, value)}</td>`);
        }

        parts.push(`<tr>
            <td class="col-country">
                <div class="country-main">
                    <span class="swatch" style="background:linear-gradient(135deg, ${lighter}, rgb(${r}, ${g}, ${b}) 55%, ${darker})"></span>
                    <div class="country-text">
                        <div class="country-name-row"><span class="country-name" title="${esc(country.name)}">${esc(country.name)}</span></div>
                        <div class="country-sub"><span class="tag-pill">${esc(country.tag)}</span>${playerText}</div>
                    </div>
                    <button class="row-remove" title="从表格移除" onclick="removeCountry('${esc(country.tag)}')">&times;</button>
                </div>
            </td>
            ${cells.join('')}
        </tr>`);
    }
    body.innerHTML = parts.join('');
    wrap.scrollTop = scrollTop;
    wrap.scrollLeft = scrollLeft;

    // 统计信息
    document.getElementById('table-stats').innerHTML = `
        <span class="chip chip-green">${rows.length} 个国家</span>
        <span class="chip">${tableState.columns.length} 列</span>
        ${tableState.data.save.multiplayer ? '<span class="chip">多人局</span>' : '<span class="chip">单人局</span>'}
    `;
    document.getElementById('table-footer-info').textContent =
        `共 ${rows.length} 行 · ${tableState.columns.length} 列 · 存档 ${tableState.data.save.date || '—'}`;
}

/* ============================================================================
   国家的增删
   ============================================================================ */

function openCountryModal() {
    if (!tableState.data) return;
    document.getElementById('country-modal').classList.remove('hidden');
    const search = document.getElementById('country-search');
    search.value = '';
    renderCountryList();
    setTimeout(() => search.focus(), 30);
}

function closeCountryModal() {
    document.getElementById('country-modal').classList.add('hidden');
}

function renderCountryList() {
    const list = document.getElementById('country-list');
    if (!tableState.data) return;

    const search = document.getElementById('country-search').value.trim().toLowerCase();
    const onlyPlayers = document.getElementById('country-filter-player').checked;

    const items = (tableState.data.countries || []).filter((country) => {
        if (country.isAlive === false) return false;
        if (onlyPlayers && !country.isPlayer) return false;
        if (!search) return true;
        return (
            String(country.name).toLowerCase().includes(search) ||
            String(country.tag).toLowerCase().includes(search) ||
            String(country.playerName || '').toLowerCase().includes(search)
        );
    });

    items.sort((a, b) => {
        const pa = tableState.tagSet.has(a.tag) ? 1 : 0;
        const pb = tableState.tagSet.has(b.tag) ? 1 : 0;
        if (pa !== pb) return pb - pa;
        if (a.isPlayer !== b.isPlayer) return a.isPlayer ? -1 : 1;
        const da = a.metrics ? a.metrics.development : 0;
        const db = b.metrics ? b.metrics.development : 0;
        return db - da;
    });

    const parts = [];
    for (const country of items) {
        const checked = tableState.tagSet.has(country.tag);
        const color = Array.isArray(country.color) ? country.color : [128, 128, 128];
        const dev = country.metrics && Number.isFinite(Number(country.metrics.development))
            ? Math.round(Number(country.metrics.development)).toLocaleString('zh-CN')
            : '—';
        parts.push(`<label class="country-row${checked ? ' checked' : ''}" data-tag="${esc(country.tag)}">
            <input type="checkbox" ${checked ? 'checked' : ''}>
            <span class="swatch" style="background:rgb(${color[0]}, ${color[1]}, ${color[2]})"></span>
            <span class="row-name">${esc(country.name)}</span>
            <span class="row-tag">${esc(country.tag)}</span>
            ${country.playerName ? `<span class="row-player">${esc(country.playerName)}</span>` : ''}
            <span class="row-meta">
                ${country.isPlayer ? '<span class="player-badge">玩家</span>' : ''}
                <span class="row-dev">发展度 ${dev}</span>
            </span>
        </label>`);
    }

    list.innerHTML = parts.length
        ? parts.join('')
        : '<div class="save-placeholder" style="padding:18px;text-align:center;">没有匹配的国家</div>';
    updateCountryCount();
}

function updateCountryCount() {
    document.getElementById('country-count').textContent = `已选 ${tableState.tagSet.size} 个国家`;
}

function toggleCountry(tag) {
    if (tableState.tagSet.has(tag)) {
        tableState.tagSet.delete(tag);
    } else {
        tableState.tagSet.add(tag);
    }
    const row = document.querySelector(`.country-row[data-tag="${CSS.escape(tag)}"]`);
    if (row) {
        row.classList.toggle('checked', tableState.tagSet.has(tag));
        const checkbox = row.querySelector('input[type="checkbox"]');
        if (checkbox) checkbox.checked = tableState.tagSet.has(tag);
    }
    updateCountryCount();
    renderTable();
}

function removeCountry(tag) {
    tableState.tagSet.delete(tag);
    renderTable();
    if (!document.getElementById('country-modal').classList.contains('hidden')) {
        renderCountryList();
    }
}

function selectAllPlayers() {
    const players = tableState.data ? (tableState.data.players || []) : [];
    for (const player of players) {
        if (tableState.countryMap.has(player.tag)) tableState.tagSet.add(player.tag);
    }
    renderCountryList();
    renderTable();
}

function clearCountries() {
    tableState.tagSet.clear();
    renderCountryList();
    renderTable();
}

/* ============================================================================
   列的增删
   ============================================================================ */

function openColumnModal() {
    if (!tableState.data) return;
    document.getElementById('column-modal').classList.remove('hidden');
    renderColumnGroups();
}

function closeColumnModal() {
    document.getElementById('column-modal').classList.add('hidden');
}

function renderColumnGroups() {
    const groups = new Map();
    for (const col of tableState.catalog) {
        if (!groups.has(col.group)) groups.set(col.group, []);
        groups.get(col.group).push(col);
    }

    const parts = [];
    for (const group of GROUP_ORDER) {
        const cols = groups.get(group);
        if (!cols) continue;
        const items = cols.map((col) => {
            const checked = tableState.columns.includes(col.key);
            return `<label class="column-item${checked ? ' checked' : ''}" data-key="${col.key}" title="${esc(col.tooltip || '')}">
                <input type="checkbox" ${checked ? 'checked' : ''}>
                <span class="col-label">${esc(col.label)}</span>
                ${col.default ? '<span class="col-default">默认</span>' : ''}
            </label>`;
        }).join('');
        parts.push(`<div class="column-group">
            <div class="column-group-title"><span class="group-dot group-dot-${groupSlug(group)}"></span>${esc(group)}</div>
            <div class="column-items">${items}</div>
        </div>`);
    }

    document.getElementById('column-groups').innerHTML = parts.join('');
    updateColumnCount();
}

function updateColumnCount() {
    document.getElementById('column-count').textContent = `已选 ${tableState.columns.length} 列`;
}

function toggleColumn(key) {
    if (!tableState.columnMap.has(key)) return;
    if (tableState.columns.includes(key)) {
        tableState.columns = tableState.columns.filter((k) => k !== key);
    } else {
        tableState.columns.push(key);
    }
    tableState.columns.sort((a, b) => (tableState.columnIndex.get(a) ?? 0) - (tableState.columnIndex.get(b) ?? 0));
    const item = document.querySelector(`.column-item[data-key="${CSS.escape(key)}"]`);
    if (item) {
        const checked = tableState.columns.includes(key);
        item.classList.toggle('checked', checked);
        const checkbox = item.querySelector('input[type="checkbox"]');
        if (checkbox) checkbox.checked = checked;
    }
    persistColumns();
    updateColumnCount();
    renderTable();
}

function resetColumns() {
    if (!tableState.data) return;
    tableState.columns = [...(tableState.data.defaultColumns || [])];
    persistColumns();
    renderColumnGroups();
    renderTable();
}

/* ============================================================================
   导出 CSV
   ============================================================================ */

async function exportCsv() {
    if (!tableState.data) return;
    if (tableState.tagSet.size === 0) {
        showError('请先选择至少一个国家');
        return;
    }
    if (tableState.columns.length === 0) {
        showError('请先选择至少一列');
        return;
    }

    const button = document.getElementById('btn-table-export');
    const original = button.innerHTML;
    button.disabled = true;
    button.textContent = '导出中...';

    try {
        const tags = visibleRows().map((country) => country.tag);
        const result = await callApi('export_csv', tableState.columns, tags);
        if (!result) {
            showError('导出失败：后端没有返回结果');
        } else if (result.error) {
            showError(result.error);
        } else if (result.saved) {
            showToast('已导出 CSV：' + result.path);
        }
    } catch (err) {
        showError(err && err.message ? err.message : String(err));
    } finally {
        button.disabled = false;
        button.innerHTML = original;
    }
}

/* ============================================================================
   事件绑定
   ============================================================================ */

function bindTableEvents() {
    const countryList = document.getElementById('country-list');
    if (countryList) {
        countryList.addEventListener('click', (e) => {
            const row = e.target.closest('.country-row');
            if (!row) return;
            e.preventDefault();
            const tag = row.getAttribute('data-tag');
            if (tag) toggleCountry(tag);
        });
    }

    const columnGroups = document.getElementById('column-groups');
    if (columnGroups) {
        columnGroups.addEventListener('click', (e) => {
            const item = e.target.closest('.column-item');
            if (!item) return;
            e.preventDefault();
            const key = item.getAttribute('data-key');
            if (key) toggleColumn(key);
        });
    }
}

document.addEventListener('DOMContentLoaded', bindTableEvents);

/* 调试钩子（浏览器预览时可用） */
window.eu4TableDebug = {
    applyData: applyTableData,
    state: tableState,
};
