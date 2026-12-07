import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { redactValue } from './redact.mjs';

function findBrainDirs() {
  const dirs = [];
  const geminiRoot = join(homedir(), '.gemini');
  if (!existsSync(geminiRoot)) return dirs;
  for (const entry of readdirSync(geminiRoot, { withFileTypes: true })) {
    if (!entry.isDirectory()) continue;
    const b = join(geminiRoot, entry.name, 'brain');
    if (existsSync(b)) dirs.push(b);
  }
  return dirs;
}

function readJsonSafe(path) {
  try {
    return JSON.parse(readFileSync(path, 'utf8'));
  } catch {
    return null;
  }
}

function readJsonlSafe(path) {
  try {
    const text = readFileSync(path, 'utf8');
    const out = [];
    for (const line of text.split(/\r?\n/)) {
      const t = line.trim();
      if (!t) continue;
      try {
        out.push(JSON.parse(t));
      } catch {
        // skip malformed line
      }
    }
    return out;
  } catch {
    return [];
  }
}

function extractArtifactsFromPosts(posts) {
  const combined = posts.map((p) => String(p.text || '')).join('\n');
  const graphs = ['JESL', 'Aether_Knowledge', 'AetherMachine', 'AetherCircuit', 'ASS', 'Bend', 'GoalCards', 'MPSE', 'example_app_VISION_M1', 'opencode2-canon', 'jarvis-intelligence', 'canvas-app-au', 'example-project'];
  const deepLinks = [];
  const seen = new Set();

  const addLink = (kind, label, target) => {
    const k = `${kind}:${label}:${JSON.stringify(target)}`;
    if (seen.has(k)) return;
    seen.add(k);
    deepLinks.push({ kind, label, ...target });
  };

  for (const g of graphs) {
    if (combined.includes(g)) {
      addLink('au-graph', g, { graph: g });
    }
  }

  // Match backticked card/csa/thread identifiers
  const tickMatches = [...combined.matchAll(/`([a-z0-9][a-z0-9._-]{3,})`/gi)].map((m) => m[1]);
  for (const tok of tickMatches) {
    if (tok.startsWith('jesl-') || tok.startsWith('aether-')) {
      if (tok === 'jesl-microstructures' || tok === 'aether-agent-backend-v2' || tok === 'aether-machine' || tok === 'aether-agent-backend') {
        addLink('csa', tok, { csaId: tok });
      } else if (tok.startsWith('jesl-')) {
        addLink('au-card', tok, { graph: 'JESL', card: tok });
      }
    }
    if (tok === 'antigravity-journal' || tok === 'jarvis-agent-journal' || tok === 'common-sense') {
      addLink('thread', tok, { slug: tok });
    }
  }

  // Metrics extracted
  const metrics = [];
  for (const m of combined.matchAll(/(\d+\s+(?:md_files|cards|nodes|resolved edges|edges|CSAs|Knowledge Cards|KB cards))/gi)) {
    if (!metrics.includes(m[1])) metrics.push(m[1]);
  }
  for (const m of combined.matchAll(/(own_diagnostics\s*=\s*\d+|diag(?:nostics)?\s*[:=]\s*0)/gi)) {
    if (!metrics.includes(m[1])) metrics.push(m[1]);
  }

  // Paths touched
  const paths = [];
  for (const m of combined.matchAll(/((?:\/home\/operator|KNOWLEDGE_GRAPHS|Workspace|agent_plugin_boilerplates|THREADS|Antigravity)\/[A-Za-z0-9._\/-]+)/g)) {
    if (!paths.includes(m[1])) paths.push(m[1]);
  }

  // Verifier Q1..Q10 checks if any
  const qChecks = [];
  for (const line of combined.split(/\r?\n/)) {
    const qm = /^\s*(?:[-*]\s*)?\*{0,2}(Q\d{1,2})\b[^:\n]*[:—-]\s*(.+)$/i.exec(line);
    if (qm) {
      const upper = qm[2].toUpperCase();
      const passed = upper.includes('PASS') || upper.includes('OK') || upper.includes('VERIFIED') || upper.includes('0 ') || !upper.includes('FAIL');
      qChecks.push({ id: qm[1].toUpperCase(), text: qm[2].trim(), passed });
    }
  }

  return {
    deepLinks: deepLinks.slice(0, 18),
    metrics: metrics.slice(0, 10),
    paths: paths.slice(0, 16),
    qChecks: qChecks.slice(0, 16),
  };
}

function loadSwarmFromDir(convId, dir) {
  const plan = readJsonSafe(join(dir, 'plan.json'));
  const membersRaw = readJsonSafe(join(dir, 'members.json'));
  const board = readJsonlSafe(join(dir, 'board.jsonl'));
  if (!plan && !membersRaw && !board.length) return null;

  let mtime = 0;
  for (const f of ['board.jsonl', 'members.json', 'plan.json']) {
    const p = join(dir, f);
    if (existsSync(p)) {
      try {
        mtime = Math.max(mtime, statSync(p).mtimeMs);
      } catch {
        // ignore
      }
    }
  }

  const members = membersRaw?.members || {};
  const tasksMap = plan?.tasks || {};
  const threads = Array.isArray(plan?.threads) ? plan.threads : [];

  // Map every task/member into enriched worker task cards
  const taskEntries = new Map();
  for (const [taskId, desc] of Object.entries(tasksMap)) {
    taskEntries.set(taskId, {
      id: taskId,
      description: desc,
      member: members[taskId] || null,
    });
  }
  for (const [name, m] of Object.entries(members)) {
    if (name === 'coordinator') continue;
    if (!taskEntries.has(name)) {
      taskEntries.set(name, {
        id: name,
        description: m.role || name,
        member: m,
      });
    }
  }

  const buildTaskCard = (taskId) => {
    const info = taskEntries.get(taskId) || { id: taskId, description: taskId, member: members[taskId] || null };
    const m = info.member || {};
    const postsBy = board.filter((p) => p.agent === taskId);
    const mentionsTo = board.filter((p) => String(p.text || '').includes(`@${taskId}`));
    const allRelated = [...mentionsTo, ...postsBy].sort((a, b) => (a.seq || 0) - (b.seq || 0));
    const artifacts = extractArtifactsFromPosts(postsBy.length ? postsBy : allRelated);
    const lastPost = postsBy[postsBy.length - 1] || null;
    const isDone = Boolean(
      lastPost && /\[done\]|PASS|complete|verified/i.test(String(lastPost.text || ''))
    );
    const status = m.killed
      ? isDone
        ? 'done-killed'
        : 'killed'
      : String(m.phase || m.desired_state || (isDone ? 'DONE' : 'ACTIVE')).toLowerCase();

    return {
      id: taskId,
      title: info.description,
      role: m.role || 'worker',
      model: m.applied_model || m.desired_model || m.model || '',
      conversationId: m.conversation_id || '',
      status,
      isDone,
      postCount: postsBy.length,
      mentionCount: mentionsTo.length,
      lastPostTime: lastPost?.time || '',
      lastPostPreview: lastPost ? String(lastPost.text || '').slice(0, 260) : '',
      posts: allRelated.map((p) => ({
        seq: p.seq,
        agent: p.agent,
        time: p.time,
        kind: p.kind || 'post',
        text: String(p.text || ''),
      })),
      artifacts,
    };
  };

  // Group into Kanban columns matching plan.json threads (+ Unassigned if any)
  const usedIds = new Set();
  const columns = threads.map((th) => {
    const cards = (th.tasks || []).map((tid) => {
      usedIds.add(tid);
      return buildTaskCard(tid);
    });
    return {
      id: th.id,
      title: th.title,
      goal: th.goal,
      cards,
    };
  });

  const leftover = [...taskEntries.keys()].filter((id) => !usedIds.has(id));
  if (leftover.length) {
    columns.push({
      id: 't-other',
      title: 'Other Workers',
      goal: 'Additional swarm members outside plan threads',
      cards: leftover.map((id) => buildTaskCard(id)),
    });
  }

  return {
    conversationId: convId,
    title: membersRaw?.title || plan?.goal?.title || convId,
    goal: plan?.goal || null,
    mtime,
    totalPosts: board.length,
    totalMembers: Object.keys(members).length,
    columns,
    board: board.slice(-60).map((p) => ({
      seq: p.seq,
      agent: p.agent,
      time: p.time,
      kind: p.kind || 'post',
      text: String(p.text || ''),
    })),
  };
}

export function getActiveSwarms(preferredConvId = '') {
  const swarms = [];
  for (const brainDir of findBrainDirs()) {
    let convs = [];
    try {
      convs = readdirSync(brainDir, { withFileTypes: true }).filter((d) => d.isDirectory());
    } catch {
      continue;
    }
    for (const c of convs) {
      const sDir = join(brainDir, c.name, '.system_generated', 'swarm');
      if (!existsSync(sDir)) continue;
      const loaded = loadSwarmFromDir(c.name, sDir);
      if (loaded) swarms.push(loaded);
    }
  }

  swarms.sort((a, b) => {
    if (preferredConvId) {
      if (a.conversationId === preferredConvId && b.conversationId !== preferredConvId) return -1;
      if (b.conversationId === preferredConvId && a.conversationId !== preferredConvId) return 1;
    }
    return b.mtime - a.mtime;
  });

  return redactValue({
    ok: true,
    totalSwarms: swarms.length,
    active: swarms[0] || null,
    swarms: swarms.map((s) => ({
      conversationId: s.conversationId,
      title: s.title,
      goal: s.goal,
      totalPosts: s.totalPosts,
      totalMembers: s.totalMembers,
      mtime: s.mtime,
    })),
    allSwarms: swarms,
  });
}
