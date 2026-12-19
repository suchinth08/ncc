import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

import type { AshView, AshStep } from '../types'

/* ASH second renderer. Reads the SAME canonical event stream the Citizen Portal
   reads (.ash/events/<trace>.jsonl + .ash/ledger/*.json) and draws it inside
   Claude Code: a live Pane + a status-line entry. One stream, two renderers.

   Progress model (matches the portal): completed steps stack on top, exactly ONE
   active step shows its processing traces underneath, pending steps sit below. */

const PANE = 'ash-lifecycle'
const AGENTS = ['planner', 'spec-writer', 'test', 'build', 'evaluator', 'ai-reviewer']

const STEP_DEFS: [string, string][] = [
  ['intake', 'Intake'],
  ['plan', 'Plan'],
  ['spec', 'Spec & approval'],
  ['test', 'Write tests (RED)'],
  ['build', 'Implement (GREEN)'],
  ['evaluate', 'Evaluate & regress'],
  ['review', 'Review'],
  ['gate', 'Commit gate'],
  ['ship', 'Ship'],
]

// In a real project the mod reads the project's own ./.ash. For the pilot demo
// it falls back to the portal's demo repo so it animates next to the web portal.
// Both candidates are resolved relative to the session working directory.
const DEMO_ROOT = 'ncc/portal/.demo-repo'

const EMPTY: AshView = {
  trace: '', summary: '', status: 'idle', branch: '',
  agents: {}, acsCovered: 0, acsTotal: 0,
  runs: [], gate: null, committed: false, steps: [], root: '',
}

const view = atom({ plugin: 'ash-harness', key: 'view' } as const, EMPTY, { shape: 'ash-view-2' })

type Ctx = {
  steps: Record<string, AshStep>
  current: string
  agents: Record<string, string>
  runs: any[]
  gate: { decision: string; reason: string } | null
  committed: boolean
  covered: Set<string>
  status: string
  summary: string
  acsTotal: number
}

function newCtx(): Ctx {
  const steps: Record<string, AshStep> = {}
  for (const [id, label] of STEP_DEFS) steps[id] = { id, label, status: 'pending', summary: '', traces: [] }
  return { steps, current: '', agents: {}, runs: [], gate: null, committed: false, covered: new Set(), status: 'idle', summary: '', acsTotal: 0 }
}

function setActive(c: Ctx, id: string) {
  if (!c.steps[id]) return
  if (c.steps[id].status !== 'done') c.steps[id].status = 'active'
  c.current = id
}
function trace(c: Ctx, id: string, text: string) {
  const s = c.steps[id] || c.steps[c.current] || c.steps.intake
  if (!s || !text) return
  s.traces.push(text)
  if (s.traces.length > 10) s.traces.shift()
}

function applyEvent(c: Ctx, ev: any) {
  switch (ev.type) {
    case 'trace_minted':
      if (!c.summary) c.summary = ev.summary || ''
      if (c.status === 'idle') c.status = 'ready'
      if (Array.isArray(ev.acs)) c.acsTotal = Math.max(c.acsTotal, ev.acs.length)
      setActive(c, 'intake'); trace(c, 'intake', 'trace minted · acceptance criteria seeded')
      break
    case 'session_start':
      setActive(c, 'intake'); trace(c, 'intake', 'session hydrated · branch → trace → ledger')
      break
    case 'phase':
      if (ev.status === 'start') {
        if (c.steps.intake!.status === 'active') c.steps.intake!.status = 'done'
        setActive(c, ev.name)
        if (ev.note) trace(c, ev.name, ev.note)
      } else if (ev.status === 'done') {
        const st = c.steps[ev.name]
        if (st) st.status = 'done'
      }
      break
    case 'subagent':
      c.agents[ev.agent] = ev.status
      trace(c, c.current || 'intake', `${ev.agent} ${ev.status}${ev.note ? ' · ' + ev.note : ''}`)
      break
    case 'test_run': {
      c.runs.push(ev)
      const ok = (ev.failed || 0) === 0
      trace(c, c.current || 'build', `${String(ev.kind).toUpperCase()} ${ok ? 'passed' : 'FAILED'} ${ev.passed || 0}/${ev.total || 0} · ${ev.duration_s}s`)
      const cs = c.steps[c.current]
      if (cs) cs.summary = `${ev.kind} ${ev.passed || 0}/${ev.total || 0}`
      break
    }
    case 'coverage':
      if (ev.covered !== false) c.covered.add(ev.ac_id)
      trace(c, c.current || 'build', `AC covered · ${ev.ac_id}`)
      break
    case 'spec_approved':
      c.status = 'spec_approved'
      setActive(c, 'spec'); trace(c, 'spec', 'spec approved · signed token minted')
      c.steps.spec!.summary = 'signed & approved'
      break
    case 'gate':
      c.gate = { decision: ev.decision, reason: ev.reason || '' }
      setActive(c, 'gate'); trace(c, 'gate', `${ev.action} ${ev.decision === 'pass' ? 'allowed' : 'blocked'}${ev.reason ? ' · ' + ev.reason : ''}`)
      c.steps.gate!.summary = ev.decision === 'pass' ? 'allowed' : 'blocked'
      if (ev.decision === 'pass') c.steps.gate!.status = 'done'
      break
    case 'commit':
      c.committed = true; c.status = 'committed'
      c.steps.gate!.status = 'done'
      setActive(c, 'ship'); trace(c, 'ship', `commit ${ev.sha || ''} · ${ev.message || ''}`)
      c.steps.ship!.summary = ev.sha || 'committed'
      c.steps.ship!.status = 'done'
      break
    case 'note':
      trace(c, c.current || 'intake', ev.text || '')
      break
    default: break
  }
}

function statusText(v: AshView): string {
  if (!v.trace) return '◆ ASH · waiting for a trace'
  const last = v.runs[v.runs.length - 1]
  const run = last ? ` · ${last.kind} ${(last.failed || 0) === 0 ? '✓' : '✗'} ${last.passed || 0}/${last.total || 0}` : ''
  const gate = v.gate ? ` · gate ${v.gate.decision === 'pass' ? '✓' : '✗'}` : ''
  return `◆ ASH ${v.trace} · ${v.status} · AC ${v.acsCovered}/${v.acsTotal}${run}${gate}`
}

export const register: Register = (on) => {
  on('session.start', async ($, e, next) => {
    const findRoot = async (): Promise<string> => {
      for (const cand of ['.', DEMO_ROOT]) {
        try {
          if (await $.fs.exists(`${cand}/.ash/events`)) {
            const entries = await $.fs.list(`${cand}/.ash/events`)
            if (entries.some((x: any) => x.name.endsWith('.jsonl'))) return cand
          }
        } catch { /* keep looking */ }
      }
      return ''
    }

    const readAsh = async (root: string): Promise<AshView> => {
      const v: AshView = { ...EMPTY, agents: {}, runs: [], gate: null, steps: [], root }
      if (!root) return v
      const c = newCtx()
      try {
        for (const f of await $.fs.list(`${root}/.ash/ledger`)) {
          if (!f.name.endsWith('.json')) continue
          const L = JSON.parse(await $.fs.read(`${root}/.ash/ledger/${f.name}`))
          v.trace = L.trace_id || v.trace
          c.summary = L.summary || c.summary
          v.branch = L.branch || v.branch
          if (L.status) c.status = L.status
          if (Array.isArray(L.acceptance_criteria)) c.acsTotal = L.acceptance_criteria.length
        }
      } catch { /* no ledger yet */ }
      try {
        for (const f of await $.fs.list(`${root}/.ash/events`)) {
          if (!f.name.endsWith('.jsonl')) continue
          const text = await $.fs.read(`${root}/.ash/events/${f.name}`)
          for (const line of text.split('\n')) {
            const s = line.trim()
            if (!s) continue
            try { applyEvent(c, JSON.parse(s)) } catch { /* skip bad line */ }
          }
        }
      } catch { /* no events yet */ }
      v.summary = c.summary || v.summary
      v.status = c.status
      v.agents = c.agents
      v.runs = c.runs
      v.gate = c.gate
      v.committed = c.committed
      v.acsTotal = c.acsTotal
      v.acsCovered = c.covered.size
      v.steps = STEP_DEFS.map(([id]) => c.steps[id]!)
      return v
    }

    const refresh = async () => {
      const v = await readAsh(await findRoot())
      await update($, view, () => v)
      $.ui.status(statusText(v))
    }

    await $.command.register({ name: 'ash', description: 'Open the ASH lifecycle pane' })
    void $.ui.open({ id: PANE, title: 'ASH · Lifecycle' })
    await refresh()
    $.clock.every(1500, refresh)
    return next(e)
  })

  on('command.run', { command: 'ash' }, async ($) => {
    await $.ui.open({ id: PANE, title: 'ASH · Lifecycle' })
    return { text: 'ASH lifecycle pane opened.' }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text } = $.ui.resolve(e)
    const v = await read($, view)

    if (!v.trace) {
      return (
        <Box flexDirection="column">
          <Text bold>◆ ASH · Agentic SDLC Harness</Text>
          <Text dimColor>Listening on the .ash event stream…</Text>
        </Box>
      )
    }

    const done = v.steps.filter((s) => s.status === 'done')
    const active = v.steps.find((s) => s.status === 'active')
    const pending = v.steps.filter((s) => s.status === 'pending')
    const agentLine = AGENTS.map((a) => `${a}${v.agents[a] === 'done' ? '✓' : v.agents[a] === 'start' ? '●' : '·'}`).join('  ')

    return (
      <Box flexDirection="column" gap={1}>
        <Box flexDirection="column">
          <Text bold>◆ ASH · {v.trace} · {v.status}</Text>
          <Text>{v.summary}</Text>
          <Text dimColor>{v.branch}</Text>
        </Box>

        <Box flexDirection="column">
          {/* completed — on top */}
          {done.map((s) => (
            <Text key={s.id}>✓ {s.label}{s.summary ? `  —  ${s.summary}` : ''}</Text>
          ))}

          {/* the one active step + its processing traces underneath */}
          {active && (
            <Box flexDirection="column">
              <Text bold>● {active.label}  (processing)</Text>
              {(active.traces.length ? active.traces.slice(-5) : ['working…']).map((t, i) => (
                <Text key={'t' + i} dimColor>{'    › ' + t}</Text>
              ))}
            </Box>
          )}

          {/* pending — dim, static, below */}
          {pending.map((s) => (
            <Text key={s.id} dimColor>○ {s.label}</Text>
          ))}
        </Box>

        <Text dimColor>AC {v.acsCovered}/{v.acsTotal}   ·   {agentLine}</Text>
      </Box>
    )
  })
}
