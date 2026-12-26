/* ============================================================
   DM Helper — клиентский скрипт
   Порядок: конфигурация → DOM → состояние → рендеринг →
            вывод → выполнение команд → ввод → старт
   ============================================================ */

/* ---------- 1. Конфигурация ---------- */

const TABLE_PAGE_SIZE = 50;
const LOG_MAX_LINES = 50;
const REQUEST_TIMEOUT_MS = 8000;
const MAX_FAIL_STREAK = 3;

const MUTATIONS = /^(creature|battle|group|note)\s+(add|remove|defeat|damage|heal|temp|next|turn|init|condition|kill|update|end)\b/;
const TABLE_CLOSERS = /^battle\s+end\b/;

/* ---------- 2. DOM ---------- */

const out = document.getElementById('view');
const log = document.getElementById('log');
const inp = document.getElementById('input');
const sendBtn = document.getElementById('send');
const statusEl = document.getElementById('status');
const TOKEN = new URLSearchParams(location.search).get('token') || '';

/* ---------- 3. Состояние ---------- */

const history = [];
const pending = [];
const tempPeak = new Map();

let histIdx = -1;
let lastTableCmd = null;
let inFlight = false;
let failStreak = 0;

/* ---------- 4. Рендеринг: базовая таблица ---------- */

function renderTableBlock(columns, rows, meta) {
    meta = meta || {};
    const state = { sortKey: null, sortDir: 1, filter: '', page: 0 };

    const wrap = document.createElement('div');
    wrap.className = 'table-wrap';

    const head = document.createElement('div');
    head.className = 'table-head';
    if (meta.title) {
        const title = document.createElement('span');
        title.className = 'table-title';
        title.textContent = meta.title;
        head.appendChild(title);
    }
    const search = document.createElement('input');
    search.className = 'table-search';
    search.placeholder = 'Фильтр…';
    search.type = 'search';
    head.appendChild(search);
    wrap.appendChild(head);

    const tbl = document.createElement('table');
    tbl.className = 'dm-table';

    if (columns.some(c => c.width)) {
        const colgroup = document.createElement('colgroup');
        columns.forEach(c => {
            const colEl = document.createElement('col');
            if (c.width) colEl.style.width = c.width;
            colgroup.appendChild(colEl);
        });
        tbl.appendChild(colgroup);
    }

    const thead = document.createElement('thead');
    const tr = document.createElement('tr');
    const ths = [];

    function labelHeaders() {
        ths.forEach((th, i) => {
            const c = columns[i];
            th.textContent = c.label + (state.sortKey === c.key ? (state.sortDir > 0 ? ' ▲' : ' ▼') : '');
        });
    }

    columns.forEach((col) => {
        const th = document.createElement('th');
        th.textContent = col.label;
        if (col.align === 'right') th.classList.add('num');
        th.addEventListener('click', () => {
            if (state.sortKey === col.key) {
                state.sortDir = -state.sortDir;
            } else {
                state.sortKey = col.key;
                state.sortDir = 1;
            }
            state.page = 0;
            render();
            labelHeaders();
        });
        tr.appendChild(th);
        ths.push(th);
    });
    labelHeaders();
    thead.appendChild(tr);
    tbl.appendChild(thead);
    const tbody = document.createElement('tbody');
    tbl.appendChild(tbody);
    wrap.appendChild(tbl);

    const pager = document.createElement('div');
    pager.className = 'table-pager';
    wrap.appendChild(pager);

    const footer = document.createElement('div');
    footer.className = 'table-footer';
    wrap.appendChild(footer);

    function getFiltered() {
        const f = state.filter.toLowerCase();
        let arr = rows.filter(r => {
            if (!f) return true;
            return columns.some(c => {
                const v = c.format ? c.format(r) : r[c.key];
                return String(v ?? '').toLowerCase().includes(f);
            });
        });
        if (state.sortKey) {
            const k = state.sortKey;
            const col = columns.find(c => c.key === k);
            const dir = state.sortDir;
            arr = arr.slice().sort((a, b) => {
                let av = col && col.sortValue ? col.sortValue(a) : a[k];
                let bv = col && col.sortValue ? col.sortValue(b) : b[k];
                if (typeof av === 'number' && typeof bv === 'number') {
                    return (av - bv) * dir;
                }
                av = String(av ?? '').toLowerCase();
                bv = String(bv ?? '').toLowerCase();
                if (av < bv) return -1 * dir;
                if (av > bv) return 1 * dir;
                return 0;
            });
        }
        return arr;
    }

    function render() {
        const filtered = getFiltered();
        const totalPages = Math.max(1, Math.ceil(filtered.length / TABLE_PAGE_SIZE));
        if (state.page >= totalPages) state.page = totalPages - 1;
        if (state.page < 0) state.page = 0;
        const start = state.page * TABLE_PAGE_SIZE;
        const slice = filtered.slice(start, start + TABLE_PAGE_SIZE);

        tbody.innerHTML = '';
        for (const row of slice) {
            const rtr = document.createElement('tr');
            for (const col of columns) {
                const td = document.createElement('td');
                if (col.render) {
                    const node = col.render(row);
                    if (node) td.appendChild(node);
                } else {
                    let v = col.format ? col.format(row) : row[col.key];
                    if (v === null || v === undefined) v = '—';
                    const text = String(v);
                    td.textContent = text;
                    if (text !== '—') td.title = text;
                }
                if (col.align === 'right') td.classList.add('num');
                rtr.appendChild(td);
            }
            tbody.appendChild(rtr);
        }

        pager.innerHTML = '';
        if (totalPages > 1) {
            const prev = document.createElement('button');
            prev.textContent = '‹';
            prev.disabled = state.page === 0;
            prev.addEventListener('click', () => { state.page--; render(); });
            pager.appendChild(prev);
            const info = document.createElement('span');
            info.className = 'pager-info';
            info.textContent = `${state.page + 1} / ${totalPages}`;
            pager.appendChild(info);
            const next = document.createElement('button');
            next.textContent = '›';
            next.disabled = state.page >= totalPages - 1;
            next.addEventListener('click', () => { state.page++; render(); });
            pager.appendChild(next);
        }

        const parts = [`Показано ${slice.length} из ${filtered.length}`];
        if (filtered.length !== rows.length) {
            parts.push(`(отфильтровано из ${rows.length})`);
        }
        if (meta.hasMore) {
            parts.push('— есть ещё (используйте --limit N или --all)');
        }
        footer.textContent = parts.join(' ');
    }

    search.addEventListener('input', () => {
        state.filter = search.value;
        state.page = 0;
        render();
    });

    render();
    return wrap;
}

/* ---------- 5. Рендеринг: по типам данных ---------- */

function hpBar(hp, maxHp, defeated, temp, tempKey) {
    maxHp = Number(maxHp) || 0;
    hp = Math.max(0, Math.min(Number(hp) || 0, maxHp));
    const pct = maxHp > 0 ? Math.round(hp / maxHp * 100) : 0;

    temp = Math.max(0, Number(temp) || 0);
    let tempPct = null;
    if (temp > 0 && tempKey) {
        const peak = Math.max(tempPeak.get(tempKey) || 0, temp);
        tempPeak.set(tempKey, peak);
        tempPct = Math.round(temp / peak * 100);
    }

    const bar = document.createElement('div');
    bar.className = 'hp-bar' + (defeated ? ' dead' : '');

    const fill = document.createElement('div');
    fill.className = 'hp-fill';
    fill.style.width = (defeated ? 0 : pct) + '%';
    if (!defeated) {
        if (pct <= 25) fill.classList.add('low');
        else if (pct <= 60) fill.classList.add('mid');
    }
    bar.appendChild(fill);

    if (tempPct !== null) {
        const overlay = document.createElement('div');
        overlay.className = 'hp-temp';
        overlay.style.width = tempPct + '%';
        bar.appendChild(overlay);
    }

    const label = document.createElement('span');
    label.className = 'hp-num';
    label.textContent = defeated
        ? `0/${maxHp} ✝`
        : `${hp}/${maxHp}` + (temp > 0 ? ` +${temp}` : '');
    bar.appendChild(label);

    bar.title = tempPct !== null
        ? `HP: ${hp}/${maxHp} (${pct}%) • Врем. HP: ${temp} из пика ${tempPeak.get(tempKey)}`
        : `HP: ${hp}/${maxHp} (${pct}%)`;
    return bar;
}

function renderCreatureList(p) {
    const isBestiary = p.catalog === 'bestiary';
    const items = p.items || [];
    if (isBestiary) {
        return renderTableBlock(
            [
                { key: 'id', label: 'ID', width: '15%' },
                { key: 'name', label: 'Имя', width: '37%' },
                { key: 'hp', label: 'HP', width: '11%' },
                { key: 'ac', label: 'КД', width: '7%' },
                { key: 'cr', label: 'Опасность', width: '10%' },
                { key: 'creature_type', label: 'Тип', width: '10%' },
                { key: 'size', label: 'Размер', width: '10%' },
            ],
            items,
            {
                title: `Бестиарий — ${p.total ?? items.length} всего`,
                hasMore: !!p.has_more,
            }
        );
    }
    return renderTableBlock(
        [
            { key: 'id', label: 'ID', width: '15%' },
            { key: 'name', label: 'Имя', width: '37%' },
            { key: 'hp', label: 'HP', width: '11%',
              format: r => `${r.hp}/${r.max_hp ?? r.hp}`,
              sortValue: r => (r.max_hp || 0) ? r.hp / (r.max_hp || 1) : 0,
              render: r => hpBar(r.hp, r.max_hp ?? r.hp) },
            { key: 'ac', label: 'КД', width: '7%' },
            { key: 'bestiary_ref', label: 'В Бестиарии', format: r => r.bestiary_ref ?? '—', width: '15%' },
            { key: 'type', label: 'Тип', width: '15%' },
        ],
        items,
        {
            title: `Персонажи — ${p.total ?? items.length} всего`,
            hasMore: !!p.has_more,
        }
    );
}

function renderGroupList(p) {
    const items = (p.groups || []).map(g => ({
        ...g,
        _total: (g.members || []).reduce((s, m) => s + (m.count || 1), 0),
    }));
    return renderTableBlock(
        [
            { key: 'id', label: 'ID', width: '8%' },
            { key: 'name', label: 'Имя', width: '27%' },
            { key: '_total', label: 'Участников', width: '15%' },
            { key: 'description', label: 'Описание', format: r => r.description || '—', width: '50%' },
        ],
        items,
        {
            title: `Группы — ${p.total ?? items.length} всего`,
            hasMore: !!p.has_more,
        }
    );
}

function renderBattleStatus(p) {
    return renderTableBlock(
        [
            { key: 'init', label: 'Иниц.', align: 'right', width: '7%' },
            { key: 'name', label: 'Имя', width: '45%',
              format: r => (r.is_current ? '▶ ' : '') + r.name },
            { key: 'hp', label: 'HP', width: '11%',
              format: r => `${r.hp}/${r.max_hp}${r.temp_hp ? ' +' + r.temp_hp : ''}${r.is_defeated ? ' ✝' : ''}`,
              sortValue: r => (r.max_hp || 0) ? r.hp / r.max_hp : 0,
              render: r => hpBar(r.hp, r.max_hp, r.is_defeated, r.temp_hp, 'b' + r.id) },
            { key: 'ac', label: 'КД', align: 'right', width: '7%' },
            { key: 'conditions', label: 'Состояния', width: '30%',
              format: r => {
                  const counts = {};
                  for (const c of (r.conditions || [])) counts[c.name] = (counts[c.name] || 0) + 1;
                  const s = Object.entries(counts)
                      .map(([n, k]) => k > 1 ? `${n} ×${k}` : n)
                      .join(', ');
                  return s || '—';
              } },
        ],
        p.combatants || [],
        {
            title: `Сражение ${p.battle_id ?? ''} — раунд ${p.round}`,
            hasMore: false,
        }
    );
}

function renderNoteList(p) {
    return renderTableBlock(
        [
            { key: 'id', label: 'ID', width: '6%' },
            { key: 'subject', label: 'Кому', width: '14%' },
            { key: 'title', label: 'Заголовок', format: r => r.title || '—', width: '18%' },
            { key: 'text', label: 'Текст', width: '56%' },
            { key: 'pinned', label: '📌', format: r => r.pinned ? '📌' : '', width: '6%' },
        ],
        p.facts || [],
        {
            title: `Заметки — ${p.total ?? (p.facts || []).length} всего`,
            hasMore: !!p.has_more,
        }
    );
}

const TABLE_RENDERERS = {
    creature_list: renderCreatureList,
    group_list: renderGroupList,
    battle_status: renderBattleStatus,
    note_list: renderNoteList,
    note_pins: renderNoteList,
    note_find: renderNoteList,
};

/* ---------- 6. Вывод ---------- */

function trimLog() {
    while (log.children.length > LOG_MAX_LINES) log.removeChild(log.firstChild);
    log.scrollTop = log.scrollHeight;
}

function appendLine(text, cls) {
    const div = document.createElement('div');
    if (cls) div.className = cls;
    div.textContent = text;
    log.appendChild(div);
    trimLog();
}

function appendNode(node, kind) {
    if (!node) return;
    if (TABLE_RENDERERS[kind]) {
        out.replaceChildren(node);
    } else {
        log.appendChild(node);
        trimLog();
    }
}

function appendResult(res) {
    if (res.ok && res.payload && TABLE_RENDERERS[res.kind]) {
        appendNode(TABLE_RENDERERS[res.kind](res.payload), res.kind);
        return;
    }
    if (res.text) appendLine(res.text, res.ok ? 'ok' : 'err');
    if (!res.ok && res.error) {
        appendLine('Ошибка: ' + (res.error.message || ''), 'err');
        if (res.error.hint) appendLine('Подсказка: ' + res.error.hint, 'hint');
    }
}

function setConnState(ok, text) {
    statusEl.textContent = text;
    statusEl.classList.toggle('off', !ok);
}

function closeTable(message) {
    lastTableCmd = null;
    out.replaceChildren();
    if (message) appendLine(message, 'hint');
}

/* ---------- 7. Выполнение команд ---------- */

async function exec(command, silent = false) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), REQUEST_TIMEOUT_MS);
    let resp;
    try {
        resp = await fetch('/api/exec', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ command, token: TOKEN }),
            signal: ctrl.signal,
        });
    } finally {
        clearTimeout(timer);
    }
    if (!resp.ok) throw new Error('HTTP ' + resp.status);

    const data = await resp.json();
    failStreak = 0;
    setConnState(true, '• на связи');
    if (!(silent && !data.ok)) appendResult(data);

    if (data.ok && TABLE_RENDERERS[data.kind]) {
        lastTableCmd = command;
    }

    if (data.ok && TABLE_CLOSERS.test(command)) {
        closeTable('Бой завершён — таблица закрыта.');
        return data;
    }

    if (data.ok && MUTATIONS.test(command) && lastTableCmd) {
        try {
            const reread = await exec(lastTableCmd, true);
            if (!reread.ok) closeTable('Источник таблицы недоступен — таблица закрыта.');
        } catch (e) {
            closeTable('Не удалось обновить таблицу — закрыта.');
        }
    }
    return data;
}

function setBusy(busy) {
    sendBtn.disabled = busy;
    document.querySelectorAll('#quickbar button').forEach(b => b.disabled = busy);
}

function run(command, silent = false) {
    command = (command || '').trim();
    if (!command) return;

    if (command === 'clear') {
        closeTable();
        log.replaceChildren();
        setConnState(true, '• на связи');
        return;
    }

    if (inFlight) {
        if (!silent) pending.push(command);
        return;
    }

    if (!silent) {
        history.unshift(command);
        histIdx = -1;
        const echo = document.createElement('div');
        echo.className = 'cmd';
        echo.textContent = '> ' + command;
        appendNode(echo);
    }

    inFlight = true;
    setBusy(true);
    exec(command, silent).catch(e => {
        const aborted = e && e.name === 'AbortError';
        failStreak++;
        setConnState(false, '● нет связи');
        if (!silent) {
            appendLine(aborted
                ? 'Сервер не отвечает больше ' + (REQUEST_TIMEOUT_MS / 1000) + ' с.'
                : 'Ошибка сети: ' + (e && e.message ? e.message : e), 'err');
            if (failStreak >= MAX_FAIL_STREAK) {
                appendLine('Сервер недоступен — проверьте его консоль.', 'hint');
            }
        }
    }).finally(() => {
        inFlight = false;
        setBusy(false);
        const next = pending.shift();
        if (next) run(next);
    });
}

/* ---------- 8. Привязка ввода ---------- */

inp.addEventListener('keydown', e => {
    if (e.key === 'Enter') {
        const v = inp.value; inp.value = '';
        run(v);
    } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        if (histIdx < history.length - 1) inp.value = history[++histIdx] ?? '';
    } else if (e.key === 'ArrowDown') {
        e.preventDefault();
        inp.value = histIdx <= 0 ? '' : (histIdx = histIdx - 1, history[histIdx]);
    } else if (e.key === 'l' && e.ctrlKey) {
        e.preventDefault();
        closeTable();
        log.replaceChildren();
    }
});

sendBtn.addEventListener('click', () => {
    const v = inp.value; inp.value = '';
    run(v);
});

document.querySelectorAll('#quickbar button').forEach(b => {
    b.addEventListener('click', () => run(b.dataset.cmd));
});

/* ---------- 9. Старт ---------- */

(async () => {
    try {
        const r = await fetch('/api/health');
        const d = await r.json();
        statusEl.textContent = '• Модули: ' + (d.modules || []).join(', ');
        appendLine('DM Helper готов. Введите команду или нажмите кнопку.', 'hint');
        appendLine('Подсказка: help — список команд и модулей.', 'hint');
    } catch (e) {
        statusEl.textContent = 'no connection';
        appendLine('Сервер недоступен: ' + e, 'err');
    }
    inp.focus();
})();
