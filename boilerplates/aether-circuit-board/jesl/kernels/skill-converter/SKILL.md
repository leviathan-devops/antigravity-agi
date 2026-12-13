# SKILL-CONVERTER — SKILL CARD

> Skill .md in → E2E JESL machine out. PATH B (operator-locked): tier-1 constrained format + deterministic zero-model parser. Shares the builder's emit+validate tail — never duplicated.

## The section contract (byte-exact, REQUIRED)
| section | maps to | refusal when absent/empty |
|---|---|---|
| frontmatter `name: <slug>` | the kernel name | SKILL_NAME_MISSING / SKILL_NAME_INVALID |
| `## MISSION` | meta.description + the when-line | SKILL_SECTION_MISSING / SKILL_SECTION_EMPTY |
| `## PROCEDURES` (numbered steps) | one pipeline node per step, value-chained 1..N | SKILL_SECTION_MISSING / SKILL_NO_STEPS |
| `## CONTRACTS` | the emitted SKILL.md "What FAIL looks like" section, verbatim | SKILL_SECTION_MISSING / SKILL_SECTION_EMPTY |

## Inputs
| var/key | type | required | meaning |
|---|---|---|---|
| skill file (path baked into the card's `convert` cmd) | .md | yes | any markdown conforming to the section contract above |

To convert a DIFFERENT skill: copy `workflow.json`, change the `convert.cmd` path (see `fixtures/skill-nonconforming.card.json`).

## Outputs
| field | meaning |
|---|---|
| verdict | PASS = machine emitted + recursively cast green; FAIL = refusal or broken machine (exit 1); refusals exit 2 |
| `kernels/<skill-name>/` | workflow.json (seed → step-1..N → assert-chain → receipt → sink) + SKILL.md + fixtures/golden.vars.json |
| receipt triplet | `skill/<name>.converted / PASS / skill:<name>:<N>-steps` |

## When to run
You have a skill document and want it instantiated as an executable machine — channels flowing, journal writing — instead of a static prompt. The step nodes are WORK SLOTS: each `config.note` carries the procedure text; the operator fills the real logic, the chain structure already proves the flow.

## What PASS looks like
```
bun run cli/main.ts run kernels/skill-converter/workflow.json
verdict: PASS · EXIT: 0
```
The `validate` node's summary shows the generated machine's every node with REAL evidence (`pipeline/PIPED` × N carrying step values 1..N, `gate.assert` chain-gate, `skill/<name>.converted`, `journal-sink/WRITTEN`). The emitted machine also stands alone: `bun run cli/main.ts run kernels/<name>/workflow.json` → PASS.

## What FAIL looks like
| hostile input | expected |
|---|---|
| missing `## CONTRACTS` | emit exits 2, `{"ok":false,"error":"SKILL_SECTION_MISSING","missing":"## CONTRACTS"}` on stderr → card FAIL exit 1 — NEVER a garbage machine |
| missing name / bad slug / empty doc / prose-only procedures | SKILL_NAME_MISSING · SKILL_NAME_INVALID · SKILL_EMPTY · SKILL_NO_STEPS — each naming the field |

## Script-test
`bun run kernels/skill-converter/proof.ts` → 15-row PASS/FAIL table, exit 0. Covers extraction, emission shape, the step-payload check (step-2 emits value 2 — PIPED, not passthrough), the recursive cast (7 real patterns + verifyChain), and 7 adversarial refusals incl. file-path refusal leaving no machine dir.

## Requirements
Registry wired (`import "../nodes/index"` or cast via cli/main.ts) — the FIX-1 recursion law.
