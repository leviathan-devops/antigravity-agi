# JESL Judge Card Boilerplate (3-Layer System One Paragon Machine)

A zero-dependency runnable boilerplate demonstrating how **JESL Judge Cards** plug directly into your local System One Decision Engine (`http://127.0.0.1:8090/v1/systemone`) — whether backed by **Google Gemini Decisions (`gemini-decision-1`)**, **Cloudflare Workers AI (`@cf/cloudflare/clef-2`)**, **TypeSafe AI (`jev-latest`)**, or offline `deterministic-test`.

## 3-Layer Machine Contract

```text
  L1: Disk-Built State (<= 12,000 chars, raw evidence — zero agent prose)
                         │
                         ▼
  L2: Single Batched POST http://127.0.0.1:8090/v1/systemone
      Evaluates all noul / choice / score clauses in ONE forward pass (0 output tokens)
                         │
                         ▼
  L3: Pure Code `compose("weakest")` — minimum clause score (NEVER average!)
      >= allow_floor (0.75) -> ALLOW (exit 0)
      <= deny_ceiling (0.35) -> DENY  (exit 2)
      otherwise / abstained  -> ESCALATE (exit 1)
```

## Quick Run

```bash
python3 ~/.antigravity-agi/boilerplates/jesl-judge-card/run_jesl_card.py \
  --card ~/.antigravity-agi/boilerplates/jesl-judge-card/example_gate_card.json \
  --state "Executed pytest: 24 passed, exit code 0. Live verification passed with zero stubs or skipped gates. Ready to ship."
```

For full Effect-TS compiled workflow boards (`compileCard` + `runProgram` + 38 node kinds + embedded Aether Agents), see [`../aether-circuit-board/`](../aether-circuit-board/README.md).
