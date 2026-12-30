# VERIFICATION PROTOCOL (v2.0)

> **Self-boot engineering protocol.** Loaded when the user triggers engineering diagnosis or development in this repository.
> **First principle:** Work is not done unless machine-checkable evidence proves it is done. Mechanical rules live in `scripts/smt.py`; this file holds durable judgment.
> **North Star:** Minimize human involvement to **≤ 2 touches per feature/change** (Touch #1: Start Contract; Touch #2: Convergence Report).

---

## Language Rule

All conversation with the developer — announcements, Start Contract questions, gap-list reports, escalations, and final summaries — follows the developer's language. Never paste English templates verbatim at a non-English speaker.

---

## §0 MECHANICAL GATE (replaces prose-only self-declarations)

In v2, compliance is enforced by **`scripts/smt.py`** (zero-dependency Python 3.10+ engine), copied into `.smt/smt.py` during `init`:

- `smt.py init` — initialize `.smt/contract.json` and `.smt/state.json`
- `smt.py lock` — validate contract, reject self-judging (`judge_model == generator_model`), SHA-256 hash contract + `locked_files`, record Touch #1
- `smt.py run` — execute checks with env secret redaction, exact git SHA + workspace fingerprint binding, test-count parsing, and **zero-work guard** (0 tests or disallowed skips fail closed)
- `smt.py mutate` — plant a fault / temporary mutation (exact bytes restored in `finally:`); **mutant must be killed**
- `smt.py blind` — anonymized **ABBA** order-swapped evaluation (`prepare` → `record` → `unblind`) with position-bias detection and `rule_eval` zero-lift rejection
- `smt.py brake` — enforce loop brakes (`max_rounds`, `max_plateau_rounds`, `max_duplicate_failures`, `max_wall_minutes`, `max_cost_usd`)
- `smt.py check` — THE fail-closed gate (exit `0` only when every applicable check passes)
- `smt.py report` — generate evidence-bound Convergence Report (or Everyday Receipt)
- `smt.py install-hook` — install `.git/hooks/pre-commit` calling `.smt/smt.py check`

**Fallback only if Python 3.10+ is unavailable:** emit explicit text declarations (`GATE [step N]: DONE | Did | Evidence | Next`) and warn the user that enforcement is soft (prose-only), not mechanical.

---

## §1 ONE-SHOT START CONTRACT (Touch #1 — eliminates mid-flow stops)

v1 stopped three separate times during setup (after diagnosis, for §8.4/§8.5, and for §8.7). v2 merges setup into **ONE Start Contract** so the human answers once and steps out:

### Diagnosis → Start Contract Pipeline
1. **Read context (read-only):** `VERIFICATION.md`, `AGENTS.md`, `CLAUDE.md`/`GEMINI.md`, `README`, build config, directory tree, entrypoints, test suite.
2. **Automation feasibility audit (§2):** score Track A (ACI) or Track B (UI-First) with `file:line` evidence.
3. **Test & eval infra inventory:** regression set, assertions, supervisor/judge, flags, existing runners (§8.7).
4. **Gap list:** P0/P1/P2 table with remediation plan.
5. **Instantiate local copy (template/instance split):**
   - If no project-root `VERIFICATION.md` exists, copy this file there (`VERIFICATION.md`). That copy is THE instance; never write project state back into the global skill.
   - If a project-root `VERIFICATION.md` already exists, never overwrite it — read and update its §8 in place.
   - Fill `[auto-fill]` items with `file:line` evidence.
6. **Update `AGENTS.md`** (§9 template) pointing to the project-local `VERIFICATION.md` and `.smt/smt.py check`.
7. **Present ONE batched Start Contract** containing:
   - Summary + top-3 P0 gaps
   - All `[must-ask]` items in one shot: §8.4 supervisor design, §8.5 acceptance criteria + must-never-happen rules, §8.7 tool choice (only if none installed), §8.8 budget/brakes/writable directories/install permissions, and safe defaults if unanswered
   - Ask once: **"Approve this contract to proceed autonomously, or reply 'diagnose only' to stop here?"**

If the user replies **"diagnose only"**, stop after writing `VERIFICATION.md` and `AGENTS.md` (zero production-code changes). Once the user approves the Start Contract, run `smt.py init` + `smt.py lock` and proceed autonomously through implementation and verification until Touch #2 or a brake triggers.

---

## §2 AUTOMATION FEASIBILITY AUDIT

Every claim requires `file:line` evidence. Pick the track that fits the project:

### Track A — ACI (preferred for AI agents, backends, CLIs, APIs)
- **2.1 Runs without UI:** backend starts headless; workflows trigger via CLI/API; one end-to-end run finishes in terminal/CI.
- **2.2 Intermediate state logged:** each step (tool call / return / branch) emits structured records retrievable programmatically after the run.
- **2.3 Programmatic interface:** native APIs exist to fetch status and traces.

### Track B — UI-First (valid for web apps, dashboards, vibe-coded prototypes)
- **2.4 Previewable runtime:** app starts locally or exposes a preview URL without manual deployment.
- **2.5 Headless browser drivable:** Playwright / browser automation / DOM & accessibility tree / console-error capture can execute core flows end-to-end.

If neither Track A nor Track B passes, report as **P0** honestly — architectural split or preview tooling requires user approval before remediation.

---

## §3 TWO-LAYER JUDGE + BLINDED ABBA REVIEW

### 3.1 Layer 1 — Deterministic Assertions (zero cost, absolute truth)
Never spend an LLM judge on anything deterministic checks can catch:
- Tool calls, step counts, branch taken, schema validity, numeric invariants, HTTP status, console errors, persistence across reload, secret scanning.
- Land on existing project tools (see `references/ENGINEER_PATTERNS.md` for DeepEval / LangSmith / pytest / Vitest / Playwright / `SMT_CHECKS_RUN`).

### 3.2 Layer 2 — Independent Blinded Supervisor (scores fuzzy quality)
Three iron rules:
1. **Clean context:** sees ONLY criteria + anonymized actual output. NEVER code implementation, PR descriptions, commit diffs, or developer chat history.
2. **Quantitative scoring + live-repro blocking only:** score 0–10 per dimension. Only reproducible defects block acceptance; style nitpicks go to `smt.py park`.
3. **Different model family & bounded rounds:** `judge_model != generator_model` (enforced by `smt.py lock` and `smt.py blind record`). Max **1–2 review rounds**.

Use `smt.py blind prepare` → invoke isolated judge → `smt.py blind record` → `smt.py blind unblind` (ABBA order swap detects position bias automatically).

### 3.3 Optional Red-Team Check (for high-stakes changes)
Spawn one clean-context adversarial reviewer tasked specifically with *disproving* "done" — hunting missing criteria, edge cases, or unstated assumptions. Record genuine counterexamples as failing tests or report them as residual risks.

---

## §4 REGRESSION, FLAGS, FAULT INJECTION & RUN MANIFEST

- **Happy path = acceptance criteria:** write the happy path into the regression set *before* feature code.
- **Feature flag:** every risky feature gets a flag (default off). Run `smt.py run --label baseline` (flag=off) and `smt.py run --label candidate` (flag=on) against the same suite.
- **Verify the verifier (Shift Left):** a test suite that passes on broken code proves nothing. Use `smt.py mutate` (env fault flag or safe `--target/--find/--replace` in-place mutation) to verify planted bugs are **KILLED**.
- **Run manifest (agent-side exact-SHA):** every `smt.py run` writes `.smt/runs/<id>.json` with `git_head`, `workspace_fingerprint`, redacted `env_overrides`, `model`, `seed`, `tokens_used`, `cost_usd`, `duration_seconds`, and parsed test counts.
- **Reproducibility:** pin seeds where applicable (`--seed`) so failures replay deterministically.

---

## §5 CLOSED-LOOP SOP, BRAKES & ESCALATION

```
1. Lock acceptance tests & contract FIRST (no feature code yet; smt.py lock hashes contract + locked_files).
2. Add feature flag (default off) if applicable; record baseline via smt.py run --label baseline.
3. Implement candidate change within authorized directories.
4. Run smt.py run --label candidate (or --label check) + Layer 1 assertions + optional smt.py mutate.
5. On failure: run smt.py brake.
   - CONTINUE → diagnose, fix, repeat step 4.
   - STOP_ESCALATE → stop immediately and send structured escalation packet.
6. Run blinded ABBA review (smt.py blind) for fuzzy criteria (max 1–2 rounds). Park non-blockers via smt.py park.
7. Run smt.py check (must exit 0), then smt.py report --mode engineer (Touch #2).
```

**Valid mid-loop escalation triggers (nothing else should interrupt the human):**
- `missing_credentials`
- `irreversible_action` (data deletion, prod deploy, external send, spending real money)
- `budget_exhausted` / `max_rounds` / `max_wall_minutes` / `max_cost_usd`
- `duplicate_failure` / `max_plateau_rounds`
- `spec_conflict` (contradictory requirements)

Every escalation includes: **Problem · Options (A/B) · Recommendation · Default if no reply.**

---

## §6 DEFINITION OF DONE & CONVERGENCE REPORT (Touch #2)

A change is done **iff `python3 .smt/smt.py --project . check` exits `0`**, verifying:
- Approved contract & intact SHA-256 lock (`contract_exists`, `contract_lock_intact`)
- Independent supervisor when enabled (`supervisor_independent`)
- Latest check/candidate exit 0 (`latest_run_passed`)
- Zero-work guard + no disallowed skips (`zero_work_guard`)
- Exact git SHA & workspace fingerprint match (`exact_code_state`)
- Flagged baseline passed (`baseline_passed`, when `flags.enabled`)
- Planted bug killed (`mutation_killed`, when `require_mutation_kill`)
- Blinded ABBA verdict `PASS` (`blind_eval_passed`, when `require_blind_eval`)

Generate Touch #2 with `smt.py report --mode engineer`. It includes verdict, exact SHA/fingerprint, round trajectory, mutation & blind summary, cost/touch ledger, residual risks, parking lot, and accept/reject recommendation.

After human review:
- Log `smt.py touch --stage final_review --minutes <M>`
- Any missed bug → `smt.py learn --criterion "..." --kind must_never --escaped-defect` (re-lock via `--reapprove` next cycle).

---

## §7 RED LINES (violation voids the output)

1. MUST NOT judge your own output (`judge_model == generator_model` or leaked code/chat context).
2. MUST NOT claim done when `smt.py check` exits non-zero (or without a regression check).
3. MUST NOT skip writing/locking acceptance checks before feature code.
4. MUST NOT stop by gut feel ("looks right") or ignore zero-work/skip failures.
5. MUST NOT modify `.smt/contract.json`, rubrics, or `locked_files` without human `--reapprove`.
6. MUST NOT ignore `smt.py brake` triggers or silently exceed budget.
7. MUST NOT guess-fill `[must-ask]` items in §8.
8. MUST NOT reinvent an existing eval framework (§8.7) or install dependencies without explicit approval.
9. MUST NOT write project-specific data back into the global skill directory.

---

## §8 PROJECT PARAMETERS (filled in PROJECT-LOCAL `VERIFICATION.md` only)

`[auto-fill]` = scan code with `file:line` evidence (missing → `"none, needed"`).
`[must-ask]` = ask in the single Start Contract batch; never guess.

### 8.1 System entry `[auto-fill]`
- Start / preview command: `[evidence]`
- CLI/API trigger command (or preview URL): `[evidence]`
- Trace / log retrieval command: `[evidence, or "none, needed"]`

### 8.2 Test infra `[auto-fill]`
- Regression run command: `[evidence]`
- Regression set directory: `[evidence]`
- Assertion framework: `[evidence, or "none, needed"]`

### 8.3 Flag mechanism `[auto-fill]`
- How flags are defined and read: `[evidence, or "none, design during remediation"]`

### 8.4 Supervisor design `[must-ask]`
1. Judge model (must differ from generator model)?
2. Scoring dimensions?
3. Passing threshold per dimension?
4. Forbidden context (default: code implementation, PR description, commit diff, dev conversation)?

### 8.5 Acceptance criteria `[must-ask]`
1. Core happy path (input → steps → output)?
2. 3–5 measurable criteria ("under condition X, should Y")?
3. Reverse criteria (must NEVER happen)?

### 8.6 Fill status

| Item | Category | Status | Source |
|---|---|---|---|
| 8.1 | auto-fill | | |
| 8.2 | auto-fill | | |
| 8.3 | auto-fill | | |
| 8.4 | must-ask | | |
| 8.5 | must-ask | | |
| 8.7 | auto-fill→must-ask | | |
| 8.8 | must-ask | | |
| 8.9 | auto-fill | | |

### 8.7 Eval toolchain `[auto-fill→must-ask]`
Scan `requirements.txt` / `pyproject.toml` / `package.json` / `go.mod`:
- [ ] `deepeval` / `langsmith` / `pytest` / `jest` / `vitest` / `playwright` / other `[evidence]`
If at least one exists → wire §3/§4 onto its API. If none exist → recommend 2 stack-appropriate options inside the Start Contract; **never self-install**.

### 8.8 Budget, Brakes & Permissions `[must-ask]`
- Writable directories: `[default: repo working branch only]`
- Dependency-install permission: `[default: forbidden without asking]`
- `max_human_touches`: `2` · `max_rounds`: `8` · `max_plateau_rounds`: `2` · `max_duplicate_failures`: `2` · `max_wall_minutes`: `45` · `max_cost_usd`: `[null or cap]`
- Gate flags: `require_zero_work_guard=true`, `allow_skipped_tests=false`, `require_exact_sha=true`, `require_mutation_kill=[false/true]`, `require_blind_eval=[false/true]`

### 8.9 Protocol Version `[auto-fill]`
- Template version: `2.0`
- Engine path: `.smt/smt.py`
- Contract file: `.smt/contract.json`
- Last synced date: `[YYYY-MM-DD]`

---

## §9 AGENTS.md TEMPLATE (instantiated in Diagnosis step 6)

```markdown
# {project name} · Agent Development Guide

## Mandatory Verification Protocol
Before changing code or claiming a task done:
1. Read and follow the project-local `VERIFICATION.md` (not the global skill template).
2. Contract and state live in `.smt/`. Never edit `.smt/contract.json` or locked tests without explicit human `--reapprove`.
3. Every change must pass `python3 .smt/smt.py --project . check` (exit 0) before committing or reporting completion.
4. Respect loop brakes (`python3 .smt/smt.py --project . brake`). Escalate cleanly instead of spinning.
5. Output violating any red line in `VERIFICATION.md` §7 is void.

## Project overview / Automation track / Test infra / Backlog / Conventions
[filled by diagnosis]
```

---

## §10 EVOLVE — Eval Every Protocol / Rubric / Prompt Edit

Borrowed directly from Lauren Tan's *"every skill edit ships behind a blinded A/B eval"*:
1. Before modifying `VERIFICATION.md`, a supervisor rubric, or a system prompt, capture outputs from the current version (`baseline.txt`) and the edited version (`candidate.txt`) on the same task set.
2. Run a blinded ABBA evaluation with `--purpose rule_eval`:
   ```bash
   python3 .smt/smt.py blind prepare --baseline-file baseline.txt --candidate-file candidate.txt --repeats 2 --purpose rule_eval
   ```
3. Score with an independent judge model, record rounds, then run `smt.py blind unblind`.
4. **Ship or Drop:**
   - `PASS` (candidate beats baseline without position bias) → adopt the edit.
   - `REGRESS` → drop the edit.
   - `ZERO_LIFT` → delete the rule (ablation keeps instructions short and high-signal).
   - `INCONCLUSIVE_BIAS` → fix rubric clarity or increase `--repeats`.
