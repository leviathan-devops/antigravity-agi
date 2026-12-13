// Aether embedding for kernels/autoresearch.
// Aether Agents = circuit nodes. JESL = copper. Tokenflow = current.
export const AETHER_MACHINE = {
  schema: "aether-machine-v1" as const,
  kernel: "autoresearch",
  current: "tokenflow",
  copper: "jesl",
  ground: "journal:genesis",
  rails: ["Shell","Fs","Llm"],
  nodes: [
    { id: "seed", kind: "gate", role: "comparator", agent: "aether-node" },
    { id: "desk-context", kind: "pipeline", role: "series-R", agent: "aether-node" },
    { id: "desk-evidence", kind: "pipeline", role: "series-R", agent: "aether-node" },
    { id: "desk-architecture", kind: "pipeline", role: "series-R", agent: "aether-node" },
    { id: "synthesis", kind: "prompt", role: "generation-IC", agent: "aether-node" },
    { id: "verify", kind: "gate", role: "comparator", agent: "aether-node" },
    { id: "prove", kind: "triplet-writer", role: "test-point", agent: "aether-node" },
    { id: "sink", kind: "journal-sink", role: "ground-pad", agent: "aether-node" }
  ],
  traces: [{"from":"seed","to":"desk-context","via":"seed"},{"from":"seed","to":"desk-evidence","via":"seed"},{"from":"seed","to":"desk-architecture","via":"seed"},{"from":"desk-context","to":"synthesis","via":"context"},{"from":"desk-evidence","to":"synthesis","via":"evidence"},{"from":"desk-architecture","to":"synthesis","via":"architecture"},{"from":"synthesis","to":"verify","via":"output"},{"from":"verify","to":"prove","via":"gate"},{"from":"prove","to":"sink","via":"data"}] as const
} as const
