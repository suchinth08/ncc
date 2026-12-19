/* ASH Citizen Portal — renders the canonical lifecycle event stream.
   One stream in; every panel derived from it. See portal/EVENTS.md.

   Multi-story: the side nav lists the project and every worked story. The
   selected story's lifecycle renders in the main area. Progress view:
   completed steps stack on top, exactly ONE active step shows its processing
   traces underneath it, pending steps sit dim below. Click a completed step
   to expand its traces. Nothing moves line-to-line. */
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

const STATE_LABEL = {
  committed: "shipped", active: "in progress", spec_approved: "approved",
  ready: "ready", idle: "queued",
};

/* top-level app state: raw per-trace data + derived views + selection */
const state = {
  project: {},
  raw: {},        // id -> { ledger, events: [] }
  views: {},      // id -> derived view
  order: [],      // sidebar order (most recent first)
  selected: "",
  expanded: {},   // id -> Set(stepId) expanded in the progress panel
};

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

/* ---------- per-trace view: a fresh object replayed from events ---------- */
function freshView() {
  const v = {
    trace: "", summary: "", branch: "", status: "idle",
    acs: {}, acOrder: [], steps: {}, current: "",
    agents: {}, runs: [], gate: null, commit: null, events: [], lastTs: 0,
  };
  STEP_IDS.forEach((id) => { v.steps[id] = { status: "pending", traces: [], summary: "" }; });
  return v;
}
function setActive(v, id) {
  if (!v.steps[id]) return;
  if (v.steps[id].status !== "done") v.steps[id].status = "active";
  v.current = id;
}
function trace(v, id, text) {
  const s = v.steps[id] || v.steps[v.current] || v.steps.intake;
  if (!s || !text) return;
  s.traces.push(text);
  if (s.traces.length > 10) s.traces.shift();
}
function summarize(v, id, text) { if (v.steps[id]) v.steps[id].summary = text; }
function setAcsFromLedger(v, list) {
  (list || []).forEach((ac) => {
    if (!v.acs[ac.id]) { v.acs[ac.id] = { text: ac.text, covered: false }; v.acOrder.push(ac.id); }
    else v.acs[ac.id].text = ac.text;
  });
}

function applyEvent(v, ev) {
  if (typeof ev.ts === "number" && ev.ts > v.lastTs) v.lastTs = ev.ts;
  switch (ev.type) {
    case "trace_minted":
      v.summary = ev.summary || v.summary;
      setAcsFromLedger(v, ev.acs);
      if (v.status === "idle") v.status = "ready";
      setActive(v, "intake");
      trace(v, "intake", "trace minted · acceptance criteria seeded");
      break;
    case "session_start":
      setActive(v, "intake");
      trace(v, "intake", "session hydrated · context from branch → trace → ledger");
      break;
    case "phase":
      if (ev.status === "start") {
        if (v.steps.intake.status === "active") v.steps.intake.status = "done";
        setActive(v, ev.name);
        if (ev.note) trace(v, ev.name, ev.note);
      } else if (ev.status === "done" && v.steps[ev.name]) {
        v.steps[ev.name].status = "done";
      }
      break;
    case "subagent":
      v.agents[ev.agent] = ev.status;
      trace(v, v.current || "intake", `${ev.agent} ${ev.status}${ev.note ? " · " + ev.note : ""}`);
      break;
    case "test_run": {
      v.runs.push(ev);
      const ok = (ev.failed || 0) === 0;
      trace(v, v.current || "build", `${String(ev.kind).toUpperCase()} ${ok ? "passed" : "FAILED"} ${ev.passed || 0}/${ev.total || 0} · ${ev.duration_s}s`);
      summarize(v, v.current, `${ev.kind} ${ev.passed || 0}/${ev.total || 0}`);
      break;
    }
    case "coverage":
      if (!v.acs[ev.ac_id]) { v.acs[ev.ac_id] = { text: ev.ac_id, covered: false }; v.acOrder.push(ev.ac_id); }
      if (ev.covered !== false) v.acs[ev.ac_id].covered = true;
      trace(v, v.current || "build", `AC covered · ${ev.ac_id}`);
      break;
    case "spec_approved":
      v.status = "spec_approved";
      setActive(v, "spec");
      trace(v, "spec", "spec approved · signed token minted");
      summarize(v, "spec", "signed & approved");
      break;
    case "gate":
      v.gate = ev;
      setActive(v, "gate");
      trace(v, "gate", `${ev.action} ${ev.decision === "pass" ? "allowed" : "blocked"}${ev.reason ? " · " + ev.reason : ""}`);
      summarize(v, "gate", ev.decision === "pass" ? "allowed" : "blocked");
      if (ev.decision === "pass") v.steps.gate.status = "done";
      break;
    case "commit":
      v.commit = ev;
      v.status = "committed";
      v.steps.gate.status = "done";
      setActive(v, "ship");
      trace(v, "ship", `commit ${ev.sha || ""} · ${ev.message || ""}`);
      summarize(v, "ship", ev.sha || "committed");
      v.steps.ship.status = "done";
      break;
    case "note":
      trace(v, v.current || "intake", ev.text || "");
      break;
    default: break;
  }
}

function deriveView(raw) {
  const v = freshView();
  const L = raw.ledger || {};
  v.trace = L.trace_id || "";
  v.summary = L.summary || "";
  v.branch = L.branch || "";
  setAcsFromLedger(v, L.acceptance_criteria);
  (raw.events || []).forEach((ev) => { v.events.push(ev); applyEvent(v, ev); });
  if (v.status === "idle" && L.status) v.status = L.status;
  if (!v.trace) v.trace = (raw.events && raw.events[0] && raw.events[0].trace) || "";
  return v;
}

/* story status for the side-nav dot: distinguishes an in-flight story */
function storyStatus(v) {
  if (!v) return "idle";
  if (v.commit || v.status === "committed") return "committed";
  const anyActive = STEP_IDS.some((id) => v.steps[id].status === "active");
  const anyDone = STEP_IDS.some((id) => v.steps[id].status === "done");
  if (anyActive || anyDone) return "active";
  return v.status || "idle";
}

/* ---------- recompute views + sidebar order ---------- */
function recomputeAll() {
  state.views = {};
  Object.keys(state.raw).forEach((id) => { state.views[id] = deriveView(state.raw[id]); });
  recomputeOrder();
}
function recomputeOrder() {
  state.order = Object.keys(state.raw).sort((a, b) => {
    const va = state.views[a], vb = state.views[b];
    return (vb ? vb.lastTs : 0) - (va ? va.lastTs : 0);
  });
}
function exp(id) { return state.expanded[id] || (state.expanded[id] = new Set()); }

/* ---------- side nav ---------- */
function renderSidebar() {
  const p = state.project || {};
  $("ws-name").textContent = p.name || "Workspace";
  const rows = [
    ["Archetype", p.archetype, false],
    ["Compliance", p.compliance_class, true],
    ["Baseline", p.control_baseline, false],
    ["Sandbox", p.sandbox, false],
    ["Jira", p.jira_project, false],
    ["Repo", p.repo, false],
  ].filter((r) => r[1]);
  $("ws-rows").innerHTML = rows.map(([k, val, chip]) =>
    `<dt>${esc(k)}</dt><dd class="${chip ? "ws-chip" : ""}">${esc(val)}</dd>`).join("");

  $("stories-count").textContent = String(state.order.length);
  const list = $("story-list");
  if (!state.order.length) { list.innerHTML = '<div class="empty">No stories yet.</div>'; return; }
  list.innerHTML = state.order.map((id) => {
    const v = state.views[id];
    const st = storyStatus(v);
    const sel = id === state.selected ? " selected" : "";
    return `<button type="button" class="story-item${sel}" data-trace="${esc(id)}">` +
      `<span class="story-dot st-${esc(st)}"></span>` +
      `<span class="story-body"><span class="story-id">${esc(v.trace || id)}</span>` +
      `<span class="story-sum">${esc(v.summary || "—")}</span></span>` +
      `<span class="story-state">${esc(STATE_LABEL[st] || st)}</span></button>`;
  }).join("");
}

/* ---------- main panels (driven by the selected view) ---------- */
function renderHeader(v) {
  $("trace-id").textContent = (v && v.trace) || "—";
  $("trace-summary").textContent = (v && v.summary) || "Waiting for a trace…";
  $("trace-branch").textContent = (v && v.branch) || "—";
  $("trace-acount").textContent = `${v ? v.acOrder.length : 0} acceptance criteria`;
  const pill = $("status-pill");
  const s = (v && v.status) || "idle";
  pill.textContent = s.replace("_", " ");
  pill.className = "pill pill-" + s;
}

function tracesHtml(list, doneVariant) {
  const cls = doneVariant ? "act-traces act-traces-done" : "act-traces";
  const rows = (list.length ? list : ["working…"]).map((t) => {
    const dim = !list.length ? " act-dim" : "";
    return `<div class="act-trace${dim}">${esc(t)}</div>`;
  }).join("");
  return `<div class="${cls}">${rows}</div>`;
}

function renderActivity(v) {
  const el = $("activity");
  if (!v) { el.innerHTML = '<div class="empty">Listening on the ASH event stream…</div>'; return; }
  const open = exp(state.selected);
  const done = [], pending = [];
  let active = null;
  STEP_IDS.forEach((id) => {
    const st = v.steps[id].status;
    if (st === "done") done.push(id);
    else if (st === "active") active = id;
    else pending.push(id);
  });
  if (!done.length && !active) { el.innerHTML = '<div class="empty">Listening on the ASH event stream…</div>'; return; }

  let html = "";
  done.forEach((id) => {
    const s = v.steps[id];
    const has = s.traces.length > 0;
    const isOpen = open.has(id);
    html += `<div class="act-row act-done${has ? " act-clickable" : ""}" data-step="${id}">` +
      `<span class="act-mark">✓</span>` +
      `<span class="act-label">${esc(STEP_LABEL[id])}</span>` +
      (s.summary ? `<span class="act-sum">${esc(s.summary)}</span>` : "") +
      (has ? `<span class="act-chevron">${isOpen ? "▾" : "▸"}</span>` : "") + `</div>`;
    if (has && isOpen) html += tracesHtml(s.traces, true);
  });
  if (active) {
    html += `<div class="act-row act-active"><span class="act-mark act-spin">●</span>` +
      `<span class="act-label">${esc(STEP_LABEL[active])}</span><span class="act-tag">processing</span></div>`;
    html += tracesHtml(v.steps[active].traces.slice(-6), false);
  }
  pending.forEach((id) => {
    html += `<div class="act-row act-pending"><span class="act-mark">○</span>` +
      `<span class="act-label">${esc(STEP_LABEL[id])}</span></div>`;
  });
  el.innerHTML = html;
}

function renderAcs(v) {
  const el = $("aclist");
  if (!v || !v.acOrder.length) { el.innerHTML = '<li class="empty">No criteria yet.</li>'; $("ac-cov").textContent = "0 / 0 covered"; return; }
  let covered = 0;
  el.innerHTML = v.acOrder.map((id) => {
    const ac = v.acs[id]; if (ac.covered) covered++;
    return `<li class="${ac.covered ? "covered" : ""}">` +
      `<span class="ac-box ${ac.covered ? "covered" : ""}">${ac.covered ? "✓" : ""}</span>` +
      `<span><span class="ac-id">${esc(id)}</span><br><span class="ac-text">${esc(ac.text)}</span></span></li>`;
  }).join("");
  $("ac-cov").textContent = `${covered} / ${v.acOrder.length} covered`;
}
function renderGate(v) {
  const shield = $("gate-shield"), verdict = $("gate-verdict"), reason = $("gate-reason");
  const g = v && v.gate;
  if (!g) { shield.className = "gate-shield gate-idle"; shield.textContent = "⟐"; verdict.textContent = "Fails closed"; reason.textContent = "No governed commit yet."; return; }
  const pass = g.decision === "pass";
  shield.className = "gate-shield " + (pass ? "gate-pass" : "gate-deny");
  shield.textContent = pass ? "⟐" : "⊘";
  verdict.textContent = pass ? "Commit allowed" : "Blocked";
  reason.textContent = g.reason || (pass ? "signature verified" : "");
}
function renderSandbox(v) {
  const el = $("sandbox");
  const runs = (v && v.runs) || [];
  if (!runs.length) { el.innerHTML = '<div class="empty">No runs yet.</div>'; return; }
  el.innerHTML = runs.slice(-4).reverse().map((r) => {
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
function renderAgents(v) {
  const agents = (v && v.agents) || {};
  $("agents").innerHTML = AGENTS.map((a) => {
    const s = agents[a];
    const cls = s === "done" ? "done" : s === "start" ? "active" : "";
    return `<span class="agent ${cls}"><i></i>${esc(a)}</span>`;
  }).join("");
}

function renderMain() {
  const v = state.views[state.selected];
  renderHeader(v); renderActivity(v); renderAcs(v); renderGate(v); renderSandbox(v); renderAgents(v);
  $("stream-count").textContent = `${v ? v.events.length : 0} events`;
}
function renderAll() { renderSidebar(); renderMain(); }

/* ---------- SSE wiring ---------- */
function pickDefault() {
  if (state.selected && state.raw[state.selected]) return state.selected;
  return state.order[0] || "";
}

function loadSnapshot(snap) {
  state.project = snap.project || {};
  state.raw = {};
  const traces = snap.traces || {};
  Object.keys(traces).forEach((id) => {
    state.raw[id] = { ledger: traces[id].ledger || {}, events: (traces[id].events || []).slice() };
  });
  recomputeAll();
  state.selected = pickDefault();
  renderAll();
}

function onAppend(ev) {
  const id = ev.trace;
  if (!id) return;
  let r = state.raw[id];
  if (!r) r = state.raw[id] = { ledger: { trace_id: id }, events: [] };
  const prev = state.views[id];
  // a fresh run of an already-shipped trace (demo loops): clear the finished run
  if (ev.type === "trace_minted" && prev && (prev.commit || prev.status === "committed")) {
    r.events = [];
    if (state.expanded[id]) state.expanded[id].clear();
  }
  r.events.push(ev);
  state.views[id] = deriveView(r);
  recomputeOrder();
  if (!state.selected || !state.raw[state.selected]) state.selected = pickDefault();
  renderAll();
}

function connect() {
  const conn = $("conn"), label = $("conn-label");
  const setConn = (cls, text) => { if (conn) conn.className = cls; if (label) label.textContent = text; };
  const es = new EventSource("/events");
  es.addEventListener("open", () => setConn("conn conn-on", "live"));
  es.addEventListener("error", () => setConn("conn conn-off", "reconnecting…"));
  es.addEventListener("snapshot", (e) => { loadSnapshot(JSON.parse(e.data)); });
  es.addEventListener("append", (e) => { onAppend(JSON.parse(e.data)); });
  es.addEventListener("ping", () => {});
}

function wireSidebarClicks() {
  $("story-list").addEventListener("click", (e) => {
    const row = e.target.closest(".story-item");
    if (!row) return;
    const id = row.getAttribute("data-trace");
    if (!id || id === state.selected) return;
    state.selected = id;
    renderAll();
  });
}
function wireActivityClicks() {
  $("activity").addEventListener("click", (e) => {
    const row = e.target.closest(".act-row.act-clickable");
    if (!row) return;
    const id = row.getAttribute("data-step");
    const open = exp(state.selected);
    if (open.has(id)) open.delete(id); else open.add(id);
    renderActivity(state.views[state.selected]);
  });
}

renderAll();
wireSidebarClicks();
wireActivityClicks();
connect();
