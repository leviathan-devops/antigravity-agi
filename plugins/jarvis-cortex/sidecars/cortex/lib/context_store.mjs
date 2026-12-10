import { closeSync, existsSync, openSync, readFileSync, readSync, readdirSync, statSync } from 'node:fs';
import { homedir } from 'node:os';
import { basename, join } from 'node:path';
import { redactValue, sqlQuote, sqliteJson } from './redact.mjs';

const HOME = homedir();
function _loadAgiCfg() {
  try {
    const p = join(HOME, '.antigravity-agi', 'config.json');
    if (existsSync(p)) return JSON.parse(readFileSync(p, 'utf-8'));
  } catch {}
  return {};
}
const _DATA_ROOT = process.env.AGY_DATA_ROOT || _loadAgiCfg().data_root || join(HOME, '.antigravity-agi', 'data');
const BRAIN_DIR = process.env.AGY_BRAIN_DIR || join(HOME, '.gemini', 'antigravity', 'brain');
const SKILLS_DIR = process.env.AGY_SKILLS_DIR || join(HOME, '.gemini', 'config', 'skills');
const AGENTS_MD = process.env.AGY_AGENTS_MD || join(HOME, '.gemini', 'config', 'AGENTS.md');
const TDAI_DB =
  process.env.TDAI_KB_CATALOG_DB ||
  join(HOME, '.gemini', 'config', 'state', 'tdai-kb-catalog.sqlite');
const THREADS_DB =
  process.env.AGY_THREADS_DB || join(_DATA_ROOT, 'threads', 'store.sqlite');
const AETHER_RO_THREADS_DB =
  process.env.AETHER_THREADS_RO_DB || join(HOME, '.omp', 'threads', 'store.sqlite');
const VERIFY_DB =
  process.env.AGY_VERIFY_GATE_DB ||
  join(HOME, '.gemini', 'config', 'state', 'verify_gate.sqlite');
const HOOK_STATE_FILE =
  process.env.AGY_HOOK_STATE_FILE ||
  join(HOME, '.gemini', 'config', 'state', 'epochseal-hook-state.json');
const LEGACY_HOOK_STATE_FILE = join(HOME, '.gemini', 'config', 'state', 'tdai-hook-state.json');

const WINDOW_LIMIT_TOKENS = 1_000_000;
const BASE_OVERHEAD_TOKENS = 38_000;
const PRE_FLUSH_THRESHOLD_PCT = 75.0;

const COMPACTION_TYPES = new Set([
  'CHECKPOINT',
  'CORTEX_STEP_TYPE_CHECKPOINT',
  'CONVERSATION_COMPACTED',
  'COMPACTION',
]);

const SAFE_CONV_RE = /^[a-zA-Z0-9_-]{1,128}$/;
const _transcriptCache = new Map(); // path -> { mtimeMs, size, result }

function readFirstLine(filePath) {
  let fd = null;
  try {
    fd = openSync(filePath, 'r');
    const chunks = [];
    const chunkSize = 8192;
    let offset = 0;
    const maxBytes = 65536;
    while (offset < maxBytes) {
      const buf = Buffer.alloc(chunkSize);
      const bytes = readSync(fd, buf, 0, chunkSize, offset);
      if (bytes <= 0) break;
      const slice = buf.subarray(0, bytes);
      const nl = slice.indexOf(0x0a);
      if (nl >= 0) {
        chunks.push(slice.subarray(0, nl));
        break;
      }
      chunks.push(slice);
      offset += bytes;
    }
    return Buffer.concat(chunks).toString('utf8').trim();
  } catch {
    return '';
  } finally {
    if (fd !== null) {
      try {
        closeSync(fd);
      } catch {
        // ignore
      }
    }
  }
}

function isSubagentTranscript(filePath) {
  const first = readFirstLine(filePath);
  if (!first || first[0] !== '{') return false;
  try {
    const obj = JSON.parse(first);
    return String(obj.source || '') !== 'USER_EXPLICIT' && String(obj.type || '') !== 'USER_INPUT';
  } catch {
    return false;
  }
}

function listRecentConversations(limit = 8) {
  if (!existsSync(BRAIN_DIR)) return [];
  let entries = [];
  try {
    entries = readdirSync(BRAIN_DIR, { withFileTypes: true }).filter((d) => d.isDirectory());
  } catch {
    return [];
  }
  const all = [];
  for (const d of entries) {
    const tpath = join(BRAIN_DIR, d.name, '.system_generated', 'logs', 'transcript.jsonl');
    if (!existsSync(tpath)) continue;
    try {
      const st = statSync(tpath);
      all.push({
        conversationId: d.name,
        path: tpath,
        mtime: st.mtimeMs,
        sizeBytes: st.size,
      });
    } catch {
      // ignore
    }
  }
  all.sort((a, b) => b.mtime - a.mtime);

  const primary = [];
  for (const item of all.slice(0, 40)) {
    const sub = isSubagentTranscript(item.path);
    item.isSubagent = sub;
    if (!sub) primary.push(item);
    if (primary.length >= limit) break;
  }
  return primary.length ? primary : all.slice(0, limit).map((x) => ({ ...x, isSubagent: true }));
}

function isCompactionStep(obj) {
  const t = String(obj.type || '').toUpperCase();
  if (COMPACTION_TYPES.has(t) || t.includes('COMPACT')) return true;
  if (String(obj.source || '').toUpperCase() === 'SYSTEM') {
    if (String(obj.content || '').includes('<CONTEXT_SUMMARY>')) return true;
  }
  return false;
}

function analyzeTranscript(transcriptPath, convId) {
  let rulesTokens = 0;
  try {
    if (existsSync(AGENTS_MD)) rulesTokens = Math.floor(statSync(AGENTS_MD).size / 4);
  } catch {
    rulesTokens = 0;
  }

  let skillsCount = 0;
  try {
    if (existsSync(SKILLS_DIR)) {
      skillsCount = readdirSync(SKILLS_DIR, { withFileTypes: true }).filter(
        (d) => (d.isDirectory() || d.isSymbolicLink()) && existsSync(join(SKILLS_DIR, d.name, 'SKILL.md'))
      ).length;
    }
  } catch {
    skillsCount = 0;
  }

  const overheadTokens = BASE_OVERHEAD_TOKENS + rulesTokens;
  let totalSteps = 0;
  let compactions = 0;
  let lastCompactionStep = 0;
  let lastCompactionTs = '';
  let stepsSinceCompaction = 0;
  let charsSinceCompact = 0;
  let userTurnsSinceCompact = 0;
  let toolCallsSinceCompact = 0;
  let isSubagent = false;
  let transcriptBytes = 0;
  let lastStepTs = '';

  if (transcriptPath && existsSync(transcriptPath)) {
    try {
      const st = statSync(transcriptPath);
      transcriptBytes = st.size;
      const cached = _transcriptCache.get(transcriptPath);
      if (cached && cached.mtimeMs === st.mtimeMs && cached.size === st.size && cached.rulesTokens === rulesTokens && cached.skillsCount === skillsCount) {
        return cached.result;
      }
      const raw = readFileSync(transcriptPath, 'utf8');
      const lines = raw.split(/\r?\n/);
      for (const line of lines) {
        const s = line.trim();
        if (!s || s[0] !== '{') continue;
        totalSteps += 1;
        let obj;
        try {
          obj = JSON.parse(s);
        } catch {
          continue;
        }
        if (totalSteps === 1) {
          isSubagent =
            String(obj.source || '') !== 'USER_EXPLICIT' && String(obj.type || '') !== 'USER_INPUT';
        }
        if (obj.created_at) lastStepTs = String(obj.created_at);

        if (isCompactionStep(obj)) {
          compactions += 1;
          lastCompactionStep =
            obj.step_index !== undefined && obj.step_index !== null
              ? Number(obj.step_index)
              : totalSteps;
          lastCompactionTs = String(obj.created_at || 'unknown');
          stepsSinceCompaction = 0;
          charsSinceCompact = String(obj.content || '').length;
          userTurnsSinceCompact = 0;
          toolCallsSinceCompact = 0;
        } else {
          stepsSinceCompaction += 1;
          const contentLen = String(obj.content || '').length;
          const thinkingLen = String(obj.thinking || '').length;
          const tcalls = Array.isArray(obj.tool_calls) ? obj.tool_calls : [];
          const tcallsLen = tcalls.length ? JSON.stringify(tcalls).length : 0;
          charsSinceCompact += contentLen + thinkingLen + tcallsLen;
          if (String(obj.type || '').toUpperCase() === 'USER_INPUT') {
            userTurnsSinceCompact += 1;
          }
          if (tcalls.length) {
            toolCallsSinceCompact += tcalls.length;
          }
        }
      }
    } catch {
      // keep defaults
    }
  }

  const activeTokens = overheadTokens + Math.floor(charsSinceCompact / 4);
  const usagePct = Math.min(100, Math.round((activeTokens / WINDOW_LIMIT_TOKENS) * 1000) / 10);
  const band = usagePct >= 80 ? 'crit' : usagePct >= 65 ? 'warn' : 'ok';

  const result = {
    conversationId: convId,
    isSubagent,
    activeTokens,
    windowLimitTokens: WINDOW_LIMIT_TOKENS,
    usagePct,
    band,
    preFlushThresholdPct: PRE_FLUSH_THRESHOLD_PCT,
    overheadTokens,
    totalSteps,
    compactions,
    lastCompactionStep,
    lastCompactionTs: lastCompactionTs || null,
    stepsSinceCompaction,
    userTurnsSinceCompaction: userTurnsSinceCompact,
    toolCallsSinceCompaction: toolCallsSinceCompact,
    globalRulesTokens: rulesTokens,
    globalSkillsCount: skillsCount,
    transcriptBytes,
    lastStepTs: lastStepTs || null,
  };
  if (transcriptPath && existsSync(transcriptPath)) {
    try {
      const st = statSync(transcriptPath);
      if (_transcriptCache.size > 24) _transcriptCache.clear();
      _transcriptCache.set(transcriptPath, { mtimeMs: st.mtimeMs, size: st.size, rulesTokens, skillsCount, result });
    } catch {
      // ignore
    }
  }
  return result;
}

function parseAgeMinutes(tsStr) {
  if (!tsStr) return null;
  const s = String(tsStr).trim();
  let iso = s;
  if (!s.includes('T') && /^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}/.test(s)) {
    iso = s.replace(/\s+/, 'T') + (s.length === 16 ? ':00Z' : 'Z');
  }
  const ms = Date.parse(iso);
  if (Number.isNaN(ms)) return null;
  return Math.max(0, Math.round(((Date.now() - ms) / 60000) * 10) / 10);
}

function extractCheckpointSummary(content) {
  const lines = String(content || '').split(/\r?\n/);
  let objective = '';
  let state = '';
  let canvas = [];
  let mode = '';
  for (const raw of lines) {
    const ln = raw.trim();
    if (ln.toUpperCase().startsWith('OBJECTIVE:')) {
      objective = ln.slice(10).trim();
      mode = '';
    } else if (ln.toUpperCase() === 'STATE:') {
      mode = 'state';
    } else if (ln === '[AGY-CANVAS]') {
      mode = 'canvas';
    } else if (/^(DECISIONS|MODIFIED_FILES|OPEN_BUGS):/i.test(ln)) {
      mode = '';
    } else if (mode === 'state' && ln) {
      state += (state ? ' ' : '') + ln;
    } else if (mode === 'canvas' && ln) {
      canvas.push(raw);
    }
  }
  return {
    objective: objective.slice(0, 220),
    state: state.slice(0, 260),
    canvas: canvas.slice(0, 12).join('\n'),
  };
}

function readHookState(convId) {
  if (!convId) return null;
  const candidate = existsSync(HOOK_STATE_FILE) ? HOOK_STATE_FILE : LEGACY_HOOK_STATE_FILE;
  if (!existsSync(candidate)) return null;
  try {
    const all = JSON.parse(readFileSync(candidate, 'utf8'));
    const convMap = all && typeof all === 'object' && all.conversations && typeof all.conversations === 'object' ? all.conversations : all;
    const entry = convMap && typeof convMap === 'object' ? convMap[convId] : null;
    if (!entry || typeof entry !== 'object') return null;
    return {
      trackedCompactions: Number(entry.compactions || 0),
      preWarnCompaction: Number(entry.pre_warn_compaction ?? -1),
      offloadsCount: Array.isArray(entry.offloads) ? entry.offloads.length : 0,
      offloads: Array.isArray(entry.offloads) ? entry.offloads.slice(-5) : [],
      lastCheckpointTs: entry.last_checkpoint_ts || null,
      lastFactTs: entry.last_fact_ts || null,
      lastThreadSyncTs: entry.last_thread_sync_ts || null,
      lastCadenceTools: Number(entry.last_cadence_tools || 0),
      lastSyncTools: Number(entry.last_sync_tools || 0),
    };
  } catch {
    return null;
  }
}

async function readTdaiMemorySnapshot(convId) {
  const out = {
    available: existsSync(TDAI_DB),
    counts: { checkpoint: 0, fact: 0, pulse: 0 },
    latestCheckpoint: null,
    recentFacts: [],
  };
  if (!out.available) return out;
  try {
    const [countsRows, ckSessionRows, ckGlobalRows, factRows] = await Promise.all([
      sqliteJson(TDAI_DB, 'SELECT kind, COUNT(*) AS cnt FROM session_events GROUP BY kind;').catch(() => []),
      convId
        ? sqliteJson(
            TDAI_DB,
            `SELECT msg_id, timestamp, workspace, session_id, content FROM session_events WHERE kind='checkpoint' AND session_id=${sqlQuote(convId)} ORDER BY timestamp DESC, id DESC LIMIT 1;`
          ).catch(() => [])
        : Promise.resolve([]),
      sqliteJson(
        TDAI_DB,
        "SELECT msg_id, timestamp, workspace, session_id, content FROM session_events WHERE kind='checkpoint' ORDER BY timestamp DESC, id DESC LIMIT 1;"
      ).catch(() => []),
      sqliteJson(
        TDAI_DB,
        "SELECT msg_id, timestamp, workspace, session_id, content FROM session_events WHERE kind='fact' ORDER BY timestamp DESC, id DESC LIMIT 3;"
      ).catch(() => []),
    ]);

    for (const r of countsRows) {
      if (r.kind) out.counts[r.kind] = Number(r.cnt || 0);
    }
    const ck = ckSessionRows[0] || ckGlobalRows[0] || null;
    if (ck) {
      const parsed = extractCheckpointSummary(ck.content);
      out.latestCheckpoint = {
        msgId: ck.msg_id || 'local',
        timestamp: ck.timestamp,
        ageMinutes: parseAgeMinutes(ck.timestamp),
        workspace: ck.workspace || '',
        sessionId: ck.session_id || '',
        sameSession: Boolean(convId && ck.session_id === convId),
        ...parsed,
      };
    }
    out.recentFacts = factRows.map((f) => {
      const lines = String(f.content || '')
        .split(/\r?\n/)
        .map((x) => x.trim())
        .filter(Boolean);
      const title = (lines[0] || '').replace(/^\[AGY-FACT\]\s*/i, '').slice(0, 100);
      const body =
        lines.find(
          (ln, i) => i > 0 && !/^(timestamp|workspace|branch|tags|session_id):/i.test(ln)
        ) || '';
      return {
        timestamp: f.timestamp,
        title: title || 'Verified Fact',
        snippet: body.slice(0, 140),
      };
    });
  } catch {
    // ignore
  }
  return out;
}

async function readThreadsSnapshot() {
  const db = existsSync(THREADS_DB) ? THREADS_DB : AETHER_RO_THREADS_DB;
  if (!existsSync(db)) return [];
  try {
    const rows = await sqliteJson(
      db,
      'SELECT slug, ts, title, substr(body, 1, 180) AS snippet FROM entries ORDER BY ts DESC, id DESC LIMIT 3;'
    );
    return rows.map((r) => ({
      slug: r.slug || '',
      ts: r.ts || '',
      ageMinutes: parseAgeMinutes(r.ts),
      title: String(r.title || '').slice(0, 110),
      snippet: String(r.snippet || '').replace(/\s+/g, ' ').trim().slice(0, 160),
    }));
  } catch {
    return [];
  }
}

async function readVerifyGate(convId) {
  const clean = {
    clean: true,
    codeFiles: [],
    uiFiles: [],
    codeRunOk: true,
    uiVisualOk: true,
    bounces: 0,
  };
  if (!convId || !existsSync(VERIFY_DB)) return clean;
  try {
    const rows = await sqliteJson(
      VERIFY_DB,
      `SELECT code_files, ui_files, last_code_edit_ts, last_live_run_ts, last_ui_edit_ts, last_visual_ts, bounce_count FROM conv_gate WHERE conv_id=${sqlQuote(convId)} LIMIT 1;`
    );
    const r = rows[0];
    if (!r) return clean;
    const cf = JSON.parse(r.code_files || '[]');
    const uf = JSON.parse(r.ui_files || '[]');
    const codeRunOk = Number(r.last_code_edit_ts || 0) > 0 ? Number(r.last_live_run_ts || 0) >= Number(r.last_code_edit_ts || 0) : true;
    const uiVisualOk = Number(r.last_ui_edit_ts || 0) > 0 ? Number(r.last_visual_ts || 0) >= Number(r.last_ui_edit_ts || 0) : true;
    return {
      clean: codeRunOk && uiVisualOk,
      codeFiles: cf.slice(-6).map((p) => basename(String(p))),
      uiFiles: uf.slice(-6).map((p) => basename(String(p))),
      codeRunOk,
      uiVisualOk,
      bounces: Number(r.bounce_count || 0),
    };
  } catch {
    return clean;
  }
}

export async function getContextSnapshot(preferredConvId = '') {
  const recent = listRecentConversations(8);
  let target = null;
  const cleanPref = String(preferredConvId || '').trim();
  if (cleanPref && SAFE_CONV_RE.test(cleanPref)) {
    const exactPath = join(BRAIN_DIR, cleanPref, '.system_generated', 'logs', 'transcript.jsonl');
    if (existsSync(exactPath)) {
      target = { conversationId: cleanPref, path: exactPath };
    }
  }
  if (!target && recent.length) {
    target = recent[0];
  }
  const convId = target?.conversationId || '';
  const telemetry = analyzeTranscript(target?.path || '', convId);
  const hookState = readHookState(convId);

  const [tdaiMem, threadsEntries, verifyGate] = await Promise.all([
    readTdaiMemorySnapshot(convId),
    readThreadsSnapshot(),
    readVerifyGate(convId),
  ]);

  const ckTs = tdaiMem.latestCheckpoint?.timestamp || hookState?.lastCheckpointTs || null;
  const ckAge = parseAgeMinutes(ckTs);
  const thTs = threadsEntries[0]?.ts || hookState?.lastThreadSyncTs || null;
  const thAge = parseAgeMinutes(thTs);

  const ages = [ckAge, thAge].filter((a) => a !== null);
  const freshest = ages.length ? Math.min(...ages) : null;
  let freshnessLevel = 'unknown';
  let freshnessLabel = 'no sync yet';
  if (freshest !== null) {
    if (freshest <= 30) {
      freshnessLevel = 'fresh';
      freshnessLabel = freshest < 2 ? 'just synced' : `${Math.round(freshest)}m ago`;
    } else if (freshest <= 90) {
      freshnessLevel = 'aging';
      freshnessLabel = `${Math.round(freshest)}m ago`;
    } else {
      freshnessLevel = 'stale';
      freshnessLabel = freshest >= 120 ? `${Math.round(freshest / 60)}h ago` : `${Math.round(freshest)}m ago`;
    }
  }

  return redactValue({
    ok: true,
    generatedAt: new Date().toISOString(),
    telemetry,
    freshness: {
      level: freshnessLevel,
      label: freshnessLabel,
      lastCheckpointTs: ckTs,
      lastCheckpointAgeMin: ckAge,
      lastThreadTs: thTs,
      lastThreadAgeMin: thAge,
    },
    tdaiMemory: tdaiMem,
    threadsEntries,
    hookState: hookState || {
      trackedCompactions: telemetry.compactions,
      preWarnCompaction: -1,
      offloadsCount: 0,
      offloads: [],
      lastCheckpointTs: null,
      lastFactTs: null,
      lastThreadSyncTs: null,
      lastCadenceTools: 0,
      lastSyncTools: 0,
    },
    verifyGate,
    recentConversations: recent.map((c) => ({
      conversationId: c.conversationId,
      mtime: c.mtime,
      sizeBytes: c.sizeBytes,
    })),
  });
}
