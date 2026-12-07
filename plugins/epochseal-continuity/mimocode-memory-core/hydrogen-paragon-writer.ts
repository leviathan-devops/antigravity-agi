/**
 * EpochSeal v6.0 — 70/30 Hydrogen Paragon Kernel Detached Checkpoint Writer.
 *
 * Architecture (Operator-Locked Refinement):
 * - 70% Deterministic Lossless Extraction (<20ms): extracts verbatim user directives,
 *   exact-form literals (paths, ports, SHAs, CLI flags, bans), subagent tasks/<TID>/progress.md
 *   journals, edited files, errors/fixes, notes.md scratchpad, and git state (excluding $HOME/.git).
 * - 30% Async Background Hydrogen Synthesis (optional/pluggable): distills narrative prose
 *   using verbatim MiMo-Code agent/prompt/checkpoint-writer.txt while locking 70% verbatim literals.
 * - #2888 Summary-Overflow / Grace Law Fallback: if Hydrogen overflows, times out, fails, or
 *   produces invalid structure, immediately commits the validated 70% deterministic output.
 * - Automatic CheckpointSplitover: enforces 11,000-tok checkpoint / 10,000-tok MEMORY.md +
 *   per-section budgets by extracting excess entries into sibling checkpoint-<topic>.md shards
 *   and inserting `- See checkpoint-<topic>.md (N entries) — <summary>` index pointers.
 * - Atomic POSIX Commit: lockfile + .tmp.<pid> + fsync + rename() BEFORE advancing watermark
 *   and emitting post-commit MemoryEventBus events.
 */
import * as fs from "fs"
import * as path from "path"
import * as os from "os"
import { execFileSync } from "child_process"
import type { Database } from "bun:sqlite"

import { Token } from "./util"
import {
  CHECKPOINT_SECTION_BUDGETS,
  MEMORY_SECTION_BUDGETS,
  NOTES_TEMPLATE,
} from "./session/checkpoint-templates"
import {
  validateBudget,
  validateBudgetSections,
  validateProgress,
  NEXT_FILLER_PATTERNS,
  type Violation,
} from "./session/checkpoint-validator"
import {
  atomicWriteFileSync,
  advanceCheckpointWatermark,
  getCheckpointWatermark,
} from "./sqlite-driver"
import {
  EpochMemoryEventBus,
  buildMemoryEventEnvelope,
  computeSha16,
} from "./memory-event-bus"

export type WriterMode = "auto" | "deterministic" | "hydrogen"

export interface CuratedFactItem {
  row_id?: number
  row_ids?: number[]
  card_id?: string
  section?: "§7" | "§10"
  headline?: string
  summary: string
  fact?: string
  citations?: string[]
  rationale?: string
}

export interface DiscardedFactItem {
  row_id?: number
  row_ids?: number[]
  card_id?: string
  reason: string
}

export interface CurationVerdictV1 {
  schema: "CurationVerdictV1"
  receipt_sha16: string
  topic_heading?: string
  model?: string
  effort?: string
  kept: CuratedFactItem[]
  discarded?: DiscardedFactItem[]
}

export interface HydrogenSynthesisRequest {
  systemPrompt: string
  deterministicMarkdown: string
  convId: string
  threshold: number
  maxPromptChars: number
}

export type HydrogenSynthesizerFn = (
  req: HydrogenSynthesisRequest,
) => Promise<{ ok: boolean; markdown?: string; overflow?: boolean; error?: string; receiptSha16?: string }>

export interface WriteCheckpointInput {
  convId: string
  projectId: string
  transcriptPath?: string
  memoryRoot: string
  memoryDb: Database
  threshold: number
  mode?: WriterMode
  worktree?: string
  domainSlug?: string
  agentId?: string
  eventBus?: EpochMemoryEventBus
  hydrogenSynthesizer?: HydrogenSynthesizerFn
  curatedVerdict?: CurationVerdictV1
  simulateOverflow?: boolean
  maxCheckpointTokens?: number
  sectionBudgets?: Record<string, number>
}

export interface WriteCheckpointResult {
  ok: boolean
  checkpointPath: string
  memoryPath: string
  watermarkStep: number
  checkpointTokens: number
  modeUsed: "deterministic" | "hydrogen_70_30" | "grace_fallback_2888"
  curationReceiptSha16?: string | null
  fallbackReason?: string
  shardsCreated: string[]
  notesReconciled: boolean
  subagentTasksReconciled: string[]
  violations: Violation[]
  sha16: string
}

interface ParsedTranscriptSlice {
  maxStep: number
  userTurns: Array<{ step: number; text: string }>
  latestCommitmentTurn: string | null
  latestUserTurn: string | null
  filesTouched: Map<string, string>
  commandsRun: string[]
  errorsAndFixes: string[]
  exactLiterals: string[]
  designDecisions: string[]
  discoveredKnowledge: string[]
  taskSteps: Array<{ title: string; status: string }>
  latestAssistantSummary: string | null
}

const COMMITMENT_VERB_RE =
  /(?:^\/[a-z][a-z0-9_-]*\b|\b(?:implement|write|build|fix|run|create|refactor|add|remove|update|design|debug|deploy|upgrade|execute|ship|migrate|fork|wire|port|rename|verify|test|calibrate|goal|persist|audit|report|spawn|diagnose|finish|integrate|complete|promote|close|seal)\b)/i
const INSPECTION_ONLY_RE =
  /^\s*(find|list|show|print|inspect|tell|describe|explain|what is|why|how does|where is|check status)\b/i
const INJECTED_USER_PREFIXES = [
  "[SNAPCOMPACT WAKEUP",
  "[TURN-0 SNAPCOMPACT",
  "[PRE-COMPACTION SNAPFLUSH",
  "[WORKING-MEMORY CADENCE",
  "[EPOCH-PINS-REFRESH",
  "[INTERCOM MESSAGE RECEIVED",
  "<CONTEXT_SUMMARY>",
]

const EXACT_LITERAL_RE =
  /(?:\/(?:home|tmp|var|etc|opt|usr)\/[^\s`"')},;]+|(?:https?:\/\/[^\s`"')},;]+)|(?:[a-zA-Z0-9_-]+@[0-9a-f]{7,40})|(?:127\.0\.0\.1:\d+)|(?:sha256=[0-9a-f]{8,64})|(?:[A-Z][A-Z0-9_]{3,}=[^\s`"'(),;{}]+)|(?:--[a-z][a-z0-9-]+(?:\s+[^\s`"'(),;{}]+)?))/g

const CHECKPOINT_HEADERS: ReadonlyArray<{ key: string; heading: string; italic: string }> = [
  {
    key: "§1 Active intent",
    heading: "## §1 Active intent",
    italic:
      "_User's most recent explicit request, verbatim block-quoted from the conversation. The verbatim quote is the ground truth for what to do — do not paraphrase._",
  },
  {
    key: "§2 Next concrete action",
    heading: "## §2 Next concrete action",
    italic:
      "_The single next concrete step, derived from §1 and current state. Include verbatim quote when the user gave one._",
  },
  {
    key: "§3 Directives (this session)",
    heading: "## §3 Directives (this session)",
    italic:
      "_This session's specific working style. Project-level rules are in projects/<pid>/MEMORY.md — do not duplicate them here. Only put items that are session-specific._",
  },
  {
    key: "§4 Task tree",
    heading: "## §4 Task tree",
    italic:
      "_Hierarchical view of tasks with current focus marked. Pulled from task tool's DB; one bullet per top-level task with status + summary. Append ` (progress: tasks/<id>/progress.md)` so the next agent can `read` the per-task journal directly. Indent sub-tasks two spaces under their parent._",
  },
  {
    key: "§5 Current work",
    heading: "## §5 Current work",
    italic:
      "_Description of what was being done immediately before this checkpoint. Mention specific file paths and code locations._",
  },
  {
    key: "§6 Files and code sections",
    heading: "## §6 Files and code sections",
    italic: "_Files actively being read or modified. List with one-line purpose._",
  },
  {
    key: "§7 Discovered knowledge (cross-task)",
    heading: "## §7 Discovered knowledge (cross-task)",
    italic:
      "_Facts learned during this session that may apply to future tasks. Items here are candidates for promotion to projects/<pid>/MEMORY.md if they prove durable._",
  },
  {
    key: "§8 Errors and fixes",
    heading: "## §8 Errors and fixes",
    italic: "_Errors encountered this session and how they were resolved. Newest first._",
  },
  {
    key: "§9 Live resources",
    heading: "## §9 Live resources",
    italic:
      "_Runtime state: branch, uncommitted files, running processes, temp artifacts. Most volatile — don't dwell on details that change every minute._",
  },
  {
    key: "§10 Design decisions and discussion outcomes",
    heading: "## §10 Design decisions and discussion outcomes",
    italic:
      "_Decisions reached through discussion that produced no immediate code/file artifact. Captures user intent or trade-off rationale future agents need to understand \"why we did it this way\". Promote to MEMORY.md ## Architecture decisions when proven cross-session-durable._",
  },
  {
    key: "§11 Open notes",
    heading: "## §11 Open notes",
    italic:
      "_Writer-curated catch-all for items that don't fit §1-§10. Quotes from conversation, unresolved questions, micro-observations, miscellaneous. Cleaner than letting orphan content pollute §3 or §7. May be empty for many checkpoints._",
  },
]

function sanitizeSingleLine(text: string, maxLen = 220): string {
  const clean = text.replace(/\s+/g, " ").trim()
  if (clean.length <= maxLen) return clean
  const window = clean.slice(0, maxLen)
  const minSent = Math.floor(maxLen * 0.55)
  let bestSent = -1
  for (const m of window.matchAll(/[.!?](?:\s|$)/g)) {
    if ((m.index ?? 0) + m[0].length >= minSent) {
      bestSent = (m.index ?? 0) + m[0].length
    }
  }
  if (bestSent > 0) {
    const cand = window.slice(0, bestSent).trim()
    if ((cand.match(/`/g) ?? []).length % 2 === 0) return cand
  }
  const cut = window.slice(0, Math.max(1, maxLen - 1))
  const lastSpace = cut.lastIndexOf(" ")
  let trimmed = lastSpace > Math.floor(maxLen * 0.45) ? cut.slice(0, lastSpace).replace(/[\s,;:-]+$/, "") : cut
  if ((trimmed.match(/`/g) ?? []).length % 2 === 1) {
    const bt = trimmed.lastIndexOf("`")
    if (bt > 0) trimmed = trimmed.slice(0, bt).replace(/[\s,;:-]+$/, "")
  }
  return trimmed + "…"
}

function formatCuratedFactBullet(k: CuratedFactItem, maxLen = 520): string | null {
  const rawBody = stripPromptXmlWrappers(String(k.fact || k.summary || ""))
  if (!rawBody || /<USER_REQUEST>|<CONTEXT_SUMMARY>|<SYSTEM_MESSAGE>/i.test(rawBody)) return null
  const headline = String(k.headline || "").replace(/\s+/g, " ").trim().replace(/^[*:-]+|[*:-]+$/g, "")
  const cites = Array.isArray(k.citations)
    ? k.citations
        .slice(0, 4)
        .map((c) => String(c || "").replace(/\s+/g, " ").trim().replace(/^`+|`+$/g, ""))
        .filter((c) => c && !rawBody.includes(c))
        .map((c) => `\`${c}\``)
    : []
  const citeSuffix = cites.length > 0 ? ` (${cites.join(", ")})` : ""
  const base = headline ? `**${headline}:** ${rawBody}${citeSuffix}` : `${rawBody}${citeSuffix}`
  return `- ${sanitizeSingleLine(base, maxLen)}`
}

function isCommitmentPrompt(text: string): boolean {
  const trimmed = text.trim()
  if (!trimmed) return false
  if (trimmed.startsWith("/goal")) return true
  if (INSPECTION_ONLY_RE.test(trimmed) && !COMMITMENT_VERB_RE.test(trimmed)) return false
  return COMMITMENT_VERB_RE.test(trimmed)
}

function extractExistingSectionBodies(markdown: string): Record<string, string> {
  const bodies: Record<string, string> = {}
  if (!markdown.trim()) return bodies
  const sectionRe = /^## (.+)$/gm
  const hits: Array<{ title: string; start: number; bodyStart: number }> = []
  let m: RegExpExecArray | null
  while ((m = sectionRe.exec(markdown)) !== null) {
    hits.push({
      title: m[1].trim(),
      start: m.index,
      bodyStart: m.index + m[0].length,
    })
  }
  for (let i = 0; i < hits.length; i++) {
    const end = i + 1 < hits.length ? hits[i + 1].start : markdown.length
    const raw = markdown.slice(hits[i].bodyStart, end).trim()
    // Strip leading italic instruction line if present
    const lines = raw.split("\n")
    const stripped =
      lines.length > 0 && lines[0].trim().startsWith("_") && lines[0].trim().endsWith("_")
        ? lines.slice(1).join("\n").trim()
        : raw
    bodies[hits[i].title] = stripped
  }
  return bodies
}

function stripPromptXmlWrappers(raw: string): string {
  return String(raw || "")
    .replace(/<CONTEXT_SUMMARY>[\s\S]*?<\/CONTEXT_SUMMARY>/gi, " ")
    .replace(/<SYSTEM_MESSAGE>[\s\S]*?<\/SYSTEM_MESSAGE>/gi, " ")
    .replace(/<ADDITIONAL_METADATA>[\s\S]*?<\/ADDITIONAL_METADATA>/gi, " ")
    .replace(/<\/?USER_REQUEST>/gi, " ")
    .replace(/\[INTERCOM[^\]]*\][^\n]*/gi, " ")
    .replace(/\s+/g, " ")
    .trim()
}

const _MUTATING_TOOL_NAMES = new Set([
  "write_file",
  "edit_file",
  "replace_file_content",
  "multi_replace_file_content",
  "apply_edits",
  "mcp_agy-fast_fast_apply_edits",
  "writeToFile",
  "replaceFileContent",
  "editFile",
  "replace_symbol_body",
  "insert_before_symbol",
  "insert_after_symbol",
])

function isNoiseCheckpointError(line: string): boolean {
  const s = line.trim()
  if (!s) return true
  if (/\[TURN-0 SNAPCOMPACT WAKEUP/i.test(s)) return true
  if (/ONE-SHOT RE-ANCHOR;\s*RETRY TOOL IMMEDIATELY/i.test(s)) return true
  return false
}

function isConversationalPromptNoise(line: string): boolean {
  const s = line.trim().replace(/^[-*>\s]+/, "")
  if (!s) return true
  if (/^learning proposal approved\b/i.test(s)) return true
  if (/\b(?:i honestly haven't read it|i'm just going to trust you|give me the \/goal-prompt)\b/i.test(s)) return true
  if (/^ok great\b/i.test(s) && s.length < 180) return true
  return false
}

function normalizeBulletDedupKey(line: string): string {
  return line
    .trim()
    .replace(/^[-*>\s]+/, "")
    .replace(/…/g, "...")
    .replace(/\.{3,}$/, "")
    .replace(/\*\*/g, "")
    .replace(/\s+/g, " ")
    .toLowerCase()
    .slice(0, 140)
}

function isEphemeralArtifactPath(fp: string): boolean {
  const p = fp.trim()
  if (!p) return true
  if (p.startsWith("/tmp/")) return true
  if (p.includes("/.system_generated/")) return true
  if (p.includes("/browser_evidence/")) return true
  if (p.includes("/state/agy-ct/")) return true
  if (/\/reports\/epochseal-.*live-pilot/i.test(p)) return true
  return false
}

function isBenchedOrNoisyLiteral(lit: string): boolean {
  const s = lit.trim()
  if (!s) return true
  if (/<[^>]+>/.test(s)) return true
  if (/^--(?:print|dry-run|apply|model|effort)$/i.test(s)) return true
  if (process.env.AGY_ENABLE_SEMANTICA_V7 !== "1" && /semantica/i.test(s)) return true
  if (s.startsWith("/") && !fs.existsSync(s)) return true
  return false
}

function isReadOnlyShellCommand(cmd: string): boolean {
  const head = cmd.trim().split(/[\s;|&]+/)[0]?.toLowerCase() ?? ""
  return ["ls", "cat", "wc", "stat", "ps", "ss", "head", "tail", "echo", "find", "grep", "rg", "pwd", "which"].includes(head)
}

function parseTranscriptDeterministic(transcriptPath?: string): ParsedTranscriptSlice {
  const res: ParsedTranscriptSlice = {
    maxStep: 0,
    userTurns: [],
    latestCommitmentTurn: null,
    latestUserTurn: null,
    filesTouched: new Map(),
    commandsRun: [],
    errorsAndFixes: [],
    exactLiterals: [],
    designDecisions: [],
    discoveredKnowledge: [],
    taskSteps: [],
    latestAssistantSummary: null,
  }
  if (!transcriptPath || !fs.existsSync(transcriptPath)) return res

  const raw = fs.readFileSync(transcriptPath, "utf-8")
  const literalSet = new Set<string>()
  const decisionSet = new Set<string>()
  const discoverySet = new Set<string>()
  const errSeen = new Set<string>()
  const mutatedFiles = new Map<string, string>()
  const readOnlyFiles = new Map<string, string>()

  const pushUniqueError = (line: string): void => {
    if (isNoiseCheckpointError(line)) return
    const clean = sanitizeSingleLine(line, 190)
    if (!clean || isNoiseCheckpointError(clean)) return
    const key = clean
      .replace(/^Step\s+\d+\s*:?\s*/i, "")
      .replace(/compaction=#\d+/gi, "compaction=#N")
      .replace(/active=[\d.]+%/gi, "active=N%")
      .toLowerCase()
    if (!key || errSeen.has(key)) return
    errSeen.add(key)
    res.errorsAndFixes.unshift(clean)
  }

  const trackFile = (fp: string, action: string): void => {
    if (!fp || isEphemeralArtifactPath(fp)) return
    if (_MUTATING_TOOL_NAMES.has(action)) {
      mutatedFiles.set(fp, action)
    } else {
      readOnlyFiles.set(fp, action || "accessed")
    }
  }

  const recordToolCalls = (calls: unknown): void => {
    if (!Array.isArray(calls)) return
    for (const c of calls) {
      const callObj = c as Record<string, unknown>
      const name = String(callObj?.name ?? "")
      const argsRaw = callObj?.argumentsJson ?? callObj?.arguments ?? callObj?.args
      let args: Record<string, unknown> = {}
      if (typeof argsRaw === "string") {
        try {
          args = JSON.parse(argsRaw) as Record<string, unknown>
        } catch {
          // ignore unparseable args
        }
      } else if (argsRaw && typeof argsRaw === "object") {
        args = argsRaw as Record<string, unknown>
      }
      // Unwrap call_mcp_tool cleanly
      let effName = name
      let effArgs = args
      if (name === "call_mcp_tool") {
        const sub = String(args.ToolName ?? "")
        const subRaw = args.Arguments
        if (sub) effName = sub
        if (typeof subRaw === "string") {
          try {
            effArgs = JSON.parse(subRaw) as Record<string, unknown>
          } catch {
            // ignore
          }
        } else if (subRaw && typeof subRaw === "object") {
          effArgs = subRaw as Record<string, unknown>
        }
      }
      const fp = String(effArgs.Path ?? effArgs.path ?? effArgs.TargetFile ?? effArgs.file_path ?? "")
      if (fp) {
        trackFile(fp, effName || "accessed")
      }
      const editsArr = effArgs.edits
      if (Array.isArray(editsArr)) {
        for (const ed of editsArr) {
          if (ed && typeof ed === "object" && typeof (ed as Record<string, unknown>).path === "string") {
            trackFile(String((ed as Record<string, unknown>).path), effName || "apply_edits")
          }
        }
      }
      const cmd = String(effArgs.CommandLine ?? effArgs.command ?? "")
      if (cmd) {
        res.commandsRun.push(sanitizeSingleLine(cmd, 140))
      }
      // Capture live task checklist from update_steps -> populates §4 Task tree
      if (effName === "update_steps" && Array.isArray(effArgs.steps)) {
        const parsedSteps: Array<{ title: string; status: string }> = []
        for (const st of effArgs.steps) {
          if (st && typeof st === "object") {
            const title = sanitizeSingleLine(String((st as Record<string, unknown>).title ?? ""), 100)
            const status = String((st as Record<string, unknown>).status ?? "pending")
            if (title) parsedSteps.push({ title, status })
          }
        }
        if (parsedSteps.length > 0) res.taskSteps = parsedSteps
      }
      // Capture structured decisions & verified facts -> populates §7 & §10 cleanly (zero raw user chatter!)
      // V7 Semantica scraping is strictly benched OFF unless AGY_ENABLE_SEMANTICA_V7=1
      if (
        process.env.AGY_ENABLE_SEMANTICA_V7 === "1" &&
        (effName === "semantica_record_decision" || effName === "semantica_override_decision")
      ) {
        const outcome = sanitizeSingleLine(String(effArgs.outcome ?? effArgs.invariant_expr ?? effArgs.scenario ?? ""), 180)
        if (outcome) decisionSet.add(`[Semantica] ${outcome}`)
      } else if (effName === "tdai_store_fact") {
        const title = sanitizeSingleLine(String(effArgs.title ?? ""), 70)
        const body = sanitizeSingleLine(String(effArgs.text ?? ""), 140)
        if (body) discoverySet.add(title ? `${title}: ${body}` : body)
      } else if (effName === "tdai_checkpoint") {
        const dec = sanitizeSingleLine(String(effArgs.decisions ?? ""), 180)
        if (dec) decisionSet.add(`[Checkpoint] ${dec}`)
      }
    }
  }

  const allLines = raw.split("\n")
  // Tail-window cap for huge transcripts (50MB+): scan older lines ONLY for USER_INPUT active intent,
  // and run full tool/error/file extraction strictly on the active recent window (last 2,500 lines).
  const tailStart = Math.max(0, allLines.length - 2500)
  for (let idx = 0; idx < allLines.length; idx++) {
    const line = allLines[idx]?.trim()
    if (!line) continue
    const inTail = idx >= tailStart
    if (!inTail && !line.includes("USER_INPUT") && !line.includes('"user"')) {
      continue
    }
    let entry: Record<string, unknown>
    try {
      entry = JSON.parse(line) as Record<string, unknown>
    } catch {
      continue
    }

    const step =
      typeof entry.step_index === "number"
        ? entry.step_index
        : typeof entry.stepIndex === "number"
          ? entry.stepIndex
          : typeof entry.step === "number"
            ? entry.step
            : idx
    if (step > res.maxStep) res.maxStep = step

    const stepType = String(entry.type ?? entry.stepType ?? entry.kind ?? "").toUpperCase()
    const sourceTag = String(entry.source ?? "").toUpperCase()

    // Extract USER_INPUT (skip SYSTEM / injected wrappers; strip XML tags cleanly)
    if ((stepType.includes("USER_INPUT") || entry.role === "user") && !sourceTag.startsWith("SYSTEM")) {
      const ui = (entry.userInput ?? entry.user_input ?? {}) as Record<string, unknown>
      let text = ""
      if (typeof ui.userResponse === "string") text = ui.userResponse
      else if (typeof entry.text === "string") text = entry.text
      else if (typeof entry.content === "string") text = entry.content
      else if (Array.isArray(ui.items)) {
        text = ui.items
          .map((it) => (typeof it === "string" ? it : String((it as Record<string, unknown>)?.text ?? "")))
          .filter(Boolean)
          .join("\n")
      }
      const reqMatch = text.match(/<USER_REQUEST>\s*([\s\S]*?)\s*<\/USER_REQUEST>/)
      if (reqMatch) text = reqMatch[1]
      text = stripPromptXmlWrappers(text)
      if (text && !INJECTED_USER_PREFIXES.some((p) => text.startsWith(p))) {
        res.userTurns.push({ step, text })
        res.latestUserTurn = text
        if (isCommitmentPrompt(text)) {
          res.latestCommitmentTurn = text
        }
      }
      continue
    }
    if (!inTail) continue

    // Extract PLANNER_RESPONSE (support BOTH Antigravity top-level `entry.tool_calls` AND nested `plannerResponse.toolCalls`)
    if (stepType.includes("PLANNER_RESPONSE") || entry.role === "assistant") {
      const pr = (entry.plannerResponse ?? entry.planner_response ?? {}) as Record<string, unknown>
      const resp =
        (typeof pr.modifiedResponse === "string" && pr.modifiedResponse) ||
        (typeof pr.response === "string" && pr.response) ||
        (typeof entry.response === "string" && entry.response) ||
        (typeof entry.content === "string" && entry.content) ||
        (typeof entry.text === "string" && entry.text) ||
        ""
      const cleanResp = stripPromptXmlWrappers(resp)
      if (cleanResp) {
        res.latestAssistantSummary = sanitizeSingleLine(cleanResp, 240)
      }
      recordToolCalls(pr.toolCalls ?? pr.tool_calls)
      recordToolCalls(entry.toolCalls ?? entry.tool_calls)
      continue
    }

    // Also inspect top-level tool_calls on non-PLANNER steps
    recordToolCalls(entry.toolCalls ?? entry.tool_calls)

    // Extract tool steps & errors
    const runCmd = (entry.runCommand ?? entry.run_command) as Record<string, unknown> | undefined
    if (runCmd) {
      if (typeof runCmd.commandLine === "string") {
        res.commandsRun.push(sanitizeSingleLine(runCmd.commandLine, 140))
      }
      const exitCode = typeof runCmd.exitCode === "number" ? runCmd.exitCode : 0
      const outObj = runCmd.combinedOutput as Record<string, unknown> | undefined
      const outText =
        (typeof outObj?.full === "string" ? outObj.full : "") ||
        (typeof runCmd.output === "string" ? runCmd.output : "")
      if (exitCode !== 0 || /\b(error|failed|exception|traceback)\b/i.test(outText.slice(0, 400))) {
        pushUniqueError(
          `Step ${step} (\`exit=${exitCode}\`): ${sanitizeSingleLine(outText || String(runCmd.commandLine ?? "command failed"), 180)}`,
        )
      } else if (exitCode === 0 && /\b(PASS|OK|VERIFIED|Ran \d+ tests)\b/.test(outText.slice(0, 600))) {
        discoverySet.add(
          `Verified \`exit=0\` (${sanitizeSingleLine(String(runCmd.commandLine ?? "check"), 70)}): ${sanitizeSingleLine(outText, 110)}`,
        )
      }
    }

    // Antigravity TOOL_RESPONSE / flat output entries
    const flatOut = typeof entry.tool_output === "string" ? entry.tool_output : typeof entry.output === "string" ? entry.output : ""
    if (flatOut) {
      if (/\bCommand exited with code 0\b/.test(flatOut) && /\b(PASS|OK|VERIFIED|Ran \d+ tests)\b/.test(flatOut)) {
        discoverySet.add(`Step ${step} verified pass: ${sanitizeSingleLine(flatOut, 150)}`)
      } else if (/\bCommand exited with code [1-9]/.test(flatOut)) {
        pushUniqueError(`Step ${step}: ${sanitizeSingleLine(flatOut, 180)}`)
      }
    }

    // Direct file paths on edit/write/read steps
    for (const field of ["writeToFile", "replaceFileContent", "viewFile", "editFile"]) {
      const obj = entry[field] as Record<string, unknown> | undefined
      if (obj) {
        const fp = String(obj.targetFile ?? obj.path ?? obj.absolutePath ?? "")
        if (fp) trackFile(fp, field)
      }
    }
    if (typeof entry.error === "string" && entry.error.trim()) {
      pushUniqueError(`Step ${step}: ${sanitizeSingleLine(entry.error, 180)}`)
    }
  }

  // Extract §3 exact literals ONLY from the most recent 5 user turns (zero stale step-0 V7 blueprint leaks)
  for (const ut of res.userTurns.slice(-5)) {
    for (const match of ut.text.matchAll(EXACT_LITERAL_RE)) {
      let lit = match[0].replace(/[.,;]+$/, "")
      // Trim unbalanced trailing closing delimiters when no matching opener exists (v6.2.3)
      while (
        (lit.endsWith(")") && !lit.includes("(")) ||
        (lit.endsWith("}") && !lit.includes("{")) ||
        (lit.endsWith("]") && !lit.includes("["))
      ) {
        lit = lit.slice(0, -1)
      }
      if (lit.length >= 6 && lit.length <= 160 && !isBenchedOrNoisyLiteral(lit)) {
        literalSet.add(lit)
      }
    }
  }
  // Prefer actual mutated source files in §6; fall back to non-ephemeral read files if few edits
  for (const [fp, act] of mutatedFiles.entries()) res.filesTouched.set(fp, act)
  if (res.filesTouched.size < 10) {
    for (const [fp, act] of readOnlyFiles.entries()) {
      if (!res.filesTouched.has(fp)) res.filesTouched.set(fp, act)
    }
  }

  res.exactLiterals = [...literalSet].slice(-20)
  res.designDecisions = [...decisionSet].slice(-12)
  res.discoveredKnowledge = [...discoverySet].slice(-12)
  res.commandsRun = [...new Set(res.commandsRun)].slice(-15)
  res.errorsAndFixes = res.errorsAndFixes.slice(0, 12)
  return res
}

function readSubagentProgressJournals(
  sessionDir: string,
): Array<{
  taskId: string
  writtenAt: number
  summary: string
  verbatimCommands: string[]
  discoveries: string[]
}> {
  const tasksDir = path.join(sessionDir, "tasks")
  if (!fs.existsSync(tasksDir)) return []
  const out: Array<{
    taskId: string
    writtenAt: number
    summary: string
    verbatimCommands: string[]
    discoveries: string[]
  }> = []

  for (const dirent of fs.readdirSync(tasksDir, { withFileTypes: true })) {
    if (!dirent.isDirectory()) continue
    const progPath = path.join(tasksDir, dirent.name, "progress.md")
    if (!fs.existsSync(progPath)) continue
    const body = fs.readFileSync(progPath, "utf-8")
    const fm = body.match(/^---\nwritten-at:\s*(\d+)\n---/)
    const writtenAt = fm ? Number(fm[1]) : Math.floor(fs.statSync(progPath).mtimeMs)
    const summaryMatch = body.match(/short summary:\s*(.+)$/m)
    const summary = summaryMatch ? summaryMatch[1].trim() : `Task ${dirent.name}`

    const cmdSec = body.match(/## §4 Verbatim commands([\s\S]*?)(?=\n## §5|$)/)
    const verbatimCommands: string[] = []
    if (cmdSec) {
      for (const m of cmdSec[1].matchAll(/```[^\n]*\n([\s\S]*?)```/g)) {
        const cmd = m[1].trim()
        if (cmd) verbatimCommands.push(cmd)
      }
    }

    const discSec = body.match(/## §5 Outcome and discoveries([\s\S]*)$/)
    const discoveries: string[] = []
    if (discSec) {
      for (const line of discSec[1].split("\n")) {
        const t = line.trim()
        if (t.startsWith("- ")) discoveries.push(t.slice(2).trim())
      }
    }

    out.push({
      taskId: dirent.name,
      writtenAt,
      summary,
      verbatimCommands,
      discoveries,
    })
  }
  return out
}

function readSafeGitResources(worktree?: string): string {
  const home = path.resolve(os.homedir())
  if (!worktree) return "- Workspace git root: (not provided; $HOME/.git excluded per BUG-ES-10)"
  const resolved = path.resolve(worktree)
  if (resolved === home) {
    return "- Workspace git root: (excluded: $HOME/.git banned per BUG-ES-10)"
  }
  try {
    const top = execFileSync("git", ["-C", resolved, "rev-parse", "--show-toplevel"], {
      encoding: "utf-8",
      timeout: 1500,
      stdio: ["ignore", "pipe", "ignore"],
    }).trim()
    if (path.resolve(top) === home) {
      return "- Workspace git root: (excluded: resolved to $HOME/.git per BUG-ES-10)"
    }
    const branch = execFileSync("git", ["-C", top, "rev-parse", "--abbrev-ref", "HEAD"], {
      encoding: "utf-8",
      timeout: 1500,
      stdio: ["ignore", "pipe", "ignore"],
    }).trim()
    const head = execFileSync("git", ["-C", top, "rev-parse", "--short=7", "HEAD"], {
      encoding: "utf-8",
      timeout: 1500,
      stdio: ["ignore", "pipe", "ignore"],
    }).trim()
    const statusOut = execFileSync("git", ["-C", top, "status", "--short"], {
      encoding: "utf-8",
      timeout: 1500,
      stdio: ["ignore", "pipe", "ignore"],
    })
      .trim()
      .split("\n")
      .filter(Boolean)
    const dirtySummary =
      statusOut.length === 0
        ? "clean"
        : `${statusOut.length} dirty (${statusOut.slice(0, 6).join(", ")}${statusOut.length > 6 ? ", ..." : ""})`
    return `- Repo: \`${top}\` | Branch: \`${branch}\` @ \`${head}\` | Status: ${dirtySummary}`
  } catch {
    return `- Workspace: \`${resolved}\` (not a git repository)`
  }
}

function buildSectionMarkdown(sections: Record<string, string>): string {
  const chunks: string[] = [
    "# Session checkpoint",
    "_Generated by checkpoint writer; structure preserved across updates. Edit only content under italic instructions._",
    "",
  ]
  for (const def of CHECKPOINT_HEADERS) {
    const body = (sections[def.key] ?? "").trim() || "(none)"
    chunks.push(def.heading, def.italic, "", body, "")
  }
  return chunks.join("\n").trimEnd() + "\n"
}

function slugifyTopic(sectionKey: string): string {
  return (
    sectionKey
      .toLowerCase()
      .replace(/^§\d+\s*/, "")
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 32) || "overflow"
  )
}

function applyDeterministicSplitover(input: {
  sections: Record<string, string>
  sessionDir: string
  maxCheckpointTokens: number
  sectionBudgets: Record<string, number>
}): { markdown: string; shardsCreated: string[] } {
  const shardsCreated: string[] = []
  const working = { ...input.sections }

  const spillSection = (key: string, targetTokens: number): boolean => {
    const body = working[key] ?? ""
    if (!body || body === "(none)" || body === "(none yet)") return false
    const lines = body.split("\n")
    const existingIndexLines = lines.filter((l) => /^- See \S+\.md \(\d+/.test(l.trim()))
    const contentLines = lines.filter((l) => !/^- See \S+\.md \(\d+/.test(l.trim()))
    if (contentLines.length <= 2) return false

    // Keep the most recent/important lines within budget, spill the older tail
    const keepCount = Math.max(1, Math.min(contentLines.length - 1, Math.floor(contentLines.length * 0.35)))
    const kept = contentLines.slice(0, keepCount)
    const spilled = contentLines.slice(keepCount)
    if (spilled.length === 0) return false

    const topicSlug = slugifyTopic(key)
    const shardName = `checkpoint-${topicSlug}.md`
    const shardPath = path.join(input.sessionDir, shardName)
    const existingShard = fs.existsSync(shardPath) ? fs.readFileSync(shardPath, "utf-8").trim() : ""
    const shardHeader = `# Checkpoint spillover — ${key}`
    // Deduplicate shard bullets (normalizing ... vs …) & cap shard growth to 200 unique bullets (D-M9)
    const dedupShardMap = new Map<string, string>()
    const addShardBullet = (rawLine: string) => {
      const tr = rawLine.trim()
      if (!tr || tr.startsWith("# ") || tr === "---" || isNoiseCheckpointError(tr) || isConversationalPromptNoise(tr)) return
      const dk = normalizeBulletDedupKey(tr)
      if (!dk || dedupShardMap.has(dk)) return
      dedupShardMap.set(dk, tr)
    }
    if (existingShard) {
      for (const ln of existingShard.split("\n")) addShardBullet(ln)
    }
    for (const ln of spilled) addShardBullet(ln)
    const uniqueShardLines = [...dedupShardMap.values()].slice(-200)
    const shardContent = `${shardHeader}\n\n${uniqueShardLines.join("\n")}\n`

    atomicWriteFileSync(shardPath, shardContent)
    if (!shardsCreated.includes(shardName)) shardsCreated.push(shardName)

    const summaryText = sanitizeSingleLine(spilled[0].replace(/^[-*>\s]+/, ""), 72)
    const newIndexLine = `- See ${shardName} (${uniqueShardLines.length} entries) — ${summaryText}`
    const mergedIndex = [...existingIndexLines.filter((l) => !l.includes(shardName)), newIndexLine]

    let nextBody = [...kept, ...mergedIndex].join("\n")
    // If still over section target, keep only first line + index pointers
    if (Token.estimate(nextBody) > targetTokens && kept.length > 1) {
      nextBody = [kept[0], ...mergedIndex].join("\n")
    }
    working[key] = nextBody
    return true
  }

  // Pass 1: enforce per-section budgets
  for (const [secKey, budget] of Object.entries(input.sectionBudgets)) {
    const body = working[secKey] ?? ""
    if (Token.estimate(`## ${secKey}\n${body}`) > budget) {
      spillSection(secKey, Math.max(80, budget - 40))
    }
  }

  // Pass 2: enforce overall checkpoint budget (default 11,000 tokens)
  let markdown = buildSectionMarkdown(working)
  const spillOrder = [
    "§11 Open notes",
    "§10 Design decisions and discussion outcomes",
    "§7 Discovered knowledge (cross-task)",
    "§8 Errors and fixes",
    "§6 Files and code sections",
    "§5 Current work",
    "§4 Task tree",
    "§3 Directives (this session)",
  ]
  for (const key of spillOrder) {
    if (Token.estimate(markdown) <= input.maxCheckpointTokens) break
    if (spillSection(key, 300)) {
      markdown = buildSectionMarkdown(working)
    }
  }

  // Final hard guard if a single massive line still exceeds overall cap
  if (Token.estimate(markdown) > input.maxCheckpointTokens) {
    for (const key of spillOrder) {
      if (Token.estimate(markdown) <= input.maxCheckpointTokens) break
      const body = working[key] ?? ""
      if (body.length > 800) {
        const shardName = `checkpoint-${slugifyTopic(key)}.md`
        const shardPath = path.join(input.sessionDir, shardName)
        atomicWriteFileSync(shardPath, `# Checkpoint spillover — ${key}\n\n${body}\n`)
        if (!shardsCreated.includes(shardName)) shardsCreated.push(shardName)
        working[key] = `- See ${shardName} (1 entries) — full section spilled to stay under ${input.maxCheckpointTokens} tokens`
        markdown = buildSectionMarkdown(working)
      }
    }
  }

  return { markdown, shardsCreated }
}

function acquireLock(lockPath: string, timeoutMs = 4000): number {
  fs.mkdirSync(path.dirname(lockPath), { recursive: true })
  const deadline = Date.now() + timeoutMs
  while (true) {
    try {
      const fd = fs.openSync(lockPath, "wx", 0o600)
      fs.writeSync(fd, `${process.pid}\n${Date.now()}\n`)
      return fd
    } catch (err) {
      const code = (err as NodeJS.ErrnoException).code
      if (code !== "EEXIST") throw err
      // Clean stale lock older than 60s
      try {
        const st = fs.statSync(lockPath)
        if (Date.now() - st.mtimeMs > 60_000) {
          fs.unlinkSync(lockPath)
          continue
        }
      } catch {
        // race harmless
      }
      if (Date.now() >= deadline) {
        throw new Error(`CHECKPOINT_LOCK_TIMEOUT: ${lockPath}`)
      }
      Bun.sleepSync(25)
    }
  }
}

function releaseLock(fd: number, lockPath: string): void {
  try {
    fs.closeSync(fd)
  } catch {
    // ignore
  }
  try {
    fs.unlinkSync(lockPath)
  } catch {
    // ignore
  }
}

function validateCheckpointStructure(markdown: string): Violation[] {
  const violations: Violation[] = []
  for (const def of CHECKPOINT_HEADERS) {
    if (!markdown.includes(def.heading)) {
      violations.push({
        file: "checkpoint.md",
        rule: "subsection-missing",
        severity: "error",
        detail: `Missing required heading "${def.heading}"`,
      })
    }
  }
  // §1 must contain a verbatim blockquote when non-empty
  const sec1Match = markdown.match(/## §1 Active intent[\s\S]*?(?=\n## §2|$)/)
  if (sec1Match && !sec1Match[0].includes("(none") && !/^>\s+/m.test(sec1Match[0])) {
    violations.push({
      file: "checkpoint.md",
      rule: "directive-not-revised",
      severity: "error",
      detail: "§1 Active intent must preserve verbatim blockquote (> \"...\")",
    })
  }
  // §2 must not be pure filler
  const sec2Match = markdown.match(/## §2 Next concrete action[\s\S]*?(?=\n## §3|$)/)
  if (sec2Match) {
    const bodyLines = sec2Match[0]
      .split("\n")
      .slice(2)
      .map((l) => l.trim())
      .filter((l) => l && !l.startsWith("_"))
    if (bodyLines.length === 1 && NEXT_FILLER_PATTERNS.some((re) => re.test(bodyLines[0]))) {
      violations.push({
        file: "checkpoint.md",
        rule: "next-filler",
        severity: "error",
        detail: `§2 Next concrete action cannot be filler "${bodyLines[0]}"`,
      })
    }
  }
  violations.push(...validateProgress(markdown, "checkpoint.md"))
  return violations
}

export async function writeHydrogenParagonCheckpoint(
  input: WriteCheckpointInput,
): Promise<WriteCheckpointResult> {
  const sessionDir = path.join(input.memoryRoot, "sessions", input.convId)
  const projectDir = path.join(input.memoryRoot, "projects", input.projectId)
  const ckptPath = path.join(sessionDir, "checkpoint.md")
  const memPath = path.join(projectDir, "MEMORY.md")
  const notesFile = path.join(sessionDir, "notes.md")
  const lockPath = path.join(sessionDir, ".checkpoint.lock")

  fs.mkdirSync(sessionDir, { recursive: true })
  fs.mkdirSync(projectDir, { recursive: true })

  const lockFd = acquireLock(lockPath)
  try {
    const existingCkpt = fs.existsSync(ckptPath) ? fs.readFileSync(ckptPath, "utf-8") : ""
    const prevSections = extractExistingSectionBodies(existingCkpt)
    const parsed = parseTranscriptDeterministic(input.transcriptPath)
    const progressJournals = readSubagentProgressJournals(sessionDir)

    // Read notes.md scratchpad if present and non-template
    let rawNotes = ""
    let hasUserNotes = false
    if (fs.existsSync(notesFile)) {
      rawNotes = fs.readFileSync(notesFile, "utf-8").trim()
      const templateNorm = NOTES_TEMPLATE.trim()
      if (rawNotes && rawNotes !== templateNorm && rawNotes.length > templateNorm.length) {
        hasUserNotes = true
      }
    }

    // 70% DETERMINISTIC LOSSLESS EXTRACTION (never hallucinates, preserves exact tokens)
    const sections: Record<string, string> = {}

    // §1 Active intent — Rule 1.5: preserve prior §1 on pure inspection-style user queries
    if (parsed.latestCommitmentTurn) {
      const verbatim = parsed.latestCommitmentTurn
      if (verbatim.length > 260) {
        sections["§1 Active intent"] =
          `> "${verbatim.slice(0, 260).replace(/\n+/g, " ")}..."\n\n` +
          `(Verbatim length: ${verbatim.length} chars; step=${parsed.maxStep})`
      } else {
        sections["§1 Active intent"] = `> "${verbatim.replace(/\n+/g, " ")}"`
      }
    } else if (prevSections["§1 Active intent"] && prevSections["§1 Active intent"] !== "(none yet)") {
      sections["§1 Active intent"] = prevSections["§1 Active intent"]
    } else if (parsed.latestUserTurn) {
      sections["§1 Active intent"] = `> "${sanitizeSingleLine(parsed.latestUserTurn, 260)}"`
    } else {
      sections["§1 Active intent"] = "(none yet)"
    }

    // §2 Next concrete action — concrete, zero filler, prefer active task step over read-only shell commands (D-M5)
    const nextParts: string[] = []
    const activeTask = parsed.taskSteps.find((t) => t.status === "in_progress") ?? parsed.taskSteps.find((t) => t.status === "pending")
    const meaningfulCmd = [...parsed.commandsRun].reverse().find((c) => !isReadOnlyShellCommand(c))
    if (activeTask) {
      nextParts.push(`Execute active step: ${activeTask.title} (${activeTask.status}) and verify acceptance checks.`)
    } else if (parsed.filesTouched.size > 0) {
      const lastFile = [...parsed.filesTouched.keys()].pop()
      nextParts.push(`Resume implementation and verification on \`${lastFile}\` at step ${parsed.maxStep}.`)
    } else if (meaningfulCmd) {
      nextParts.push(`Continue execution after \`${meaningfulCmd}\` and verify acceptance checks.`)
    } else if (prevSections["§2 Next concrete action"] && prevSections["§2 Next concrete action"] !== "(none yet)") {
      nextParts.push(prevSections["§2 Next concrete action"])
    } else {
      nextParts.push(`Inspect active session state for \`${input.convId}\` and execute §1 active intent.`)
    }
    sections["§2 Next concrete action"] = nextParts.join("\n")

    // §3 Directives (this session) — exact-form constraint literals copied verbatim
    const directives: string[] = []
    if (parsed.exactLiterals.length > 0) {
      directives.push("Exact-form literals pinned verbatim:")
      for (const lit of parsed.exactLiterals) {
        directives.push(`- \`${lit}\``)
      }
    }
    if (directives.length === 0 && prevSections["§3 Directives (this session)"]) {
      sections["§3 Directives (this session)"] = prevSections["§3 Directives (this session)"]
    } else {
      sections["§3 Directives (this session)"] = directives.length ? directives.join("\n") : "(none)"
    }

    // §4 Task tree — reconciled from tasks/<TID>/progress.md + live update_steps checklist
    const taskLines: string[] = []
    for (const pj of progressJournals) {
      taskLines.push(
        `- ✅ ${pj.taskId} ${pj.summary} (progress: tasks/${pj.taskId}/progress.md, last-reconciled-written-at: ${pj.writtenAt})`,
      )
    }
    for (const tsItem of parsed.taskSteps) {
      const icon = tsItem.status === "done" ? "✅" : tsItem.status === "in_progress" ? "🔄" : tsItem.status === "failed" ? "❌" : "⏳"
      taskLines.push(`- ${icon} [${tsItem.status}] ${tsItem.title}`)
    }
    if (taskLines.length === 0 && prevSections["§4 Task tree"] && prevSections["§4 Task tree"] !== "(none yet)") {
      sections["§4 Task tree"] = prevSections["§4 Task tree"]
    } else {
      sections["§4 Task tree"] = taskLines.length ? [...new Set(taskLines)].join("\n") : "(none yet)"
    }

    // §5 Current work — summary + verbatim commands from subagent progress §4
    const workLines: string[] = []
    if (parsed.latestAssistantSummary) {
      workLines.push(`- Latest activity (step ${parsed.maxStep}, threshold ${input.threshold}%): ${parsed.latestAssistantSummary}`)
    }
    for (const cmd of parsed.commandsRun.slice(-6)) {
      workLines.push(`- Executed: \`${cmd}\``)
    }
    for (const pj of progressJournals) {
      for (const vc of pj.verbatimCommands) {
        workLines.push(`- Subagent ${pj.taskId} verbatim command:\n\`\`\`\n${vc}\n\`\`\``)
      }
    }
    sections["§5 Current work"] =
      workLines.length > 0
        ? workLines.join("\n")
        : prevSections["§5 Current work"] || `(active at step ${parsed.maxStep})`

    // §6 Files and code sections
    const fileLines: string[] = []
    for (const [fp, action] of parsed.filesTouched.entries()) {
      fileLines.push(`- \`${fp}\`: ${action}`)
    }
    sections["§6 Files and code sections"] =
      fileLines.length > 0
        ? fileLines.slice(-25).join("\n")
        : prevSections["§6 Files and code sections"] || "(none yet)"

    // §7 Discovered knowledge (cross-task) — strictly verified KEPT curated facts + structured tools (0 raw chat)
    const validReceipt =
      input.curatedVerdict &&
      input.curatedVerdict.schema === "CurationVerdictV1" &&
      /^[0-9a-f]{12,64}$/i.test(String(input.curatedVerdict.receipt_sha16 || "").trim())
        ? String(input.curatedVerdict.receipt_sha16).trim()
        : null
    const curatedKept = validReceipt && Array.isArray(input.curatedVerdict?.kept) ? input.curatedVerdict!.kept : []

    const discoveries: string[] = []
    const discSeen = new Set<string>()
    const addDiscovery = (rawLine: string) => {
      const clean = rawLine.trim()
      if (!clean || clean === "(none yet)") return
      if (/<USER_REQUEST>|<CONTEXT_SUMMARY>|<SYSTEM_MESSAGE>/i.test(clean)) return
      if (isConversationalPromptNoise(clean) || isNoiseCheckpointError(clean)) return
      const dk = normalizeBulletDedupKey(clean)
      if (!dk || discSeen.has(dk)) return
      discSeen.add(dk)
      discoveries.push(clean.startsWith("- ") ? clean : `- ${clean}`)
    }
    for (const k of curatedKept) {
      if (k.section === "§10") continue
      const bullet = formatCuratedFactBullet(k, 520)
      if (bullet) addDiscovery(bullet)
    }
    for (const d of parsed.discoveredKnowledge) {
      const clean = stripPromptXmlWrappers(d)
      if (clean) addDiscovery(clean)
    }
    for (const pj of progressJournals) {
      for (const d of pj.discoveries) {
        addDiscovery(`[${pj.taskId}] ${d}`)
      }
    }
    if (prevSections["§7 Discovered knowledge (cross-task)"] && prevSections["§7 Discovered knowledge (cross-task)"] !== "(none yet)") {
      for (const prevLn of prevSections["§7 Discovered knowledge (cross-task)"].split("\n")) {
        addDiscovery(prevLn)
      }
    }
    sections["§7 Discovered knowledge (cross-task)"] =
      discoveries.length > 0 ? discoveries.slice(0, 16).join("\n") : "(none yet)"

    // §8 Errors and fixes (newest first, strictly deduplicated, excluding SnapCompact wakeup re-anchors!)
    const errDedup = new Map<string, string>()
    const addErrLine = (rawLn: string) => {
      const clean = rawLn.trim()
      if (!clean || clean === "(none)" || isNoiseCheckpointError(clean)) return
      const norm = clean
        .replace(/^-\s*/, "")
        .replace(/^Step\s+\d+\s*:?\s*/i, "")
        .replace(/compaction=#\d+/gi, "compaction=#N")
        .replace(/active=[\d.]+%/gi, "active=N%")
        .toLowerCase()
      if (!norm || errDedup.has(norm)) return
      errDedup.set(norm, clean.startsWith("- ") ? clean : `- ${clean}`)
    }
    for (const e of parsed.errorsAndFixes) addErrLine(e)
    if (prevSections["§8 Errors and fixes"] && prevSections["§8 Errors and fixes"] !== "(none)") {
      for (const prevLn of prevSections["§8 Errors and fixes"].split("\n")) addErrLine(prevLn)
    }
    const errLines = [...errDedup.values()].slice(0, 12)
    sections["§8 Errors and fixes"] = errLines.length > 0 ? errLines.join("\n") : "(none)"

    // §9 Live resources
    const domainTag = input.domainSlug ? ` | domainSlug: ${input.domainSlug}` : ""
    sections["§9 Live resources"] = [
      readSafeGitResources(input.worktree),
      `- Checkpoint threshold: ${input.threshold}% | Session: \`${input.convId}\` | Watermark candidate step: ${parsed.maxStep}${domainTag}`,
    ].join("\n")

    // §10 Design decisions and discussion outcomes (verified KEPT §10 items + structured tools; ZERO raw chat prompts!)
    const decLines: string[] = []
    const decSeen = new Set<string>()
    const addDecision = (rawLine: string) => {
      const clean = rawLine.trim()
      if (!clean || clean === "(none yet)") return
      if (/<USER_REQUEST>|<CONTEXT_SUMMARY>|<SYSTEM_MESSAGE>/i.test(clean)) return
      if (isConversationalPromptNoise(clean) || isNoiseCheckpointError(clean)) return
      const dk = normalizeBulletDedupKey(clean)
      if (!dk || decSeen.has(dk)) return
      decSeen.add(dk)
      decLines.push(clean.startsWith("- ") ? clean : `- ${clean}`)
    }
    for (const k of curatedKept) {
      if (k.section !== "§10") continue
      const bullet = formatCuratedFactBullet(k, 520)
      if (bullet) addDecision(bullet)
    }
    for (const d of parsed.designDecisions) {
      const clean = stripPromptXmlWrappers(d)
      if (clean) addDecision(clean)
    }
    if (prevSections["§10 Design decisions and discussion outcomes"] && prevSections["§10 Design decisions and discussion outcomes"] !== "(none yet)") {
      for (const prevLn of prevSections["§10 Design decisions and discussion outcomes"].split("\n")) {
        addDecision(prevLn)
      }
    }
    sections["§10 Design decisions and discussion outcomes"] =
      decLines.length > 0 ? decLines.slice(0, 16).join("\n") : "(none yet)"

    // §11 Open notes — absorb notes.md tail
    const noteBody = hasUserNotes ? rawNotes.slice(NOTES_TEMPLATE.trim().length).trim() : ""
    sections["§11 Open notes"] =
      noteBody || prevSections["§11 Open notes"] || "(none)"

    // Apply automatic CheckpointSplitover on deterministic 70% baseline
    const maxTok = input.maxCheckpointTokens ?? 11_000
    const secBudgets = input.sectionBudgets ?? CHECKPOINT_SECTION_BUDGETS
    const splitResult = applyDeterministicSplitover({
      sections,
      sessionDir,
      maxCheckpointTokens: maxTok,
      sectionBudgets: secBudgets,
    })

    let finalMarkdown = splitResult.markdown
    const shardsCreated = [...splitResult.shardsCreated]
    let modeUsed: "deterministic" | "hydrogen_70_30" | "grace_fallback_2888" = "deterministic"
    let curationReceiptSha16: string | null = null
    let fallbackReason: string | undefined

    // 30% VERIFIED HYDROGEN CURATION + #2888 SUMMARY-OVERFLOW GRACE FALLBACK (AP-F2: NEVER fake hydrogen_70_30!)
    const requestedMode: WriterMode = input.mode ?? "auto"
    if (input.simulateOverflow) {
      modeUsed = "grace_fallback_2888"
      curationReceiptSha16 = null
      fallbackReason = "SUMMARY_OVERFLOW_2888_FALLBACK: context overflow simulated; committed deterministic 70% Grace Law checkpoint"
    } else if (requestedMode !== "deterministic" && validReceipt) {
      modeUsed = "hydrogen_70_30"
      curationReceiptSha16 = validReceipt
    } else if (requestedMode !== "deterministic" && input.hydrogenSynthesizer) {
      const promptPath = path.join(__dirname, "agent", "prompt", "checkpoint-writer.txt")
      const systemPrompt = fs.existsSync(promptPath) ? fs.readFileSync(promptPath, "utf-8") : ""
      try {
        const synth = await input.hydrogenSynthesizer({
          systemPrompt,
          deterministicMarkdown: finalMarkdown,
          convId: input.convId,
          threshold: input.threshold,
          maxPromptChars: 48_000,
        })
        if (synth.overflow) {
          modeUsed = "grace_fallback_2888"
          fallbackReason = "SUMMARY_OVERFLOW_2888_FALLBACK: Hydrogen synthesizer overflowed; kept deterministic 70% checkpoint"
        } else if (synth.ok && synth.markdown) {
          const candViolations = [
            ...validateCheckpointStructure(synth.markdown),
            ...validateBudget(synth.markdown, maxTok, "checkpoint.md"),
            ...validateBudgetSections(synth.markdown, secBudgets, "checkpoint.md"),
          ]
          const hasHardErr = candViolations.some((v) => v.severity === "error" || v.severity === "extract-required")
          if (!hasHardErr) {
            finalMarkdown = synth.markdown.trimEnd() + "\n"
            modeUsed = "hydrogen_70_30"
            curationReceiptSha16 = synth.receiptSha16 || computeSha16(finalMarkdown)
          } else {
            modeUsed = "grace_fallback_2888"
            fallbackReason = `HYDROGEN_VALIDATION_FALLBACK: ${candViolations.map((v) => v.rule).join(",")}`
          }
        } else {
          modeUsed = "grace_fallback_2888"
          fallbackReason = `HYDROGEN_UNAVAILABLE_FALLBACK: ${synth.error ?? "empty response"}`
        }
      } catch (err) {
        modeUsed = "grace_fallback_2888"
        fallbackReason = `HYDROGEN_ERROR_FALLBACK: ${err instanceof Error ? err.message : String(err)}`
      }
    } else if (requestedMode === "hydrogen") {
      modeUsed = "grace_fallback_2888"
      curationReceiptSha16 = null
      fallbackReason = "HYDROGEN_RECEIPT_MISSING: no verified CurationVerdictV1 receipt_sha16 provided; committed deterministic 70% Grace Law checkpoint"
    }

    // Final validation before atomic commit
    const violations = [
      ...validateCheckpointStructure(finalMarkdown),
      ...validateBudget(finalMarkdown, maxTok, "checkpoint.md"),
      ...validateBudgetSections(finalMarkdown, secBudgets, "checkpoint.md"),
    ]
    const fatal = violations.filter((v) => v.severity === "error" || v.severity === "extract-required")
    if (fatal.length > 0) {
      // Quarantine invalid output and do NOT advance watermark!
      atomicWriteFileSync(path.join(sessionDir, "checkpoint.invalid.md"), finalMarkdown)
      const prevWm = getCheckpointWatermark(input.memoryDb, input.convId)?.last_checkpoint_step ?? -1
      return {
        ok: false,
        checkpointPath: ckptPath,
        memoryPath: memPath,
        watermarkStep: prevWm,
        checkpointTokens: Token.estimate(finalMarkdown),
        modeUsed,
        curationReceiptSha16,
        fallbackReason: fallbackReason ?? `VALIDATION_FAILED: ${fatal.map((v) => v.rule).join(",")}`,
        shardsCreated,
        notesReconciled: false,
        subagentTasksReconciled: progressJournals.map((p) => p.taskId),
        violations,
        sha16: computeSha16(finalMarkdown),
      }
    }

    // Atomic commit (rename) FIRST — only advance watermark AFTER disk commit succeeds
    atomicWriteFileSync(ckptPath, finalMarkdown)
    // Remove stale quarantine checkpoint.invalid.md once a valid checkpoint commits (D-M2)
    try {
      const invalidPath = path.join(sessionDir, "checkpoint.invalid.md")
      if (fs.existsSync(invalidPath)) fs.unlinkSync(invalidPath)
    } catch {
      // non-fatal cleanup
    }
    if (hasUserNotes) {
      atomicWriteFileSync(notesFile, NOTES_TEMPLATE)
    }

    const sha16 = computeSha16(finalMarkdown)
    const prevWm = getCheckpointWatermark(input.memoryDb, input.convId)?.last_checkpoint_step ?? -1
    const nextStep = Math.max(prevWm, parsed.maxStep)
    advanceCheckpointWatermark(input.memoryDb, {
      convId: input.convId,
      projectId: input.projectId,
      step: nextStep,
      threshold: input.threshold,
      mode: modeUsed,
      sha16,
    })

    // Emit post-commit MemoryEventBus notifications strictly AFTER atomic commit & watermark advance
    if (input.eventBus) {
      await input.eventBus.emit(
        buildMemoryEventEnvelope({
          kind: "checkpoint.written",
          convId: input.convId,
          domainSlug: input.domainSlug,
          agentId: input.agentId,
          artifactPath: ckptPath,
          watermarkStep: nextStep,
          sha16,
          metadata: {
            threshold: input.threshold,
            modeUsed,
            fallbackReason: fallbackReason ?? null,
            shardsCreated,
          },
        }),
      )
      if (hasUserNotes) {
        await input.eventBus.emit(
          buildMemoryEventEnvelope({
            kind: "notes.reconciled",
            convId: input.convId,
            domainSlug: input.domainSlug,
            agentId: input.agentId,
            artifactPath: notesFile,
            watermarkStep: nextStep,
            sha16,
          }),
        )
      }
    }

    return {
      ok: true,
      checkpointPath: ckptPath,
      memoryPath: memPath,
      watermarkStep: nextStep,
      checkpointTokens: Token.estimate(finalMarkdown),
      modeUsed,
      curationReceiptSha16,
      fallbackReason,
      shardsCreated,
      notesReconciled: hasUserNotes,
      subagentTasksReconciled: progressJournals.map((p) => p.taskId),
      violations,
      sha16,
    }
  } finally {
    releaseLock(lockFd, lockPath)
  }
}
