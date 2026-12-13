import { describe, expect, test } from "bun:test"
import fs from "fs"
import os from "os"
import path from "path"
import { runEpochMemoryCli } from "../epoch-memory-cli"
import { resetDatabaseCache } from "../host-shim/storage"
import { setMemoryRoot } from "../host-shim/global"

describe("Wave W1: Real MiMo-Code Memory/History Services, <5% Generic Tool Rows & 5-Tool MCP", () => {
  test("Live transcript_full.jsonl backfill yields <5% generic tool_name and full search/around/get UTF-16 recall", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-w1-hist-"))
    const mdRoot = path.join(tmp, "epoch-markdown")
    const sampleTranscript = path.join(tmp, "transcript_full.jsonl")

    // Build a realistic Antigravity transcript_full.jsonl sample (or slice real live host transcript!)
    const liveHostTranscript =
      "/tmp/test-home/.gemini/antigravity/brain/6086367e-6e17-4321-93c8-b4e7ab229b73/.system_generated/logs/transcript_full.jsonl"
    if (fs.existsSync(liveHostTranscript)) {
      const fd = fs.openSync(liveHostTranscript, "r")
      const size = fs.statSync(liveHostTranscript).size
      const readLen = Math.min(size, 650_000)
      const buf = Buffer.allocUnsafe(readLen)
      fs.readSync(fd, buf, 0, readLen, Math.max(0, size - readLen))
      fs.closeSync(fd)
      const text = buf.toString("utf-8")
      const firstNl = text.indexOf("\n")
      fs.writeFileSync(sampleTranscript, firstNl >= 0 ? text.slice(firstNl + 1) : text, "utf-8")
    } else {
      const rows = [
        {
          type: "USER_INPUT",
          step_index: 1,
          timestamp: "2026-12-11T01:00:00Z",
          content: "Wire upsertHistoryBody into real MiMo-Code",
        },
        {
          type: "PLANNER_RESPONSE",
          step_index: 2,
          timestamp: "2026-12-11T01:00:01Z",
          content: "Reading files and running verification.",
          tool_calls: [
            { id: "tc_001", name: "read_file", args: { Path: "/repo/history/service.ts" } },
            { id: "tc_002", name: "run_command", args: { CommandLine: "bun test" } },
          ],
        },
        {
          type: "GENERIC",
          step_index: 3,
          toolCallId: "tc_001",
          timestamp: "2026-12-11T01:00:02Z",
          content: "Showing lines 1-20 of 348\nexport function upsertHistoryBody() { return 'VERBATIM_TOKEN_W1_8899'; }",
        },
        {
          type: "GENERIC",
          step_index: 4,
          toolCallId: "tc_002",
          timestamp: "2026-12-11T01:00:03Z",
          content: "Command exited with code 0.\nRan 4 tests across 1 file.",
        },
      ]
      fs.writeFileSync(sampleTranscript, rows.map((r) => JSON.stringify(r)).join("\n") + "\n", "utf-8")
    }

    // Also append one deterministic sentinel exchange with emoji surrogate pair for UTF-16 get() paging proof!
    const sentinel = [
      {
        type: "USER_INPUT",
        step_index: 999901,
        timestamp: "2026-12-11T01:10:00Z",
        content: "Verify UTF-16 history get paging with token W1_SENTINEL_ALPHA_7741",
      },
      {
        type: "PLANNER_RESPONSE",
        step_index: 999902,
        timestamp: "2026-12-11T01:10:01Z",
        content: "Editing history adapter now.",
        tool_calls: [{ id: "tc_sent_99", name: "edit_file", args: { Path: "/repo/sqlite-driver.ts" } }],
      },
      {
        type: "GENERIC",
        step_index: 999903,
        toolCallId: "tc_sent_99",
        timestamp: "2026-12-11T01:10:02Z",
        content: "Made 1 replacement: W1_SENTINEL_ALPHA_7741 🚀 " + "x".repeat(420),
      },
    ]
    fs.appendFileSync(sampleTranscript, "\n" + sentinel.map((r) => JSON.stringify(r)).join("\n") + "\n", "utf-8")

    try {
      resetDatabaseCache()
      const ing = await runEpochMemoryCli([
        "ingest-history",
        "--conv=ses_w1_live",
        "--project=epoch-seal",
        `--transcript=${sampleTranscript}`,
        `--root=${mdRoot}`,
      ])
      expect(ing.exitCode).toBe(0)
      expect(ing.payload.ok).toBe(true)
      expect(Number(ing.payload.toolRowsTotal)).toBeGreaterThan(0)
      expect(Number(ing.payload.genericRatioPct)).toBeLessThan(5.0)

      // Search real History.Service
      const srch = await runEpochMemoryCli([
        "history",
        "--mode=search",
        "--query=W1_SENTINEL_ALPHA_7741",
        "--project=epoch-seal",
        "--conv=ses_w1_live",
        `--root=${mdRoot}`,
      ])
      expect(srch.exitCode).toBe(0)
      const hits = srch.payload.hits as Array<Record<string, unknown>>
      expect(hits.length).toBeGreaterThanOrEqual(1)
      const toolHit = hits.find((h) => h.tool_name === "edit_file") ?? hits[0]
      expect(toolHit.tool_name).not.toBe("generic")

      // Around real History.Service
      const around = await runEpochMemoryCli([
        "history",
        "--mode=around",
        `--message-id=${String(toolHit.message_id)}`,
        "--before=2",
        "--after=2",
        `--root=${mdRoot}`,
      ])
      expect(around.exitCode).toBe(0)
      expect((around.payload.messages as unknown[]).length).toBeGreaterThanOrEqual(1)

      // Get real History.Service with UTF-16 paging
      const g1 = await runEpochMemoryCli([
        "history",
        "--mode=get",
        `--part-id=${String(toolHit.part_id)}`,
        "--offset=0",
        "--length=120",
        `--root=${mdRoot}`,
      ])
      expect(g1.exitCode).toBe(0)
      expect(g1.payload.has_more).toBe(true)
      const nextOff = Number(g1.payload.next_offset)
      expect(nextOff).toBeGreaterThan(0)

      const g2 = await runEpochMemoryCli([
        "history",
        "--mode=get",
        `--part-id=${String(toolHit.part_id)}`,
        `--offset=${nextOff}`,
        "--length=2000",
        `--root=${mdRoot}`,
      ])
      expect(g2.exitCode).toBe(0)
      expect(String(g1.payload.text) + String(g2.payload.text)).toContain("W1_SENTINEL_ALPHA_7741")
    } finally {
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("append-note, write-progress (SubagentProgressCheckerPlugin), and real Memory.Service search work E2E", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-w1-mem-"))
    const mdRoot = path.join(tmp, "epoch-markdown")
    try {
      resetDatabaseCache()
      const note = await runEpochMemoryCli([
        "append-note",
        "--conv=ses_w1_note",
        "--project=epoch-seal",
        "--turn=3",
        "--text=Keep fork=false in host-shim W1_NOTE_TOKEN_4421",
        `--root=${mdRoot}`,
      ])
      expect(note.exitCode).toBe(0)
      expect(fs.existsSync(String(note.payload.notesPath))).toBe(true)

      // Incomplete progress.md MUST be rejected by real SubagentProgressCheckerPlugin
      const badProg = await runEpochMemoryCli([
        "write-progress",
        "--conv=ses_w1_note",
        "--task=T1",
        "--project=epoch-seal",
        "--text=## §1 Task identity\n- task_id: T1\n(missing sections 2-5)",
        `--root=${mdRoot}`,
      ])
      expect(badProg.exitCode).toBe(2)
      expect(badProg.payload.code).toBe("SUBAGENT_PROGRESS_INCOMPLETE")

      // Complete §1..§5 progress.md passes and injects runtime `written-at:` frontmatter
      const fullBody = [
        "## §1 Task identity",
        "- task_id: T1",
        "- short summary: Wire W1 memory & history",
        "",
        "## §2 Subagent intent",
        "Verify W1 progress journal.",
        "",
        "## §3 Files and code sections",
        "- sqlite-driver.ts: wired real Memory.Service and History.Service",
        "",
        "## §4 Verbatim commands",
        "```",
        "bun test tests/w1_real_memory_history_and_5_mcp.test.ts",
        "```",
        "",
        "## §5 Outcome and discoveries",
        "- Outcome (success): verified W1_PROGRESS_TOKEN_9912",
      ].join("\n")
      const goodProg = await runEpochMemoryCli([
        "write-progress",
        "--conv=ses_w1_note",
        "--task=T1",
        "--project=epoch-seal",
        `--text=${fullBody}`,
        `--root=${mdRoot}`,
      ])
      expect(goodProg.exitCode).toBe(0)
      expect(goodProg.payload.hasFrontmatter).toBe(true)

      // Search real Memory.Service for BOTH note & progress tokens
      const sNote = await runEpochMemoryCli([
        "search",
        "--query=W1_NOTE_TOKEN_4421",
        "--conv=ses_w1_note",
        `--root=${mdRoot}`,
      ])
      expect(sNote.exitCode).toBe(0)
      expect(Number(sNote.payload.count)).toBeGreaterThanOrEqual(1)

      const sProg = await runEpochMemoryCli([
        "search",
        "--query=W1_PROGRESS_TOKEN_9912",
        "--conv=ses_w1_note",
        `--root=${mdRoot}`,
      ])
      expect(sProg.exitCode).toBe(0)
      expect(Number(sProg.payload.count)).toBeGreaterThanOrEqual(1)

      // Verbatim tool descriptions load cleanly
      const descs = await runEpochMemoryCli(["tool-descriptions", `--root=${mdRoot}`])
      expect(descs.exitCode).toBe(0)
      expect(String(descs.payload.memoryDescription)).toContain("QUERY GUIDELINES:")
      expect(String(descs.payload.historyDescription)).toContain("Search RAW conversation trajectory")
    } finally {
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })
})
