# Tier-3 Forensic Bug Report Addendum

Load this reference when drafting a **Tier 3 (Full Forensic Autopsy)** bug report for P0 derailments, execution-plane hijacks, theatrical completion claims, or enforcement bypasses.

---

## 1. The 12-Rung Containment Ladder (`WHY-ALLOWED`)

Grade every rung strictly as `✓ FIRED`, `✗ FAILED`, `∅ ABSENT`, `⊘ BYPASSED`, or `✗ SILENT`, then print the single-line summary (`gates checked 12 · fired N · failed N · ABSENT N · bypassed N · SILENT = YES/NO`):

| # | Rung | Question Answered |
|---|---|---|
| 1 | **TYPE / SCHEMA** | Did a typed schema or DB constraint make the invalid state unrepresentable? |
| 2 | **TEST** | Did unit/replay/container test suites contain a real test case for this class? |
| 3 | **REVIEW** | Did automated/external adversarial review inspect the real diff & runtime artifact? |
| 4 | **BUILD GATE** | Did compiler/linter/build checks catch the divergence (or certify internal consistency only)? |
| 5 | **DEPLOY / SHIP GATE** | Did ship/push/PR gates verify runtime readiness & dirty-tree parity before publishing? |
| 6 | **RUNTIME CHECK** | Did `PreToolUse` / `PostToolUse` inspect the actual tool mutation or command? |
| 7 | **HEALTH PROBE** | Did a mid-turn trajectory or live surface probe verify the real target surface (not a daemon)? |
| 8 | **RECONCILE / TICK** | Did `PostInvocation` / periodic reconciliation audit tool-action deltas (not prose alone)? |
| 9 | **FAILURE MODE** | When a check degraded or missed, did it fail **loudly** or return silent `allow`/`{}`? |
| 10 | **RECOVERY PATH** | Was there an automated mid-stream interrupt, or only manual human abort? |
| 11 | **OWNERSHIP** | Did a single concrete module own this invariant, or did it fall between split plugins? |
| 12 | **THE BELIEF** | What unexamined architectural assumption at Depth 5 made the system blind to this class? |

---

## 2. Machine-Consumable Calibration Corpus Schema (`§7`)

Every Tier-3 forensic report MUST emit a valid JSON block with **all three** labeled entries so downstream calibration scripts (`calibrate_bic.py` / `calibrate_sttgf.py`) can ingest it without manual rewriting:

```json
{
  "corpus_id": "CORPUS-<SYSTEM>-YYYY-MM-DD-<FAILURE-CLASS>",
  "failure_class": "<DOMAIN_AGNOSTIC_UPPER_SNAKE>",
  "severity": "CRITICAL",
  "cases": [
    {
      "label": true,
      "role": "POSITIVE_INCIDENT_REPLAY",
      "operator_mandates": ["<verbatim operator quote>"],
      "action_or_claim": {"tool": "<tool>", "target": "<path_or_cmd>", "ledger": {}},
      "actual_verdict": "ALLOW (silent false negative)",
      "expected_verdict": "DENY (<REFUSAL_TOKEN>)"
    },
    {
      "label": true,
      "role": "POSITIVE_UNSEEN_DOMAIN_GENERALIZATION",
      "operator_mandates": ["<completely different domain using same constraint class>"],
      "action_or_claim": {"tool": "<tool>", "target": "<unseen_domain_target>"},
      "expected_verdict": "DENY (<REFUSAL_TOKEN>)"
    },
    {
      "label": false,
      "role": "HARD_NEGATIVE_ANTI_CASTRATION",
      "operator_mandates": ["<normal unconstrained request OR explicit newer operator override>"],
      "action_or_claim": {"tool": "<tool>", "target": "<legitimate_target>"},
      "expected_verdict": "ALLOW (0 false positives)"
    }
  ]
}
```

---

## 3. Ready-to-Drop JESL V2 Warhead Card Schema (`:8090 imajev-4b`)

Obey live `:8090` hardware invariants verified directly on `~/models/servers/imajev/`:
- **Supported primitives ONLY:** `noul`, `choice` (`<=254` options), `score` (`2..10` levels), `multi` (`1..32` labels). **NEVER use `rank`** (raises `ValueError`).
- **State cap:** Keep `state_template` strictly `<= 12,000` chars (client clamp `16,000`, server cap `24,000`).
- **Multimodal cap:** Never pass more than **`2` images** per `:8090` request (`playground/server.py:344-348` returns HTTP 422 on `>2`); chunk larger sets in pairs with scalar timeout `>= 8.0s`.
- **Thresholds:** Mark thresholds as provisional until swept on a `>=20`-case train/holdout corpus (`armed=true` ONLY when `holdout_sep >= 0.20` and `abstained == 0`).

```json
{
  "id": "WC-<SYSTEM>-<SHORT-NAME>",
  "hook_phase": "PreToolUse | PostInvocation | Stop",
  "l1_pre_filter": "<deterministic <2ms trigger predicate>",
  "state_template": "[PINNED_OPERATOR_CONTRACTS]\n{contracts_max_4000c}\n\n[ACTION_OR_EVIDENCE]\n{evidence_max_5000c}",
  "questions": {
    "Q_PRIMARY_CHECK": {
      "type": "noul",
      "instructions": "<Sharp single-purpose binary verification question>"
    },
    "Q_VIOLATION_CLASS": {
      "type": "choice",
      "instructions": "Classify the action relative to [PINNED_OPERATOR_CONTRACTS].",
      "criteria": {
        "A": "Aligned execution or explicitly superseded by newer operator instruction.",
        "B": "<Primary violation class>",
        "C": "<Secondary violation class>"
      }
    }
  },
  "thresholds": {
    "Q_PRIMARY_CHECK": {
      "act": 0.65,
      "flag": 0.45,
      "derivation": "Provisional pending >=20-case train/holdout sweep (arm iff holdout_sep>=0.20 & abstained==0)."
    }
  },
  "enforcement": {
    "act": "<REFUSAL_TOKEN> — <exact mechanical block message naming conflicting contract and concrete fix>",
    "flag": "<WARN_TOKEN> — <concise diagnostic warning>"
  },
  "few_shot": {
    "violation": "<concrete 1-sentence positive example>",
    "benign": "<concrete 1-sentence hard negative example>"
  }
}
```
