(() => {
  const params = new URLSearchParams(window.location.search);
  const TOKEN =
    params.get('token') ||
    params.get('_sidecar_token') ||
    window.__AGY_SIDECAR_TOKEN__ ||
    '';

  const state = {
    activeTab: 'pipeline',
    filter: '',
    health: null,
    pipeline: null,
    fsm: null,
    audit: null,
    wire: null,
  };

  function esc(val) {
    return String(val ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fmtTime(v) {
    if (!v) return '–';
    if (typeof v === 'number') {
      const d = new Date(v > 1e12 ? v : v * 1000);
      return d.toISOString().slice(11, 19) + 'Z';
    }
    const s = String(v);
    return s.length >= 19 ? s.slice(11, 19) + 'Z' : s;
  }

  function tierClass(tier) {
    const t = String(tier || '').toUpperCase();
    if (t.includes('COMPACTION')) return 'hc-tier-compaction';
    if (t.includes('ANTIVIRUS')) return 'hc-tier-antivirus';
    if (t.includes('PARAGON')) return 'hc-tier-paragon';
    if (t.includes('HYDROGEN')) return 'hc-tier-hydrogen';
    if (t.includes('AUDIT')) return 'hc-tier-audit';
    return 'hc-tier-memory';
  }

  async function apiGet(path, queryObj = {}) {
    const qs = new URLSearchParams();
    if (TOKEN) qs.set('token', TOKEN);
    for (const [k, v] of Object.entries(queryObj)) {
      if (v !== undefined && v !== null && v !== '') qs.set(k, String(v));
    }
    const url = `${path}${qs.toString() ? `?${qs.toString()}` : ''}`;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 14000);
    try {
      const headers = {};
      if (TOKEN) headers['X-Sidecar-Token'] = TOKEN;
      const res = await fetch(url, { headers, signal: ctrl.signal, cache: 'no-store' });
      const raw = await res.text();
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}: ${raw.slice(0, 160)}`);
      }
      return JSON.parse(raw);
    } finally {
      clearTimeout(timer);
    }
  }

  function openInspector(kicker, title, htmlBody) {
    const el = document.getElementById('inspector');
    document.getElementById('inspector-kicker').textContent = kicker;
    document.getElementById('inspector-title').textContent = title;
    document.getElementById('inspector-body').innerHTML = htmlBody;
    el.classList.remove('hidden');
  }

  function closeInspector() {
    document.getElementById('inspector').classList.add('hidden');
  }

  function renderHealth(h) {
    const pill = document.getElementById('health-pill');
    if (!h || !h.ok) {
      pill.className = 'hc-pill hc-pill-err';
      pill.textContent = 'offline';
      return;
    }
    pill.className = 'hc-pill hc-pill-ok';
    pill.textContent = `${h.hooksCount} hooks · ${h.calibrationArmed}/${h.calibrationTotal} armed`;
    document.getElementById('badge-pipeline').textContent = String(h.hooksCount || 6);
    document.getElementById('badge-fsm').textContent = String(h.counts?.deltaRingRows ?? 0);
    document.getElementById('badge-audit').textContent = String(h.counts?.stopReviewRuns ?? 0);
    document.getElementById('badge-wire').textContent = String(h.counts?.gateEvents ?? 0);
  }

  function renderPipeline() {
    const data = state.pipeline;
    const stageEl = document.getElementById('stage');
    if (!data) {
      stageEl.innerHTML = '<div class="hc-empty">No pipeline telemetry loaded yet.</div>';
      return;
    }
    const q = state.filter.trim().toLowerCase();
    const h = state.health || {};
    const kpiHtml = `
      <div class="hc-kpi-grid">
        <div class="hc-kpi">
          <div class="hc-kpi-label">Hook Runtimes</div>
          <div class="hc-kpi-val">${esc((h.runtimePlugins || []).length || 3)} / ${esc(data.totalHooks)}</div>
          <div class="hc-kpi-sub">tencentdb · epochseal · paragon</div>
        </div>
        <div class="hc-kpi">
          <div class="hc-kpi-label">Ordered Stages</div>
          <div class="hc-kpi-val">${esc(data.totalStages)}</div>
          <div class="hc-kpi-sub">3-plugin live hooks.json</div>
        </div>
        <div class="hc-kpi">
          <div class="hc-kpi-label">System One Gates</div>
          <div class="hc-kpi-val">${esc(h.calibrationArmed ?? 0)}/${esc(h.calibrationTotal ?? 0)}</div>
          <div class="hc-kpi-sub">dial=${esc(h.dialMode || 'ANTIVIRUS_HYBRID')} · TDAI anchors=${esc(h.counts?.domainAnchors ?? 0)}</div>
        </div>
        <div class="hc-kpi">
          <div class="hc-kpi-label">WAL Delta Ring</div>
          <div class="hc-kpi-val">${esc(h.counts?.deltaRingRows ?? 0)}</div>
          <div class="hc-kpi-sub">SEALS=${esc(h.counts?.mpseCards ?? 0)} · L1=${esc(h.counts?.hotL1Facts ?? 0)} · cache=${esc(h.counts?.cleanPromptCache ?? 0)}</div>
        </div>
      </div>
    `;

    const lanes = (data.hooks || [])
      .map((hk) => {
        const matchedStages = (hk.stages || []).filter(
          (st) => !q || `${hk.hookName} ${st.name} ${st.tier} ${st.fileLine} ${st.description}`.toLowerCase().includes(q)
        );
        if (q && matchedStages.length === 0) return '';
        const rowsHtml = matchedStages
          .map(
            (st) => `
          <button type="button" class="hc-stage-row" data-stage-id="${esc(st.id)}" data-hook="${esc(hk.hookName)}">
            <span class="hc-step-num">${esc(st.order)}</span>
            <div class="hc-stage-main">
              <div class="hc-stage-top">
                <span class="hc-stage-name">${esc(st.name)}</span>
                <span class="hc-tier ${tierClass(st.tier)}">${esc(st.tier)}</span>
              </div>
              <div class="hc-stage-desc">${esc(st.description)}</div>
              <div class="hc-stage-meta">
                <span>${esc(st.fileLine)}</span>
                ${st.liveHits > 0 ? `<span>hits=${esc(st.liveHits)}</span>` : ''}
              </div>
            </div>
          </button>`
          )
          .join('');

        return `
          <section class="hc-lane">
            <div class="hc-lane-head">
              <div>
                <div class="hc-lane-title">${esc(hk.hookName)}</div>
                <div class="hc-lane-role">${esc(hk.roleTag)}</div>
              </div>
              <span class="hc-pill ${hk.configured ? 'hc-pill-ok' : 'hc-pill-warn'}">${hk.configured ? `${hk.stageCount} steps` : 'unpinned'}</span>
            </div>
            ${rowsHtml}
          </section>
        `;
      })
      .join('');

    stageEl.innerHTML = `${kpiHtml}<div class="hc-lane-grid">${lanes || '<div class="hc-empty">No stages match filter.</div>'}</div>`;

    stageEl.querySelectorAll('.hc-stage-row').forEach((btn) => {
      btn.addEventListener('click', () => {
        const hkName = btn.getAttribute('data-hook');
        const stId = btn.getAttribute('data-stage-id');
        const hk = (data.hooks || []).find((x) => x.hookName === hkName);
        const st = hk?.stages.find((x) => x.id === stId);
        if (!st) return;
        const cmdHtml = (hk.commands || [])
          .map((c) => `<code>[${esc(c.plugin || 'core')}] ${esc(c.matcher)} -> ${esc(c.command)} (${esc(c.timeout)}s)</code>`)
          .join('<br>');
        openInspector(
          `${hkName} · STEP #${st.order} · ${st.tier}`,
          st.name,
          `
            <div class="hc-kpi-sub">${esc(st.description)}</div>
            <div class="hc-stage-meta"><span>Source: ${esc(st.fullPath)}:${esc(st.line)}</span></div>
            <div class="hc-kpi-sub"><strong>Live hooks.json command:</strong><br>${cmdHtml || 'n/a'}</div>
            <pre class="hc-code">${esc(st.excerpt || '(no source excerpt)')}</pre>
          `
        );
      });
    });
  }

  function renderFsm() {
    const data = state.fsm;
    const stageEl = document.getElementById('stage');
    if (!data) {
      stageEl.innerHTML = '<div class="hc-empty">No Epoch Seal FSM state loaded.</div>';
      return;
    }
    const f = data.activeFsm || {};
    const ceil = Math.max(1, Number(f.effective_ceiling || 512000));
    const activeTok = Number(f.last_active_tokens || 0);
    const peakTok = Number(f.peak_pre_tokens || 0);
    const pct = Math.min(100, Math.round((activeTok / ceil) * 1000) / 10);
    const fillColor =
      pct >= 88 ? '#f43f5e' : pct >= 65 ? '#f59e0b' : '#10b981';
    const statePill =
      f.fsm_state === 'CRITICAL_SEAL'
        ? 'hc-pill-err'
        : f.fsm_state === 'ARMED'
          ? 'hc-pill-warn'
          : 'hc-pill-ok';

    const hotHtml = (data.hotFacts || [])
      .slice(0, 12)
      .map((hf) => {
        const hPct = Math.max(4, Math.min(100, Math.round(Number(hf.heat_score || 0) * 100)));
        return `
          <div class="hc-heat-row">
            <div class="hc-heat-top">
              <span><strong>${esc(hf.topic_key)}</strong> ${hf.promote_l2 ? '★L2' : ''}</span>
              <span>H=${Number(hf.heat_score || 0).toFixed(2)} · hits=${esc(hf.access_count)} · ${esc(hf.tier)}</span>
            </div>
            <div class="hc-heat-bar"><div class="hc-heat-fill" style="width:${hPct}%"></div></div>
            <div class="hc-stage-desc">${esc(String(hf.summary || '').slice(0, 140))}</div>
          </div>
        `;
      })
      .join('');

    const ringRows = (data.deltaRing || [])
      .slice(0, 16)
      .map(
        (d) => `
        <tr>
          <td><code>#${esc(d.id)}</code></td>
          <td><span class="hc-tier hc-tier-compaction">${esc(d.delta_kind)}</span></td>
          <td>${esc(d.tool_name)}</td>
          <td>${esc(String(d.payload?.summary || '').slice(0, 95))}</td>
          <td>${d.harvested ? '<span class="hc-pill hc-pill-muted">harvested</span>' : '<span class="hc-pill hc-pill-warn">staged</span>'}</td>
        </tr>`
      )
      .join('');

    const cardRows = (data.mpseCards || [])
      .slice(0, 8)
      .map(
        (c) => `
        <tr>
          <td><code>${esc(c.seal_id)}</code></td>
          <td>${esc(c.trigger_event)}</td>
          <td>${esc(c.pre_tokens)}</td>
          <td><code>${esc(String(c.card_sha16 || '').slice(0, 12))}</code></td>
          <td><code>${esc(c.tdai_ref || 'local-wal')}</code></td>
        </tr>`
      )
      .join('');

    stageEl.innerHTML = `
      <section class="hc-section">
        <div class="hc-section-head">
          <h3 class="hc-section-title">EpochSealFSM Context Window Meter (${esc(String(f.session_id || '').slice(0, 12))})</h3>
          <span class="hc-pill ${statePill}">${esc(f.fsm_state || 'CRUISING')} · ep#${esc(f.epoch_num ?? 0)}</span>
        </div>
        <div class="hc-gauge-track">
          <div class="hc-gauge-fill" style="width:${pct}%;background:${fillColor}"></div>
        </div>
        <div class="hc-gauge-marks">
          <span>0%</span>
          <span>Active: ${esc(activeTok.toLocaleString())} / ${esc(ceil.toLocaleString())} (${pct}%) · Peak: ${esc(peakTok.toLocaleString())}</span>
          <span>65% ARMED · 88% SEAL</span>
        </div>
      </section>

      <div class="hc-two-col">
        <section class="hc-section">
          <div class="hc-section-head">
            <h3 class="hc-section-title">L1_HOT External Window &amp; Heat Decay</h3>
            <span class="hc-badge">${(data.hotFacts || []).length} facts</span>
          </div>
          ${hotHtml || '<div class="hc-empty">No L1 hot facts indexed yet.</div>'}
        </section>

        <section class="hc-section">
          <div class="hc-section-head">
            <h3 class="hc-section-title">Immutable EpochSeal Pointer-Seal Cards</h3>
            <span class="hc-badge">${(data.mpseCards || []).length} sealed</span>
          </div>
          ${
            cardRows
              ? `<div class="hc-table-wrap"><table class="hc-table"><thead><tr><th>Seal ID</th><th>Trigger</th><th>Pre Tok</th><th>SHA-16</th><th>TDAI Ref</th></tr></thead><tbody>${cardRows}</tbody></table></div>`
              : '<div class="hc-empty">No VIRTUAL_PRE_COMPACT cards sealed yet (fires at >=88% ceiling).</div>'
          }
        </section>
      </div>

      <section class="hc-section">
        <div class="hc-section-head">
          <h3 class="hc-section-title">PostToolUse Delta Staging Ring (Cap 200 · 0 HTTP)</h3>
          <span class="hc-badge">${(data.deltaRing || []).length} recent</span>
        </div>
        ${
          ringRows
            ? `<div class="hc-table-wrap"><table class="hc-table"><thead><tr><th>ID</th><th>Kind</th><th>Tool</th><th>Delta Summary</th><th>State</th></tr></thead><tbody>${ringRows}</tbody></table></div>`
            : '<div class="hc-empty">Delta staging ring is currently empty.</div>'
        }
      </section>
    `;
  }

  function renderAudit() {
    const data = state.audit;
    const stageEl = document.getElementById('stage');
    if (!data) {
      stageEl.innerHTML = '<div class="hc-empty">No audit telemetry loaded.</div>';
      return;
    }

    const calRows = (data.calibration?.gates || [])
      .map(
        (g) => `
        <tr>
          <td><code>${esc(g.name)}</code></td>
          <td><span class="hc-pill ${g.armed ? 'hc-pill-ok' : 'hc-pill-err'}">${g.armed ? 'ARMED' : 'UNARMED'}</span></td>
          <td>${esc(g.actThreshold.toFixed(3))}</td>
          <td>${g.trainSep !== null ? esc(g.trainSep) : '–'}</td>
          <td>${g.holdoutSep !== null ? esc(g.holdoutSep) : '–'}</td>
          <td>${esc(g.abstained)}</td>
        </tr>`
      )
      .join('');

    const revRows = (data.reviewRuns || [])
      .slice(0, 15)
      .map(
        (r) => `
        <tr>
          <td>${fmtTime(r.ts)}</td>
          <td><code>${esc(r.stage0_route)}</code> (${Number(r.stage0_score || 0).toFixed(2)})</td>
          <td>${esc(r.stage1_status)}</td>
          <td><span class="hc-pill ${r.stage2_status === 'FLAWED' ? 'hc-pill-err' : 'hc-pill-ok'}">${esc(r.stage2_status)}</span></td>
          <td>${esc(r.loop_num)}/3</td>
          <td>${esc(r.curation_status)} (${esc(r.shortlist_count)})</td>
          <td>${esc(r.elapsed_ms)}ms</td>
        </tr>`
      )
      .join('');

    const survRows = (data.survivalAudits || [])
      .slice(0, 15)
      .map(
        (a) => `
        <tr>
          <td><code>${esc(String(a.session_id || '').slice(0, 8))}</code> #${esc(a.epoch_num)}</td>
          <td><span class="hc-pill ${a.status === 'OK' ? 'hc-pill-ok' : 'hc-pill-warn'}">${esc(a.status)}</span></td>
          <td>${esc(a.in_ram_p)}/${esc(a.total_open_p)} (wal=${esc(a.archived_wal_p)})</td>
          <td>${esc(a.structural_loss_pct)}%</td>
          <td>${Number(a.behavioral_recall_p) >= 0 ? Number(a.behavioral_recall_p).toFixed(2) : 'pending'}</td>
          <td>${(a.missing_sections || []).length ? esc(a.missing_sections.join(', ')) : 'none'}</td>
        </tr>`
      )
      .join('');

    stageEl.innerHTML = `
      <section class="hc-section">
        <div class="hc-section-head">
          <h3 class="hc-section-title">Stop 2-Phase Review Cascade &amp; Primary-Model Curation Log</h3>
          <span class="hc-badge">${(data.reviewRuns || []).length} runs</span>
        </div>
        ${
          revRows
            ? `<div class="hc-table-wrap"><table class="hc-table"><thead><tr><th>Time</th><th>Stage 0 Router</th><th>Stage 1</th><th>Stage 2 Hydrogen-High</th><th>Loop</th><th>Curation</th><th>Latency</th></tr></thead><tbody>${revRows}</tbody></table></div>`
            : '<div class="hc-empty">No Stop cascade runs recorded yet (fires on fullyIdle Stop).</div>'
        }
      </section>

      <section class="hc-section">
        <div class="hc-section-head">
          <h3 class="hc-section-title">Unforgeable 4-Axis Epoch Survival Audits</h3>
          <span class="hc-badge">${(data.survivalAudits || []).length} audits</span>
        </div>
        ${
          survRows
            ? `<div class="hc-table-wrap"><table class="hc-table"><thead><tr><th>Session/Ep</th><th>Status</th><th>P-Pins (RAM/Total)</th><th>Struct Loss</th><th>Turn-1 Beh p</th><th>Missing Sections</th></tr></thead><tbody>${survRows}</tbody></table></div>`
            : '<div class="hc-empty">No post-compaction survival audits recorded yet.</div>'
        }
      </section>

      <section class="hc-section">
        <div class="hc-section-head">
          <h3 class="hc-section-title">Paragon System One (:8090) Armed Calibration Matrix</h3>
          <span class="hc-pill hc-pill-ok">${esc(data.calibration?.armedCount ?? 0)}/${esc(data.calibration?.totalGates ?? 0)} armed</span>
        </div>
        <div class="hc-table-wrap">
          <table class="hc-table">
            <thead><tr><th>Gate ID</th><th>State</th><th>Act Thr</th><th>Train Sep</th><th>Holdout Sep</th><th>Abstained</th></tr></thead>
            <tbody>${calRows || '<tr><td colspan="6">No calibration manifest found.</td></tr>'}</tbody>
          </table>
        </div>
      </section>
    `;
  }

  function renderWire() {
    const data = state.wire;
    const stageEl = document.getElementById('stage');
    if (!data) {
      stageEl.innerHTML = '<div class="hc-empty">No live event wire data loaded.</div>';
      return;
    }

    const evRows = (data.events || [])
      .slice(0, 40)
      .map(
        (e) => `
        <tr>
          <td>${fmtTime(e.ts)}</td>
          <td><code>${esc(String(e.conv_id || '').slice(0, 8))}</code></td>
          <td><span class="hc-tier ${String(e.event || '').includes('BLOCK') || String(e.event || '').includes('DENY') ? 'hc-tier-antivirus' : 'hc-tier-audit'}">${esc(e.event)}</span></td>
          <td>${esc(String(e.detail || '').slice(0, 140))}</td>
        </tr>`
      )
      .join('');

    const jcRows = (data.judgeCache || [])
      .slice(0, 25)
      .map(
        (j) => `
        <tr>
          <td>${fmtTime(j.created_at)}</td>
          <td><code>${esc(j.qid)}</code></td>
          <td>${Number(j.prob || 0).toFixed(3)}</td>
          <td><span class="hc-pill ${j.policy === 'act' ? 'hc-pill-warn' : 'hc-pill-muted'}">${esc(j.policy)}</span></td>
          <td>${esc(j.status)}</td>
        </tr>`
      )
      .join('');

    stageEl.innerHTML = `
      <div class="hc-two-col">
        <section class="hc-section">
          <div class="hc-section-head">
            <h3 class="hc-section-title">Live Gate Events Stream (verify_gate.sqlite)</h3>
            <span class="hc-badge">${(data.events || []).length} events</span>
          </div>
          ${
            evRows
              ? `<div class="hc-table-wrap"><table class="hc-table"><thead><tr><th>Time</th><th>Conv</th><th>Event</th><th>Detail</th></tr></thead><tbody>${evRows}</tbody></table></div>`
              : '<div class="hc-empty">No gate events recorded.</div>'
          }
        </section>

        <section class="hc-section">
          <div class="hc-section-head">
            <h3 class="hc-section-title">System One (:8090) Judge Probability Cache</h3>
            <span class="hc-badge">${(data.judgeCache || []).length} cached</span>
          </div>
          ${
            jcRows
              ? `<div class="hc-table-wrap"><table class="hc-table"><thead><tr><th>Time</th><th>Question ID</th><th>Prob</th><th>Policy</th><th>Status</th></tr></thead><tbody>${jcRows}</tbody></table></div>`
              : '<div class="hc-empty">Judge cache is empty.</div>'
          }
        </section>
      </div>
    `;
  }

  function renderActiveTab() {
    if (state.activeTab === 'pipeline') renderPipeline();
    else if (state.activeTab === 'fsm') renderFsm();
    else if (state.activeTab === 'audit') renderAudit();
    else if (state.activeTab === 'wire') renderWire();
  }

  async function refreshAll() {
    try {
      const [health, pipeline, fsm, audit, wire] = await Promise.all([
        apiGet('/api/v1/health'),
        apiGet('/api/v1/pipeline'),
        apiGet('/api/v1/fsm'),
        apiGet('/api/v1/audit'),
        apiGet('/api/v1/wire', { q: state.filter }),
      ]);
      state.health = health;
      state.pipeline = pipeline;
      state.fsm = fsm;
      state.audit = audit;
      state.wire = wire;
      renderHealth(health);
      renderActiveTab();
      window.__STUDIO_BOOT_OK__ = true;
    } catch (err) {
      const hp = document.getElementById('health-pill');
      hp.className = 'hc-pill hc-pill-err';
      hp.textContent = 'fetch error';
      document.getElementById('stage').innerHTML = `<div class="hc-empty">Telemetry load error: ${esc(err.message)}<br><button class="hc-btn" onclick="location.reload()">Retry</button></div>`;
    }
  }

  document.querySelectorAll('.tab[data-tab]').forEach((tabBtn) => {
    tabBtn.addEventListener('click', () => {
      document.querySelectorAll('.tab[data-tab]').forEach((b) => {
        b.classList.remove('active');
        b.setAttribute('aria-selected', 'false');
      });
      tabBtn.classList.add('active');
      tabBtn.setAttribute('aria-selected', 'true');
      state.activeTab = tabBtn.getAttribute('data-tab') || 'pipeline';
      closeInspector();
      renderActiveTab();
    });
  });

  document.getElementById('btn-refresh').addEventListener('click', () => {
    refreshAll();
  });
  document.getElementById('inspector-close').addEventListener('click', closeInspector);

  const filterInput = document.getElementById('global-filter');
  let filterTimer = null;
  filterInput.addEventListener('input', () => {
    state.filter = filterInput.value;
    clearTimeout(filterTimer);
    filterTimer = setTimeout(async () => {
      if (state.activeTab === 'wire') {
        state.wire = await apiGet('/api/v1/wire', { q: state.filter }).catch(() => state.wire);
      }
      renderActiveTab();
    }, 180);
  });

  refreshAll();
})();
