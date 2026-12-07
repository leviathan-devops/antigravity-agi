/**
 * EpochSeal v6.0 — Selective Hydra v4.0 AgentHealthLexicon (ported from hydra-v4.0/src/lexicons/health-lexicon.ts).
 * Classifies live session/actor health: STUCK_NO_ACTIVITY | PROVIDER_QUOTA | SESSION_CRASH | SLOW_LEGIT | HEALTHY.
 */

export type HealthSeverity = "INFO" | "HIGH" | "CRITICAL"

export interface HealthEvidence {
  lastActivityAgeMs: number
  streamGrowing: boolean
  providerErrorCount: number
  sessionStatus: "running" | "error" | "closed" | string
  pastEta: boolean
  observedAt?: number
  source?: string
}

export interface HealthPatternFamily {
  id: "STUCK_NO_ACTIVITY" | "PROVIDER_QUOTA" | "SESSION_CRASH" | "SLOW_LEGIT"
  kind: "activity-evidence" | "provider-evidence" | "session-evidence"
  matcher: (e: HealthEvidence) => boolean
  triggerCondition: (e: HealthEvidence) => boolean
  severity: HealthSeverity
  remediationHook: string
}

export interface HealthClassification {
  patternId: HealthPatternFamily["id"] | "HEALTHY"
  kind: string
  severity: HealthSeverity
  triggered: boolean
  remediationHook: string
  evidence: HealthEvidence
}

// 5 minutes = 2x observed max reasoning gap (~2.5 min)
export const STUCK_ACTIVITY_WINDOW_MS = 5 * 60_000
// >=2 provider 429/500 errors in window distinguishes quota exhaustion from transient glitch
export const PROVIDER_QUOTA_ERROR_FLOOR = 2

export const HEALTH_LEXICON: HealthPatternFamily[] = [
  {
    id: "STUCK_NO_ACTIVITY",
    kind: "activity-evidence",
    matcher: (e) => e.lastActivityAgeMs > STUCK_ACTIVITY_WINDOW_MS && !e.streamGrowing,
    triggerCondition: (e) => e.pastEta,
    severity: "HIGH",
    remediationHook: "KILL_AND_RESPAWN",
  },
  {
    id: "PROVIDER_QUOTA",
    kind: "provider-evidence",
    matcher: (e) => e.providerErrorCount >= PROVIDER_QUOTA_ERROR_FLOOR,
    triggerCondition: () => true,
    severity: "HIGH",
    remediationHook: "KILL_AND_RESPAWN_WITH_MODEL_SWITCH",
  },
  {
    id: "SESSION_CRASH",
    kind: "session-evidence",
    matcher: (e) => e.sessionStatus === "error" || e.sessionStatus === "closed",
    triggerCondition: () => true,
    severity: "CRITICAL",
    remediationHook: "RESPAWN_IMMEDIATE",
  },
  {
    id: "SLOW_LEGIT",
    kind: "activity-evidence",
    matcher: (e) => e.streamGrowing && e.lastActivityAgeMs > STUCK_ACTIVITY_WINDOW_MS,
    triggerCondition: () => true,
    severity: "INFO",
    remediationHook: "WAIT",
  },
]

const SEVERITY_ORDER: Record<HealthSeverity, number> = {
  CRITICAL: 3,
  HIGH: 2,
  INFO: 1,
}

export class AgentHealthLexicon {
  constructor(private readonly patterns: HealthPatternFamily[] = HEALTH_LEXICON) {}

  classify(evidence: HealthEvidence): HealthClassification {
    const matches = this.patterns.filter((p) => p.matcher(evidence) && p.triggerCondition(evidence))
    if (matches.length === 0) {
      return {
        patternId: "HEALTHY",
        kind: "activity-evidence",
        severity: "INFO",
        triggered: false,
        remediationHook: "NONE",
        evidence,
      }
    }
    const best = [...matches].sort((a, b) => SEVERITY_ORDER[b.severity] - SEVERITY_ORDER[a.severity])[0]
    return {
      patternId: best.id,
      kind: best.kind,
      severity: best.severity,
      triggered: true,
      remediationHook: best.remediationHook,
      evidence,
    }
  }
}
