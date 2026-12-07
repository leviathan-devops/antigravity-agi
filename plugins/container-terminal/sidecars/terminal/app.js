(function () {
  'use strict';

  const qs = new URLSearchParams(window.location.search);
  const TOKEN = qs.get('token') || qs.get('_sidecar_token') || window.__AGY_SIDECAR_TOKEN__ || '';
  const CONV_ID = qs.get('conversationId') || '';

  const state = {
    scope: CONV_ID ? 'session' : 'global',
    containers: [],
    selected: '',
    activeTab: 'terminal',
    pinToBottom: true,
    lastAnsiHash: '',
    pollTimer: null,
    telemetryTimer: null,
  };

  const elHealth = document.getElementById('health-pill');
  const elScope = document.getElementById('scope-pill');
  const elSelect = document.getElementById('container-select');
  const elMetaText = document.getElementById('ct-meta-text');
  const elScrollBadge = document.getElementById('ct-scroll-badge');
  const elScroll = document.getElementById('ct-term-scroll');
  const elPre = document.getElementById('ct-term-pre');
  const elJump = document.getElementById('btn-jump-bottom');
  const elInputForm = document.getElementById('ct-input-bar');
  const elInput = document.getElementById('ct-input');
  const elTelemetry = document.getElementById('ct-telemetry-scroll');

  function apiUrl(path, params) {
    const u = new URL(path, window.location.origin);
    if (TOKEN) u.searchParams.set('token', TOKEN);
    if (params) {
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== null && v !== '') u.searchParams.set(k, String(v));
      });
    }
    return u.toString();
  }

  async function apiFetch(path, opts) {
    const options = opts || {};
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), options.timeoutMs || 10000);
    try {
      const headers = Object.assign({}, options.headers || {});
      if (TOKEN) headers['X-Sidecar-Token'] = TOKEN;
      if (options.body && !headers['Content-Type']) headers['Content-Type'] = 'application/json';
      const url = apiUrl(path, options.params);
      const res = await fetch(url, {
        method: options.method || 'GET',
        headers,
        body: options.body ? JSON.stringify(options.body) : undefined,
        signal: ctrl.signal,
        cache: 'no-store',
      });
      const text = await res.text();
      if (!res.ok) throw new Error('HTTP ' + res.status + ': ' + text.slice(0, 160));
      return text ? JSON.parse(text) : {};
    } finally {
      clearTimeout(timer);
    }
  }

  function escapeHtml(s) {
    return String(s || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  }

  const ANSI_16 = [
    '#1e293b', '#ef4444', '#22c55e', '#eab308', '#3b82f6', '#a855f7', '#06b6d4', '#e2e8f0',
    '#64748b', '#f87171', '#4ade80', '#facc15', '#60a5fa', '#c084fc', '#22d3ee', '#f8fafc',
  ];

  function xterm256(n) {
    if (n < 0 || n > 255) return null;
    if (n < 16) return ANSI_16[n];
    if (n >= 232) {
      const v = 8 + (n - 232) * 10;
      return `rgb(${v},${v},${v})`;
    }
    const idx = n - 16;
    const r = Math.floor(idx / 36);
    const g = Math.floor((idx % 36) / 6);
    const b = idx % 6;
    const map = [0, 95, 135, 175, 215, 255];
    return `rgb(${map[r]},${map[g]},${map[b]})`;
  }

  function ansiToHtml(raw) {
    // Strip OSC, DCS/APC/PM, private-mode CSI (e.g. ESC[>4;2m modifyOtherKeys, ESC[?2026h), and 2-byte ESC sequences
    const src = String(raw || '')
      .replace(/\r\n/g, '\n')
      .replace(/\r/g, '')
      .replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)/g, '')
      .replace(/\x1b[PX^_][\s\S]*?\x1b\\/g, '')
      .replace(/\x1b\[[><?=][0-9;:]*[\x20-\x2f]*[\x40-\x7e]/g, '')
      .replace(/\x1b[()][A-Za-z0-9]/g, '')
      .replace(/\x1b[@-Z\\-_]/g, '');
    const re = /\x1b\[([0-9;:]*)[\x20-\x2f]*([\x40-\x7e])/g;
    let out = '';
    let last = 0;
    let fg = null;
    let bg = null;
    let bold = false;
    let dim = false;
    let italic = false;
    let underline = false;
    let open = false;

    const closeSpan = () => {
      if (open) { out += '</span>'; open = false; }
    };
    const openSpan = () => {
      const styles = [];
      if (fg) styles.push('color:' + fg);
      if (bg) styles.push('background:' + bg);
      if (bold) styles.push('font-weight:700');
      if (dim) styles.push('opacity:0.72');
      if (italic) styles.push('font-style:italic');
      if (underline) styles.push('text-decoration:underline');
      if (styles.length) {
        out += '<span style="' + styles.join(';') + '">';
        open = true;
      }
    };

    let m;
    while ((m = re.exec(src)) !== null) {
      if (m.index > last) {
        out += escapeHtml(src.slice(last, m.index));
      }
      last = re.lastIndex;
      if (m[2] !== 'm') continue;
      const codes = m[1] === '' ? [0] : m[1].split(';').map((x) => parseInt(x, 10));
      closeSpan();
      for (let i = 0; i < codes.length; i++) {
        const c = codes[i];
        if (c === 0 || Number.isNaN(c)) {
          fg = null; bg = null; bold = false; dim = false; italic = false; underline = false;
        } else if (c === 1) bold = true;
        else if (c === 2) dim = true;
        else if (c === 3) italic = true;
        else if (c === 4) underline = true;
        else if (c === 22) { bold = false; dim = false; }
        else if (c === 23) italic = false;
        else if (c === 24) underline = false;
        else if (c >= 30 && c <= 37) fg = ANSI_16[c - 30];
        else if (c === 39) fg = null;
        else if (c >= 40 && c <= 47) bg = ANSI_16[c - 40];
        else if (c === 49) bg = null;
        else if (c >= 90 && c <= 97) fg = ANSI_16[c - 90 + 8];
        else if (c >= 100 && c <= 107) bg = ANSI_16[c - 100 + 8];
        else if (c === 38 && codes[i + 1] === 5 && codes[i + 2] !== undefined) {
          fg = xterm256(codes[i + 2]); i += 2;
        } else if (c === 48 && codes[i + 1] === 5 && codes[i + 2] !== undefined) {
          bg = xterm256(codes[i + 2]); i += 2;
        } else if (c === 38 && codes[i + 1] === 2 && codes[i + 4] !== undefined) {
          fg = `rgb(${codes[i + 2]},${codes[i + 3]},${codes[i + 4]})`; i += 4;
        } else if (c === 48 && codes[i + 1] === 2 && codes[i + 4] !== undefined) {
          bg = `rgb(${codes[i + 2]},${codes[i + 3]},${codes[i + 4]})`; i += 4;
        }
      }
      openSpan();
    }
    if (last < src.length) out += escapeHtml(src.slice(last));
    closeSpan();
    // Strip any stray lone ESC or non-printable control characters so raw ESC glyphs never leak to DOM
    return out.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g, '');
  }

  function updateScrollBadge() {
    if (state.pinToBottom) {
      elScrollBadge.textContent = 'LIVE FOLLOW';
      elScrollBadge.className = 'ct-scroll-badge';
      elJump.style.display = 'none';
    } else {
      elScrollBadge.textContent = 'SCROLLED HISTORY';
      elScrollBadge.className = 'ct-scroll-badge paused';
      elJump.style.display = 'inline-block';
    }
  }

  function scrollToBottom() {
    elScroll.scrollTop = elScroll.scrollHeight;
    state.pinToBottom = true;
    updateScrollBadge();
  }

  // Strictly contain wheel scrolling inside the terminal scrollback (NEVER bubbles to Antigravity chat feed)
  elScroll.addEventListener(
    'wheel',
    (ev) => {
      ev.stopPropagation();
      const atBottomAfter =
        elScroll.scrollHeight - (elScroll.scrollTop + ev.deltaY) - elScroll.clientHeight <= 24;
      if (ev.deltaY < 0) {
        state.pinToBottom = false;
      } else if (atBottomAfter) {
        state.pinToBottom = true;
      }
      updateScrollBadge();
    },
    { passive: true }
  );

  elScroll.addEventListener('scroll', () => {
    const dist = elScroll.scrollHeight - elScroll.scrollTop - elScroll.clientHeight;
    state.pinToBottom = dist <= 24;
    updateScrollBadge();
  });

  elJump.addEventListener('click', scrollToBottom);

  if (typeof ResizeObserver !== 'undefined') {
    new ResizeObserver(() => {
      if (state.pinToBottom) {
        elScroll.scrollTop = elScroll.scrollHeight;
      }
    }).observe(elScroll);
  }

  async function refreshContainers() {
    const data = await apiFetch('/api/v1/containers', {
      params: CONV_ID ? { conversationId: CONV_ID } : {},
    });
    window.__STUDIO_BOOT_OK__ = true;
    state.scope = data.scope || (CONV_ID ? 'session' : 'global');
    state.containers = Array.isArray(data.containers) ? data.containers : [];

    if (CONV_ID) {
      elScope.style.display = 'inline-flex';
      elScope.textContent = 'session ' + CONV_ID.slice(0, 8);
    } else {
      elScope.style.display = 'inline-flex';
      elScope.textContent = 'all sessions (' + state.containers.length + ')';
    }

    const prev = state.selected;
    if (!state.containers.some((c) => c.name === prev)) {
      state.selected = data.preferredContainer || (state.containers[0] ? state.containers[0].name : '');
    }

    elSelect.innerHTML = '';
    if (state.containers.length === 0) {
      const opt = document.createElement('option');
      opt.value = '';
      opt.textContent = CONV_ID ? 'No sandbox in this session' : 'No active sandboxes';
      elSelect.appendChild(opt);
      elHealth.className = 'ct-pill ct-pill-idle';
      elHealth.textContent = 'idle';
      elMetaText.textContent = CONV_ID
        ? 'Session ' + CONV_ID.slice(0, 8) + ' has no bound sandbox yet (zero cross-session bleed)'
        : 'No sandboxes found in state/agy-ct';
      elPre.textContent = CONV_ID
        ? 'Session-scoped Container Terminal ready.\n\nNo container is currently bound to conversation ' +
          CONV_ID +
          '.\nWhen this session runs agy_container_test(action="setup", conversationId="' +
          CONV_ID +
          '"), its isolated bwrap/docker sandbox CLI streams live right here with zero disruption to other sessions.'
        : 'No container sandboxes found yet.';
      return;
    }

    for (const c of state.containers) {
      const opt = document.createElement('option');
      opt.value = c.name;
      opt.textContent = (c.alive ? '● ' : '○ ') + c.name + ' (' + c.backend + ')';
      if (c.name === state.selected) opt.selected = true;
      elSelect.appendChild(opt);
    }

    const cur = state.containers.find((c) => c.name === state.selected) || state.containers[0];
    elHealth.className = cur.alive ? 'ct-pill ct-pill-ok' : 'ct-pill ct-pill-idle';
    elHealth.textContent = cur.alive ? 'ALIVE · ' + cur.backend : 'STOPPED';
  }

  async function refreshPane() {
    if (!state.selected) return;
    const data = await apiFetch('/api/v1/pane', {
      params: { container: state.selected, conversationId: CONV_ID },
    });
    if (!data.ok) {
      elHealth.className = 'ct-pill ct-pill-err';
      elHealth.textContent = data.error || 'error';
      return;
    }
    elHealth.className = data.alive ? 'ct-pill ct-pill-ok' : 'ct-pill ct-pill-idle';
    elHealth.textContent = data.alive ? 'ALIVE · ' + data.backend : 'STOPPED';
    elMetaText.textContent =
      data.containerName +
      ' · ' +
      data.model +
      ' · ' +
      data.lineCount +
      ' lines (hist ' +
      data.historySize +
      ')';

    const sig = data.lineCount + ':' + data.ansi.length + ':' + data.ansi.slice(-120);
    if (sig !== state.lastAnsiHash) {
      state.lastAnsiHash = sig;
      const prevScrollTop = elScroll.scrollTop;
      elPre.innerHTML = ansiToHtml(data.ansi || '(waiting for sandbox output…)');
      if (state.pinToBottom) {
        elScroll.scrollTop = elScroll.scrollHeight;
      } else {
        elScroll.scrollTop = prevScrollTop;
      }
    }
  }

  async function refreshTelemetry() {
    if (!state.selected) {
      elTelemetry.innerHTML = '<div class="ct-empty">No container bound to this session yet.</div>';
      return;
    }
    const data = await apiFetch('/api/v1/telemetry', {
      params: { container: state.selected, conversationId: CONV_ID },
    });
    if (!data.ok) {
      elTelemetry.innerHTML = '<div class="ct-empty">Telemetry error: ' + escapeHtml(data.error) + '</div>';
      return;
    }
    const events = (data.db && data.db.gateEvents) || [];
    const files = data.workspaceFiles || [];
    let html =
      '<div class="ct-card">' +
      '<div class="ct-card-title">Sandbox Isolation &amp; Ownership</div>' +
      '<div class="ct-kv-grid">' +
      '<div class="ct-kv"><div class="ct-kv-label">Container</div><div class="ct-kv-val">' + escapeHtml(data.containerName) + '</div></div>' +
      '<div class="ct-kv"><div class="ct-kv-label">Isolation</div><div class="ct-kv-val">' + escapeHtml(data.hostIsolation) + '</div></div>' +
      '<div class="ct-kv"><div class="ct-kv-label">Model</div><div class="ct-kv-val">' + escapeHtml(data.model) + '</div></div>' +
      '<div class="ct-kv"><div class="ct-kv-label">Owner Session</div><div class="ct-kv-val">' + escapeHtml(data.ownerConversationId || 'unscoped') + '</div></div>' +
      '</div></div>';

    html += '<div class="ct-card"><div class="ct-card-title">Sandbox /workspace Files (' + files.length + ')</div>';
    if (files.length === 0) {
      html += '<div class="ct-kv-val">No files created yet</div>';
    } else {
      html += '<div class="ct-kv-grid">' + files.map((f) => '<div class="ct-kv"><div class="ct-kv-val">' + escapeHtml(f.name) + ' (' + f.size + ' B)</div></div>').join('') + '</div>';
    }
    html += '</div>';

    html += '<div class="ct-card"><div class="ct-card-title">verify_gate.sqlite Gate Events (' + (data.db ? data.db.eventCount : 0) + ')</div>';
    if (events.length === 0) {
      html += '<div class="ct-kv-val">No hook events recorded in container SQLite yet.</div>';
    } else {
      for (const ev of events) {
        const vals = Object.values(ev);
        const kind = ev.event_type || ev.kind || ev.gate || vals[2] || 'EVENT';
        const detail = ev.detail || ev.reason || ev.message || vals[3] || JSON.stringify(ev);
        const isBlock = /BLOCK|DENY|REFUSED|STUB|CAP|ADVANCE/i.test(String(kind) + ' ' + String(detail));
        html +=
          '<div class="ct-event' + (isBlock ? ' block' : '') + '">' +
          '<div class="ct-event-head"><span>' + escapeHtml(kind) + '</span><span>#' + escapeHtml(ev.id || vals[0] || '') + '</span></div>' +
          '<div class="ct-event-msg">' + escapeHtml(detail) + '</div>' +
          '</div>';
      }
    }
    html += '</div>';
    elTelemetry.innerHTML = html;
  }

  async function sendInput(payload) {
    if (!state.selected) return;
    await apiFetch('/api/v1/input', {
      method: 'POST',
      body: Object.assign({ container: state.selected, conversationId: CONV_ID }, payload),
    });
    state.pinToBottom = true;
    updateScrollBadge();
    setTimeout(() => refreshPane().catch(() => {}), 250);
  }

  elSelect.addEventListener('change', () => {
    state.selected = elSelect.value;
    state.lastAnsiHash = '';
    state.pinToBottom = true;
    refreshPane().catch(() => {});
    if (state.activeTab === 'telemetry') refreshTelemetry().catch(() => {});
  });

  document.getElementById('btn-refresh').addEventListener('click', () => {
    state.lastAnsiHash = '';
    refreshContainers().then(() => refreshPane()).catch(() => {});
    if (state.activeTab === 'telemetry') refreshTelemetry().catch(() => {});
  });

  document.getElementById('btn-ctrlc').addEventListener('click', () => {
    sendInput({ key: 'C-c' }).catch(() => {});
  });

  document.getElementById('btn-esc').addEventListener('click', () => {
    sendInput({ key: 'Escape' }).catch(() => {});
  });

  elInputForm.addEventListener('submit', (ev) => {
    ev.preventDefault();
    const txt = elInput.value;
    if (!txt.trim()) {
      sendInput({ key: 'Enter' }).catch(() => {});
    } else {
      elInput.value = '';
      sendInput({ text: txt, enter: true }).catch(() => {});
    }
  });

  document.querySelectorAll('.tab[data-tab]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const tab = btn.getAttribute('data-tab');
      state.activeTab = tab;
      document.querySelectorAll('.tab[data-tab]').forEach((b) => b.classList.toggle('active', b === btn));
      document.getElementById('view-terminal').classList.toggle('active', tab === 'terminal');
      document.getElementById('view-telemetry').classList.toggle('active', tab === 'telemetry');
      if (tab === 'telemetry') refreshTelemetry().catch(() => {});
      else refreshPane().catch(() => {});
    });
  });

  async function boot() {
    await refreshContainers();
    await refreshPane();
    state.pollTimer = setInterval(() => {
      if (document.visibilityState === 'hidden') return;
      if (state.activeTab === 'terminal') {
        refreshPane().catch(() => {});
      }
    }, 650);
    state.telemetryTimer = setInterval(() => {
      if (document.visibilityState === 'hidden') return;
      refreshContainers().catch(() => {});
      if (state.activeTab === 'telemetry') refreshTelemetry().catch(() => {});
    }, 3500);
  }

  boot().catch((e) => {
    elHealth.className = 'ct-pill ct-pill-err';
    elHealth.textContent = 'boot error';
    elPre.textContent = 'Container Terminal boot error: ' + String(e && e.message ? e.message : e);
  });
})();
