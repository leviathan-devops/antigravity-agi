---
name: demo-guard
description: A demo skill conforming to the tier-1 section contract
---

## MISSION
Guard demo inputs against the D4 scope contract and journal the decision. This skill exists to prove the converter's extraction and machine emission end to end: its three procedure steps must become three chained pipeline nodes whose value-chain the generated chain-gate asserts.

## PROCEDURES
1. Receive the input payload and record its arrival in the run context.
2. Evaluate the scope contract against the authorized set.
3. Write the decision triplet and close the journal chain.

## CONTRACTS
- Inputs: a JSON payload carrying an outputs array and an authorized array.
- Outputs: a verdict of PASS when outputs is a subset of authorized, FAIL otherwise.
- Refusals: a malformed payload refuses loud before any journal write happens.
- Evidence: every decision carries a triplet with pattern, state, and anchor.
- Journal: the run appends INVOKE and VERDICT rows per node, sha256-chained.
