import { existsSync, readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { redactValue, sqlQuote, sqliteJson } from './redact.mjs';

const TDAI_DB =
  process.env.TDAI_KB_CATALOG_DB ||
  join(homedir(), '.gemini', 'config', 'state', 'tdai-kb-catalog.sqlite');

function _resolveTdaiUrl() {
  if (process.env.TDAI_MEMORY_URL) return process.env.TDAI_MEMORY_URL;
  try {
    const idp = join(homedir(), '.gemini', 'config', 'tdai-identity.json');
    if (existsSync(idp)) {
      const obj = JSON.parse(readFileSync(idp, 'utf-8'));
      if (obj?.core) return String(obj.core);
    }
  } catch {}
  try {
    const cfgp = join(homedir(), '.antigravity-agi', 'config.json');
    if (existsSync(cfgp)) {
      const cfg = JSON.parse(readFileSync(cfgp, 'utf-8'));
      if (cfg?.brain1?.port) return `http://127.0.0.1:${cfg.brain1.port}`;
    }
  } catch {}
  return 'http://127.0.0.1:8420';
}
const TDAI_URL = _resolveTdaiUrl();

function toFtsQuery(raw) {
  const tokens = String(raw || '')
    .trim()
    .split(/[^a-zA-Z0-9_-]+/)
    .filter((t) => t.length >= 2)
    .slice(0, 8);
  if (!tokens.length) return '';
  return tokens.map((t) => `"${t.replace(/"/g, '')}"*`).join(' AND ');
}

export async function listCSAs(query = '') {
  if (!existsSync(TDAI_DB)) {
    return { ok: false, error: `Catalog DB missing at ${TDAI_DB}`, csas: [] };
  }
  const q = String(query || '').trim();
  let rows = [];
  if (q) {
    const fts = toFtsQuery(q);
    if (fts) {
      try {
        rows = await sqliteJson(
          TDAI_DB,
          `SELECT c.* FROM csa_cards c JOIN csa_fts f ON c.csa_id = f.csa_id WHERE csa_fts MATCH ${sqlQuote(fts)} ORDER BY c.updated_at DESC LIMIT 100;`
        );
      } catch {
        rows = [];
      }
    }
    if (!rows.length) {
      const like = `%${q}%`;
      rows = await sqliteJson(
        TDAI_DB,
        `SELECT * FROM csa_cards WHERE csa_id LIKE ${sqlQuote(like)} OR name LIKE ${sqlQuote(like)} OR domain LIKE ${sqlQuote(like)} OR keywords LIKE ${sqlQuote(like)} OR au_canon_refs LIKE ${sqlQuote(like)} OR when_to_use LIKE ${sqlQuote(like)} ORDER BY updated_at DESC LIMIT 100;`
      );
    }
  } else {
    rows = await sqliteJson(TDAI_DB, 'SELECT * FROM csa_cards ORDER BY domain ASC, csa_id ASC;');
  }

  const csas = rows.map((r) => ({
    csa_id: r.csa_id,
    name: r.name,
    domain: r.domain,
    domainGroup: String(r.domain || 'general').split(/[\/,]/)[0].trim() || 'general',
    when_to_use: r.when_to_use,
    architecture_shape: r.architecture_shape,
    components_and_contracts: r.components_and_contracts,
    adaptation_checklist: r.adaptation_checklist,
    boilerplate_paths: String(r.boilerplate_paths || '')
      .split(/[,;\n]+/)
      .map((s) => s.trim())
      .filter(Boolean),
    au_canon_refs: String(r.au_canon_refs || '')
      .split(/[,;\n]+/)
      .map((s) => s.trim())
      .filter(Boolean),
    keywords: String(r.keywords || '')
      .split(/[,;\n]+/)
      .map((s) => s.trim())
      .filter(Boolean),
    updated_at: r.updated_at,
  }));

  return redactValue({ ok: true, total: csas.length, query: q, csas });
}

export async function listKBCards(query = '', project = '') {
  if (!existsSync(TDAI_DB)) {
    return { ok: false, error: `Catalog DB missing at ${TDAI_DB}`, cards: [] };
  }
  const q = String(query || '').trim();
  const proj = String(project || '').trim();
  let rows = [];

  if (q) {
    const fts = toFtsQuery(q);
    const projClause = proj ? ` AND k.project = ${sqlQuote(proj)}` : '';
    if (fts) {
      try {
        rows = await sqliteJson(
          TDAI_DB,
          `SELECT k.* FROM kb_cards k JOIN kb_fts f ON k.card_id = f.card_id WHERE kb_fts MATCH ${sqlQuote(fts)}${projClause} ORDER BY k.updated_at DESC LIMIT 200;`
        );
      } catch {
        rows = [];
      }
    }
    if (!rows.length) {
      const like = `%${q}%`;
      const pClause = proj ? ` AND project = ${sqlQuote(proj)}` : '';
      rows = await sqliteJson(
        TDAI_DB,
        `SELECT * FROM kb_cards WHERE (card_id LIKE ${sqlQuote(like)} OR project LIKE ${sqlQuote(like)} OR category LIKE ${sqlQuote(like)} OR title LIKE ${sqlQuote(like)} OR keywords LIKE ${sqlQuote(like)} OR summary LIKE ${sqlQuote(like)} OR details LIKE ${sqlQuote(like)})${pClause} ORDER BY updated_at DESC LIMIT 200;`
      );
    }
  } else {
    const pClause = proj ? ` WHERE project = ${sqlQuote(proj)}` : '';
    rows = await sqliteJson(
      TDAI_DB,
      `SELECT * FROM kb_cards${pClause} ORDER BY project ASC, category ASC, card_id ASC;`
    );
  }

  const cards = rows.map((r) => ({
    card_id: r.card_id,
    project: r.project,
    category: r.category,
    title: r.title,
    keywords: String(r.keywords || '')
      .split(/[,;\n]+/)
      .map((s) => s.trim())
      .filter(Boolean),
    summary: r.summary,
    details: r.details,
    paths: String(r.paths || '')
      .split(/[,;\n]+/)
      .map((s) => s.trim())
      .filter(Boolean),
    updated_at: r.updated_at,
  }));

  const projects = [...new Set(cards.map((c) => c.project))].sort();
  return redactValue({ ok: true, total: cards.length, projects, query: q, cards });
}

export async function getTdaiHealth() {
  let csaCount = 0;
  let kbCount = 0;
  if (existsSync(TDAI_DB)) {
    try {
      const [c, k] = await Promise.all([
        sqliteJson(TDAI_DB, 'SELECT COUNT(*) AS cnt FROM csa_cards;'),
        sqliteJson(TDAI_DB, 'SELECT COUNT(*) AS cnt FROM kb_cards;'),
      ]);
      csaCount = Number(c[0]?.cnt) || 0;
      kbCount = Number(k[0]?.cnt) || 0;
    } catch {
      // ignore
    }
  }

  let serverHealth = null;
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 800);
    const res = await fetch(`${TDAI_URL}/health`, { signal: ctrl.signal });
    clearTimeout(timer);
    if (res.ok) serverHealth = await res.json();
  } catch {
    serverHealth = null;
  }

  return redactValue({
    catalogAvailable: existsSync(TDAI_DB),
    dbPath: TDAI_DB,
    csaCount,
    kbCount,
    serverOnline: Boolean(serverHealth && serverHealth.status === 'ok'),
    serverHealth,
  });
}
