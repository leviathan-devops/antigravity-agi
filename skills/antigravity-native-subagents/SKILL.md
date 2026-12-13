---
name: antigravity-native-subagents
description: >-
  Register first-class Antigravity plugin subagents (`plugins/<name>/agents/*.md`)
  and drive real multi-turn tool-capable agent sessions via `agy acp --stdio --agent <name>`
  JSON-RPC (`session/new`, `session/set_model`, `session/prompt`, `session/fork`, `session/close`).
  Use whenever building checkpoint writers, dream/distill agents, background auditors,
  or any Antigravity plugin subagent — permanently replacing single-line `agy --print` scripting.
---

# Antigravity Native Plugin Subagents & Multi-Turn ACP (`antigravity-native-subagents`)

Never spawn single-line `agy --print` text scripts in an empty `/tmp` directory when a task requires real file reads/edits, SQLite queries, or multi-turn validation retries. Antigravity natively supports first-class plugin subagent definitions (`agents/*.md`) and persistent multi-turn JSON-RPC Agent Client Protocol (`agy acp --stdio`).

## 1. Register a Native Plugin Subagent (`plugins/<plugin>/agents/<name>.md`)

Place a Markdown file with YAML frontmatter under `plugins/<plugin>/agents/`:

```markdown
---
name: <macro-project>-<role>
description: Concise third-person description of what this agent owns.
---

<verbatim system prompt / procedure>
```

Verify registration immediately:
```bash
agy agents | grep -x "<macro-project>-<role>"
```
Once registered, the agent is callable BOTH interactively via `invoke_subagent(TypeName="<macro-project>-<role>", ...)` AND asynchronously from detached hook runners via `agy acp --stdio --agent <macro-project>-<role>`.

## 2. Drive a Multi-Turn Tool-Capable Session via `agy acp --stdio`

Launch with recursion guards and explicit directory scope (never omit `--add-dir` or leave 25 host MCP servers booting):

```text
Command:
  agy acp --stdio --agent <name> --add-dir <target_dir> --dangerously-skip-permissions
Env:
  AGY_DISABLE_HOOKS=1
  AGY_STOP_REVIEWER_CHILD=1
```

JSON-RPC 2.0 sequence over stdin/stdout (one JSON object per line):
1. `initialize` (`{"protocolVersion": 1, "clientCapabilities": {}}`) — confirms `agentCapabilities` + `sessionCapabilities` (`load`, `resume`, `fork`, `close`, `additionalDirectories`).
2. `session/new` (`{"cwd": "<target_dir>", "mcpServers": []}`) — returns `result.sessionId` + `result.models.availableModels`.
3. `session/set_model` (`{"sessionId": "<sid>", "modelId": "gemini-4-hydrogen-high"}`) — pins exact aligned model+effort (`gemini-4-hydrogen-{low|medium|high|xhigh}`).
4. Turn 1 `session/prompt` (`{"sessionId": "<sid>", "prompt": [{"type": "text", "text": "..."}]}`) — agent executes real `read_file`, `edit_file`, `write_file`, `run_command` tools and returns `stopReason: "end_turn"` + `usage.cachedReadTokens`.
5. Turn 2+ Reflection / Splitover Retry (SAME `sessionId`, prefix-cached!) — if mechanical validators fail, send a follow-up `session/prompt` to the exact same `sessionId` instead of restarting cold.
6. `session/close` (`{"sessionId": "<sid>"}`) — clean shutdown; persisted transcript lives under `~/.gemini/antigravity-cli/brain/<sid>/`.

## 3. Mandatory Pre-Flight & Anti-Shortcut Checks

- **Zero `--print` scripting:** `grep -rn -- "--print" plugins/<plugin>/` must equal `0` for subagent/writer/curator modules.
- **Fastpath shell parity:** Whenever a plugin routes `PreToolUse` through a shell fastpath (`pre_tool_fastpath.sh` or inline `case "$IN"`), verify every tool handled by the downstream Python hook (including `invoke_subagent`) is forwarded by the fastpath.
- **Real tool verification:** Prove the subagent actually mutated disk state across >=2 turns in one `sessionId` (never trust text-only stdout claims).
