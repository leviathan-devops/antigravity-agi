// registry-cli.ts - WHO OWNS WHICH INSTANCE. The only place instance ownership lives.
//
//   bun registry-cli.ts <root> claim   <session> <kind> [id]    allocate (or re-claim) an instance id for a session
//   bun registry-cli.ts <root> check   <session> <id>           ok if this session owns <id>; else a named refusal
//   bun registry-cli.ts <root> sole    <session> [kind]         the session's only instance (NO_INSTANCE / AMBIGUOUS_INSTANCE otherwise)
//   bun registry-cli.ts <root> list    <session>                the session's own instances
//   bun registry-cli.ts <root> owner   <id>                     the owning session of <id>, or null
//   bun registry-cli.ts <root> release <session> <id>           drop the session's claim on <id>
//   bun registry-cli.ts <root> all                              every claim (operator/doctor view)
//
// THE BOILERPLATE, APPLIED (agent_plugin_boilerplates/workspace-scoped-state-boilerplate, the 7 verbatim files in ../scoped/):
//   * scoped-store  getStoreDb: ONE shared master DB ($root/registry.db), WAL + busy_timeout, the cached singleton;
//                   ROW-KEYED writes - each instance id is a row, no whole-file rewrite exists ("the dual-write IS the race").
//   * withImmediateTx the allocation is the multi-row read-modify-write the README names: BEGIN IMMEDIATE, rollback+retry on busy.
//   * scope-guard   the DB path must be absolute and not a shared global directory.
//   * scope-binding the LOUD cross-ecosystem refusal: an instance of one kind is refused by the other tool, naming the owner.
//
// SESSION SCOPE keys on the host's session id (ctx.sessionManager.getSessionId()), passed in by the extension/MCP launcher.
// Ids come from a RANGE per kind, never from the caller's imagination: two agents asking for "an instance" can never get the same one.
// Exit: 0 ok (one JSON object) | 1 REFUSED token | 3 SCOPE_VIOLATION
import * as fs from "node:fs";
import * as path from "node:path";
import type { Database } from "bun:sqlite";
import { getStoreDb, withImmediateTx } from "../scoped/scoped-store.js";
import { assertNotSharedGlobal, ScopeGuardError } from "../scoped/scope-guard.js";

class Refusal extends Error {
  constructor(public token: string, public detail: string, public code = 1) { super(`${token}: ${detail}`); }
}
const fail = (token: string, detail: string, code = 1): never => { throw new Refusal(token, detail, code); };

const SESSION_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{3,79}$/;
const KINDS = ["computer", "canvas-app"] as const;
type Kind = (typeof KINDS)[number];
const short = (s: string): string => s.slice(0, 8);

// an id range per kind, from the environment (so a host with more room can widen it) - defaults keep CanvasApp in 0..9
// (its port block is derived from the id and only 10 blocks exist) and standalone computers in 10..99
function range(kind: Kind): [number, number] {
  const raw = process.env[`CU_ID_RANGE_${kind.toUpperCase()}`] ?? (kind === "canvas-app" ? "0-9" : "10-99");
  const m = /^(\d{1,2})-(\d{1,2})$/.exec(raw);
  if (!m || Number(m[1]) > Number(m[2]) || Number(m[2]) > 99) fail("BAD_CONFIG", `CU_ID_RANGE_${kind.toUpperCase()} must be LO-HI within 0-99, got '${raw}'`);
  return [Number(m![1]), Number(m![2])];
}
function quota(): number {
  const raw = process.env.CU_MAX_PER_SESSION ?? "9";
  if (!/^\d{1,2}$/.test(raw) || Number(raw) < 1) fail("BAD_CONFIG", `CU_MAX_PER_SESSION must be 1..99, got '${raw}'`);
  return Number(raw);
}
// a claim whose `up` never produced a runtime record (a crashed or refused start) is released after this long, so it cannot
// hold an id forever; a claim with a record is never swept here (bash tears it down and releases it)
const STALE_CLAIM_MS = Number(process.env.CU_STALE_CLAIM_MS ?? 90_000);

function checkSession(s: unknown): string {
  if (typeof s !== "string" || !SESSION_RE.test(s)) fail("BAD_SESSION", `a session id is 4..80 characters of [A-Za-z0-9._-], got '${String(s).slice(0, 40)}'`);
  return s as string;
}
function checkKind(k: unknown): Kind {
  if (!KINDS.includes(k as Kind)) fail("BAD_ARGS", `kind must be one of ${KINDS.join("|")}, got '${String(k)}'`);
  return k as Kind;
}
function checkId(v: unknown): number {
  if (typeof v !== "string" || !/^(0|[1-9][0-9]?)$/.test(v)) fail("BAD_ID", `instance id must be a canonical decimal 0..99, got '${String(v)}'`);
  return Number(v);
}

interface Row { id: number; session: string; kind: string; claimed_at: number; data: string }

const [rootArg, verb, ...rest] = process.argv.slice(2);
if (!rootArg || !verb) fail("BAD_ARGS", "usage: registry-cli.ts <root> claim|check|sole|list|owner|release|all ...", 1);
const root = assertNotSharedGlobal(rootArg, "registry root");
const dbPath = path.join(root, "registry.db");
const SCHEMA = [
  `CREATE TABLE IF NOT EXISTS instances (
     id INTEGER PRIMARY KEY,
     data TEXT NOT NULL DEFAULT '{}',
     session TEXT NOT NULL,
     kind TEXT NOT NULL,
     claimed_at INTEGER NOT NULL
   )`,
  `CREATE INDEX IF NOT EXISTS instances_session ON instances(session)`,
];
const hasRecord = (id: number): boolean => fs.existsSync(path.join(root, `i${id}`, "state.env"));

function owned(db: Database, session: string): Row[] {
  return db.query("SELECT id, session, kind, claimed_at, data FROM instances WHERE session = ? ORDER BY id").all(session) as Row[];
}
function foreign(row: Row, me: string): never {
  return fail("SESSION_FOREIGN",
    `instance ${row.id} (${row.kind}) belongs to another session (${short(row.session)}...); this session is ${short(me)}... - ` +
    `instances are per session: run \`shell up\` / \`canvas-app up\` to get your own, never address another session's id`);
}

async function main(): Promise<void> {
  getStoreDb({ dbPath, schema: SCHEMA, id: "registry" });
  switch (verb) {
    case "claim": {
      const session = checkSession(rest[0]); const kind = checkKind(rest[1]);
      const want = rest[2] === undefined || rest[2] === "" ? null : checkId(rest[2]);
      const [lo, hi] = range(kind); const cap = quota();
      const out = await withImmediateTx((db) => {
        // sweep claims that never became a running instance (a refused or crashed start), by age and by the missing runtime record
        const now = Date.now();
        for (const r of db.query("SELECT id, claimed_at FROM instances").all() as Row[]) {
          if (!hasRecord(r.id) && now - r.claimed_at > STALE_CLAIM_MS) db.run("DELETE FROM instances WHERE id = ?", [r.id]);
        }
        const mine = owned(db, session);
        if (want !== null) {
          const row = db.query("SELECT id, session, kind, claimed_at, data FROM instances WHERE id = ?").get(want) as Row | null;
          if (row) {
            if (row.session !== session) foreign(row, session);
            return { id: want, kind: row.kind, reused: true };
          }
          if (mine.length >= cap) fail("SESSION_QUOTA", `session ${short(session)}... already owns ${mine.length} instance(s) (CU_MAX_PER_SESSION=${cap}) - shell down one first`);
          db.run("INSERT INTO instances (id, data, session, kind, claimed_at) VALUES (?, '{}', ?, ?, ?)", [want, session, kind, now]);
          return { id: want, kind, reused: false };
        }
        // no id asked for: the session's own instance of this kind is reused (an agent that says "give me my computer" twice gets the SAME one)
        const again = mine.filter((r) => r.kind === kind);
        if (again.length === 1) return { id: again[0].id, kind, reused: true };
        if (again.length > 1) fail("AMBIGUOUS_INSTANCE", `this session owns ${again.length} ${kind} instances (${again.map((r) => r.id).join(", ")}) - pass --id to choose one`);
        if (mine.length >= cap) fail("SESSION_QUOTA", `session ${short(session)}... already owns ${mine.length} instance(s) (CU_MAX_PER_SESSION=${cap}) - shell down one first`);
        const taken = new Set((db.query("SELECT id FROM instances").all() as Row[]).map((r) => r.id));
        for (let id = lo; id <= hi; id++) {
          if (taken.has(id)) continue;
          db.run("INSERT INTO instances (id, data, session, kind, claimed_at) VALUES (?, '{}', ?, ?, ?)", [id, session, kind, now]);
          return { id, kind, reused: false };
        }
        return fail("NO_FREE_INSTANCE", `all ${hi - lo + 1} ${kind} instance ids (${lo}..${hi}) are in use by sessions on this host - another session must shell down first`);
      }, 3, "claim");
      console.log(JSON.stringify({ ok: true, ...out, session: short(session) }));
      return;
    }
    case "check": {
      const session = checkSession(rest[0]); const id = checkId(rest[1]);
      const row = getStoreDb().query("SELECT id, session, kind, claimed_at, data FROM instances WHERE id = ?").get(id) as Row | null;
      if (!row) fail("NOT_CLAIMED", `instance ${id} is not claimed by any session - run \`shell up\` (or \`canvas-app up\`) first`);
      if (row!.session !== session) foreign(row!, session);
      console.log(JSON.stringify({ ok: true, id, kind: row!.kind, session: short(session) }));
      return;
    }
    case "sole": {
      const session = checkSession(rest[0]); const kind = rest[1] ? checkKind(rest[1]) : null;
      const mine = owned(getStoreDb(), session).filter((r) => (kind ? r.kind === kind : true));
      if (mine.length === 0) fail("NO_INSTANCE", `this session (${short(session)}...) has no ${kind ?? ""} instance - run \`shell up\` (or \`canvas-app up\`) to create one`.replace("  ", " "));
      if (mine.length > 1) fail("AMBIGUOUS_INSTANCE", `this session owns ${mine.length} instances (${mine.map((r) => r.id).join(", ")}) - pass --id to choose one`);
      console.log(JSON.stringify({ ok: true, id: mine[0].id, kind: mine[0].kind, session: short(session) }));
      return;
    }
    case "list": {
      const session = checkSession(rest[0]);
      console.log(JSON.stringify({ ok: true, session: short(session), instances: owned(getStoreDb(), session).map((r) => ({ id: r.id, kind: r.kind, claimed_at: r.claimed_at })) }));
      return;
    }
    case "owner": {
      const id = checkId(rest[0]);
      const row = getStoreDb().query("SELECT session, kind FROM instances WHERE id = ?").get(id) as { session: string; kind: string } | null;
      console.log(JSON.stringify({ ok: true, id, session: row ? row.session : null, kind: row ? row.kind : null }));
      return;
    }
    case "release": {
      const session = checkSession(rest[0]); const id = checkId(rest[1]);
      const out = await withImmediateTx((db) => {
        const row = db.query("SELECT id, session, kind, claimed_at, data FROM instances WHERE id = ?").get(id) as Row | null;
        if (!row) return { released: false };
        if (row.session !== session) foreign(row, session);
        db.run("DELETE FROM instances WHERE id = ?", [id]);
        return { released: true };
      }, 3, "release");
      console.log(JSON.stringify({ ok: true, id, ...out }));
      return;
    }
    case "all": {
      const rows = getStoreDb().query("SELECT id, session, kind, claimed_at FROM instances ORDER BY id").all() as Row[];
      console.log(JSON.stringify({ ok: true, instances: rows.map((r) => ({ id: r.id, kind: r.kind, session: short(r.session), claimed_at: r.claimed_at, running: hasRecord(r.id) })) }));
      return;
    }
    default:
      fail("BAD_ARGS", `unknown registry verb '${verb}'`);
  }
}

main().catch((e) => {
  if (e instanceof Refusal) { console.error(`REFUSED  ${e.token}  —  ${e.detail}`); process.exit(e.code); }
  if (e instanceof ScopeGuardError) { console.error(`REFUSED  SCOPE_VIOLATION  —  ${e.message}`); process.exit(3); }
  console.error(`REFUSED  REGISTRY_FAILED  —  ${String((e as Error).message ?? e).slice(0, 300)}`);
  process.exit(1);
});
