import { describe, expect, test } from "bun:test"
import * as fs from "fs"
import * as os from "os"
import * as path from "path"
import { createHash } from "crypto"

import { buildFtsQuery } from "../memory/fts-query"
import { buildSearchIndexText, restoreSearchSnippet } from "../memory/search-text"
import { buildPath, parsePath, parseCcPath, parseCcFrontmatterType, resolveProjectId } from "../memory/paths"
import { isMemoryWriteEnabled } from "../memory/write-gate"
import { assertAgentWriteSandbox, assertMemoryWriteAllowed } from "../tool/memory-path-guard"
import { readBudgetedSectionAware } from "../session/budgeted-read"
import {
  validateSnapshot,
  validateLearning,
  validateProgress,
} from "../session/checkpoint-validator"
import {
  reconcileMemoryDb,
  searchMemoryService,
  ingestTranscriptToHistoryDb,
  queryHistoryService,
} from "../sqlite-driver"
import { setMemoryRoot } from "../host-shim/global"
import { resetDatabaseCache } from "../host-shim/storage"
import { writeGraceFallback2888 } from "../grace-fallback-2888"
import { runEpochMemoryCli } from "../epoch-memory-cli"

const CORE_ROOT = path.resolve(__dirname, "..")
const EXPECTED_UPSTREAM_REPO = "https://github.com/XiaomiMiMo/MiMo-Code"
const EXPECTED_COMMIT = "a2ad358ac6612a567240e143124b32978f31ebd6"

function makeTempDir(prefix: string): string {
  return fs.mkdtempSync(path.join(os.tmpdir(), prefix))
}

function sha256File(p: string): string {
  return createHash("sha256").update(fs.readFileSync(p)).digest("hex")
}

describe("provenance — official XiaomiMiMo/MiMo-Code @ a2ad358a (46/46 live files)", () => {
  test("provenance locks exact 46 verbatim files with zero SHA drift and zero vendor traces", () => {
    const provPath = path.join(CORE_ROOT, "PROVENANCE.json")
    expect(fs.existsSync(provPath)).toBe(true)

    const prov = JSON.parse(fs.readFileSync(provPath, "utf-8")) as {
      upstream_repo: string
      commit: string
      file_count: number
      files: Record<string, { upstream_sha256: string; local_sha256: string; delta: string }>
    }

    expect(prov.upstream_repo).toBe(EXPECTED_UPSTREAM_REPO)
    expect(prov.commit).toBe(EXPECTED_COMMIT)
    const relPaths = Object.keys(prov.files)
    expect(relPaths.length).toBe(46)
    expect(prov.file_count).toBe(46)
    expect(prov.files["memory/search-text.ts"]).toBeDefined()
    expect(prov.files["plugin/checkpoint-splitover.ts"]).toBeDefined()
    expect(prov.files["plugin/subagent-progress-checker.ts"]).toBeDefined()

    for (const [rel, meta] of Object.entries(prov.files)) {
      const abs = path.join(CORE_ROOT, rel)
      expect(fs.existsSync(abs)).toBe(true)
      const actual = sha256File(abs)
      expect(actual).toBe(meta.upstream_sha256)
      expect(actual).toBe(meta.local_sha256)
      expect(meta.delta).toBe("verbatim")
    }
  })
})

describe("memory — paths, write-gate, path-guard, CJK search-text, dual-root FTS5", () => {
  test("adversarial memory-path-guard & write-gate refuse traversal, disabled writes, and cross-task writes", async () => {
    const tmp = makeTempDir("epoch-mem-guard-")
    try {
      const memRoot = path.join(tmp, "memory")
      const worktree = path.join(tmp, "repo")
      fs.mkdirSync(memRoot, { recursive: true })
      fs.mkdirSync(worktree, { recursive: true })

      expect(() =>
        buildPath({ root: memRoot, scope: "sessions", scope_id: "../escape", key: "checkpoint" }),
      ).toThrow()
      expect(() =>
        buildPath({ root: memRoot, scope: "projects", scope_id: "p1", key: "/etc/passwd" }),
      ).toThrow()

      expect(isMemoryWriteEnabled(undefined)).toBe(true)
      expect(isMemoryWriteEnabled({ memory: { disable_write: false } })).toBe(true)
      expect(isMemoryWriteEnabled({ memory: { disable_write: true } })).toBe(false)

      expect(() =>
        assertAgentWriteSandbox({
          target: path.join(worktree, "src", "main.ts"),
          agentName: "checkpoint-writer",
          memoryRoot: memRoot,
          worktree,
        }),
      ).toThrow()

      expect(() =>
        assertAgentWriteSandbox({
          target: path.join(worktree, ".mimocode", "..", "src", "x.ts"),
          agentName: "dream",
          memoryRoot: memRoot,
          worktree,
        }),
      ).toThrow()

      expect(() =>
        assertMemoryWriteAllowed({
          target: path.join(memRoot, "sessions", "s1", "notes.md"),
          agentName: "main",
          memoryRoot: memRoot,
          projectID: "p1" as never,
          sessionID: "s1" as never,
          writeEnabled: false,
        }),
      ).toThrow(/Memory WRITING is disabled/)

      const t2Prog = path.join(memRoot, "sessions", "s1", "tasks", "T2", "progress.md")
      expect(() =>
        assertMemoryWriteAllowed({
          target: t2Prog,
          agentName: "main",
          memoryRoot: memRoot,
          projectID: "p1" as never,
          sessionID: "s1" as never,
        }),
      ).toThrow(/reserved for the checkpoint-writer/)

      const t1Prog = path.join(memRoot, "sessions", "s1", "tasks", "T1", "progress.md")
      expect(() =>
        assertMemoryWriteAllowed({
          target: t1Prog,
          agentName: "subagent",
          memoryRoot: memRoot,
          projectID: "p1" as never,
          sessionID: "s1" as never,
          taskId: "T1",
        }),
      ).not.toThrow()

      const refused = await runEpochMemoryCli([
        "guard-path", "--role", "main", "--path", t2Prog, "--conv", "s1", "--project", "p1", "--root", memRoot,
      ])
      expect(refused.exitCode).toBe(2)
      expect(refused.payload.code).toBe("PATH_GUARD_VIOLATION")

      const dfPath = path.join(memRoot, "sessions", "s1", "durable-facts.md")
      fs.mkdirSync(path.dirname(dfPath), { recursive: true })
      const mainDfDeny = await runEpochMemoryCli([
        "guard-path", "--role", "main", "--path", dfPath, "--conv", "s1", "--project", "p1", "--root", memRoot,
      ])
      expect(mainDfDeny.exitCode).toBe(2)
      expect(mainDfDeny.payload.code).toBe("PATH_GUARD_VIOLATION")

      const writerDfAllow = await runEpochMemoryCli([
        "guard-path", "--role", "writer", "--path", dfPath, "--conv", "s1", "--root", memRoot,
      ])
      expect(writerDfAllow.exitCode).toBe(0)
      expect(writerDfAllow.payload.allowed).toBe(true)

      const gateRefused = await runEpochMemoryCli([
        "guard-path", "--role", "main", "--path", path.join(memRoot, "sessions", "s1", "notes.md"),
        "--conv", "s1", "--project", "p1", "--root", memRoot, "--disable-write", "true",
      ])
      expect(gateRefused.exitCode).toBe(2)
      expect(gateRefused.payload.code).toBe("WRITE_GATE_REFUSED")
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("memory FTS5 dual-root reconcile, CJK Han isolation, special-char safety via real Memory.Service", async () => {
    const tmp = makeTempDir("epoch-mem-fts-")
    try {
      const mimoRoot = path.join(tmp, "memory")
      const ccBase = path.join(tmp, ".claude", "projects")
      fs.mkdirSync(path.join(mimoRoot, "projects", "p1"), { recursive: true })
      fs.mkdirSync(path.join(mimoRoot, "sessions", "s1"), { recursive: true })
      fs.mkdirSync(path.join(ccBase, "slug-alpha", "memory"), { recursive: true })

      const doc1 = path.join(mimoRoot, "projects", "p1", "MEMORY.md")
      const doc2 = path.join(mimoRoot, "sessions", "s1", "checkpoint.md")
      const ccDoc = path.join(ccBase, "slug-alpha", "memory", "prefs.md")

      fs.writeFileSync(doc1, "# Project memory\n\nPostgreSQL port 5433 uses WAL replication and npm打包脚本2 pipeline.\n")
      fs.writeFileSync(doc2, "# Session checkpoint\n\nRoutine status note mentioning port only once.\n")
      fs.writeFileSync(ccDoc, "---\nmetadata:\n  type: feedback\n---\nAlways run bun test with zero skips.\n")

      expect(parsePath(doc1)?.type).toBe("memory")
      expect(parsePath(doc2)?.type).toBe("checkpoint")
      expect(parseCcPath(ccDoc)?.scope).toBe("cc")
      expect(parseCcFrontmatterType(fs.readFileSync(ccDoc, "utf-8"))).toBe("feedback")
      expect(resolveProjectId("/tmp/repo-a").length).toBe(12)

      expect(buildFtsQuery('postgres:5433 (wal) "quoted" ^foo* -bar')).not.toBeNull()
      const idxText = buildSearchIndexText("npm打包脚本2")
      expect(idxText).toContain("npm 打 包 脚 本 2")
      expect(restoreSearchSnippet("npm打包脚本2", idxText)).toBe("npm打包脚本2")

      resetDatabaseCache()
      const rec1 = await reconcileMemoryDb(null, { mimo: mimoRoot, cc: ccBase })
      expect(rec1.indexed).toBe(3)
      expect(rec1.pruned).toBe(0)

      const cjkRes = await searchMemoryService({ root: mimoRoot, query: "打包脚本", cc: ccBase })
      expect(cjkRes.hits.length).toBe(1)
      expect(cjkRes.hits[0].path).toBe(doc1)

      const ccRes = await searchMemoryService({ root: mimoRoot, query: "zero skips", scope: "cc", type: "feedback", cc: ccBase })
      expect(ccRes.hits.length).toBe(1)
      expect(ccRes.hits[0].path).toBe(ccDoc)

      fs.unlinkSync(doc2)
      const rec2 = await reconcileMemoryDb(null, { mimo: mimoRoot, cc: ccBase })
      expect(rec2.pruned).toBe(1)
    } finally {
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })
})

describe("history — verbatim History.Service FTS5 search, around, get pagination", () => {
  test("history ingests Antigravity transcript verbatim and supports search/around/get via real History.Service", async () => {
    const tmp = makeTempDir("epoch-hist-fts-")
    try {
      const mdRoot = path.join(tmp, "epoch-markdown")
      const transcriptPath = path.join(tmp, "transcript.jsonl")
      const entries = [
        { step_index: 1, type: "USER_INPUT", content: "<USER_REQUEST>Fix BUG-ES-13 using temporal_ticket_fsm.py with cf2 HMAC sealing.</USER_REQUEST>" },
        {
          step_index: 2,
          type: "PLANNER_RESPONSE",
          content: "Inspecting verify_gate.sqlite and wiring exact_model_worker_mcp.py.",
          tool_calls: [{ id: "tc-run-1", name: "run_command", args: { CommandLine: "pytest tests/test_temporal_ticket_fsm.py" } }],
        },
        { step_index: 3, type: "GENERIC", toolCallId: "tc-run-1", output: "VERBATIM_PROOF_TOKEN_9942 passed cleanly across 18 checks." },
        { step_index: 4, type: "USER_INPUT", content: "<USER_REQUEST>测试混合检索 npm打包脚本2 完整性</USER_REQUEST>" },
      ]
      fs.writeFileSync(transcriptPath, entries.map((e) => JSON.stringify(e)).join("\n") + "\n")

      resetDatabaseCache()
      const ingested = await ingestTranscriptToHistoryDb(null, {
        root: mdRoot,
        convId: "conv-hist-1",
        projectId: "proj-epoch",
        transcriptPath,
      })
      expect(ingested.ok).toBe(true)
      expect(ingested.partsUpserted).toBeGreaterThanOrEqual(4)
      expect(ingested.genericRatioPct).toBe(0)

      const sRes = await queryHistoryService({ root: mdRoot, mode: "search", query: "VERBATIM_PROOF_TOKEN_9942", project_id: "proj-epoch" })
      expect(sRes.ok).toBe(true)
      const hits = sRes.data.hits as Array<{ part_id: string; message_id: string; tool_name: string | null }>
      expect(hits.length).toBe(1)
      expect(hits[0].tool_name).toBe("run_command")

      const cjkRes = await queryHistoryService({ root: mdRoot, mode: "search", query: "混合检索", project_id: "proj-epoch" })
      expect(cjkRes.ok).toBe(true)
      expect((cjkRes.data.hits as unknown[]).length).toBe(1)

      const aroundRes = await queryHistoryService({ root: mdRoot, mode: "around", message_id: hits[0].message_id, before: 2, after: 2 })
      expect(aroundRes.ok).toBe(true)

      const getRes = await queryHistoryService({ root: mdRoot, mode: "get", part_id: hits[0].part_id, offset: 0, length: 40 })
      expect(getRes.ok).toBe(true)
      expect(getRes.data.has_more).toBe(true)
    } finally {
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })
})

describe("ckpt — validators, SubagentProgressCheckerPlugin, #2888 Grace Fallback, readBudgetedSectionAware", () => {
  test("adversarial ckpt validators, SubagentProgressCheckerPlugin, and #2888 fallback contract", async () => {
    const tmp = makeTempDir("epoch-ckpt-adv-")
    const prevTdai = process.env.AGY_DISABLE_TDAI_HTTP
    process.env.AGY_DISABLE_TDAI_HTTP = "1"
    try {
      const snapViol = validateSnapshot("# Checkpoint #1\nmissing sections", "checkpoint.md")
      expect(snapViol.some((v) => v.rule === "topic-anti-pattern-checkpoint-header")).toBe(true)
      expect(snapViol.some((v) => v.rule === "subsection-missing")).toBe(true)

      const learnViol = validateLearning(
        "Topic: test\n### Discovered\n- Already seen title\n### Dead ends\n(none)",
        "checkpoint.md",
        new Set(["Already seen title"]),
      )
      expect(learnViol.some((v) => v.rule === "discovered-duplicate-title")).toBe(true)

      const fillerViol = validateProgress("- Next: continue\n", "tasks/T1/progress.md")
      expect(fillerViol.some((v) => v.rule === "next-filler")).toBe(true)

      const mdRoot = path.join(tmp, "epoch-markdown")
      const fb = await writeGraceFallback2888({
        convId: "s-fb",
        projectId: "epoch-seal",
        memoryRoot: mdRoot,
        reason: "TEST_OVERFLOW_FAULT",
        activeIntentQuote: "Verify Grace Fallback 2888 produces valid checkpoint.",
      })
      expect(fb.modeUsed).toBe("grace_fallback_2888")
      expect(fb.curatedCommitted).toBe(false)
      expect(fb.watermarkAdvanced).toBe(false)
      const fbBody = fs.readFileSync(fb.checkpointPath, "utf-8")
      expect(validateSnapshot(fbBody, "checkpoint.md").filter((v) => v.severity === "error")).toEqual([])

      const directRead = await readBudgetedSectionAware(fb.checkpointPath, 400)
      expect(directRead?.text).toContain("## §1 Active intent")
    } finally {
      if (prevTdai === undefined) delete process.env.AGY_DISABLE_TDAI_HTTP
      else process.env.AGY_DISABLE_TDAI_HTTP = prevTdai
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })
})
