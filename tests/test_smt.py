"""Unit and end-to-end tests for scripts/smt.py (stdlib unittest only)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SMT_SCRIPT = REPO_ROOT / "scripts" / "smt.py"
TEMPLATE_CONTRACT = REPO_ROOT / "templates" / "contract.example.json"

sys.path.insert(0, str(REPO_ROOT / "scripts"))
import smt  # noqa: E402


BANNED_EVERYDAY_PATTERNS = [
    r"\bGATE\b",
    r"\bACI\b",
    r"\bSHA\b",
    r"\bregression\b",
    r"\bABBA\b",
    r"\bmutation\b",
    r"\bfault injection\b",
    r"\bsupervisor\b",
    r"\bfail-closed\b",
    r"\bflag\s*=\s*on\b",
    r"\bflag\s*=\s*off\b",
    r"\bDoD\b",
]


def run_smt(project: Path, *args: str, parse_json: bool = False) -> tuple[int, str, dict | None]:
    cmd = [sys.executable, str(SMT_SCRIPT), "--project", str(project)]
    if parse_json:
        cmd.append("--json")
    cmd.extend(args)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    out = proc.stdout + (("\n" + proc.stderr) if proc.stderr else "")
    data = None
    if parse_json:
        data = json.loads(proc.stdout)
    return proc.returncode, out, data


def init_git_repo(project: Path) -> None:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "Test User")
    env.setdefault("GIT_AUTHOR_EMAIL", "test@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "Test User")
    env.setdefault("GIT_COMMITTER_EMAIL", "test@example.com")
    subprocess.run(["git", "init"], cwd=project, check=True, capture_output=True, env=env)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=project, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=project, check=True, capture_output=True)
    subprocess.run(["git", "config", "commit.gpgsign", "false"], cwd=project, check=True, capture_output=True)
    (project / ".gitignore").write_text(".smt/\n", encoding="utf-8")


class SmtCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.project = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _approve_contract(self, **overrides) -> dict:
        contract_path = self.project / ".smt" / "contract.json"
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
        contract["approved_by_human"] = True
        contract["acceptance_criteria"] = [
            {"id": "AC-1", "description": "Adding a grocery item persists after reload."}
        ]
        contract["must_never_happen"] = [
            {"id": "MN-1", "description": "Never lose saved totals or double-charge."}
        ]
        for k, v in overrides.items():
            contract[k] = v
        contract_path.write_text(json.dumps(contract, indent=2), encoding="utf-8")
        return contract

    def test_01_init_modes_presets_and_no_overwrite(self) -> None:
        rc, _, data = run_smt(
            self.project, "init", "--name", "Grocery App", "--mode", "everyday", "--preset", "tracker", parse_json=True
        )
        self.assertEqual(rc, 0)
        self.assertEqual(data["mode"], "everyday")
        self.assertEqual(data["automation_track"], "ui-first")
        self.assertTrue((self.project / ".smt" / "smt.py").is_file())
        contract = json.loads((self.project / ".smt" / "contract.json").read_text(encoding="utf-8"))
        self.assertIn("double_click_idempotency", contract["common_sense_checks"])

        # Refuse overwrite without --force
        rc2, _, _ = run_smt(self.project, "init", "--mode", "engineer", "--preset", "agent")
        self.assertEqual(rc2, 2)

        # Allow overwrite with --force
        rc3, _, data3 = run_smt(
            self.project, "init", "--mode", "engineer", "--preset", "agent", "--force", parse_json=True
        )
        self.assertEqual(rc3, 0)
        self.assertEqual(data3["automation_track"], "aci")
        contract2 = json.loads((self.project / ".smt" / "contract.json").read_text(encoding="utf-8"))
        self.assertIn("independent_blinded_judge", contract2["common_sense_checks"])

    def test_02_lock_validation_rules(self) -> None:
        run_smt(self.project, "init", "--mode", "engineer")
        # Unapproved contract rejected
        rc, out, _ = run_smt(self.project, "lock")
        self.assertEqual(rc, 1)
        self.assertIn("approved_by_human", out)

        # Empty acceptance criteria rejected
        self._approve_contract(acceptance_criteria=[])
        rc, out, _ = run_smt(self.project, "lock")
        self.assertEqual(rc, 1)
        self.assertIn("acceptance_criteria", out)

        # Same judge & generator model rejected
        self._approve_contract(
            supervisor={
                "enabled": True,
                "generator_model": "Model-X",
                "judge_model": " model-x ",
                "dimensions": ["accuracy"],
                "passing_threshold": 8.0,
                "forbidden_context": ["code_implementation"],
            }
        )
        rc, out, _ = run_smt(self.project, "lock")
        self.assertEqual(rc, 1)
        self.assertIn("Self-judging forbidden", out)

        # Distinct judge & generator passes
        self._approve_contract(
            supervisor={
                "enabled": True,
                "generator_model": "Model-X",
                "judge_model": "Model-Y",
                "dimensions": ["accuracy"],
                "passing_threshold": 8.0,
                "forbidden_context": ["code_implementation"],
            }
        )
        rc, _, lock_info = run_smt(self.project, "lock", parse_json=True)
        self.assertEqual(rc, 0)
        self.assertEqual(lock_info["stage"], "start_contract")

        # Re-lock without --reapprove fails closed
        rc2, _, _ = run_smt(self.project, "lock")
        self.assertEqual(rc2, 1)

        # Re-lock with --reapprove succeeds and logs touch #2
        rc3, _, lock_info2 = run_smt(self.project, "lock", "--reapprove", parse_json=True)
        self.assertEqual(rc3, 0)
        self.assertEqual(lock_info2["stage"], "reapprove_contract")
        self.assertEqual(lock_info2["human_touches"], 2)

    def test_03_anti_tamper_contract_and_locked_files(self) -> None:
        test_file = self.project / "tests_acc.py"
        test_file.write_text("assert True\n", encoding="utf-8")
        run_smt(self.project, "init", "--mode", "engineer")
        self._approve_contract(
            gate_policy={
                "require_zero_work_guard": True,
                "allow_skipped_tests": False,
                "require_exact_sha": True,
                "require_baseline_when_flagged": False,
                "require_mutation_kill": False,
                "require_blind_eval": False,
                "locked_files": ["tests_acc.py"],
            }
        )
        self.assertEqual(run_smt(self.project, "lock")[0], 0)
        self.assertEqual(
            run_smt(self.project, "run", "--cmd", "echo SMT_CHECKS_RUN=3 SMT_CHECKS_PASSED=3")[0],
            0,
        )
        self.assertEqual(run_smt(self.project, "check")[0], 0)

        # Tamper locked test file -> FAIL CLOSED
        test_file.write_text("assert True  # weakened\n", encoding="utf-8")
        rc, _, chk = run_smt(self.project, "check", parse_json=True)
        self.assertEqual(rc, 1)
        lock_check = next(c for c in chk["checks"] if c["name"] == "contract_lock_intact")
        self.assertFalse(lock_check["passed"])

        # Restore locked file, then tamper contract -> FAIL CLOSED
        test_file.write_text("assert True\n", encoding="utf-8")
        self.assertEqual(
            run_smt(self.project, "run", "--cmd", "echo SMT_CHECKS_RUN=3 SMT_CHECKS_PASSED=3")[0],
            0,
        )
        self.assertEqual(run_smt(self.project, "check")[0], 0)
        cpath = self.project / ".smt" / "contract.json"
        contract = json.loads(cpath.read_text(encoding="utf-8"))
        contract["acceptance_criteria"][0]["description"] = "Lowered bar"
        cpath.write_text(json.dumps(contract, indent=2), encoding="utf-8")
        rc2, _, chk2 = run_smt(self.project, "check", parse_json=True)
        self.assertEqual(rc2, 1)
        self.assertFalse(
            next(c for c in chk2["checks"] if c["name"] == "contract_lock_intact")["passed"]
        )

    def test_04_parsers_and_secret_redaction(self) -> None:
        cases = [
            ("SMT_CHECKS_RUN=5 SMT_CHECKS_PASSED=4 SMT_CHECKS_FAILED=1 SMT_CHECKS_SKIPPED=0", 5, 4, 1, 0, "smt_marker"),
            ("===== 3 passed, 1 warning in 0.12s =====", 3, 3, 0, 0, "pytest"),
            ("collected 0 items\nno tests ran in 0.01s", 0, 0, 0, 0, "pytest"),
            ("Ran 4 tests in 0.002s\n\nOK (skipped=1)", 4, 3, 0, 1, "unittest"),
            ("Ran 3 tests in 0.002s\n\nFAILED (failures=1, errors=1)", 3, 1, 2, 0, "unittest"),
            ("Tests:       1 failed, 2 passed, 3 total", 3, 2, 1, 0, "jest"),
            (" Tests  1 failed | 2 passed (3)", 3, 2, 1, 0, "vitest"),
            ("  1 failed\n  2 passed (3.4s)\n  1 skipped", 4, 2, 1, 1, "playwright"),
            ("# tests 4\n# pass 3\n# fail 1\n# skipped 0", 4, 3, 1, 0, "node_test"),
            ("--- PASS: TestA (0.00s)\n--- FAIL: TestB (0.00s)\n--- SKIP: TestC (0.00s)", 3, 1, 1, 1, "go_test"),
            ("1..2\nok 1 - works\nok 2 - later # SKIP pending", 2, 1, 0, 1, "tap"),
        ]
        for text, total, passed, failed, skipped, parser in cases:
            got = smt.parse_test_counts(text)
            self.assertEqual(
                (got["total"], got["passed"], got["failed"], got["skipped"], got["parser"]),
                (total, passed, failed, skipped, parser),
                msg=f"Failed parsing: {text!r}",
            )

        # Secret env redaction in run manifest
        run_smt(self.project, "init", "--mode", "engineer")
        rc, _, manifest = run_smt(
            self.project,
            "run",
            "--cmd",
            "echo SMT_CHECKS_RUN=1 SMT_CHECKS_PASSED=1",
            "--env",
            "MY_API_KEY=super-secret-value",
            "--env",
            "APP_ENV=test",
            parse_json=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(manifest["env_overrides"]["MY_API_KEY"], "[REDACTED]")
        self.assertEqual(manifest["env_overrides"]["APP_ENV"], "test")
        raw_manifest = (self.project / ".smt" / "runs" / f"{manifest['run_id']}.json").read_text(encoding="utf-8")
        self.assertNotIn("super-secret-value", raw_manifest)

    def test_05_zero_work_guard_and_skip_block(self) -> None:
        run_smt(self.project, "init", "--mode", "engineer")
        self._approve_contract()
        self.assertEqual(run_smt(self.project, "lock")[0], 0)

        # Zero executed checks -> FAIL
        rc, _, data = run_smt(self.project, "run", "--cmd", "echo hello", parse_json=True)
        self.assertEqual(rc, 1)
        self.assertFalse(data["zero_work_ok"])

        # Skipped test -> FAIL
        rc2, _, data2 = run_smt(
            self.project,
            "run",
            "--cmd",
            "echo 'Ran 2 tests in 0.01s\n\nOK (skipped=1)'",
            parse_json=True,
        )
        self.assertEqual(rc2, 1)
        self.assertFalse(data2["zero_work_ok"])

        # Gate check fails closed
        self.assertEqual(run_smt(self.project, "check")[0], 1)

    def test_06_exact_code_state_binding(self) -> None:
        app = self.project / "app.py"
        app.write_text("VALUE = 1\n", encoding="utf-8")
        run_smt(self.project, "init", "--mode", "engineer")
        self._approve_contract()
        self.assertEqual(run_smt(self.project, "lock")[0], 0)
        self.assertEqual(
            run_smt(self.project, "run", "--cmd", "echo SMT_CHECKS_RUN=2 SMT_CHECKS_PASSED=2")[0],
            0,
        )
        self.assertEqual(run_smt(self.project, "check")[0], 0)

        # Modify source file after passing run -> FAIL CLOSED
        app.write_text("VALUE = 2\n", encoding="utf-8")
        rc, _, chk = run_smt(self.project, "check", parse_json=True)
        self.assertEqual(rc, 1)
        self.assertFalse(next(c for c in chk["checks"] if c["name"] == "exact_code_state")["passed"])

        # Re-run -> PASS
        self.assertEqual(
            run_smt(self.project, "run", "--cmd", "echo SMT_CHECKS_RUN=2 SMT_CHECKS_PASSED=2")[0],
            0,
        )
        self.assertEqual(run_smt(self.project, "check")[0], 0)

    def test_07_flag_baseline_and_candidate_gate(self) -> None:
        run_smt(self.project, "init", "--mode", "engineer")
        self._approve_contract(
            flags={
                "enabled": True,
                "name": "NEW_MODE",
                "baseline_env": {"NEW_MODE": "0"},
                "candidate_env": {"NEW_MODE": "1"},
            }
        )
        self.assertEqual(run_smt(self.project, "lock")[0], 0)
        self.assertEqual(
            run_smt(
                self.project,
                "run",
                "--label",
                "candidate",
                "--cmd",
                "python3 -c \"import os; assert os.environ.get('NEW_MODE')=='1'; print('SMT_CHECKS_RUN=2 SMT_CHECKS_PASSED=2')\"",
            )[0],
            0,
        )
        # Missing baseline -> FAIL CLOSED
        rc, _, chk = run_smt(self.project, "check", parse_json=True)
        self.assertEqual(rc, 1)
        self.assertFalse(next(c for c in chk["checks"] if c["name"] == "baseline_passed")["passed"])

        # Record passing baseline -> PASS
        self.assertEqual(
            run_smt(
                self.project,
                "run",
                "--label",
                "baseline",
                "--cmd",
                "python3 -c \"import os; assert os.environ.get('NEW_MODE')=='0'; print('SMT_CHECKS_RUN=2 SMT_CHECKS_PASSED=2')\"",
            )[0],
            0,
        )
        self.assertEqual(run_smt(self.project, "check")[0], 0)

    def test_08_mutate_env_and_inplace_restore(self) -> None:
        calc = self.project / "calc.py"
        original_content = "def add(a, b):\n    return a + b\n"
        calc.write_text(original_content, encoding="utf-8")
        check_cmd = (
            "python3 -c \"import calc; assert calc.add(2, 3) == 5; "
            "import os; assert os.environ.get('PLANT_BUG') != '1'; "
            "print('SMT_CHECKS_RUN=1 SMT_CHECKS_PASSED=1')\""
        )
        run_smt(self.project, "init", "--mode", "engineer", "--check-cmd", check_cmd)
        self._approve_contract(
            gate_policy={
                "require_zero_work_guard": True,
                "allow_skipped_tests": False,
                "require_exact_sha": True,
                "require_baseline_when_flagged": False,
                "require_mutation_kill": True,
                "require_blind_eval": False,
                "locked_files": [],
            }
        )
        self.assertEqual(run_smt(self.project, "lock")[0], 0)
        self.assertEqual(run_smt(self.project, "run")[0], 0)

        # Env fault injection kills mutant
        rc, _, m1 = run_smt(self.project, "mutate", "--env", "PLANT_BUG=1", parse_json=True)
        self.assertEqual(rc, 0)
        self.assertTrue(m1["mutation_killed"])

        # In-place mutation kills mutant AND restores exact original bytes
        rc2, _, m2 = run_smt(
            self.project,
            "mutate",
            "--target",
            "calc.py",
            "--find",
            "return a + b",
            "--replace",
            "return a - b",
            parse_json=True,
        )
        self.assertEqual(rc2, 0)
        self.assertTrue(m2["mutation_killed"])
        self.assertTrue(m2["restored"])
        self.assertEqual(calc.read_text(encoding="utf-8"), original_content)

        # Weak check lets mutant survive -> FAIL CLOSED + still restores file!
        rc3, _, m3 = run_smt(
            self.project,
            "mutate",
            "--target",
            "calc.py",
            "--find",
            "return a + b",
            "--replace",
            "return a - b",
            "--cmd",
            "echo SMT_CHECKS_RUN=1 SMT_CHECKS_PASSED=1",
            parse_json=True,
        )
        self.assertEqual(rc3, 1)
        self.assertFalse(m3["mutation_killed"])
        self.assertTrue(m3["restored"])
        self.assertEqual(calc.read_text(encoding="utf-8"), original_content)

    def test_09_blind_abba_verdicts_and_anti_leak(self) -> None:
        run_smt(self.project, "init", "--mode", "engineer")
        self._approve_contract(
            supervisor={
                "enabled": True,
                "generator_model": "gen-alpha",
                "judge_model": "judge-beta",
                "dimensions": ["accuracy"],
                "passing_threshold": 7.0,
                "forbidden_context": ["code_implementation"],
            }
        )
        self.assertEqual(run_smt(self.project, "lock")[0], 0)

        base_file = self.project / "baseline_output.txt"
        cand_file = self.project / "candidate_output.txt"
        base_file.write_text("Output from baseline (flag=off) baseline_output.txt\n", encoding="utf-8")
        cand_file.write_text("Output from candidate (flag=on) candidate_output.txt\n", encoding="utf-8")

        rc, _, prep = run_smt(
            self.project,
            "blind",
            "prepare",
            "--baseline-file",
            str(base_file),
            "--candidate-file",
            str(cand_file),
            "--session",
            "sess-pass",
            "--purpose",
            "rule_eval",
            parse_json=True,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(prep["rounds"], 2)

        r1 = (self.project / prep["prompt_files"][0]).read_text(encoding="utf-8")
        r2 = (self.project / prep["prompt_files"][1]).read_text(encoding="utf-8")
        for text in (r1, r2):
            self.assertNotIn("flag=on", text)
            self.assertNotIn("flag=off", text)
            self.assertNotIn("baseline_output", text)
            self.assertNotIn("candidate_output", text)
            self.assertNotIn("slot_map", text)
        # Verify ABBA swap between round 1 and round 2
        self.assertIn("First Presented Output (Label: `A`)", r1)
        self.assertIn("First Presented Output (Label: `B`)", r2)

        secret = json.loads((self.project / ".smt" / "blind" / "sess-pass" / ".secret_map.json").read_text(encoding="utf-8"))
        cand_label = "A" if secret["slot_map"]["A"] == "candidate" else "B"
        base_label = "B" if cand_label == "A" else "A"

        # Same-model judge rejected
        rc_self, _, _ = run_smt(
            self.project,
            "blind",
            "record",
            "--session",
            "sess-pass",
            "--round",
            "1",
            "--score-a",
            "9",
            "--score-b",
            "7",
            "--winner",
            cand_label,
            "--judge-model",
            "gen-alpha",
        )
        self.assertEqual(rc_self, 1)

        # PASS verdict when candidate consistently wins
        s_cand_a = "9" if cand_label == "A" else "6"
        s_cand_b = "9" if cand_label == "B" else "6"
        for rnd in (1, 2):
            self.assertEqual(
                run_smt(
                    self.project,
                    "blind",
                    "record",
                    "--session",
                    "sess-pass",
                    "--round",
                    str(rnd),
                    "--score-a",
                    s_cand_a,
                    "--score-b",
                    s_cand_b,
                    "--winner",
                    cand_label,
                    "--judge-model",
                    "judge-beta",
                )[0],
                0,
            )
        rc_u, _, unb = run_smt(self.project, "blind", "unblind", "--session", "sess-pass", parse_json=True)
        self.assertEqual(rc_u, 0)
        self.assertEqual(unb["verdict"], "PASS")
        self.assertGreater(unb["delta"], 0)
        self.assertFalse(unb["position_bias_detected"])

        # ZERO_LIFT verdict on rule_eval tie
        run_smt(
            self.project,
            "blind",
            "prepare",
            "--baseline-file",
            str(base_file),
            "--candidate-file",
            str(cand_file),
            "--session",
            "sess-zero",
            "--purpose",
            "rule_eval",
        )
        for rnd in (1, 2):
            run_smt(
                self.project, "blind", "record", "--session", "sess-zero", "--round", str(rnd),
                "--score-a", "8", "--score-b", "8", "--winner", "TIE", "--judge-model", "judge-beta"
            )
        rc_z, _, unb_z = run_smt(self.project, "blind", "unblind", "--session", "sess-zero", parse_json=True)
        self.assertEqual(rc_z, 1)
        self.assertEqual(unb_z["verdict"], "ZERO_LIFT")

        # REGRESS verdict when baseline wins (read sess-reg's own randomized slot_map)
        run_smt(
            self.project,
            "blind",
            "prepare",
            "--baseline-file",
            str(base_file),
            "--candidate-file",
            str(cand_file),
            "--session",
            "sess-reg",
        )
        reg_secret = json.loads((self.project / ".smt" / "blind" / "sess-reg" / ".secret_map.json").read_text(encoding="utf-8"))
        reg_base_label = "A" if reg_secret["slot_map"]["A"] == "baseline" else "B"
        s_base_a = "9" if reg_base_label == "A" else "6"
        s_base_b = "9" if reg_base_label == "B" else "6"
        for rnd in (1, 2):
            run_smt(
                self.project, "blind", "record", "--session", "sess-reg", "--round", str(rnd),
                "--score-a", s_base_a, "--score-b", s_base_b, "--winner", reg_base_label, "--judge-model", "judge-beta"
            )
        rc_r, _, unb_r = run_smt(self.project, "blind", "unblind", "--session", "sess-reg", parse_json=True)
        self.assertEqual(rc_r, 1)
        self.assertEqual(unb_r["verdict"], "REGRESS")

        # INCONCLUSIVE_BIAS when judge always picks first presented item (A in R1, B in R2)
        run_smt(
            self.project,
            "blind",
            "prepare",
            "--baseline-file",
            str(base_file),
            "--candidate-file",
            str(cand_file),
            "--session",
            "sess-bias",
        )
        run_smt(
            self.project, "blind", "record", "--session", "sess-bias", "--round", "1",
            "--score-a", "8", "--score-b", "8", "--winner", "A", "--judge-model", "judge-beta"
        )
        run_smt(
            self.project, "blind", "record", "--session", "sess-bias", "--round", "2",
            "--score-a", "8", "--score-b", "8", "--winner", "B", "--judge-model", "judge-beta"
        )
        rc_b, _, unb_b = run_smt(self.project, "blind", "unblind", "--session", "sess-bias", parse_json=True)
        self.assertEqual(rc_b, 1)
        self.assertTrue(unb_b["position_bias_detected"])
        self.assertEqual(unb_b["verdict"], "INCONCLUSIVE_BIAS")

    def test_10_brakes_continue_plateau_duplicate_and_max_rounds(self) -> None:
        run_smt(self.project, "init", "--mode", "engineer")
        self._approve_contract(
            budget={
                "max_human_touches": 2,
                "max_rounds": 3,
                "max_plateau_rounds": 2,
                "max_duplicate_failures": 2,
                "max_wall_minutes": 45,
                "max_cost_usd": None,
            }
        )
        self.assertEqual(run_smt(self.project, "lock")[0], 0)

        # Round 1: 4 failed -> CONTINUE
        run_smt(self.project, "run", "--cmd", "python3 -c \"print('SMT_CHECKS_RUN=5 SMT_CHECKS_FAILED=4'); raise SystemExit(1)\"")
        self.assertEqual(run_smt(self.project, "brake")[0], 0)

        # Round 2: 2 failed (improving, different sig) -> CONTINUE
        run_smt(self.project, "run", "--cmd", "python3 -c \"print('ERROR B\\nSMT_CHECKS_RUN=5 SMT_CHECKS_FAILED=2'); raise SystemExit(1)\"")
        self.assertEqual(run_smt(self.project, "brake")[0], 0)

        # Round 3: 2 failed again with same sig -> STOP_ESCALATE (max_rounds + plateau + duplicate)
        run_smt(self.project, "run", "--cmd", "python3 -c \"print('ERROR B\\nSMT_CHECKS_RUN=5 SMT_CHECKS_FAILED=2'); raise SystemExit(1)\"")
        rc, out, bdata = run_smt(self.project, "brake", parse_json=True)
        self.assertEqual(rc, 1)
        self.assertEqual(bdata["status"], "STOP_ESCALATE")
        names = {t["brake"] for t in bdata["triggered"]}
        self.assertIn("max_rounds", names)
        self.assertIn("max_plateau_rounds", names)
        self.assertIn("max_duplicate_failures", names)
        self.assertIn("escalation_template", bdata)

    def test_11_touch_park_and_learn(self) -> None:
        run_smt(self.project, "init", "--mode", "everyday", "--preset", "tracker")
        self._approve_contract()
        self.assertEqual(run_smt(self.project, "lock", "--minutes", "2.5")[0], 0)
        rc_t, _, tdata = run_smt(self.project, "touch", "--stage", "final_review", "--minutes", "1.0", parse_json=True)
        self.assertEqual(rc_t, 0)
        self.assertEqual(tdata["human_touches"], 2)
        self.assertFalse(tdata["over_budget"])

        # Third touch warns over_budget
        rc_t3, out_t3, _ = run_smt(self.project, "touch", "--stage", "escalation", "--minutes", "0.5")
        self.assertEqual(rc_t3, 0)
        self.assertIn("WARNING", out_t3)

        self.assertEqual(run_smt(self.project, "park", "--note", "Button icon alignment is slightly off", "--severity", "low")[0], 0)
        rc_l, _, ldata = run_smt(
            self.project,
            "learn",
            "--criterion",
            "Decimal cents must never show 35.799999",
            "--kind",
            "must_never",
            "--escaped-defect",
            parse_json=True,
        )
        self.assertEqual(rc_l, 0)
        self.assertTrue(ldata["escaped_defect"])
        state = json.loads((self.project / ".smt" / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(len(state["parking_lot"]), 1)
        self.assertEqual(len(state["escaped_defects"]), 1)

    def test_12_reports_everyday_zero_jargon_and_engineer(self) -> None:
        run_smt(self.project, "init", "--name", "买菜记账", "--mode", "everyday", "--preset", "tracker")
        self._approve_contract()
        self.assertEqual(run_smt(self.project, "lock", "--minutes", "3.0")[0], 0)
        self.assertEqual(
            run_smt(
                self.project,
                "run",
                "--cmd",
                "echo SMT_CHECKS_RUN=4 SMT_CHECKS_PASSED=4",
                "--tokens",
                "1200",
                "--cost",
                "0.05",
            )[0],
            0,
        )
        run_smt(self.project, "park", "--note", "Empty hint text could be warmer")

        # Everyday ZH report
        zh_path = self.project / ".smt" / "report_zh.md"
        self.assertEqual(run_smt(self.project, "report", "--mode", "everyday", "--lang", "zh", "--out", str(zh_path))[0], 0)
        zh_text = zh_path.read_text(encoding="utf-8")
        for pat in BANNED_EVERYDAY_PATTERNS:
            self.assertIsNone(re.search(pat, zh_text, flags=re.IGNORECASE), msg=f"Banned jargon {pat} in ZH report:\n{zh_text}")
        self.assertIn("一句话结论", zh_text)
        self.assertIn("这次没测到", zh_text)
        self.assertIn("漏掉的问题", zh_text)

        # Everyday EN report
        en_path = self.project / ".smt" / "report_en.md"
        self.assertEqual(run_smt(self.project, "report", "--mode", "everyday", "--lang", "en", "--out", str(en_path))[0], 0)
        en_text = en_path.read_text(encoding="utf-8")
        for pat in BANNED_EVERYDAY_PATTERNS:
            self.assertIsNone(re.search(pat, en_text, flags=re.IGNORECASE), msg=f"Banned jargon {pat} in EN report:\n{en_text}")
        self.assertIn("Bottom line:", en_text)
        self.assertIn("What wasn't tested", en_text)
        self.assertIn("should have caught, but missed", en_text)

        # Engineer report
        eng_path = self.project / ".smt" / "report_eng.md"
        self.assertEqual(run_smt(self.project, "report", "--mode", "engineer", "--out", str(eng_path))[0], 0)
        eng_text = eng_path.read_text(encoding="utf-8")
        self.assertIn("Exact Git SHA", eng_text)
        self.assertIn("Contract Lock Hash", eng_text)
        self.assertIn("Round-by-Round Convergence Trajectory", eng_text)
        self.assertIn("tokens_used", eng_text)
        self.assertIn("cost_usd", eng_text)

    def test_13_install_hook_blocks_unverified_commit_then_allows(self) -> None:
        init_git_repo(self.project)
        app = self.project / "app.py"
        app.write_text("print('hi')\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.project, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=self.project, check=True, capture_output=True)

        run_smt(self.project, "init", "--mode", "engineer", "--check-cmd", "echo SMT_CHECKS_RUN=1 SMT_CHECKS_PASSED=1")
        self._approve_contract()
        self.assertEqual(run_smt(self.project, "lock")[0], 0)
        self.assertEqual(run_smt(self.project, "install-hook")[0], 0)

        # Change file without running check -> git commit blocked
        app.write_text("print('changed')\n", encoding="utf-8")
        subprocess.run(["git", "add", "app.py"], cwd=self.project, check=True, capture_output=True)
        blocked = subprocess.run(["git", "commit", "-m", "unverified"], cwd=self.project, capture_output=True, text=True)
        self.assertNotEqual(blocked.returncode, 0)

        # Run checks cleanly -> git commit succeeds
        self.assertEqual(run_smt(self.project, "run")[0], 0)
        allowed = subprocess.run(["git", "commit", "-m", "verified"], cwd=self.project, capture_output=True, text=True)
        self.assertEqual(allowed.returncode, 0, msg=allowed.stdout + allowed.stderr)

    def test_14_template_contract_example_locks_cleanly(self) -> None:
        run_smt(self.project, "init", "--mode", "engineer")
        shutil.copy2(TEMPLATE_CONTRACT, self.project / ".smt" / "contract.json")
        rc, out, data = run_smt(self.project, "lock", parse_json=True)
        self.assertEqual(rc, 0, msg=out)
        self.assertTrue(data["ok"])


if __name__ == "__main__":
    unittest.main()
