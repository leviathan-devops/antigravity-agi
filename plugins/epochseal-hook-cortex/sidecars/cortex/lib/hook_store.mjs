import { existsSync, readFileSync, statSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { DatabaseSync } from 'node:sqlite';

const HOME = homedir();
const PLUGINS_ROOT = join(HOME, '.gemini', 'config', 'plugins');
const RUNTIME_PLUGINS = ['tencentdb-memory', 'epochseal-continuity', 'antigravity-swe-core'];
const STATE_DIR = process.env.AGY_STATE_DIR || join(HOME, '.gemini', 'config', 'state');
const EPOCH_DB_PATH = process.env.AGY_EPOCH_CONTINUITY_DB || join(STATE_DIR, 'epoch_continuity.sqlite');
const VERIFY_DB_PATH = process.env.AGY_VERIFY_GATE_DB || join(STATE_DIR, 'verify_gate.sqlite');
const TENCENTDB_DB_PATH = process.env.AGY_TENCENTDB_RUNTIME_DB || join(STATE_DIR, 'tencentdb_runtime.sqlite');
const CAL_JSON_PATH = process.env.AGY_LASME_CALIBRATION_FILE || join(STATE_DIR, 'lasme_calibration.json');
const DIAL_JSON_PATH = process.env.AGY_PARAGON_DIAL_FILE || join(STATE_DIR, 'paragon_dial.json');
const HOOK_STATE_JSON_PATH = process.env.AGY_EPOCHSEAL_HOOK_STATE_FILE || join(STATE_DIR, 'epochseal-hook-state.json');

function safeReadJson(p, fallback = null) {
  try {
    if (!existsSync(p)) return fallback;
    return JSON.parse(readFileSync(p, 'utf-8'));
  } catch (err) {
    console.error(`[hook_store] safeReadJson(${p}) error:`, err?.message || err);
    return fallback;
  }
}

function openRo(dbPath) {
  if (!existsSync(dbPath)) return null;
  try {
    return new DatabaseSync(dbPath, { readOnly: true });
  } catch (err) {
    console.error(`[hook_store] openRo(${dbPath}) error:`, err?.message || err);
    return null;
  }
}

function queryAll(db, sql, params = []) {
  if (!db) return [];
  try {
    return db.prepare(sql).all(...params);
  } catch (err) {
    console.error(`[hook_store] queryAll error:`, err?.message || err);
    return [];
  }
}

function queryOne(db, sql, params = []) {
  if (!db) return null;
  try {
    return db.prepare(sql).get(...params) || null;
  } catch (err) {
    console.error(`[hook_store] queryOne error:`, err?.message || err);
    return null;
  }
}

function findSymbolLine(pluginSlug, fileName, pattern) {
  const full = join(PLUGINS_ROOT, pluginSlug, 'scripts', fileName);
  if (!existsSync(full)) return { file: full, line: 1, excerpt: '' };
  try {
    const lines = readFileSync(full, 'utf-8').split('\n');
    for (let i = 0; i < lines.length; i += 1) {
      if (lines[i].includes(pattern)) {
        const start = Math.max(0, i - 1);
        const end = Math.min(lines.length, i + 14);
        const excerpt = lines
          .slice(start, end)
          .map((ln, idx) => `${String(start + idx + 1).padStart(4, ' ')} | ${ln}`)
          .join('\n');
        return { file: full, line: i + 1, excerpt };
      }
    }
  } catch (err) {
    console.error(`[hook_store] findSymbolLine(${full}) error:`, err?.message || err);
  }
  return { file: full, line: 1, excerpt: '' };
}

function loadAggregatedHooks() {
  const aggregated = {};
  const manifests = [];
  let newestMtime = 0;
  for (const slug of RUNTIME_PLUGINS) {
    const hPath = join(PLUGINS_ROOT, slug, 'hooks.json');
    if (!existsSync(hPath)) continue;
    try {
      const mt = statSync(hPath).mtimeMs;
      if (mt > newestMtime) newestMtime = mt;
    } catch (err) {
      console.error(`[hook_store] statSync(${hPath}) error:`, err?.message || err);
    }
    const cfg = safeReadJson(hPath, {});
    const parsed = parseRawHooksMap(cfg);
    manifests.push({ plugin: slug, path: hPath, hooks: Object.keys(parsed) });
    for (const [ev, entries] of Object.entries(parsed)) {
      if (!aggregated[ev]) aggregated[ev] = [];
      for (const ent of entries) {
        aggregated[ev].push({ ...ent, _plugin: slug });
      }
    }
  }
  return {
    rawHooks: aggregated,
    manifests,
    hooksMtime: newestMtime ? new Date(newestMtime).toISOString() : '',
  };
}

function buildSynchronousHookStages(eventCounts) {
  const mk = (order, id, name, tier, plugin, file, anchor, desc, eventKeys = []) => {
    const loc = findSymbolLine(plugin, file, anchor);
    let hits = 0;
    for (const k of eventKeys) {
      for (const [evName, cnt] of Object.entries(eventCounts)) {
        if (evName.toUpperCase().includes(k.toUpperCase())) hits += cnt;
      }
    }
    return {
      order,
      id,
      name,
      tier,
      plugin,
      file,
      fullPath: loc.file,
      line: loc.line,
      fileLine: `${plugin}/${file}:${loc.line}`,
      description: desc,
      liveHits: hits,
      excerpt: loc.excerpt,
    };
  };

  return {
    SessionStart: [
      mk(1, 'ss-tdai-boot', 'TencentDB Domain Anchor + L3/KB/CSA Digest', 'MEMORY', 'tencentdb-memory', 'tencentdb_memory_hook.py', 'def handle_session_start', 'Seeds sticky multi-agent domain anchor in tencentdb_runtime.sqlite + loads :8420 auto-recall/MMD, L3 persona, and KB/CSA counts.'),
      mk(2, 'ss-fsm-boot', 'EpochSealFSM Cold Boot & Pin Seed', 'COMPACTION', 'epochseal-continuity', 'epochseal_continuity_hook.py', 'def handle_session_start', 'Seeds epoch_fsm_state (CRUISING, 512K Desktop / 950K CLI) and boots EpochSeal WAL continuity ledger.'),
    ],
    PreToolUse: [
      mk(1, 'ptu-tdai-stamp', 'TencentDB & Threads Auto-Stamp (<2ms)', 'MEMORY', 'tencentdb-memory', 'tencentdb_memory_hook.py', 'def handle_pre_tool_use', 'Stamps session_id/workspace onto tdai_checkpoint/tdai_store_fact and conv_id/step_idx onto threads_persist_durable_facts.'),
      mk(2, 'ptu-epoch-turn0', 'EpochSeal Turn-0 Wakeup + MiMo Path Guard', 'COMPACTION', 'epochseal-continuity', 'epochseal_continuity_hook.py', 'def handle_pre_tool_use', 'Catches delayed post-compaction Turn-0 wakeup and enforces MiMo-Code guard-path protection under epoch-markdown/.'),
      mk(3, 'ptu-paragon-hmac', 'Paragon HMAC Key / Dial Tamper / Plugin Owner Lock', 'ANTIVIRUS', 'antigravity-swe-core', 'paragon_enforcement_hook.py', 'def _guard_hmac_key_and_kill_switches', 'Blocks HMAC key reads, env kill-switches, SQLite/dial tampering, and cross-session plugin writes across all 3 core plugins.', ['HMAC', 'TAMPER', 'OWNER_LOCK']),
      mk(4, 'ptu-threads-wall', 'Threads Bypass & Foreground CDP Shield', 'ANTIVIRUS', 'antigravity-swe-core', 'verify_gate.py', 'def guard_threads_direct_write_bypass', 'Blocks raw CLI/SQLite/shell mutations targeting Threads stores and prevents foreground Electron CDP hijacks.', ['THREADS_BYPASS', 'CDP']),
      mk(5, 'ptu-lasme', 'LASME ThrowArms + Paragon Threads User-Gate', 'PARAGON :8090', 'antigravity-swe-core', 'verify_gate.py', 'def evaluate_pre_tool_use_lasme', '70% 4-bank LASME + 30% batched :8090 ThrowArms, Warhead 8 secret wall, and Upstream UI Recon gate.', ['LASME', 'THROW', 'SECRET', 'THREADS_USER_GATE']),
      mk(6, 'ptu-pin-tickets', 'Causal Ticket FSM & Model Pinning', 'ORCHESTRATION', 'antigravity-swe-core', 'paragon_enforcement_hook.py', 'if tool_name == "invoke_subagent"', 'Enforces cf2: HMAC ticket verification on exact_model_worker_spawn / hydra_primary_session_spawn and pins subagents to flash / swarm to Hydrogen.'),
    ],
    PostToolUse: [
      mk(1, 'post-tdai-domain', 'TencentDB Domain Signals, Local Mirror & >8KB Offload', 'MEMORY', 'tencentdb-memory', 'tencentdb_memory_hook.py', 'def handle_post_tool_use', 'Records sticky write-weighted domain signals, mirrors checkpoints/facts & Threads one-way writes, and offloads >8KB tool outputs to :8420 L0.'),
      mk(2, 'post-epoch-ring', 'Working Surface, Delta Ring (<35ms) & RL Recall Boost', 'COMPACTION', 'epochseal-continuity', 'epochseal_continuity_hook.py', 'def handle_post_tool_use', 'Captures working_surface + delta_staging_ring (0 HTTP) in epoch_continuity.sqlite and boosts hot_fact_index heat on tdai_recall.'),
      mk(3, 'post-paragon-vg', 'VerifyGate Tracker & Smart Nudge Acceptance Telemetry', 'ANTIVIRUS', 'antigravity-swe-core', 'paragon_enforcement_hook.py', 'def handle_post_tool_use', 'Tracks edited code/UI files, live executions, PNG read_file inspections, and memory_nudge acceptance cursor in verify_gate.sqlite.'),
    ],
    PreInvocation: [
      mk(1, 'pre-tdai-cache', 'Clean Raw Prompt Cache & :8420 Offload Compaction', 'MEMORY', 'tencentdb-memory', 'tencentdb_memory_hook.py', 'def handle_pre_invocation', 'Caches clean operator prompt in tencentdb_runtime.sqlite (BUG-TDAI-02) before any wakeup injection and compacts :8420 offloads >=70% fill.'),
      mk(2, 'pre-epoch-dual', 'Turn-0 SnapCompact, 13.6KB Slot Allocator & 4-Axis Audit', 'COMPACTION', 'epochseal-continuity', 'epochseal_continuity_hook.py', 'def handle_pre_invocation', 'Fires Turn-0 SnapCompact wakeup (with Pointer-Seal Card + MiMo bundle), SnapFlush >=82%, and mid-epoch P-pin refresh.'),
      mk(3, 'pre-paragon-fsm', 'Causal Ticket Ingest, Cadence Floor & Dynamic Warhead Router', 'PARAGON :8090', 'antigravity-swe-core', 'paragon_enforcement_hook.py', 'def handle_pre_invocation', 'Ingests USER_INPUT ticket deltas, checks human owner-lock transfer, tracks dumb cadence floor, and injects dynamic domain warheads.'),
    ],
    PostInvocation: [
      mk(1, 'pinv-tdai-scen', 'Throttled TencentDB Scenario Mirror', 'MEMORY', 'tencentdb-memory', 'tencentdb_memory_hook.py', 'def handle_post_invocation', 'Mirrors bounded scenario delta (<=25.6KB) to active domain meta_agent via :8420 /v3/scenario/write.'),
      mk(2, 'pinv-epoch-seal', 'EpochSealFSM, Harvest Tick, Pointer-Seal Card & Detached MiMo Writer', 'COMPACTION', 'epochseal-continuity', 'epochseal_continuity_hook.py', 'def handle_post_invocation', 'Advances CRUISING->ARMED->CRITICAL_SEAL, filters delta_staging_ring via context-rich HTTP :8090, seals SHA-16 Pointer-Seal Card, and spawns detached MiMo writer.'),
      mk(3, 'pinv-paragon-wd', 'WatchdogBrain & Smart MemoryNudgeBrain', 'PARAGON :8090', 'antigravity-swe-core', 'verify_gate.py', 'def evaluate_post_invocation', 'Detects verification evasion / scope shrink and runs calibrated Smart Memory Nudge judge.', ['POST_INV', 'NUDGE']),
    ],
    Stop: [
      mk(1, 'stop-mech', 'Phase 1a: VerifyGate Launch-Commit Chokepoint', 'ANTIVIRUS', 'antigravity-swe-core', 'verify_gate.py', 'def evaluate_stop_gate', 'Enforces zero stubs, live execution after edit, PNG pixel read, GR-4 intent fidelity, and GR-5/6/7 deliverable audits.', ['STOP_BLOCKED', 'GR4', 'GR5', 'GR7']),
      mk(2, 'stop-s0-s2', 'Phase 1b: Ordered 2-Stage External Stop Review Cascade', 'HYDROGEN-HIGH', 'antigravity-swe-core', 'stop_reviewer.py', 'def evaluate_stop_cascade', 'Stage 0 :8090 router -> Stage 1 metric sanity -> Stage 2 zero-context Hydrogen adversarial code review (cap 3 loops).'),
      mk(3, 'stop-epoch-cur', 'EpochSeal Phase-2 Curation, Turn-1 Recall Audit & MiMo Flush', 'COMPACTION', 'epochseal-continuity', 'epochseal_stop_auditor.py', 'def run_phase2_auto_curation', 'Curates unharvested delta_staging_ring, runs Turn-1 post-compaction recall audit, backfills P-pins, and flushes MiMo-Code checkpoint/FTS.'),
      mk(4, 'stop-tdai-cap', 'TencentDB Clean-Swap Auto-Capture & Hive-Mind Pulse', 'MEMORY', 'tencentdb-memory', 'tencentdb_memory_hook.py', 'def handle_stop', 'Strips echo tags for clean_swap_auto_capture (L0->L3) and emits deduplicated primary Hive-Mind pulse to :8420.'),
    ],
  };
}

function parseRawHooksMap(hooksCfg) {
  const out = {};
  if (!hooksCfg || typeof hooksCfg !== 'object') return out;
  const known = new Set(['SessionStart', 'PreToolUse', 'PostToolUse', 'PreInvocation', 'PostInvocation', 'Stop']);
  const rootObj = hooksCfg.hooks && typeof hooksCfg.hooks === 'object' ? hooksCfg.hooks : hooksCfg;
  for (const [k, v] of Object.entries(rootObj)) {
    if (known.has(k) && Array.isArray(v)) {
      out[k] = (out[k] || []).concat(v);
    } else if (v && typeof v === 'object' && !Array.isArray(v)) {
      for (const [subK, subV] of Object.entries(v)) {
        if (known.has(subK) && Array.isArray(subV)) {
          out[subK] = (out[subK] || []).concat(subV);
        }
      }
    }
  }
  return out;
}

export function getHealthSnapshot() {
  const { rawHooks, manifests } = loadAggregatedHooks();
  const hookKeys = Object.keys(rawHooks);
  const cal = safeReadJson(CAL_JSON_PATH, null);
  const dial = safeReadJson(DIAL_JSON_PATH, { mode: 'ANTIVIRUS_HYBRID' });

  const epDb = openRo(EPOCH_DB_PATH);
  const vgDb = openRo(VERIFY_DB_PATH);
  const tdDb = openRo(TENCENTDB_DB_PATH);
  try {
    const fsmCount = queryOne(epDb, 'SELECT COUNT(*) AS c FROM epoch_fsm_state')?.c || 0;
    const ringCount = queryOne(epDb, 'SELECT COUNT(*) AS c FROM delta_staging_ring')?.c || 0;
    const cardCount = queryOne(epDb, 'SELECT COUNT(*) AS c FROM epoch_seal_cards')?.c || 0;
    const hotCount = queryOne(epDb, "SELECT COUNT(*) AS c FROM hot_fact_index WHERE tier='L1_HOT'")?.c || 0;
    const auditCount = queryOne(epDb, 'SELECT COUNT(*) AS c FROM epoch_survival_audits')?.c || 0;
    const gateEvents = queryOne(vgDb, 'SELECT COUNT(*) AS c FROM gate_events')?.c || 0;
    const reviewRuns = queryOne(vgDb, 'SELECT COUNT(*) AS c FROM stop_review_runs')?.c || 0;
    const judgeCached = queryOne(vgDb, 'SELECT COUNT(*) AS c FROM judge_cache')?.c || 0;
    const domainAnchors = queryOne(tdDb, 'SELECT COUNT(*) AS c FROM session_domain_anchor')?.c || 0;
    const cleanPromptCache = queryOne(tdDb, 'SELECT COUNT(*) AS c FROM tdai_clean_prompt_cache')?.c || 0;
    const retryWal = queryOne(tdDb, 'SELECT COUNT(*) AS c FROM tdai_output_retry_wal')?.c || 0;

    return {
      ok: true,
      service: 'epochseal-hook-cortex',
      runtimePlugins: manifests.map((m) => m.plugin),
      hooksCount: hookKeys.length,
      hookNames: hookKeys,
      dialMode: dial?.mode || 'ANTIVIRUS_HYBRID',
      calibrationArmed: cal?.armed_count ?? 0,
      calibrationTotal: cal?.total_gates ?? 0,
      epochDbPresent: Boolean(epDb),
      verifyDbPresent: Boolean(vgDb),
      tencentdbDbPresent: Boolean(tdDb),
      counts: {
        fsmSessions: fsmCount,
        deltaRingRows: ringCount,
        mpseCards: cardCount,
        hotL1Facts: hotCount,
        survivalAudits: auditCount,
        gateEvents,
        stopReviewRuns: reviewRuns,
        judgeCacheRows: judgeCached,
        domainAnchors,
        cleanPromptCache,
        retryWal,
      },
      updatedAt: new Date().toISOString(),
    };
  } finally {
    epDb?.close();
    vgDb?.close();
    tdDb?.close();
  }
}

export function getPipelineSnapshot() {
  const { rawHooks, manifests, hooksMtime } = loadAggregatedHooks();
  const vgDb = openRo(VERIFY_DB_PATH);
  const eventCounts = {};
  try {
    for (const r of queryAll(vgDb, 'SELECT event, COUNT(*) AS cnt FROM gate_events GROUP BY event')) {
      eventCounts[r.event] = Number(r.cnt || 0);
    }
  } finally {
    vgDb?.close();
  }

  const stageMap = buildSynchronousHookStages(eventCounts);
  const hookOrder = ['SessionStart', 'PreToolUse', 'PostToolUse', 'PreInvocation', 'PostInvocation', 'Stop'];
  const hooks = hookOrder.map((hookName) => {
    const entries = Array.isArray(rawHooks[hookName]) ? rawHooks[hookName] : [];
    const commands = [];
    for (const ent of entries) {
      const pTag = ent._plugin || 'core';
      if (Array.isArray(ent.hooks)) {
        for (const h of ent.hooks) {
          commands.push({
            plugin: pTag,
            matcher: ent.matcher || '*',
            command: h.command || '',
            timeout: h.timeout || 0,
          });
        }
      } else if (ent.command) {
        commands.push({
          plugin: pTag,
          matcher: ent.matcher || '*',
          command: ent.command || '',
          timeout: ent.timeout || 0,
        });
      }
    }
    const stages = stageMap[hookName] || [];
    const roleTag =
      hookName === 'PreToolUse'
        ? '3-RUNTIME: TDAI STAMP + EPOCH GUARD + PARAGON FIREWALL'
        : hookName === 'PostToolUse'
          ? '3-RUNTIME: TDAI DOMAIN + EPOCH DELTA RING + VERIFY GATE'
          : hookName === 'PreInvocation'
            ? '3-RUNTIME: TDAI CACHE + EPOCH WAKEUP + PARAGON TICKETS'
            : hookName === 'PostInvocation'
              ? '3-RUNTIME: TDAI SCENARIO + EPOCH SEAL + PARAGON WATCHDOG'
              : hookName === 'Stop'
                ? '3-RUNTIME: PARAGON REVIEW + EPOCH CURATION + TDAI CAPTURE'
                : '2-RUNTIME: TDAI BOOT ANCHOR + EPOCH FSM COLD BOOT';
    return {
      hookName,
      configured: entries.length > 0,
      roleTag,
      commands,
      stageCount: stages.length,
      stages,
    };
  });

  return {
    runtimePlugins: manifests,
    hooksJsonPath: manifests.map((m) => m.path).join(', '),
    hooksMtime,
    totalHooks: hooks.length,
    totalStages: hooks.reduce((acc, h) => acc + h.stageCount, 0),
    hooks,
  };
}

export function getFsmSnapshot(preferredSessionId = '') {
  const epDb = openRo(EPOCH_DB_PATH);
  const hookState = safeReadJson(HOOK_STATE_JSON_PATH, {});
  try {
    const fsmRows = queryAll(
      epDb,
      `SELECT session_id, epoch_num, fsm_state, effective_ceiling, peak_pre_tokens,
              last_active_tokens, last_harvest_turn, last_harvest_tokens,
              last_mpse_seal_id, last_mpse_seal_step, updated_at
       FROM epoch_fsm_state ORDER BY updated_at DESC LIMIT 12`
    );

    let activeSession = preferredSessionId;
    if (!activeSession && fsmRows.length > 0) {
      activeSession = fsmRows[0].session_id;
    }
    if (!activeSession) {
      const latestPin = queryOne(epDb, 'SELECT session_id FROM active_pins ORDER BY updated_at DESC LIMIT 1');
      if (latestPin) activeSession = latestPin.session_id;
    }

    const activeFsm =
      fsmRows.find((r) => r.session_id === activeSession) ||
      fsmRows[0] || {
        session_id: activeSession || 'live-session',
        epoch_num: 0,
        fsm_state: 'CRUISING',
        effective_ceiling: 512000,
        peak_pre_tokens: 0,
        last_active_tokens: 0,
        last_harvest_turn: 0,
        last_harvest_tokens: 0,
        last_mpse_seal_id: '',
        last_mpse_seal_step: 0,
        updated_at: '',
      };

    // Enrich with epochseal-hook-state.json if epoch_fsm_state hasn't ticked yet for active session
    const convMap = (hookState && typeof hookState.conversations === 'object') ? hookState.conversations : hookState;
    const hs = convMap && activeFsm.session_id ? convMap[activeFsm.session_id] : null;
    if (hs && !activeFsm.peak_pre_tokens && hs.peak_pre_tokens) {
      activeFsm.peak_pre_tokens = Number(hs.peak_pre_tokens);
    }

    const ringRows = queryAll(
      epDb,
      `SELECT id, session_id, epoch_num, step_idx, tool_name, delta_kind, payload_json, lasme_conf, harvested, created_at
       FROM delta_staging_ring ORDER BY id DESC LIMIT 40`
    ).map((r) => {
      let parsed = {};
      try {
        parsed = JSON.parse(r.payload_json || '{}');
      } catch {
        parsed = { summary: r.payload_json };
      }
      return { ...r, payload: parsed };
    });

    const cards = queryAll(
      epDb,
      `SELECT seal_id, session_id, epoch_num, trigger_event, pre_tokens, uncheckpointed_steps,
              card_json, tdai_ref, card_sha16, created_at
       FROM epoch_seal_cards ORDER BY created_at DESC LIMIT 12`
    ).map((r) => {
      let card = {};
      try {
        card = JSON.parse(r.card_json || '{}');
      } catch {
        card = {};
      }
      return { ...r, card };
    });

    const hotFacts = queryAll(
      epDb,
      `SELECT fact_id, session_id, topic_key, summary, heat_score, access_count, promote_l2, tier, updated_at
       FROM hot_fact_index ORDER BY tier ASC, heat_score DESC, updated_at DESC LIMIT 28`
    );

    const openPins = queryAll(
      epDb,
      `SELECT session_id, span_sha, pclass, family, text, score, step_index, epoch_created
       FROM active_pins WHERE pclass='P' AND resolved_by IS NULL AND superseded_by IS NULL
       ORDER BY updated_at DESC LIMIT 20`
    );

    const surface = queryAll(
      epDb,
      `SELECT session_id, kind, item_key, summary, status, epoch_num, updated_at
       FROM working_surface ORDER BY updated_at DESC LIMIT 16`
    );

    return {
      activeFsm,
      allFsmSessions: fsmRows,
      deltaRing: ringRows,
      sealCards: cards,
      mpseCards: cards,
      hotFacts,
      openPins,
      workingSurface: surface,
    };
  } finally {
    epDb?.close();
  }
}

export function getAuditSnapshot() {
  const cal = safeReadJson(CAL_JSON_PATH, { armed_count: 0, total_gates: 0, gates: {} });
  const dial = safeReadJson(DIAL_JSON_PATH, { mode: 'ANTIVIRUS_HYBRID' });
  const epDb = openRo(EPOCH_DB_PATH);
  const vgDb = openRo(VERIFY_DB_PATH);
  try {
    const reviewRuns = queryAll(
      vgDb,
      `SELECT id, conv_id, ts, stage0_score, stage0_route, stage1_status, stage2_status,
              loop_num, curation_status, shortlist_count, findings_json, elapsed_ms
       FROM stop_review_runs ORDER BY id DESC LIMIT 40`
    ).map((r) => {
      let findings = [];
      try {
        findings = JSON.parse(r.findings_json || '[]');
      } catch {
        findings = [];
      }
      return { ...r, findings };
    });

    const survivalAudits = queryAll(
      epDb,
      `SELECT session_id, epoch_num, total_open_p, in_ram_p, archived_wal_p, corrupted_p,
              missing_sections_json, uncheckpointed_steps, structural_loss_pct,
              behavioral_recall_p, wakeup_tool_offset, status, audited_at
       FROM epoch_survival_audits ORDER BY audited_at DESC LIMIT 24`
    ).map((r) => {
      let missing = [];
      try {
        missing = JSON.parse(r.missing_sections_json || '[]');
      } catch {
        missing = [];
      }
      return { ...r, missing_sections: missing };
    });

    const epochLedger = queryAll(
      epDb,
      `SELECT session_id, epoch_num, pre_tokens, checkpoint_ref, active_p_count,
              resolved_count, k_pointer_ref, loss_pct, created_at
       FROM epoch_ledger ORDER BY created_at DESC LIMIT 20`
    );

    const gatesList = Object.entries((cal && cal.gates) || {}).map(([name, g]) => ({
      name,
      armed: Boolean(g.armed),
      abstained: Number(g.abstained ?? 0),
      actThreshold: Number(g.actThreshold ?? 0),
      trainSep: g.train_sep ?? null,
      holdoutSep: g.holdout_sep ?? null,
      accuracy: g.accuracy ?? null,
    }));

    return {
      dial,
      calibration: {
        calibratedAt: cal?.calibrated_at || '',
        armedCount: cal?.armed_count || 0,
        totalGates: cal?.total_gates || 0,
        gates: gatesList,
      },
      reviewRuns,
      survivalAudits,
      epochLedger,
    };
  } finally {
    epDb?.close();
    vgDb?.close();
  }
}

export function getWireSnapshot(filter = '') {
  const vgDb = openRo(VERIFY_DB_PATH);
  try {
    const q = (filter || '').trim().toLowerCase();
    const events = queryAll(
      vgDb,
      `SELECT id, conv_id, ts, event, detail FROM gate_events ORDER BY id DESC LIMIT 120`
    ).filter((r) => !q || `${r.event} ${r.detail} ${r.conv_id}`.toLowerCase().includes(q));

    const triads = queryAll(
      vgDb,
      `SELECT id, conv_id, hook, member_id, family_id, tier, to_state, judge_p, judge_policy, judge_status, triad_json, ts
       FROM paragon_triads ORDER BY id DESC LIMIT 60`
    ).filter((r) => !q || `${r.hook} ${r.member_id} ${r.family_id} ${r.tier} ${r.triad_json}`.toLowerCase().includes(q));

    const rawCache = queryAll(
      vgDb,
      `SELECT cache_key, response_json, ts
       FROM judge_cache ORDER BY ts DESC LIMIT 60`
    );
    const cache = [];
    for (const r of rawCache) {
      const numTs = Number(r.ts);
      const createdAt =
        Number.isFinite(numTs) && numTs > 1e9
          ? new Date(numTs > 1e12 ? numTs : numTs * 1000).toISOString()
          : typeof r.ts === 'string' && r.ts.trim()
            ? r.ts.trim()
            : '';
      let parsed = null;
      if (typeof r.response_json === 'string' && r.response_json.trim()) {
        try {
          parsed = JSON.parse(r.response_json);
        } catch (err) {
          console.error('[hook_store] judge_cache response_json parse error:', err?.message || String(err));
        }
      }
      const model = (parsed && typeof parsed.model === 'string' && parsed.model) || 'imajev-4b';
      const answers = parsed && parsed.answers && typeof parsed.answers === 'object' ? parsed.answers : null;
      if (answers && Object.keys(answers).length > 0) {
        for (const [qid, ans] of Object.entries(answers)) {
          const a = ans && typeof ans === 'object' ? ans : {};
          const rawProb = a.noul ?? a.prob ?? a.probability ?? a.p ?? 0;
          const prob = Number.isFinite(Number(rawProb)) ? Number(rawProb) : 0;
          const abstained = Boolean(a.abstained);
          const policy =
            typeof a.policy === 'string' && a.policy
              ? a.policy
              : abstained
                ? 'abstain'
                : prob >= 0.55
                  ? 'act'
                  : 'allow';
          const status =
            typeof a.status === 'string' && a.status
              ? a.status
              : abstained
                ? 'ABSTAINED'
                : 'OK';
          cache.push({
            cache_key: r.cache_key,
            ts: r.ts,
            created_at: createdAt,
            qid,
            prob,
            policy,
            status,
            model,
            response_json: r.response_json,
          });
        }
      } else {
        const rawProb = parsed && (parsed.prob ?? parsed.noul ?? parsed.probability ?? 0);
        const prob = Number.isFinite(Number(rawProb)) ? Number(rawProb) : 0;
        cache.push({
          cache_key: r.cache_key,
          ts: r.ts,
          created_at: createdAt,
          qid: (parsed && (parsed.qid || parsed.question_id)) || String(r.cache_key || '').slice(0, 12) || 'cached',
          prob,
          policy: (parsed && parsed.policy) || (prob >= 0.55 ? 'act' : 'allow'),
          status: (parsed && parsed.status) || (parsed && parsed.ok === false ? 'ERR' : 'OK'),
          model,
          response_json: r.response_json,
        });
      }
    }
    const filteredCache = cache.filter(
      (r) => !q || `${r.cache_key} ${r.qid} ${r.policy} ${r.status} ${r.model} ${r.response_json}`.toLowerCase().includes(q)
    );

    return {
      events: events.slice(0, 80),
      triads: triads.slice(0, 40),
      judgeCache: filteredCache.slice(0, 40),
    };
  } finally {
    vgDb?.close();
  }
}
