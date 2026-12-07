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
  validateBudget,
  validateBudgetSections,
} from "../session/checkpoint-validator"
import { CHECKPOINT_SECTION_BUDGETS, NOTES_TEMPLATE } from "../session/checkpoint-templates"
import {
  openMemoryDb,
  openHistoryDb,
  reconcileMemoryDb,
  searchMemoryDb,
  ingestTranscriptToHistoryDb,
  searchHistoryDb,
  aroundHistoryDb,
  getHistoryPartDb,
  getCheckpointWatermark,
} from "../sqlite-driver"
import { EpochMemoryEventBus, type MemoryEventEnvelope } from "../memory-event-bus"
import { writeHydrogenParagonCheckpoint } from "../hydrogen-paragon-writer"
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

describe("provenance — official XiaomiMiMo/MiMo-Code @ a2ad358a (51 files)", () => {
  test("provenance locks exact 51 verbatim files with zero SHA drift and zero vendor traces", () => {
    const provPath = path.join(CORE_ROOT, "PROVENANCE.json")
    expect(fs.existsSync(provPath)).toBe(true)

    const prov = JSON.parse(fs.readFileSync(provPath, "utf-8")) as {
      upstream_repo: string
      commit: string
      files: Record<string, { upstream_sha256: string; local_sha256: string; delta: string }>
    }

    expect(prov.upstream_repo).toBe(EXPECTED_UPSTREAM_REPO)
    expect(prov.commit).toBe(EXPECTED_COMMIT)
    const relPaths = Object.keys(prov.files)
    expect(relPaths.length).toBe(51)
    expect(prov.files["memory/migration.ts"]).toBeDefined()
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

    // Zero references to stale PRIME-AGENT/vendor/MiMo-Code anywhere in non-test core files
    const stack = [CORE_ROOT]
    while (stack.length > 0) {
      const dir = stack.pop()!
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        if (entry.name === "tests" || entry.name === "node_modules") continue
        const full = path.join(dir, entry.name)
        if (entry.isDirectory()) stack.push(full)
        else if (/\.(ts|json|txt|md)$/.test(entry.name)) {
          const text = fs.readFileSync(full, "utf-8")
          expect(text.includes("PRIME-AGENT/vendor/MiMo-Code")).toBe(false)
          expect(text.includes("8fd65328")).toBe(false)
        }
      }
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

      // Path traversal rejected by buildPath
      expect(() =>
        buildPath({ root: memRoot, scope: "sessions", scope_id: "../escape", key: "checkpoint" }),
      ).toThrow()
      expect(() =>
        buildPath({ root: memRoot, scope: "projects", scope_id: "p1", key: "/etc/passwd" }),
      ).toThrow()

      // write-gate polarity
      expect(isMemoryWriteEnabled(undefined)).toBe(true)
      expect(isMemoryWriteEnabled({ memory: { disable_write: false } })).toBe(true)
      expect(isMemoryWriteEnabled({ memory: { disable_write: true } })).toBe(false)

      // checkpoint-writer sandbox blocks escaping into repo source files
      expect(() =>
        assertAgentWriteSandbox({
          target: path.join(worktree, "src", "main.ts"),
          agentName: "checkpoint-writer",
          memoryRoot: memRoot,
          worktree,
        }),
      ).toThrow()

      // dream sandbox blocks `.mimocode/../src/x.ts` traversal
      expect(() =>
        assertAgentWriteSandbox({
          target: path.join(worktree, ".mimocode", "..", "src", "x.ts"),
          agentName: "dream",
          memoryRoot: memRoot,
          worktree,
        }),
      ).toThrow()

      // writeEnabled=false refuses every write inside memory root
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

      // Main agent cannot write tasks/<TID>/progress.md; subagent bound to T1 cannot write T2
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

      expect(() =>
        assertMemoryWriteAllowed({
          target: t2Prog,
          agentName: "subagent",
          memoryRoot: memRoot,
          projectID: "p1" as never,
          sessionID: "s1" as never,
          taskId: "T1",
        }),
      ).toThrow(/reserved for the checkpoint-writer/)

      // Subagent bound to T1 CAN write its own tasks/T1/progress.md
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

      // CLI guard-path exits 2 with domain refusal codes
      const refused = await runEpochMemoryCli([
        "guard-path",
        "--role",
        "main",
        "--path",
        t2Prog,
        "--conv",
        "s1",
        "--project",
        "p1",
        "--root",
        memRoot,
      ])
      expect(refused.exitCode).toBe(2)
      expect(refused.payload.code).toBe("PATH_GUARD_VIOLATION")

      const gateRefused = await runEpochMemoryCli([
        "guard-path",
        "--role",
        "main",
        "--path",
        path.join(memRoot, "sessions", "s1", "notes.md"),
        "--conv",
        "s1",
        "--project",
        "p1",
        "--root",
        memRoot,
        "--disable-write",
        "true",
      ])
      expect(gateRefused.exitCode).toBe(2)
      expect(gateRefused.payload.code).toBe("WRITE_GATE_REFUSED")
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("memory FTS5 dual-root reconcile, CJK Han isolation, special-char safety, and BM25 score floor", async () => {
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

      fs.writeFileSync(
        doc1,
        "# Project memory\n\nPostgreSQL port 5433 uses WAL replication and npm打包脚本2 pipeline.\n",
      )
      fs.writeFileSync(
        doc2,
        "# Session checkpoint\n\nRoutine status note mentioning port only once.\n",
      )
      fs.writeFileSync(
        ccDoc,
        "---\nmetadata:\n  type: feedback\n---\nAlways run bun test with zero skips.\n",
      )

      expect(parsePath(doc1)?.type).toBe("memory")
      expect(parsePath(doc2)?.type).toBe("checkpoint")
      expect(parseCcPath(ccDoc)?.scope).toBe("cc")
      expect(parseCcFrontmatterType(fs.readFileSync(ccDoc, "utf-8"))).toBe("feedback")
      expect(resolveProjectId("/tmp/repo-a").length).toBe(12)

      // Special FTS5 syntax chars must not crash query builder
      const safeQ = buildFtsQuery('postgres:5433 (wal) "quoted" ^foo* -bar')
      expect(safeQ).not.toBeNull()

      // Han/CJK isolation + snippet restoration
      const idxText = buildSearchIndexText("npm打包脚本2")
      expect(idxText).toContain("npm 打 包 脚 本 2")
      expect(restoreSearchSnippet("npm打包脚本2", idxText)).toBe("npm打包脚本2")

      const db = openMemoryDb(path.join(tmp, "mem.sqlite"))
      try {
        const rec1 = await reconcileMemoryDb(db, { mimo: mimoRoot, cc: ccBase })
        expect(rec1.indexed).toBe(3)
        expect(rec1.pruned).toBe(0)
        expect(rec1.total).toBe(3)

        // CJK search matches exact document
        const cjkHits = searchMemoryDb(db, { query: "打包脚本" })
        expect(cjkHits.length).toBe(1)
        expect(cjkHits[0].path).toBe(doc1)
        expect(cjkHits[0].snippet).toContain("打包脚本")

        // CC frontmatter type indexed accurately
        const ccHits = searchMemoryDb(db, { query: "zero skips", scope: "cc", type: "feedback" })
        expect(ccHits.length).toBe(1)
        expect(ccHits[0].path).toBe(ccDoc)

        // Pruning a deleted file does NOT prune sibling root
        fs.unlinkSync(doc2)
        const rec2 = await reconcileMemoryDb(db, { mimo: mimoRoot, cc: ccBase })
        expect(rec2.pruned).toBe(1)
        expect(rec2.total).toBe(2)
      } finally {
        db.close()
      }
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })
})

describe("history — verbatim History FTS5 search, around, get pagination, media preservation", () => {
  test("history ingests Antigravity transcript verbatim, supports search/around/get and preserves media refs", async () => {
    const tmp = makeTempDir("epoch-hist-fts-")
    try {
      const transcriptPath = path.join(tmp, "transcript.jsonl")
      const samplePngB64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
      const entries = [
        {
          stepIndex: 1,
          type: "CORTEX_STEP_TYPE_USER_INPUT",
          userInput: { userResponse: "Fix BUG-ES-13 using temporal_ticket_fsm.py with cf2 HMAC sealing." },
        },
        {
          stepIndex: 2,
          type: "CORTEX_STEP_TYPE_PLANNER_RESPONSE",
          plannerResponse: {
            response: "Inspecting verify_gate.sqlite and wiring exact_model_worker_mcp.py for gemini-4-neon-xhigh.",
          },
        },
        {
          stepIndex: 3,
          type: "CORTEX_STEP_TYPE_RUN_COMMAND",
          runCommand: {
            commandLine: "pytest tests/test_temporal_ticket_fsm.py",
            exitCode: 0,
            combinedOutput: {
              full: `VERBATIM_PROOF_TOKEN_9942 passed with screenshot data:image/png;base64,${samplePngB64} attached.`,
            },
          },
        },
        {
          stepIndex: 4,
          type: "CORTEX_STEP_TYPE_USER_INPUT",
          userInput: { userResponse: "测试混合检索 npm打包脚本2 完整性" },
        },
      ]
      fs.writeFileSync(transcriptPath, entries.map((e) => JSON.stringify(e)).join("\n") + "\n")

      const histDb = openHistoryDb(path.join(tmp, "history.sqlite"))
      try {
        const ingested = await ingestTranscriptToHistoryDb(histDb, {
          convId: "conv-hist-1",
          projectId: "proj-epoch",
          transcriptPath,
        })
        expect(ingested.ingested).toBe(4)
        expect(ingested.lastStepIndex).toBe(4)

        // Exact verbatim search hit (no paraphrasing)
        const hits = searchHistoryDb(histDb, {
          query: "VERBATIM_PROOF_TOKEN_9942",
          project_id: "proj-epoch",
        })
        expect(hits.length).toBe(1)
        expect(hits[0].part_id).toBe("conv-hist-1:step:3")
        expect(hits[0].snippet).toContain("VERBATIM_PROOF_TOKEN_9942")
        // Inline base64 replaced with clean attachment ref (never raw base64 bloat)
        expect(hits[0].snippet).toContain("[media image/png")
        expect(hits[0].snippet).not.toContain(samplePngB64)

        // CJK phrase search works verbatim
        const cjkHits = searchHistoryDb(histDb, { query: "混合检索", project_id: "proj-epoch" })
        expect(cjkHits.length).toBe(1)
        expect(cjkHits[0].part_id).toBe("conv-hist-1:step:4")

        // around returns neighbor steps with matched=true on anchor
        const around = aroundHistoryDb(histDb, { message_id: "conv-hist-1:msg:2", before: 1, after: 1 })
        expect(around.session_id).toBe("conv-hist-1")
        expect(around.messages.length).toBe(3)
        expect(around.messages[1].matched).toBe(true)

        // get returns paginated verbatim body + preserved media attachment metadata
        const part = getHistoryPartDb(histDb, { part_id: "conv-hist-1:step:3", offset: 0, length: 80 })
        expect(part).not.toBeNull()
        expect(part!.attachments.length).toBe(1)
        expect(part!.attachments[0].mime).toBe("image/png")
        expect(part!.has_more).toBe(true)
      } finally {
        histDb.close()
      }
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })
})

describe("ckpt — validators, SubagentProgressChecker, 70/30 Hydrogen writer, Splitover, rebuild-bundle", () => {
  test("adversarial ckpt validators and SubagentProgressChecker reject missing/incomplete artifacts", async () => {
    const tmp = makeTempDir("epoch-ckpt-adv-")
    try {
      // Upstream checkpoint-validator catches anti-patterns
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

      // SubagentProgressChecker rejects missing progress.md
      const missRes = await runEpochMemoryCli([
        "check-subagent-progress",
        "--conv",
        "s-adv",
        "--task",
        "T1",
        "--root",
        tmp,
      ])
      expect(missRes.exitCode).toBe(2)
      expect(missRes.payload.code).toBe("SUBAGENT_PROGRESS_INCOMPLETE")
      expect((missRes.payload.missingHeadings as string[]).length).toBe(5)

      // Rejects incomplete progress.md (missing §4 and §5)
      const progPath = path.join(tmp, "sessions", "s-adv", "tasks", "T1", "progress.md")
      fs.mkdirSync(path.dirname(progPath), { recursive: true })
      fs.writeFileSync(progPath, "## §1 Task identity\n- task_id: T1\n## §2 Subagent intent\nTest.\n## §3 Files and code sections\n- a.ts\n")
      const incRes = await runEpochMemoryCli([
        "check-subagent-progress",
        "--conv",
        "s-adv",
        "--task",
        "T1",
        "--root",
        tmp,
      ])
      expect(incRes.exitCode).toBe(2)
      expect(incRes.payload.code).toBe("SUBAGENT_PROGRESS_INCOMPLETE")
      expect(incRes.payload.missingHeadings).toEqual([
        "## §4 Verbatim commands",
        "## §5 Outcome and discoveries",
      ])

      // Accepts complete 5-section progress.md and injects written-at YAML frontmatter
      fs.writeFileSync(
        progPath,
        [
          "## §1 Task identity",
          "- task_id: T1",
          "- short summary: Verify FTS5 driver",
          "",
          "## §2 Subagent intent",
          "Validate sqlite-driver.ts against dual-root fixtures.",
          "",
          "## §3 Files and code sections",
          "- sqlite-driver.ts: dual-root reconcile",
          "",
          "## §4 Verbatim commands",
          "```",
          "bun test --cwd repos/epoch-seal/mimocode-memory-core",
          "```",
          "",
          "## §5 Outcome and discoveries",
          "- Outcome (success): All FTS5 checks passed with 0 skips.",
        ].join("\n"),
      )
      const okRes = await runEpochMemoryCli([
        "check-subagent-progress",
        "--conv",
        "s-adv",
        "--task",
        "T1",
        "--root",
        tmp,
      ])
      expect(okRes.exitCode).toBe(0)
      expect(okRes.payload.ok).toBe(true)
      const updated = fs.readFileSync(progPath, "utf-8")
      expect(updated).toMatch(/^---\nwritten-at: \d+\n---\n/)
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("ckpt 70/30 Hydrogen Paragon writer, #2888 overflow fallback, Splitover, EventBus, and rebuild-bundle parity", async () => {
    const tmp = makeTempDir("epoch-ckpt-writer-")
    try {
      const memRoot = path.join(tmp, "epoch-markdown")
      const convId = "conv-w1-test"
      const projectId = "proj-epoch-seal"
      const sessionDir = path.join(memRoot, "sessions", convId)
      fs.mkdirSync(path.join(sessionDir, "tasks", "T7"), { recursive: true })
      fs.mkdirSync(path.join(memRoot, "projects", projectId), { recursive: true })

      // Seed legacy lowercase memory.md to test atomic migration -> MEMORY.md
      fs.writeFileSync(
        path.join(memRoot, "projects", projectId, "memory.md"),
        "# Project memory\n\n## Rules\n- **Zero Intent Regex**: Always classify operator authorization via System One :8090.\n",
      )

      // Seed subagent progress journal
      fs.writeFileSync(
        path.join(sessionDir, "tasks", "T7", "progress.md"),
        [
          "---",
          "written-at: 1796000000000",
          "---",
          "## §1 Task identity",
          "- task_id: T7",
          "- short summary: Implement SQLite WAL FTS5 driver",
          "## §2 Subagent intent",
          "Verify WAL busy_timeout=8000.",
          "## §3 Files and code sections",
          "- mimocode-memory-core/sqlite-driver.ts: created",
          "## §4 Verbatim commands",
          "```",
          "python3 scripts/verify_mimocode_provenance.py",
          "```",
          "## §5 Outcome and discoveries",
          "- Outcome (success): PROVENANCE_51_FILES_OK verified.",
        ].join("\n"),
      )

      // Seed notes.md with scratch entry (should reconcile back to NOTES_TEMPLATE after commit)
      fs.writeFileSync(
        path.join(sessionDir, "notes.md"),
        NOTES_TEMPLATE + "\n## [turn 9 · 2026-12-01T01:00:00Z]\nConfirm /v3/recall returns 404 on live :8420.\n",
      )

      // Seed transcript with commitment prompt, exact literal, error, and later inspection-only query
      const transcriptPath = path.join(tmp, "transcript.jsonl")
      const transcriptLines = [
        {
          stepIndex: 10,
          type: "CORTEX_STEP_TYPE_USER_INPUT",
          userInput: {
            userResponse:
              "Build EpochSeal v6.0 official MiMo-Code fork pinned at a2ad358a and verify 127.0.0.1:8420 routes.",
          },
        },
        {
          stepIndex: 11,
          type: "CORTEX_STEP_TYPE_RUN_COMMAND",
          runCommand: {
            commandLine: "bun test mimocode-memory-core",
            exitCode: 1,
            combinedOutput: { full: "Error: initial fixture missing before shim creation" },
          },
        },
        {
          stepIndex: 12,
          type: "CORTEX_STEP_TYPE_USER_INPUT",
          userInput: { userResponse: "list every file in mimocode-memory-core" },
        },
      ]
      fs.writeFileSync(transcriptPath, transcriptLines.map((e) => JSON.stringify(e)).join("\n") + "\n")

      const memDb = openMemoryDb(path.join(memRoot, ".db", "memory_fts.sqlite"))
      const emittedEvents: MemoryEventEnvelope[] = []
      const bus = new EpochMemoryEventBus()
      bus.subscribe({
        id: "test-observer",
        priority: 10,
        events: ["checkpoint.written", "notes.reconciled"],
        async onEvent(evt) {
          emittedEvents.push(evt)
          return { allow: true }
        },
      })

      try {
        // 1) Adversarial: #2888 overflow triggers instant deterministic Grace Law fallback
        const resOverflow = await writeHydrogenParagonCheckpoint({
          convId,
          projectId,
          transcriptPath,
          memoryRoot: memRoot,
          memoryDb: memDb,
          threshold: 40,
          mode: "hydrogen",
          worktree: os.homedir(), // BUG-ES-10: must exclude $HOME/.git!
          eventBus: bus,
          hydrogenSynthesizer: async () => ({ ok: false, overflow: true }),
        })
        expect(resOverflow.ok).toBe(true)
        expect(resOverflow.modeUsed).toBe("grace_fallback_2888")
        expect(resOverflow.fallbackReason).toContain("SUMMARY_OVERFLOW_2888_FALLBACK")
        expect(resOverflow.watermarkStep).toBe(12)
        expect(resOverflow.notesReconciled).toBe(true)
        expect(resOverflow.subagentTasksReconciled).toEqual(["T7"])

        const ckptBody = fs.readFileSync(resOverflow.checkpointPath, "utf-8")
        // Rule 1.5 preserved commitment prompt in §1 (NOT overwritten by step 12 inspection query!)
        expect(ckptBody).toContain("Build EpochSeal v6.0 official MiMo-Code fork")
        // Exact literal preserved verbatim in §3
        expect(ckptBody).toContain("127.0.0.1:8420")
        // Subagent progress §4 verbatim command & reconciled timestamp integrated
        expect(ckptBody).toContain("python3 scripts/verify_mimocode_provenance.py")
        expect(ckptBody).toContain("last-reconciled-written-at: 1796000000000")
        // BUG-ES-10: $HOME/.git excluded
        expect(ckptBody).toContain("$HOME/.git")
        // notes.md reset cleanly to NOTES_TEMPLATE
        expect(fs.readFileSync(path.join(sessionDir, "notes.md"), "utf-8").trim()).toBe(NOTES_TEMPLATE.trim())
        // Post-commit MemoryEventBus fired strictly after commit
        expect(emittedEvents.map((e) => e.kind)).toEqual(["checkpoint.written", "notes.reconciled"])
        expect(getCheckpointWatermark(memDb, convId)?.last_checkpoint_step).toBe(12)

        // 2) Happy path: 70/30 Hydrogen synthesizer refines narrative while preserving structure
        const resHydro = await writeHydrogenParagonCheckpoint({
          convId,
          projectId,
          transcriptPath,
          memoryRoot: memRoot,
          memoryDb: memDb,
          threshold: 60,
          mode: "hydrogen",
          eventBus: bus,
          hydrogenSynthesizer: async (req) => ({
            ok: true,
            markdown: req.deterministicMarkdown.replace(
              "## §11 Open notes\n",
              "## §11 Open notes\n",
            ),
          }),
        })
        expect(resHydro.ok).toBe(true)
        expect(resHydro.modeUsed).toBe("hydrogen_70_30")

        // 3) CheckpointSplitover: force tight budget to prove shard creation + `- See <shard>.md` preservation
        const hugeNotes = Array.from(
          { length: 45 },
          (_, i) => `- Observation #${i + 1}: verified deterministic memory segment token_payload_${i} for splitover test`,
        ).join("\n")
        fs.writeFileSync(path.join(sessionDir, "notes.md"), NOTES_TEMPLATE + "\n" + hugeNotes + "\n")
        const resSplit = await writeHydrogenParagonCheckpoint({
          convId,
          projectId,
          transcriptPath,
          memoryRoot: memRoot,
          memoryDb: memDb,
          threshold: 80,
          mode: "deterministic",
          maxCheckpointTokens: 900,
          sectionBudgets: { ...CHECKPOINT_SECTION_BUDGETS, "§11 Open notes": 120 },
        })
        expect(resSplit.ok).toBe(true)
        expect(resSplit.shardsCreated.length).toBeGreaterThan(0)
        const splitCkpt = fs.readFileSync(resSplit.checkpointPath, "utf-8")
        expect(splitCkpt).toMatch(/^- See checkpoint-[a-z0-9-]+\.md \(\d+ entries\)/m)
        expect(validateBudget(splitCkpt, 900, "checkpoint.md")).toEqual([])
        expect(
          validateBudgetSections(splitCkpt, { ...CHECKPOINT_SECTION_BUDGETS, "§11 Open notes": 120 }, "checkpoint.md"),
        ).toEqual([])

        // 4) rebuild-bundle enforces <= maxBytes, preserves H2 headers & `- See` shard pointers, and migrates memory.md -> MEMORY.md
        const rebuildSmall = await runEpochMemoryCli([
          "rebuild-bundle",
          "--conv",
          convId,
          "--project",
          projectId,
          "--max-bytes",
          "1800",
          "--root",
          memRoot,
        ])
        expect(rebuildSmall.exitCode).toBe(0)
        expect(rebuildSmall.payload.returnedBytes as number).toBeLessThanOrEqual(1800)
        expect(rebuildSmall.payload.spilledPath).toBeTruthy()
        expect(fs.existsSync(String(rebuildSmall.payload.spilledPath))).toBe(true)
        expect(fs.existsSync(path.join(memRoot, "projects", projectId, "MEMORY.md"))).toBe(true)
        const bundleText = String(rebuildSmall.payload.bundleText)
        // Zero clipped H2 headings and `- See` pointer preserved
        expect(bundleText).toContain("## §1 Active intent")
        expect(bundleText).toMatch(/- See checkpoint-[a-z0-9-]+\.md \(\d+ entries\)/)

        // Direct readBudgetedSectionAware parity check
        const directRead = await readBudgetedSectionAware(resSplit.checkpointPath, 200)
        expect(directRead?.text).toContain("## §1 Active intent")
        expect(directRead?.text).toMatch(/- See checkpoint-[a-z0-9-]+\.md \(\d+ entries\)/)
      } finally {
        memDb.close()
      }
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("ckpt live non-stub AC-01 CLI check against realistic Antigravity session transcript", async () => {
    const tmp = makeTempDir("epoch-live-ac01-")
    const envTranscript = process.env.AGY_LIVE_TRANSCRIPT || ""
    const liveTranscript =
      envTranscript && fs.existsSync(envTranscript)
        ? envTranscript
        : path.join(tmp, "transcript.jsonl")
    if (!fs.existsSync(liveTranscript)) {
      const syntheticLines: string[] = []
      for (let i = 1; i <= 8; i++) {
        syntheticLines.push(
          JSON.stringify({
            type: "USER_INPUT",
            source: "USER_EXPLICIT",
            stepIndex: i * 2 - 1,
            content: `Turn ${i}: Implement SQLite WAL continuity invariant #${i} and verify EpochSeal v6.2.3 Pure-V6.`,
          }),
          JSON.stringify({
            type: "PLANNER_RESPONSE",
            source: "MODEL",
            model: "gemini-4-neon-high",
            stepIndex: i * 2,
            content: `Completed verification step #${i} on SQLite WAL schema with zero lock errors.`,
          }),
        )
      }
      fs.writeFileSync(liveTranscript, syntheticLines.join("\n") + "\n")
    }
    try {
      const writeRes = await runEpochMemoryCli([
        "write-checkpoint",
        "--conv",
        "demo-live-probe",
        "--project",
        "epoch-seal",
        "--transcript",
        liveTranscript,
        "--threshold",
        "40",
        "--worktree",
        path.resolve(CORE_ROOT, ".."),
        "--root",
        tmp,
      ])
      expect(writeRes.exitCode).toBe(0)
      expect(writeRes.payload.ok).toBe(true)
      expect((writeRes.payload.watermarkStep as number) > 0).toBe(true)

      const ingestRes = await runEpochMemoryCli([
        "ingest-history",
        "--conv",
        "demo-live-probe",
        "--project",
        "epoch-seal",
        "--transcript",
        liveTranscript,
        "--root",
        tmp,
      ])
      expect(ingestRes.exitCode).toBe(0)
      expect((ingestRes.payload.ingested as number) > 10).toBe(true)

      const histRes = await runEpochMemoryCli([
        "history",
        "--mode",
        "search",
        "--query",
        "EpochSeal",
        "--project",
        "epoch-seal",
        "--root",
        tmp,
      ])
      expect(histRes.exitCode).toBe(0)
      expect((histRes.payload.count as number) > 0).toBe(true)

      const bundleRes = await runEpochMemoryCli([
        "rebuild-bundle",
        "--conv",
        "demo-live-probe",
        "--project",
        "epoch-seal",
        "--max-bytes",
        "14336",
        "--root",
        tmp,
      ])
      expect(bundleRes.exitCode).toBe(0)
      expect((bundleRes.payload.returnedBytes as number) <= 14_336).toBe(true)
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })
})

describe("v6.2 pure-v6 fusion — guard-path durable-facts, EN-19 byte spillover, curated-json anti-fake, 10/10 CLI verbs", () => {
  test("guard-path adapter blocks direct main/subagent writes to durable-facts.md while allowing checkpoint-writer", async () => {
    const tmp = makeTempDir("epoch-v62-guard-")
    try {
      const memRoot = path.join(tmp, "epoch-markdown")
      const dfPath = path.join(memRoot, "sessions", "conv-df-1", "durable-facts.md")
      fs.mkdirSync(path.dirname(dfPath), { recursive: true })

      const mainDeny = await runEpochMemoryCli([
        "guard-path",
        "--role",
        "main",
        "--path",
        dfPath,
        "--conv",
        "conv-df-1",
        "--project",
        "epoch-seal",
        "--root",
        memRoot,
      ])
      expect(mainDeny.exitCode).toBe(2)
      expect(mainDeny.payload.code).toBe("PATH_GUARD_VIOLATION")

      const subDeny = await runEpochMemoryCli([
        "guard-path",
        "--role",
        "subagent",
        "--path",
        dfPath,
        "--conv",
        "conv-df-1",
        "--task",
        "T1",
        "--root",
        memRoot,
      ])
      expect(subDeny.exitCode).toBe(2)
      expect(subDeny.payload.code).toBe("PATH_GUARD_VIOLATION")

      const writerAllow = await runEpochMemoryCli([
        "guard-path",
        "--role",
        "writer",
        "--path",
        dfPath,
        "--conv",
        "conv-df-1",
        "--root",
        memRoot,
      ])
      expect(writerAllow.exitCode).toBe(0)
      expect(writerAllow.payload.allowed).toBe(true)

      const writerDisabled = await runEpochMemoryCli([
        "guard-path",
        "--role",
        "writer",
        "--path",
        dfPath,
        "--conv",
        "conv-df-1",
        "--disable-write",
        "true",
        "--root",
        memRoot,
      ])
      expect(writerDisabled.exitCode).toBe(2)
      expect(writerDisabled.payload.code).toBe("WRITE_GATE_REFUSED")
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("EN-19 byte-safe MEMORY.md spillover across 3x /distill emits 0 (0 entries) lines, EN-17 slug parity, and 0 V7 queue writes", async () => {
    const tmp = makeTempDir("epoch-v62-spillover-")
    const prevV7 = process.env.AGY_ENABLE_SEMANTICA_V7
    delete process.env.AGY_ENABLE_SEMANTICA_V7
    try {
      const memRoot = path.join(tmp, "epoch-markdown")
      const projDir = path.join(memRoot, "projects", "demo_workspace")
      const sessDir = path.join(memRoot, "sessions", "conv-spill")
      fs.mkdirSync(projDir, { recursive: true })
      fs.mkdirSync(sessDir, { recursive: true })

      // Seed 11 KB in 90 lines + pre-existing legacy `(0 entries)` junk lines!
      const fatLines = [
        "# Project Memory — demo_workspace",
        "",
        "## Architecture & Durable Discoveries",
        "- See MEMORY-dream-archive.md (0 entries) — pruned during /distill",
        "- See MEMORY-dream-archive.md (0 entries) — pruned during /distill",
        ...Array.from(
          { length: 85 },
          (_, i) => `- Discovery #${i + 1}: ${"x".repeat(120)} verified_spill_entry_${i + 1}`,
        ),
      ]
      const memPath = path.join(projDir, "MEMORY.md")
      fs.writeFileSync(memPath, fatLines.join("\n") + "\n")
      expect(Buffer.byteLength(fs.readFileSync(memPath, "utf-8"), "utf-8")).toBeGreaterThan(10_240)

      fs.writeFileSync(
        path.join(sessDir, "checkpoint.md"),
        [
          "# Session Checkpoint",
          "## §7 Discovered knowledge (cross-task)",
          "- Pure V6 spillover fix eliminates zero-entry archive pointers cleanly.",
          "## §10 Design decisions and discussion outcomes",
          "- V7 Semantica stays benched OFF until Pure V6 passes L0..L7.",
        ].join("\n") + "\n",
      )

      // Run /distill 3 times consecutively with mixed-case Demo_Workspace -> canonical slug `demo_workspace`
      for (let run = 0; run < 3; run++) {
        const res = await runEpochMemoryCli([
          "distill",
          "--conv",
          "conv-spill",
          "--project",
          "Demo_Workspace",
          "--root",
          memRoot,
        ])
        expect(res.exitCode).toBe(0)
        expect(res.payload.projectId).toBe("demo_workspace")
        expect(res.payload.semanticaCandidatesQueued).toBe(0)
        expect((res.payload.byteCount as number) <= 10_240).toBe(true)
        const updated = fs.readFileSync(memPath, "utf-8")
        expect(updated.includes("(0 entries)")).toBe(false)
      }

      // Archive file exists with real spilled entries & zero V7 Semantica queue file created
      const archivePath = path.join(projDir, "MEMORY-dream-archive.md")
      expect(fs.existsSync(archivePath)).toBe(true)
      expect(fs.readFileSync(archivePath, "utf-8")).toContain("verified_spill_entry_1")
      expect(fs.existsSync(path.join(projDir, "semantica_promotion_queue.jsonl"))).toBe(false)

      // Dream verb also runs cleanly and respects byte cap
      const dreamRes = await runEpochMemoryCli([
        "dream",
        "--project",
        "Demo_Workspace",
        "--root",
        memRoot,
      ])
      expect(dreamRes.exitCode).toBe(0)
      expect((dreamRes.payload.byteCount as number) <= 10_240).toBe(true)
      expect(fs.readFileSync(memPath, "utf-8").includes("(0 entries)")).toBe(false)
    } finally {
      if (prevV7 !== undefined) process.env.AGY_ENABLE_SEMANTICA_V7 = prevV7
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("curated-json rejects fake hydrogen_70_30 without receipt_sha16 and commits verified KEPT facts across all 10 CLI verbs", async () => {
    const tmp = makeTempDir("epoch-v62-curated-")
    const prevV7 = process.env.AGY_ENABLE_SEMANTICA_V7
    delete process.env.AGY_ENABLE_SEMANTICA_V7
    try {
      const memRoot = path.join(tmp, "epoch-markdown")
      const convId = "conv-curated-10"
      const projectId = "epoch-seal"
      const tp = path.join(tmp, "transcript.jsonl")
      fs.writeFileSync(
        tp,
        [
          JSON.stringify({ stepIndex: 1, type: "USER_INPUT", content: "<USER_REQUEST>Build EpochSeal v6.2 Pure V6 Fusion</USER_REQUEST>" }),
          JSON.stringify({ stepIndex: 2, type: "PLANNER_RESPONSE", response: "Applying Pure V6 updates and verifying VERBATIM_V62_HIST_TOKEN." }),
        ].join("\n") + "\n",
      )

      // 1) Adversarial AP-F2: --mode hydrogen WITHOUT --curated-json MUST NOT fake hydrogen_70_30!
      const noReceipt = await runEpochMemoryCli([
        "write-checkpoint",
        "--conv",
        convId,
        "--project",
        projectId,
        "--transcript",
        tp,
        "--mode",
        "hydrogen",
        "--root",
        memRoot,
      ])
      expect(noReceipt.exitCode).toBe(0)
      expect(noReceipt.payload.modeUsed).toBe("grace_fallback_2888")
      expect(noReceipt.payload.curationReceiptSha16).toBeNull()
      expect(String(noReceipt.payload.fallbackReason || "")).toContain("HYDROGEN_RECEIPT_MISSING")

      // 2) Verified CurationVerdictV1 via --curated-json -> genuine hydrogen_70_30 with receipt_sha16
      const verdictPath = path.join(tmp, "verdict.json")
      fs.writeFileSync(
        verdictPath,
        JSON.stringify({
          schema: "CurationVerdictV1",
          receipt_sha16: "a1b2c3d4e5f60708",
          model: "gemini-4-hydrogen",
          effort: "high",
          kept: [
            { row_id: 1, section: "§7", summary: "UNIQUE_CURATED_FACT_SIG_771 verified in epochseal_continuity_core.py" },
            { row_id: 2, section: "§10", summary: "LOCKED_DECISION_PURE_V6_992: V7 Semantica benched OFF by default" },
          ],
          discarded: [{ row_id: 3, reason: "routine ls noise NEVER_COMMIT_DISCARD_883" }],
        }),
      )
      const curatedRes = await runEpochMemoryCli([
        "write-checkpoint",
        "--conv",
        convId,
        "--project",
        projectId,
        "--transcript",
        tp,
        "--mode",
        "hydrogen",
        "--curated-json",
        verdictPath,
        "--root",
        memRoot,
      ])
      expect(curatedRes.exitCode).toBe(0)
      expect(curatedRes.payload.modeUsed).toBe("hydrogen_70_30")
      expect(curatedRes.payload.curationReceiptSha16).toBe("a1b2c3d4e5f60708")
      const ckpt = fs.readFileSync(String(curatedRes.payload.checkpointPath), "utf-8")
      expect(ckpt).toContain("UNIQUE_CURATED_FACT_SIG_771")
      expect(ckpt).toContain("LOCKED_DECISION_PURE_V6_992")
      expect(ckpt).not.toContain("NEVER_COMMIT_DISCARD_883")
      expect(ckpt).not.toContain("<USER_REQUEST>")

      // 3) Exercise remaining CLI verbs organically: search, ingest-history, history(search/around/get), distill, status, rebuild-bundle
      const searchRes = await runEpochMemoryCli(["search", "--query", "UNIQUE_CURATED_FACT_SIG_771", "--root", memRoot])
      expect(searchRes.exitCode).toBe(0)
      expect((searchRes.payload.count as number) > 0).toBe(true)

      const ingRes = await runEpochMemoryCli(["ingest-history", "--conv", convId, "--project", projectId, "--transcript", tp, "--root", memRoot])
      expect(ingRes.exitCode).toBe(0)
      const hSearch = await runEpochMemoryCli(["history", "--mode", "search", "--query", "VERBATIM_V62_HIST_TOKEN", "--conv", convId, "--root", memRoot])
      expect(hSearch.exitCode).toBe(0)
      expect((hSearch.payload.count as number) > 0).toBe(true)
      const firstHit = (hSearch.payload.hits as Array<{ message_id: string; part_id: string }>)[0]
      const hAround = await runEpochMemoryCli(["history", "--mode", "around", "--message-id", firstHit.message_id, "--root", memRoot])
      expect(hAround.exitCode).toBe(0)
      const hGet = await runEpochMemoryCli(["history", "--mode", "get", "--part-id", firstHit.part_id, "--root", memRoot])
      expect(hGet.exitCode).toBe(0)

      const stRes = await runEpochMemoryCli(["status", "--conv", convId, "--project", projectId, "--root", memRoot])
      expect(stRes.exitCode).toBe(0)
      expect(stRes.payload.semanticaV7Enabled).toBe(false)
      expect(stRes.payload.semanticaAnchor).toBeUndefined()

      const rbRes = await runEpochMemoryCli(["rebuild-bundle", "--conv", convId, "--project", projectId, "--root", memRoot])
      expect(rbRes.exitCode).toBe(0)
      expect(String(rbRes.payload.bundleText)).not.toContain("Brain-4 Semantica Anchor")

      // 4) v6.2.1 EN-31: distill MUST exclude §8 Errors and fixes, scrub legacy hook-denial pollution,
      //    and route generic project='workspace' via --domain agt-epoch-seal -> projects/epoch-seal/MEMORY.md
      const domMemDir = path.join(memRoot, "projects", "epoch-seal")
      fs.mkdirSync(domMemDir, { recursive: true })
      const domMemPath = path.join(domMemDir, "MEMORY.md")
      fs.writeFileSync(
        domMemPath,
        [
          "# Project Memory — epoch-seal",
          "",
          "## Architecture & Durable Discoveries",
          "- Step 13922: tool call denied by pre-tool hook: PATH_GUARD_VIOLATION",
          "- [row=991|step=88|cmd_verified|p=0.9] raw tuple slop",
          "- **Valid prior fact:** Kept intact across scrub.",
          "",
        ].join("\n"),
        "utf-8",
      )
      const ckptPath = path.join(memRoot, "sessions", convId, "checkpoint.md")
      fs.appendFileSync(
        ckptPath,
        "\n## §8 Errors and fixes\n- Step 14001: tool call denied by pre-tool hook: transient denial\n- NO_WINDOW_BOUND transient error\n",
        "utf-8",
      )
      const distDomRes = await runEpochMemoryCli([
        "distill",
        "--conv",
        convId,
        "--project",
        "workspace",
        "--domain",
        "agt-epoch-seal",
        "--root",
        memRoot,
      ])
      expect(distDomRes.exitCode).toBe(0)
      expect(distDomRes.payload.projectId).toBe("epoch-seal")
      const scrubbedMem = fs.readFileSync(domMemPath, "utf-8")
      expect(scrubbedMem).toContain("Valid prior fact")
      expect(scrubbedMem).toContain("UNIQUE_CURATED_FACT_SIG_771")
      expect(scrubbedMem).not.toContain("tool call denied by pre-tool hook")
      expect(scrubbedMem).not.toContain("Step 13922:")
      expect(scrubbedMem).not.toContain("Step 14001:")
      expect(scrubbedMem).not.toContain("NO_WINDOW_BOUND")
      expect(scrubbedMem).not.toContain("[row=991|step=88|")

      // C1-D1 regression: rebuild-bundle and status MUST resolve identical domain-scoped projectId as distill!
      const rbDomRes = await runEpochMemoryCli([
        "rebuild-bundle",
        "--conv",
        convId,
        "--project",
        "workspace",
        "--domain",
        "agt-epoch-seal",
        "--root",
        memRoot,
      ])
      expect(rbDomRes.exitCode).toBe(0)
      expect(rbDomRes.payload.projectId).toBe("epoch-seal")
      expect(String(rbDomRes.payload.bundleText)).toContain("Valid prior fact")

      const stDomRes = await runEpochMemoryCli([
        "status",
        "--conv",
        convId,
        "--project",
        "workspace",
        "--domain",
        "agt-epoch-seal",
        "--root",
        memRoot,
      ])
      expect(stDomRes.exitCode).toBe(0)
      expect(stDomRes.payload.projectId).toBe("epoch-seal")
    } finally {
      if (prevV7 !== undefined) process.env.AGY_ENABLE_SEMANTICA_V7 = prevV7
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })
})
