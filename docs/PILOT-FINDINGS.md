# NCC / ASH plugin: pilot findings

Running log of changes the ncc plugin needs, and of places the workflow got stuck, found while building **KAN-1** in `payroll-validation` (2026-12-20).
Each item has evidence, so a fix can be planned and checked. Status is per item. Items marked "fixed on branch" are in `fix/pilot-findings-kan-1` and need a plugin reload to take effect. Anything marked UNVERIFIED has not been exercised against a live Claude Code session.

Severity: **S1** breaks governance or audit guarantees · **S2** blocks or slows the lifecycle · **S3** friction or polish.

## S1: governance does not do what it claims

### F-01 Phase and subagent events never fire (fixed on branch fix/pilot-findings-kan-1; verify after plugin reload)
- **Claim:** the sdlc skill says hooks emit `phase` / `subagent` start+done on every `Task` dispatch.
- **Observed:** `.ash/events/KAN-1.jsonl` has only `trace_minted`, `spec_approved` and `test_run`. There are no `phase`, `subagent`, `coverage`, `gate` or `commit` events, although plan, spec, maintain, test, build, evaluate and review all ran.
- **Cause (code read):** `hooks.json` matcher is `"Task"` and `event_emitter.py:78` tests `tool == "Task"`. In this Claude Code build the dispatch tool is named `Agent`, so the hook never matches.
- **Second cause (code read):** `PHASE_FOR_AGENT` in `ash_core/events.py` is keyed by bare names (`planner`, `test`, ...), but dispatches here use the namespaced `subagent_type` (`ash-subagents:planner`). Even with the matcher fixed, the lookup would miss. Strip the `plugin:` prefix before lookup.
- **Impact:** the Citizen Portal timeline and the audit trail miss every phase. Confirmed by the user: "status not moving in user portal yet".
- **Fix:** match both `Task|Agent` in `hooks.json`, `event_emitter.py` and `subagent_pre.py`. Add a test that replays a dispatch payload with each tool name.

### F-02 Edit-scope guard (SoD) is a no-op for subagents (fixed on branch, UNVERIFIED live: `agent_type` is empty for plugin agents in `SubagentStop`, so the guard now also resolves the role from the registered `agent_id`; whether PreToolUse edits carry `agent_id` is still to be confirmed from hook-debug)
- **Cause (code read):** `tdd_guard.py:48` reads `ASH_ROLE` from the hook process's own environment. The skill says to `export ASH_ROLE=...` in Bash, but each Bash call is its own shell and the hook runs in the Claude Code process, so the export never reaches it. The guard returns early when no role is set.
- **Observed:** the test agent happened to edit only `tests/`, and the build agent only `src/`. That was obedience to its prompt, not enforcement.
- **Fix:** derive the role from the dispatched subagent (`subagent_type`, e.g. `ash-subagents:test`) recorded by `subagent_pre.py` into a per-trace state file the guard reads, not from an env var. Add a test where a "test" agent tries to write `src/`.

### F-03 Approval token is minted by the same party that is gated (open (design))
- `ASH_GATE_KEY` sits in the project `.env`, readable by the agent. In this run I minted the signed `spec_approved` token on the user's chat message ("approved"). The signature proves possession of the key, not that a PO approved.
- **Fix:** keep the key out of any agent-readable file (CI secret or Trace Action only). Locally, make approval require an interactive human step, and have the token record who approved and from where.

### F-04 `trace_mint --action approve` can wipe the ledger (fixed on branch)
- `--acceptance` defaults to `[]` and the ledger is rewritten on every action. Running `approve` without re-passing the ACs and summary overwrites `acceptance_criteria` with an empty list. I had to re-derive and re-pass them.
- **Fix:** `approve` should load the existing ledger and only change status and write the token.

## S2: blocks or slows the lifecycle

### F-05 No Jira fetch: ACs are hand-copied (fixed on branch (`--from-jira`); the Atlassian MCP route is still untested)
- `trace_mint.py` takes `--acceptance` as hand-typed JSON. A nonexistent key (`KAN-12`) was accepted, and I drafted ACs for it. The mistake surfaced only when I queried Jira by hand.
- The manifest lists `connectors: [jira, github]` but no Jira tool was available in the session. `env_required` has `JIRA_TOKEN` but not `JIRA_URL` or `JIRA_EMAIL`, which Atlassian API tokens need.
- **Fix:** `trace_mint.py --from-jira KAN-n` that fetches the issue, fails if it doesn't exist, and takes ACs from the description. Add `JIRA_URL` and `JIRA_EMAIL` to `env_required`. Document the Atlassian MCP route.

### F-06 DoD gates are not provisioned by the archetype (fixed on branch (archetype ships pytest.ini, pyproject mutmut config, pytest-cov))
- The story's definition of done needs a coverage threshold and a mutation gate. The archetype ships neither: `requirements.txt` has `mutmut` but no `pytest-cov`, and there is no pytest or mutmut config.
- **Fix:** ship `pytest.ini` / `pyproject.toml` with `--cov-branch --cov-fail-under`, a working `[tool.mutmut]` block, and `pytest-cov` in requirements.

### F-07 Config files belong to neither edit scope (mitigated on branch by F-06; the `config` edit scope is not added)
- `edit_scope` allows test: `tests/**`, `spec/**` and build: `src/**`. `test_dod_a_coverage_gate_configured` can only pass by editing `pytest.ini` or `requirements.txt`, which no role may touch. Gate 1 cannot go green without a human.
- **Fix:** add a `config` scope (a platform or human role) in `edit_scope`, or provision the files in F-06 so no role needs them.

### F-08 Mutation gate stuck for about 13 minutes (mitigated on branch (working mutmut config verified: 113 mutants, 94 killed); evaluator time-box not done)
- **Cause 1:** mutmut 3 rejects the default `mutants_dir` when the source path is `.` (`mutants_dir overlap` error).
- **Cause 2:** mutmut wraps functions in a trampoline, so `ingest_csv.__defaults__` is `None` and `test_ac04d_default_cap_constant` fails stats collection. Mutmut stops on the first failing test.
- **Cause 3:** the evaluator has no time box or heartbeat, so it kept retrying. A stop message only lands at its next tool round.
- **Evidence of value:** after deselecting those tests, a partial run reached 142 killed and 6 survived out of 148. The gate is worth fixing, not dropping.
- **Fix:** ship a mutmut config in the archetype; give the evaluator a per-gate time budget and a rule to report "unrun" with the reason; add a spec-writer or test rule that tests don't introspect function internals.

### F-09 Order: baseline runs after spec approval (fixed on branch (skill text only))
- The skill lists `maintain` for brownfield but not where it runs. I ran it after approval. The spec-writer labelled statements "characterization" or "RED" by reading code, without running anything, and one label was wrong (AC-03.b). It was only caught once tests ran.
- **Fix:** for brownfield, run the `maintain` baseline before spec-writer and pass its characterization output in. Have the PO see which statements were verified by a run.

### F-10 Session start directory is not the project root (fixed: skill text + hooks)
- The session started in `/Users/sudheer/claudedir`, the parent of the repo. Preconditions failed ("not a git repository") and the ASH state was a level down. I only found `.ash/` by looking in `payroll-validation/`.
- **Hooks (found live after reload):** the dispatch hooks used the session's start folder, so with the project one level down they wrote `phase`/`subagent` events to `<parent>/.ash/events/no-trace.jsonl`, not the project's trace, and the portal did not move. `ash_core.trace.find_project_root` now resolves the project (ancestors, then exactly one level down) in the SessionStart, commit-gate, dispatch and emitter hooks.
- **Fix:** the sdlc skill should locate the ASH project (nearest `ash.project.yaml` or `.ash/project.json`, including one level down) and say which one it is using.

### F-11 Slash command naming (open)
- `/ncc:sdlc` did not exist; the skill is `ash-base:sdlc`. The plugin is called ncc, but its components are `ash-base`, `ash-subagents`, `ash-sop-nongxp`.
- **Fix:** pick one public name, or register an alias so `/ncc:sdlc` resolves.

### F-19 `done` fired at launch for background agents (fixed, live check pending)
- A background `Agent` call returns as soon as the agent is launched, so the PostToolUse hook emitted `phase done` about 0.1 s after `start`.
- **Fix:** skip `done` when the response is "Async agent launched"; emit `done` from a new `SubagentStop` hook, idempotently (one `done` per dispatch).
- **Observed live (hook-debug, 0.1.3):** a background launch returns `{"isAsync": true, "status": "async_launched", "agentId": "..."}` (a dict, not text), so 0.1.2's string check missed it. `SubagentStop` carries `agent_id` but `agent_type` is **empty**.
- **Fix (0.1.4):** record `agentId -> agent` from the launch response in `.ash/agents.json`; `SubagentStop` resolves the agent by `agent_id`.
- **Still unverified:** that `SubagentStop` fires for ASH agents at their real completion (confirm with the next dispatch).

## S3: friction

- **F-12 Branch name truncation:** `trace_mint.py` stores a branch name cut at 40 characters in the ledger (`...payroll-bat`) while the real branch is full length. Make the ledger store the real branch, or create the branch itself, with the same slug.
- **F-13 `trace_mint` doesn't create the branch**, and the repo had no commits (unborn branch). The first commit would sweep in `.ash/` and `.claude/`. Add a bootstrap step and a `.gitignore` check.
- **F-14 `test_run` classification and noise:** every run with any failure is logged `kind: red`, including the build phase's final 141 pass / 1 fail. Runs from the evaluator's scratch copies (for example 179 total, 74 failed) are written into the KAN-1 trace. Classify by phase, and ignore runs whose cwd isn't the repo.
- **F-15 Gate-guard prompt on the first Bash call** blocked a harmless read-only command until I restated facts. It works, but is noisy for read-only commands.
- **F-16 RTM test is brittle:** `test_dod_c` hard-codes "at least 35 sub-IDs", exactly the current spec size, and its docstring includes a literal `KAN-1.AC-NN.x`. The RTM check belongs in the plugin, not as a per-project test.
- **F-17 `DOD.b` (mutation) has no AC mapping**, so story-coverage reports it unmapped even though the spec calls it advisory.
- **F-18 Spec-writer overwrote `spec/KAN-1.md` with a placeholder** mid-run, then recovered. Writes to the spec should be append-safe or versioned.

### F-20 Memory, code map and "prove reload" were claimed but did not exist (fixed in 0.1.5)
- **Observed:** `planner.md`, `blueprint/SKILL.md` and `maintain.md` referred to a "code graph", the SOX rule S6 to a "memory store", and `maintain` to proving "reload". None existed. A new session only got the ledger (story, status, ACs); `decisions` was always empty; phase outcomes, the last test run and the baseline were lost.
- **Fix:** `ash_core/memory.py` appends each finished phase's summary (from `SubagentStop`) to `.ash/memory/<TRACE>.md`, scrubbed and capped, labelled auto-captured and not PO-approved. `ash_core/codemap.py` builds `.ash/graph.json` (modules, symbols, imports, tests, and AC to test to module links from `# AC:` markers; lists ACs without tests). `ash_core/status.py` summarises phases and the last full test run from the event stream. `sessionstart_loader.build_context` injects all of it. `ash_core/reload_check.py` simulates a fresh session and fails if recorded state would not reach it. Instruction files now point at these.
- **Check:** run against KAN-1 from the parent folder: PASS; 4 ACs linked to 38 statements.
- **Not done:** the code map is Python-only and not refreshed automatically; memory capture depends on `SubagentStop` carrying `agent_type` or `agent_id`.

## Suggested fix order
1. F-01 and F-02: the audit trail and SoD must work before anything else is trusted.
2. F-04 and F-05: stop the ledger being wiped, and take ACs from Jira.
3. F-06, F-07 and F-08: make the definition-of-done gates runnable.
4. F-09 and F-10: ordering and project discovery.
5. The rest.

*This is observed from one story. Anything marked "Cause (code read)" was checked in the plugin source; the others are from the run's output. F-02's guard behaviour is inferred from the code and has not been exercised with a deliberate violation.*
