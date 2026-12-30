# ENGINEER PATTERNS — Wiring, Shift Left, CI & Parallel Scale

Companion playbook to `references/VERIFICATION.md` (v2.0). Read on demand when wiring existing eval tools, fault injection, blinded ABBA reviews, hooks/CI, or parallel-agent queues.

---

## 1. Wiring Existing Eval & Test Runners into `smt.py run`

`smt.py` parses native summaries out of the box (no wrapper plugin needed):

| Stack / Tool | Recommended `commands.check` | Native parser |
|---|---|---|
| Python `pytest` / `DeepEval` | `pytest -q tests/regression` | `pytest` |
| Python `unittest` | `python3 -m unittest discover -s tests -v` | `unittest` |
| JS/TS `jest` | `npx jest --runInBand` | `jest` |
| JS/TS `vitest` | `npx vitest run` | `vitest` |
| Browser `playwright` | `npx playwright test` | `playwright` |
| Node built-in runner | `node --test` | `node_test` |
| Go | `go test -v ./...` | `go_test` |
| LangSmith / custom script | Emit explicit markers on stdout: `SMT_CHECKS_RUN=12 SMT_CHECKS_PASSED=12 SMT_CHECKS_FAILED=0 SMT_CHECKS_SKIPPED=0` | `smt_marker` |

Pass cost/token telemetry whenever your harness reports it:

```bash
python3 .smt/smt.py run --label candidate --tokens 48200 --cost 0.19 --model claude-sonnet --seed 42
```

Sensitive env vars matching `KEY|TOKEN|SECRET|PASS|AUTH|CRED` are automatically redacted (`[REDACTED]`) in `.smt/runs/*.json`.

---

## 2. Shift Left — Verify the Verifier (`smt.py mutate`)

Weak tests pass even when the code is wrong. Prove the checker actually catches bugs:

### Mode A: Safe in-place temporary mutation (bytes restored in `finally:`)
```bash
python3 .smt/smt.py mutate \
  --target src/pricing.py \
  --find "total = subtotal - discount" \
  --replace "total = subtotal + discount" \
  --description "Flip discount sign — pricing tests must fail"
```
- Clears stale `.pyc` bytecode cache for mutated `.py` files before running AND after restoring.
- Exit `0` = `KILLED` (your tests caught it). Exit `1` = `SURVIVED` (tighten your assertions).

### Mode B: Fault-injection flag (no file edits)
```bash
python3 .smt/smt.py mutate --env SMT_FAULT_INJECTION=drop_last_row --cmd "pytest -q tests/regression"
```
Enable `"require_mutation_kill": true` in `.smt/contract.json` `gate_policy` to enforce this in `smt.py check`.

---

## 3. Blinded ABBA Review (`smt.py blind`)

Eliminates self-review bias and judge order bias (first-position / recency bias):

```bash
# 1. Generate anonymized A/B rounds (repeats=1 -> A-B, B-A; repeats=2 -> A-B, B-A, A-B, B-A)
python3 .smt/smt.py blind prepare \
  --baseline-file out/old_trace.txt \
  --candidate-file out/new_trace.txt \
  --purpose feature_ab \
  --repeats 2

# 2. Send each .smt/blind/<session>/round_<k>.md to a DIFFERENT model with clean context.
#    Do NOT pass diffs, commit messages, PR descriptions, or dev chat history.

# 3. Record each score (rejected if judge_model == supervisor.generator_model)
python3 .smt/smt.py blind record \
  --session <session> --round 1 --score-a 9.0 --score-b 7.0 --winner A --judge-model gpt-5

# 4. Unblind & check position bias
python3 .smt/smt.py blind unblind --session <session>
```

Verdicts:
- `PASS` — candidate ≥ baseline (and ≥ `passing_threshold` if enabled), no position bias.
- `REGRESS` — candidate scored lower than baseline or below threshold.
- `ZERO_LIFT` (`--purpose rule_eval` only) — candidate tied baseline; delete the rule via ablation.
- `INCONCLUSIVE_BIAS` — missing rounds or judge always favored the first (or second) presented slot.

---

## 4. Fail-Closed Git Hook & GitHub Actions CI

### Local pre-commit hook (one command)
```bash
python3 .smt/smt.py --project . install-hook
```
Refuses to overwrite an existing non-SMT hook unless you pass `--force` or `--append`. Reference script: `templates/pre-commit.sh`.

### GitHub Actions snippet
```yaml
name: smt-gate
on: [pull_request, push]
jobs:
  verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Run regression suite via smt
        run: python3 .smt/smt.py --project . run --label check
      - name: Fail-closed gate check
        run: python3 .smt/smt.py --project . check
```
*(Commit `.smt/smt.py`, `.smt/contract.json`, and `.smt/contract.lock.json` if running the gate in CI; keep `.smt/runs/` and `.smt/blind/` ignored or uploaded as CI artifacts.)*

---

## 5. Scaling to Multiple Parallel Agents

When graduating from one coding agent to parallel builders (inspired by @poteto's Grok Build setup):

1. **Sole-writer merge queue:** never let multiple agents push directly to `main`. Route small batches (≤ 3 commits) through one serialized writer.
2. **Blinded split:** builder models never review their own patches; reviewers see repros and contracts, max 1–2 rounds, blocking only on live reproducible failures.
3. **Exact-SHA gate + `O(log N)` bisect:** run `smt.py check` on the exact commit SHA; if a batch fails, bisect to bounce only the faulty commit and land clean ones.
4. **Deterministic simulation:** pass `--seed` into concurrency/timing tests so flaky failures replay byte-for-byte.
5. **Budget awareness:** unlike unlimited-compute setups, track `tokens_used` and `cost_usd` in every round so scaling stays visible and bounded.

---

## 6. North-Star Metrics Scorecard

Track outcomes that actually reflect human freedom and quality — not raw commit counts:

| Metric | Source | Target / Direction |
|---|---|---|
| `human_touches / feature` | `state.json["human_touches"]` | **≤ 2** (Start Contract + Final Review) |
| `human_minutes / feature` | sum of touch `minutes` | Minimize (e.g., ~4 min) |
| `first_pass_convergence` | rounds where `round == 1 && passed` | Maximize |
| `cost_per_convergence` | sum of `tokens_used` / `cost_usd` | Track honestly & minimize |
| `judge_false_accept_rate` | spot-checked human labels vs blind verdicts | → 0% |
| `escaped_defects` | `state.json["escaped_defects"]` | → 0 (each one feeds `smt.py learn`) |
