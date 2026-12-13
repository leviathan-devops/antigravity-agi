import { describe, expect, test } from "bun:test"
import fs from "fs"
import os from "os"
import path from "path"
import { runEpochMemoryCli } from "../epoch-memory-cli"
import { setMemoryRoot } from "../host-shim/global"
import { resetDatabaseCache, Database, MessageV2, eq } from "../host-shim/storage"
import { Config } from "../host-shim/config"
import { Session } from "../host-shim/actor-spawn"
import { SessionTable, MessageTable, PartTable, SessionID, MessageID, PartID, ProjectID } from "../host-shim/schemas"
import { isMemoryWriteEnabled } from "../memory/write-gate"
import { CHECKPOINT_TEMPLATE, NOTES_TEMPLATE } from "../session/checkpoint-templates"
import { syncTranscriptToTrajectoryDb } from "../host-shim/transcript-sync"
import { ingestTranscriptToHistoryDb } from "../sqlite-driver"
import { createProductionEventBus, buildMemoryEventEnvelope } from "../memory-event-bus"
import { Effect } from "effect"

function makeValidCkpt(intent: string, topic = "Zero-trust regression test"): string {
  const sections: Record<string, string> = {
    "## §1 Active intent": `> "${intent}"`,
    "## §2 Next concrete action": "Verify post-watermark delta progression.",
    "## §3 Directives (this session)": "- Keep all 46 upstream files unmodified.",
    "## §4 Task tree": "(none)",
    "## §5 Current work": "### Execution context\nVerified incremental delta window.",
    "## §6 Files and code sections": "- `host-shim/transcript-sync.ts`: sets assistant finish field.",
    "## §7 Discovered knowledge (cross-task)": "### Discovered\n- Real delta watermark\n  Why: Prevents Step-0 replay.\n  How to apply: Set finish on assistant turns and await settlement watcher.",
    "## §8 Errors and fixes": "### Dead ends\n(none)",
    "## §9 Live resources": "### Live resources\n- branch: main\n### Session metadata\n- mode: acp_70_30",
    "## §10 Design decisions and discussion outcomes": "- **Real boundary**: computeBoundary requires assistant finish != undefined.",
    "## §11 Open notes": "(none)",
  }
  const lines = CHECKPOINT_TEMPLATE.split("\n")
  const out: string[] = [`Topic: ${topic}`, ""]
  let activeBody: string | null = null
  for (const ln of lines) {
    out.push(ln)
    const hit = Object.entries(sections).find(([h]) => ln.trim().startsWith(h))
    if (hit) activeBody = hit[1]
    else if (activeBody && ln.trim().startsWith("_") && ln.trim().endsWith("_")) {
      out.push(activeBody)
      activeBody = null
    }
  }
  return out.join("\n").trimEnd() + "\n"
}

function writePromptCapturingAcpHarness(scriptPath: string, promptLogPath: string): void {
  const py = `#!/usr/bin/env python3
import json, pathlib, re, sys

prompt_log = pathlib.Path(${JSON.stringify(promptLogPath)})
sid = "acp_ses_zt_reg"
VALID_CKPT = ${JSON.stringify(makeValidCkpt("Verify incremental delta without Step-0 replay."))}
NOTES_TMPL = ${JSON.stringify(NOTES_TEMPLATE)}

def extract_path(prompt_text, key):
    m = re.search(rf"{key}\\s*=\\s*(\\S+)", prompt_text)
    return m.group(1).strip() if m else ""

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    mid = req.get("id")
    method = req.get("method")
    params = req.get("params") or {}
    if method == "initialize":
        res = {"protocolVersion": 1, "agentCapabilities": {}}
    elif method == "session/new":
        res = {"sessionId": sid}
    elif method == "session/set_model":
        res = {"ok": True}
    elif method == "session/prompt":
        text = "".join(p.get("text", "") for p in (params.get("prompt") or []) if isinstance(p, dict))
        with prompt_log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"prompt": text}) + "\\n")
        ckpt_p = extract_path(text, "CHECKPOINT_PATH")
        notes_p = extract_path(text, "NOTES_PATH")
        call_num = sum(1 for _ in prompt_log.read_text(encoding="utf-8").splitlines() if _.strip())
        if ckpt_p:
            updated = VALID_CKPT.replace("- Real delta watermark", f"- Real delta watermark pass {call_num}")
            pathlib.Path(ckpt_p).write_text(updated, encoding="utf-8")
        if notes_p and pathlib.Path(notes_p).exists():
            pathlib.Path(notes_p).write_text(NOTES_TMPL, encoding="utf-8")
        res = {"stopReason": "end_turn", "usage": {"cachedReadTokens": 12000}}
    elif method == "session/close":
        res = {"closed": True}
    else:
        res = {}
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}) + "\\n")
    sys.stdout.flush()
`
  fs.writeFileSync(scriptPath, py, { mode: 0o755 })
}

describe("Zero-Trust Audit Bug Closures (BUG-1..BUG-7)", () => {
  test("BUG-1a + BUG-1b + BUG-1d + BUG-2: long >250-step session computes real watermark, persists last_checkpoint_message_id, advances watermarkStep > 200, and never replays Step 0 on Pass 2", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-zt-bug1-"))
    const prevBin = process.env.AGY_CLI_BIN
    const prevState = process.env.AGY_STATE_DIR
    const prevTdai = process.env.AGY_DISABLE_TDAI_HTTP
    try {
      const mdRoot = path.join(tmp, "epoch-markdown")
      const stateDir = path.join(tmp, "state")
      const harness = path.join(tmp, "zt_acp_harness.py")
      const promptLog = path.join(tmp, "captured_prompts.jsonl")
      writePromptCapturingAcpHarness(harness, promptLog)

      process.env.AGY_CLI_BIN = harness
      process.env.AGY_STATE_DIR = stateDir
      process.env.AGY_DISABLE_TDAI_HTTP = "1"
      setMemoryRoot(mdRoot)
      resetDatabaseCache()

      const convId = "conv-zt-long-session-01"
      const projectId = "epoch-seal"
      const tp = path.join(tmp, "transcript.jsonl")
      const baseTs = Date.now() - 86_400_000 * 10
      const lines: string[] = [
        JSON.stringify({
          step_index: 0,
          type: "USER_INPUT",
          timestamp: baseTs,
          content: "<USER_REQUEST>/antigravity-guide OLD_STEP_0_REPLAY_CANARY</USER_REQUEST>",
        }),
        JSON.stringify({
          step_index: 1,
          type: "PLANNER_RESPONSE",
          timestamp: baseTs + 1000,
          content: "Answered old step 0 guide.",
        }),
      ]
      // Generate 250 steps of real conversation (enough tokens so computeBoundary lands near the end, NOT step 0!)
      for (let i = 2; i < 252; i += 2) {
        const isTarget = i === 240
        lines.push(
          JSON.stringify({
            step_index: i,
            type: "USER_INPUT",
            timestamp: baseTs + i * 1000,
            content: isTarget
              ? "<USER_REQUEST>CURRENT_TURN_240_GOAL_CANARY: fix watermark progression and verify delta window.</USER_REQUEST>"
              : `Turn ${i} user request with concrete context payload ` + "x".repeat(600),
          }),
        )
        lines.push(
          JSON.stringify({
            step_index: i + 1,
            type: "PLANNER_RESPONSE",
            timestamp: baseTs + (i + 1) * 1000,
            content: `Turn ${i + 1} assistant execution result ` + "y".repeat(600),
          }),
        )
      }
      fs.writeFileSync(tp, lines.join("\n") + "\n")

      // Pass 1
      const r1 = await runEpochMemoryCli([
        "run-checkpoint",
        "--conv", convId,
        "--project", projectId,
        "--transcript", tp,
        "--threshold", "40",
        "--root", mdRoot,
      ])
      expect(r1.exitCode).toBe(0)
      expect(r1.payload.modeUsed).toBe("acp_70_30")
      // BUG-2: watermarkStep must reflect real step index (>= 250), NOT be capped at 200!
      expect(Number(r1.payload.watermarkStep)).toBeGreaterThanOrEqual(250)

      // BUG-1b: SessionTable.last_checkpoint_message_id MUST be persisted (NON-NULL) and NOT Step 0!
      const sRow1 = Database.use((db) =>
        db.select().from(SessionTable).where(eq(SessionTable.id, SessionID.make(convId))).get(),
      )
      expect(sRow1?.last_checkpoint_message_id).toBeTruthy()
      expect(String(sRow1?.last_checkpoint_message_id)).not.toMatch(/_0000000$/)

      // BUG-1d: Session.get() must expose contextWatermark matching last_checkpoint_message_id
      const sInfo1 = await Effect.runPromise(
        Effect.gen(function* () {
          const svc = yield* Session.Service
          return yield* svc.get(SessionID.make(convId))
        }).pipe(Effect.provide(Session.defaultLayer)),
      )
      expect(sInfo1.contextWatermark).toBe(sRow1?.last_checkpoint_message_id)

      // Pass 1 prompt must NOT have Step 0 as the watermark messageID
      const captured1 = fs.readFileSync(promptLog, "utf-8").trim().split("\n").map((l) => JSON.parse(l).prompt as string)
      expect(captured1.length).toBeGreaterThanOrEqual(1)
      expect(captured1[0]).not.toMatch(/Watermark messageID:\s*msg_[a-f0-9]+_0000000\b/)

      // Append 30 more substantial turns (steps 252..311) so boundary moves strictly past wm1!
      const extraLines: string[] = []
      for (let i = 252; i < 312; i += 2) {
        extraLines.push(
          JSON.stringify({
            step_index: i,
            type: "USER_INPUT",
            timestamp: baseTs + i * 1000,
            content: i === 260
              ? "<USER_REQUEST>FOLLOWUP_TURN_260_CANARY: verify Pass 2 delta excludes Step 0.</USER_REQUEST>"
              : `Followup turn ${i} ` + "z".repeat(700),
          }),
        )
        extraLines.push(
          JSON.stringify({
            step_index: i + 1,
            type: "PLANNER_RESPONSE",
            timestamp: baseTs + (i + 1) * 1000,
            content: `Followup assistant response ${i + 1} ` + "w".repeat(700),
          }),
        )
      }
      fs.appendFileSync(tp, extraLines.join("\n") + "\n")

      // Pass 2
      const r2 = await runEpochMemoryCli([
        "run-checkpoint",
        "--conv", convId,
        "--project", projectId,
        "--transcript", tp,
        "--threshold", "60",
        "--root", mdRoot,
      ])
      expect(r2.exitCode).toBe(0)
      expect(r2.payload.modeUsed).toBe("acp_70_30")
      expect(Number(r2.payload.watermarkStep)).toBeGreaterThanOrEqual(310)

      const sRow2 = Database.use((db) =>
        db.select().from(SessionTable).where(eq(SessionTable.id, SessionID.make(convId))).get(),
      )
      expect(sRow2?.last_checkpoint_message_id).toBeTruthy()
      expect(String(sRow2?.last_checkpoint_message_id) > String(sRow1?.last_checkpoint_message_id)).toBe(true)

      // Pass 2 prompt MUST contain FOLLOWUP_TURN_260_CANARY and MUST NOT replay OLD_STEP_0_REPLAY_CANARY!
      const capturedAll = fs.readFileSync(promptLog, "utf-8").trim().split("\n").map((l) => JSON.parse(l).prompt as string)
      const pass2Prompt = capturedAll[capturedAll.length - 1]
      expect(pass2Prompt).toContain("FOLLOWUP_TURN_260_CANARY")
      expect(pass2Prompt).not.toContain("OLD_STEP_0_REPLAY_CANARY")
    } finally {
      if (prevBin === undefined) delete process.env.AGY_CLI_BIN
      else process.env.AGY_CLI_BIN = prevBin
      if (prevState === undefined) delete process.env.AGY_STATE_DIR
      else process.env.AGY_STATE_DIR = prevState
      if (prevTdai === undefined) delete process.env.AGY_DISABLE_TDAI_HTTP
      else process.env.AGY_DISABLE_TDAI_HTTP = prevTdai
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("BUG-1a backfill: legacy assistant rows with NULL finish are healed automatically on DB open", () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-zt-backfill-"))
    try {
      const mdRoot = path.join(tmp, "epoch-markdown")
      setMemoryRoot(mdRoot)
      resetDatabaseCache()

      const sid = SessionID.make("conv-zt-legacy-finish")
      const now = Date.now()
      Database.use((db) => {
        db.insert(SessionTable)
          .values({
            id: sid,
            project_id: ProjectID.make("epoch-seal"),
            parent_id: null,
            title: "legacy",
            directory: tmp,
            last_checkpoint_message_id: null,
            time_created: now,
            time_updated: now,
          })
          .run()
        // Insert a legacy assistant message with NO `finish` key in JSON
        db.insert(MessageTable)
          .values({
            id: MessageID.make("msg_legacy_0000001"),
            session_id: sid,
            agent_id: "main",
            time_created: now + 1,
            data: { id: "msg_legacy_0000001", sessionID: sid, role: "assistant", time: { created: now + 1 } },
          })
          .run()
      })

      // Force reopen -> initSchema must heal legacy NULL finish on assistant messages
      resetDatabaseCache()
      const msgs = MessageV2.page({ sessionID: sid, agentID: "main", limit: 10 }).items
      expect(msgs.length).toBe(1)
      expect((msgs[0].info as { finish?: string }).finish).toBeTruthy()
    } finally {
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("BUG-1c: MessageV2.stream yields newest-first (DESC) as required by upstream conversationAfter", () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-zt-stream-"))
    try {
      const mdRoot = path.join(tmp, "epoch-markdown")
      setMemoryRoot(mdRoot)
      resetDatabaseCache()

      const sid = SessionID.make("conv-zt-stream")
      const now = Date.now()
      Database.use((db) => {
        for (let i = 1; i <= 5; i++) {
          const mid = MessageID.make(`msg_st_${String(i).padStart(7, "0")}`)
          db.insert(MessageTable)
            .values({
              id: mid,
              session_id: sid,
              agent_id: "main",
              time_created: now + i * 100,
              data: { id: mid, sessionID: sid, role: i % 2 === 1 ? "user" : "assistant", finish: i % 2 === 0 ? "stop" : undefined, time: { created: now + i * 100 } },
            })
            .run()
        }
      })

      const streamedIds = [...MessageV2.stream(sid, { agentID: "main" })].map((m) => m.info.id)
      expect(streamedIds).toEqual([
        "msg_st_0000005",
        "msg_st_0000004",
        "msg_st_0000003",
        "msg_st_0000002",
        "msg_st_0000001",
      ])
    } finally {
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("BUG-5: rebuild-bundle trimUtf8PreservingStructure never wipes # Recent user input (verbatim) to blank lines", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-zt-trim-"))
    const prevTdai = process.env.AGY_DISABLE_TDAI_HTTP
    try {
      process.env.AGY_DISABLE_TDAI_HTTP = "1"
      const mdRoot = path.join(tmp, "epoch-markdown")
      setMemoryRoot(mdRoot)
      resetDatabaseCache()

      const convId = "conv-zt-trim-01"
      const projectId = "epoch-seal"
      const sessDir = path.join(mdRoot, "sessions", convId)
      const projDir = path.join(mdRoot, "projects", projectId)
      fs.mkdirSync(sessDir, { recursive: true })
      fs.mkdirSync(projDir, { recursive: true })

      // Large checkpoint.md (>6KB) + real MEMORY.md + real recent user message in DB
      const bigBody = makeValidCkpt("Verify rebuild bundle keeps verbatim user input.") + "\n" + "- Detailed engineering progress bullet with exact path /repo/src/mod.ts\n".repeat(75)
      fs.writeFileSync(path.join(sessDir, "checkpoint.md"), bigBody)
      fs.writeFileSync(path.join(projDir, "MEMORY.md"), "# Project Memory\n\n## Rules\n- MEM_CANARY_777: Preserve all 46 upstream files unmodified.\n")

      const tp = path.join(tmp, "tx.jsonl")
      fs.writeFileSync(
        tp,
        JSON.stringify({
          step_index: 10,
          type: "USER_INPUT",
          content: "<USER_REQUEST>USER_VERBATIM_CANARY_999: Fix every real live bug via systematic debugging.</USER_REQUEST>",
        }) + "\n",
      )
      syncTranscriptToTrajectoryDb({ sessionId: convId, projectId, transcriptPath: tp })

      const res = await runEpochMemoryCli([
        "rebuild-bundle",
        "--conv", convId,
        "--project", projectId,
        "--root", mdRoot,
        "--max-bytes", "4500",
      ])
      expect(res.exitCode).toBe(0)
      const bundle = String(res.payload.bundleText || "")
      expect(Buffer.byteLength(bundle, "utf-8")).toBeLessThanOrEqual(4500)
      expect(bundle).toContain("USER_VERBATIM_CANARY_999")
      expect(bundle).toContain("MEM_CANARY_777")
      expect(bundle).not.toMatch(/# Recent user input \(verbatim\)\n\s*\n# /)
      expect(bundle).not.toContain("\n\n\n")
    } finally {
      if (prevTdai === undefined) delete process.env.AGY_DISABLE_TDAI_HTTP
      else process.env.AGY_DISABLE_TDAI_HTTP = prevTdai
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("BUG-6: MIMOCODE_DISABLE_MEMORY_WRITE=1 disables upstream isMemoryWriteEnabled and blocks guard-path, append-note, write-progress, and check-subagent-progress even if config has write:true", async () => {
    const prev = process.env.MIMOCODE_DISABLE_MEMORY_WRITE
    const prevState = process.env.AGY_STATE_DIR
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-zt-wgate-"))
    const mdRoot = path.join(tmp, "epoch-markdown")
    const stateDir = path.join(tmp, "state")
    fs.mkdirSync(stateDir, { recursive: true })
    fs.writeFileSync(
      path.join(stateDir, "epochseal_config.json"),
      JSON.stringify({ memory: { write: true, disable_write: false } }),
      "utf-8",
    )
    try {
      process.env.AGY_STATE_DIR = stateDir
      process.env.MIMOCODE_DISABLE_MEMORY_WRITE = "1"
      const cfgOff = Config.loadSync()
      expect(isMemoryWriteEnabled(cfgOff)).toBe(false)

      const gp = await runEpochMemoryCli([
        "guard-path",
        "--role", "main",
        "--path", path.join(mdRoot, "sessions", "conv-wg", "notes.md"),
        "--conv", "conv-wg",
        "--project", "epoch-seal",
        "--root", mdRoot,
      ])
      expect(gp.exitCode).toBe(2)
      expect(gp.payload.code).toBe("WRITE_GATE_REFUSED")

      const an = await runEpochMemoryCli([
        "append-note",
        "--conv", "conv-wg",
        "--project", "epoch-seal",
        "--text", "Should never be written while write gate is off",
        "--root", mdRoot,
      ])
      expect(an.exitCode).toBe(2)
      expect(an.payload.code).toBe("WRITE_GATE_REFUSED")
      expect(fs.existsSync(path.join(mdRoot, "sessions", "conv-wg", "notes.md"))).toBe(false)

      const wp = await runEpochMemoryCli([
        "write-progress",
        "--conv", "conv-wg",
        "--task", "T1",
        "--project", "epoch-seal",
        "--text", "## §1 Task identity\n- task_id: T1",
        "--root", mdRoot,
      ])
      expect(wp.exitCode).toBe(2)
      expect(wp.payload.code).toBe("WRITE_GATE_REFUSED")
      expect(fs.existsSync(path.join(mdRoot, "sessions", "conv-wg", "tasks", "T1", "progress.md"))).toBe(false)

      const csp = await runEpochMemoryCli([
        "check-subagent-progress",
        "--conv", "conv-wg",
        "--task", "T1",
        "--project", "epoch-seal",
        "--root", mdRoot,
      ])
      expect(csp.exitCode).toBe(0)
      expect(csp.payload.reason).toBe("MEMORY_WRITE_DISABLED")

      delete process.env.MIMOCODE_DISABLE_MEMORY_WRITE
      const cfgOn = Config.loadSync()
      expect(isMemoryWriteEnabled(cfgOn)).toBe(true)
    } finally {
      if (prev === undefined) delete process.env.MIMOCODE_DISABLE_MEMORY_WRITE
      else process.env.MIMOCODE_DISABLE_MEMORY_WRITE = prev
      if (prevState === undefined) delete process.env.AGY_STATE_DIR
      else process.env.AGY_STATE_DIR = prevState
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("BUG-7a: default ACP subagent timeoutSec is >= 120s to avoid 60s timeouts on heavy multi-epoch sessions", () => {
    const prevState = process.env.AGY_STATE_DIR
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-zt-cfg-"))
    try {
      process.env.AGY_STATE_DIR = tmp
      const cfg = Config.loadSync()
      expect(Config.resolveAcpTimeoutSec(cfg)).toBeGreaterThanOrEqual(120)
    } finally {
      if (prevState === undefined) delete process.env.AGY_STATE_DIR
      else process.env.AGY_STATE_DIR = prevState
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("BUG-9: ingestTranscriptToHistoryDb indexes incremental turns via live History.Writer + history/resolve.ts fiber (no dead scope)", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-zt-histwriter-"))
    const mdRoot = path.join(tmp, "epoch-markdown")
    const txPath = path.join(tmp, "transcript.jsonl")
    const convId = "conv-zt-histwriter-01"
    fs.writeFileSync(
      txPath,
      [
        JSON.stringify({ step_index: 1, type: "USER_INPUT", content: "LIVE_HISTORY_WRITER_CANARY_7788 verify Bus->History.Writer->resolve" }),
        JSON.stringify({ step_index: 2, type: "PLANNER_RESPONSE", model: "gemini-4-neon-high", content: "Verified live writer fiber.", tool_calls: [{ id: "tc_hw_1", name: "read_file", args: { Path: "/tmp/demo.ts" } }] }),
        JSON.stringify({ step_index: 3, type: "GENERIC", toolCallId: "tc_hw_1", content: "Showing lines 1-5 of 5\nLIVE_HISTORY_TOOL_OUTPUT_9911" }),
      ].join("\n") + "\n",
      "utf-8",
    )
    try {
      resetDatabaseCache()
      setMemoryRoot(mdRoot)
      const res = await ingestTranscriptToHistoryDb(null, {
        root: mdRoot,
        convId,
        projectId: "epoch-seal",
        transcriptPath: txPath,
      })
      expect(res.ok).toBe(true)
      expect(res.lastStepIndex).toBe(3)
      const rows = Database.use((db) =>
        db.$client.prepare("SELECT part_id, kind, tool_name, body FROM history_fts WHERE session_id = ?").all(convId),
      ) as Array<{ part_id: string; kind: string; tool_name: string | null; body: string }>
      expect(rows.length).toBeGreaterThanOrEqual(2)
      expect(rows.some((r) => r.body.includes("LIVE_HISTORY_WRITER_CANARY_7788"))).toBe(true)
      expect(rows.some((r) => r.tool_name === "read_file" && r.body.includes("LIVE_HISTORY_TOOL_OUTPUT_9911"))).toBe(true)
    } finally {
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("BUG-11a: createProductionEventBus isolates temp memoryRoot telemetry away from live ~/.gemini/config/state", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-zt-busiso-"))
    const mdRoot = path.join(tmp, "epoch-markdown")
    fs.mkdirSync(mdRoot, { recursive: true })
    const prevState = process.env.AGY_STATE_DIR
    const prevTdai = process.env.AGY_DISABLE_TDAI_HTTP
    try {
      delete process.env.AGY_STATE_DIR
      process.env.AGY_DISABLE_TDAI_HTTP = "1"
      resetDatabaseCache()
      setMemoryRoot(mdRoot)
      const bus = createProductionEventBus({ memoryRoot: mdRoot, projectId: "epoch-seal", disableHttpMirror: true })
      const out = await bus.emit(
        buildMemoryEventEnvelope({
          kind: "notes.appended",
          convId: "conv-bus-iso-01",
          domainSlug: "epoch-seal",
          artifactPath: path.join(mdRoot, "sessions", "conv-bus-iso-01", "notes.md"),
          watermarkStep: 1,
          contentForHash: "ISOLATION_CANARY_ONLY_IN_TMP",
        }),
      )
      expect(out.results.some((r) => r.subscriberId === "hook-cortex-telemetry" && r.code === "CORTEX_TELEMETRY_LOGGED")).toBe(true)
      const localTel = path.join(tmp, "epochseal_bus_telemetry.jsonl")
      expect(fs.existsSync(localTel)).toBe(true)
      expect(fs.readFileSync(localTel, "utf-8")).toContain("conv-bus-iso-01")
    } finally {
      if (prevState === undefined) delete process.env.AGY_STATE_DIR
      else process.env.AGY_STATE_DIR = prevState
      if (prevTdai === undefined) delete process.env.AGY_DISABLE_TDAI_HTTP
      else process.env.AGY_DISABLE_TDAI_HTTP = prevTdai
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("BUG-14: epoch-memory-cli.ts flushes >8KiB rebuild-bundle JSON completely over pipe before process.exit", () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-zt-pipeflush-"))
    const mdRoot = path.join(tmp, "epoch-markdown")
    const convId = "conv-zt-pipeflush"
    const sdir = path.join(mdRoot, "sessions", convId)
    fs.mkdirSync(sdir, { recursive: true })
    try {
      const bigCkpt =
        "Topic: Pipe Flush Proof\n\n# Session checkpoint\n\n## §1 Active intent\n> \"Prove >8KiB stdout JSON never truncates.\"\n\n## §5 Current work\n" +
        Array.from(
          { length: 200 },
          (_, i) => `- Verified step ${i}: detailed state with file references and passing receipt payload.`,
        ).join("\n")
      fs.writeFileSync(path.join(sdir, "checkpoint.md"), bigCkpt, "utf-8")
      const cliTs = path.join(import.meta.dir, "..", "epoch-memory-cli.ts")
      const proc = Bun.spawnSync(
        [
          process.execPath,
          cliTs,
          "rebuild-bundle",
          "--conv",
          convId,
          "--project",
          "epoch-seal",
          "--root",
          mdRoot,
          "--max-bytes",
          "9500",
        ],
        {
          stdout: "pipe",
          stderr: "pipe",
          env: { ...process.env, AGY_DISABLE_TDAI_HTTP: "1" },
        },
      )
      expect(proc.exitCode).toBe(0)
      const rawOut = new TextDecoder().decode(proc.stdout).trim()
      expect(Buffer.byteLength(rawOut, "utf-8")).toBeGreaterThan(8500)
      const parsed = JSON.parse(rawOut)
      expect(parsed.ok).toBe(true)
      expect(parsed.returnedBytes).toBeGreaterThanOrEqual(8500)
      expect(parsed.returnedBytes).toBeLessThanOrEqual(9500)
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("BUG-17: ActorRegistry.listActive isolates by active sessionID and sweeps stale running zombies", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-zt-bug17-"))
    const mdRoot = path.join(tmp, "epoch-markdown")
    fs.mkdirSync(path.join(mdRoot, "sessions", "conv-alpha"), { recursive: true })
    fs.writeFileSync(
      path.join(mdRoot, "sessions", "conv-alpha", "checkpoint.md"),
      "Topic: Alpha session\n\n## §1 Active intent\n> \"Alpha intent\"\n",
      "utf-8",
    )
    try {
      resetDatabaseCache()
      setMemoryRoot(mdRoot)
      const db = Database.Client()
      const now = Date.now()
      db.$client
        .prepare(
          "INSERT INTO actor (actor_id, session_id, parent_session_id, agent, description, status, acp_session_id, time_created, time_updated) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        )
        .run("act_alpha_live", "ses_a1", "conv-alpha", "epochseal-checkpoint-writer", "ALPHA_FRESH_ACTOR", "running", "acp-a1", now, now)
      db.$client
        .prepare(
          "INSERT INTO actor (actor_id, session_id, parent_session_id, agent, description, status, acp_session_id, time_created, time_updated) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        )
        .run("act_beta_foreign", "ses_b1", "conv-beta", "epochseal-checkpoint-writer", "FOREIGN_SAMPLE_PROJECT_LEAK", "running", "acp-b1", now, now)
      db.$client
        .prepare(
          "INSERT INTO actor (actor_id, session_id, parent_session_id, agent, description, status, acp_session_id, time_created, time_updated) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        )
        .run("act_alpha_zombie", "ses_a0", "conv-alpha", "epochseal-checkpoint-writer", "ZOMBIE_STALE_ACTOR", "running", "acp-a0", now - 25 * 60_000, now - 25 * 60_000)

      const res = await runEpochMemoryCli([
        "rebuild-bundle",
        "--conv",
        "conv-alpha",
        "--project",
        "epoch-seal",
        "--root",
        mdRoot,
        "--max-bytes",
        "9500",
      ])
      expect(res.exitCode).toBe(0)
      const txt = String(res.payload.bundleText || "")
      expect(txt).toContain("ALPHA_FRESH_ACTOR")
      expect(txt).not.toContain("FOREIGN_SAMPLE_PROJECT_LEAK")
      expect(txt).not.toContain("ZOMBIE_STALE_ACTOR")
    } finally {
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("BUG-18: rebuild-bundle preserves body content in §7, §8, §9, §10 when §5 Current work is huge", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-zt-bug18-"))
    const mdRoot = path.join(tmp, "epoch-markdown")
    const sdir = path.join(mdRoot, "sessions", "conv-zt-bug18")
    fs.mkdirSync(sdir, { recursive: true })
    const hugeS5 = Array.from(
      { length: 85 },
      (_, i) => `- Execution step ${i}: ran detailed pipeline check on module_${i}.ts with full verification output.`,
    ).join("\n")
    const ckpt = [
      "Topic: Large checkpoint multi-section preservation",
      "",
      "## §1 Active intent",
      '> "Fix all remaining bugs and keep §7..§10 alive across compactions."',
      "",
      "## §2 Next concrete action",
      "Deploy verified patch and run live ACP crash test.",
      "",
      "## §3 Directives (this session)",
      "- NEVER message SAMPLE_PROJECT session f602c583.",
      "",
      "## §4 Task tree",
      "- ✅ T1 Verified core fix (progress: tasks/T1/progress.md)",
      "",
      "## §5 Current work",
      hugeS5,
      "",
      "## §6 Files and code sections",
      "- `epoch-memory-cli.ts` — wakeup trimmer and CLI dispatcher.",
      "",
      "## §7 Discovered knowledge (cross-task)",
      "- DISCOVERED_CANARY_S7: Bun 1.4.2 duplicates 8192B stdout writes unless fs.writeSync loop is used.",
      "",
      "## §8 Errors and fixes",
      "- DEAD_END_CANARY_S8: tdai_memory_config.json absent on host; must read tdai-identity.json.",
      "",
      "## §9 Live resources",
      "- LIVE_RES_CANARY_S9: Hook Cortex PID 4000720 on http://127.0.0.1:18023.",
      "",
      "## §10 Design decisions and discussion outcomes",
      "- DECISION_CANARY_S10: Per-section proportional wakeup allocation prevents §5 starvation.",
      "",
      "## §11 Open notes",
      "- See checkpoint-archive.md (12 entries) — historical milestones",
    ].join("\n")
    fs.writeFileSync(path.join(sdir, "checkpoint.md"), ckpt, "utf-8")
    try {
      resetDatabaseCache()
      setMemoryRoot(mdRoot)
      const res = await runEpochMemoryCli([
        "rebuild-bundle",
        "--conv",
        "conv-zt-bug18",
        "--project",
        "epoch-seal",
        "--root",
        mdRoot,
        "--max-bytes",
        "9500",
      ])
      expect(res.exitCode).toBe(0)
      const txt = String(res.payload.bundleText || "")
      expect(Buffer.byteLength(txt, "utf-8")).toBeLessThanOrEqual(9500)
      expect(txt).toContain("DISCOVERED_CANARY_S7")
      expect(txt).toContain("DEAD_END_CANARY_S8")
      expect(txt).toContain("LIVE_RES_CANARY_S9")
      expect(txt).toContain("DECISION_CANARY_S10")
      expect(txt).toContain("See checkpoint-archive.md (12 entries)")
    } finally {
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("BUG-19: tencentdb-tdai-mirror reads tdai-identity.json (AGY_TDAI_IDENTITY_PATH) and sends Bearer auth + real IDs", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-zt-bug19-"))
    const mdRoot = path.join(tmp, "epoch-markdown")
    fs.mkdirSync(mdRoot, { recursive: true })
    const keyFile = path.join(tmp, ".admin-key")
    fs.writeFileSync(keyFile, "real-host-tdai-secret-999\n", "utf-8")
    const identFile = path.join(tmp, "tdai-identity.json")

    const received: Array<{ auth: string | null; body: Record<string, unknown> }> = []
    const srv = Bun.serve({
      port: 0,
      async fetch(req) {
        const auth = req.headers.get("authorization")
        const body = (await req.json()) as Record<string, unknown>
        received.push({ auth, body })
        if (auth !== "Bearer real-host-tdai-secret-999") {
          return new Response(JSON.stringify({ code: 401, message: "Unauthorized" }), { status: 401 })
        }
        return new Response(JSON.stringify({ code: 0, message: "ok" }), { status: 200 })
      },
    })
    fs.writeFileSync(
      identFile,
      JSON.stringify({
        core: `http://127.0.0.1:${srv.port}`,
        team_id: "team-real-host",
        agent_id: "agt-real-host",
        user_id: "usr-real-host",
        service_id: "default",
        admin_key_file: keyFile,
      }),
      "utf-8",
    )

    const prevIdent = process.env.AGY_TDAI_IDENTITY_PATH
    const prevDis = process.env.AGY_DISABLE_TDAI
    const prevDisHttp = process.env.AGY_DISABLE_TDAI_HTTP
    try {
      process.env.AGY_TDAI_IDENTITY_PATH = identFile
      delete process.env.AGY_DISABLE_TDAI
      delete process.env.AGY_DISABLE_TDAI_HTTP
      resetDatabaseCache()
      setMemoryRoot(mdRoot)
      const bus = createProductionEventBus({
        memoryRoot: mdRoot,
        projectId: "epoch-seal",
        tdaiBaseUrl: `http://127.0.0.1:${srv.port}`,
      })
      const out = await bus.emit(
        buildMemoryEventEnvelope({
          kind: "checkpoint.written",
          convId: "conv-bug19",
          domainSlug: "epoch-seal",
          artifactPath: path.join(mdRoot, "sessions", "conv-bug19", "checkpoint.md"),
          watermarkStep: 10,
          contentForHash: "bug19-proof",
        }),
      )
      const mirrorRes = out.results.find((r) => r.subscriberId === "tencentdb-tdai-mirror")
      expect(mirrorRes?.code).toBe("AUTO_FLUSHED")
      expect(received.length).toBe(1)
      expect(received[0].auth).toBe("Bearer real-host-tdai-secret-999")
      expect(received[0].body.team_id).toBe("team-real-host")
      expect(received[0].body.agent_id).toBe("agt-real-host")
      expect(received[0].body.user_id).toBe("usr-real-host")
    } finally {
      srv.stop(true)
      if (prevIdent === undefined) delete process.env.AGY_TDAI_IDENTITY_PATH
      else process.env.AGY_TDAI_IDENTITY_PATH = prevIdent
      if (prevDis === undefined) delete process.env.AGY_DISABLE_TDAI
      else process.env.AGY_DISABLE_TDAI = prevDis
      if (prevDisHttp === undefined) delete process.env.AGY_DISABLE_TDAI_HTTP
      else process.env.AGY_DISABLE_TDAI_HTTP = prevDisHttp
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("BUG-20: CORTEX_STEP_TYPE_* normalizes cleanly (zero cortex_step_type_* tool_name) and distill honors zero-packaging", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-zt-bug20-"))
    const mdRoot = path.join(tmp, "epoch-markdown")
    const projDir = path.join(mdRoot, "projects", "bug20-proj")
    fs.mkdirSync(projDir, { recursive: true })
    fs.writeFileSync(
      path.join(projDir, "MEMORY.md"),
      "# Project memory\n\n## Rules\n- **Ordinary Memory Bullet**: Should NOT be auto-turned into a fake skill.\n",
      "utf-8",
    )
    const txPath = path.join(tmp, "cortex_tx.jsonl")
    fs.writeFileSync(
      txPath,
      [
        JSON.stringify({ step_index: 0, type: "CORTEX_STEP_TYPE_USER_INPUT", userInput: { items: [{ text: "Check normalize" }] } }),
        JSON.stringify({
          step_index: 1,
          type: "CORTEX_STEP_TYPE_PLANNER_RESPONSE",
          plannerResponse: {
            response: "Running pytest",
            toolCalls: [{ id: "tc_c1", name: "run_command", argumentsJson: JSON.stringify({ CommandLine: "pytest -q" }) }],
          },
        }),
        JSON.stringify({
          step_index: 2,
          type: "CORTEX_STEP_TYPE_TOOL_RESPONSE",
          toolResponse: { toolCallId: "tc_c1", name: "run_command", output: "2 passed" },
        }),
      ].join("\n") + "\n",
      "utf-8",
    )
    const noopAcp = path.join(tmp, "fake_noop_distill.py")
    fs.writeFileSync(
      noopAcp,
      [
        "#!/usr/bin/env python3",
        "import json, sys",
        "for line in sys.stdin:",
        "    if not line.strip(): continue",
        "    req = json.loads(line); mid = req.get('id'); m = req.get('method')",
        "    if m == 'initialize': res = {'protocolVersion': 1}",
        "    elif m == 'session/new': res = {'sessionId': 'acp-bug20-noop'}",
        "    elif m == 'session/set_model': res = {'ok': True}",
        "    elif m == 'session/prompt': res = {'stopReason': 'end_turn', 'usage': {'cachedReadTokens': 120}}",
        "    else: res = {'closed': True}",
        "    sys.stdout.write(json.dumps({'jsonrpc':'2.0','id':mid,'result':res}) + '\\n'); sys.stdout.flush()",
      ].join("\n"),
      { mode: 0o755 },
    )
    const prevBin = process.env.AGY_CLI_BIN
    const prevDis = process.env.AGY_DISABLE_TDAI
    try {
      process.env.AGY_CLI_BIN = noopAcp
      process.env.AGY_DISABLE_TDAI = "1"
      resetDatabaseCache()
      setMemoryRoot(mdRoot)
      const ing = await runEpochMemoryCli([
        "ingest-history",
        "--conv",
        "conv-bug20",
        "--project",
        "bug20-proj",
        "--transcript",
        txPath,
        "--root",
        mdRoot,
      ])
      expect(ing.exitCode).toBe(0)
      const badRows = Database.use((db) =>
        db.$client.prepare("SELECT tool_name FROM history_fts WHERE tool_name LIKE 'cortex_step_type_%'").all(),
      )
      expect(badRows.length).toBe(0)

      const ds = await runEpochMemoryCli([
        "distill",
        "--conv",
        "conv-bug20",
        "--project",
        "bug20-proj",
        "--root",
        mdRoot,
        "--force",
        "true",
      ])
      expect(ds.exitCode).toBe(0)
      expect((ds.payload.skillsWritten as string[]).length).toBe(0)
    } finally {
      if (prevBin === undefined) delete process.env.AGY_CLI_BIN
      else process.env.AGY_CLI_BIN = prevBin
      if (prevDis === undefined) delete process.env.AGY_DISABLE_TDAI
      else process.env.AGY_DISABLE_TDAI = prevDis
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("BUG-21 & BUG-22 & BUG-23: ACP dedupes tool_call/tool_call_update, dream/distill log ActorTable + non-duplicated prompt, no dead write-checkpoint", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-zt-bug21-"))
    const mdRoot = path.join(tmp, "epoch-markdown")
    fs.mkdirSync(mdRoot, { recursive: true })
    const promptLog = path.join(tmp, "prompt_len.txt")
    const stubAcp = path.join(tmp, "fake_acp_dedup.py")
    fs.writeFileSync(
      stubAcp,
      [
        "#!/usr/bin/env python3",
        "import json, pathlib, sys",
        `plog = pathlib.Path(${JSON.stringify(promptLog)})`,
        "for line in sys.stdin:",
        "    if not line.strip(): continue",
        "    req = json.loads(line); mid = req.get('id'); m = req.get('method'); p = req.get('params') or {}",
        "    if m == 'initialize': res = {'protocolVersion': 1}",
        "    elif m == 'session/new': res = {'sessionId': 'acp-bug21-1'}",
        "    elif m == 'session/set_model': res = {'ok': True}",
        "    elif m == 'session/prompt':",
        "        txt = ''.join(x.get('text','') for x in (p.get('prompt') or []) if isinstance(x, dict))",
        "        plog.write_text(str(len(txt)), encoding='utf-8')",
        "        sys.stdout.write(json.dumps({'jsonrpc':'2.0','method':'session/update','params':{'update':{'sessionUpdate':'tool_call','toolCallId':'tc-dup-1','title':'read_file'}}}) + '\\n')",
        "        sys.stdout.write(json.dumps({'jsonrpc':'2.0','method':'session/update','params':{'update':{'sessionUpdate':'tool_call_update','toolCallId':'tc-dup-1','title':'read_file'}}}) + '\\n')",
        "        res = {'stopReason': 'end_turn', 'usage': {'cachedReadTokens': 333}}",
        "    else: res = {'closed': True}",
        "    sys.stdout.write(json.dumps({'jsonrpc':'2.0','id':mid,'result':res}) + '\\n'); sys.stdout.flush()",
      ].join("\n"),
      { mode: 0o755 },
    )
    const prevBin = process.env.AGY_CLI_BIN
    const prevDis = process.env.AGY_DISABLE_TDAI
    try {
      // BUG-23: MISSING_COMMAND help list has no dead write-checkpoint
      const help = await runEpochMemoryCli([])
      expect((help.payload.commands as string[])).not.toContain("write-checkpoint")

      process.env.AGY_CLI_BIN = stubAcp
      process.env.AGY_DISABLE_TDAI = "1"
      resetDatabaseCache()
      setMemoryRoot(mdRoot)
      const dr = await runEpochMemoryCli([
        "dream",
        "--conv",
        "conv-bug21",
        "--project",
        "bug21-proj",
        "--root",
        mdRoot,
        "--force",
        "true",
      ])
      expect(dr.exitCode).toBe(0)
      // BUG-21: deduplicated to 1 tool call (not 2!)
      expect((dr.payload.toolCalls as string[]).length).toBe(1)
      // BUG-22: prompt not doubled with 7KB dream.txt (already in agents/epochseal-dream.md)
      expect(Number(fs.readFileSync(promptLog, "utf-8"))).toBeLessThan(3500)
      // BUG-22: ActorTable + .acp-sessions.jsonl recorded for dream
      const actorRows = Database.use((db) =>
        db.$client.prepare("SELECT agent, status FROM actor WHERE agent = 'epochseal-dream'").all(),
      ) as Array<{ agent: string; status: string }>
      expect(actorRows.length).toBe(1)
      expect(actorRows[0].status).toBe("completed")
      const auditPath = path.join(mdRoot, "sessions", "conv-bug21", ".acp-sessions.jsonl")
      expect(fs.existsSync(auditPath)).toBe(true)
      expect(fs.readFileSync(auditPath, "utf-8")).toContain("epochseal-dream")
    } finally {
      if (prevBin === undefined) delete process.env.AGY_CLI_BIN
      else process.env.AGY_CLI_BIN = prevBin
      if (prevDis === undefined) delete process.env.AGY_DISABLE_TDAI
      else process.env.AGY_DISABLE_TDAI = prevDis
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })
})
