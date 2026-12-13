// compileCard smoke — construction ≠ execution.
import * as Fs from "node:fs"
import { Effect } from "effect"
import { compileCard } from "../../core/compiler"
import "../../nodes/index"

const main = Effect.gen(function* () {
  const golden = JSON.parse(Fs.readFileSync("algorithms/guard.json", "utf-8"))
  const ok = yield* Effect.either(compileCard(golden))
  if (ok._tag === "Left") {
    console.error("GOLDEN COMPILE FAIL", ok.left)
    process.exit(1)
  }
  console.log("compile.golden", ok.right.doc.meta.name, "caps", [...ok.right.r].join(",") || "(none extra)", "nodes", ok.right.doc.nodes.length)

  const bad = { $schema: "trident-workflow-v1", meta: { name: "x", tier: 1 }, nodes: [{ id: "n1", type: "print" }], edges: [] }
  const no = yield* Effect.either(compileCard(bad))
  if (no._tag !== "Left") {
    console.error("NEGATIVE SHOULD REFUSE")
    process.exit(1)
  }
  const token = (no.left as any).code
  console.log("compile.negative", token)
  if (token !== "[JESL UNKNOWN-NODE]") process.exit(1)
  console.log("COMPILE_SMOKE_OK")
})

Effect.runPromise(main as any).then(
  () => process.exit(0),
  (e) => { console.error(e); process.exit(1) }
)
