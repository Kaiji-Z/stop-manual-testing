---
name: stop-manual-testing
description: Minimize human involvement in testing what AI builds (≤ 2 human touches per change — once at the start to approve a checklist/contract, once at the end to review a one-page receipt/report). Serves both everyday vibe-coders (zero jargon, draft-first acceptance card, UI-first checks, one-page receipt) and engineers/AI-agent builders (fail-closed mechanical engine scripts/smt.py, anti-tamper contract lock, zero-work guard, exact-code-state binding, mutation/fault injection, blinded ABBA review, loop brakes, git pre-commit hook). Trigger phrases include "stop manual testing", "帮我验收", "替我先用一遍", "先验货", "start diagnosis", "开始诊断", "验证体系诊断", "diagnose only", "read VERIFICATION.md". After loading, ANNOUNCE capabilities and WAIT for explicit consent — do NOT auto-run.
---

# stop-manual-testing (v2)

**North Star:** Keep the human out of the middle of testing. Target **≤ 2 human touches per change**:
1. **Touch #1 (Start, ~3 min):** approve a Start Contract / Acceptance Card — scope, must-never-happen rules, budget, and permissions.
2. **Touch #2 (End, ~1 min):** review an evidence-bound One-Page Receipt / Convergence Report and choose **Accept** or **Send Back**.

Between those two touches, the agent runs, checks, fixes, and stops on hard brakes silently.

**Core division:** *Skills hold only durable judgment. Mechanical rules live in `scripts/smt.py`.*

## CRITICAL: Do not auto-run on load

Loading this skill ≠ authorization to run or write files. When loaded:
1. Give a brief capability summary (<140 words) in the user's language (plain language by default if the user sounds non-technical; engineering framing if technical).
2. State clearly that **zero files are modified, no dependencies are installed, and no commands mutate the project before consent**.
3. Ask the user to pick how to start (or just confirm):
   - Everyday / vibe-coding check: **"替我先用一遍"** / **"帮我验收"** / **"check my app for me"**
   - Engineering / AI-agent setup: **"开始诊断"** / **"start diagnosis"** (or **"diagnose only"** for read-only audit + local `VERIFICATION.md` + `AGENTS.md`)
4. **STOP and wait.** Do not read reference playbooks or modify files until triggered.

## Step 2 — Mode Detection & Progressive Disclosure

After the user triggers the skill, pick ONE front door (ask in one line only if genuinely ambiguous):

- **Everyday / Vibe-Coding Mode** (non-programmer, personal app, Lovable/Bolt/v0/Cursor web app, wants plain language):
  - Read `references/EVERYDAY_MODE.md` in full and follow it.
  - Run `scripts/smt.py` quietly behind the scenes (`--mode everyday`). Never show raw jargon (`GATE`, `ACI`, `SHA`, `regression`, `ABBA`, `mutation`, `supervisor`, `fail-closed`, `flag=on/off`, `DoD`).
- **Engineer / Agent-Dev Mode** (AI agent pipeline, backend/CLI/API, CI/git hooks, eval harness):
  - Read `references/VERIFICATION.md` in full and follow it.
  - Load `references/ENGINEER_PATTERNS.md` when wiring eval tools (DeepEval/LangSmith/pytest/Vitest/Playwright), fault injection, blinded ABBA, CI/hooks, or parallel-agent merge queues.

## The 7 Durable Red Lines

Violating any red line voids the output:

1. **No self-judging:** the model/context that builds the change never grades its own fuzzy output (`judge_model != generator_model`, clean context with zero code/PR/chat leaks).
2. **No evidence, no "done":** only `scripts/smt.py check` exiting `0` (or explicit fallback evidence if CLI unavailable) proves completion — never "looks good."
3. **Never touch the contract silently:** acceptance criteria, rubrics, and locked tests are hashed by `smt.py lock`; changes require explicit human `--reapprove`.
4. **Verify before trusting:** zero-work runs, skipped tests, and surviving planted bugs fail closed.
5. **Respect loop brakes:** stop and escalate cleanly with Problem / Options / Recommendation / Default when `smt.py brake` fires (max rounds, plateau, duplicate failure, wall time, or cost budget), missing credentials, irreversible actions, or spec conflicts.
6. **Never install dependencies or invent test frameworks unasked:** reuse existing project tools; ask in one batch before installing anything.
7. **Keep template and instance separate:** project-specific state lives in the project's `.smt/`, `VERIFICATION.md`, and `AGENTS.md` — never write project data back into this skill directory.

## What this skill is NOT

- Not a replacement for pytest, Playwright, DeepEval, or LangSmith — it orchestrates them behind `scripts/smt.py`.
- Not a guarantee of bug-free software: reports state honest boundaries and what was *not* tested.
- Not a substitute for legal, financial, medical, or security sign-off on high-stakes apps.
- Without `scripts/smt.py` (e.g., copy-paste prompt mode in `QUICKSTART_PROMPT.md`), compliance relies on prompt discipline rather than OS-level enforcement.

## Language

Follow the user's language in every announcement, question, acceptance card, and receipt. Keep `references/VERIFICATION.md` and `references/ENGINEER_PATTERNS.md` in English for instruction reliability; `references/EVERYDAY_MODE.md` provides bilingual templates.
