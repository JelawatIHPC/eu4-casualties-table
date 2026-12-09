/* ============================================================================
   EU4 国家选择器 — 表格页 / 战争页共用
   ============================================================================ */

(function () {
    let activeSelector = null;
    let dom = null;

    function escapeCountryHtml(value) {
        return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
            '&': '&amp;',
            '<': '&lt;',
            '>': '&gt;',
            '"': '&quot;',
            "'": '&#39;',
        }[ch]));
    }

    function initDom() {
        if (dom) return true;
        const modal = document.getElementById('country-selector-modal');
        if (!modal) return false;

        dom = {
            modal,
            title: document.getElementById('country-selector-title'),
            subtitle: document.getElementById('country-selector-subtitle'),
            search: document.getElementById('country-selector-search'),
            playerFilter: document.getElementById('country-selector-players'),
            list: document.getElementById('country-selector-list'),
            count: document.getElementById('country-selector-count'),
            allPlayers: modal.querySelector('[data-selector-all-players]'),
            clear: modal.querySelector('[data-selector-clear]'),
            close: modal.querySelectorAll('[data-selector-close]'),
        };
        bindDomEvents();
        return true;
    }

    function bindDomEvents() {
        dom.list.addEventListener('click', (event) => {
            const row = event.target.closest('.country-row');
            if (!row || !activeSelector) return;
            event.preventDefault();
            const tag = row.getAttribute('data-tag');
            if (tag) toggleTag(tag);
        });

        dom.search.addEventListener('input', render);

        dom.playerFilter.addEventListener('change', render);

        if (dom.allPlayers) {
            dom.allPlayers.addEventListener('click', selectAllPlayers);
        }

        if (dom.clear) {
            dom.clear.addEventListener('click', clearSelection);
        }

        dom.close.forEach((button) => {
            button.addEventListener('click', closeSelector);
        });

        document.addEventListener('keydown', (event) => {
            if (event.key === 'Escape' && activeSelector) {
                closeSelector();
            }
        });
    }

    function countriesOf(selector) {
        const source = selector.countries;
        const list = typeof source === 'function' ? source() : source;
        return Array.isArray(list) ? list : [];
    }

    function selectedOf(selector) {
        if (typeof selector.getSelected === 'function') {
            return selector.getSelected();
        }
        return selector.selected;
    }

    function disabledTagsOf(selector) {
        const source = selector.disabledTags;
        const tags = typeof source === 'function' ? source() : source;
        return tags instanceof Set ? tags : new Set(tags || []);
    }

    function ensureSelectedSet(selector) {
        let selected = selectedOf(selector);
        if (!(selected instanceof Set)) {
            selected = new Set(selected || []);
            selector.selected = selected;
            selector.getSelected = null;
        }
        return selected;
    }

    function developmentOf(country) {
        const value = country.metrics && country.metrics.development;
        const num = Number(value);
        return Number.isFinite(num) ? num : 0;
    }

    function countryMatches(country, search, onlyPlayers) {
        if (country.isAlive === false) return false;
        if (onlyPlayers && !country.isPlayer) return false;
        if (!search) return true;
        return (
            String(country.name || '').toLowerCase().includes(search) ||
            String(country.tag || '').toLowerCase().includes(search) ||
            String(country.playerName || '').toLowerCase().includes(search)
        );
    }

    function renderHeader() {
        if (!activeSelector || !dom) return;
        dom.title.textContent = activeSelector.title || '管理国家';
        const subtitle = activeSelector.subtitle || '';
        dom.subtitle.textContent = subtitle;
        dom.subtitle.classList.toggle('hidden', !subtitle);
    }

    function updateCount() {
        if (!activeSelector || !dom) return;
        dom.count.textContent = `已选 ${ensureSelectedSet(activeSelector).size} 个国家`;
    }

    function render() {
        if (!activeSelector || !dom) return;
        renderHeader();

        const selected = ensureSelectedSet(activeSelector);
        const search = dom.search.value.trim().toLowerCase();
        const onlyPlayers = dom.playerFilter.checked;

        const disabledTags = disabledTagsOf(activeSelector);
        const items = countriesOf(activeSelector)
            .filter((country) => countryMatches(country, search, onlyPlayers));
        items.sort((a, b) => {
            const pa = selected.has(a.tag) ? 1 : 0;
            const pb = selected.has(b.tag) ? 1 : 0;
            if (pa !== pb) return pb - pa;
            if (a.isPlayer !== b.isPlayer) return a.isPlayer ? -1 : 1;
            return developmentOf(b) - developmentOf(a);
        });

        const parts = [];
        for (const country of items) {
            const checked = selected.has(country.tag);
            const disabled = disabledTags.has(country.tag);
            const color = Array.isArray(country.color) ? country.color : [128, 128, 128];
            const dev = Number.isFinite(Number(country.metrics && country.metrics.development))
                ? Math.round(Number(country.metrics.development)).toLocaleString('zh-CN')
                : '—';
            parts.push(`<label class="country-row${checked ? ' checked' : ''}${disabled ? ' disabled' : ''}" data-tag="${escapeCountryHtml(country.tag)}">
                <input type="checkbox" ${checked ? 'checked' : ''} ${disabled ? 'disabled' : ''}>
                <span class="swatch" style="background:rgb(${color[0]}, ${color[1]}, ${color[2]})"></span>
                <span class="row-name">${escapeCountryHtml(country.name)}</span>
                <span class="row-tag">${escapeCountryHtml(country.tag)}</span>
                ${country.playerName ? `<span class="row-player">${escapeCountryHtml(country.playerName)}</span>` : ''}
                <span class="row-meta">
                    ${country.isPlayer ? '<span class="player-badge">玩家</span>' : ''}
                    <span class="row-dev">发展度 ${dev}</span>
                </span>
            </label>`);
        }

        dom.list.innerHTML = parts.length
            ? parts.join('')
            : '<div class="save-placeholder" style="padding:18px;text-align:center;">没有匹配的国家</div>';
        updateCount();
    }

    function notifyChange() {
        if (activeSelector && typeof activeSelector.onChange === 'function') {
            activeSelector.onChange(ensureSelectedSet(activeSelector));
        }
    }

    function toggleTag(tag) {
        if (!activeSelector || disabledTagsOf(activeSelector).has(tag)) return;
        const selected = ensureSelectedSet(activeSelector);
        const checked = !selected.has(tag);
        if (checked) {
            selected.add(tag);
        } else {
            selected.delete(tag);
        }

        const row = dom.list.querySelector(`.country-row[data-tag="${CSS.escape(tag)}"]`);
        if (row) {
            row.classList.toggle('checked', checked);
            const checkbox = row.querySelector('input[type="checkbox"]');
            if (checkbox) checkbox.checked = checked;
        }
        updateCount();
        notifyChange();
    }

    function selectAllPlayers() {
        if (!activeSelector) return;
        const selected = ensureSelectedSet(activeSelector);
        const disabledTags = disabledTagsOf(activeSelector);
        for (const country of countriesOf(activeSelector)) {
            if (country.isPlayer && !disabledTags.has(country.tag)) selected.add(country.tag);
        }
        render();
        notifyChange();
    }

    function clearSelection() {
        if (!activeSelector) return;
        ensureSelectedSet(activeSelector).clear();
        render();
        notifyChange();
    }

    function openSelector(selector) {
        if (!initDom()) return;
        activeSelector = selector;
        dom.search.value = '';
        dom.playerFilter.checked = false;
        dom.modal.classList.remove('hidden');
        render();
        setTimeout(() => dom.search.focus(), 30);
    }

    function closeSelector() {
        if (!dom) return;
        dom.modal.classList.add('hidden');
        activeSelector = null;
    }

    function createCountrySelector(options) {
        options = options || {};

        const selector = {
            title: options.title || '管理国家',
            subtitle: options.subtitle || '',
            countries: options.countries !== undefined ? options.countries : [],
            selected: options.selected instanceof Set ? options.selected : new Set(options.selected || []),
            getSelected: typeof options.getSelected === 'function' ? options.getSelected : null,
            disabledTags: options.disabledTags || null,
            onChange: typeof options.onChange === 'function' ? options.onChange : null,
        };

        return {
            open() {
                openSelector(selector);
            },
            close() {
                if (activeSelector === selector) closeSelector();
            },
            refresh() {
                if (activeSelector === selector) render();
            },
            isOpen() {
                return activeSelector === selector;
            },
            setTitle(title, subtitle) {
                selector.title = title || '管理国家';
                if (subtitle !== undefined) selector.subtitle = subtitle || '';
                if (activeSelector === selector) renderHeader();
            },
            setCountries(countries) {
                selector.countries = countries;
                if (activeSelector === selector) render();
            },
            setSelected(selected) {
                selector.getSelected = null;
                selector.selected = selected instanceof Set ? selected : new Set(selected || []);
                if (activeSelector === selector) render();
            },
            getSelected() {
                return ensureSelectedSet(selector);
            },
        };
    }

    window.createCountrySelector = createCountrySelector;
})();
