#!/usr/bin/env node
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { executeAction } from "./core.mjs";

const args = process.argv.slice(2);
if (args.length === 0) {
  console.error("Usage: agy-ct <action|attach> [--key value ...]");
  process.exit(2);
}
const params = { action: args[0] };
for (let i = 1; i < args.length; i++) {
  const tok = args[i];
  if (!tok.startsWith("--")) {
    if (!params.containerName && args[0] === "attach") params.containerName = tok;
    continue;
  }
  const k = tok.slice(2);
  const nxt = args[i + 1];
  if (!nxt || nxt.startsWith("--")) {
    params[k] = true;
  } else {
    params[k] = nxt === "true" ? true : nxt === "false" ? false : /^\d+$/.test(nxt) ? Number(nxt) : nxt;
    i++;
  }
}

if (params.action === "attach") {
  const name = String(params.containerName || "agy-ct-sandbox").replace(/[^a-zA-Z0-9._-]/g, "");
  const metaPath = `~/.antigravity-agi/data/state/agy-ct/${name}/meta.json`;
  if (!existsSync(metaPath)) {
    console.error(`AGY_CT_NOT_FOUND: container "${name}" does not exist (${metaPath})`);
    process.exit(1);
  }
  const meta = JSON.parse(readFileSync(metaPath, "utf8"));
  if (meta.backend !== "docker") {
    spawnSync("tmux", ["-S", meta.tmuxSocket, "set", "-g", "mouse", "on"], { stdio: "ignore" });
    spawnSync("tmux", ["-S", meta.tmuxSocket, "set", "-g", "history-limit", "50000"], { stdio: "ignore" });
    spawnSync("tmux", ["-S", meta.tmuxSocket, "bind-key", "-T", "copy-mode", "WheelUpPane", "send-keys", "-X", "-N", "3", "scroll-up"], { stdio: "ignore" });
    spawnSync("tmux", ["-S", meta.tmuxSocket, "bind-key", "-T", "copy-mode", "WheelDownPane", "send-keys", "-X", "-N", "3", "scroll-down"], { stdio: "ignore" });
  }
  const r =
    meta.backend === "docker"
      ? spawnSync("docker", ["exec", "-it", name, "tmux", "attach", "-t", meta.session || "agy-test"], { stdio: "inherit" })
      : spawnSync("tmux", ["-S", meta.tmuxSocket, "attach", "-t", meta.session || "agy-test"], { stdio: "inherit" });
  process.exit(r.status ?? 0);
}

const res = await executeAction(params);
const exitCode = res.isError ? 1 : 0;
process.stdout.write(`${res.text}\n`, () => process.exit(exitCode));
