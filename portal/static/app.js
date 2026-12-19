/* ASH Citizen Portal — renders the canonical lifecycle event stream.
   One stream in; every panel derived from it. See portal/EVENTS.md. */
"use strict";

const PHASES = [
  { id: "plan", label: "Plan" },
  { id: "spec", label: "Spec & approval" },
  { id: "test", label: "Write tests (RED)" },
  { id: "build", label: "Implement (GREEN)" },
  { id: "evaluate", label: "Evaluate & regress" },
  { id: "review", label: "Review" },
];
const AGENTS = ["planner", "spec-writer", "test", "build", "evaluator", "ai-reviewer"];

const state = {
  trace: "", summary: "", branch: "", status: "idle",
  acs: {}, acOrder: [],
  phase: {}, phaseNote: {}, agent: {},
  runs: [], gate: null, commit: null, events: [],
};

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const clock = (ts) => {
  const d = new Date((ts || Date.now() / 1000) * 1000);
  return d.toTimeString().slice(0, 8);
};

/* ---------- ingest ---------- */
function setAcsFromLedger(list) {
  (list || []).forEach((ac) => {
    if (!state.acs[ac.id]) { state.acs[ac.id] = { text: ac.text, covered: false }; state.acOrder.push(ac.id); }
    else state.acs[ac.id].text = ac.text;
  });
}

function applyEvent(ev) {
  switch (ev.type) {
    case "trace_minted":
      state.summary = ev.summary || state.summary;
      setAcsFromLedger(ev.acs);
      if (state.status === "idle") state.status = "ready";
      break;
    case "spec_approved": state.status = "spec_approved"; break;
    case "phase":
      state.phase[ev.name] = ev.status;
      if (ev.note) state.phaseNote[ev.name] = ev.note;
      break;
    case "subagent":
      state.agent[ev.agent] = ev.status;
      if (ev.note && ev.status !== "start") state.phaseNote[currentPhase()] = ev.note;
      break;
    case "test_run": state.runs.push(ev); break;
    case "coverage":
      if (!state.acs[ev.ac_id]) { state.acs[ev.ac_id] = { text: ev.ac_id, covered: false }; state.acOrder.push(ev.ac_id); }
      state.acs[ev.ac_id].covered = ev.covered !== false;
      break;
    case "gate": state.gate = ev; break;
    case "commit": state.commit = ev; state.status = "committed"; break;
    default: break;
  }
}
function currentPhase() {
  let last = "";
  PHASES.forEach((p) => { if (state.phase[p.id]) last = p.id; });
  return last;
}

/* ---------- stream row ---------- */
function describe(ev) {
  switch (ev.type) {
    case "trace_minted": return { ico: "◈", cls: "ev-accent", title: "Trace minted", detail: ev.summary };
    case "spec_approved": return { ico: "✓", cls: "ev-blue", title: "Spec approved", detail: "signed, spec-approved token minted" };
    case "session_start": return { ico: "◉", cls: "ev-blue", title: "Session hydrated", detail: "context pulled from branch → trace → ledger" };
    case "phase": return { ico: "◇", cls: "ev-accent", title: `Phase: ${ev.name} ${ev.status}`, detail: ev.note || "" };
    case "subagent": return { ico: "◆", cls: ev.status === "start" ? "ev-accent" : "", title: `${ev.agent} ${ev.status}`, detail: ev.note || "" };
    case "test_run": {
      const ok = (ev.failed || 0) === 0;
      return { ico: ok ? "✓" : "✕", cls: ok ? "ev-pass" : "ev-red",
        title: `Sandbox · ${ev.kind} run`,
        detail: `${ev.passed || 0} passed, ${ev.failed || 0} failed of ${ev.total || 0} · ${ev.duration_s ?? "?"}s` };
    }
    case "coverage": return { ico: "✓", cls: "ev-pass", title: `AC covered · ${ev.ac_id}`, detail: "" };
    case "gate": {
      const pass = ev.decision === "pass";
      return { ico: pass ? "⟐" : "⊘", cls: pass ? "ev-pass" : "ev-deny",
        title: `Gate · ${ev.action} ${pass ? "allowed" : "blocked"}`, detail: ev.reason || "" };
    }
    case "commit": return { ico: "⬢", cls: "ev-pass", title: "Governed commit", detail: `${ev.sha ? ev.sha + " · " : ""}${ev.message || ""}` };
    case "note": return { ico: "•", cls: "", title: "Note", detail: ev.text || "" };
    case "tool_use": return { ico: "›", cls: "", title: `tool · ${ev.tool || "?"}`, detail: "" };
    default: return { ico: "·", cls: "", title: ev.type, detail: "" };
  }
}
function appendStreamRow(ev) {
  const stream = $("stream");
  const emptyEl = stream.querySelector(".empty");
  if (emptyEl) emptyEl.remove();
  const d = describe(ev);
  const row = document.createElement("div");
  row.className = "ev " + d.cls;
  row.innerHTML =
    `<div class="ev-ico">${d.ico}</div>` +
    `<div class="ev-body"><div class="ev-title"><b>${esc(d.title)}</b></div>` +
    (d.detail ? `<div class="ev-detail">${esc(d.detail)}</div>` : "") + `</div>` +
    `<div class="ev-time">${clock(ev.ts)}</div>`;
  stream.appendChild(row);
  stream.scrollTop = stream.scrollHeight;
}

/* ---------- panels ---------- */
function renderHeader() {
  $("trace-id").textContent = state.trace || "—";
  $("trace-summary").textContent = state.summary || "Waiting for a trace…";
  $("trace-branch").textContent = state.branch || "—";
  $("trace-acount").textContent = `${state.acOrder.length} acceptance criteria`;
  const pill = $("status-pill");
  pill.textContent = state.status.replace("_", " ");
  pill.className = "pill pill-" + state.status;
}
function renderStepper() {
  const nodes = PHASES.map((p) => {
    const st = state.phase[p.id];
    const cls = st === "done" ? "done" : st === "start" ? "active" : "";
    const note = state.phaseNote[p.id] ? `<span class="step-note">${esc(state.phaseNote[p.id])}</span>` : "";
    return `<li class="step ${cls}">${esc(p.label)}${note}</li>`;
  });
  // terminal nodes
  const gateCls = state.gate ? (state.gate.decision === "pass" ? "done" : "active") : "";
  nodes.push(`<li class="step ${gateCls}">Commit gate</li>`);
  nodes.push(`<li class="step ${state.commit ? "done" : ""}">Shipped</li>`);
  $("stepper").innerHTML = nodes.join("");
}
function renderAcs() {
  const el = $("aclist");
  if (!state.acOrder.length) { el.innerHTML = '<li class="empty">No criteria yet.</li>'; $("ac-cov").textContent = "0 / 0 covered"; return; }
  let covered = 0;
  el.innerHTML = state.acOrder.map((id) => {
    const ac = state.acs[id]; if (ac.covered) covered++;
    return `<li class="${ac.covered ? "covered" : ""}">` +
      `<span class="ac-box ${ac.covered ? "covered" : ""}">${ac.covered ? "✓" : ""}</span>` +
      `<span><span class="ac-id">${esc(id)}</span><br><span class="ac-text">${esc(ac.text)}</span></span></li>`;
  }).join("");
  $("ac-cov").textContent = `${covered} / ${state.acOrder.length} covered`;
}
function renderGate() {
  const shield = $("gate-shield"), verdict = $("gate-verdict"), reason = $("gate-reason");
  if (!state.gate) { shield.className = "gate-shield gate-idle"; shield.textContent = "⟐"; verdict.textContent = "Fails closed"; reason.textContent = "No governed commit yet."; return; }
  const pass = state.gate.decision === "pass";
  shield.className = "gate-shield " + (pass ? "gate-pass" : "gate-deny");
  shield.textContent = pass ? "⟐" : "⊘";
  verdict.textContent = pass ? "Commit allowed" : "Blocked";
  reason.textContent = state.gate.reason || (pass ? "signature verified" : "");
}
function renderSandbox() {
  const el = $("sandbox");
  if (!state.runs.length) { el.innerHTML = '<div class="empty">No runs yet.</div>'; return; }
  el.innerHTML = state.runs.slice(-4).reverse().map((r) => {
    const ok = (r.failed || 0) === 0;
    return `<div class="run ${ok ? "pass" : "fail"}">` +
      `<div class="run-h"><span class="run-kind">${esc(r.kind)} ${ok ? "passed" : "failed"}</span>` +
      `<span class="run-dur">${r.duration_s ?? "?"}s</span></div>` +
      `<div class="run-body">` +
      `<span class="run-stat s-pass"><b>${r.passed || 0}</b><span>passed</span></span>` +
      `<span class="run-stat s-fail"><b>${r.failed || 0}</b><span>failed</span></span>` +
      `<span class="run-stat s-total"><b>${r.total || 0}</b><span>total</span></span></div></div>`;
  }).join("");
}
function renderAgents() {
  $("agents").innerHTML = AGENTS.map((a) => {
    const st = state.agent[a];
    const cls = st === "done" ? "done" : st === "start" ? "active" : "";
    return `<span class="agent ${cls}"><i></i>${esc(a)}</span>`;
  }).join("");
}
function renderPanels() { renderHeader(); renderStepper(); renderAcs(); renderGate(); renderSandbox(); renderAgents(); $("stream-count").textContent = `${state.events.length} events`; }

/* ---------- wire up ---------- */
function ingest(ev) { state.events.push(ev); applyEvent(ev); appendStreamRow(ev); }

function loadSnapshot(snap) {
  const traces = snap.traces || {};
  const ids = Object.keys(traces);
  if (!ids.length) { renderPanels(); return; }
  ids.sort((a, b) => (traces[b].events || []).length - (traces[a].events || []).length);
  const t = traces[ids[0]];
  const L = t.ledger || {};
  state.trace = L.trace_id || ids[0];
  state.summary = L.summary || "";
  state.branch = L.branch || "";
  if (L.status) state.status = L.status;
  setAcsFromLedger(L.acceptance_criteria);
  $("stream").innerHTML = "";
  state.events = []; state.runs = []; state.phase = {}; state.agent = {}; state.gate = null; state.commit = null;
  (t.events || []).forEach(ingest);
  if (L.status) state.status = L.status;
  if (snap.repo) $("repo-label").textContent = snap.repo;
  renderPanels();
}

function connect() {
  const conn = $("conn"), label = $("conn-label");
  const es = new EventSource("/events");
  es.addEventListener("open", () => { conn.className = "conn conn-on"; label.textContent = "live"; });
  es.addEventListener("error", () => { conn.className = "conn conn-off"; label.textContent = "reconnecting…"; });
  es.addEventListener("snapshot", (e) => { loadSnapshot(JSON.parse(e.data)); });
  es.addEventListener("append", (e) => { ingest(JSON.parse(e.data)); renderPanels(); });
  es.addEventListener("ping", () => {});
}

renderPanels();
connect();
