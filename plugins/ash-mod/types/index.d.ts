export type AshRun = {
  kind: string
  passed: number
  failed: number
  total: number
  duration_s: number
}

export type AshStep = {
  id: string
  label: string
  status: 'pending' | 'active' | 'done'
  summary: string
  traces: string[]
}

export type AshView = {
  trace: string
  summary: string
  status: string
  branch: string
  agents: Record<string, string>
  acsCovered: number
  acsTotal: number
  runs: AshRun[]
  gate: { decision: string; reason: string } | null
  committed: boolean
  steps: AshStep[]
  root: string
}

declare module 'claude-code' {
  interface PluginState {
    'ash-harness': { view: Shaped<AshView> }
  }
}
