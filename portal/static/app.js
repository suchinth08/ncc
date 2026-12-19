/* ASH Citizen Portal — renders the canonical lifecycle event stream.
   One stream in; every panel derived from it. See portal/EVENTS.md.

   Progress view: completed steps stack on top, exactly ONE active step shows its
   processing traces underneath it, pending steps sit dim below. Nothing scrolls. */
"use strict";

const STEPS = [
  { id: "intake", label: "Intake" },
  { id: "plan", label: "Plan" },
  { id: "spec", label: "Spec & approval" },
  { id: "test", label: "Write tests (RED)" },
  { id: "build", label: "Implement (GREEN)" },
  { id: "evaluate", label: "Evaluate & regress" },
  { id: "review", label: "Review" },
  { id: "gate", label: "Commit gate" },
  { id: "ship", label: "Ship" },
];
const STEP_IDS = STEPS.map((s) => s.id);
const STEP_LABEL = Object.fromEntries(STEPS.map((s) => [s.id, s.label]));
const AGENTS = ["planner", "spec-writer", "test", "build", "evaluator", "ai-reviewer"];

const state = {
  trace: "", summary: "", branch: "", status: "idle",
  acs: {}, acOrder: [],
  steps: {}, current: "", expanded: new Set(),
  agents: {}, runs: [], gate: null, commit: null, events: [],
};
function resetSteps() {
  state.steps = {};
  STEP_IDS.forEach((id) => { state.steps[id] = { status: "pending", traces: [], summary: "" }; });
  state.current = "";
}
resetSteps();

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

/* ---------- step helpers ---------- */
function setActive(id) {
  if (!state.steps[id]) return;
  if (state.steps[id].status !== "done") state.steps[id].status = "active";
  state.current = id;
}
function trace(id, text) {
  const s = state.steps[id] || state.steps[state.current] || state.steps.intake;
  if (!s || !text) return;
  s.traces.push(text);
  if (s.traces.length > 10) s.traces.shift();
}
function summarize(id, text) { if (state.steps[id]) state.steps[id].summary = text; }

function setAcsFromLedger(list) {
  (list || []).forEach((ac) => {
    if (!state.acs[ac.id]) { state.acs[ac.id] = { text: ac.text, covered: false }; state.acOrder.push(ac.id); }
    else state.acs[ac.id].text = ac.text;
  });
}

/* ---------- ingest ---------- */
function applyEvent(ev) {
  switch (ev.type) {
    case "trace_minted":
      state.summary = ev.summary || state.summary;
      setAcsFromLedger(ev.acs);
      if (state.status === "idle") state.status = "ready";
      setActive("intake");
      trace("intake", "trace minted · acceptance criteria seeded");
      break;
    case "session_start":
      setActive("intake");
      trace("intake", "session hydrated · context from branch → trace → ledger");
      break;
    case "phase":
      if (ev.status === "start") {
        if (state.steps.intake.status === "active") state.steps.intake.status = "done";
        setActive(ev.name);
        if (ev.note) trace(ev.name, ev.note);
      } else if (ev.status === "done" && state.steps[ev.name]) {
        state.steps[ev.name].status = "done";
      }
      break;
    case "subagent":
      state.agents[ev.agent] = ev.status;
      trace(state.current || "intake", `${ev.agent} ${ev.status}${ev.note ? " · " + ev.note : ""}`);
      break;
    case "test_run": {
      state.runs.push(ev);
      const ok = (ev.failed || 0) === 0;
      trace(state.current || "build", `${ev.kind.toUpperCase()} ${ok ? "passed" : "FAILED"} ${ev.passed || 0}/${ev.total || 0} · ${ev.duration_s}s`);
      summarize(state.current, `${ev.kind} ${ev.passed || 0}/${ev.total || 0}`);
      break;
    }
    case "coverage":
      if (!state.acs[ev.ac_id]) { state.acs[ev.ac_id] = { text: ev.ac_id, covered: false }; state.acOrder.push(ev.ac_id); }
      if (ev.covered !== false) state.acs[ev.ac_id].covered = true;
      trace(state.current || "build", `AC covered · ${ev.ac_id}`);
      break;
    case "spec_approved":
      state.status = "spec_approved";
      setActive("spec");
      trace("spec", "spec approved · signed token minted");
      summarize("spec", "signed & approved");
      break;
    case "gate":
      state.gate = ev;
      setActive("gate");
      trace("gate", `${ev.action} ${ev.decision === "pass" ? "allowed" : "blocked"}${ev.reason ? " · " + ev.reason : ""}`);
      summarize("gate", ev.decision === "pass" ? "allowed" : "blocked");
      if (ev.decision === "pass") state.steps.gate.status = "done";
      break;
    case "commit":
      state.commit = ev;
      state.status = "committed";
      state.steps.gate.status = "done";
      setActive("ship");
      trace("ship", `commit ${ev.sha || ""} · ${ev.message || ""}`);
      summarize("ship", ev.sha || "committed");
      state.steps.ship.status = "done";
      break;
    case "note":
      trace(state.current || "intake", ev.text || "");
      break;
    default: break;
  }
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

function tracesHtml(list, doneVariant) {
  const cls = doneVariant ? "act-traces act-traces-done" : "act-traces";
  const rows = (list.length ? list : ["working…"]).map((t) => {
    const dim = !list.length ? " act-dim" : "";
    return `<div class="act-trace${dim}">${esc(t)}</div>`;
  }).join("");
  return `<div class="${cls}">${rows}</div>`;
}

function renderActivity() {
  const el = $("activity");
  const done = [], pending = [];
  let active = null;
  STEP_IDS.forEach((id) => {
    const st = state.steps[id].status;
    if (st === "done") done.push(id);
    else if (st === "active") active = id;
    else pending.push(id);
  });
  if (!done.length && !active) { el.innerHTML = '<div class="empty">Listening on the ASH event stream…</div>'; return; }

  let html = "";
  // completed — on top; click a row to expand its traces
  done.forEach((id) => {
    const s = state.steps[id];
    const has = s.traces.length > 0;
    const open = state.expanded.has(id);
    html += `<div class="act-row act-done${has ? " act-clickable" : ""}" data-step="${id}">` +
      `<span class="act-mark">✓</span>` +
      `<span class="act-label">${esc(STEP_LABEL[id])}</span>` +
      (s.summary ? `<span class="act-sum">${esc(s.summary)}</span>` : "") +
      (has ? `<span class="act-chevron">${open ? "▾" : "▸"}</span>` : "") + `</div>`;
    if (has && open) html += tracesHtml(s.traces, true);
  });
  // the one active step + its processing traces underneath (always expanded)
  if (active) {
    html += `<div class="act-row act-active"><span class="act-mark act-spin">●</span>` +
      `<span class="act-label">${esc(STEP_LABEL[active])}</span><span class="act-tag">processing</span></div>`;
    html += tracesHtml(state.steps[active].traces.slice(-6), false);
  }
  // pending — dim, static, below
  pending.forEach((id) => {
    html += `<div class="act-row act-pending"><span class="act-mark">○</span>` +
      `<span class="act-label">${esc(STEP_LABEL[id])}</span></div>`;
  });
  el.innerHTML = html;
}

function wireActivityClicks() {
  $("activity").addEventListener("click", (e) => {
    const row = e.target.closest(".act-row.act-clickable");
    if (!row) return;
    const id = row.getAttribute("data-step");
    if (state.expanded.has(id)) state.expanded.delete(id); else state.expanded.add(id);
    renderActivity();
  });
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
    const s = state.agents[a];
    const cls = s === "done" ? "done" : s === "start" ? "active" : "";
    return `<span class="agent ${cls}"><i></i>${esc(a)}</span>`;
  }).join("");
}
function renderPanels() {
  renderHeader(); renderActivity(); renderAcs(); renderGate(); renderSandbox(); renderAgents();
  $("stream-count").textContent = `${state.events.length} events`;
}

/* ---------- wire up ---------- */
function ingest(ev) { state.events.push(ev); applyEvent(ev); }

function resetRun() {
  state.acs = {}; state.acOrder = []; state.agents = {}; state.runs = [];
  state.gate = null; state.commit = null; state.events = []; resetSteps();
  state.expanded = new Set();
  state.status = "idle";
}

function loadSnapshot(snap) {
  const traces = snap.traces || {};
  const ids = Object.keys(traces);
  // reset
  resetRun();
  state.summary = ""; state.branch = ""; state.trace = "";
  if (ids.length) {
    ids.sort((a, b) => (traces[b].events || []).length - (traces[a].events || []).length);
    const t = traces[ids[0]];
    const L = t.ledger || {};
    state.trace = L.trace_id || ids[0];
    state.summary = L.summary || "";
    state.branch = L.branch || "";
    setAcsFromLedger(L.acceptance_criteria);
    (t.events || []).forEach(ingest);
    if (L.status) state.status = L.status;
  }
  if (snap.repo) $("repo-label").textContent = snap.repo;
  renderPanels();
}

function connect() {
  const conn = $("conn"), label = $("conn-label");
  const setConn = (cls, text) => { if (conn) conn.className = cls; if (label) label.textContent = text; };
  const es = new EventSource("/events");
  es.addEventListener("open", () => setConn("conn conn-on", "live"));
  es.addEventListener("error", () => setConn("conn conn-off", "reconnecting…"));
  es.addEventListener("snapshot", (e) => { loadSnapshot(JSON.parse(e.data)); });
  es.addEventListener("append", (e) => {
    const ev = JSON.parse(e.data);
    // a new run began (demo loops): clear the finished run before applying it
    if (ev.type === "trace_minted" && (state.commit || state.status === "committed")) resetRun();
    ingest(ev); renderPanels();
  });
  es.addEventListener("ping", () => {});
}

renderPanels();
wireActivityClicks();
connect();
