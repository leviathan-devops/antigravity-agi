// spec-audit-generic.ts — GS-1..GS-8: the eight mechanical questions ANY SPEC
// must survive before it may be pinned. Generalized from the jarvis-upper
// spec-audit.ts: NOUNS + project root + spec path are CLI params, not pinned.
//
// Usage:
//   bun spec-audit-generic.ts <spec-path> [--root <project-root>] [--nouns <comma,separated>]
//
// Exit: 0 = APPROVED · 1 = REJECTED · 2 = UNMEASURED (spec missing)
// (the exit-2 contract: a gate that cannot measure says so — never 0, never 1.)
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";

// ── CLI parsing ──────────────────────────────────────────────────────────────
const argv = Bun.argv.slice(2);
const specPath = argv[0] && !argv[0].startsWith("--") ? resolve(argv[0]) : null;
const rootIdx = argv.indexOf("--root");
const projectRoot = rootIdx >= 0 ? resolve(argv[rootIdx + 1]) : (specPath ? dirname(dirname(specPath)) : process.cwd());
const nounsIdx = argv.indexOf("--nouns");
const NOUNS_PARAM = nounsIdx >= 0 ? argv[nounsIdx + 1].split(",").map(s => s.trim()).filter(Boolean) : null;

if (!specPath || !existsSync(specPath)) {
  console.error(`SPEC-AUDIT-ERROR:spec-missing:${specPath ?? "<none>"}`);
  console.error("  the spec is not reachable — the audit cannot measure.");
  console.error("  exit 2 (UNMEASURED) — never 0, never 1.");
  process.exit(2);
}
const spec = readFileSync(specPath, "utf8");
const lines = spec.split("\n");

// ── SECTION EXTRACTORS ──────────────────────────────────────────────────────
const findSection = (startRe: RegExp, endRe: RegExp): string => {
  const i = lines.findIndex((l) => startRe.test(l));
  if (i < 0) return "";
  const j = lines.findIndex((l, k) => k > i && endRe.test(l));
  return lines.slice(i, j < 0 ? lines.length : j).join("\n");
};

// ── THE SECTIONS ────────────────────────────────────────────────────────────
const criteria = findSection(/^#+ .*SUCCESS CRITERIA/i, /^#+ /i)
  || findSection(/^#+ .*ACCEPTANCE CRITERIA/i, /^#+ /i)
  || findSection(/^#+ .*DONE[- ]WHEN/i, /^#+ /i)
  || findSection(/^#+ .*GATE/i, /^#+ /i);
const scope = findSection(/^#+ .*SCOPE/i, /^#+ /i);
const mission = findSection(/^#+ .*(MISSION|OBJECTIVE|GOAL|PROBLEM)/i, /^#+ /i)
  || findSection(/^#+ .*§[01]/i, /^#+ /i);
const checklist = findSection(/^#+ .*COMPLETION CHECKLIST/i, /$^/)
  || findSection(/^#+ .*ACCEPTANCE TABLE/i, /$^/) || "";
const header = lines.slice(0, 20).join("\n");

// ── NOUN EXTRACTION (when --nouns is not passed, derive from the mission) ───
let NOUNS: string[];
if (NOUNS_PARAM && NOUNS_PARAM.length > 0) {
  NOUNS = NOUNS_PARAM;
} else {
  // derive: significant words from the mission/§0 that are >4 chars and not
  // stopwords. This is a HYPOTHESIS the operator can override via --nouns.
  const STOP = new Set(["the","this","that","with","from","into","which","where","their","would","should","could","these","those","shall","must","about","between","through","after","before","being","every","other","against","without","during","system","project","build","code","test","spec","plan","design","using","based","given","make","sure","have","also","more","than","each","when","then","will","into","only","some","must","over","under","while","about","below","above","level","first","should","these","those","section","criterion","criteria","table","must","name","line","path","file","item","scope","mission","acceptance","success","gate","audit"]);
  const words = (mission + " " + scope).match(/\b[a-z]{5,}\b/gi) || [];
  const freq = new Map<string, number>();
  for (const w of words) {
    const lw = w.toLowerCase();
    if (STOP.has(lw)) continue;
    freq.set(lw, (freq.get(lw) || 0) + 1);
  }
  // top 6 by frequency = the hypothesised mission nouns
  NOUNS = [...freq.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6).map(([w]) => w);
}
if (NOUNS.length === 0) NOUNS = []; // GS-3/GS-7 will PASS trivially with none

// ── THE 8 GATES ──────────────────────────────────────────────────────────────
let fails = 0;
const findings: Array<{ id: string; pass: boolean; detail: string }> = [];
const check = (id: string, ok: boolean, detail: string) => {
  if (!ok) fails++;
  findings.push({ id, pass: ok, detail });
};

// GS-1 LIVENESS CRITERION — at least one criterion names a PROCESS artifact
const PROC_RE = /\b(entry point|entry[- ]?point|loop|tick|heartbeat|listener|daemon up|daemon|process|port|listen|serve|server start|run|running|start(ed|s)?)\b/i;
const liveness = criteria.split("\n").filter((l) => PROC_RE.test(l) && l.trim().length > 10);
check("GS-1", liveness.length > 0,
  liveness.length > 0 ? `${liveness.length} criterion line(s) name a process artifact`
  : "NO criterion names a process artifact (a library satisfies every criterion)");

// GS-2 NON-STUB PROOF — a criterion naming a live object names its non-stub evidence
const LIVE_RE = /\b(live|real)\s+(session|wire|daemon|env|instance)\b/i;
const NONSTUB_RE = /(non-stub|real session id|observed in a tool result|via the adapter|exit code|status|heartbeat|tick|artifact)/i;
const liveLines = criteria.split("\n").filter((l) => LIVE_RE.test(l));
const stubProof = liveLines.filter((l) => NONSTUB_RE.test(l));
check("GS-2", liveLines.length === 0 || stubProof.length === liveLines.length,
  liveLines.length === 0 ? "no live-named criteria to prove"
  : `${stubProof.length}/${liveLines.length} live-named criteria carry a non-stub requirement`);

// GS-3 NOUN COVERAGE — the mission's nouns appear as scope items
const missingNouns = NOUNS.filter((n) => !new RegExp(n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "i").test(scope));
check("GS-3", NOUNS.length === 0 || missingNouns.length === 0,
  NOUNS.length === 0 ? "no nouns to check (pass --nouns to enable)"
  : missingNouns.length === 0 ? `all mission nouns present in scope (${NOUNS.join(", ")})`
  : `SCOPE-NOUN-LOST:${missingNouns.join(",")}`);

// GS-4 SHAPE FREEZE — declared test ids vs implemented (only when tests/ exists)
const declared = (spec.match(/(?:bun test -t |-t |test.*-t )([a-z0-9_-]+)/g) ?? []).map((m) => m.replace(/.*-t /, ""));
const dt = (spec.match(/DT[_-]?[0-9]+/g) ?? []).map((m) => m.replace(/_/g, "-").replace(/^DT-?([0-9]+)$/, "DT$1"));
const testsDir = join(projectRoot, "tests");
const impl = existsSync(testsDir) ? readdirSync(testsDir).map((f) => f.replace(/\.test\.ts$/, "")) : [];
if (impl.length === 0) {
  check("GS-4", true, "SKIPPED — no tests/ dir yet (pre-implementation spec audit; the test-shape gate runs post-implementation)");
} else {
  const drift = [...new Set([...declared, ...dt])].filter((id) => !impl.some((f) => f.includes(id.replace("DT", "dt").toLowerCase()) || f === id));
  check("GS-4", drift.length === 0, drift.length === 0 ? "every declared test id is implemented"
    : drift.map((d) => `TEST-SHAPE-DRIFT:${d}`).join(" "));
}

// GS-5 BATTERY-IS-NOT-A-CRITERION — a battery token may not stand alone
const batteryLine = criteria.split("\n").filter((l) => /pass\s*\/\s*0\s*fail|battery/i.test(l));
check("GS-5", batteryLine.length === 0 || liveness.length > 0,
  batteryLine.length === 0 ? "no battery-only criterion"
  : liveness.length > 0 ? "battery token present AND a liveness criterion exists"
  : "BATTERY-AS-SOLE-EVIDENCE");

// GS-6 CHECKLIST LIVENESS ROW
check("GS-6", checklist === "" || PROC_RE.test(checklist),
  checklist === "" ? "no completion checklist section (noted, not gated pre-implementation)"
  : PROC_RE.test(checklist) ? "the completion checklist carries a liveness row"
  : "CHECKLIST-MISSING-LIVENESS");

// GS-7 TRANSLATION DIFF — scope nouns must reach the criteria as tokens
const nounTokens = NOUNS.filter((n) => new RegExp(n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "i").test(criteria));
check("GS-7", NOUNS.length === 0 || nounTokens.length === NOUNS.length,
  NOUNS.length === 0 ? "no nouns to check"
  : nounTokens.length === NOUNS.length ? `all nouns translated into criteria (${NOUNS.join(", ")})`
  : `TRANSLATION-HOLE:${NOUNS.filter((n) => !nounTokens.includes(n)).join(",")}`);

// GS-8 CLASS BY DECLARATION — the doc declares its own class in its header
const declaredClass = /(HONEST_CLASS|class:|type:\s*(product_tui|artifact_skill|infra_spine|product_browser|system|library|prototype)|class:\s*\w+|artifact[_ ]class)/i.test(header);
check("GS-8", declaredClass, declaredClass ? "the document declares its class in the header"
  : "CLASS-BY-FILENAME (no declared class in the header)");

// ── OUTPUT ──────────────────────────────────────────────────────────────────
const verdict = fails === 0 ? "APPROVED" : "REJECTED";
console.log(`VERDICT:${verdict} (fail=${fails})`);
console.log(`spec: ${specPath}`);
console.log(`nouns: ${NOUNS.join(", ") || "(none derived)"}`);
console.log(`findings: ${fails} of 8 gates failed`);
console.log();
for (const f of findings) {
  console.log(`  ${f.id}:${f.pass ? "PASS" : "FAIL"}:${f.detail}`);
}

// structured JSON tail for the tool wrapper
console.log("\n" + JSON.stringify({
  verdict, fails, total: 8,
  specPath, projectRoot, nouns: NOUNS,
  gates: findings,
  criteriaFound: criteria.length > 0,
  scopeFound: scope.length > 0,
  missionFound: mission.length > 0,
}));

process.exit(fails === 0 ? 0 : 1);
