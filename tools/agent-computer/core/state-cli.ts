// state-cli.ts - the bash core's binding to the scoped store (blueprint section 6).
//
//   bun state-cli.ts get <instanceRoot> <key>
//   bun state-cli.ts put <instanceRoot> <key> <value> [--db <path>]
//
// The store is the 7 verbatim files in ../scoped/. This file only calls them. Every write
// goes through the scope guard: the db path must be absolute, must not be a shared global
// directory, and must be CONTAINED in the instance root (by path.relative, never a string
// prefix). A violation exits 3 and prints SCOPE_VIOLATION - the write is refused, loudly.
//
// Exit: 0 ok, 1 not found / bad usage, 3 SCOPE_VIOLATION.
import * as fs from "node:fs";
import * as path from "node:path";
import { getStoreDb, upsertRow } from "../scoped/scoped-store.js";
import { assertContained, assertNotSharedGlobal, ScopeGuardError } from "../scoped/scope-guard.js";

const refuse = (token: string, detail: string, code: number): never => {
  console.error(`REFUSED  ${token}  —  ${detail}`);
  process.exit(code);
};
// --db is a FLAG, not a positional: pull it out of argv first. Destructuring [verb, root, key, value, ...rest]
// put "--db" into `value` for `get`, so `get <root> <key> --db <path>` silently ignored the path, and a
// trailing `--db` handed `undefined` to assertContained.
const argv = process.argv.slice(2);
let dbArg: string | undefined;
const dbIdx = argv.indexOf("--db");
if (dbIdx >= 0) {
  dbArg = argv[dbIdx + 1];
  if (dbArg === undefined || dbArg === "" || dbArg.startsWith("--")) refuse("BAD_ARGS", "--db needs a path", 1);
  argv.splice(dbIdx, 2);
  if (argv.includes("--db")) refuse("BAD_ARGS", "--db given more than once", 1);
}
const [verb, root, key, value, ...rest] = argv;
if (rest.length) refuse("BAD_ARGS", `unexpected extra arguments: ${rest.join(" ")}`, 1);
if (!verb || !root || !key) refuse("BAD_ARGS", "usage: state-cli.ts get|put <instanceRoot> <key> [value] [--db <path>]", 1);

// The vendored scope-guard is LEXICAL: path.resolve / path.relative never look at the filesystem, so
// `<root>/fs` replaced by a symlink to /somewhere/else passes assertContained and the database is then created
// OUTSIDE the instance. This tool owns the instance root, so it checks the REAL path: the nearest existing
// ancestor of the database path is resolved through symlinks and must still be inside the resolved root.
// (A NUL byte cannot arrive through argv - the OS terminates argv strings at it - so there is nothing to refuse.)
function realAncestor(p: string): string {
  let cur = path.resolve(p);
  const tail: string[] = [];
  while (!fs.existsSync(cur)) {
    const parent = path.dirname(cur);
    if (parent === cur) break;
    tail.unshift(path.basename(cur));
    cur = parent;
  }
  return path.join(fs.realpathSync(cur), ...tail);
}

try {
  const instanceRoot = assertNotSharedGlobal(root, "instance root");
  const dbPath = dbArg ?? path.join(instanceRoot, "fs", "state.db");
  assertContained(instanceRoot, dbPath, "state db");
  const realRoot = fs.realpathSync(instanceRoot);
  const realDb = realAncestor(dbPath);
  if (realDb !== realRoot && !realDb.startsWith(realRoot + path.sep)) {
    refuse("SCOPE_VIOLATION", `state db ${dbPath} resolves through a symlink to ${realDb}, outside the instance root ${realRoot}`, 3);
  }

  const schema = ["CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, data TEXT NOT NULL)"];
  const handle = getStoreDb({ dbPath, schema, id: "computer-use" });
  // The vendored store gives up on schema setup after 3 contended attempts and serves the handle ANYWAY, so the
  // failure would surface later as an opaque "no such table". Assert the table here, by name.
  if (!handle.query("SELECT name FROM sqlite_master WHERE type='table' AND name='kv'").get()) {
    refuse("STATE_SCHEMA_ABSENT", `the store at ${dbPath} was opened without its kv table (schema setup lost to contention) - retry`, 1);
  }

  if (verb === "put") {
    if (value === undefined) refuse("BAD_ARGS", "put needs a value", 1);
    upsertRow("kv", "k", key, value);
    console.log(JSON.stringify({ ok: true, key, db: dbPath }));
  } else if (verb === "get") {
    const row = getStoreDb().query("SELECT data FROM kv WHERE k = ?").get(key) as { data: string } | null;
    if (!row) refuse("STATE_KEY_ABSENT", `no key '${key}' in ${dbPath}`, 1);
    console.log(JSON.stringify({ ok: true, key, value: row!.data, db: dbPath }));
  } else {
    refuse("BAD_VERB", `unknown state verb '${verb}'`, 1);
  }
} catch (e) {
  if (e instanceof ScopeGuardError) refuse("SCOPE_VIOLATION", e.message, 3);
  refuse("STATE_FAILED", String((e as Error).message ?? e), 1);
}
