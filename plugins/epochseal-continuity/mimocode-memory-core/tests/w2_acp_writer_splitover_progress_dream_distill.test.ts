import { describe, expect, test } from "bun:test"
import fs from "fs"
import os from "os"
import path from "path"
import { runEpochMemoryCli } from "../epoch-memory-cli"
import { setMemoryRoot } from "../host-shim/global"
import { resetDatabaseCache, Database } from "../host-shim/storage"
import { SessionTable, SessionID, ProjectID } from "../host-shim/schemas"
import { NOTES_TEMPLATE, CHECKPOINT_TEMPLATE } from "../session/checkpoint-templates"
import { AUTO_DREAM_TITLE, AUTO_DISTILL_TITLE } from "../session/auto-dream"
import { buildProgressDiff } from "../session/checkpoint-progress-reconcile"

function buildValidCheckpoint(opts: {
  intent: string
  taskLine?: string
  workLine?: string
  discovered?: string
  extraNotes?: string
}): string {
  const sections: Record<string, string> = {
    "## §1 Active intent": `> "${opts.intent}"`,
    "## §2 Next concrete action": "Verify Wave W2 ACP checkpoint and progress reconciliation.",
    "## §3 Directives (this session)": "- `PORT=8090` strictly preserved verbatim.",
    "## §4 Task tree": opts.taskLine || "(none)",
    "## §5 Current work": `### Execution context\n${opts.workLine || "Completed multi-turn ACP checkpoint synthesis."}`,
    "## §6 Files and code sections": "- `epoch-memory-cli.ts`: wires 46/46 MiMo-Code core.",
    "## §7 Discovered knowledge (cross-task)": `### Discovered\n${opts.discovered || "- ACP prefix caching\n  Why: Same ACP sessionId reuses prompt cache.\n  How to apply: Send Turn-2 reflection inside the active ACP session."}`,
    "## §8 Errors and fixes": "### Dead ends\n(none)",
    "## §9 Live resources": "### Live resources\n- branch: main\n### Session metadata\n- mode: acp_70_30",
    "## §10 Design decisions and discussion outcomes": "- **No print scripting**: all writers run via agy acp stdio.",
    "## §11 Open notes": opts.extraNotes || "(none)",
  }
  const lines = CHECKPOINT_TEMPLATE.split("\n")
  const out: string[] = ["Topic: EpochSeal v6.3 Wave W2 ACP checkpoint", ""]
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

function writeAcpHarnessScript(scriptPath: string): void {
  const py = `#!/usr/bin/env python3
import json, os, pathlib, re, sys

agent = "epochseal-checkpoint-writer"
if "--agent" in sys.argv:
    agent = sys.argv[sys.argv.index("--agent") + 1]
mode = os.environ.get("W2_TEST_ACP_MODE", "retry_then_pass")
sid = f"acp_ses_{agent}_w2"
turns = 0
saved_notes_p = ""
saved_wa = ""

def extract_path(prompt_text, key):
    m = re.search(rf"{key}\\s*=\\s*(\\S+)", prompt_text)
    return m.group(1).strip() if m else ""

VALID_CKPT = ${JSON.stringify(
    buildValidCheckpoint({
      intent: "Wire 46/46 MiMo-Code onto Antigravity hook surface.",
      taskLine: "✅ T1 Verify ACP subagent (progress: tasks/T1/progress.md, last-reconciled-written-at: WRITTEN_AT_PLACEHOLDER)",
      workLine: "Reconciled T1 verbatim command: `bun test --cwd mimocode-memory-core` and note `W2_NOTE_OBSERVATION_42`.",
    }),
  )}

NOTES_TMPL = ${JSON.stringify(NOTES_TEMPLATE)}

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
        res = {"ok": True, "modelId": params.get("modelId")}
    elif method == "session/prompt":
        turns += 1
        prompt_text = ""
        for p in params.get("prompt") or []:
            if isinstance(p, dict) and isinstance(p.get("text"), str):
                prompt_text += p["text"]
        if mode == "always_fail_timeout":
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "error": {"code": -32000, "message": "ACP_SUBAGENT_TIMEOUT_2888 simulated"}}) + "\\n")
            sys.stdout.flush()
            continue
        if agent == "epochseal-checkpoint-writer":
            ckpt_p = extract_path(prompt_text, "CHECKPOINT_PATH")
            np_now = extract_path(prompt_text, "NOTES_PATH")
            if np_now:
                saved_notes_p = np_now
            m_wa_now = re.search(r"written-at=(\\d+)", prompt_text)
            if m_wa_now:
                saved_wa = m_wa_now.group(1)
            notes_p = saved_notes_p
            if ckpt_p:
                if turns == 1 and mode == "retry_then_pass":
                    # Deliberately write invalid checkpoint on Turn 1 to prove CheckpointSplitoverPlugin fires Turn 2 inside SAME sessionId!
                    pathlib.Path(ckpt_p).write_text("# Checkpoint #1\\nBROKEN_TURN_1_MISSING_SECTIONS\\n", encoding="utf-8")
                    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "method": "session/update", "params": {"update": {"sessionUpdate": "tool_call", "title": "edit_file"}}}) + "\\n")
                    res = {"stopReason": "end_turn", "usage": {"cachedReadTokens": 0}}
                elif mode == "always_invalid":
                    pathlib.Path(ckpt_p).write_text("# Checkpoint #1\\nSTILL_INVALID\\n", encoding="utf-8")
                    res = {"stopReason": "end_turn", "usage": {"cachedReadTokens": 0}}
                else:
                    # Turn 2 (or Turn 1 in pass mode): fix checkpoint.md, reconcile progress.md written-at, reset notes.md!
                    wa = saved_wa or "1796000000000"
                    if not saved_wa:
                        t1_p = pathlib.Path(ckpt_p).parent / "tasks" / "T1" / "progress.md"
                        if t1_p.is_file():
                            m2 = re.search(r"written-at:\\s*(\\d+)", t1_p.read_text(encoding="utf-8"))
                            if m2:
                                wa = m2.group(1)
                    body = VALID_CKPT.replace("WRITTEN_AT_PLACEHOLDER", wa)
                    pathlib.Path(ckpt_p).write_text(body, encoding="utf-8")
                    if notes_p and pathlib.Path(notes_p).exists():
                        pathlib.Path(notes_p).write_text(NOTES_TMPL, encoding="utf-8")
                    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "method": "session/update", "params": {"update": {"sessionUpdate": "tool_call", "title": "edit_file"}}}) + "\\n")
                    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "method": "session/update", "params": {"update": {"sessionUpdate": "tool_call", "title": "write_file"}}}) + "\\n")
                    res = {"stopReason": "end_turn", "usage": {"cachedReadTokens": 33100 if turns > 1 else 0}}
            else:
                res = {"stopReason": "end_turn", "usage": {"cachedReadTokens": 0}}
        elif agent == "epochseal-dream":
            mem_p = extract_path(prompt_text, "MEMORY_PATH")
            if mem_p:
                pathlib.Path(mem_p).parent.mkdir(parents=True, exist_ok=True)
                pathlib.Path(mem_p).write_text(
                    "# Project Memory\\n\\n## Rules\\n- **Dream Consolidated Rule**: Always verify SQLite WAL durability.\\n",
                    encoding="utf-8",
                )
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "method": "session/update", "params": {"update": {"sessionUpdate": "tool_call", "title": "edit_file"}}}) + "\\n")
            res = {"stopReason": "end_turn", "usage": {"cachedReadTokens": 0}}
        elif agent == "epochseal-distill":
            skills_dir = extract_path(prompt_text, "DISTILLED_SKILLS_DIR")
            if skills_dir:
                sk = pathlib.Path(skills_dir) / "wal-parity-workflow" / "SKILL.md"
                sk.parent.mkdir(parents=True, exist_ok=True)
                sk.write_text("---\\nname: wal-parity-workflow\\ndescription: Distilled repeated WAL parity check workflow\\n---\\n\\n# WAL Parity Workflow\\n", encoding="utf-8")
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "method": "session/update", "params": {"update": {"sessionUpdate": "tool_call", "title": "write_file"}}}) + "\\n")
            res = {"stopReason": "end_turn", "usage": {"cachedReadTokens": 0}}
        else:
            res = {"stopReason": "end_turn", "usage": {"cachedReadTokens": 0}}
    elif method == "session/close":
        res = {"closed": True}
    else:
        res = {}
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}) + "\\n")
    sys.stdout.flush()
`
  fs.writeFileSync(scriptPath, py, { mode: 0o755 })
}

describe("Wave W2: Real 70/30 ACP Writer, Splitover Turn-2 Retry, #2888 Fallback, ProgressChecker, Dream != Distill, 4 Bus Subs", () => {
  test("run-checkpoint runs real tryStartCheckpointWriter -> ACP Turn-2 Splitover retry -> notesReconciled + 4 real Bus subscribers", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-w2-acp-"))
    const prevBin = process.env.AGY_CLI_BIN
    const prevMode = process.env.W2_TEST_ACP_MODE
    const prevState = process.env.AGY_STATE_DIR
    const prevTdai = process.env.AGY_DISABLE_TDAI_HTTP
    try {
      const mdRoot = path.join(tmp, "epoch-markdown")
      const stateDir = path.join(tmp, "state")
      const harness = path.join(tmp, "w2_acp_harness.py")
      writeAcpHarnessScript(harness)
      process.env.AGY_CLI_BIN = harness
      process.env.W2_TEST_ACP_MODE = "retry_then_pass"
      process.env.AGY_STATE_DIR = stateDir
      process.env.AGY_DISABLE_TDAI_HTTP = "1"
      setMemoryRoot(mdRoot)
      resetDatabaseCache()

      const convId = "conv-w2-acp-01"
      const projectId = "epoch-seal"
      const tp = path.join(tmp, "transcript.jsonl")
      fs.writeFileSync(
        tp,
        [
          JSON.stringify({ step_index: 1, type: "USER_INPUT", content: "<USER_REQUEST>Wire 46/46 MiMo-Code onto Antigravity hook surface.</USER_REQUEST>" }),
          JSON.stringify({
            step_index: 2,
            type: "PLANNER_RESPONSE",
            content: "Implementing Wave W2.",
            tool_calls: [{ id: "tc-1", name: "edit_file", args: { Path: "/repo/epoch-memory-cli.ts" } }],
          }),
          JSON.stringify({ step_index: 3, type: "GENERIC", toolCallId: "tc-1", output: "Updated epoch-memory-cli.ts" }),
        ].join("\n") + "\n",
      )

      // 1. Seed notes.md via append-note & subagent progress.md via register-task + write-progress
      const noteRes = await runEpochMemoryCli([
        "append-note",
        "--conv", convId,
        "--project", projectId,
        "--text", "W2_NOTE_OBSERVATION_42: ACP Turn-2 retry preserves cachedReadTokens",
        "--turn", "3",
        "--root", mdRoot,
      ])
      expect(noteRes.exitCode).toBe(0)

      const regRes = await runEpochMemoryCli([
        "register-task",
        "--conv", convId,
        "--project", projectId,
        "--summary", "Verify ACP subagent",
        "--root", mdRoot,
      ])
      expect(regRes.exitCode).toBe(0)
      expect(regRes.payload.taskId).toBe("T1")
      expect(String(regRes.payload.actorClause)).toContain("progress.md")

      // Subagent omits progress.md -> real SubagentProgressCheckerPlugin rejects with SUBAGENT_PROGRESS_INCOMPLETE
      const missProg = await runEpochMemoryCli([
        "check-subagent-progress",
        "--conv", convId,
        "--task", "T1",
        "--project", projectId,
        "--root", mdRoot,
      ])
      expect(missProg.exitCode).toBe(2)
      expect(missProg.payload.code).toBe("SUBAGENT_PROGRESS_INCOMPLETE")

      // Subagent writes complete 5-section progress.md -> SubagentProgressCheckerPlugin injects written-at frontmatter
      const progBody = [
        "## §1 Task identity",
        "- task_id: T1",
        "- short summary: Verify ACP subagent",
        "## §2 Subagent intent",
        "Validate W2 ACP checkpoint writer and progress reconciliation.",
        "## §3 Files and code sections",
        "- epoch-memory-cli.ts: wired real tryStartCheckpointWriter",
        "## §4 Verbatim commands",
        "```",
        "bun test --cwd mimocode-memory-core",
        "```",
        "## §5 Outcome and discoveries",
        "- Outcome (success): All 46/46 upstream modules live.",
      ].join("\n")
      const wpRes = await runEpochMemoryCli([
        "write-progress",
        "--conv", convId,
        "--task", "T1",
        "--project", projectId,
        "--text", progBody,
        "--root", mdRoot,
      ])
      expect(wpRes.exitCode).toBe(0)
      expect(wpRes.payload.hasFrontmatter).toBe(true)

      // Upstream buildProgressDiff sees T1 as NEW before checkpoint pass
      const diffBefore = await buildProgressDiff(SessionID.make(convId))
      expect(diffBefore).toContain("T1 (NEW, written-at=")

      // 2. Run real tryStartCheckpointWriter -> ACP Turn 1 fails validation -> CheckpointSplitoverPlugin triggers Turn 2 in SAME sessionId!
      const ckptRes = await runEpochMemoryCli([
        "run-checkpoint",
        "--conv", convId,
        "--project", projectId,
        "--transcript", tp,
        "--threshold", "40",
        "--root", mdRoot,
      ])
      expect(ckptRes.exitCode).toBe(0)
      expect(ckptRes.payload.modeUsed).toBe("acp_70_30")
      expect(ckptRes.payload.curatedCommitted).toBe(true)
      expect(ckptRes.payload.acpSessionId).toBe("acp_ses_epochseal-checkpoint-writer_w2")
      expect(ckptRes.payload.turns).toBe(2)
      expect((ckptRes.payload.cachedReadTokens as number)).toBe(33100)
      expect(ckptRes.payload.notesReconciled).toBe(true)

      // notes.md reset to NOTES_TEMPLATE
      const notesAfter = fs.readFileSync(path.join(mdRoot, "sessions", convId, "notes.md"), "utf-8")
      expect(notesAfter.trim()).toBe(NOTES_TEMPLATE.trim())

      // checkpoint.md contains reconciled T1 marker and persisted .acp-sessions.jsonl exists
      const ckptBody = fs.readFileSync(String(ckptRes.payload.checkpointPath), "utf-8")
      expect(ckptBody).toContain("last-reconciled-written-at:")
      expect(fs.existsSync(path.join(mdRoot, "sessions", convId, ".acp-sessions.jsonl"))).toBe(true)

      // All 4 REAL production EventBus subscribers fired with REAL non-hardcoded agentId!
      const busResults = ckptRes.payload.busResults as Array<{ subscriberId: string; code?: string }>
      const subIds = busResults.map((r) => r.subscriberId)
      expect(subIds).toEqual([
        "mimocode-memory-reconcile",
        "tencentdb-tdai-mirror",
        "mimocode-auto-dream-scheduler",
        "hook-cortex-telemetry",
      ])
      const telemetryLines = fs
        .readFileSync(path.join(stateDir, "epochseal_bus_telemetry.jsonl"), "utf-8")
        .trim()
        .split("\n")
        .map((l) => JSON.parse(l))
      expect(telemetryLines.length).toBeGreaterThanOrEqual(2)
      for (const row of telemetryLines) {
        expect(row.agentId).not.toBe("agt-operator-canon")
        expect(row.agentId).toMatch(/^(main:|subagent:|acp:)/)
      }

      // 3. Fault injection: ACP failure/exhaustion -> quarantines checkpoint.invalid.md + engages #2888 Grace Fallback (NEVER fake acp_70_30!)
      process.env.W2_TEST_ACP_MODE = "always_invalid"
      // Add new message so fork:false delta is non-empty
      fs.appendFileSync(
        tp,
        JSON.stringify({ step_index: 4, type: "USER_INPUT", content: "<USER_REQUEST>Trigger fault injection test</USER_REQUEST>" }) + "\n",
      )
      const failRes = await runEpochMemoryCli([
        "run-checkpoint",
        "--conv", convId,
        "--project", projectId,
        "--transcript", tp,
        "--threshold", "60",
        "--root", mdRoot,
      ])
      expect(failRes.exitCode).toBe(0)
      expect(failRes.payload.modeUsed).toBe("grace_fallback_2888")
      expect(failRes.payload.curatedCommitted).toBe(false)
      expect(failRes.payload.watermarkAdvanced).toBe(false)
      expect(fs.existsSync(path.join(mdRoot, "sessions", convId, "checkpoint.invalid.md"))).toBe(true)

      // 4. Real rebuild-bundle via upstream SessionCheckpoint.renderRebuildContext
      const rb = await runEpochMemoryCli([
        "rebuild-bundle",
        "--conv", convId,
        "--project", projectId,
        "--max-bytes", "9500",
        "--root", mdRoot,
      ])
      expect(rb.exitCode).toBe(0)
      expect(String(rb.payload.bundleText)).toContain("# Session checkpoint")
      expect(String(rb.payload.bundleText)).toContain("Wire 46/46 MiMo-Code")

      // 5. check-thresholds calls real upstream session/prune.ts::resolveThresholds
      const thr = await runEpochMemoryCli(["check-thresholds", "--window-size", "512000", "--current-tokens", "260000"])
      expect(thr.exitCode).toBe(0)
      expect((thr.payload.thresholds as number[]).length).toBe(18)
      expect((thr.payload.crossed as number[]).length).toBeGreaterThan(0)
    } finally {
      if (prevBin === undefined) delete process.env.AGY_CLI_BIN
      else process.env.AGY_CLI_BIN = prevBin
      if (prevMode === undefined) delete process.env.W2_TEST_ACP_MODE
      else process.env.W2_TEST_ACP_MODE = prevMode
      if (prevState === undefined) delete process.env.AGY_STATE_DIR
      else process.env.AGY_STATE_DIR = prevState
      if (prevTdai === undefined) delete process.env.AGY_DISABLE_TDAI_HTTP
      else process.env.AGY_DISABLE_TDAI_HTTP = prevTdai
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("Separated /dream (7d ACP epochseal-dream) != /distill (30d ACP epochseal-distill + candidateSkills disk & :8420 consumer)", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-w2-dream-distill-"))
    const prevBin = process.env.AGY_CLI_BIN
    const prevState = process.env.AGY_STATE_DIR
    const prevTdai = process.env.AGY_DISABLE_TDAI_HTTP

    // Spin up a real local HTTP server acting as TencentDB :8420 /v3/skill/create to verify live candidateSkills consumption!
    const receivedSkills: Array<Record<string, unknown>> = []
    const srv = Bun.serve({
      port: 0,
      async fetch(req) {
        const url = new URL(req.url)
        const body = (await req.json().catch(() => ({}))) as Record<string, unknown>
        if (url.pathname === "/v3/skill/create") {
          receivedSkills.push(body)
        }
        return Response.json({ code: 0, ok: true, id: "skill-ok-1" })
      },
    })

    try {
      const mdRoot = path.join(tmp, "epoch-markdown")
      const harness = path.join(tmp, "w2_acp_harness.py")
      writeAcpHarnessScript(harness)
      process.env.AGY_CLI_BIN = harness
      process.env.AGY_STATE_DIR = path.join(tmp, "state")
      delete process.env.AGY_DISABLE_TDAI_HTTP
      setMemoryRoot(mdRoot)
      resetDatabaseCache()

      const tdaiUrl = `http://127.0.0.1:${srv.port}`
      const projectId = "epoch-seal"

      // Seed an old (>31d) top-level session so real upstream shouldAutoDream (7d) & shouldAutoDistill (30d) both evaluate TRUE!
      const oldTs = Date.now() - 32 * 24 * 60 * 60 * 1000
      Database.use((db) =>
        db
          .insert(SessionTable)
          .values({
            id: SessionID.make("ses_old_32d"),
            project_id: ProjectID.make(projectId),
            parent_id: null,
            title: "Historical session",
            directory: tmp,
            last_checkpoint_message_id: null,
            time_created: oldTs,
            time_updated: oldTs,
          })
          .run(),
      )

      // 1. Run /dream in fresh CLI subprocess (proves real 7d auto-dream.ts cadence triggers without --force!)
      const cliPath = path.resolve(import.meta.dir, "..", "epoch-memory-cli.ts")
      const runSubCli = async (args: string[]) => {
        const proc = Bun.spawn(["bun", cliPath, ...args], {
          env: { ...process.env, AGY_CLI_BIN: harness, AGY_STATE_DIR: path.join(tmp, "state") },
          stdout: "pipe",
          stderr: "pipe",
        })
        const [out, exitCode] = await Promise.all([new Response(proc.stdout).text(), proc.exited])
        return { exitCode, payload: JSON.parse(out.trim().split("\n").pop() || "{}") as Record<string, unknown> }
      }

      const dreamRes = await runSubCli([
        "dream",
        "--project", projectId,
        "--root", mdRoot,
        "--tdai-url", tdaiUrl,
      ])
      expect(dreamRes.exitCode).toBe(0)
      expect(dreamRes.payload.mode).toBe("dream")
      expect(dreamRes.payload.title).toBe(AUTO_DREAM_TITLE)
      expect(dreamRes.payload.intervalDays).toBe(7)
      expect(dreamRes.payload.acpAgent).toBe("epochseal-dream")
      expect(dreamRes.payload.acpSessionId).toBe("acp_ses_epochseal-dream_w2")
      expect(fs.readFileSync(String(dreamRes.payload.memoryPath), "utf-8")).toContain("Dream Consolidated Rule")

      // Running /dream immediately again without --force MUST skip cleanly via upstream auto-dream.ts!
      const dreamSkip = await runSubCli(["dream", "--project", projectId, "--root", mdRoot])
      expect(dreamSkip.exitCode).toBe(0)
      expect(dreamSkip.payload.skipped).toBe(true)
      expect(dreamSkip.payload.reason).toBe("AUTO_DREAM_NOT_DUE")

      // 2. Run /distill in fresh CLI subprocess (proves real 30d auto-dream.ts cadence triggers distinct epochseal-distill + candidateSkills!)
      const distillRes = await runSubCli([
        "distill",
        "--project", projectId,
        "--root", mdRoot,
        "--tdai-url", tdaiUrl,
      ])
      expect(distillRes.exitCode).toBe(0)
      expect(distillRes.payload.mode).toBe("distill")
      expect(distillRes.payload.title).toBe(AUTO_DISTILL_TITLE)
      expect(distillRes.payload.intervalDays).toBe(30)
      expect(distillRes.payload.acpAgent).toBe("epochseal-distill")
      expect(distillRes.payload.acpSessionId).toBe("acp_ses_epochseal-distill_w2")
      expect(distillRes.payload.acpAgent).not.toBe(dreamRes.payload.acpAgent)

      // Verify candidateSkills actually wrote SKILL.md files on disk AND POSTed to :8420 /v3/skill/create!
      const skillsWritten = distillRes.payload.skillsWritten as string[]
      expect(skillsWritten.length).toBeGreaterThanOrEqual(1)
      expect(fs.existsSync(skillsWritten[0])).toBe(true)
      expect(receivedSkills.length).toBeGreaterThanOrEqual(1)
      expect(receivedSkills.some((s) => s.name === "wal-parity-workflow")).toBe(true)

      // Verify distinct SessionTable rows recorded for AUTO_DREAM_TITLE and AUTO_DISTILL_TITLE
      const titles = Database.use((db) => db.select({ title: SessionTable.title }).from(SessionTable).all()).map((r) => r.title)
      expect(titles).toContain(AUTO_DREAM_TITLE)
      expect(titles).toContain(AUTO_DISTILL_TITLE)
    } finally {
      srv.stop(true)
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
})
