/* ASH Admin Portal (Phase 1) — login + Config / Connectors / Tokens.
   Edits git-tracked config (you commit); shows Store-B status read-only. */
"use strict";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const PROJECT_FIELDS = [
  ["name", "Name"], ["archetype", "Archetype"], ["compliance_class", "Compliance class"],
  ["control_baseline", "Control baseline"], ["sandbox", "Sandbox"],
  ["jira_project", "Jira project"], ["repo", "Repo"],
];
const CRED_FOR = { jira: "JIRA_API_TOKEN", github: "GITHUB_PAT" };

const state = { config: { project: {}, connectors: {} }, status: null };

function getPath(obj, path) {
  return path.split(".").reduce((o, k) => (o == null ? undefined : o[k]), obj);
}
function setPath(obj, path, value) {
  const keys = path.split(".");
  let o = obj;
  for (let i = 0; i < keys.length - 1; i++) {
    if (typeof o[keys[i]] !== "object" || o[keys[i]] == null) o[keys[i]] = {};
    o = o[keys[i]];
  }
  o[keys[keys.length - 1]] = value;
}

function row(path, label, value, disabled) {
  return `<div class="frow"><label>${esc(label)}</label>` +
    `<input data-path="${esc(path)}" value="${esc(value || "")}"${disabled ? " disabled" : ""} /></div>`;
}

function renderConfig() {
  const p = state.config.project || {};
  $("config-form").innerHTML = PROJECT_FIELDS
    .map(([k, label]) => row(`project.${k}`, label, p[k])).join("") +
    `<div class="form-hint">Saved to <code>.ash/project.json</code> in your working tree — commit it yourself through the gate.</div>`;
}

function credChip(name) {
  const present = state.status && state.status.credentials && state.status.credentials[name];
  const cls = present ? "on" : "off";
  const text = present ? "present (local)" : "missing";
  return `<span class="cred-row"><span class="cred-name">${esc(name)}</span>` +
    `<span class="chip ${cls}"><i></i>${text}</span></span>`;
}

function renderConnectors() {
  const c = state.config.connectors || {};
  const jira = c.jira || {}, gh = c.github || {};
  $("connectors-form").innerHTML =
    row("connectors.jira.site", "Jira site", jira.site) +
    row("connectors.jira.project", "Jira project", jira.project) +
    `<div class="frow"><label>Jira credential</label><div>${credChip(CRED_FOR.jira)}</div></div>` +
    row("connectors.github.owner_repo", "GitHub owner/repo", gh.owner_repo) +
    `<div class="frow"><label>GitHub credential</label><div>${credChip(CRED_FOR.github)}</div></div>` +
    `<div class="form-hint">References are config (committed). Credentials stay local — set <code>JIRA_API_TOKEN</code> / <code>GITHUB_PAT</code> in your env or <code>.ash.local/</code>.</div>`;
}

function statChip(label, value) {
  let cls = "off", text = label + ": unknown";
  if (value === true) { cls = "on"; text = label; }
  else if (value === false) { cls = "bad"; text = "not " + label; }
  return `<span class="chip ${cls}"><i></i>${esc(text)}</span>`;
}

function renderTokens() {
  const st = state.status || {};
  const keyChip = st.gate_key_present
    ? `<span class="chip on"><i></i>ASH_GATE_KEY present</span>`
    : `<span class="chip off"><i></i>ASH_GATE_KEY missing</span>`;
  const tokens = st.tokens || {};
  const ids = Object.keys(tokens);
  const rows = ids.length ? ids.map((t) => {
    const s = tokens[t];
    return `<div class="tok"><span class="tok-id">${esc(t)}</span><span class="tok-chips">` +
      statChip("present", s.present) +
      statChip("spec approved", s.spec_approved) +
      statChip("signature valid", s.signature_valid) +
      `</span></div>`;
  }).join("") : `<div class="empty">No traces with a ledger or token yet.</div>`;
  $("tokens-board").innerHTML = `<div class="board-key">Gate key ${keyChip}</div>` + rows;
}

function renderAll() { renderConfig(); renderConnectors(); renderTokens(); }

function gatherPayload() {
  const payload = JSON.parse(JSON.stringify(state.config));
  if (!payload.project) payload.project = {};
  if (!payload.connectors) payload.connectors = {};
  document.querySelectorAll("#app input[data-path]").forEach((el) => {
    const v = el.value.trim();
    if (v === "" && getPath(payload, el.getAttribute("data-path")) === undefined) return;
    setPath(payload, el.getAttribute("data-path"), v);
  });
  return payload;
}

async function save(msgId) {
  const msg = $(msgId);
  msg.className = "form-msg"; msg.textContent = "saving…";
  const payload = gatherPayload();
  try {
    const r = await fetch("/api/config", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await r.json();
    if (r.status === 200) {
      state.config = payload;
      msg.className = "form-msg ok";
      msg.textContent = "wrote " + (data.written || []).join(", ") + " — commit it in your terminal.";
      await loadStatus(); renderAll();
    } else {
      msg.className = "form-msg err";
      msg.textContent = data.error || "save failed";
    }
  } catch (e) {
    msg.className = "form-msg err"; msg.textContent = "network error";
  }
}

async function loadStatus() {
  try {
    const r = await fetch("/api/status");
    state.status = r.status === 200 ? await r.json() : null;
  } catch (e) { state.status = null; }
}

function showLogin() { $("login").hidden = false; $("app").hidden = true; }
function showApp() { $("login").hidden = true; $("app").hidden = false; }

function wireTabs() {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      tab.classList.add("active");
      const which = tab.getAttribute("data-tab");
      ["config", "connectors", "tokens"].forEach((p) => { $("panel-" + p).hidden = (p !== which); });
    });
  });
}

async function boot() {
  const r = await fetch("/api/config");
  if (r.status === 200) {
    state.config = await r.json();
    showApp(); await loadStatus(); renderAll();
  } else {
    showLogin();
  }
}

function wireLogin() {
  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = $("login-err"); err.hidden = true;
    const r = await fetch("/login", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password: $("pw").value }),
    });
    if (r.status === 200) { $("pw").value = ""; boot(); }
    else { err.hidden = false; err.textContent = "Invalid credential."; }
  });
}

wireTabs();
wireLogin();
$("save-config").addEventListener("click", () => save("config-msg"));
$("save-connectors").addEventListener("click", () => save("connectors-msg"));
boot();
