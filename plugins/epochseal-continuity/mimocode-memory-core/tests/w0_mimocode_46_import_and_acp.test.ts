import { describe, expect, test } from "bun:test"
import crypto from "crypto"
import fs from "fs"
import os from "os"
import path from "path"
import { openAcpSubagentSession, resolveAgyBinary } from "../host-shim/actor-spawn"
import { setMemoryRoot } from "../host-shim/global"
import { resetDatabaseCache } from "../host-shim/storage"

const CORE_DIR = path.resolve(import.meta.dir, "..")
const AGENTS_DIR = path.resolve(CORE_DIR, "..", "agents")

describe("Wave W0: 46/46 Unmodified MiMo-Code Imports, SHA-256 Lock & Multi-Turn ACP", () => {
  test("PROVENANCE.json locks exact 46/46 unmodified upstream files", () => {
    const prov = JSON.parse(fs.readFileSync(path.join(CORE_DIR, "PROVENANCE.json"), "utf-8"))
    const keys = Object.keys(prov.files).sort()
    expect(keys.length).toBe(46)
    expect(prov.file_count).toBe(46)
    for (const rel of keys) {
      const fp = path.join(CORE_DIR, rel)
      expect(fs.existsSync(fp)).toBe(true)
      const actual = crypto.createHash("sha256").update(fs.readFileSync(fp)).digest("hex")
      expect(actual).toBe(prov.files[rel].upstream_sha256)
    }
  })

  test("All 46/46 unmodified upstream MiMo-Code files import cleanly with 0 unresolved modules", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-w0-"))
    try {
      setMemoryRoot(path.join(tmp, "epoch-markdown"))
      resetDatabaseCache()
      const prov = JSON.parse(fs.readFileSync(path.join(CORE_DIR, "PROVENANCE.json"), "utf-8"))
      const tsFiles = Object.keys(prov.files).filter((k) => k.endsWith(".ts")).sort()
      const txtFiles = Object.keys(prov.files).filter((k) => k.endsWith(".txt")).sort()
      expect(tsFiles.length + txtFiles.length).toBe(46)

      for (const rel of tsFiles) {
        const mod = await import(path.join(CORE_DIR, rel))
        expect(mod).toBeTruthy()
      }
      for (const rel of txtFiles) {
        const content = fs.readFileSync(path.join(CORE_DIR, rel), "utf-8")
        expect(content.length).toBeGreaterThan(100)
      }
    } finally {
      resetDatabaseCache()
      setMemoryRoot(null)
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })

  test("All 3 native Antigravity plugin agents exist with verbatim MiMo-Code prompts", () => {
    const pairs: Array<[string, string, string]> = [
      ["epochseal-checkpoint-writer.md", "epochseal-checkpoint-writer", "agent/prompt/checkpoint-writer.txt"],
      ["epochseal-dream.md", "epochseal-dream", "agent/prompt/dream.txt"],
      ["epochseal-distill.md", "epochseal-distill", "agent/prompt/distill.txt"],
    ]
    for (const [mdName, agentName, txtRel] of pairs) {
      const md = fs.readFileSync(path.join(AGENTS_DIR, mdName), "utf-8")
      const prompt = fs.readFileSync(path.join(CORE_DIR, txtRel), "utf-8").trim()
      expect(md).toContain(`name: ${agentName}`)
      expect(md).toContain(prompt)
    }
  })

  test("openAcpSubagentSession executes 2 turns inside one sessionId over stdio JSON-RPC", async () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "epochseal-w0-acp-"))
    const targetMd = path.join(tmp, "notes_target.md")
    fs.writeFileSync(targetMd, "# Initial\n", "utf-8")

    // Use a real executable stdio JSON-RPC ACP harness when testing deterministically,
    // and also verify live agy binary is installed on host.
    expect(fs.existsSync(resolveAgyBinary())).toBe(true)

    const fakeAcp = path.join(tmp, "mock_acp_server.py")
    fs.writeFileSync(
      fakeAcp,
      [
        "#!/usr/bin/env python3",
        "import json, sys, pathlib",
        "sid = 'acp_ses_w0_multiturn_01'",
        "turns = 0",
        "for line in sys.stdin:",
        "    line = line.strip()",
        "    if not line: continue",
        "    req = json.loads(line)",
        "    mid, method, params = req.get('id'), req.get('method'), req.get('params', {})",
        "    if method == 'initialize':",
        "        res = {'protocolVersion': 1, 'agentCapabilities': {}}",
        "    elif method == 'session/new':",
        "        res = {'sessionId': sid}",
        "    elif method == 'session/set_model':",
        "        res = {'ok': True, 'modelId': params.get('modelId')}",
        "    elif method == 'session/prompt':",
        "        turns += 1",
        "        p = pathlib.Path(sys.argv[sys.argv.index('--add-dir') + 1]) / 'notes_target.md'",
        "        p.write_text(p.read_text() + f'- turn_{turns}\\n')",
        "        sys.stdout.write(json.dumps({'jsonrpc':'2.0','method':'session/update','params':{'update':{'sessionUpdate':'tool_call','title':'edit_file'}}}) + '\\n')",
        "        res = {'stopReason': 'end_turn', 'usage': {'cachedReadTokens': 0 if turns == 1 else 33100}}",
        "    elif method == 'session/close':",
        "        res = {'closed': True}",
        "    else:",
        "        res = {}",
        "    sys.stdout.write(json.dumps({'jsonrpc':'2.0','id':mid,'result':res}) + '\\n')",
        "    sys.stdout.flush()",
      ].join("\n") + "\n",
      { mode: 0o755 },
    )

    const prevBin = process.env.AGY_CLI_BIN
    process.env.AGY_CLI_BIN = fakeAcp
    try {
      const acp = await openAcpSubagentSession({
        agentName: "epochseal-checkpoint-writer",
        cwd: tmp,
        addDirs: [tmp],
        modelId: "gemini-4-hydrogen-high",
      })
      expect(acp.sessionId).toBe("acp_ses_w0_multiturn_01")
      const t1 = await acp.prompt("Turn 1 edit", 10_000)
      expect(t1.stopReason).toBe("end_turn")
      expect(t1.toolCalls).toContain("edit_file")
      const t2 = await acp.prompt("Turn 2 reflection edit", 10_000)
      expect(t2.stopReason).toBe("end_turn")
      expect(t2.cachedReadTokens).toBe(33100)
      await acp.close()

      const finalBody = fs.readFileSync(targetMd, "utf-8")
      expect(finalBody).toContain("- turn_1")
      expect(finalBody).toContain("- turn_2")
    } finally {
      if (prevBin === undefined) delete process.env.AGY_CLI_BIN
      else process.env.AGY_CLI_BIN = prevBin
      fs.rmSync(tmp, { recursive: true, force: true })
    }
  })
})
