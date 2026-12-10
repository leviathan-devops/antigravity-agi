import { existsSync, mkdirSync, readFileSync, readdirSync, renameSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { basename, extname, join, relative } from 'node:path';
import { discoverGraphs } from './arsumbris_store.mjs';
import { redactValue } from './redact.mjs';

function _loadAgiCfg() {
  try {
    const p = join(homedir(), '.antigravity-agi', 'config.json');
    if (existsSync(p)) return JSON.parse(readFileSync(p, 'utf-8'));
  } catch {}
  return {};
}
const _AGI = _loadAgiCfg();
const _DATA_ROOT = process.env.AGY_DATA_ROOT || _AGI.data_root || join(homedir(), '.antigravity-agi', 'data');
const MAILBOX_ROOT =
  process.env.AU_MAILBOX_ROOT || join(_DATA_ROOT, 'au-mailbox');
const WORKSPACE_ROOT =
  process.env.AGY_WORKSPACE || _AGI.workspace_dir || join(homedir(), 'Workspace');
const DAILY_CAP = 5;

const SKIP_DIRS = new Set([
  '.git',
  'node_modules',
  '.omp',
  '.arsumbris',
  'Checkpoints',
  'dist',
  'build',
  '__pycache__',
]);

function todayUtc() {
  return new Date().toISOString().slice(0, 10);
}

function ensureDirs() {
  for (const sub of ['pending', 'approved', 'rejected']) {
    const d = join(MAILBOX_ROOT, sub);
    if (!existsSync(d)) mkdirSync(d, { recursive: true });
  }
}

function countTodayProposals() {
  const prefix = `${todayUtc()}_`;
  let count = 0;
  for (const sub of ['pending', 'approved', 'rejected']) {
    const d = join(MAILBOX_ROOT, sub);
    if (!existsSync(d)) continue;
    for (const f of readdirSync(d)) {
      if (f.endsWith('.md') && f.startsWith(prefix)) count += 1;
    }
  }
  return count;
}

function slugify(str) {
  return String(str || '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 80);
}

function parseFrontmatter(text) {
  const normalized = String(text || '').replace(/\r\n/g, '\n');
  if (!normalized.startsWith('---\n')) {
    return { fm: {}, body: normalized, hasFrontmatter: false };
  }
  const end = normalized.indexOf('\n---', 4);
  if (end === -1) return { fm: {}, body: normalized, hasFrontmatter: false };
  const fmRaw = normalized.slice(4, end);
  const body = normalized.slice(end + 4).replace(/^\n+/, '');
  const fm = {};
  for (const line of fmRaw.split('\n')) {
    if (!line || line.startsWith(' ') || line.startsWith('-')) continue;
    const idx = line.indexOf(':');
    if (idx === -1) continue;
    const k = line.slice(0, idx).trim();
    const v = line.slice(idx + 1).trim().replace(/^['"]|['"]$/g, '');
    fm[k] = v;
  }
  return { fm, body, hasFrontmatter: true };
}

function iterGraphMdFiles(root) {
  const out = [];
  const walk = (dir) => {
    let entries = [];
    try {
      entries = readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const ent of entries) {
      if (ent.name.startsWith('.') || SKIP_DIRS.has(ent.name)) continue;
      const full = join(dir, ent.name);
      if (ent.isDirectory()) walk(full);
      else if (ent.isFile() && ent.name.endsWith('.md')) out.push(full);
    }
  };
  walk(root);
  out.sort();
  return out;
}

function buildGraphIndex(graphName, graphCache) {
  const cleanName = String(graphName || '').trim();
  const cacheKey = cleanName.toLowerCase();
  if (graphCache.has(cacheKey)) return graphCache.get(cacheKey);

  const graphs = discoverGraphs();
  let matched = graphs.get(cleanName) || null;
  if (!matched && cleanName) {
    for (const g of graphs.values()) {
      if (g.name.toLowerCase() === cacheKey) {
        matched = g;
        break;
      }
    }
  }

  if (!matched) {
    const miss = {
      info: {
        exists: false,
        requestedName: cleanName,
        name: cleanName || 'unscoped',
        scope: 'missing',
        auRoot: '',
        existingCardCount: 0,
        hasCardsDir: false,
      },
      lookup: new Map(),
    };
    graphCache.set(cacheKey, miss);
    return miss;
  }

  const mdFiles = iterGraphMdFiles(matched.auRoot);
  const lookup = new Map();
  let cardCount = 0;

  for (const absPath of mdFiles) {
    const relPath = relative(matched.auRoot, absPath).replace(/\\/g, '/');
    const stem = basename(absPath, extname(absPath));
    if (relPath !== 'README.md' && relPath !== 'INDEX.md') cardCount += 1;
    let id = stem;
    try {
      const head = readFileSync(absPath, 'utf-8').slice(0, 1200);
      const { fm } = parseFrontmatter(head);
      if (fm.id) id = fm.id;
    } catch {
      // ignore
    }
    const rec = { relPath, absPath, stem, id };
    for (const k of [relPath, relPath.replace(/\.md$/, ''), stem, id]) {
      if (k && !lookup.has(k.toLowerCase())) {
        lookup.set(k.toLowerCase(), rec);
      }
    }
  }

  const entry = {
    info: {
      exists: true,
      requestedName: cleanName,
      name: matched.name,
      scope: matched.scope,
      auRoot: matched.auRoot,
      existingCardCount: cardCount,
      hasCardsDir: existsSync(join(matched.auRoot, 'cards')),
    },
    lookup,
  };
  graphCache.set(cacheKey, entry);
  return entry;
}

function extractMailboxSections(raw) {
  const lines = String(raw || '').split(/\r?\n/);
  const buckets = {
    pendulum: [],
    why: [],
    cards: [],
    decision: [],
  };

  let active = null;
  for (const line of lines) {
    const topMatch = /^##\s+(.+)$/.exec(line);
    if (topMatch) {
      const heading = topMatch[1].trim().toLowerCase();
      if (heading === 'operator decision' || heading.startsWith('operator decision')) {
        active = 'decision';
        continue;
      }
      if (active !== 'cards') {
        if (heading.startsWith('1.') || heading.includes('what was learned') || heading.includes('pendulum-swing')) {
          active = 'pendulum';
          continue;
        }
        if (heading.startsWith('2.') || heading.includes('why ars umbris')) {
          active = 'why';
          continue;
        }
        if (heading.startsWith('3.') || heading.includes('proposed verbatim card')) {
          active = 'cards';
          continue;
        }
      }
      // Any other `## ...` inside Section 3 belongs verbatim to the proposed cards!
    }
    if (active) buckets[active].push(line);
  }

  // Strip trailing horizontal rule separator right above `## Operator Decision`
  const cardLines = [...buckets.cards];
  while (cardLines.length && !cardLines[cardLines.length - 1].trim()) cardLines.pop();
  if (cardLines.length && cardLines[cardLines.length - 1].trim() === '---') {
    cardLines.pop();
    while (cardLines.length && !cardLines[cardLines.length - 1].trim()) cardLines.pop();
  }

  const decisionNote =
    lines.find((l) => /^-\s+\*\*Operator Decision\b/i.test(l.trim()))?.replace(/^-\s+/, '').trim() || '';

  return {
    pendulumReason: buckets.pendulum.join('\n').trim(),
    whyAuNotTdai: buckets.why.join('\n').trim(),
    proposedCardsMarkdown: cardLines.join('\n').trim(),
    decisionNote,
  };
}

function loadJsonBundle(cardsMarkdown) {
  const matches = [...String(cardsMarkdown || '').matchAll(/`([^`\n]+\.json)`/g)];
  for (const m of matches) {
    const rawRef = m[1].trim();
    const candidates = rawRef.startsWith('/')
      ? [rawRef]
      : [join(WORKSPACE_ROOT, rawRef), join(MAILBOX_ROOT, rawRef)];
    for (const p of candidates) {
      if (!existsSync(p)) continue;
      try {
        const parsed = JSON.parse(readFileSync(p, 'utf-8'));
        const arr = Array.isArray(parsed) ? parsed : Array.isArray(parsed?.proposals) ? parsed.proposals : [];
        if (!arr.length) continue;
        const bySlug = new Map();
        for (const item of arr) {
          if (item && typeof item === 'object' && item.slug) {
            bySlug.set(String(item.slug).trim().toLowerCase(), item);
          }
        }
        return { sourcePath: p, displayRef: rawRef, bySlug };
      } catch {
        // ignore unreadable JSON
      }
    }
  }
  return { sourcePath: '', displayRef: '', bySlug: new Map() };
}

function computeLineDiff(beforeText, afterText, maxOut = 260) {
  const a = String(beforeText || '').replace(/\r\n/g, '\n').split('\n');
  const b = String(afterText || '').replace(/\r\n/g, '\n').split('\n');

  // Guard huge files from quadratic LCS work
  if (a.length * b.length > 180000) {
    const out = [];
    const maxLen = Math.max(a.length, b.length);
    for (let i = 0; i < maxLen && out.length < maxOut; i += 1) {
      if (a[i] === b[i]) continue;
      if (i < a.length) out.push({ type: 'del', text: a[i], oldLine: i + 1 });
      if (i < b.length) out.push({ type: 'add', text: b[i], newLine: i + 1 });
    }
    return { lines: out, truncated: out.length >= maxOut, additions: out.filter((x) => x.type === 'add').length, deletions: out.filter((x) => x.type === 'del').length };
  }

  const m = a.length;
  const n = b.length;
  const dp = Array.from({ length: m + 1 }, () => new Uint16Array(n + 1));
  for (let i = m - 1; i >= 0; i -= 1) {
    for (let j = n - 1; j >= 0; j -= 1) {
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }

  const ops = [];
  let i = 0;
  let j = 0;
  while (i < m && j < n) {
    if (a[i] === b[j]) {
      ops.push({ type: 'ctx', text: a[i], oldLine: i + 1, newLine: j + 1 });
      i += 1;
      j += 1;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      ops.push({ type: 'del', text: a[i], oldLine: i + 1 });
      i += 1;
    } else {
      ops.push({ type: 'add', text: b[j], newLine: j + 1 });
      j += 1;
    }
  }
  while (i < m) {
    ops.push({ type: 'del', text: a[i], oldLine: i + 1 });
    i += 1;
  }
  while (j < n) {
    ops.push({ type: 'add', text: b[j], newLine: j + 1 });
    j += 1;
  }

  const additions = ops.filter((x) => x.type === 'add').length;
  const deletions = ops.filter((x) => x.type === 'del').length;

  // Keep changed lines plus 2 lines of context around each hunk
  const keep = new Uint8Array(ops.length);
  for (let k = 0; k < ops.length; k += 1) {
    if (ops[k].type !== 'ctx') {
      for (let c = Math.max(0, k - 2); c <= Math.min(ops.length - 1, k + 2); c += 1) keep[c] = 1;
    }
  }

  const compact = [];
  let skipping = false;
  for (let k = 0; k < ops.length && compact.length < maxOut; k += 1) {
    if (keep[k]) {
      skipping = false;
      compact.push(ops[k]);
    } else if (!skipping) {
      skipping = true;
      compact.push({ type: 'sep', text: '…' });
    }
  }

  return { lines: compact, truncated: compact.length >= maxOut, additions, deletions };
}

function normalizeTargetRelPath(slug, targetPlacement, graphInfo, isMultiCard) {
  const tp = String(targetPlacement || '').trim();
  if (!isMultiCard && /\.md\b/i.test(tp)) {
    const mdMatch = /([A-Za-z0-9_./-]+\.md)\b/.exec(tp);
    if (mdMatch) {
      let rel = mdMatch[1].replace(/^\/+/, '');
      const prefixRe = new RegExp(`^(?:KNOWLEDGE_GRAPHS/)?${graphInfo.name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}/`, 'i');
      rel = rel.replace(prefixRe, '');
      return rel;
    }
  }
  const cleanSlug = slugify(slug) || 'proposed-card';
  const useCardsDir = graphInfo.hasCardsDir || /\bcards\//i.test(tp) || isMultiCard;
  return useCardsDir ? `cards/${cleanSlug}.md` : `${cleanSlug}.md`;
}

function resolveLinksAgainstGraph(rawLinks, graphEntry) {
  const out = [];
  const seen = new Set();
  for (const rawItem of rawLinks) {
    const raw = String(rawItem || '').trim().replace(/^`|`$/g, '');
    if (!raw || seen.has(raw)) continue;
    seen.add(raw);

    if (raw.startsWith('threads://')) {
      const m = /^threads:\/\/antigravity\/([^/]+)/.exec(raw);
      out.push({
        raw,
        label: raw.replace(/^threads:\/\/antigravity\//, ''),
        kind: 'thread',
        threadSlug: m ? m[1] : '',
        exists: true,
      });
      continue;
    }

    const stripped = raw.replace(/^\[\[/, '').replace(/\]\]$/, '').trim();
    const lookupKeys = [
      stripped.toLowerCase(),
      stripped.replace(/\.md$/i, '').toLowerCase(),
      basename(stripped, '.md').toLowerCase(),
    ];
    let hit = null;
    for (const k of lookupKeys) {
      if (graphEntry.lookup.has(k)) {
        hit = graphEntry.lookup.get(k);
        break;
      }
    }
    out.push({
      raw,
      label: hit ? hit.relPath : stripped,
      kind: 'au-card',
      graph: graphEntry.info.name,
      cardKey: hit ? hit.relPath : stripped,
      exists: Boolean(hit),
    });
  }
  return out;
}

function parseProposedCards(cardsMarkdown, meta, proposalTitle, status, graphEntry, bundle) {
  const md = String(cardsMarkdown || '').trim();
  if (!md) return [];

  const cards = [];
  const cardHeadingRe = /^#{2,3}\s+Card\s+(\d+)\s*:\s*`?([^`\s(—–-]+(?:-[^`\s(—–-]+)*)`?(?:\s*\(([^)]+)\))?(?:\s*[—–-]\s*(.+))?$/gm;
  const matches = [...md.matchAll(cardHeadingRe)];

  if (matches.length > 0) {
    for (let idx = 0; idx < matches.length; idx += 1) {
      const m = matches[idx];
      const start = m.index;
      const end = idx + 1 < matches.length ? matches[idx + 1].index : md.length;
      let slice = md.slice(start, end).trim();
      // Trim trailing JSON footnote line on the last card
      slice = slice.replace(/\n+\*\(Full verbatim Markdown cards archived in[^*]+\*\s*$/i, '').trim();

      const cardNum = Number(m[1]) || idx + 1;
      const slug = String(m[2] || '').trim().replace(/^`|`$/g, '');
      const paren = String(m[3] || '');
      const parenParts = paren
        .split(',')
        .map((s) => s.trim().replace(/^`|`$/g, ''))
        .filter(Boolean);
      let cardType = parenParts.find((p) => !/^W\d$/i.test(p)) || 'card';
      let weightTier = parenParts.find((p) => /^W\d$/i.test(p)) || '';

      const titleMatch = /^\*\*Title:\*\*\s*(.+)$/m.exec(slice);
      const summaryMatch = /^\*\*Summary:\*\*\s*(.+)$/m.exec(slice);
      const firstBullet = /^-\s+(.+)$/m.exec(slice);

      const jsonEntry = bundle.bySlug.get(slug.toLowerCase()) || null;
      const fullMarkdown = String(jsonEntry?.body_markdown || slice).trim();
      const { fm } = parseFrontmatter(fullMarkdown);
      if (!weightTier && fm.weight_tier) weightTier = fm.weight_tier;
      if (jsonEntry?.card_type) cardType = jsonEntry.card_type;
      else if (fm.type) cardType = fm.type;

      const title =
        jsonEntry?.title ||
        (titleMatch ? titleMatch[1].trim() : '') ||
        (m[4] ? m[4].trim() : '') ||
        fm.title ||
        fm.name ||
        slug;
      const summary =
        jsonEntry?.summary ||
        (summaryMatch ? summaryMatch[1].trim() : '') ||
        fm.tldr ||
        (firstBullet ? firstBullet[1].replace(/\*\*/g, '').trim() : '');

      const cardLinksRaw = Array.isArray(jsonEntry?.links_to_existing_cards)
        ? jsonEntry.links_to_existing_cards
        : [...fullMarkdown.matchAll(/\[\[([^\]|#]+)/g)].map((x) => x[1].trim());

      cards.push({
        index: idx,
        cardNumber: cardNum,
        slug,
        title,
        cardType,
        weightTier: weightTier || 'W4',
        summary,
        proposalExcerpt: slice,
        fullMarkdown,
        hydratedFromJson: Boolean(jsonEntry?.body_markdown),
        sourceJsonRef: jsonEntry?.body_markdown ? bundle.displayRef : '',
        sourceEvidence: String(jsonEntry?.source_evidence || '').trim(),
        whyAu: String(jsonEntry?.why_ars_umbris_not_semantica || '').trim(),
        cardLinks: resolveLinksAgainstGraph(cardLinksRaw, graphEntry),
      });
    }
  } else {
    const { fm, body, hasFrontmatter } = parseFrontmatter(md);
    const h1 = body.split('\n').find((l) => l.startsWith('# '))?.replace(/^#\s+/, '').trim() || '';
    const title = fm.name || fm.title || h1 || proposalTitle;
    const tp = meta['target placement'] || '';
    const mdFileInTp = /([A-Za-z0-9_-]+)\.md\b/.exec(tp);
    const slug = mdFileInTp ? mdFileInTp[1] : fm.id ? slugify(fm.id) : slugify(h1 || proposalTitle);
    const summary =
      fm.tldr ||
      fm.statement ||
      body
        .split('\n')
        .find((l) => l.trim() && !l.startsWith('#') && !l.startsWith('---'))
        ?.replace(/^[-*\d.]+\s*/, '')
        .replace(/\*\*/g, '')
        .trim() ||
      '';
    const cardLinksRaw = [...md.matchAll(/\[\[([^\]|#]+)/g)].map((x) => x[1].trim());

    cards.push({
      index: 0,
      cardNumber: 1,
      slug,
      id: fm.id || slug,
      title,
      cardType: fm.type || (hasFrontmatter ? 'card' : 'law'),
      weightTier: fm.weight_tier || 'W5',
      summary: summary.slice(0, 320),
      proposalExcerpt: md,
      fullMarkdown: md,
      hydratedFromJson: false,
      sourceJsonRef: '',
      sourceEvidence: fm.anchor || '',
      whyAu: '',
      cardLinks: resolveLinksAgainstGraph(cardLinksRaw, graphEntry),
    });
  }

  const isMulti = cards.length > 1;
  return cards.map((card) => {
    const targetRelPath = normalizeTargetRelPath(
      card.slug,
      meta['target placement'] || '',
      graphEntry.info,
      isMulti
    );
    const targetAbsPath = graphEntry.info.exists ? join(graphEntry.info.auRoot, targetRelPath) : '';

    // Check if target already exists on disk (by relPath, stem, or frontmatter id)
    let existingRec = null;
    if (graphEntry.info.exists) {
      for (const k of [
        targetRelPath.toLowerCase(),
        targetRelPath.replace(/\.md$/i, '').toLowerCase(),
        card.slug.toLowerCase(),
        (card.id || '').toLowerCase(),
      ]) {
        if (k && graphEntry.lookup.has(k)) {
          existingRec = graphEntry.lookup.get(k);
          break;
        }
      }
    }

    let changeType = 'NEW';
    let existingRelPath = '';
    let existingMarkdown = '';
    let diff = null;

    if (!graphEntry.info.exists) {
      changeType = 'INVALID_GRAPH';
    } else if (existingRec && existsSync(existingRec.absPath)) {
      existingRelPath = existingRec.relPath;
      existingMarkdown = readFileSync(existingRec.absPath, 'utf-8');
      if (existingMarkdown.trim() === card.fullMarkdown.trim()) {
        changeType = 'APPLIED';
      } else if (existingRec.relPath.toLowerCase() !== targetRelPath.toLowerCase()) {
        changeType = 'ID_CONFLICT';
        diff = computeLineDiff(existingMarkdown, card.fullMarkdown);
      } else {
        changeType = 'MODIFY';
        diff = computeLineDiff(existingMarkdown, card.fullMarkdown);
      }
    } else {
      changeType = 'NEW';
    }

    const lineCount = card.fullMarkdown ? card.fullMarkdown.split('\n').length : 0;
    return {
      ...card,
      targetRelPath,
      targetAbsPath,
      existingRelPath,
      changeType,
      pendingGraphApply: status === 'approved' && (changeType === 'NEW' || changeType === 'MODIFY'),
      lineCount,
      existingMarkdown,
      diff,
    };
  });
}

function parseProposal(filePath, status, graphCache) {
  const raw = readFileSync(filePath, 'utf-8');
  const lines = raw.split(/\r?\n/);
  const h1 = lines.find((l) => l.startsWith('# '))?.replace(/^#\s+/, '').trim() || basename(filePath, '.md');

  const meta = {};
  for (const l of lines.slice(0, 22)) {
    const m = /^-\s+\*\*([^:*]+):\*\*\s*(.+)$/.exec(l.trim());
    if (m) {
      meta[m[1].trim().toLowerCase()] = m[2].trim().replace(/^`|`$/g, '');
    }
  }

  const graphName = meta['target ars umbris graph'] || '';
  const graphEntry = buildGraphIndex(graphName, graphCache);
  const { pendulumReason, whyAuNotTdai, proposedCardsMarkdown, decisionNote } = extractMailboxSections(raw);
  const bundle = loadJsonBundle(proposedCardsMarkdown);
  const cards = parseProposedCards(proposedCardsMarkdown, meta, h1, status, graphEntry, bundle);

  const rawCrossLinks = String(meta['declared cross-graph bridges'] || '')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
  const crossLinkItems = resolveLinksAgainstGraph(rawCrossLinks, graphEntry);

  const changeSummary = {
    total: cards.length,
    newCount: cards.filter((c) => c.changeType === 'NEW').length,
    modifyCount: cards.filter((c) => c.changeType === 'MODIFY').length,
    conflictCount: cards.filter((c) => c.changeType === 'ID_CONFLICT').length,
    appliedCount: cards.filter((c) => c.changeType === 'APPLIED').length,
    invalidGraphCount: cards.filter((c) => c.changeType === 'INVALID_GRAPH').length,
    pendingApplyCount: cards.filter((c) => c.pendingGraphApply).length,
    hydratedCount: cards.filter((c) => c.hydratedFromJson).length,
  };

  return {
    file: basename(filePath),
    status,
    path: filePath,
    title: h1,
    graph: graphName,
    graphInfo: graphEntry.info,
    targetPlacement: meta['target placement'] || '',
    crossLinks: meta['declared cross-graph bridges'] || '',
    crossLinkItems,
    submittedUtc: meta['submitted (utc)'] || '',
    quotaSlot: meta['daily quota slot'] || '',
    decisionNote,
    pendulumReason,
    whyAuNotTdai,
    proposedCardsMarkdown,
    sourceBundleRef: bundle.displayRef,
    cards,
    changeSummary,
    rawMarkdown: raw,
  };
}

export function rebuildMailboxIndex() {
  ensureDirs();
  const today = todayUtc();
  const used = countTodayProposals();
  const lines = [
    '# Ars Umbris Pendulum-Swing Proposal Mailbox',
    '',
    `**Daily Ecosystem Cap:** ${DAILY_CAP} proposals/day (operator-gated; agents NEVER mutate Ars Umbris graphs directly).`,
    `**Used Today (${today} UTC):** ${used}/${DAILY_CAP}`,
    '',
  ];
  for (const sub of ['pending', 'approved', 'rejected']) {
    const d = join(MAILBOX_ROOT, sub);
    const files = readdirSync(d)
      .filter((f) => f.endsWith('.md'))
      .sort()
      .reverse();
    const label = sub.charAt(0).toUpperCase() + sub.slice(1);
    lines.push(`## ${label} (${files.length})`);
    if (!files.length) {
      lines.push('- _(none)_');
    } else {
      for (const f of files.slice(0, 30)) {
        const raw = readFileSync(join(d, f), 'utf-8');
        const h1 =
          raw
            .split(/\r?\n/)
            .find((l) => l.startsWith('# '))
            ?.replace(/^#\s+/, '')
            .trim() || f.replace(/\.md$/, '');
        lines.push(`- \`${f}\` — ${h1}`);
      }
    }
    lines.push('');
  }
  writeFileSync(join(MAILBOX_ROOT, 'INDEX.md'), lines.join('\n'), 'utf-8');
}

export function getMailboxState() {
  ensureDirs();
  const graphCache = new Map();
  const proposals = { pending: [], approved: [], rejected: [] };
  for (const sub of ['pending', 'approved', 'rejected']) {
    const d = join(MAILBOX_ROOT, sub);
    if (!existsSync(d)) continue;
    const files = readdirSync(d)
      .filter((f) => f.endsWith('.md'))
      .sort()
      .reverse();
    for (const f of files.slice(0, 50)) {
      proposals[sub].push(parseProposal(join(d, f), sub, graphCache));
    }
  }
  const usedToday = countTodayProposals();
  const cardCounts = {
    pending: proposals.pending.reduce((acc, p) => acc + (p.cards?.length || 0), 0),
    approved: proposals.approved.reduce((acc, p) => acc + (p.cards?.length || 0), 0),
    rejected: proposals.rejected.reduce((acc, p) => acc + (p.cards?.length || 0), 0),
  };
  return redactValue({
    ok: true,
    mailboxRoot: MAILBOX_ROOT,
    todayUtc: todayUtc(),
    dailyCap: DAILY_CAP,
    usedToday,
    remainingToday: Math.max(0, DAILY_CAP - usedToday),
    counts: {
      pending: proposals.pending.length,
      approved: proposals.approved.length,
      rejected: proposals.rejected.length,
    },
    cardCounts,
    proposals,
  });
}

export function decideMailboxProposal(file, decision) {
  ensureDirs();
  const cleanFile = basename(String(file || '').trim());
  const action = String(decision || '').trim().toLowerCase();
  if (!cleanFile || !cleanFile.endsWith('.md') || cleanFile !== String(file || '').trim()) {
    return { ok: false, error: 'Invalid proposal filename' };
  }
  if (action !== 'approve' && action !== 'reject') {
    return { ok: false, error: 'Decision must be approve or reject' };
  }

  const srcPath = join(MAILBOX_ROOT, 'pending', cleanFile);
  if (!existsSync(srcPath)) {
    return { ok: false, error: `Pending proposal '${cleanFile}' not found` };
  }

  const targetDir = action === 'approve' ? 'approved' : 'rejected';
  const dstPath = join(MAILBOX_ROOT, targetDir, cleanFile);
  const stamp = new Date().toISOString().replace('T', ' ').slice(0, 19);
  const statusLabel = action === 'approve' ? 'APPROVED BY OPERATOR' : 'REJECTED BY OPERATOR';

  let content = readFileSync(srcPath, 'utf-8');
  content = content.replace(/^-\s+\*\*Status:\*\*.*$/m, `- **Status:** ${statusLabel}`);
  content = `${content.trimEnd()}\n\n- **Operator Decision (Jarvis Cortex, UTC ${stamp}):** ${statusLabel}\n`;
  writeFileSync(srcPath, content, 'utf-8');
  renameSync(srcPath, dstPath);
  rebuildMailboxIndex();

  return redactValue({
    ok: true,
    file: cleanFile,
    decision: targetDir,
    movedTo: dstPath,
    state: getMailboxState(),
  });
}
