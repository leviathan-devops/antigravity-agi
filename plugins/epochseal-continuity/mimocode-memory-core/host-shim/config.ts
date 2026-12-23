/**
 * host-shim/config.ts — Standalone `Config.Service`, `Flag`, `Instance`, `Provider`,
 * `InstanceState`, and `makeRuntime` backing unmodified upstream MiMo-Code services.
 * Pins `checkpoint.fork = false`, `dream.auto = true (7d)`, `distill.auto = true (30d)`,
 * and `enableSemanticaV7 = false`.
 */
import { execFileSync } from "node:child_process"
import fs from "fs"
import os from "os"
import path from "path"
import { Context, Effect, Layer, ManagedRuntime } from "effect"
import { ProjectID, type ModelID, type ProviderID } from "./schemas"
import { resolveEpochMarkdownRoot } from "./global"

function _resolveDynamicLightHighImpl(): string {
  const sd = (process.env.AGY_STATE_DIR || path.join(os.homedir(), ".gemini", "config", "state"))
    .trim()
    .replace(/^~(?=\/|$)/, os.homedir())
  const cachePath = (process.env.AGY_MODEL_RESOLVER_CACHE || "").trim() || path.join(sd, "agy_resolved_model_tiers.json")
  if (fs.existsSync(cachePath)) {
    try {
      const doc = JSON.parse(fs.readFileSync(cachePath, "utf-8"))
      const m = doc?.tiers?.light?.efforts?.high || doc?.tiers?.light?.model
      if (typeof m === "string" && m.trim()) return m.trim()
    } catch (err) {
      console.error(`[epochseal-config] dynamic light-tier cache read failed: ${String(err)}`)
    }
  }
  const resolverBin = (process.env.AGY_MODEL_RESOLVER_BIN || "").trim() || path.join(os.homedir(), ".local", "bin", "agy-resolve-model")
  if (fs.existsSync(resolverBin)) {
    const out = execFileSync(resolverBin, ["get", "light", "high"], {
      encoding: "utf-8",
      timeout: 25_000,
      stdio: ["ignore", "pipe", "pipe"],
    }).trim()
    if (out) return out
  }
  throw new Error("AGY_MODEL_TIER_UNRESOLVED: run `agy-resolve-model tiers --refresh` (zero hardcoded Gemini codenames permitted)")
}

export function resolveDynamicLightHigh(): string {
  return _resolveDynamicLightHighImpl()
}

export namespace Config {
  export const resolveDynamicLightHigh = (): string => _resolveDynamicLightHighImpl()
  export interface PushCaps {
    checkpoint?: number
    memory?: number
    notes?: number
    global?: number
    tasks_ledger?: number
    actor_ledger?: number
    recent_user?: number
    recent_user_per_msg?: number
    memory_titles?: number
  }

  export interface Info {
    checkpoint?: {
      fork?: boolean
      thresholds?: string[]
      reserved?: number
      maxTokens?: number
      retryMax?: number
      memory_reconcile_on_search?: boolean
      memory_search_score_floor?: number
      push_caps?: PushCaps
    }
    memory?: {
      disable_write?: boolean
      write?: boolean
      cc_index?: boolean
    }
    dream?: {
      auto?: boolean
      interval_days?: number
    }
    distill?: {
      auto?: boolean
      interval_days?: number
    }
    acpSubagent?: {
      model?: string
      timeoutSec?: number
      banPrintFlag?: boolean
    }
    enableSemanticaV7?: boolean
  }

  export interface Interface {
    readonly get: () => Effect.Effect<Info>
  }

  export class Service extends Context.Service<Service, Interface>()("@opencode/Config") {}

  let overrideConfig: Info | null = null

  export function setConfigOverride(cfg: Info | null): void {
    overrideConfig = cfg
  }

  export function loadSync(): Info {
    const envTimeout = Number(process.env.AGY_EPOCH_ACP_TIMEOUT_SEC || "")
    const defaultTimeoutSec = Number.isFinite(envTimeout) && envTimeout >= 10 ? Math.floor(envTimeout) : 120
    const envDisableWrite = process.env.MIMOCODE_DISABLE_MEMORY_WRITE === "1"
    const normalizeMemory = (
      raw?: { disable_write?: boolean; write?: boolean; cc_index?: boolean },
      allowEnvOverride = true,
    ) => {
      const disableWrite =
        allowEnvOverride && envDisableWrite
          ? true
          : typeof raw?.disable_write === "boolean"
            ? raw.disable_write
            : typeof raw?.write === "boolean"
              ? !raw.write
              : envDisableWrite
      return {
        disable_write: disableWrite,
        write: !disableWrite,
        cc_index: typeof raw?.cc_index === "boolean" ? raw.cc_index : false,
      }
    }
    const defaults: Info = {
      checkpoint: {
        fork: false,
        maxTokens: 11_000,
        retryMax: 1,
        memory_reconcile_on_search: true,
        memory_search_score_floor: 0.15,
      },
      memory: normalizeMemory(),
      dream: { auto: true, interval_days: 7 },
      distill: { auto: true, interval_days: 30 },
      acpSubagent: {
        model: _resolveDynamicLightHighImpl(),
        timeoutSec: defaultTimeoutSec,
        banPrintFlag: true,
      },
      enableSemanticaV7: false,
    }
    if (overrideConfig) {
      return {
        ...defaults,
        ...overrideConfig,
        checkpoint: { ...defaults.checkpoint, ...(overrideConfig.checkpoint ?? {}), fork: overrideConfig.checkpoint?.fork ?? false },
        memory: normalizeMemory({ ...defaults.memory, ...(overrideConfig.memory ?? {}) }, false),
        dream: { ...defaults.dream, ...(overrideConfig.dream ?? {}) },
        distill: { ...defaults.distill, ...(overrideConfig.distill ?? {}) },
        acpSubagent: { ...defaults.acpSubagent, ...(overrideConfig.acpSubagent ?? {}) },
        enableSemanticaV7: false,
      }
    }
    const stateDir = (process.env.AGY_STATE_DIR || path.join(os.homedir(), ".gemini", "config", "state")).trim()
    const cfgPath = path.join(stateDir.replace(/^~(?=\/|$)/, os.homedir()), "epochseal_config.json")
    try {
      if (fs.existsSync(cfgPath)) {
        const parsed = JSON.parse(fs.readFileSync(cfgPath, "utf-8")) as Record<string, unknown>
        const cp = (parsed.checkpoint as Record<string, unknown> | undefined) ?? {}
        const mem = (parsed.memory as Record<string, unknown> | undefined) ?? {}
        const dr = (parsed.dream as Record<string, unknown> | undefined) ?? {}
        const ds = (parsed.distill as Record<string, unknown> | undefined) ?? {}
        const acp = (parsed.acpSubagent as Record<string, unknown> | undefined) ?? {}
        const cfgTimeout =
          Number.isFinite(envTimeout) && envTimeout >= 10
            ? Math.floor(envTimeout)
            : typeof acp.timeoutSec === "number" && acp.timeoutSec >= 10
              ? acp.timeoutSec
              : defaultTimeoutSec
        return {
          checkpoint: {
            ...defaults.checkpoint,
            ...cp,
            fork: typeof cp.fork === "boolean" ? cp.fork : false,
          },
          memory: normalizeMemory(mem as { disable_write?: boolean; write?: boolean; cc_index?: boolean }),
          dream: { ...defaults.dream, ...dr },
          distill: { ...defaults.distill, ...ds },
          acpSubagent: { ...defaults.acpSubagent, ...acp, timeoutSec: cfgTimeout, banPrintFlag: true },
          enableSemanticaV7: false,
        }
      }
    } catch (err) {
      console.error(`[epochseal.config] CONFIG_LOAD_FALLBACK_LOGGED (${cfgPath}):`, err)
    }
    return defaults
  }

  export function resolveAcpTimeoutSec(cfg?: Info): number {
    const resolved = cfg ?? loadSync()
    const raw = resolved.acpSubagent?.timeoutSec
    return typeof raw === "number" && Number.isFinite(raw) && raw >= 10 ? raw : 120
  }

  export const layer: Layer.Layer<Service> = Layer.succeed(
    Service,
    Service.of({
      get: () => Effect.sync(() => loadSync()),
    }),
  )

  export const defaultLayer = layer
}

export const Flag = {
  get MIMOCODE_DISABLE_CHECKPOINT(): boolean {
    return process.env.MIMOCODE_DISABLE_CHECKPOINT === "1"
  },
  get MIMOCODE_DISABLE_MEMORY_WRITE(): boolean {
    return process.env.MIMOCODE_DISABLE_MEMORY_WRITE === "1"
  },
  get MIMOCODE_EXPERIMENTAL_CHECKPOINT(): boolean {
    return process.env.MIMOCODE_DISABLE_CHECKPOINT !== "1"
  },
}

let activeProjectId: ProjectID = ProjectID.make(process.env.AGY_ACTIVE_PROJECT || "epoch-seal")
let activeWorktree: string = process.env.AGY_ACTIVE_WORKTREE || process.cwd()
let activeSessionId: string | null = null

export function setActiveProject(projectId: string, worktree?: string): void {
  activeProjectId = ProjectID.make(projectId || "global")
  if (worktree) activeWorktree = worktree
}

export function setActiveSession(sessionId: string | null): void {
  activeSessionId = sessionId && sessionId.trim() ? sessionId.trim() : null
}

export function getActiveSessionId(): string | null {
  return activeSessionId
}

export interface TdaiIdentityConfig {
  baseUrl: string
  teamId: string
  agentId: string
  userId: string
  serviceId: string
  authKey: string
  sourcePath: string | null
}

export function loadTdaiIdentity(explicitBaseUrl?: string): TdaiIdentityConfig {
  const stateDir = (process.env.AGY_STATE_DIR || path.join(os.homedir(), ".gemini", "config", "state"))
    .trim()
    .replace(/^~(?=\/|$)/, os.homedir())
  const candidates: string[] = []
  for (const envK of ["AGY_TDAI_IDENTITY_PATH", "TDAI_IDENTITY_FILE"]) {
    const raw = (process.env[envK] || "").trim()
    if (raw) candidates.push(raw.replace(/^~(?=\/|$)/, os.homedir()))
  }
  candidates.push(path.join(os.homedir(), ".gemini", "config", "tdai_memory_config.json"))
  candidates.push(path.join(os.homedir(), ".gemini", "config", "tdai-identity.json"))
  candidates.push(path.join(stateDir, "tdai-identity.json"))

  let baseUrl = (explicitBaseUrl || process.env.AGY_TDAI_BASE_URL || "http://127.0.0.1:8420").replace(/\/+$/, "")
  let teamId = "antigravity-swe"
  let agentId = "antigravity-swe"
  let userId = process.env.USER || process.env.USERNAME || "operator"
  let serviceId = "default"
  let authKey = ""
  let sourcePath: string | null = null

  for (const cand of candidates) {
    if (!fs.existsSync(cand)) continue
    try {
      const tcfg = JSON.parse(fs.readFileSync(cand, "utf-8")) as Record<string, unknown>
      if (!tcfg || typeof tcfg !== "object") continue
      sourcePath = cand
      if (!explicitBaseUrl && !process.env.AGY_TDAI_BASE_URL) {
        const rawBase = String(tcfg.core || tcfg.base_url || "").trim()
        if (rawBase) baseUrl = rawBase.replace(/\/+$/, "")
      }
      if (typeof tcfg.team_id === "string" && tcfg.team_id.trim()) teamId = tcfg.team_id.trim()
      if (typeof tcfg.agent_id === "string" && tcfg.agent_id.trim()) agentId = tcfg.agent_id.trim()
      const uid = String(tcfg.user_id || tcfg.owner_user_id || "").trim()
      if (uid) userId = uid
      if (typeof tcfg.service_id === "string" && tcfg.service_id.trim()) serviceId = tcfg.service_id.trim()
      const kf = typeof tcfg.admin_key_file === "string" ? tcfg.admin_key_file.trim().replace(/^~(?=\/|$)/, os.homedir()) : ""
      if (kf && fs.existsSync(kf)) {
        authKey = fs.readFileSync(kf, "utf-8").trim()
      }
      if (!authKey) {
        authKey = String(tcfg.user_key || tcfg.api_key || "").trim()
      }
      break
    } catch (cfgErr) {
      console.error(`[epochseal.config] failed to load TDAI identity (${cand}):`, String(cfgErr))
    }
  }

  return { baseUrl, teamId, agentId, userId, serviceId, authKey, sourcePath }
}

export const Instance = {
  get current(): { project: { id: ProjectID; worktree: string }; directory: string; worktree: string } {
    return {
      project: { id: activeProjectId, worktree: activeWorktree },
      directory: activeWorktree,
      worktree: activeWorktree,
    }
  },
  get project(): { id: ProjectID; worktree: string } {
    return { id: activeProjectId, worktree: activeWorktree }
  },
  get directory(): string {
    return activeWorktree
  },
  get worktree(): string {
    return activeWorktree
  },
}

export namespace Provider {
  export interface Model {
    id: ModelID
    providerID: ProviderID
    modelID: ModelID
    name?: string
    limit: {
      context: number
      output: number
    }
    capabilities?: {
      attachment?: boolean
      input?: { image?: boolean; pdf?: boolean }
    }
  }

  export interface Interface {
    readonly getModel: (providerID: ProviderID, modelID: ModelID) => Effect.Effect<Model>
  }

  export class Service extends Context.Service<Service, Interface>()("@opencode/Provider") {}

  export const defaultModel = (
    providerID: ProviderID = "antigravity" as ProviderID,
    modelID: ModelID = _resolveDynamicLightHighImpl() as ModelID,
  ): Model => ({
    id: modelID,
    providerID,
    modelID,
    name: String(modelID),
    limit: { context: 512_000, output: 32_000 },
    capabilities: { attachment: true, input: { image: true, pdf: true } },
  })

  export const layer: Layer.Layer<Service> = Layer.succeed(
    Service,
    Service.of({
      getModel: (providerID, modelID) => Effect.succeed(defaultModel(providerID, modelID)),
    }),
  )

  export const defaultLayer = layer
}

export const InstanceState = {
  make<T>(init: (ctx: { directory: string; project: { id: ProjectID } }) => Effect.Effect<T>): Effect.Effect<{ value: T }> {
    return Effect.gen(function* () {
      const value = yield* init({ directory: Instance.directory, project: { id: Instance.project.id } })
      return { value }
    })
  },
  get<T>(handle: { value: T }): Effect.Effect<T> {
    return Effect.succeed(handle.value)
  },
}

export function makeRuntime<S, E>(
  tag: Context.Service<S, any>,
  layer: Layer.Layer<S, E, never>,
): {
  runPromise: <A, Err>(fn: (svc: Context.Service.Shape<S>) => Effect.Effect<A, Err, never>) => Promise<A>
} {
  let rt: ManagedRuntime.ManagedRuntime<S, E> | null = null
  let rtRoot = ""
  const getRuntime = () => {
    const curRoot = resolveEpochMarkdownRoot()
    if (!rt || rtRoot !== curRoot) {
      rt = ManagedRuntime.make(layer)
      rtRoot = curRoot
    }
    return rt
  }
  return {
    runPromise: (fn) =>
      getRuntime().runPromise(
        Effect.gen(function* () {
          const svc = yield* tag
          return yield* fn(svc)
        }),
      ),
  }
}
