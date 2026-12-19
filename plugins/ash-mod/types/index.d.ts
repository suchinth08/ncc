export type AshRun = {
  kind: string
  passed: number
  failed: number
  total: number
  duration_s: number
}

export type AshView = {
  trace: string
  summary: string
  status: string
  branch: string
  phases: Record<string, string>
  agents: Record<string, string>
  acsCovered: number
  acsTotal: number
  runs: AshRun[]
  gate: { decision: string; reason: string } | null
  committed: boolean
  recent: { type: string; label: string }[]
  root: string
}

declare module 'claude-code' {
  interface PluginState {
    'ash-harness': { view: Shaped<AshView> }
  }
}
