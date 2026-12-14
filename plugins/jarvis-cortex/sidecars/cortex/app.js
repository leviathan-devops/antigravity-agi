const $ = (id) => document.getElementById(id);

const state = {
  tab: 'threads',        // threads | brain | swarm | rsi
  brainSub: 'au',        // au | csa | kb | mailbox
  search: '',
  health: null,

  // Threads
  threads: [],
  selectedThreadSlug: null,
  threadDetail: null,
  activeMicroTab: 'main',

  // Ars Umbris
  auGraphs: [],
  selectedAuGraph: 'JESL',
  auGraphData: null,
  selectedAuCardKey: null,
  auCardDetail: null,

  // TDAI CSAs & KB
  csas: [],
  selectedCsaId: null,
  kbCards: [],
  kbProjects: [],
  selectedKbId: null,

  // Mailbox
  mailbox: null,
  mailboxStatusFilter: 'pending',
  selectedMailboxKey: null,
  mailboxInspectorTab: 'rendered',

  // Swarm
  swarmsData: null,
  selectedSwarmId: null,
  selectedSwarmTaskId: null,

  // RSI
  rsiData: null,

  // Live Context Window & Working-Memory Telemetry
  contextData: null,
  selectedContextConvId: '',
  inspectorMode: null, // null | 'context'
  _sig: {},
};

function esc(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function showToast(msg, isErr = false) {
  const el = $('toast');
  el.textContent = msg;
  el.style.borderColor = isErr ? 'var(--cx-red)' : 'var(--cx-primary)';
  el.classList.remove('hidden');
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add('hidden'), 3200);
}

function getSidecarToken() {
  const params = new URLSearchParams(location.search);
  return params.get('token') || params.get('_sidecar_token') || window.__AGY_SIDECAR_TOKEN__ || '';
}

function withToken(rawPath) {
  const tok = getSidecarToken();
  if (!tok || rawPath.includes('token=')) return rawPath;
  const sep = rawPath.includes('?') ? '&' : '?';
  return `${rawPath}${sep}token=${encodeURIComponent(tok)}`;
}

async function apiGet(path) {
  const tok = getSidecarToken();
  const headers = {};
  if (tok) headers['X-Sidecar-Token'] = tok;
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 15000);
  try {
    const res = await fetch(withToken(path), { method: 'GET', headers, signal: ctrl.signal });
    const raw = await res.text();
    let json = {};
    try {
      json = raw ? JSON.parse(raw) : {};
    } catch {
      throw new Error(`${path}: HTTP ${res.status} non-JSON`);
    }
    if (!res.ok) throw new Error(json.error || `${path}: ${res.status}`);
    return json;
  } finally {
    clearTimeout(timer);
  }
}

async function apiPost(path, payload) {
  const tok = getSidecarToken();
  const headers = { 'Content-Type': 'application/json' };
  if (tok) headers['X-Sidecar-Token'] = tok;
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 15000);
  try {
    const res = await fetch(withToken(path), {
      method: 'POST',
      headers,
      body: JSON.stringify(payload),
      signal: ctrl.signal,
    });
    const raw = await res.text();
    let json = {};
    try {
      json = raw ? JSON.parse(raw) : {};
    } catch {
      throw new Error(`${path}: HTTP ${res.status} non-JSON`);
    }
    if (!res.ok) throw new Error(json.error || `${path}: ${res.status}`);
    return json;
  } finally {
    clearTimeout(timer);
  }
}

function fmtDate(msOrStr) {
  if (!msOrStr) return '—';
  const d = typeof msOrStr === 'number' ? new Date(msOrStr) : new Date(String(msOrStr));
  if (Number.isNaN(d.getTime())) return String(msOrStr);
  return d.toISOString().slice(0, 16).replace('T', ' ');
}

function matchesSearch(text) {
  const q = state.search.trim().toLowerCase();
  if (!q) return true;
  return String(text || '').toLowerCase().includes(q);
}

function updateClearSpotlightBtn() {
  const active =
    (state.tab === 'threads' && Boolean(state.selectedThreadSlug)) ||
    (state.tab === 'brain' && state.brainSub === 'au' && Boolean(state.selectedAuCardKey));
  $('btn-clear-spotlight').classList.toggle('hidden', !active);
}

function openInspector(kickerHtml, title, bodyHtml, { resetScroll = true, mode = null } = {}) {
  state.inspectorMode = mode;
  const ctxPill = $('context-pill');
  if (ctxPill) ctxPill.classList.toggle('active', mode === 'context');
  $('inspector-kicker').innerHTML = kickerHtml;
  $('inspector-title').textContent = title;
  $('inspector-body').innerHTML = bodyHtml;
  $('inspector').classList.remove('hidden');
  if (resetScroll) $('inspector-body').scrollTop = 0;
  updateClearSpotlightBtn();
}

function renderMarkdown(md) {
  const lines = String(md || '').replace(/\r\n/g, '\n').split('\n');
  const out = [];
  let inList = false;
  const inlineFmt = (s) =>
    esc(s)
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
      .replace(/^([A-Z][A-Z0-9 _/-]{1,26}:)(\s+)/, '<span class="kv-label">$1</span>$2');

  for (const raw of lines) {
    const line = raw.trim();
    if (!line || (line.startsWith('<!--') && line.endsWith('-->'))) {
      if (inList) {
        out.push('</ul>');
        inList = false;
      }
      continue;
    }
    if (line === '---') {
      if (inList) {
        out.push('</ul>');
        inList = false;
      }
      out.push('<hr>');
    } else if (line.startsWith('### ')) {
      if (inList) { out.push('</ul>'); inList = false; }
      out.push(`<h3>${inlineFmt(line.slice(4))}</h3>`);
    } else if (line.startsWith('## ')) {
      if (inList) { out.push('</ul>'); inList = false; }
      out.push(`<h2>${inlineFmt(line.slice(3))}</h2>`);
    } else if (line.startsWith('# ')) {
      if (inList) { out.push('</ul>'); inList = false; }
      out.push(`<h1>${inlineFmt(line.slice(2))}</h1>`);
    } else if (line.startsWith('- ') || /^\d+\.\s+/.test(line)) {
      if (!inList) {
        out.push('<ul>');
        inList = true;
      }
      const txt = line.startsWith('- ') ? line.slice(2) : line.replace(/^\d+\.\s+/, '');
      out.push(`<li>${inlineFmt(txt)}</li>`);
    } else {
      if (inList) {
        out.push('</ul>');
        inList = false;
      }
      out.push(`<p>${inlineFmt(line)}</p>`);
    }
  }
  if (inList) out.push('</ul>');
  return `<div class="md-view">${out.join('')}</div>`;
}

function closeInspector(clearSpotlight = true) {
  state.inspectorMode = null;
  const ctxPill = $('context-pill');
  if (ctxPill) ctxPill.classList.remove('active');
  $('inspector').classList.add('hidden');
  if (clearSpotlight) {
    if (state.tab === 'threads' && state.selectedThreadSlug) {
      state.selectedThreadSlug = null;
      state.threadDetail = null;
      renderThreads();
    } else if (state.tab === 'brain' && state.brainSub === 'au' && state.selectedAuCardKey) {
      state.selectedAuCardKey = null;
      state.auCardDetail = null;
      renderAuBoard();
    } else if (state.tab === 'brain' && state.brainSub === 'csa') {
      state.selectedCsaId = null;
      renderCsaBoard();
    } else if (state.tab === 'brain' && state.brainSub === 'kb') {
      state.selectedKbId = null;
      renderKbBoard();
    } else if (state.tab === 'brain' && state.brainSub === 'mailbox') {
      state.selectedMailboxKey = null;
      renderMailbox();
    } else if (state.tab === 'swarm') {
      state.selectedSwarmTaskId = null;
      renderSwarm();
    }
  }
  updateClearSpotlightBtn();
}

// =========================================================================
// HEALTH & BOOTSTRAP
// =========================================================================

function formatMailboxBadge(pending, quota) {
  const q = quota || '0/5';
  const p = Number(pending || 0);
  return p > 0 ? `${p} pending · ${q}` : q;
}

async function loadHealth() {
  try {
    const h = await apiGet('/api/v1/health');
    state.health = h;
    const hp = $('health-pill');
    hp.className = 'pill pill-ok';
    hp.textContent = `${h.arsumbris_graphs} AU · ${h.tdai_csas} CSAs · ${h.tdai_kb} KB`;
    $('count-brain').textContent = `${h.arsumbris_graphs}+${h.tdai_csas}`;
    $('subcount-au').textContent = h.arsumbris_graphs;
    $('subcount-csa').textContent = h.tdai_csas;
    $('subcount-kb').textContent = h.tdai_kb;
    $('subcount-mailbox').textContent = formatMailboxBadge(h.mailbox_pending, h.mailbox_quota);
    $('count-swarm').textContent = h.swarms_found ?? 0;
  } catch (err) {
    const hp = $('health-pill');
    hp.className = 'pill pill-err';
    hp.textContent = 'offline';
  }
}

function fmtTokensK(n) {
  const num = Number(n || 0);
  if (num >= 1_000_000) return `${(num / 1_000_000).toFixed(2)}M`;
  return `${Math.round(num / 1000)}k`;
}

let _ctxInFlight = false;
async function loadContext(convId = '', { isPoll = false } = {}) {
  if (isPoll && (document.hidden || _ctxInFlight)) return;
  _ctxInFlight = true;
  const target = convId || state.selectedContextConvId || '';
  const pill = $('context-pill');
  const fill = $('ctx-meter-fill');
  const txt = $('ctx-pill-text');
  try {
    const qs = target ? `?conversationId=${encodeURIComponent(target)}` : '';
    const data = await apiGet(`/api/v1/context${qs}`);
    state.contextData = data;
    const t = data.telemetry || {};
    const pct = Number(t.usagePct ?? 0);
    const band = t.band || (pct >= 80 ? 'crit' : pct >= 65 ? 'warn' : 'ok');
    const comp = Number(t.compactions ?? 0);
    if (pill && fill && txt) {
      const isActive = state.inspectorMode === 'context';
      pill.className = `ctx-pill ctx-${band}${isActive ? ' active' : ''}`;
      fill.style.width = `${Math.max(2, Math.min(100, pct))}%`;
      txt.textContent = `Ctx ${pct.toFixed(1)}% · C${comp}`;
      pill.title = `Active window: ${fmtTokensK(t.activeTokens)} / ${fmtTokensK(t.windowLimitTokens)} (${pct.toFixed(1)}%) | Compactions: ${comp} | Memory: ${data.freshness?.label || 'unknown'} — click to inspect`;
    }
    const pickerFocused = document.activeElement?.id === 'ctx-conv-picker';
    const hasSelection = Boolean(window.getSelection && String(window.getSelection()).length > 0);
    if (state.inspectorMode === 'context' && !$('inspector').classList.contains('hidden') && !pickerFocused && !hasSelection) {
      renderContextInspector(false);
    }
  } catch {
    if (pill && txt) {
      pill.className = 'ctx-pill ctx-muted';
      txt.textContent = 'Ctx n/a';
    }
  } finally {
    _ctxInFlight = false;
  }
}

function renderContextInspector(resetScroll = true) {
  const data = state.contextData;
  if (!data || !data.telemetry) {
    openInspector(
      '<span class="pill pill-muted">telemetry</span>',
      'Context Window & Memory',
      '<div class="empty-state">Loading live context telemetry…</div>',
      { resetScroll, mode: 'context' }
    );
    return;
  }

  const t = data.telemetry;
  const f = data.freshness || {};
  const td = data.tdaiMemory || {};
  const ck = td.latestCheckpoint;
  const hs = data.hookState || {};
  const vg = data.verifyGate || {};
  const band = t.band || 'ok';
  const freshCls =
    f.level === 'fresh' ? 'pill-ok' : f.level === 'aging' ? 'pill-warn' : f.level === 'stale' ? 'pill-err' : 'pill-muted';

  const recentList = [...(data.recentConversations || [])];
  if (t.conversationId && !recentList.some((c) => c.conversationId === t.conversationId)) {
    recentList.unshift({ conversationId: t.conversationId, mtime: Date.now(), sizeBytes: t.transcriptBytes || 0 });
  }
  const recentOptions = recentList
    .map((c) => {
      const sel = c.conversationId === t.conversationId ? 'selected' : '';
      const kb = Math.round((c.sizeBytes || 0) / 1024);
      return `<option value="${esc(c.conversationId)}" ${sel}>${esc(c.conversationId.slice(0, 12))}… (${kb} KB · ${esc(fmtDate(c.mtime))})</option>`;
    })
    .join('');

  const ckHtml = ck
    ? `
      <div class="ctx-item-head">
        <span>${esc(ck.sameSession ? 'Current Session Checkpoint' : 'Latest Workspace Checkpoint')}</span>
        <span class="entry-ts">${esc(fmtDate(ck.timestamp))}</span>
      </div>
      <div class="ctx-item-sub"><strong>Objective:</strong> ${esc(ck.objective || '—')}</div>
      ${ck.state ? `<div class="ctx-item-sub"><strong>State:</strong> ${esc(ck.state)}</div>` : ''}
      ${ck.canvas ? `<pre class="ctx-pre">${esc(ck.canvas)}</pre>` : ''}
    `
    : `<div class="ctx-item-sub">No local checkpoint mirrored yet — calls to <code>tdai_checkpoint</code> auto-mirror here.</div>`;

  const threadsHtml = (data.threadsEntries || []).length
    ? data.threadsEntries
        .map(
          (e) => `
          <div class="ctx-list-item">
            <div class="ctx-item-head">
              <button type="button" class="btn btn-ghost btn-sm" data-jump-thread="${esc(e.slug)}">${esc(e.slug)}</button>
              <span class="entry-ts">${esc(e.ts)}</span>
            </div>
            <div class="ctx-item-sub"><strong>${esc(e.title)}</strong></div>
            <div class="ctx-item-sub">${esc(e.snippet)}</div>
          </div>
        `
        )
        .join('')
    : '<div class="ctx-item-sub">No Threads entries found.</div>';

  const offloadsHtml =
    hs.offloads && hs.offloads.length
      ? hs.offloads.map((o) => `<span class="tag">${esc(o)}</span>`).join(' ')
      : '<span class="tag">none</span>';

  const preWarnStatus =
    hs.preWarnCompaction >= t.compactions
      ? '<span class="pill pill-warn">fired this epoch</span>'
      : '<span class="pill pill-ok">armed @ 75%</span>';

  const vgPill = vg.clean
    ? '<span class="pill pill-ok">clean</span>'
    : '<span class="pill pill-warn">unverified edits</span>';

  const bodyHtml = `
    ${
      recentOptions
        ? `<div class="ctx-section">
            <div class="ctx-section-head"><span>Tracked Conversation</span><span class="entry-ts">${esc((t.conversationId || '').slice(0, 8))}</span></div>
            <select id="ctx-conv-picker" class="select">${recentOptions}</select>
          </div>`
        : ''
    }

    <div class="ctx-gauge-card">
      <div class="ctx-gauge-head">
        <div>
          <div class="ctx-kpi-label">Active Post-Compaction Window</div>
          <div class="ctx-big-pct ctx-${esc(band)}">${Number(t.usagePct || 0).toFixed(1)}%</div>
        </div>
        <div style="text-align:right">
          <div class="ctx-kpi-val">${esc(fmtTokensK(t.activeTokens))} / ${esc(fmtTokensK(t.windowLimitTokens))}</div>
          <div class="ctx-kpi-sub">overhead ${esc(fmtTokensK(t.overheadTokens))} · ${t.globalSkillsCount || 0} skills</div>
        </div>
      </div>
      <div class="ctx-bar-wrap" title="Amber tick marks the 75% Pre-Compaction SnapFlush threshold">
        <div class="ctx-bar-fill ctx-${esc(band)}" style="width:${Math.max(2, Math.min(100, Number(t.usagePct || 0)))}%"></div>
        <div class="ctx-bar-tick" style="left:${Number(t.preFlushThresholdPct || 75)}%"></div>
      </div>
      <div class="ctx-bar-legend">
        <span>0%</span>
        <span>SnapFlush @ ${Number(t.preFlushThresholdPct || 75)}%</span>
        <span>100%</span>
      </div>
    </div>

    <div class="ctx-kpi-grid">
      <div class="ctx-kpi">
        <div class="ctx-kpi-label">Compactions</div>
        <div class="ctx-kpi-val">${t.compactions || 0}</div>
        <div class="ctx-kpi-sub">${t.lastCompactionTs ? `last ${esc(fmtDate(t.lastCompactionTs))}` : 'none yet'}</div>
      </div>
      <div class="ctx-kpi">
        <div class="ctx-kpi-label">Since Compaction</div>
        <div class="ctx-kpi-val">${t.userTurnsSinceCompaction || 0}t · ${t.toolCallsSinceCompaction || 0} tools</div>
        <div class="ctx-kpi-sub">${t.stepsSinceCompaction || 0} / ${t.totalSteps || 0} steps</div>
      </div>
      <div class="ctx-kpi">
        <div class="ctx-kpi-label">Working Memory</div>
        <div class="ctx-kpi-val"><span class="pill ${freshCls}">${esc(f.label || 'unknown')}</span></div>
        <div class="ctx-kpi-sub">ck:${td.counts?.checkpoint || 0} · fact:${td.counts?.fact || 0} · pulse:${td.counts?.pulse || 0}</div>
      </div>
      <div class="ctx-kpi">
        <div class="ctx-kpi-label">SnapCompact Valve</div>
        <div class="ctx-kpi-val">${preWarnStatus}</div>
        <div class="ctx-kpi-sub">cadence @ 6t / 32 tools</div>
      </div>
    </div>

    <div class="ctx-section">
      <div class="ctx-section-head">
        <span>TencentDB Rolling Checkpoint</span>
        <span class="pill ${ck ? 'pill-blue' : 'pill-muted'}">${ck ? esc(ck.msgId) : 'pending'}</span>
      </div>
      ${ckHtml}
    </div>

    <div class="ctx-section">
      <div class="ctx-section-head">
        <span>Threads Working Memory (Latest 3)</span>
        <span class="pill pill-muted">SQLite RO</span>
      </div>
      ${threadsHtml}
    </div>

    <div class="ctx-section">
      <div class="ctx-section-head">
        <span>Mechanical Verify Gate &amp; Offloads</span>
        ${vgPill}
      </div>
      <div class="ctx-item-sub">Code run ok: <strong>${vg.codeRunOk ? 'yes' : 'NO'}</strong> (${(vg.codeFiles || []).length} files) · UI visual ok: <strong>${vg.uiVisualOk ? 'yes' : 'NO'}</strong> (${(vg.uiFiles || []).length} files) · bounces: ${vg.bounces || 0}</div>
      <div class="ctx-item-sub" style="margin-top:6px"><strong>Session Offloads (${hs.offloadsCount || 0}):</strong> ${offloadsHtml}</div>
    </div>
  `;

  openInspector(
    `<span class="pill pill-blue">SnapCompact Live</span><span class="pill ${freshCls}">${esc(f.level || 'unknown')}</span>`,
    'Context Window & Memory Continuity',
    bodyHtml,
    { resetScroll, mode: 'context' }
  );
}

// =========================================================================
// TAB 1: THREADS KANBAN-GRAPH
// =========================================================================

async function loadThreads(force = false, { silent = false } = {}) {
  if (!force && !silent && state.threads.length) {
    renderThreads();
    return;
  }
  if (!silent && !state.threads.length) {
    $('stage').innerHTML = '<div class="empty-state">Loading Threads Kanban-Graph…</div>';
  }
  try {
    const res = await apiGet('/api/v1/threads');
    const next = res.threads || [];
    const sig = JSON.stringify(next);
    state.threads = next;
    $('count-threads').textContent = state.threads.length;
    if (state.tab === 'threads' && (!silent || sig !== state._sig.threads)) {
      state._sig.threads = sig;
      renderThreads();
    } else {
      state._sig.threads = sig;
    }
  } catch (err) {
    if (!silent) {
      $('stage').innerHTML = `<div class="empty-state">Failed to load threads: ${esc(err.message)}</div>`;
    }
  }
}

function threadSpotlightMap() {
  if (!state.selectedThreadSlug) return null;
  const sel = state.threads.find((t) => t.slug === state.selectedThreadSlug);
  if (!sel) return null;
  const rel = new Map();
  for (const out of sel.outgoing || []) {
    rel.set(out.slug, { dir: 'out', reasons: out.reasons });
  }
  for (const inc of sel.incoming || []) {
    if (rel.has(inc.slug)) {
      rel.set(inc.slug, { dir: 'both', reasons: inc.reasons });
    } else {
      rel.set(inc.slug, { dir: 'in', reasons: inc.reasons });
    }
  }
  return { sel, rel };
}

function renderHarnessBadge(tag, explicit = true) {
  const clean = String(tag || '').trim().toUpperCase();
  if (!clean) return '';
  const slug = clean.toLowerCase().replace(/[^a-z0-9]+/g, '');
  const tone =
    slug === 'agy' || slug === 'antigravity'
      ? 'hw-agy'
      : slug === 'omp' || slug === 'orca'
        ? 'hw-omp'
        : slug === 'mimo' || slug === 'mimocode'
          ? 'hw-mimo'
          : slug === 'opencode'
            ? 'hw-opencode'
            : 'hw-other';
  const title = explicit
    ? `Harness watermark: (${clean}) stamped on write`
    : `Harness origin: ${clean} (pre-watermark legacy entry)`;
  return `<span class="hw-badge ${tone}${explicit ? '' : ' hw-inferred'}" title="${esc(title)}">(${esc(clean)})</span>`;
}

function renderGraphBridgeBar(bridges, compact = true) {
  if (!bridges || !bridges.length) return '';
  const chips = bridges
    .map((b) => {
      const toneCls = `gchip-${esc(b.tone || 'blue')}`;
      const badge = b.badge ? `<span class="gchip-badge">${esc(b.badge)}</span>` : '';
      return `<a class="gchip ${toneCls}" href="${esc(b.url || '#')}" data-graph-bridge="1" data-bridge-plane="${esc(b.plane || '')}" data-bridge-url="${esc(b.url || '')}" data-bridge-sidecar="${esc(b.sidecarId || '')}" data-bridge-path="${esc(b.sidecarPath || '/')}" data-bridge-action="${esc(b.inCortexAction || '')}" data-bridge-target="${esc(b.inCortexTarget || '')}" title="${esc(b.label)} · ${esc(b.url || '')}"><span class="gchip-lbl">${esc(b.label)}</span>${badge}</a>`;
    })
    .join('');
  return `<div class="graph-bridge-bar ${compact ? 'graph-bridge-compact' : 'graph-bridge-full'}">${chips}</div>`;
}

function renderThreads() {
  updateClearSpotlightBtn();
  const filtered = state.threads.filter((t) =>
    matchesSearch(`${t.slug} ${t.purpose} ${t.kind} ${(t.tags || []).join(' ')} ${(t.microNames || []).join(' ')}`)
  );

  const cols = [
    { id: 'pinned', title: 'Pinned / Active', items: filtered.filter((t) => t.pinned) },
    { id: 'master', title: 'Master Threads', items: filtered.filter((t) => !t.pinned && t.kind === 'master') },
    { id: 'shared', title: 'Shared Threads', items: filtered.filter((t) => !t.pinned && t.kind === 'shared') },
    {
      id: 'general',
      title: 'General / Log',
      items: filtered.filter((t) => !t.pinned && t.kind !== 'master' && t.kind !== 'shared'),
    },
  ];

  const spot = threadSpotlightMap();
  const boardCls = spot ? 'kanban-board spotlight-active' : 'kanban-board';

  const headerHtml = `
    <div class="board-header">
      <div class="board-header-title">Threads Kanban-Graph (${filtered.length}/${state.threads.length})</div>
      <div class="board-header-meta">
        <span class="pill pill-muted">Antigravity SQLite + Aether RO</span>
        ${spot ? `<span class="pill pill-blue">Spotlight: ${esc(spot.sel.slug)} (${spot.rel.size} connected)</span>` : '<span class="pill pill-muted">Click any card for Spotlight & Neighbor Rail</span>'}
      </div>
    </div>
  `;

  const colsHtml = cols
    .map((col) => {
      const cardsHtml = col.items
        .map((t) => {
          let cls = 'kcard';
          let dirBadge = '';
          if (spot) {
            if (t.slug === spot.sel.slug) {
              cls += ' spotlight-target';
            } else if (spot.rel.has(t.slug)) {
              cls += ' spotlight-neighbor';
              const r = spot.rel.get(t.slug);
              dirBadge =
                r.dir === 'out'
                  ? '<span class="dir-badge dir-out">→ links to</span>'
                  : r.dir === 'in'
                    ? '<span class="dir-badge dir-in">← referenced by</span>'
                    : '<span class="dir-badge dir-out">↔ linked</span>';
            } else {
              cls += ' spotlight-dim';
            }
          }
          const stCls =
            t.staleness?.level === 'fresh'
              ? 'pill-ok'
              : t.staleness?.level === 'recent'
                ? 'pill-blue'
                : t.staleness?.level === 'aging'
                  ? 'pill-warn'
                  : 'pill-muted';
          const bridgesHtml = renderGraphBridgeBar(t.graphBridges, true);
          return `
            <div role="button" tabindex="0" class="${cls}" data-thread-slug="${esc(t.slug)}">
              ${bridgesHtml}
              <div class="kcard-top">
                <span class="kcard-title">${esc(t.slug)}</span>
                <span class="pill ${stCls}">${esc(t.staleness?.label || t.status)}</span>
              </div>
              <div class="kcard-desc">${esc(t.purpose || 'No purpose recorded')}</div>
              <div class="kcard-meta">
                ${dirBadge}
                ${(t.harnesses || []).map((h) => renderHarnessBadge(h, true)).join('')}
                <span class="tag">${esc(t.workspace)}</span>
                <span class="tag">${t.entryCount} entries</span>
                ${t.microCount ? `<span class="tag">${t.microCount} micro</span>` : ''}
                ${t.objectCount ? `<span class="tag">${t.objectCount} obj</span>` : ''}
              </div>
            </div>
          `;
        })
        .join('');

      return `
        <div class="kanban-col">
          <div class="kanban-col-head">
            <span class="kanban-col-title">${esc(col.title)}</span>
            <span class="mini-count">${col.items.length}</span>
          </div>
          <div class="kanban-cards">${cardsHtml || '<div class="tag">empty</div>'}</div>
        </div>
      `;
    })
    .join('');

  $('stage').innerHTML = `${headerHtml}<div class="${boardCls}">${colsHtml}</div>`;
}

async function selectThread(slug) {
  state.selectedThreadSlug = slug;
  state.activeMicroTab = 'main';
  renderThreads();
  try {
    const res = await apiGet(`/api/v1/threads/detail?slug=${encodeURIComponent(slug)}`);
    if (!res.ok) throw new Error(res.error || 'Failed to load thread');
    state.threadDetail = res.thread;
    renderThreadInspector();
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderThreadInspector(resetScroll = true) {
  const th = state.threadDetail;
  if (!th) return;
  const summary = state.threads.find((t) => t.slug === th.slug) || {};
  const micros = th.microThreads || [];

  const neighborHtml =
    (summary.outgoing?.length || 0) + (summary.incoming?.length || 0) > 0
      ? `
      <div class="neighbor-rail">
        ${(summary.incoming || []).map((n) => `<button type="button" class="chip-btn" data-hop-thread="${esc(n.slug)}">← ${esc(n.slug)}</button>`).join('')}
        ${(summary.outgoing || []).map((n) => `<button type="button" class="chip-btn" data-hop-thread="${esc(n.slug)}">→ ${esc(n.slug)}</button>`).join('')}
      </div>
    `
      : '<span class="pill pill-muted">No cross-thread links</span>';

  const microTabsHtml = `
    <div class="micro-tabs">
      <button type="button" class="subpill ${state.activeMicroTab === 'main' ? 'active' : ''}" data-micro-tab="main">main (${(th.entries || []).length})</button>
      ${micros
        .map(
          (m) =>
            `<button type="button" class="subpill ${state.activeMicroTab === m.name ? 'active' : ''}" data-micro-tab="${esc(m.name)}">micro/${esc(m.name)} (${m.entryCount})</button>`
        )
        .join('')}
    </div>
  `;

  let streamHtml = '';
  if (state.activeMicroTab === 'main') {
    const entries = (th.entries || []).slice(0, 25);
    streamHtml = entries.length
      ? entries
          .map(
            (e) => `
          <div class="entry-card">
            <div class="entry-head">
              <span class="entry-title-wrap">${renderHarnessBadge(e.harness, e.harnessExplicit !== false)}<span>${esc(e.title || 'Entry')}</span></span>
              <span class="entry-ts">${esc(e.ts || '')}</span>
            </div>
            ${e.tags ? `<div class="kcard-meta" style="margin-bottom:8px">${String(e.tags).split(',').map((t) => `<span class="tag">${esc(t.trim())}</span>`).join('')}</div>` : ''}
            <div class="entry-content">${renderMarkdown((e.body || '').slice(0, 1800))}</div>
          </div>
        `
          )
          .join('')
      : `<div class="entry-content">${renderMarkdown((th.mainBody || '').slice(0, 3600))}</div>`;
  } else {
    const m = micros.find((x) => x.name === state.activeMicroTab);
    if (m) {
      streamHtml = (m.entries || []).length
        ? m.entries
            .slice()
            .reverse()
            .map(
              (e) => `
            <div class="entry-card">
              <div class="entry-head">
                <span class="entry-title-wrap">${renderHarnessBadge(e.harness, e.harnessExplicit !== false)}<span>${esc(e.title || 'Entry')}</span></span>
                <span class="entry-ts">${esc(e.ts || '')}</span>
              </div>
              <div class="entry-content">${renderMarkdown((e.body || '').slice(0, 2200))}</div>
            </div>
          `
            )
            .join('')
        : `<div class="prose">${esc(m.body)}</div>`;
    }
  }

  const objectsHtml = (th.objects || []).length
    ? (th.objects || [])
        .slice(0, 20)
        .map(
          (o) => `
        <div class="entry-card">
          <div class="entry-head">
            <span>${esc(o.kind)} · ${esc(o.okey)}</span>
            <span class="pill ${o.status === 'done' ? 'pill-ok' : 'pill-blue'}">${esc(o.status)}</span>
          </div>
          ${o.path ? `<div class="kv-v">${esc(o.path)}</div>` : ''}
        </div>
      `
        )
        .join('')
    : '<span class="pill pill-muted">No thread_objects</span>';

  const writeFormHtml = th.writable
    ? `
    <div class="section-box">
      <div class="section-label">Interactive Append (via agy-threads · Antigravity only)</div>
      <form id="thread-write-form" class="form-stack">
        <select id="tw-target" class="select">
          <option value="main">Main Stream</option>
          ${micros.map((m) => `<option value="micro:${esc(m.name)}" ${state.activeMicroTab === m.name ? 'selected' : ''}>micro/${esc(m.name)}</option>`).join('')}
          <option value="new-micro">+ New micro-thread…</option>
        </select>
        <input id="tw-micro-name" class="input hidden" placeholder="micro-thread slug (e.g. build-notes)">
        <input id="tw-title" class="input" placeholder="Entry title" required>
        <input id="tw-tags" class="input" placeholder="tags (comma-separated)" value="antigravity,cortex">
        <textarea id="tw-body" class="textarea" placeholder="Entry markdown body (no secrets)" required></textarea>
        <button type="submit" class="btn btn-primary">Append Entry</button>
      </form>
    </div>
  `
    : `<div class="section-box"><span class="pill pill-warn">Read-only (${esc(th.origin)} / ${esc(th.workspace)} / ${esc(th.status)})</span></div>`;

  const inspBridges = th.graphBridges?.length
    ? `
    <div class="section-box">
      <div class="section-label">5-Plane Multi-Brain Graph Gateway (Pinned)</div>
      ${renderGraphBridgeBar(th.graphBridges, false)}
    </div>
  `
    : '';

  const bodyHtml = `
    ${inspBridges}
    <div class="section-box">
      <div class="section-label">
        <span>Actions & Metadata</span>
        <button type="button" id="btn-toggle-pin" class="btn btn-sm ${th.pinned ? 'btn-primary' : ''}">${th.pinned ? '★ Pinned (Unpin)' : '☆ Pin Thread'}</button>
      </div>
      <div class="kv-grid">
        <span class="kv-k">kind / origin</span><span class="kv-v">${esc(th.kind)} / ${esc(th.origin)} (${esc(th.workspace)})</span>
        <span class="kv-k">updated</span><span class="kv-v">${esc(fmtDate(th.updatedAt))} (${esc(th.staleness?.label)})</span>
        <span class="kv-k">mirror</span><span class="kv-v">${esc(th.file || '—')}</span>
      </div>
      <p class="prose" style="margin:8px 0 0">${esc(th.purpose)}</p>
    </div>

    <div class="section-box">
      <div class="section-label">Neighbor Rail</div>
      ${neighborHtml}
    </div>

    <div class="section-box">
      <div class="section-label">Stream &amp; Micro-Threads</div>
      ${microTabsHtml}
      <div>${streamHtml}</div>
    </div>

    ${writeFormHtml}

    <div class="section-box">
      <div class="section-label">Linked thread_objects (${(th.objects || []).length})</div>
      ${objectsHtml}
    </div>
  `;

  openInspector(
    `<span class="pill pill-blue">${esc(th.kind)}</span><span class="pill ${th.pinned ? 'pill-ok' : 'pill-muted'}">${th.pinned ? 'pinned' : th.status}</span>`,
    th.slug,
    bodyHtml,
    { resetScroll }
  );
}

// =========================================================================
// TAB 2: MULTI-BRAIN EXPLORER (2A AU, 2B CSAs + KB, 2C MAILBOX)
// =========================================================================

async function loadBrainSubView(force = false, { silent = false } = {}) {
  updateClearSpotlightBtn();
  if (state.brainSub === 'au') {
    await loadAuGraphs(force || silent);
    await loadAuGraph(state.selectedAuGraph, force || silent, { silent });
  } else if (state.brainSub === 'csa') {
    await loadCSAs(force || silent, { silent });
  } else if (state.brainSub === 'kb') {
    await loadKBCards(force || silent, { silent });
  } else if (state.brainSub === 'mailbox') {
    await loadMailbox(force || silent, { silent });
  }
}

async function loadAuGraphs(force = false) {
  if (!force && state.auGraphs.length) return;
  const res = await apiGet('/api/v1/au/graphs');
  state.auGraphs = res.graphs || [];
  $('subcount-au').textContent = state.auGraphs.length;
}

async function loadAuGraph(graphName, force = false, { silent = false } = {}) {
  if (!force && !silent && state.auGraphData?.graph === graphName) {
    renderAuBoard();
    return;
  }
  const switchingGraph = state.selectedAuGraph !== graphName;
  state.selectedAuGraph = graphName;
  if (!silent || switchingGraph) {
    state.selectedAuCardKey = null;
    state.auCardDetail = null;
  }
  if (!silent && (switchingGraph || !state.auGraphData)) {
    $('stage').innerHTML = `<div class="empty-state">Loading isolated Ars Umbris graph "${esc(graphName)}"…</div>`;
  }
  try {
    const res = await apiGet(`/api/v1/au/graph/${encodeURIComponent(graphName)}`);
    if (!res.ok) throw new Error(res.error || 'Failed to load graph');
    const sig = JSON.stringify(res);
    state.auGraphData = res;
    const changed = sig !== state._sig.auGraph;
    state._sig.auGraph = sig;
    if (state.tab === 'brain' && state.brainSub === 'au' && (!silent || switchingGraph || changed)) {
      renderAuBoard();
    }
  } catch (err) {
    if (!silent) {
      $('stage').innerHTML = `<div class="empty-state">${esc(err.message)}</div>`;
    }
  }
}

function auSpotlightMaps() {
  if (!state.selectedAuCardKey || !state.auGraphData) return null;
  const cards = state.auGraphData.cards || [];
  const byKey = new Map(cards.map((c) => [c.key, c]));
  const sel = byKey.get(state.selectedAuCardKey);
  if (!sel) return null;

  const hop1 = new Map();
  for (const o of sel.outgoing || []) {
    hop1.set(o.key, 'out');
  }
  for (const i of sel.incoming || []) {
    hop1.set(i.key, hop1.has(i.key) ? 'both' : 'in');
  }

  const hop2 = new Set();
  for (const k1 of hop1.keys()) {
    const n1 = byKey.get(k1);
    if (!n1) continue;
    for (const n2 of [...(n1.outgoing || []), ...(n1.incoming || [])]) {
      if (n2.key !== sel.key && !hop1.has(n2.key)) hop2.add(n2.key);
    }
  }
  return { sel, hop1, hop2 };
}

function renderAuBoard() {
  updateClearSpotlightBtn();
  const g = state.auGraphData;
  const stripHtml = `
    <div class="graph-strip">
      ${state.auGraphs
        .map(
          (item) => `
        <button type="button" class="graph-tile ${item.graph === state.selectedAuGraph ? 'active' : ''}" data-au-graph="${esc(item.graph)}">
          <div class="graph-tile-head">
            <span class="graph-tile-name">${esc(item.graph)}</span>
            <span class="pill ${item.ownDiagnostics === 0 ? 'pill-ok' : item.daemonLive ? 'pill-warn' : 'pill-muted'}">${item.ownDiagnostics === 0 ? '0d' : item.daemonLive ? `${item.ownDiagnostics}d` : 'md'}</span>
          </div>
          <div class="graph-tile-stats">
            <span>${item.nodes ?? item.mdFiles}n</span>
            <span>${item.edges ?? '–'}e</span>
            <span>${item.typeCount} types</span>
            <span>${item.sourceHubs} hubs</span>
          </div>
        </button>
      `
        )
        .join('')}
    </div>
  `;

  if (!g) {
    $('stage').innerHTML = stripHtml;
    return;
  }

  const cards = (g.cards || []).filter((c) =>
    matchesSearch(`${c.id} ${c.title} ${c.type} ${c.tldr} ${c.relPath}`)
  );
  const spot = auSpotlightMaps();
  const boardCls = spot ? 'kanban-board spotlight-active' : 'kanban-board';
  const st = g.stats || {};

  $('brain-meta').innerHTML = `
    <span class="pill pill-blue">${esc(g.graph)} (${esc(g.scope)})</span>
    <span class="pill pill-muted">${st.nodes ?? cards.length} nodes · ${st.edges ?? 0} edges</span>
    <span class="pill ${st.ownDiagnostics === 0 ? 'pill-ok' : 'pill-warn'}">own_diagnostics=${st.ownDiagnostics ?? 'n/a'}</span>
    <span class="pill pill-muted">READ-ONLY ISOLATED CANON</span>
  `;

  const colsHtml = (g.columns || [])
    .map((col) => {
      const colCards = cards.filter((c) => c.column === col.name);
      if (state.search.trim() && !colCards.length) return '';
      const cardsHtml = colCards
        .map((c) => {
          let cls = 'kcard';
          let dirBadge = '';
          if (spot) {
            if (c.key === spot.sel.key) {
              cls += ' spotlight-target';
            } else if (spot.hop1.has(c.key)) {
              cls += ' spotlight-neighbor';
              const d = spot.hop1.get(c.key);
              dirBadge =
                d === 'out'
                  ? '<span class="dir-badge dir-out">→ cites</span>'
                  : d === 'in'
                    ? '<span class="dir-badge dir-in">← cited by</span>'
                    : '<span class="dir-badge dir-out">↔ mutual</span>';
            } else if (spot.hop2.has(c.key)) {
              cls += ' spotlight-hop2';
              dirBadge = '<span class="dir-badge dir-hop2">2-hop</span>';
            } else {
              cls += ' spotlight-dim';
            }
          }
          return `
            <button type="button" class="${cls}" data-au-card="${esc(c.key)}">
              <div class="kcard-top">
                <span class="kcard-title">${esc(c.id)}</span>
                <span class="tag">${esc(c.type)}</span>
              </div>
              <div class="kcard-desc">${esc(c.tldr || c.title)}</div>
              <div class="kcard-meta">
                ${dirBadge}
                <span class="tag">←${(c.incoming || []).length}</span>
                <span class="tag">→${(c.outgoing || []).length}</span>
              </div>
            </button>
          `;
        })
        .join('');

      return `
        <div class="kanban-col">
          <div class="kanban-col-head">
            <span class="kanban-col-title">${esc(col.name)}</span>
            <span class="mini-count">${colCards.length}</span>
          </div>
          <div class="kanban-cards">${cardsHtml}</div>
        </div>
      `;
    })
    .join('');

  $('stage').innerHTML = `${stripHtml}<div class="${boardCls}">${colsHtml || '<div class="empty-state">No matching cards in this isolated graph.</div>'}</div>`;
}

async function selectAuCard(cardRef) {
  if (!state.selectedAuGraph) return;
  try {
    const res = await apiGet(
      `/api/v1/au/card?graph=${encodeURIComponent(state.selectedAuGraph)}&card=${encodeURIComponent(cardRef)}`
    );
    if (!res.ok) throw new Error(res.error || 'Card not found');
    state.selectedAuCardKey = res.card.key;
    state.auCardDetail = res.card;
    renderAuBoard();
    renderAuInspector();
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderAuInspector() {
  const c = state.auCardDetail;
  if (!c) return;
  const fmEntries = Object.entries(c.frontmatter || {});

  const incomingHtml = (c.incoming || [])
    .map((n) => `<button type="button" class="chip-btn" data-hop-au="${esc(n.key)}">← ${esc(n.id)}</button>`)
    .join('');
  const outgoingHtml = (c.outgoing || [])
    .map((n) => `<button type="button" class="chip-btn" data-hop-au="${esc(n.key)}">→ ${esc(n.id)}</button>`)
    .join('');
  const hop2Html = (c.hop2 || [])
    .slice(0, 12)
    .map((n) => `<button type="button" class="chip-btn" data-hop-au="${esc(n.key)}">2° ${esc(n.id)}</button>`)
    .join('');

  const bodyHtml = `
    <div class="section-box">
      <div class="section-label">
        <span>Card Anchor (Read-Only)</span>
        <span class="pill pill-muted">${esc(state.selectedAuGraph)}</span>
      </div>
      <div class="kv-grid">
        <span class="kv-k">id</span><span class="kv-v">${esc(c.id)}</span>
        <span class="kv-k">type</span><span class="kv-v">${esc(c.type)}</span>
        <span class="kv-k">rel_path</span><span class="kv-v">${esc(c.relPath)}</span>
        <span class="kv-k">abs_path</span><span class="kv-v">${esc(c.absPath)}</span>
        ${c.anchor ? `<span class="kv-k">anchor</span><span class="kv-v">${esc(c.anchor)}</span>` : ''}
      </div>
    </div>

    <div class="section-box">
      <div class="section-label">Neighbor Rail (←${(c.incoming || []).length} / →${(c.outgoing || []).length} / 2-hop ${(c.hop2 || []).length})</div>
      <div class="neighbor-rail">
        ${incomingHtml}
        ${outgoingHtml}
        ${hop2Html}
        ${!incomingHtml && !outgoingHtml ? '<span class="pill pill-muted">Isolated card (0 resolved wikilinks)</span>' : ''}
      </div>
    </div>

    ${
      fmEntries.length
        ? `<div class="section-box">
            <div class="section-label">Frontmatter YAML</div>
            <div class="code-block">${esc(c.frontmatterRaw || '')}</div>
          </div>`
        : ''
    }

    <div class="section-box">
      <div class="section-label">Canonical Body</div>
      <div class="prose">${esc(c.body || '')}</div>
    </div>
  `;

  openInspector(
    `<span class="pill pill-purple">${esc(state.selectedAuGraph)}</span><span class="pill pill-muted">${esc(c.type)}</span>`,
    c.title || c.id,
    bodyHtml
  );
}

// --- 2B: CSAs ---

async function loadCSAs(force = false, { silent = false } = {}) {
  const q = state.search.trim();
  if (!force && !silent && !q && state.csas.length) {
    renderCsaBoard();
    return;
  }
  try {
    const res = await apiGet(`/api/v1/tdai/csa?q=${encodeURIComponent(q)}`);
    const next = res.csas || [];
    const sig = JSON.stringify({ q, next });
    state.csas = next;
    const changed = sig !== state._sig.csas;
    state._sig.csas = sig;
    if (state.tab === 'brain' && state.brainSub === 'csa' && (!silent || changed)) {
      renderCsaBoard();
    }
  } catch (err) {
    if (!silent) {
      $('stage').innerHTML = `<div class="empty-state">${esc(err.message)}</div>`;
    }
  }
}

function renderCsaBoard() {
  const groups = new Map();
  for (const c of state.csas) {
    const grp = c.domainGroup || 'general';
    if (!groups.has(grp)) groups.set(grp, []);
    groups.get(grp).push(c);
  }
  $('brain-meta').innerHTML = `
    <span class="pill pill-ok">TencentDB First-Class CSAs (${state.csas.length})</span>
    <span class="pill pill-muted">FTS5 instant search</span>
  `;

  const colsHtml = [...groups.entries()]
    .map(
      ([grp, items]) => `
      <div class="kanban-col">
        <div class="kanban-col-head">
          <span class="kanban-col-title">${esc(grp)}</span>
          <span class="mini-count">${items.length}</span>
        </div>
        <div class="kanban-cards">
          ${items
            .map(
              (c) => `
            <button type="button" class="kcard ${state.selectedCsaId === c.csa_id ? 'spotlight-target' : ''}" data-csa-id="${esc(c.csa_id)}">
              <div class="kcard-top">
                <span class="kcard-title">${esc(c.csa_id)}</span>
              </div>
              <div class="kcard-desc">${esc(c.name)}</div>
              <div class="kcard-meta">
                ${(c.au_canon_refs || []).map((r) => `<span class="tag">${esc(r)}</span>`).join('')}
              </div>
            </button>
          `
            )
            .join('')}
        </div>
      </div>
    `
    )
    .join('');

  $('stage').innerHTML = `<div class="kanban-board">${colsHtml || '<div class="empty-state">No CSAs match this query.</div>'}</div>`;
}

function selectCsa(csaId) {
  const c = state.csas.find((x) => x.csa_id === csaId);
  if (!c) return;
  state.selectedCsaId = csaId;
  renderCsaBoard();

  const refsHtml = (c.au_canon_refs || []).length
    ? c.au_canon_refs
        .map((g) => `<button type="button" class="chip-btn" data-jump-au="${esc(g)}">↗ Open ${esc(g)} Canon</button>`)
        .join('')
    : '<span class="pill pill-muted">None</span>';

  const bodyHtml = `
    <div class="section-box">
      <div class="section-label">Cross-Brain Ars Umbris References</div>
      <div class="neighbor-rail">${refsHtml}</div>
    </div>
    <div class="section-box">
      <div class="section-label">When To Use</div>
      <div class="prose">${esc(c.when_to_use)}</div>
    </div>
    <div class="section-box">
      <div class="section-label">Architecture Shape</div>
      <div class="prose">${esc(c.architecture_shape)}</div>
    </div>
    <div class="section-box">
      <div class="section-label">Components &amp; Contracts</div>
      <div class="prose">${esc(c.components_and_contracts)}</div>
    </div>
    <div class="section-box">
      <div class="section-label">Adaptation Checklist</div>
      <div class="prose">${esc(c.adaptation_checklist)}</div>
    </div>
    <div class="section-box">
      <div class="section-label">Boilerplate Paths</div>
      <div class="code-block">${esc((c.boilerplate_paths || []).join('\n') || '—')}</div>
    </div>
  `;

  openInspector(
    `<span class="pill pill-ok">CSA</span><span class="pill pill-muted">${esc(c.domain)}</span>`,
    c.name,
    bodyHtml
  );
}

// --- 2B: Active KB ---

async function loadKBCards(force = false, { silent = false } = {}) {
  const q = state.search.trim();
  if (!force && !silent && !q && state.kbCards.length) {
    renderKbBoard();
    return;
  }
  try {
    const res = await apiGet(`/api/v1/tdai/kb?q=${encodeURIComponent(q)}`);
    const nextCards = res.cards || [];
    const nextProjects = res.projects || [];
    const sig = JSON.stringify({ q, nextCards, nextProjects });
    state.kbCards = nextCards;
    state.kbProjects = nextProjects;
    const changed = sig !== state._sig.kb;
    state._sig.kb = sig;
    if (state.tab === 'brain' && state.brainSub === 'kb' && (!silent || changed)) {
      renderKbBoard();
    }
  } catch (err) {
    if (!silent) {
      $('stage').innerHTML = `<div class="empty-state">${esc(err.message)}</div>`;
    }
  }
}

function renderKbBoard() {
  const byProj = new Map();
  for (const c of state.kbCards) {
    if (!byProj.has(c.project)) byProj.set(c.project, []);
    byProj.get(c.project).push(c);
  }
  $('brain-meta').innerHTML = `
    <span class="pill pill-blue">Active KB Cards (${state.kbCards.length})</span>
    <span class="pill pill-muted">${byProj.size} projects</span>
  `;

  const colsHtml = [...byProj.entries()]
    .map(
      ([proj, items]) => `
      <div class="kanban-col">
        <div class="kanban-col-head">
          <span class="kanban-col-title">${esc(proj)}</span>
          <span class="mini-count">${items.length}</span>
        </div>
        <div class="kanban-cards">
          ${items
            .map(
              (c) => `
            <button type="button" class="kcard ${state.selectedKbId === c.card_id ? 'spotlight-target' : ''}" data-kb-id="${esc(c.card_id)}">
              <div class="kcard-top">
                <span class="kcard-title">${esc(c.title)}</span>
                <span class="tag">${esc(c.category)}</span>
              </div>
              <div class="kcard-desc">${esc(c.summary)}</div>
              <div class="kcard-meta">
                ${(c.keywords || []).slice(0, 3).map((k) => `<span class="tag">${esc(k)}</span>`).join('')}
              </div>
            </button>
          `
            )
            .join('')}
        </div>
      </div>
    `
    )
    .join('');

  $('stage').innerHTML = `<div class="kanban-board">${colsHtml || '<div class="empty-state">No KB cards match this query.</div>'}</div>`;
}

function selectKbCard(cardId) {
  const c = state.kbCards.find((x) => x.card_id === cardId);
  if (!c) return;
  state.selectedKbId = cardId;
  renderKbBoard();

  const bodyHtml = `
    <div class="section-box">
      <div class="section-label">Metadata</div>
      <div class="kv-grid">
        <span class="kv-k">card_id</span><span class="kv-v">${esc(c.card_id)}</span>
        <span class="kv-k">project</span><span class="kv-v">${esc(c.project)}</span>
        <span class="kv-k">category</span><span class="kv-v">${esc(c.category)}</span>
        <span class="kv-k">updated</span><span class="kv-v">${esc(fmtDate(c.updated_at))}</span>
      </div>
    </div>
    <div class="section-box">
      <div class="section-label">Summary</div>
      <div class="prose">${esc(c.summary)}</div>
    </div>
    <div class="section-box">
      <div class="section-label">Details</div>
      <div class="prose">${esc(c.details)}</div>
    </div>
    <div class="section-box">
      <div class="section-label">Verified Paths</div>
      <div class="code-block">${esc((c.paths || []).join('\n') || '—')}</div>
    </div>
  `;

  openInspector(
    `<span class="pill pill-blue">${esc(c.project)}</span><span class="pill pill-muted">${esc(c.category)}</span>`,
    c.title,
    bodyHtml
  );
}

// --- 2C: 5/Day Mailbox ---

async function loadMailbox(force = false, { silent = false } = {}) {
  if (!force && !silent && state.mailbox) {
    renderMailbox();
    return;
  }
  try {
    const next = await apiGet('/api/v1/mailbox');
    const sig = JSON.stringify(next);
    state.mailbox = next;
    $('subcount-mailbox').textContent = formatMailboxBadge(
      next.counts?.pending || 0,
      `${next.usedToday}/${next.dailyCap}`
    );
    const changed = sig !== state._sig.mailbox;
    state._sig.mailbox = sig;
    if (state.tab === 'brain' && state.brainSub === 'mailbox' && (!silent || changed)) {
      renderMailbox();
    }
  } catch (err) {
    if (!silent) {
      $('stage').innerHTML = `<div class="empty-state">${esc(err.message)}</div>`;
    }
  }
}

function findMailboxProposal(file) {
  const mb = state.mailbox;
  if (!mb?.proposals) return null;
  for (const bucket of ['pending', 'approved', 'rejected']) {
    const hit = (mb.proposals[bucket] || []).find((p) => p.file === file);
    if (hit) return hit;
  }
  return null;
}

function mbChangeBadge(changeType) {
  if (changeType === 'NEW') return '<span class="mb-badge mb-badge-new">+ NEW</span>';
  if (changeType === 'MODIFY') return '<span class="mb-badge mb-badge-modify">~ MODIFY</span>';
  if (changeType === 'ID_CONFLICT') return '<span class="mb-badge mb-badge-err">⚠ ID CONFLICT</span>';
  if (changeType === 'APPLIED') return '<span class="mb-badge mb-badge-applied">✓ ON DISK</span>';
  return '<span class="mb-badge mb-badge-err">! MISSING GRAPH</span>';
}

function mbGraphPill(p) {
  const gi = p.graphInfo || {};
  if (!gi.exists) {
    return `<span class="pill pill-err" title="Target graph directory not found">⚠ ${esc(p.graph || 'unscoped')} (not found)</span>`;
  }
  const scopeTag = gi.scope === 'in-project' ? ' · in-project' : '';
  return `<button type="button" class="pill pill-purple pill-btn" data-jump-au="${esc(gi.name)}" title="Open ${esc(gi.name)} in Ars Umbris">${esc(gi.name)} · ${gi.existingCardCount ?? 0} cards${scopeTag}</button>`;
}

function renderBridgeChip(link) {
  if (link.kind === 'thread' && link.threadSlug) {
    return `<button type="button" class="mb-link-chip" data-jump-thread="${esc(link.threadSlug)}" title="Open thread ${esc(link.threadSlug)}">🧵 ${esc(link.label)}</button>`;
  }
  if (link.kind === 'au-card' && link.exists) {
    return `<button type="button" class="mb-link-chip mb-link-ok" data-jump-au-card="${esc(link.graph)}::${esc(link.cardKey)}" title="Inspect existing card ${esc(link.cardKey)} in ${esc(link.graph)}">↗ ${esc(link.label)}</button>`;
  }
  return `<span class="mb-link-chip mb-link-missing" title="Referenced card not found on disk">${esc(link.label)}</span>`;
}

function renderMailboxDiff(card) {
  if ((card.changeType === 'MODIFY' || card.changeType === 'ID_CONFLICT') && card.diff?.lines?.length) {
    const hdr = `<div class="mb-diff-summary"><span class="mb-diff-stat-add">+${card.diff.additions} added</span> <span class="mb-diff-stat-del">-${card.diff.deletions} removed</span> <span class="tag">vs ${esc(card.existingRelPath)}</span></div>`;
    const rows = card.diff.lines
      .map((row) => {
        if (row.type === 'sep') return `<div class="mb-diff-line mb-diff-sep">…</div>`;
        const prefix = row.type === 'add' ? '+' : row.type === 'del' ? '-' : ' ';
        const cls = row.type === 'add' ? 'mb-diff-add' : row.type === 'del' ? 'mb-diff-del' : 'mb-diff-ctx';
        return `<div class="mb-diff-line ${cls}"><span class="mb-diff-sign">${prefix}</span><span>${esc(row.text)}</span></div>`;
      })
      .join('');
    return `${hdr}<div class="mb-diff-view">${rows}</div>`;
  }
  if (card.changeType === 'APPLIED') {
    return `<div class="section-box"><div class="prose">Card matches <code>${esc(card.existingRelPath)}</code> verbatim on disk (0 diff).</div></div>`;
  }
  const lines = String(card.fullMarkdown || '').split('\n');
  const hdr = `<div class="mb-diff-summary"><span class="mb-diff-stat-add">+${lines.length} new lines</span> <span class="tag">creates ${esc(card.targetRelPath)}</span></div>`;
  const rows = lines
    .slice(0, 320)
    .map(
      (line, idx) =>
        `<div class="mb-diff-line mb-diff-add"><span class="mb-diff-lnum">${idx + 1}</span><span class="mb-diff-sign">+</span><span>${esc(line)}</span></div>`
    )
    .join('');
  const trunc = lines.length > 320 ? `<div class="mb-diff-line mb-diff-sep">… ${lines.length - 320} more lines (switch to Raw Markdown to view all)</div>` : '';
  return `${hdr}<div class="mb-diff-view">${rows}${trunc}</div>`;
}

function openMailboxCardInspector(file, cardIdx, tab = null) {
  const p = findMailboxProposal(file);
  if (!p) return;
  const idx = Number(cardIdx);
  const isRawProposal = cardIdx === 'raw' || Number.isNaN(idx);
  const card = isRawProposal ? null : (p.cards || [])[idx] || null;

  state.selectedMailboxKey = isRawProposal ? `${file}::raw` : `${file}::${idx}`;
  if (tab) state.mailboxInspectorTab = tab;
  else if (isRawProposal) state.mailboxInspectorTab = 'proposal';
  else if (!['rendered', 'raw', 'diff', 'proposal'].includes(state.mailboxInspectorTab)) {
    state.mailboxInspectorTab = 'rendered';
  }
  renderMailbox();

  const activeTab = isRawProposal ? 'proposal' : state.mailboxInspectorTab;
  const decideBar =
    p.status === 'pending'
      ? `<div class="mb-inspector-actions">
          <button type="button" class="btn btn-approve" data-mb-decide="approve" data-mb-file="${esc(p.file)}">✓ Approve Proposal</button>
          <button type="button" class="btn btn-reject" data-mb-decide="reject" data-mb-file="${esc(p.file)}">✕ Reject Proposal</button>
        </div>`
      : `<div class="mb-inspector-actions">
          <span class="pill ${p.status === 'approved' ? 'pill-ok' : 'pill-err'}">${esc(p.status.toUpperCase())}</span>
          ${card?.pendingGraphApply ? '<span class="pill pill-warn">Approved in mailbox · awaiting graph write</span>' : ''}
        </div>`;

  if (isRawProposal || !card) {
    const bodyHtml = `
      ${decideBar}
      <div class="section-box">
        <div class="section-label">Proposal File Metadata</div>
        <div class="kv-grid">
          <span class="kv-k">File</span><span class="kv-v">${esc(p.file)}</span>
          <span class="kv-k">Target Graph</span><span class="kv-v">${esc(p.graph || 'unscoped')} (${esc(p.graphInfo?.scope || 'missing')})</span>
          <span class="kv-k">Placement</span><span class="kv-v">${esc(p.targetPlacement || '—')}</span>
          <span class="kv-k">Submitted</span><span class="kv-v">${esc(p.submittedUtc || '—')}</span>
          <span class="kv-k">Cards Parsed</span><span class="kv-v">${p.cards?.length || 0}</span>
          ${p.decisionNote ? `<span class="kv-k">Decision</span><span class="kv-v">${esc(p.decisionNote)}</span>` : ''}
        </div>
      </div>
      <div class="section-box">
        <div class="section-label">Full Verbatim Proposal Markdown</div>
        <div class="code-block mb-raw-block">${esc(p.rawMarkdown || '')}</div>
      </div>
    `;
    openInspector(
      `<span class="pill pill-purple">${esc(p.graph || 'unscoped')}</span><span class="pill pill-muted">Full Proposal</span>`,
      p.title,
      bodyHtml,
      { mode: 'mailbox' }
    );
    return;
  }

  const tabsHtml = `
    <div class="mb-inspector-tabs">
      ${[
        ['rendered', 'Rendered'],
        ['diff', card.changeType === 'MODIFY' || card.changeType === 'ID_CONFLICT' ? 'Diff vs Disk' : 'File Preview'],
        ['raw', `Raw (${card.lineCount}L)`],
        ['proposal', 'Proposal .md'],
      ]
        .map(
          ([id, label]) =>
            `<button type="button" class="subpill ${activeTab === id ? 'active' : ''}" data-mb-tab="${id}" data-mb-file="${esc(p.file)}" data-mb-idx="${idx}">${esc(label)}</button>`
        )
        .join('')}
    </div>
  `;

  let tabContent = '';
  if (activeTab === 'rendered') {
    tabContent = `<div class="section-box"><div class="section-label">Proposed Card Content ${card.hydratedFromJson ? '(Full Verbatim from JSON Bundle)' : '(From Proposal)'}</div>${renderMarkdown(card.fullMarkdown)}</div>`;
  } else if (activeTab === 'diff') {
    tabContent = `<div class="section-box"><div class="section-label">Exact Change Preview</div>${renderMailboxDiff(card)}</div>`;
  } else if (activeTab === 'raw') {
    tabContent = `<div class="section-box"><div class="section-label">Verbatim Card Markdown → ${esc(card.targetRelPath)}</div><div class="code-block mb-raw-block">${esc(card.fullMarkdown || '')}</div></div>`;
  } else {
    tabContent = `<div class="section-box"><div class="section-label">Parent Proposal File (${esc(p.file)})</div><div class="code-block mb-raw-block">${esc(p.rawMarkdown || '')}</div></div>`;
  }

  const cardNav =
    (p.cards?.length || 0) > 1
      ? `<div class="mb-card-nav">
          <button type="button" class="btn btn-sm" ${idx <= 0 ? 'disabled' : ''} data-mb-inspect-card="${esc(p.file)}::${idx - 1}">← Prev Card</button>
          <span class="tag">Card ${idx + 1} of ${p.cards.length} in proposal</span>
          <button type="button" class="btn btn-sm" ${idx >= p.cards.length - 1 ? 'disabled' : ''} data-mb-inspect-card="${esc(p.file)}::${idx + 1}">Next Card →</button>
        </div>`
      : '';

  const linksHtml = (card.cardLinks || []).length
    ? `<div class="section-box">
        <div class="section-label">Card Cross-Links (${card.cardLinks.length})</div>
        <div class="mb-links-wrap">${card.cardLinks.map(renderBridgeChip).join('')}</div>
      </div>`
    : '';

  const bodyHtml = `
    ${decideBar}
    ${cardNav}
    <div class="section-box">
      <div class="section-label">Target Operation & Destination</div>
      <div class="kv-grid">
        <span class="kv-k">Action</span><span class="kv-v">${mbChangeBadge(card.changeType)} ${card.changeType === 'ID_CONFLICT' ? `ID <code>${esc(card.id || card.slug)}</code> already claimed by <code>${esc(card.existingRelPath)}</code>` : card.changeType === 'MODIFY' ? `updates existing <code>${esc(card.existingRelPath)}</code>` : card.changeType === 'NEW' ? `creates new card in <code>${esc(p.graphInfo?.name || p.graph)}</code>` : card.changeType === 'APPLIED' ? 'already applied identically on disk' : 'target graph missing on disk'}</span>
        <span class="kv-k">Target Path</span><span class="kv-v"><code>${esc(card.targetRelPath)}</code></span>
        <span class="kv-k">Type / Tier</span><span class="kv-v">${esc(card.cardType)} · ${esc(card.weightTier)}</span>
        <span class="kv-k">Slug</span><span class="kv-v"><code>${esc(card.slug)}</code></span>
        ${card.sourceJsonRef ? `<span class="kv-k">Verbatim Source</span><span class="kv-v"><code>${esc(card.sourceJsonRef)}</code></span>` : ''}
        ${card.sourceEvidence ? `<span class="kv-k">Evidence</span><span class="kv-v">${esc(card.sourceEvidence)}</span>` : ''}
      </div>
    </div>
    ${tabsHtml}
    ${tabContent}
    ${linksHtml}
  `;

  openInspector(
    `${mbChangeBadge(card.changeType)}<span class="pill pill-purple">${esc(p.graphInfo?.name || p.graph || 'unscoped')}</span><span class="pill pill-muted">${esc(card.weightTier)} · ${esc(card.cardType)}</span>`,
    card.title,
    bodyHtml,
    { mode: 'mailbox' }
  );
}

function renderMailbox() {
  const mb = state.mailbox;
  if (!mb) return;
  const bucket = state.mailboxStatusFilter;
  const items = (mb.proposals?.[bucket] || []).filter((p) => {
    const cardsText = (p.cards || []).map((c) => `${c.slug} ${c.title} ${c.summary} ${c.cardType}`).join(' ');
    return matchesSearch(`${p.file} ${p.title} ${p.graph} ${p.pendulumReason} ${cardsText}`);
  });

  const totalCardsInBucket = items.reduce((acc, p) => acc + (p.cards?.length || 0), 0);
  $('brain-meta').innerHTML = `
    <span class="pill ${mb.remainingToday > 0 ? 'pill-ok' : 'pill-warn'}">Daily Quota: ${mb.usedToday}/${mb.dailyCap} used (${mb.remainingToday} remaining)</span>
    <span class="pill pill-blue">${items.length} proposals · ${totalCardsInBucket} cards in ${esc(bucket)}</span>
    <span class="pill pill-muted">${esc(mb.mailboxRoot)}</span>
  `;

  const tabsHtml = `
    <div class="board-header">
      <div class="subnav-pills">
        ${['pending', 'approved', 'rejected']
          .map((st) => {
            const cCount = mb.cardCounts?.[st] ?? 0;
            return `<button type="button" class="subpill ${bucket === st ? 'active' : ''}" data-mb-bucket="${st}">${st} <span class="mini-count">${mb.counts?.[st] ?? 0}</span>${cCount ? `<span class="mb-tab-cards">(${cCount} cards)</span>` : ''}</button>`;
          })
          .join('')}
      </div>
      <div class="board-header-meta">
        <span class="pill pill-muted">Click any card row below to inspect full verbatim markdown & diff</span>
      </div>
    </div>
  `;

  const listHtml = items.length
    ? items
        .map((p) => {
          const cs = p.changeSummary || {};
          const summaryPills = [
            cs.newCount ? `<span class="mb-badge mb-badge-new">+${cs.newCount} NEW</span>` : '',
            cs.modifyCount ? `<span class="mb-badge mb-badge-modify">~${cs.modifyCount} MODIFY</span>` : '',
            cs.conflictCount ? `<span class="mb-badge mb-badge-err">⚠ ${cs.conflictCount} ID CONFLICT</span>` : '',
            cs.appliedCount ? `<span class="mb-badge mb-badge-applied">✓ ${cs.appliedCount} ON DISK</span>` : '',
            cs.invalidGraphCount ? `<span class="mb-badge mb-badge-err">! ${cs.invalidGraphCount} INVALID GRAPH</span>` : '',
            cs.pendingApplyCount ? `<span class="pill pill-warn" title="Approved in mailbox, not yet written into KNOWLEDGE_GRAPHS">awaiting graph write</span>` : '',
          ]
            .filter(Boolean)
            .join('');

          const cardsHtml = (p.cards || []).length
            ? `<div class="mb-cards-section">
                <div class="mb-cards-header">
                  <span class="section-label" style="margin:0">Proposed Cards (${p.cards.length}) — Click a Card to Inspect</span>
                  ${p.sourceBundleRef ? `<span class="tag" title="Full verbatim card bodies hydrated from JSON">JSON hydrated</span>` : ''}
                </div>
                <div class="mb-card-list">
                  ${p.cards
                    .map((c, idx) => {
                      const key = `${p.file}::${idx}`;
                      const isSel = state.selectedMailboxKey === key;
                      return `
                        <button type="button" class="mb-card-row ${isSel ? 'spotlight-target' : ''}" data-mb-inspect-card="${esc(key)}">
                          <div class="mb-card-row-top">
                            <div class="mb-card-row-left">
                              ${mbChangeBadge(c.changeType)}
                              <span class="mb-card-title">${esc(c.title)}</span>
                            </div>
                            <div class="mb-card-row-right">
                              <span class="tag">${esc(c.weightTier)}</span>
                              <span class="tag">${esc(c.cardType)}</span>
                              <span class="tag">${c.lineCount}L</span>
                              <span class="mb-inspect-cue">Inspect ▸</span>
                            </div>
                          </div>
                          <div class="mb-card-path"><code>${esc(c.targetRelPath)}</code>${c.hydratedFromJson ? ' <span class="mb-hydrated-dot">● full verbatim body</span>' : ''}</div>
                          ${c.summary ? `<div class="mb-card-summary">${esc(c.summary)}</div>` : ''}
                        </button>
                      `;
                    })
                    .join('')}
                </div>
              </div>`
            : `<div class="section-box"><div class="prose">No individual cards parsed. Click <strong>Raw Proposal</strong> to inspect.</div></div>`;

          const bridgesHtml = (p.crossLinkItems || []).length
            ? `<div class="mb-bridges-row">
                <span class="mb-bridges-label">Bridges:</span>
                <div class="mb-links-wrap">${p.crossLinkItems.map(renderBridgeChip).join('')}</div>
              </div>`
            : '';

          const rawKey = `${p.file}::raw`;
          return `
            <div class="mailbox-card ${p.graphInfo?.exists === false ? 'mailbox-card-warn' : ''}">
              <div class="mailbox-card-head">
                <div class="mailbox-card-head-main">
                  <div class="kcard-title">${esc(p.title)}</div>
                  <div class="kcard-meta" style="margin-top:5px">
                    ${mbGraphPill(p)}
                    ${summaryPills}
                    <span class="tag">${esc(p.file)}</span>
                    ${p.quotaSlot ? `<span class="tag">slot ${esc(p.quotaSlot)}</span>` : ''}
                    ${p.submittedUtc ? `<span class="tag">${esc(p.submittedUtc)} UTC</span>` : ''}
                  </div>
                </div>
                <div class="mailbox-actions">
                  <button type="button" class="btn btn-sm ${state.selectedMailboxKey === rawKey ? 'btn-active' : ''}" data-mb-inspect-raw="${esc(p.file)}">Raw Proposal</button>
                  ${
                    bucket === 'pending'
                      ? `<button type="button" class="btn btn-approve" data-mb-decide="approve" data-mb-file="${esc(p.file)}">✓ Approve</button>
                         <button type="button" class="btn btn-reject" data-mb-decide="reject" data-mb-file="${esc(p.file)}">✕ Reject</button>`
                      : `<span class="pill ${bucket === 'approved' ? 'pill-ok' : 'pill-err'}">${esc(bucket)}</span>`
                  }
                </div>
              </div>
              ${cardsHtml}
              <details class="mb-rationale-details">
                <summary class="mb-rationale-summary">Rationale, Placement & Cross-Graph Bridges (${(p.crossLinkItems || []).length})</summary>
                <div class="mb-rationale-body">
                  ${p.pendulumReason ? `<div class="section-box"><div class="section-label">Pendulum-Swing Rationale</div><div class="prose">${esc(p.pendulumReason)}</div></div>` : ''}
                  ${p.whyAuNotTdai ? `<div class="section-box"><div class="section-label">Why Ars Umbris vs TencentDB</div><div class="prose">${esc(p.whyAuNotTdai)}</div></div>` : ''}
                  ${p.targetPlacement ? `<div class="section-box"><div class="section-label">Declared Target Placement</div><div class="prose"><code>${esc(p.targetPlacement)}</code></div></div>` : ''}
                  ${bridgesHtml}
                  ${p.decisionNote ? `<div class="section-box"><div class="section-label">Decision Audit</div><div class="prose">${esc(p.decisionNote)}</div></div>` : ''}
                </div>
              </details>
            </div>
          `;
        })
        .join('')
    : `<div class="empty-state">
        <div>No ${esc(bucket)} proposals in mailbox (${mb.usedToday}/${mb.dailyCap} daily quota used today).</div>
        ${
          bucket === 'pending' && ((mb.counts?.approved || 0) > 0 || (mb.counts?.rejected || 0) > 0)
            ? `<div style="margin-top:10px;display:flex;gap:8px;justify-content:center;flex-wrap:wrap">
                ${(mb.counts?.approved || 0) > 0 ? `<button type="button" class="subpill" data-mb-bucket="approved">Inspect ${mb.counts.approved} Approved (${mb.cardCounts?.approved || 0} cards) →</button>` : ''}
                ${(mb.counts?.rejected || 0) > 0 ? `<button type="button" class="subpill" data-mb-bucket="rejected">Inspect ${mb.counts.rejected} Rejected (${mb.cardCounts?.rejected || 0} cards) →</button>` : ''}
              </div>`
            : ''
        }
      </div>`;

  $('stage').innerHTML = `${tabsHtml}<div class="mailbox-list">${listHtml}</div>`;
}

// =========================================================================
// TAB 3: SWARM MICRO-INSPECTOR
// =========================================================================

async function loadSwarm(force = false, { silent = false } = {}) {
  if (!force && !silent && state.swarmsData) {
    renderSwarm();
    return;
  }
  if (!silent && !state.swarmsData) {
    $('stage').innerHTML = '<div class="empty-state">Scanning live Antigravity swarms…</div>';
  }
  try {
    const q = state.selectedSwarmId ? `?swarmId=${encodeURIComponent(state.selectedSwarmId)}` : '';
    const res = await apiGet(`/api/v1/swarm/active${q}`);
    const sig = JSON.stringify(res);
    state.swarmsData = res;
    if (!state.selectedSwarmId && res.active) {
      state.selectedSwarmId = res.active.conversationId;
    }
    $('count-swarm').textContent = res.totalSwarms ?? 0;
    const changed = sig !== state._sig.swarm;
    state._sig.swarm = sig;
    if (state.tab === 'swarm' && (!silent || changed)) {
      renderSwarm();
    }
  } catch (err) {
    if (!silent) {
      $('stage').innerHTML = `<div class="empty-state">${esc(err.message)}</div>`;
    }
  }
}

function getCurrentSwarm() {
  const list = state.swarmsData?.allSwarms || [];
  return list.find((s) => s.conversationId === state.selectedSwarmId) || state.swarmsData?.active || null;
}

function renderSwarm() {
  updateClearSpotlightBtn();
  const list = state.swarmsData?.swarms || [];
  const sw = getCurrentSwarm();

  if (!sw) {
    $('stage').innerHTML = '<div class="empty-state">No active or recent Antigravity swarms found under ~/.gemini/antigravity/brain/.</div>';
    return;
  }

  const pickerHtml = `
    <div class="board-header">
      <div>
        <div class="board-header-title">${esc(sw.title)}</div>
        <div style="font-size:11.5px;color:var(--cx-muted)">${esc(sw.goal?.line || sw.conversationId)}</div>
      </div>
      <div class="board-header-meta">
        <span class="pill pill-blue">${sw.totalMembers} members</span>
        <span class="pill pill-muted">${sw.totalPosts} board posts</span>
        ${
          list.length > 1
            ? `<select id="swarm-picker" class="select" style="width:auto">${list.map((s) => `<option value="${esc(s.conversationId)}" ${s.conversationId === sw.conversationId ? 'selected' : ''}>${esc(s.title)}</option>`).join('')}</select>`
            : ''
        }
      </div>
    </div>
  `;

  const colsHtml = (sw.columns || [])
    .map(
      (col) => `
      <div class="kanban-col">
        <div class="kanban-col-head">
          <span class="kanban-col-title">${esc(col.title)}</span>
          <span class="mini-count">${col.cards.length}</span>
        </div>
        ${col.goal ? `<div class="kanban-col-sub">${esc(col.goal)}</div>` : ''}
        <div class="kanban-cards">
          ${col.cards
            .filter((c) => matchesSearch(`${c.id} ${c.title} ${c.lastPostPreview}`))
            .map((c) => {
              const stCls = c.isDone ? 'pill-ok' : c.status === 'working' ? 'pill-blue' : 'pill-muted';
              return `
                <button type="button" class="kcard ${state.selectedSwarmTaskId === c.id ? 'spotlight-target' : ''}" data-swarm-task="${esc(c.id)}">
                  <div class="kcard-top">
                    <span class="kcard-title">${esc(c.id)}</span>
                    <span class="pill ${stCls}">${esc(c.status)}</span>
                  </div>
                  <div class="kcard-desc">${esc(c.title)}</div>
                  <div class="kcard-meta">
                    ${c.model ? `<span class="tag">${esc(c.model)}</span>` : ''}
                    <span class="tag">${c.postCount} posts</span>
                    ${c.artifacts.deepLinks.length ? `<span class="tag">${c.artifacts.deepLinks.length} links</span>` : ''}
                  </div>
                </button>
              `;
            })
            .join('')}
        </div>
      </div>
    `
    )
    .join('');

  $('stage').innerHTML = `${pickerHtml}<div class="kanban-board">${colsHtml}</div>`;
}

function selectSwarmTask(taskId) {
  const sw = getCurrentSwarm();
  if (!sw) return;
  let card = null;
  for (const col of sw.columns || []) {
    card = col.cards.find((c) => c.id === taskId);
    if (card) break;
  }
  if (!card) return;
  state.selectedSwarmTaskId = taskId;
  renderSwarm();

  const linksHtml = card.artifacts.deepLinks.length
    ? card.artifacts.deepLinks
        .map((l) => {
          if (l.kind === 'au-graph') {
            return `<button type="button" class="chip-btn" data-jump-au="${esc(l.graph)}">↗ AU: ${esc(l.label)}</button>`;
          }
          if (l.kind === 'au-card') {
            return `<button type="button" class="chip-btn" data-jump-au-card="${esc(l.graph)}::${esc(l.card)}">↗ Card: ${esc(l.label)}</button>`;
          }
          if (l.kind === 'csa') {
            return `<button type="button" class="chip-btn" data-jump-csa="${esc(l.csaId)}">↗ CSA: ${esc(l.label)}</button>`;
          }
          if (l.kind === 'thread') {
            return `<button type="button" class="chip-btn" data-jump-thread="${esc(l.slug)}">↗ Thread: ${esc(l.label)}</button>`;
          }
          return '';
        })
        .join('')
    : '<span class="pill pill-muted">No deep-linked identifiers detected</span>';

  const qHtml = card.artifacts.qChecks.length
    ? `<div class="section-box">
        <div class="section-label">Verifier Receipts (${card.artifacts.qChecks.length})</div>
        <div class="qcheck-list">
          ${card.artifacts.qChecks
            .map(
              (q) => `
            <div class="qcheck">
              <span class="pill ${q.passed ? 'pill-ok' : 'pill-err'}">${esc(q.id)}</span>
              <span>${esc(q.text)}</span>
            </div>
          `
            )
            .join('')}
        </div>
      </div>`
    : '';

  const bodyHtml = `
    <div class="section-box">
      <div class="section-label">Worker Identity &amp; Metrics</div>
      <div class="kv-grid">
        <span class="kv-k">worker</span><span class="kv-v">${esc(card.id)} (${esc(card.role)})</span>
        <span class="kv-k">model</span><span class="kv-v">${esc(card.model || 'inherit')}</span>
        <span class="kv-k">status</span><span class="kv-v">${esc(card.status)}</span>
      </div>
      ${
        card.artifacts.metrics.length
          ? `<div class="kcard-meta" style="margin-top:8px">${card.artifacts.metrics.map((m) => `<span class="pill pill-ok">${esc(m)}</span>`).join('')}</div>`
          : ''
      }
    </div>

    <div class="section-box">
      <div class="section-label">Deep-Link Jumps (Tab 1 / Tab 2)</div>
      <div class="neighbor-rail">${linksHtml}</div>
    </div>

    ${qHtml}

    ${
      card.artifacts.paths.length
        ? `<div class="section-box">
            <div class="section-label">Verified Paths Touched</div>
            <div class="code-block">${esc(card.artifacts.paths.join('\n'))}</div>
          </div>`
        : ''
    }

    <div class="section-box">
      <div class="section-label">Board Timeline (${card.posts.length})</div>
      ${card.posts
        .map(
          (p) => `
        <div class="entry-card">
          <div class="entry-head">
            <span>#${p.seq} · ${esc(p.agent)} (${esc(p.kind)})</span>
            <span class="entry-ts">${esc(p.time || '')}</span>
          </div>
          <div class="prose">${esc(p.text.slice(0, 1800))}</div>
        </div>
      `
        )
        .join('')}
    </div>
  `;

  openInspector(
    `<span class="pill pill-blue">Swarm Task</span><span class="pill ${card.isDone ? 'pill-ok' : 'pill-muted'}">${esc(card.status)}</span>`,
    card.title,
    bodyHtml
  );
}

// =========================================================================
// TAB 4: RSI CYCLES & OPERATOR PROFILE
// =========================================================================

async function loadRsi(force = false, { silent = false } = {}) {
  if (!force && !silent && state.rsiData) {
    renderRsi();
    return;
  }
  try {
    const next = await apiGet('/api/v1/rsi');
    const sig = JSON.stringify(next);
    state.rsiData = next;
    $('count-rsi').textContent = state.rsiData.rsi?.receiptsCount ?? 0;
    const changed = sig !== state._sig.rsi;
    state._sig.rsi = sig;
    if (state.tab === 'rsi' && (!silent || changed)) {
      renderRsi();
    }
  } catch (err) {
    if (!silent) {
      $('stage').innerHTML = `<div class="empty-state">${esc(err.message)}</div>`;
    }
  }
}

function renderRsi() {
  const d = state.rsiData;
  if (!d) return;

  const profileHtml = d.profile?.present
    ? renderMarkdown(d.profile.markdown)
    : `<div class="empty-state">Operator Cognitive Profile not yet generated at <code>${esc(d.profile?.path)}</code>. Live session profile continues to inject via SessionStart L3 persona.</div>`;

  const receiptsHtml = (d.rsi?.receipts || []).length
    ? d.rsi.receipts
        .map(
          (r) => `
        <div class="entry-card">
          <div class="entry-head"><span>${esc(r.file)}</span><span class="tag">${esc(r.path)}</span></div>
          <div class="code-block" style="max-height:220px;overflow-y:auto">${esc(r.preview)}</div>
        </div>
      `
        )
        .join('')
    : `<div class="empty-state">No RSI circuit receipts yet under <code>${esc(d.rsi?.dir)}</code>.</div>`;

  const docsHtml = [...(d.docs || []), ...(d.reports || [])]
    .map(
      (f) => `
      <div class="entry-card">
        <div class="entry-head">
          <span>${esc(f.name)}</span>
          <span class="tag">${Math.max(1, Math.round(f.size / 1024))} KB</span>
        </div>
        <div class="kv-v" style="font-size:11px;color:var(--cx-muted)">${esc(f.path)}</div>
      </div>
    `
    )
    .join('');

  $('stage').innerHTML = `
    <div class="rsi-grid">
      <div class="mailbox-card">
        <div class="mailbox-card-head">
          <div class="kcard-title">RSI Circuit Receipts</div>
          <span class="pill ${d.rsi?.receiptsCount ? 'pill-ok' : 'pill-muted'}">${d.rsi?.receiptsCount ?? 0} receipts</span>
        </div>
        ${receiptsHtml}
      </div>
      <div class="mailbox-card">
        <div class="mailbox-card-head">
          <div class="kcard-title">Antigravity Docs &amp; Engineering Reports</div>
          <span class="pill pill-muted">${(d.docs?.length || 0) + (d.reports?.length || 0)} files</span>
        </div>
        ${docsHtml || '<span class="pill pill-muted">None</span>'}
      </div>
    </div>
    <div class="mailbox-card">
      <div class="mailbox-card-head">
        <div class="kcard-title">Operator Cognitive Profile (V1)</div>
        <span class="pill ${d.profile?.present ? 'pill-ok' : 'pill-muted'}">${d.profile?.present ? 'Loaded' : 'Placeholder'}</span>
      </div>
      ${profileHtml}
    </div>
  `;
}

// =========================================================================
// NAVIGATION & EVENTS
// =========================================================================

async function switchTab(tab, keepInspector = false) {
  state.tab = tab;
  document.querySelectorAll('.tab').forEach((el) => {
    const active = el.dataset.tab === tab;
    el.classList.toggle('active', active);
    el.setAttribute('aria-selected', String(active));
  });
  $('subnav-brain').classList.toggle('hidden', tab !== 'brain');
  if (!keepInspector) {
    state.inspectorMode = null;
    const ctxPill = $('context-pill');
    if (ctxPill) ctxPill.classList.remove('active');
    $('inspector').classList.add('hidden');
  }
  updateClearSpotlightBtn();

  // Render cached view instantly if present, then always refresh live from backend
  if (tab === 'threads') {
    if (state.threads.length) renderThreads();
    await Promise.all([loadHealth(), loadThreads(true, { silent: state.threads.length > 0 })]);
  } else if (tab === 'brain') {
    const hasCached =
      (state.brainSub === 'au' && state.auGraphData?.graph === state.selectedAuGraph) ||
      (state.brainSub === 'csa' && state.csas.length > 0) ||
      (state.brainSub === 'kb' && state.kbCards.length > 0) ||
      (state.brainSub === 'mailbox' && Boolean(state.mailbox));
    if (hasCached) {
      if (state.brainSub === 'au') renderAuBoard();
      else if (state.brainSub === 'csa') renderCsaBoard();
      else if (state.brainSub === 'kb') renderKbBoard();
      else if (state.brainSub === 'mailbox') renderMailbox();
    }
    await Promise.all([loadHealth(), loadBrainSubView(true, { silent: hasCached })]);
  } else if (tab === 'swarm') {
    if (state.swarmsData) renderSwarm();
    await Promise.all([loadHealth(), loadSwarm(true, { silent: Boolean(state.swarmsData) })]);
  } else if (tab === 'rsi') {
    if (state.rsiData) renderRsi();
    await Promise.all([loadHealth(), loadRsi(true, { silent: Boolean(state.rsiData) })]);
  }
}

async function switchBrainSub(sub) {
  state.brainSub = sub;
  document.querySelectorAll('.subpill[data-subview]').forEach((el) => {
    el.classList.toggle('active', el.dataset.subview === sub);
  });
  state.inspectorMode = null;
  const ctxPill = $('context-pill');
  if (ctxPill) ctxPill.classList.remove('active');
  $('inspector').classList.add('hidden');
  const hasCached =
    (sub === 'au' && state.auGraphData?.graph === state.selectedAuGraph) ||
    (sub === 'csa' && state.csas.length > 0) ||
    (sub === 'kb' && state.kbCards.length > 0) ||
    (sub === 'mailbox' && Boolean(state.mailbox));
  if (hasCached) {
    if (sub === 'au') renderAuBoard();
    else if (sub === 'csa') renderCsaBoard();
    else if (sub === 'kb') renderKbBoard();
    else if (sub === 'mailbox') renderMailbox();
  }
  await Promise.all([loadHealth(), loadBrainSubView(true, { silent: hasCached })]);
}

document.addEventListener('click', async (ev) => {
  const tabBtn = ev.target.closest('.tab[data-tab]');
  if (tabBtn) {
    await switchTab(tabBtn.dataset.tab);
    return;
  }

  const subBtn = ev.target.closest('.subpill[data-subview]');
  if (subBtn) {
    await switchBrainSub(subBtn.dataset.subview);
    return;
  }

  if (ev.target.closest('#inspector-close')) {
    closeInspector(true);
    return;
  }

  if (ev.target.closest('#btn-clear-spotlight')) {
    closeInspector(true);
    return;
  }

  if (ev.target.closest('#context-pill')) {
    if (state.inspectorMode === 'context' && !$('inspector').classList.contains('hidden')) {
      closeInspector(false);
    } else {
      await loadContext();
      renderContextInspector(true);
    }
    return;
  }

  if (ev.target.closest('#btn-refresh')) {
    await Promise.all([loadHealth(), loadContext()]);
    if (state.tab === 'threads') await loadThreads(true);
    else if (state.tab === 'brain') await loadBrainSubView(true);
    else if (state.tab === 'swarm') await loadSwarm(true);
    else if (state.tab === 'rsi') await loadRsi(true);
    showToast('Refreshed');
    return;
  }

  // Pinned 5-Plane Graph Bridge Chips (top of macro thread card + inspector)
  const gBridge = ev.target.closest('[data-graph-bridge]');
  if (gBridge) {
    ev.preventDefault();
    ev.stopPropagation();
    const action = gBridge.dataset.bridgeAction || '';
    const target = gBridge.dataset.bridgeTarget || '';
    const sidecarId = gBridge.dataset.bridgeSidecar || '';
    const sidecarPath = gBridge.dataset.bridgePath || '/';
    const url = gBridge.dataset.bridgeUrl || '';
    if (action === 'au' && target) {
      state.brainSub = 'au';
      state.selectedAuGraph = target;
      document.querySelectorAll('.subpill[data-subview]').forEach((el) => el.classList.toggle('active', el.dataset.subview === 'au'));
      await switchTab('brain', true);
      showToast(`Opened Ars Umbris · ${target}`);
      return;
    }
    if (action === 'kb') {
      state.brainSub = 'kb';
      document.querySelectorAll('.subpill[data-subview]').forEach((el) => el.classList.toggle('active', el.dataset.subview === 'kb'));
      await switchTab('brain', true);
      showToast(`Opened TencentDB KB${target ? ' · ' + target : ''}`);
      return;
    }
    if (sidecarId && window.sidecar?.ui?.toggleAuxPane) {
      const [pluginName, sidecarName] = sidecarId.split('/');
      try {
        window.sidecar.ui.toggleAuxPane({ pluginName, sidecarName, sidecarId, path: sidecarPath, uri: url });
        showToast(`Opening ${sidecarId}${sidecarPath !== '/' ? sidecarPath : ''}`);
        return;
      } catch (_) {}
    }
    try {
      await navigator.clipboard?.writeText(url);
      showToast(`Copied ${url}`);
    } catch (_) {
      showToast(url || sidecarId);
    }
    return;
  }

  // Threads interactions
  const threadCard = ev.target.closest('[data-thread-slug]');
  if (threadCard) {
    await selectThread(threadCard.dataset.threadSlug);
    return;
  }
  const hopThread = ev.target.closest('[data-hop-thread]');
  if (hopThread) {
    await selectThread(hopThread.dataset.hopThread);
    return;
  }
  const microTab = ev.target.closest('[data-micro-tab]');
  if (microTab) {
    state.activeMicroTab = microTab.dataset.microTab;
    renderThreadInspector();
    return;
  }
  if (ev.target.closest('#btn-toggle-pin') && state.threadDetail) {
    try {
      const next = !state.threadDetail.pinned;
      const res = await apiPost('/api/v1/threads/pin', { slug: state.threadDetail.slug, pinned: next });
      if (!res.ok) throw new Error(res.error);
      showToast(next ? `Pinned ${state.threadDetail.slug}` : `Unpinned ${state.threadDetail.slug}`);
      await loadThreads(true);
      await selectThread(state.threadDetail.slug);
    } catch (err) {
      showToast(err.message, true);
    }
    return;
  }

  // Ars Umbris interactions
  const auGraphBtn = ev.target.closest('[data-au-graph]');
  if (auGraphBtn) {
    $('inspector').classList.add('hidden');
    await loadAuGraph(auGraphBtn.dataset.auGraph);
    return;
  }
  const auCardBtn = ev.target.closest('[data-au-card]');
  if (auCardBtn) {
    await selectAuCard(auCardBtn.dataset.auCard);
    return;
  }
  const hopAuBtn = ev.target.closest('[data-hop-au]');
  if (hopAuBtn) {
    await selectAuCard(hopAuBtn.dataset.hopAu);
    return;
  }

  // CSAs & KB
  const csaBtn = ev.target.closest('[data-csa-id]');
  if (csaBtn) {
    selectCsa(csaBtn.dataset.csaId);
    return;
  }
  const kbBtn = ev.target.closest('[data-kb-id]');
  if (kbBtn) {
    selectKbCard(kbBtn.dataset.kbId);
    return;
  }

  // Mailbox
  const mbBucket = ev.target.closest('[data-mb-bucket]');
  if (mbBucket) {
    state.mailboxStatusFilter = mbBucket.dataset.mbBucket;
    state.selectedMailboxKey = null;
    if (state.inspectorMode === 'mailbox') closeInspector(false);
    renderMailbox();
    await loadMailbox(true, { silent: true });
    return;
  }
  const mbInspectCard = ev.target.closest('[data-mb-inspect-card]');
  if (mbInspectCard) {
    const rawKey = mbInspectCard.dataset.mbInspectCard;
    const sep = rawKey.lastIndexOf('::');
    if (sep !== -1) {
      openMailboxCardInspector(rawKey.slice(0, sep), rawKey.slice(sep + 2));
    }
    return;
  }
  const mbInspectRaw = ev.target.closest('[data-mb-inspect-raw]');
  if (mbInspectRaw) {
    openMailboxCardInspector(mbInspectRaw.dataset.mbInspectRaw, 'raw', 'proposal');
    return;
  }
  const mbTab = ev.target.closest('[data-mb-tab]');
  if (mbTab) {
    openMailboxCardInspector(mbTab.dataset.mbFile, mbTab.dataset.mbIdx, mbTab.dataset.mbTab);
    return;
  }
  const mbDecide = ev.target.closest('[data-mb-decide]');
  if (mbDecide) {
    const file = mbDecide.dataset.mbFile;
    const decision = mbDecide.dataset.mbDecide;
    try {
      const res = await apiPost('/api/v1/mailbox/decide', { file, decision });
      if (!res.ok) throw new Error(res.error);
      state.mailbox = res.state;
      state._sig.mailbox = JSON.stringify(res.state);
      state.selectedMailboxKey = null;
      if (state.inspectorMode === 'mailbox') closeInspector(false);
      $('subcount-mailbox').textContent = formatMailboxBadge(
        state.mailbox.counts?.pending || 0,
        `${state.mailbox.usedToday}/${state.mailbox.dailyCap}`
      );
      renderMailbox();
      await loadHealth();
      showToast(`${decision === 'approve' ? 'Approved' : 'Rejected'} ${file}`);
    } catch (err) {
      showToast(err.message, true);
    }
    return;
  }

  // Swarm
  const swTaskBtn = ev.target.closest('[data-swarm-task]');
  if (swTaskBtn) {
    selectSwarmTask(swTaskBtn.dataset.swarmTask);
    return;
  }

  // Cross-Tab Deep Links
  const jumpAu = ev.target.closest('[data-jump-au]');
  if (jumpAu) {
    state.brainSub = 'au';
    state.selectedAuGraph = jumpAu.dataset.jumpAu;
    document.querySelectorAll('.subpill[data-subview]').forEach((el) => el.classList.toggle('active', el.dataset.subview === 'au'));
    await switchTab('brain');
    return;
  }
  const jumpAuCard = ev.target.closest('[data-jump-au-card]');
  if (jumpAuCard) {
    const [graph, card] = jumpAuCard.dataset.jumpAuCard.split('::');
    state.brainSub = 'au';
    state.selectedAuGraph = graph;
    document.querySelectorAll('.subpill[data-subview]').forEach((el) => el.classList.toggle('active', el.dataset.subview === 'au'));
    await switchTab('brain', true);
    await loadAuGraph(graph, true);
    await selectAuCard(card);
    return;
  }
  const jumpCsa = ev.target.closest('[data-jump-csa]');
  if (jumpCsa) {
    state.brainSub = 'csa';
    document.querySelectorAll('.subpill[data-subview]').forEach((el) => el.classList.toggle('active', el.dataset.subview === 'csa'));
    await switchTab('brain', true);
    await loadCSAs(true);
    selectCsa(jumpCsa.dataset.jumpCsa);
    return;
  }
  const jumpThread = ev.target.closest('[data-jump-thread]');
  if (jumpThread) {
    await switchTab('threads', true);
    await loadThreads();
    await selectThread(jumpThread.dataset.jumpThread);
  }
});

document.addEventListener('change', async (ev) => {
  if (ev.target.id === 'tw-target') {
    const nameInput = $('tw-micro-name');
    if (nameInput) nameInput.classList.toggle('hidden', ev.target.value !== 'new-micro');
  } else if (ev.target.id === 'swarm-picker') {
    state.selectedSwarmId = ev.target.value;
    state.selectedSwarmTaskId = null;
    $('inspector').classList.add('hidden');
    await loadSwarm(true);
  } else if (ev.target.id === 'ctx-conv-picker') {
    state.selectedContextConvId = ev.target.value;
    await loadContext(state.selectedContextConvId);
    renderContextInspector(true);
  }
});

document.addEventListener('submit', async (ev) => {
  if (ev.target.id === 'thread-write-form' && state.threadDetail) {
    ev.preventDefault();
    const target = $('tw-target').value;
    const title = $('tw-title').value.trim();
    const tags = $('tw-tags').value.trim();
    const body = $('tw-body').value.trim();
    try {
      let res;
      if (target === 'main') {
        res = await apiPost('/api/v1/threads/append', {
          slug: state.threadDetail.slug,
          title,
          tags,
          body,
        });
      } else {
        const microName = target === 'new-micro' ? $('tw-micro-name').value.trim() : target.slice(6);
        res = await apiPost('/api/v1/threads/micro-append', {
          slug: state.threadDetail.slug,
          name: microName,
          title,
          tags,
          body,
        });
      }
      if (!res.ok) throw new Error(res.error);
      showToast('Appended to Antigravity Threads');
      await loadThreads(true);
      await selectThread(state.threadDetail.slug);
    } catch (err) {
      showToast(err.message, true);
    }
  }
});

let searchTimer = null;
$('global-search').addEventListener('input', (ev) => {
  state.search = ev.target.value;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    if (state.tab === 'threads') renderThreads();
    else if (state.tab === 'brain') {
      if (state.brainSub === 'au') renderAuBoard();
      else if (state.brainSub === 'csa') loadCSAs(true);
      else if (state.brainSub === 'kb') loadKBCards(true);
      else if (state.brainSub === 'mailbox') renderMailbox();
    } else if (state.tab === 'swarm') renderSwarm();
  }, 140);
});

function isUserEditingOrSelecting() {
  const active = document.activeElement;
  if (active && active.id !== 'global-search' && /^(INPUT|TEXTAREA|SELECT)$/.test(active.tagName)) {
    return true;
  }
  return Boolean(window.getSelection && String(window.getSelection()).length > 0);
}

let _liveRefreshInFlight = false;
async function refreshLiveView({ isPoll = false } = {}) {
  if (_liveRefreshInFlight) return;
  if (isPoll && document.hidden) return;
  _liveRefreshInFlight = true;
  try {
    await loadHealth();
    if (isPoll && isUserEditingOrSelecting()) return;
    if (state.tab === 'threads') {
      await loadThreads(true, { silent: true });
    } else if (state.tab === 'brain') {
      await loadBrainSubView(true, { silent: true });
    } else if (state.tab === 'swarm') {
      await loadSwarm(true, { silent: true });
    } else if (state.tab === 'rsi') {
      await loadRsi(true, { silent: true });
    }
  } finally {
    _liveRefreshInFlight = false;
  }
}

// Boot
(async function boot() {
  await Promise.all([loadHealth(), loadContext()]);
  await loadThreads(true);
  // Auto-refresh active view, top counters & mailbox every 5s (zero flicker via payload diff)
  setInterval(() => {
    refreshLiveView({ isPoll: true });
  }, 5000);
  setInterval(() => {
    loadContext('', { isPoll: true });
  }, 15000);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) {
      refreshLiveView();
      loadContext('', { isPoll: true });
    }
  });
  window.addEventListener('focus', () => {
    refreshLiveView();
  });
})();
