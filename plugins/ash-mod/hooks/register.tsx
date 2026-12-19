import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

import type { AshView, AshRun } from '../types'

/* ASH second renderer. Reads the SAME canonical event stream the Citizen Portal
   reads (.ash/events/<trace>.jsonl + .ash/ledger/*.json) and draws it inside
   Claude Code: a live Pane + a status-line entry. One stream, two renderers. */

const PANE = 'ash-lifecycle'
const PHASES = ['plan', 'spec', 'test', 'build', 'evaluate', 'review']
const AGENTS = ['planner', 'spec-writer', 'test', 'build', 'evaluator', 'ai-reviewer']

// In a real project the mod reads the project's own ./.ash. For the pilot demo
// it falls back to the portal's demo repo so it animates next to the web portal.
// Both candidates are resolved relative to the session working directory.
const DEMO_ROOT = 'ncc/portal/.demo-repo'

const EMPTY: AshView = {
  trace: '', summary: '', status: 'idle', branch: '',
  phases: {}, agents: {}, acsCovered: 0, acsTotal: 0,
  runs: [], gate: null, committed: false, recent: [], root: '',
}

const view = atom({ plugin: 'ash-harness', key: 'view' } as const, EMPTY, { shape: 'ash-view-1' })

function labelFor(ev: any): string {
  switch (ev.type) {
    case 'trace_minted': return `trace minted · ${ev.summary || ''}`
    case 'spec_approved': return 'spec approved (signed token)'
    case 'session_start': return 'session hydrated'
    case 'phase': return `phase ${ev.name} ${ev.status}`
    case 'subagent': return `${ev.agent} ${ev.status}`
    case 'test_run': return `${ev.kind} ${(ev.failed || 0) === 0 ? 'passed' : 'FAILED'} ${ev.passed || 0}/${ev.total || 0}`
    case 'coverage': return `AC covered ${ev.ac_id}`
    case 'gate': return `gate ${ev.action} ${ev.decision === 'pass' ? 'allowed' : 'blocked'}`
    case 'commit': return `commit ${ev.sha || ''}`
    case 'note': return ev.text || 'note'
    default: return ev.type
  }
}

function applyEvent(v: AshView, ev: any, covered: Set<string>): void {
  switch (ev.type) {
    case 'trace_minted':
      if (!v.summary) v.summary = ev.summary || ''
      if (v.status === 'idle') v.status = 'ready'
      if (Array.isArray(ev.acs)) v.acsTotal = Math.max(v.acsTotal, ev.acs.length)
      break
    case 'spec_approved': v.status = 'spec_approved'; break
    case 'phase': v.phases[ev.name] = ev.status; break
    case 'subagent': v.agents[ev.agent] = ev.status; break
    case 'test_run': v.runs.push(ev as AshRun); break
    case 'coverage': if (ev.covered !== false) covered.add(ev.ac_id); break
    case 'gate': v.gate = { decision: ev.decision, reason: ev.reason || '' }; break
    case 'commit': v.committed = true; v.status = 'committed'; break
    default: break
  }
  v.recent.push({ type: ev.type, label: labelFor(ev) })
  if (v.recent.length > 7) v.recent.shift()
}

function statusText(v: AshView): string {
  if (!v.trace) return '◆ ASH · waiting for a trace'
  const last = v.runs[v.runs.length - 1]
  const run = last ? ` · ${last.kind} ${(last.failed || 0) === 0 ? '✓' : '✗'} ${last.passed || 0}/${last.total || 0}` : ''
  const gate = v.gate ? ` · gate ${v.gate.decision === 'pass' ? '✓' : '✗'}` : ''
  return `◆ ASH ${v.trace} · ${v.status} · AC ${v.acsCovered}/${v.acsTotal}${run}${gate}`
}

const mark = (st: string | undefined) => (st === 'done' ? '✓' : st === 'start' ? '●' : '·')

export const register: Register = (on) => {
  on('session.start', async ($, e, next) => {
    const findRoot = async (): Promise<string> => {
      for (const c of ['.', DEMO_ROOT]) {
        try {
          if (await $.fs.exists(`${c}/.ash/events`)) {
            const entries = await $.fs.list(`${c}/.ash/events`)
            if (entries.some((x: any) => x.name.endsWith('.jsonl'))) return c
          }
        } catch { /* keep looking */ }
      }
      return ''
    }

    const readAsh = async (root: string): Promise<AshView> => {
      const v: AshView = { ...EMPTY, phases: {}, agents: {}, runs: [], recent: [], gate: null, root }
      if (!root) return v
      try {
        for (const f of await $.fs.list(`${root}/.ash/ledger`)) {
          if (!f.name.endsWith('.json')) continue
          const L = JSON.parse(await $.fs.read(`${root}/.ash/ledger/${f.name}`))
          v.trace = L.trace_id || v.trace
          v.summary = L.summary || v.summary
          v.branch = L.branch || v.branch
          if (L.status) v.status = L.status
          if (Array.isArray(L.acceptance_criteria)) v.acsTotal = L.acceptance_criteria.length
        }
      } catch { /* no ledger yet */ }
      try {
        const covered = new Set<string>()
        for (const f of await $.fs.list(`${root}/.ash/events`)) {
          if (!f.name.endsWith('.jsonl')) continue
          const text = await $.fs.read(`${root}/.ash/events/${f.name}`)
          for (const line of text.split('\n')) {
            const s = line.trim()
            if (!s) continue
            try { applyEvent(v, JSON.parse(s), covered) } catch { /* skip bad line */ }
          }
        }
        v.acsCovered = covered.size
      } catch { /* no events yet */ }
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
    const last = v.runs[v.runs.length - 1]
    const phaseLine = PHASES.map((p) => `${p} ${mark(v.phases[p])}`).join('   ')
    const agentLine = AGENTS.map((a) => `${a}${mark(v.agents[a])}`).join('  ')

    if (!v.trace) {
      return (
        <Box flexDirection="column">
          <Text bold>◆ ASH · Agentic SDLC Harness</Text>
          <Text dimColor>Listening on the .ash event stream…</Text>
        </Box>
      )
    }

    return (
      <Box flexDirection="column" gap={1}>
        <Box flexDirection="column">
          <Text bold>◆ ASH · {v.trace} · {v.status}</Text>
          <Text>{v.summary}</Text>
          <Text dimColor>{v.branch}</Text>
        </Box>

        <Box flexDirection="column">
          <Text bold>Lifecycle</Text>
          <Text>{phaseLine}   gate {v.gate ? (v.gate.decision === 'pass' ? '✓' : '✗') : '·'}   ship {v.committed ? '✓' : '·'}</Text>
        </Box>

        <Box flexDirection="column">
          <Text bold>Sandbox</Text>
          {last
            ? <Text>{last.kind} {(last.failed || 0) === 0 ? 'PASSED' : 'FAILED'} — {last.passed || 0} passed, {last.failed || 0} failed of {last.total || 0} · {last.duration_s}s</Text>
            : <Text dimColor>no runs yet</Text>}
          <Text dimColor>AC coverage {v.acsCovered}/{v.acsTotal}   ·   subagents {agentLine}</Text>
        </Box>

        {v.gate && (
          <Box flexDirection="column">
            <Text bold>Commit gate</Text>
            <Text>{v.gate.decision === 'pass' ? '✓ commit allowed' : '✗ blocked'} — {v.gate.reason}</Text>
          </Box>
        )}

        <Box flexDirection="column">
          <Text bold>Recent</Text>
          {v.recent.slice().reverse().map((r, i) => (
            <Text key={'r' + i} dimColor>• {r.label}</Text>
          ))}
        </Box>
      </Box>
    )
  })
}
