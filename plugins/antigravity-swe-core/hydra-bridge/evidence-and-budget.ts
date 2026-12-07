/**
 * EpochSeal v6.0 — Selective Hydra v4.0 EvidenceEngine, BudgetEngine, and Pared NodeTree Lineage.
 * Ported from hydra-v4.0/src/{engines/evidence-engine.ts,engines/budget-engine.ts,tree/NodeTree.ts}.
 */
import { Database } from "bun:sqlite"
import * as fs from "fs"
import * as path from "path"

export interface TripletInput {
  pattern: string
  state: string
  evidence: unknown
  actorId: string
}

export interface StoredTriplet {
  id: number
  pattern: string
  state: string
  evidence: string
  actorId: string
  observedAt: string
}

export interface AuditSummary {
  total: number
  byPattern: Record<string, number>
  byState: Record<string, number>
  critical: number
}

export class EvidenceEngine {
  private readonly dir: string
  private readonly db: Database

  constructor(dataDir: string, dbPath?: string) {
    this.dir = path.join(dataDir, "hydra", "evidence")
    fs.mkdirSync(this.dir, { recursive: true })
    const targetDb = dbPath ?? path.join(dataDir, "hydra", "hydra_runtime.sqlite")
    fs.mkdirSync(path.dirname(targetDb), { recursive: true })
    this.db = new Database(targetDb, { create: true })
    this.db.exec("PRAGMA journal_mode=WAL; PRAGMA busy_timeout=8000;")
    this.db.exec(`
      CREATE TABLE IF NOT EXISTS evidence_triplets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pattern TEXT NOT NULL,
        state TEXT NOT NULL,
        evidence TEXT NOT NULL,
        actor_id TEXT NOT NULL,
        observed_at TEXT NOT NULL
      );
      CREATE INDEX IF NOT EXISTS idx_et_pattern ON evidence_triplets(pattern);
      CREATE INDEX IF NOT EXISTS idx_et_actor ON evidence_triplets(actor_id);
    `)
  }

  get evidenceDir(): string {
    return this.dir
  }

  get database(): Database {
    return this.db
  }

  close(): void {
    this.db.close()
  }

  write(kind: string, triplet: TripletInput): { filename: string; observedAt: string } {
    const ts = Date.now()
    const observedAt = new Date(ts).toISOString()
    const filename = `${kind}_${ts}_${Math.random().toString(36).slice(2, 8)}.json`
    const payload = {
      ...triplet,
      observedAt,
      engineVersion: "EPOCHSEAL-HYDRA-v6.0",
    }
    fs.writeFileSync(path.join(this.dir, filename), JSON.stringify(payload, null, 2), "utf-8")
    this.db
      .prepare(
        `INSERT INTO evidence_triplets(pattern, state, evidence, actor_id, observed_at)
         VALUES (?, ?, ?, ?, ?)`,
      )
      .run(triplet.pattern, triplet.state, JSON.stringify(triplet.evidence), triplet.actorId, observedAt)
    return { filename, observedAt }
  }

  queryTriplets(opts?: { pattern?: string; actorId?: string; limit?: number }): StoredTriplet[] {
    const conds: string[] = []
    const params: Array<string | number> = []
    if (opts?.pattern) {
      conds.push("pattern = ?")
      params.push(opts.pattern)
    }
    if (opts?.actorId) {
      conds.push("actor_id = ?")
      params.push(opts.actorId)
    }
    const where = conds.length ? `WHERE ${conds.join(" AND ")}` : ""
    const rows = this.db
      .prepare(
        `SELECT id, pattern, state, evidence, actor_id AS actorId, observed_at AS observedAt
         FROM evidence_triplets ${where} ORDER BY id DESC LIMIT ?`,
      )
      .all(...params, opts?.limit ?? 100) as StoredTriplet[]
    return rows
  }

  auditSummary(actorId?: string): AuditSummary {
    const rows = this.queryTriplets({ actorId, limit: 10_000 })
    const byPattern: Record<string, number> = {}
    const byState: Record<string, number> = {}
    for (const t of rows) {
      byPattern[t.pattern] = (byPattern[t.pattern] ?? 0) + 1
      byState[t.state] = (byState[t.state] ?? 0) + 1
    }
    return {
      total: rows.length,
      byPattern,
      byState,
      critical: rows.filter((t) => t.state === "blocked" || t.state === "escalating" || t.state === "exhausted").length,
    }
  }
}

export interface ActorBudgetRecord {
  agentId: string
  maxCost: number
  spent: number
  reserveThreshold: number
}

export class BudgetEngine {
  private readonly budgets = new Map<string, ActorBudgetRecord>()

  constructor(private readonly evidence: EvidenceEngine) {}

  setBudget(agentId: string, maxCost: number, reserveRatio = 0.8): void {
    this.budgets.set(agentId, {
      agentId,
      maxCost: Math.max(0, maxCost),
      spent: 0,
      reserveThreshold: Math.max(0, maxCost * reserveRatio),
    })
  }

  recordSpend(agentId: string, cost: number): { totalSpent: number; inReserve: boolean; exhausted: boolean } {
    const rec = this.budgets.get(agentId)
    if (!rec) {
      return { totalSpent: 0, inReserve: false, exhausted: false }
    }
    rec.spent = Number((rec.spent + Math.max(0, cost)).toFixed(6))
    const exhausted = rec.spent >= rec.maxCost
    const inReserve = !exhausted && rec.spent >= rec.reserveThreshold
    this.evidence.write("BUDGET_VERDICT", {
      pattern: exhausted ? "BUDGET_EXHAUSTED" : "BUDGET_SPEND",
      state: exhausted ? "exhausted" : "spending",
      evidence: { agentId, cost, totalSpent: rec.spent, maxCost: rec.maxCost },
      actorId: agentId,
    })
    return { totalSpent: rec.spent, inReserve, exhausted }
  }

  canProceed(agentId: string): boolean {
    const rec = this.budgets.get(agentId)
    return !rec || rec.spent < rec.maxCost
  }

  allocateBudget(
    parentId: string,
    childId: string,
    amount: number,
  ): { allocated: boolean; parentRemaining: number; childBudget: number; reason?: string } {
    const parent = this.budgets.get(parentId)
    if (!parent) {
      this.evidence.write("BUDGET_VERDICT", {
        pattern: "BUDGET_DENIED",
        state: "denied",
        evidence: { parentId, childId, amount, reason: "parent_has_no_budget" },
        actorId: parentId,
      })
      return { allocated: false, parentRemaining: 0, childBudget: 0, reason: "parent_has_no_budget" }
    }
    const remaining = parent.maxCost - parent.spent
    if (amount <= 0 || amount > remaining) {
      this.evidence.write("BUDGET_VERDICT", {
        pattern: "BUDGET_DENIED",
        state: "denied",
        evidence: { parentId, childId, amount, remaining, reason: "insufficient_budget" },
        actorId: parentId,
      })
      return { allocated: false, parentRemaining: remaining, childBudget: 0, reason: "insufficient_budget" }
    }
    parent.maxCost = Number((parent.maxCost - amount).toFixed(6))
    const existingChild = this.budgets.get(childId)
    const childMax = Number(((existingChild?.maxCost ?? 0) + amount).toFixed(6))
    this.setBudget(childId, childMax)
    this.evidence.write("BUDGET_VERDICT", {
      pattern: "BUDGET_ALLOCATED",
      state: "allocated",
      evidence: { parentId, childId, amount, parentRemaining: parent.maxCost - parent.spent, childBudget: childMax },
      actorId: parentId,
    })
    return { allocated: true, parentRemaining: parent.maxCost - parent.spent, childBudget: childMax }
  }
}

export interface LineageNode {
  sessionId: string
  parentId: string | null
  domainSlug: string
  role: string
  createdAtMs: number
  children: string[]
}

/** Pared NodeTree: pure session lineage & descendant queries (zero presence/radio bloat). */
export class SessionNodeTree {
  private readonly nodes = new Map<string, LineageNode>()

  addNode(input: { sessionId: string; parentId?: string | null; domainSlug: string; role: string }): LineageNode {
    const existing = this.nodes.get(input.sessionId)
    if (existing) return existing
    const node: LineageNode = {
      sessionId: input.sessionId,
      parentId: input.parentId ?? null,
      domainSlug: input.domainSlug,
      role: input.role,
      createdAtMs: Date.now(),
      children: [],
    }
    this.nodes.set(input.sessionId, node)
    if (node.parentId) {
      const parent = this.nodes.get(node.parentId)
      if (parent && !parent.children.includes(node.sessionId)) {
        parent.children.push(node.sessionId)
      }
    }
    return node
  }

  getLineage(sessionId: string): LineageNode[] {
    const chain: LineageNode[] = []
    let cur = this.nodes.get(sessionId)
    const visited = new Set<string>()
    while (cur && !visited.has(cur.sessionId)) {
      visited.add(cur.sessionId)
      chain.unshift(cur)
      cur = cur.parentId ? this.nodes.get(cur.parentId) : undefined
    }
    return chain
  }

  getDescendants(sessionId: string): LineageNode[] {
    const out: LineageNode[] = []
    const root = this.nodes.get(sessionId)
    if (!root) return out
    const queue = [...root.children]
    const seen = new Set<string>([sessionId])
    while (queue.length > 0) {
      const id = queue.shift()!
      if (seen.has(id)) continue
      seen.add(id)
      const n = this.nodes.get(id)
      if (!n) continue
      out.push(n)
      queue.push(...n.children)
    }
    return out
  }
}
