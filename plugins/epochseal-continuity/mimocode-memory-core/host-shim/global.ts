/**
 * host-shim/global.ts — Resolves `Global.Path.data` so unmodified upstream MiMo-Code
 * (`<data>/memory/{sessions,projects,global}/...`) maps seamlessly onto Antigravity's
 * `AGY_EPOCH_MARKDOWN_ROOT` (`~/.gemini/config/state/epoch-markdown`) with zero symlink loops.
 */
import crypto from "crypto"
import fs from "fs"
import os from "os"
import path from "path"

let customMemoryRoot: string | null = null

export function resolveEpochMarkdownRoot(): string {
  if (customMemoryRoot) return path.resolve(customMemoryRoot)
  const envRoot = (process.env.AGY_EPOCH_MARKDOWN_ROOT || "").trim()
  if (envRoot) return path.resolve(envRoot.replace(/^~(?=\/|$)/, os.homedir()))
  const stateDir = (process.env.AGY_STATE_DIR || path.join(os.homedir(), ".gemini", "config", "state")).trim()
  return path.resolve(stateDir.replace(/^~(?=\/|$)/, os.homedir()), "epoch-markdown")
}

export function resolveMimoDataDir(): string {
  const mdRoot = resolveEpochMarkdownRoot()
  fs.mkdirSync(mdRoot, { recursive: true })
  const parent = path.dirname(mdRoot)
  const base = path.basename(mdRoot)
  // If caller already named the leaf dir `memory`, use its parent directly!
  if (base === "memory") return parent

  const h8 = crypto.createHash("sha256").update(mdRoot).digest("hex").slice(0, 8)
  const dataDir =
    base === "epoch-markdown"
      ? path.join(parent, "epoch-mimo-data")
      : path.join(parent, `.mimo-data-${h8}`)
  fs.mkdirSync(dataDir, { recursive: true })

  const linkPath = path.join(dataDir, "memory")
  try {
    const lst = fs.lstatSync(linkPath)
    if (lst.isSymbolicLink()) {
      const target = path.resolve(path.dirname(linkPath), fs.readlinkSync(linkPath))
      if (target !== mdRoot) {
        fs.unlinkSync(linkPath)
        fs.symlinkSync(mdRoot, linkPath, "dir")
      }
    }
  } catch (err) {
    const code = (err as NodeJS.ErrnoException)?.code
    if (code === "ENOENT") {
      fs.symlinkSync(mdRoot, linkPath, "dir")
    } else {
      throw new Error(`GLOBAL_PATH_INVALID: failed ensuring memory bridge at ${linkPath}: ${String(err)}`)
    }
  }
  return dataDir
}

export function setMemoryRoot(root: string | null): void {
  customMemoryRoot = root ? path.resolve(root) : null
}

export const Global = {
  Path: {
    get data(): string {
      return resolveMimoDataDir()
    },
    get config(): string {
      const stateDir = (process.env.AGY_STATE_DIR || path.join(os.homedir(), ".gemini", "config", "state")).trim()
      return path.resolve(stateDir.replace(/^~(?=\/|$)/, os.homedir()))
    },
    get cache(): string {
      return path.join(resolveMimoDataDir(), "cache")
    },
    get log(): string {
      return path.join(resolveMimoDataDir(), "logs")
    },
  },
}
