#!/usr/bin/env python3
"""stop-manual-testing (smt) v2 — zero-dependency mechanical verification engine.

Moves mechanical rules (contract lock, zero-work guard, exact-code-state binding,
fault-injection mutation kill, blinded ABBA scoring, loop brakes, fail-closed
gate checks, and evidence-bound reporting) out of prose and into Python code.

Standard library only (Python 3.10+).
Exit codes:
  0 = pass / success
  1 = fail-closed / gate failure / brake triggered
  2 = usage / configuration error
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "2.0"
SMT_DIRNAME = ".smt"
HOOK_START = "# >>> stop-manual-testing fail-closed gate >>>"
HOOK_END = "# <<< stop-manual-testing fail-closed gate <<<"

PRESET_COMMON_SENSE: dict[str, list[str]] = {
    "tracker": [
        "persistence_after_refresh",
        "math_accuracy",
        "double_click_idempotency",
        "destructive_action_confirm",
        "mobile_layout",
        "empty_state_guidance",
        "no_exposed_secrets",
    ],
    "landing": [
        "mobile_layout",
        "no_broken_links_or_images",
        "fast_initial_load",
        "form_submission_works",
        "share_link_works",
        "no_exposed_secrets",
    ],
    "game": [
        "clean_start_and_restart",
        "score_and_win_lose_accuracy",
        "rapid_input_stability",
        "mobile_and_desktop_controls",
    ],
    "agent": [
        "core_task_accuracy",
        "empty_and_weird_input_handling",
        "no_prompt_or_key_leak",
        "deterministic_tool_assertions",
        "independent_blinded_judge",
    ],
    "community": [
        "persistence_after_refresh",
        "user_privacy_isolation",
        "invalid_and_oversized_input_handling",
        "destructive_action_confirm",
        "no_exposed_secrets",
    ],
    "custom": [
        "persistence_after_refresh",
        "empty_and_weird_input_handling",
        "no_exposed_secrets",
    ],
}

COMMON_SENSE_LABELS: dict[str, dict[str, str]] = {
    "persistence_after_refresh": {
        "zh": "刷新或关掉重开后，内容还在",
        "en": "Saved data stays intact after refresh or reopen",
    },
    "math_accuracy": {
        "zh": "金额与统计数字计算准确",
        "en": "Totals and math calculations are accurate",
    },
    "double_click_idempotency": {
        "zh": "连点两次保存不会重复记账或提交",
        "en": "Double-clicking save does not create duplicates",
    },
    "destructive_action_confirm": {
        "zh": "删除或清空前有二次确认",
        "en": "Deleting or clearing asks for confirmation first",
    },
    "mobile_layout": {
        "zh": "手机窄屏排版正常、按钮好点",
        "en": "Looks clean and tappable on mobile screens",
    },
    "empty_state_guidance": {
        "zh": "刚打开是空白时，会引导第一步怎么用",
        "en": "Empty state clearly guides the first action",
    },
    "no_exposed_secrets": {
        "zh": "前端或公开页面没有泄露密码和密钥",
        "en": "No passwords or private keys exposed in public code",
    },
    "no_broken_links_or_images": {
        "zh": "链接和图片都能正常打开",
        "en": "Links and images load properly",
    },
    "fast_initial_load": {
        "zh": "首次打开速度正常，不会一直白屏",
        "en": "Initial page loads smoothly without getting stuck",
    },
    "form_submission_works": {
        "zh": "表单填写、提交与提示反馈正常",
        "en": "Form submission works and gives clear feedback",
    },
    "share_link_works": {
        "zh": "分享链接给别人也能正常打开",
        "en": "Shared links open properly for others",
    },
    "clean_start_and_restart": {
        "zh": "开始、结束、重开一局状态干净",
        "en": "Start, finish, and restart reset cleanly",
    },
    "score_and_win_lose_accuracy": {
        "zh": "得分与胜负判定准确",
        "en": "Score and win/lose conditions behave accurately",
    },
    "rapid_input_stability": {
        "zh": "连续快速点击或按键不会卡死",
        "en": "Rapid taps or key presses stay stable",
    },
    "mobile_and_desktop_controls": {
        "zh": "手机和电脑操作方式都顺手",
        "en": "Controls work on both mobile and desktop",
    },
    "core_task_accuracy": {
        "zh": "核心任务结果符合预期",
        "en": "Core workflow produces expected results",
    },
    "empty_and_weird_input_handling": {
        "zh": "空输入、超长输入或乱填不会直接崩溃",
        "en": "Empty, huge, or odd inputs are handled gracefully",
    },
    "no_prompt_or_key_leak": {
        "zh": "不会把内部设定或密钥吐给用户",
        "en": "Does not leak internal instructions or private keys",
    },
    "deterministic_tool_assertions": {
        "zh": "关键步骤有明确的对错检查",
        "en": "Key steps have exact pass/fail checks",
    },
    "independent_blinded_judge": {
        "zh": "由不知道内情的独立帮手复查",
        "en": "Reviewed by an independent helper with fresh eyes",
    },
    "user_privacy_isolation": {
        "zh": "不同用户的私密内容互不可见",
        "en": "Users cannot see each other's private data",
    },
    "invalid_and_oversized_input_handling": {
        "zh": "异常或过长内容会被妥善拦截",
        "en": "Invalid or oversized inputs are safely handled",
    },
}

SKIP_DIRS = {
    ".git",
    ".smt",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    ".next",
}
SKIP_FILES = {".DS_Store"}
SKIP_GLOBS = ("*.pyc", "*.pyo", "*.log")
SECRET_ENV_RE = re.compile(r"(KEY|TOKEN|SECRET|PASS|AUTH|CRED)", re.IGNORECASE)
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def utc_iso() -> str:
    return utc_now().replace(microsecond=0).isoformat().replace("+00:00", "Z")


def make_run_id(prefix: str = "") -> str:
    stamp = utc_now().strftime("%Y%m%dT%H%M%S%fZ")
    token = secrets.token_hex(2)
    return f"{prefix}{stamp}-{token}"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def smt_paths(project: Path) -> dict[str, Path]:
    base = project / SMT_DIRNAME
    return {
        "base": base,
        "contract": base / "contract.json",
        "lock": base / "contract.lock.json",
        "state": base / "state.json",
        "runs": base / "runs",
        "blind": base / "blind",
        "report": base / "report.md",
        "runner": base / "smt.py",
    }


def emit(args: argparse.Namespace, payload: dict[str, Any], human_text: str) -> None:
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(human_text)


def load_contract(project: Path) -> tuple[dict[str, Any] | None, str | None]:
    path = smt_paths(project)["contract"]
    if not path.is_file():
        return None, f"Missing contract file: {path}"
    try:
        data = read_json(path)
    except Exception as exc:
        return None, f"Invalid JSON in {path}: {exc}"
    if not isinstance(data, dict):
        return None, f"Contract must be a JSON object: {path}"
    return data, None


def load_state(project: Path) -> dict[str, Any]:
    path = smt_paths(project)["state"]
    if path.is_file():
        try:
            data = read_json(path)
            if isinstance(data, dict):
                data.setdefault("schema_version", SCHEMA_VERSION)
                data.setdefault("started_at", utc_iso())
                data.setdefault("rounds", [])
                data.setdefault("human_touches", [])
                data.setdefault("parking_lot", [])
                data.setdefault("learned_criteria", [])
                data.setdefault("escaped_defects", [])
                return data
        except Exception:
            pass
    return {
        "schema_version": SCHEMA_VERSION,
        "started_at": utc_iso(),
        "rounds": [],
        "human_touches": [],
        "parking_lot": [],
        "learned_criteria": [],
        "escaped_defects": [],
    }


def save_state(project: Path, state: dict[str, Any]) -> None:
    write_json(smt_paths(project)["state"], state)


def get_git_head(project: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=project,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode == 0:
            head = proc.stdout.strip()
            if head:
                return head
    except Exception:
        pass
    return "no-git"


def should_skip_file(filename: str) -> bool:
    if filename in SKIP_FILES:
        return True
    return any(fnmatch.fnmatch(filename, pat) for pat in SKIP_GLOBS)


def compute_workspace_fingerprint(project: Path) -> str:
    entries: list[str] = []
    root = project.resolve()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        cur = Path(dirpath)
        for name in sorted(filenames):
            if should_skip_file(name):
                continue
            fpath = cur / name
            if fpath.is_symlink() or not fpath.is_file():
                continue
            rel = fpath.relative_to(root).as_posix()
            entries.append(rel)

    h = hashlib.sha256()
    for rel in sorted(entries):
        fpath = root / rel
        file_hash = sha256_file(fpath)
        h.update(f"{rel}\0{file_hash}\n".encode("utf-8"))
    return h.hexdigest()


def parse_env_pairs(raw_pairs: list[str] | None) -> tuple[dict[str, str], str | None]:
    result: dict[str, str] = {}
    for item in raw_pairs or []:
        if "=" not in item:
            return {}, f"Invalid --env value '{item}': expected KEY=VAL"
        k, v = item.split("=", 1)
        k = k.strip()
        if not k:
            return {}, f"Invalid --env value '{item}': empty key"
        result[k] = v
    return result, None


def redact_env(env_map: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in env_map.items():
        if SECRET_ENV_RE.search(k):
            out[k] = "[REDACTED]"
        else:
            out[k] = v
    return out


def parse_test_counts(output: str) -> dict[str, Any]:
    """Parse test counts in priority order across common test runners."""
    clean = ANSI_RE.sub("", output)

    # 1. Explicit SMT markers
    m_run = re.search(r"SMT_CHECKS_RUN=(\d+)", clean)
    if m_run:
        total = int(m_run.group(1))
        m_pass = re.search(r"SMT_CHECKS_PASSED=(\d+)", clean)
        m_fail = re.search(r"SMT_CHECKS_FAILED=(\d+)", clean)
        m_skip = re.search(r"SMT_CHECKS_SKIPPED=(\d+)", clean)
        passed = int(m_pass.group(1)) if m_pass else None
        failed = int(m_fail.group(1)) if m_fail else None
        skipped = int(m_skip.group(1)) if m_skip else 0
        if passed is None and failed is not None:
            passed = max(0, total - failed - skipped)
        elif failed is None and passed is not None:
            failed = max(0, total - passed - skipped)
        return {
            "total": total,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "parser": "smt_marker",
        }

    # 2. pytest summary lines
    pytest_summaries = re.findall(
        r"^(?:=*\s*)?((?:\d+\s+(?:passed|failed|skipped|errors?|xfailed|xpassed|deselected|warnings?)(?:,\s*)?)+)\s+in\s+[\d.]+s\s*=*$",
        clean,
        re.MULTILINE | re.IGNORECASE,
    )
    if pytest_summaries:
        summary = pytest_summaries[-1]
        passed = sum(int(x) for x in re.findall(r"(\d+)\s+passed\b", summary, re.I))
        failed = sum(int(x) for x in re.findall(r"(\d+)\s+failed\b", summary, re.I))
        errors = sum(int(x) for x in re.findall(r"(\d+)\s+errors?\b", summary, re.I))
        skipped = sum(int(x) for x in re.findall(r"(\d+)\s+skipped\b", summary, re.I))
        xfailed = sum(int(x) for x in re.findall(r"(\d+)\s+xfailed\b", summary, re.I))
        xpassed = sum(int(x) for x in re.findall(r"(\d+)\s+xpassed\b", summary, re.I))
        total = passed + failed + errors + skipped + xfailed + xpassed
        return {
            "total": total,
            "passed": passed + xpassed,
            "failed": failed + errors,
            "skipped": skipped,
            "parser": "pytest",
        }
    if re.search(r"\bno tests ran\b|\bcollected 0 items\b", clean, re.I):
        return {
            "total": 0,
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "parser": "pytest",
        }

    # 3. Python unittest
    m_uni = re.search(r"^Ran (\d+) tests? in [\d.]+s\s*$", clean, re.MULTILINE)
    if m_uni:
        total = int(m_uni.group(1))
        tail = clean[m_uni.end() :]
        failed = 0
        errors = 0
        skipped = 0
        m_fail_line = re.search(r"^FAILED \(([^)]*)\)\s*$", tail, re.MULTILINE)
        m_ok_line = re.search(r"^OK(?:\s*\(([^)]*)\))?\s*$", tail, re.MULTILINE)
        if m_fail_line:
            details = m_fail_line.group(1)
            mf = re.search(r"failures=(\d+)", details)
            me = re.search(r"errors=(\d+)", details)
            ms = re.search(r"skipped=(\d+)", details)
            failed = int(mf.group(1)) if mf else 0
            errors = int(me.group(1)) if me else 0
            skipped = int(ms.group(1)) if ms else 0
        elif m_ok_line and m_ok_line.group(1):
            ms = re.search(r"skipped=(\d+)", m_ok_line.group(1))
            skipped = int(ms.group(1)) if ms else 0
        passed = max(0, total - failed - errors - skipped)
        return {
            "total": total,
            "passed": passed,
            "failed": failed + errors,
            "skipped": skipped,
            "parser": "unittest",
        }

    # 4. jest / vitest
    m_jest = re.search(r"^\s*Tests:\s+(.*?\b(\d+)\s+total)\s*$", clean, re.MULTILINE)
    if m_jest:
        seg = m_jest.group(1)
        total = int(m_jest.group(2))
        mp = re.search(r"(\d+)\s+passed", seg)
        mf = re.search(r"(\d+)\s+failed", seg)
        ms = re.search(r"(\d+)\s+skipped", seg)
        return {
            "total": total,
            "passed": int(mp.group(1)) if mp else 0,
            "failed": int(mf.group(1)) if mf else 0,
            "skipped": int(ms.group(1)) if ms else 0,
            "parser": "jest",
        }
    m_vitest = re.search(
        r"^\s*Tests\s{2,}(.+?)\s+\((\d+)\)\s*$",
        clean,
        re.MULTILINE,
    )
    if m_vitest:
        seg = m_vitest.group(1)
        total = int(m_vitest.group(2))
        mp = re.search(r"(\d+)\s+passed", seg)
        mf = re.search(r"(\d+)\s+failed", seg)
        ms = re.search(r"(\d+)\s+skipped", seg)
        return {
            "total": total,
            "passed": int(mp.group(1)) if mp else 0,
            "failed": int(mf.group(1)) if mf else 0,
            "skipped": int(ms.group(1)) if ms else 0,
            "parser": "vitest",
        }

    # 5. playwright
    pw_lines = re.findall(
        r"^\s*(\d+)\s+(passed|failed|skipped|flaky)(?:\s+\([^)]+\))?\s*$",
        clean,
        re.MULTILINE,
    )
    if pw_lines:
        counts = {"passed": 0, "failed": 0, "skipped": 0, "flaky": 0}
        for num, kind in pw_lines:
            counts[kind] += int(num)
        total = counts["passed"] + counts["failed"] + counts["skipped"] + counts["flaky"]
        return {
            "total": total,
            "passed": counts["passed"] + counts["flaky"],
            "failed": counts["failed"],
            "skipped": counts["skipped"],
            "parser": "playwright",
        }

    # 6. node --test (both '# tests N' and 'ℹ tests N')
    m_nt_total = re.search(r"^[#ℹ]\s+tests\s+(\d+)\s*$", clean, re.MULTILINE)
    if m_nt_total:
        total = int(m_nt_total.group(1))
        mp = re.search(r"^[#ℹ]\s+pass\s+(\d+)\s*$", clean, re.MULTILINE)
        mf = re.search(r"^[#ℹ]\s+fail\s+(\d+)\s*$", clean, re.MULTILINE)
        ms = re.search(r"^[#ℹ]\s+skipped\s+(\d+)\s*$", clean, re.MULTILINE)
        return {
            "total": total,
            "passed": int(mp.group(1)) if mp else 0,
            "failed": int(mf.group(1)) if mf else 0,
            "skipped": int(ms.group(1)) if ms else 0,
            "parser": "node_test",
        }

    # 7. go test
    go_pass = len(re.findall(r"^---\s+PASS:", clean, re.MULTILINE))
    go_fail = len(re.findall(r"^---\s+FAIL:", clean, re.MULTILINE))
    go_skip = len(re.findall(r"^---\s+SKIP:", clean, re.MULTILINE))
    if (go_pass + go_fail + go_skip) > 0:
        return {
            "total": go_pass + go_fail + go_skip,
            "passed": go_pass,
            "failed": go_fail,
            "skipped": go_skip,
            "parser": "go_test",
        }
    if "[no tests to run]" in clean:
        return {
            "total": 0,
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "parser": "go_test",
        }

    # 8. Generic TAP
    m_tap = re.search(r"^1\.\.(\d+)\s*$", clean, re.MULTILINE)
    if m_tap:
        planned = int(m_tap.group(1))
        ok_lines = re.findall(r"^ok\b(.*)$", clean, re.MULTILINE)
        not_ok_lines = re.findall(r"^not ok\b(.*)$", clean, re.MULTILINE)
        skipped = sum(1 for tail in ok_lines if re.search(r"#\s*skip\b", tail, re.I))
        passed = len(ok_lines) - skipped
        failed = len(not_ok_lines)
        total = max(planned, passed + failed + skipped)
        return {
            "total": total,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "parser": "tap",
        }

    return {
        "total": None,
        "passed": None,
        "failed": None,
        "skipped": None,
        "parser": "none",
    }


def compute_failure_signature(output: str) -> str:
    clean = ANSI_RE.sub("", output)
    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    key_lines = [
        ln
        for ln in lines
        if re.search(
            r"\b(FAIL|FAILED|ERROR|AssertionError|Assert|Traceback|Exception|failed)\b",
            ln,
        )
    ]
    sample = key_lines[-15:] if key_lines else lines[-15:]
    normalized: list[str] = []
    for ln in sample:
        ln = re.sub(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?\b", "<TS>", ln)
        ln = re.sub(r"0x[0-9a-fA-F]+", "<ADDR>", ln)
        ln = re.sub(r"\bin\s+\d+(?:\.\d+)?\s*(?:ms|s)\b", "in <DUR>", ln)
        normalized.append(ln)
    if not normalized:
        return ""
    return sha256_bytes("\n".join(normalized).encode("utf-8"))


def validate_contract(contract: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if contract.get("approved_by_human") is not True:
        errors.append("contract.approved_by_human must be true before locking.")
    criteria = contract.get("acceptance_criteria")
    if not isinstance(criteria, list) or len(criteria) == 0:
        errors.append("contract.acceptance_criteria must be a non-empty list.")
    else:
        for idx, item in enumerate(criteria):
            if (
                not isinstance(item, dict)
                or not str(item.get("id", "")).strip()
                or not str(item.get("description", "")).strip()
            ):
                errors.append(
                    f"acceptance_criteria[{idx}] must have non-empty 'id' and 'description'."
                )
    supervisor = contract.get("supervisor") or {}
    if isinstance(supervisor, dict) and supervisor.get("enabled") is True:
        judge = str(supervisor.get("judge_model", "")).strip()
        gen = str(supervisor.get("generator_model", "")).strip()
        forbidden = supervisor.get("forbidden_context")
        if not judge:
            errors.append("supervisor.judge_model must be non-empty when supervisor.enabled is true.")
        elif gen and judge.lower() == gen.lower():
            errors.append(
                f"Self-judging forbidden: supervisor.judge_model ({judge}) matches generator_model ({gen})."
            )
        if not isinstance(forbidden, list) or len(forbidden) == 0:
            errors.append(
                "supervisor.forbidden_context must be a non-empty list when supervisor.enabled is true."
            )
    return errors


def safe_rel_path(project: Path, raw_path: str) -> tuple[Path | None, str | None]:
    root = project.resolve()
    p = Path(raw_path)
    target = (root / p).resolve() if not p.is_absolute() else p.resolve()
    try:
        rel = target.relative_to(root).as_posix()
    except ValueError:
        return None, f"Path escapes project root: {raw_path}"
    return target, rel


def load_runs(project: Path, label: str | None = None) -> list[dict[str, Any]]:
    runs_dir = smt_paths(project)["runs"]
    if not runs_dir.is_dir():
        return []
    records: list[dict[str, Any]] = []
    for path in sorted(runs_dir.glob("*.json")):
        try:
            rec = read_json(path)
        except Exception:
            continue
        if isinstance(rec, dict):
            if label is None or rec.get("label") == label:
                records.append(rec)
    records.sort(key=lambda r: (str(r.get("timestamp", "")), str(r.get("run_id", ""))))
    return records


def load_blind_results(project: Path) -> list[dict[str, Any]]:
    blind_dir = smt_paths(project)["blind"]
    if not blind_dir.is_dir():
        return []
    results: list[dict[str, Any]] = []
    for path in sorted(blind_dir.glob("*/result.json")):
        try:
            rec = read_json(path)
        except Exception:
            continue
        if isinstance(rec, dict):
            results.append(rec)
    results.sort(key=lambda r: (str(r.get("completed_at", "")), str(r.get("session_id", ""))))
    return results


def evaluate_checks(project: Path) -> dict[str, Any]:
    paths = smt_paths(project)
    checks: list[dict[str, Any]] = []

    def add(name: str, passed: bool, detail: str, applicable: bool = True) -> None:
        checks.append(
            {
                "name": name,
                "applicable": applicable,
                "passed": passed if applicable else True,
                "detail": detail,
            }
        )

    contract, cerr = load_contract(project)
    lock_exists = paths["lock"].is_file()
    contract_ok = contract is not None and lock_exists and contract.get("approved_by_human") is True
    if contract is None:
        add("contract_exists", False, cerr or "Missing contract.json")
        return {
            "passed": False,
            "checks": checks,
            "contract": None,
            "lock": None,
            "current_git_head": get_git_head(project),
            "current_workspace_fingerprint": compute_workspace_fingerprint(project),
            "latest_run": None,
            "latest_baseline": None,
            "latest_mutation": None,
            "latest_blind": None,
        }

    if not lock_exists:
        add("contract_exists", False, "Missing .smt/contract.lock.json (run smt.py lock)")
        lock_data = None
    elif contract.get("approved_by_human") is not True:
        add("contract_exists", False, "contract.approved_by_human is not true")
        lock_data = None
    else:
        add("contract_exists", True, "Contract approved and lock file present")
        try:
            lock_data = read_json(paths["lock"])
        except Exception as exc:
            lock_data = None
            add("contract_lock_intact", False, f"Invalid lock file JSON: {exc}")

    # 2. contract_lock_intact
    if lock_data is not None:
        locked_files = lock_data.get("files") if isinstance(lock_data, dict) else None
        if not isinstance(locked_files, dict) or ".smt/contract.json" not in locked_files:
            add("contract_lock_intact", False, "Lock file missing .smt/contract.json entry")
        else:
            mismatches: list[str] = []
            for rel_path, expected_hash in locked_files.items():
                target, err_or_rel = safe_rel_path(project, rel_path)
                if target is None or not target.is_file():
                    mismatches.append(f"{rel_path} (missing)")
                    continue
                actual_hash = sha256_file(target)
                if actual_hash != expected_hash:
                    mismatches.append(f"{rel_path} (modified)")
            if mismatches:
                add(
                    "contract_lock_intact",
                    False,
                    "Tampered or missing locked file(s): " + ", ".join(mismatches),
                )
            else:
                add(
                    "contract_lock_intact",
                    True,
                    f"All {len(locked_files)} locked file(s) match SHA-256",
                )
    elif lock_exists and not any(c["name"] == "contract_lock_intact" for c in checks):
        add("contract_lock_intact", False, "Contract not locked/approved")

    # 3. supervisor_independent
    supervisor = contract.get("supervisor") or {}
    if supervisor.get("enabled") is True:
        judge = str(supervisor.get("judge_model", "")).strip()
        gen = str(supervisor.get("generator_model", "")).strip()
        forbidden = supervisor.get("forbidden_context")
        if not judge:
            add("supervisor_independent", False, "supervisor.judge_model is empty")
        elif gen and judge.lower() == gen.lower():
            add(
                "supervisor_independent",
                False,
                f"Self-judging forbidden: judge_model == generator_model ({judge})",
            )
        elif not isinstance(forbidden, list) or len(forbidden) == 0:
            add("supervisor_independent", False, "supervisor.forbidden_context is empty")
        else:
            add(
                "supervisor_independent",
                True,
                f"Independent judge configured ({judge}" + (f" vs {gen})" if gen else ")"),
            )
    else:
        add("supervisor_independent", True, "Supervisor disabled", applicable=False)

    gate = contract.get("gate_policy") or {}
    flags = contract.get("flags") or {}
    all_check_runs = [r for r in load_runs(project) if r.get("label") in ("check", "candidate")]
    latest_run = all_check_runs[-1] if all_check_runs else None
    baselines = load_runs(project, "baseline")
    latest_baseline = baselines[-1] if baselines else None
    mutations = load_runs(project, "mutation")
    latest_mutation = mutations[-1] if mutations else None
    blinds = load_blind_results(project)
    latest_blind = blinds[-1] if blinds else None

    cur_git_head = get_git_head(project)
    cur_fp = compute_workspace_fingerprint(project)

    # 4. latest_run_passed
    if latest_run is None:
        add("latest_run_passed", False, "No check/candidate run recorded")
    elif latest_run.get("exit_code") != 0:
        add(
            "latest_run_passed",
            False,
            f"Latest run {latest_run.get('run_id')} exited with {latest_run.get('exit_code')}",
        )
    else:
        add("latest_run_passed", True, f"Latest run {latest_run.get('run_id')} exited 0")

    # 5. zero_work_guard
    req_zw = bool(gate.get("require_zero_work_guard", True))
    if not req_zw:
        add("zero_work_guard", True, "Zero-work guard disabled by policy", applicable=False)
    elif latest_run is None:
        add("zero_work_guard", False, "No run to inspect for zero-work guard")
    elif latest_run.get("zero_work_ok") is True:
        add(
            "zero_work_guard",
            True,
            f"Executed {latest_run.get('tests_total')} check(s), skipped={latest_run.get('tests_skipped', 0)}",
        )
    else:
        reasons = latest_run.get("zero_work_reasons") or ["zero checks or skipped checks detected"]
        add("zero_work_guard", False, "; ".join(str(x) for x in reasons))

    # 6. exact_code_state
    req_exact = bool(gate.get("require_exact_sha", True))
    if not req_exact:
        add("exact_code_state", True, "Exact code state check disabled by policy", applicable=False)
    elif latest_run is None:
        add("exact_code_state", False, "No run recorded to match workspace state")
    else:
        run_head = latest_run.get("git_head")
        run_fp = latest_run.get("workspace_fingerprint")
        if run_fp != cur_fp:
            add(
                "exact_code_state",
                False,
                f"Workspace changed since run {latest_run.get('run_id')} (expected {str(run_fp)[:12]}, now {cur_fp[:12]})",
            )
        elif run_head != cur_git_head:
            add(
                "exact_code_state",
                False,
                f"Git HEAD changed since run {latest_run.get('run_id')} (expected {str(run_head)[:12]}, now {cur_git_head[:12]})",
            )
        else:
            add(
                "exact_code_state",
                True,
                f"Matches exact state ({cur_git_head[:12]} / {cur_fp[:12]})",
            )

    # 7. baseline_passed
    req_base = bool(flags.get("enabled", False)) and bool(
        gate.get("require_baseline_when_flagged", True)
    )
    if not req_base:
        add("baseline_passed", True, "Not required (flags disabled or policy off)", applicable=False)
    elif latest_baseline is None:
        add("baseline_passed", False, "Flags enabled: no baseline run recorded")
    elif latest_baseline.get("exit_code") != 0 or latest_baseline.get("zero_work_ok") is not True:
        add(
            "baseline_passed",
            False,
            f"Baseline run {latest_baseline.get('run_id')} did not pass cleanly",
        )
    else:
        add(
            "baseline_passed",
            True,
            f"Baseline run {latest_baseline.get('run_id')} passed ({latest_baseline.get('tests_total')} checks)",
        )

    # 8. mutation_killed
    req_mut = bool(gate.get("require_mutation_kill", False))
    if not req_mut:
        add("mutation_killed", True, "Not required by gate_policy", applicable=False)
    elif latest_mutation is None:
        add("mutation_killed", False, "No mutation/fault-injection run recorded")
    elif latest_mutation.get("mutation_killed") is not True:
        add(
            "mutation_killed",
            False,
            f"Mutant SURVIVED in {latest_mutation.get('run_id')} — verifier failed to catch planted bug",
        )
    else:
        add(
            "mutation_killed",
            True,
            f"Planted bug killed in {latest_mutation.get('run_id')}",
        )

    # 9. blind_eval_passed
    req_blind = bool(gate.get("require_blind_eval", False))
    if not req_blind:
        add("blind_eval_passed", True, "Not required by gate_policy", applicable=False)
    elif latest_blind is None:
        add("blind_eval_passed", False, "No completed blinded eval result found")
    elif latest_blind.get("verdict") != "PASS":
        add(
            "blind_eval_passed",
            False,
            f"Latest blinded eval {latest_blind.get('session_id')} verdict is {latest_blind.get('verdict')}",
        )
    else:
        add(
            "blind_eval_passed",
            True,
            f"Blinded eval {latest_blind.get('session_id')} passed (delta={latest_blind.get('delta')})",
        )

    all_passed = all(c["passed"] for c in checks if c["applicable"])
    return {
        "passed": all_passed,
        "checks": checks,
        "contract": contract,
        "lock": lock_data,
        "current_git_head": cur_git_head,
        "current_workspace_fingerprint": cur_fp,
        "latest_run": latest_run,
        "latest_baseline": latest_baseline,
        "latest_mutation": latest_mutation,
        "latest_blind": latest_blind,
    }


def evaluate_brakes(project: Path) -> dict[str, Any]:
    contract, cerr = load_contract(project)
    if contract is None:
        return {"error": cerr, "status": "CONFIG_ERROR", "triggered": []}
    budget = contract.get("budget") or {}
    state = load_state(project)
    rounds = state.get("rounds", [])
    latest_passed = bool(rounds and rounds[-1].get("passed"))

    triggered: list[dict[str, Any]] = []

    max_rounds = budget.get("max_rounds")
    if max_rounds is not None and len(rounds) >= int(max_rounds) and not latest_passed:
        triggered.append(
            {
                "brake": "max_rounds",
                "detail": f"Reached {len(rounds)} / {max_rounds} rounds without passing.",
            }
        )

    plateau_k = int(budget.get("max_plateau_rounds", 2))
    if plateau_k >= 2 and len(rounds) >= plateau_k and not latest_passed:
        tail = rounds[-plateau_k:]
        if all(not r.get("passed") for r in tail):
            vals = [r.get("tests_failed") for r in tail]
            if all(v is None for v in vals):
                triggered.append(
                    {
                        "brake": "max_plateau_rounds",
                        "detail": f"Last {plateau_k} consecutive rounds failed with no measurable progress.",
                    }
                )
            elif all(v is not None for v in vals):
                if all(vals[i] <= vals[i + 1] for i in range(len(vals) - 1)):
                    triggered.append(
                        {
                            "brake": "max_plateau_rounds",
                            "detail": f"Failure count did not decrease across last {plateau_k} rounds: {vals}.",
                        }
                    )

    dup_k = int(budget.get("max_duplicate_failures", 2))
    if dup_k >= 2 and len(rounds) >= dup_k and not latest_passed:
        tail = rounds[-dup_k:]
        sigs = [str(r.get("failure_signature", "")) for r in tail]
        if all(not r.get("passed") for r in tail) and sigs[0] and len(set(sigs)) == 1:
            triggered.append(
                {
                    "brake": "max_duplicate_failures",
                    "detail": f"Same failure signature repeated {dup_k} times ({sigs[0][:12]}).",
                }
            )

    max_wall = budget.get("max_wall_minutes")
    started_at_raw = state.get("started_at")
    elapsed_minutes = 0.0
    if started_at_raw:
        try:
            started_dt = dt.datetime.fromisoformat(str(started_at_raw).replace("Z", "+00:00"))
            elapsed_minutes = max(0.0, (utc_now() - started_dt).total_seconds() / 60.0)
        except Exception:
            elapsed_minutes = 0.0
    if max_wall is not None and not latest_passed and elapsed_minutes > float(max_wall):
        triggered.append(
            {
                "brake": "max_wall_minutes",
                "detail": f"Elapsed {elapsed_minutes:.1f} min exceeds max_wall_minutes={max_wall}.",
            }
        )

    max_cost = budget.get("max_cost_usd")
    all_runs = load_runs(project)
    total_cost = sum(float(r.get("cost_usd", 0.0) or 0.0) for r in all_runs)
    if max_cost is not None and total_cost > float(max_cost):
        triggered.append(
            {
                "brake": "max_cost_usd",
                "detail": f"Total cost ${total_cost:.4f} exceeds max_cost_usd=${float(max_cost):.4f}.",
            }
        )

    status = "STOP_ESCALATE" if triggered else "CONTINUE"
    escalation_template = None
    if triggered:
        escalation_template = {
            "problem": "; ".join(t["detail"] for t in triggered),
            "options": [
                "Option A: Adjust scope or contract criteria and continue.",
                "Option B: Stop here, keep changes on a branch, and inspect failures manually.",
            ],
            "recommendation": "Option B if the same failure keeps repeating; Option A if the goal changed.",
            "default": "Pause and wait for human reply (do not spend more budget).",
        }
    return {
        "status": status,
        "rounds_count": len(rounds),
        "elapsed_minutes": round(elapsed_minutes, 2),
        "total_cost_usd": round(total_cost, 6),
        "triggered": triggered,
        "escalation_template": escalation_template,
    }


def sanitize_blind_text(text: str, extra_names: list[str]) -> str:
    out = text
    out = re.sub(r"\bflag\s*=\s*(?:on|off)\b", "[REDACTED_ID]", out, flags=re.IGNORECASE)
    out = re.sub(r"\bbaseline\b", "[REDACTED_ID]", out, flags=re.IGNORECASE)
    out = re.sub(r"\bcandidate\b", "[REDACTED_ID]", out, flags=re.IGNORECASE)
    for name in sorted(set(n for n in extra_names if n and len(n) >= 3), key=len, reverse=True):
        out = re.sub(re.escape(name), "[REDACTED_ID]", out, flags=re.IGNORECASE)
    return out


# ---------------------------------------------------------------------------
# Subcommand handlers
# ---------------------------------------------------------------------------


def cmd_init(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    paths = smt_paths(project)
    if paths["contract"].exists() and not args.force:
        emit(
            args,
            {"ok": False, "error": "Contract already exists. Pass --force to overwrite."},
            f"ERROR: {paths['contract']} already exists. Pass --force to overwrite.",
        )
        return 2

    mode = args.mode
    automation = args.automation or ("ui-first" if mode == "everyday" else "aci")
    preset = args.preset
    name = args.name or project.name

    boundaries = (
        [
            "这里只检查约定清单里的内容；真实收款、法律合规、医疗或隐私安全风险需要额外请专业人士核对。"
        ]
        if mode == "everyday"
        else [
            "Automated checks cover only criteria listed in this contract and executed in the recorded environment.",
            "Production incidents, compliance, and untested external integrations remain residual risk.",
        ]
    )

    contract = {
        "schema_version": SCHEMA_VERSION,
        "project_name": name,
        "audience_mode": mode,
        "preset": preset,
        "automation_track": automation,
        "approved_by_human": False,
        "acceptance_criteria": [
            {
                "id": "AC-1",
                "description": (
                    "请替换成你想做成的核心效果（例如：添加一笔买菜记录后刷新页面仍在）"
                    if mode == "everyday"
                    else "Replace with measurable acceptance criterion"
                ),
            }
        ],
        "must_never_happen": [
            {
                "id": "MN-1",
                "description": (
                    "请替换成绝对不能发生的事（例如：金额算错、丢记录、泄露密码）"
                    if mode == "everyday"
                    else "Replace with reverse acceptance criterion (must never happen)"
                ),
            }
        ],
        "common_sense_checks": PRESET_COMMON_SENSE[preset],
        "commands": {
            "check": args.check_cmd or "",
            "baseline": "",
            "candidate": "",
            "mutation_check": "",
        },
        "flags": {
            "enabled": False,
            "name": "",
            "baseline_env": {},
            "candidate_env": {},
        },
        "supervisor": {
            "enabled": False,
            "generator_model": "",
            "judge_model": "",
            "dimensions": ["accuracy", "usability"],
            "passing_threshold": 8.0,
            "forbidden_context": [
                "code_implementation",
                "pr_description",
                "commit_diff",
                "dev_conversation",
            ],
        },
        "gate_policy": {
            "require_zero_work_guard": True,
            "allow_skipped_tests": False,
            "require_exact_sha": True,
            "require_baseline_when_flagged": True,
            "require_mutation_kill": False,
            "require_blind_eval": False,
            "locked_files": [],
        },
        "budget": {
            "max_human_touches": 2,
            "max_rounds": 8,
            "max_plateau_rounds": 2,
            "max_duplicate_failures": 2,
            "max_wall_minutes": 45,
            "max_cost_usd": None,
        },
        "boundaries": boundaries,
        "escalation_rules": [
            "missing_credentials",
            "irreversible_action",
            "budget_exhausted",
            "duplicate_failure",
            "spec_conflict",
        ],
    }

    paths["runs"].mkdir(parents=True, exist_ok=True)
    paths["blind"].mkdir(parents=True, exist_ok=True)
    write_json(paths["contract"], contract)

    state = {
        "schema_version": SCHEMA_VERSION,
        "started_at": utc_iso(),
        "rounds": [],
        "human_touches": [],
        "parking_lot": [],
        "learned_criteria": [],
        "escaped_defects": [],
    }
    write_json(paths["state"], state)

    copied_runner = False
    src_script = Path(__file__).resolve()
    dst_script = paths["runner"].resolve()
    if not args.no_copy_runner and src_script != dst_script:
        shutil.copy2(src_script, dst_script)
        st = dst_script.stat()
        dst_script.chmod(st.st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        copied_runner = True

    payload = {
        "ok": True,
        "project": str(project),
        "contract": str(paths["contract"]),
        "mode": mode,
        "preset": preset,
        "automation_track": automation,
        "runner_copied": copied_runner,
        "runner_path": str(paths["runner"]) if copied_runner else str(src_script),
    }
    msg = (
        f"Initialized .smt/ for '{name}' (mode={mode}, preset={preset}, automation={automation}).\n"
        f"- Contract: {paths['contract']}\n"
        f"- Runner: {'copied to ' + str(paths['runner']) if copied_runner else str(src_script)}\n"
        f"Next: fill acceptance criteria, set approved_by_human=true after human approval, then run 'smt.py lock'."
    )
    emit(args, payload, msg)
    return 0


def cmd_lock(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    paths = smt_paths(project)
    contract, cerr = load_contract(project)
    if contract is None:
        emit(args, {"ok": False, "error": cerr}, f"ERROR: {cerr}")
        return 2

    errors = validate_contract(contract)
    if errors:
        emit(
            args,
            {"ok": False, "errors": errors},
            "LOCK REJECTED:\n" + "\n".join(f"- {e}" for e in errors),
        )
        return 1

    already_locked = paths["lock"].is_file()
    if already_locked and not args.reapprove:
        err = "Contract is already locked. Pass --reapprove after explicit human re-approval."
        emit(args, {"ok": False, "error": err}, f"LOCK REJECTED: {err}")
        return 1

    files_to_lock = [".smt/contract.json"]
    gate = contract.get("gate_policy") or {}
    for raw in gate.get("locked_files") or []:
        target, rel_or_err = safe_rel_path(project, str(raw))
        if target is None:
            emit(args, {"ok": False, "error": rel_or_err}, f"LOCK REJECTED: {rel_or_err}")
            return 1
        if rel_or_err not in files_to_lock:
            files_to_lock.append(rel_or_err)

    hashes: dict[str, str] = {}
    for rel in sorted(files_to_lock):
        target, err_or_rel = safe_rel_path(project, rel)
        if target is None or not target.is_file():
            err = f"Locked file does not exist: {rel}"
            emit(args, {"ok": False, "error": err}, f"LOCK REJECTED: {err}")
            return 1
        hashes[rel] = sha256_file(target)

    git_head = get_git_head(project)
    lock_data = {
        "schema_version": SCHEMA_VERSION,
        "locked_at": utc_iso(),
        "locked_git_head": git_head,
        "files": hashes,
    }
    write_json(paths["lock"], lock_data)

    state = load_state(project)
    stage = "reapprove_contract" if already_locked else "start_contract"
    state["human_touches"].append(
        {
            "stage": stage,
            "timestamp": utc_iso(),
            "minutes": float(args.minutes),
            "note": args.note or "",
        }
    )
    save_state(project, state)

    payload = {
        "ok": True,
        "stage": stage,
        "locked_files": hashes,
        "locked_git_head": git_head,
        "human_touches": len(state["human_touches"]),
    }
    msg = (
        f"LOCKED ({stage}): {len(hashes)} file(s) hashed at git {git_head[:12]}.\n"
        f"- Human touches recorded: {len(state['human_touches'])}"
    )
    emit(args, payload, msg)
    return 0


def _execute_subprocess(
    project: Path,
    cmd: str,
    env_overrides: dict[str, str],
    timeout: int,
) -> tuple[int, str, float, bool]:
    merged_env = os.environ.copy()
    merged_env.update(env_overrides)
    start = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=project,
            env=merged_env,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
        exit_code = proc.returncode
        combined = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        exit_code = 124
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        combined = f"{out}\n{err}\n[SMT] Command timed out after {timeout}s."
    duration = time.monotonic() - start
    return exit_code, combined, duration, timed_out


def cmd_run(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    paths = smt_paths(project)
    contract, _ = load_contract(project)
    commands = (contract or {}).get("commands") or {}
    flags = (contract or {}).get("flags") or {}
    gate = (contract or {}).get("gate_policy") or {}

    label = args.label
    cmd = args.cmd or commands.get(label) or commands.get("check") or ""
    if not cmd.strip():
        err = f"No command specified for label='{label}' (pass --cmd or fill contract.commands.{label}/check)."
        emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
        return 2

    cli_env, env_err = parse_env_pairs(args.env)
    if env_err:
        emit(args, {"ok": False, "error": env_err}, f"ERROR: {env_err}")
        return 2

    preset_env: dict[str, str] = {}
    if flags.get("enabled") is True:
        if label == "baseline" and isinstance(flags.get("baseline_env"), dict):
            preset_env = {str(k): str(v) for k, v in flags["baseline_env"].items()}
        elif label == "candidate" and isinstance(flags.get("candidate_env"), dict):
            preset_env = {str(k): str(v) for k, v in flags["candidate_env"].items()}

    env_overrides = {**preset_env, **cli_env}
    exit_code, output, duration, timed_out = _execute_subprocess(
        project, cmd, env_overrides, args.timeout
    )
    counts = parse_test_counts(output)

    req_zw = bool(gate.get("require_zero_work_guard", True))
    allow_skip = bool(gate.get("allow_skipped_tests", False))
    zero_work_ok = True
    zero_work_reasons: list[str] = []
    if req_zw and (counts["total"] is None or counts["total"] <= 0):
        zero_work_ok = False
        zero_work_reasons.append(
            f"Zero-work guard failed: detected {counts['total']} executed checks (parser={counts['parser']})."
        )
    if not allow_skip and (counts["skipped"] or 0) > 0:
        zero_work_ok = False
        zero_work_reasons.append(
            f"Zero-work guard failed: {counts['skipped']} skipped test(s) not allowed."
        )

    git_head = get_git_head(project)
    workspace_fp = compute_workspace_fingerprint(project)
    failure_sig = compute_failure_signature(output) if exit_code != 0 else ""

    run_id = make_run_id(f"{label}-")
    log_path = paths["runs"] / f"{run_id}.log"
    manifest_path = paths["runs"] / f"{run_id}.json"
    paths["runs"].mkdir(parents=True, exist_ok=True)
    log_path.write_text(output, encoding="utf-8")

    passed = exit_code == 0 and zero_work_ok
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "label": label,
        "timestamp": utc_iso(),
        "command": cmd,
        "env_overrides": redact_env(env_overrides),
        "model": args.model or "",
        "seed": args.seed or "",
        "tokens_used": int(args.tokens),
        "cost_usd": float(args.cost),
        "exit_code": exit_code,
        "timed_out": timed_out,
        "duration_seconds": round(duration, 3),
        "tests_total": counts["total"],
        "tests_passed": counts["passed"],
        "tests_failed": counts["failed"],
        "tests_skipped": counts["skipped"],
        "parser": counts["parser"],
        "zero_work_ok": zero_work_ok,
        "zero_work_reasons": zero_work_reasons,
        "failure_signature": failure_sig,
        "git_head": git_head,
        "workspace_fingerprint": workspace_fp,
        "passed": passed,
        "log_file": str(log_path.relative_to(project).as_posix()),
    }
    write_json(manifest_path, manifest)

    if label in ("check", "candidate"):
        state = load_state(project)
        state["rounds"].append(
            {
                "round": len(state["rounds"]) + 1,
                "run_id": run_id,
                "label": label,
                "timestamp": manifest["timestamp"],
                "exit_code": exit_code,
                "zero_work_ok": zero_work_ok,
                "passed": passed,
                "tests_total": counts["total"],
                "tests_passed": counts["passed"],
                "tests_failed": counts["failed"],
                "tests_skipped": counts["skipped"],
                "duration_seconds": manifest["duration_seconds"],
                "tokens_used": manifest["tokens_used"],
                "cost_usd": manifest["cost_usd"],
                "failure_signature": failure_sig,
                "git_head": git_head,
                "workspace_fingerprint": workspace_fp,
            }
        )
        save_state(project, state)

    status = "PASS" if passed else "FAIL"
    lines = [
        f"RUN {status} [{label}] {run_id}",
        f"- exit_code={exit_code}, duration={manifest['duration_seconds']}s, parser={counts['parser']}",
        f"- tests: total={counts['total']}, passed={counts['passed']}, failed={counts['failed']}, skipped={counts['skipped']}",
        f"- git_head={git_head[:12]}, fingerprint={workspace_fp[:12]}",
    ]
    for reason in zero_work_reasons:
        lines.append(f"- REASON: {reason}")
    emit(args, manifest, "\n".join(lines))
    return 0 if passed else 1


def cmd_mutate(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    paths = smt_paths(project)
    contract, _ = load_contract(project)
    commands = (contract or {}).get("commands") or {}

    cmd = args.cmd or commands.get("mutation_check") or commands.get("check") or ""
    if not cmd.strip():
        err = "No command specified (pass --cmd or set contract.commands.mutation_check/check)."
        emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
        return 2

    env_overrides, env_err = parse_env_pairs(args.env)
    if env_err:
        emit(args, {"ok": False, "error": env_err}, f"ERROR: {env_err}")
        return 2

    use_target = args.target is not None
    if use_target and (args.find is None or args.replace is None):
        err = "--target requires both --find and --replace."
        emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
        return 2

    if not use_target and not env_overrides and not args.cmd and not commands.get("mutation_check"):
        err = "No fault specified. Use --target/--find/--replace, --env, --cmd, or contract.commands.mutation_check."
        emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
        return 2

    target_path: Path | None = None
    target_rel = ""
    original_bytes: bytes | None = None
    restored = True

    if use_target:
        target_path, rel_or_err = safe_rel_path(project, args.target)
        if target_path is None or not target_path.is_file():
            err = f"Invalid or missing target file: {args.target}"
            emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
            return 2
        target_rel = str(rel_or_err)
        original_bytes = target_path.read_bytes()
        try:
            original_text = original_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            err = f"Target file is not valid UTF-8: {exc}"
            emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
            return 2
        occurrences = original_text.count(args.find)
        if occurrences == 0:
            err = f"Pattern not found in {target_rel}: {args.find!r}"
            emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
            return 2
        if occurrences > 1 and not args.all:
            err = f"Pattern occurs {occurrences} times in {target_rel}; make --find unique or pass --all."
            emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
            return 2
        mutated_text = (
            original_text.replace(args.find, args.replace)
            if args.all
            else original_text.replace(args.find, args.replace, 1)
        )
        restored = False

        def _clear_pycache() -> None:
            if target_path is not None and target_path.suffix == ".py":
                cache_dir = target_path.parent / "__pycache__"
                if cache_dir.is_dir():
                    for pyc in cache_dir.glob(f"{target_path.stem}.*.pyc"):
                        try:
                            pyc.unlink()
                        except OSError:
                            pass

        try:
            target_path.write_bytes(mutated_text.encode("utf-8"))
            _clear_pycache()
            exit_code, output, duration, timed_out = _execute_subprocess(
                project, cmd, env_overrides, args.timeout
            )
        finally:
            target_path.write_bytes(original_bytes)
            _clear_pycache()
            restored = target_path.read_bytes() == original_bytes
    else:
        exit_code, output, duration, timed_out = _execute_subprocess(
            project, cmd, env_overrides, args.timeout
        )

    counts = parse_test_counts(output)
    total = counts["total"]
    failed = counts["failed"]
    mutation_killed = exit_code != 0 and (
        total is None or total > 0 or (failed or 0) > 0
    )

    run_id = make_run_id("mutation-")
    log_path = paths["runs"] / f"{run_id}.log"
    manifest_path = paths["runs"] / f"{run_id}.json"
    paths["runs"].mkdir(parents=True, exist_ok=True)
    log_path.write_text(output, encoding="utf-8")

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "label": "mutation",
        "expect_fail": True,
        "timestamp": utc_iso(),
        "command": cmd,
        "env_overrides": redact_env(env_overrides),
        "mutation_description": args.description or "",
        "mutation_target": target_rel,
        "restored": restored,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "duration_seconds": round(duration, 3),
        "tests_total": counts["total"],
        "tests_passed": counts["passed"],
        "tests_failed": counts["failed"],
        "tests_skipped": counts["skipped"],
        "parser": counts["parser"],
        "mutation_killed": mutation_killed,
        "git_head": get_git_head(project),
        "workspace_fingerprint": compute_workspace_fingerprint(project),
        "log_file": str(log_path.relative_to(project).as_posix()),
    }
    write_json(manifest_path, manifest)

    status = "KILLED" if mutation_killed else "SURVIVED"
    msg = (
        f"MUTATION {status}: {run_id}\n"
        f"- exit_code={exit_code}, tests_total={total}, tests_failed={failed}\n"
        f"- restored={restored}"
    )
    if not mutation_killed:
        msg += "\n- Verifier failed to catch the planted bug! Strengthen assertions before proceeding."
    emit(args, manifest, msg)
    return 0 if mutation_killed and restored else 1


def cmd_blind_prepare(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    paths = smt_paths(project)
    baseline_path = Path(args.baseline_file).resolve()
    candidate_path = Path(args.candidate_file).resolve()
    if not baseline_path.is_file() or not candidate_path.is_file():
        err = "Both --baseline-file and --candidate-file must exist."
        emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
        return 2
    if args.repeats < 1:
        err = "--repeats must be >= 1."
        emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
        return 2

    contract, _ = load_contract(project)
    criteria_text = ""
    if args.criteria_file:
        cpath = Path(args.criteria_file).resolve()
        if not cpath.is_file():
            err = f"Criteria file not found: {cpath}"
            emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
            return 2
        criteria_text = cpath.read_text(encoding="utf-8")
    elif contract is not None:
        lines = ["## Acceptance Criteria"]
        for ac in contract.get("acceptance_criteria") or []:
            lines.append(f"- [{ac.get('id')}] {ac.get('description')}")
        if contract.get("must_never_happen"):
            lines.append("\n## Must Never Happen")
            for mn in contract.get("must_never_happen") or []:
                lines.append(f"- [{mn.get('id')}] {mn.get('description')}")
        sup = contract.get("supervisor") or {}
        if sup.get("dimensions"):
            lines.append("\n## Scoring Dimensions (0-10 each)")
            lines.append(", ".join(str(d) for d in sup["dimensions"]))
        criteria_text = "\n".join(lines)
    else:
        criteria_text = "Score each version 0-10 on correctness, clarity, and user-facing quality."

    extra_names = [
        baseline_path.name,
        baseline_path.stem,
        candidate_path.name,
        candidate_path.stem,
    ]
    clean_base = sanitize_blind_text(baseline_path.read_text(encoding="utf-8"), extra_names)
    clean_cand = sanitize_blind_text(candidate_path.read_text(encoding="utf-8"), extra_names)

    # Randomized assignment via cryptographically strong RNG
    if secrets.randbelow(2) == 0:
        slot_map = {"A": "baseline", "B": "candidate"}
        texts = {"A": clean_base, "B": clean_cand}
    else:
        slot_map = {"A": "candidate", "B": "baseline"}
        texts = {"A": clean_cand, "B": clean_base}

    schedule: list[list[str]] = []
    for _ in range(args.repeats):
        schedule.append(["A", "B"])
        schedule.append(["B", "A"])

    session_id = args.session or make_run_id("blind-")
    session_dir = paths["blind"] / session_id
    if session_dir.exists():
        err = f"Blind session already exists: {session_id}"
        emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
        return 2
    session_dir.mkdir(parents=True, exist_ok=True)

    passing_threshold: float | None = None
    if contract is not None:
        sup = contract.get("supervisor") or {}
        if sup.get("enabled") is True and sup.get("passing_threshold") is not None:
            passing_threshold = float(sup["passing_threshold"])

    prompt_files: list[str] = []
    for idx, order in enumerate(schedule, start=1):
        first, second = order
        prompt_md = "\n".join(
            [
                f"# Blinded Evaluation — Session `{session_id}` Round {idx}/{len(schedule)}",
                "",
                "## Clean-Context Rule",
                "- You are an independent acceptance judge.",
                "- You see ONLY the criteria below and two anonymized outputs (`A` and `B`).",
                "- You do NOT know how the code is written, which version is newer, or who built it.",
                "- Do NOT ask for code diffs, PR descriptions, commits, or developer chat history.",
                "- Score both `A` and `B` quantitatively (0-10) and pick a winner (`A`, `B`, or `TIE`).",
                "",
                criteria_text,
                "",
                f"## First Presented Output (Label: `{first}`)",
                "```text",
                texts[first].rstrip(),
                "```",
                "",
                f"## Second Presented Output (Label: `{second}`)",
                "```text",
                texts[second].rstrip(),
                "```",
                "",
                "## Record Your Verdict",
                "Run:",
                f"`smt.py blind record --session {session_id} --round {idx} --score-a <0-10> --score-b <0-10> --winner <A|B|TIE> --judge-model <model>`",
                "",
            ]
        )
        pfile = session_dir / f"round_{idx}.md"
        pfile.write_text(prompt_md, encoding="utf-8")
        prompt_files.append(str(pfile.relative_to(project).as_posix()))

    secret_map = {
        "session_id": session_id,
        "purpose": args.purpose,
        "repeats": args.repeats,
        "created_at": utc_iso(),
        "slot_map": slot_map,
        "schedule": schedule,
        "baseline_source": str(baseline_path),
        "candidate_source": str(candidate_path),
        "passing_threshold": passing_threshold,
    }
    write_json(session_dir / ".secret_map.json", secret_map)
    write_json(session_dir / "scores.json", {"session_id": session_id, "rounds": []})

    payload = {
        "ok": True,
        "session_id": session_id,
        "purpose": args.purpose,
        "rounds": len(schedule),
        "prompt_files": prompt_files,
    }
    msg = (
        f"Prepared blinded ABBA session '{session_id}' ({len(schedule)} rounds, purpose={args.purpose}).\n"
        + "\n".join(f"- {p}" for p in prompt_files)
    )
    emit(args, payload, msg)
    return 0


def cmd_blind_record(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    paths = smt_paths(project)
    session_dir = paths["blind"] / args.session
    secret_path = session_dir / ".secret_map.json"
    scores_path = session_dir / "scores.json"
    if not secret_path.is_file() or not scores_path.is_file():
        err = f"Unknown blind session: {args.session}"
        emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
        return 2

    secret_map = read_json(secret_path)
    total_rounds = len(secret_map.get("schedule") or [])
    if args.round < 1 or args.round > total_rounds:
        err = f"--round must be between 1 and {total_rounds}."
        emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
        return 2

    contract, _ = load_contract(project)
    judge_model = (args.judge_model or "").strip()
    if contract is not None and judge_model:
        gen_model = str((contract.get("supervisor") or {}).get("generator_model", "")).strip()
        if gen_model and judge_model.lower() == gen_model.lower():
            err = f"Self-judging forbidden: judge_model ({judge_model}) matches generator_model ({gen_model})."
            emit(args, {"ok": False, "error": err}, f"REJECTED: {err}")
            return 1

    scores_data = read_json(scores_path)
    rounds = [r for r in scores_data.get("rounds", []) if int(r.get("round", -1)) != args.round]
    entry = {
        "round": args.round,
        "recorded_at": utc_iso(),
        "score_a": float(args.score_a),
        "score_b": float(args.score_b),
        "winner": args.winner,
        "judge_model": judge_model,
        "notes": args.notes or "",
    }
    rounds.append(entry)
    rounds.sort(key=lambda r: int(r["round"]))
    scores_data["rounds"] = rounds
    write_json(scores_path, scores_data)

    payload = {
        "ok": True,
        "session_id": args.session,
        "recorded_rounds": len(rounds),
        "total_rounds": total_rounds,
        "entry": entry,
    }
    msg = f"Recorded round {args.round}/{total_rounds} for session '{args.session}'."
    emit(args, payload, msg)
    return 0


def cmd_blind_unblind(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    paths = smt_paths(project)
    session_dir = paths["blind"] / args.session
    secret_path = session_dir / ".secret_map.json"
    scores_path = session_dir / "scores.json"
    if not secret_path.is_file() or not scores_path.is_file():
        err = f"Unknown blind session: {args.session}"
        emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
        return 2

    secret_map = read_json(secret_path)
    scores_data = read_json(scores_path)
    schedule: list[list[str]] = secret_map.get("schedule") or []
    slot_map: dict[str, str] = secret_map.get("slot_map") or {}
    purpose = str(secret_map.get("purpose", "feature_ab"))
    passing_threshold = secret_map.get("passing_threshold")

    recorded_by_round = {int(r["round"]): r for r in scores_data.get("rounds", [])}
    missing_rounds = [i for i in range(1, len(schedule) + 1) if i not in recorded_by_round]

    base_scores: list[float] = []
    cand_scores: list[float] = []
    wins = {"baseline": 0, "candidate": 0, "tie": 0}
    first_picks = 0
    second_picks = 0
    non_tie_rounds = 0

    for idx, order in enumerate(schedule, start=1):
        rec = recorded_by_round.get(idx)
        if rec is None:
            continue
        score_by_label = {"A": float(rec["score_a"]), "B": float(rec["score_b"])}
        for label, role in slot_map.items():
            if role == "baseline":
                base_scores.append(score_by_label[label])
            elif role == "candidate":
                cand_scores.append(score_by_label[label])
        winner_label = str(rec["winner"])
        if winner_label == "TIE":
            wins["tie"] += 1
        else:
            non_tie_rounds += 1
            wins[slot_map[winner_label]] += 1
            if winner_label == order[0]:
                first_picks += 1
            elif winner_label == order[1]:
                second_picks += 1

    base_mean = (sum(base_scores) / len(base_scores)) if base_scores else None
    cand_mean = (sum(cand_scores) / len(cand_scores)) if cand_scores else None
    delta = (
        round(cand_mean - base_mean, 4)
        if base_mean is not None and cand_mean is not None
        else None
    )

    position_bias_detected = False
    if not missing_rounds and len(schedule) >= 2 and non_tie_rounds == len(schedule):
        if first_picks == len(schedule) or second_picks == len(schedule):
            position_bias_detected = True

    if missing_rounds or position_bias_detected or base_mean is None or cand_mean is None:
        verdict = "INCONCLUSIVE_BIAS"
    elif cand_mean < base_mean or (
        passing_threshold is not None and cand_mean < float(passing_threshold)
    ):
        verdict = "REGRESS"
    elif purpose == "rule_eval" and cand_mean <= base_mean:
        verdict = "ZERO_LIFT"
    else:
        verdict = "PASS"

    result = {
        "schema_version": SCHEMA_VERSION,
        "session_id": args.session,
        "purpose": purpose,
        "completed_at": utc_iso(),
        "total_rounds": len(schedule),
        "missing_rounds": missing_rounds,
        "baseline_mean": round(base_mean, 4) if base_mean is not None else None,
        "candidate_mean": round(cand_mean, 4) if cand_mean is not None else None,
        "delta": delta,
        "wins": wins,
        "passing_threshold": passing_threshold,
        "position_bias_detected": position_bias_detected,
        "verdict": verdict,
    }
    write_json(session_dir / "result.json", result)

    msg = (
        f"BLIND UNBLIND [{verdict}] session={args.session} (purpose={purpose})\n"
        f"- baseline_mean={result['baseline_mean']}, candidate_mean={result['candidate_mean']}, delta={delta}\n"
        f"- wins={wins}, position_bias_detected={position_bias_detected}, missing_rounds={missing_rounds}"
    )
    emit(args, result, msg)
    return 0 if verdict == "PASS" else 1


def cmd_brake(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    res = evaluate_brakes(project)
    if res.get("status") == "CONFIG_ERROR":
        emit(args, res, f"ERROR: {res.get('error')}")
        return 2
    if res["status"] == "CONTINUE":
        msg = (
            f"BRAKE: CONTINUE (rounds={res['rounds_count']}, "
            f"elapsed={res['elapsed_minutes']}m, cost=${res['total_cost_usd']:.4f})"
        )
        emit(args, res, msg)
        return 0
    esc = res["escalation_template"]
    msg = (
        "BRAKE: STOP_ESCALATE\n"
        + "\n".join(f"- [{t['brake']}] {t['detail']}" for t in res["triggered"])
        + "\n\nEscalation Packet:\n"
        + f"- Problem: {esc['problem']}\n"
        + f"- Options: {esc['options'][0]} | {esc['options'][1]}\n"
        + f"- Recommendation: {esc['recommendation']}\n"
        + f"- Default: {esc['default']}"
    )
    emit(args, res, msg)
    return 1


def cmd_touch(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    contract, _ = load_contract(project)
    state = load_state(project)
    entry = {
        "stage": args.stage,
        "timestamp": utc_iso(),
        "minutes": float(args.minutes),
        "note": args.note or "",
    }
    state["human_touches"].append(entry)
    save_state(project, state)
    count = len(state["human_touches"])
    max_touches = int(((contract or {}).get("budget") or {}).get("max_human_touches", 2))
    over_budget = count > max_touches
    payload = {
        "ok": True,
        "human_touches": count,
        "max_human_touches": max_touches,
        "over_budget": over_budget,
        "entry": entry,
    }
    msg = f"Recorded human touch #{count} (stage={args.stage}, {args.minutes}m)."
    if over_budget:
        msg += f" WARNING: exceeds target max_human_touches={max_touches}."
    emit(args, payload, msg)
    return 0


def cmd_park(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    state = load_state(project)
    entry = {
        "timestamp": utc_iso(),
        "severity": args.severity,
        "note": args.note,
    }
    state["parking_lot"].append(entry)
    save_state(project, state)
    payload = {"ok": True, "count": len(state["parking_lot"]), "entry": entry}
    emit(args, payload, f"Parked [{args.severity}]: {args.note}")
    return 0


def cmd_learn(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    contract, cerr = load_contract(project)
    if contract is None:
        emit(args, {"ok": False, "error": cerr}, f"ERROR: {cerr}")
        return 2

    state = load_state(project)
    key = "acceptance_criteria" if args.kind == "acceptance" else "must_never_happen"
    prefix = "AC" if args.kind == "acceptance" else "MN"
    existing = contract.setdefault(key, [])
    new_id = f"{prefix}-{len(existing) + 1}"
    item = {"id": new_id, "description": args.criterion}
    existing.append(item)
    write_json(smt_paths(project)["contract"], contract)

    learned_entry = {
        "timestamp": utc_iso(),
        "id": new_id,
        "kind": args.kind,
        "criterion": args.criterion,
        "escaped_defect": bool(args.escaped_defect),
    }
    state["learned_criteria"].append(learned_entry)
    if args.escaped_defect:
        state["escaped_defects"].append(learned_entry)
    save_state(project, state)

    payload = {
        "ok": True,
        "added": item,
        "kind": args.kind,
        "escaped_defect": bool(args.escaped_defect),
        "next_step": "Run 'smt.py lock --reapprove' to lock the updated contract for the next cycle.",
    }
    msg = (
        f"Added {new_id} to {key}: {args.criterion}\n"
        f"Next: run 'smt.py lock --reapprove' after human confirmation to lock it for the next cycle."
    )
    emit(args, payload, msg)
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    res = evaluate_checks(project)
    payload = {
        "passed": res["passed"],
        "checks": res["checks"],
        "current_git_head": res["current_git_head"],
        "current_workspace_fingerprint": res["current_workspace_fingerprint"],
    }
    lines = [f"GATE CHECK: {'PASS' if res['passed'] else 'FAIL CLOSED'}"]
    for c in res["checks"]:
        mark = "SKIP" if not c["applicable"] else ("PASS" if c["passed"] else "FAIL")
        lines.append(f"- [{mark}] {c['name']}: {c['detail']}")
    emit(args, payload, "\n".join(lines))
    return 0 if res["passed"] else 1


def _strip_jargon_if_needed(text: str) -> str:
    replacements = [
        (r"\bfail-closed\b", "未核实不放行"),
        (r"\bfault injection\b", "故意埋错自查"),
        (r"\bflag\s*=\s*on\b", "新功能打开"),
        (r"\bflag\s*=\s*off\b", "新功能关闭"),
        (r"\bregression\b", "老功能回访"),
        (r"\bmutation\b", "模拟出错测试"),
        (r"\bsupervisor\b", "独立帮手"),
        (r"\bGATE\b", "核对关"),
        (r"\bACI\b", "自动操作能力"),
        (r"\bSHA\b", "版本指纹"),
        (r"\bABBA\b", "换序复查"),
        (r"\bDoD\b", "收货标准"),
    ]
    out = text
    for pattern, good in replacements:
        out = re.sub(pattern, good, out, flags=re.IGNORECASE)
    return out


def render_everyday_report(
    project: Path,
    res: dict[str, Any],
    state: dict[str, Any],
    lang: str,
) -> str:
    contract = res.get("contract") or {}
    name = str(contract.get("project_name") or "你的小工具")
    all_passed = bool(res.get("passed"))
    parking = state.get("parking_lot") or []
    touches = state.get("human_touches") or []
    rounds = state.get("rounds") or []
    all_runs = [r for r in rounds if isinstance(r, dict)]
    all_cost_runs = load_runs(project)
    total_wall = sum(float(r.get("duration_seconds", 0.0) or 0.0) for r in all_runs)
    total_cost = sum(float(r.get("cost_usd", 0.0) or 0.0) for r in all_cost_runs)
    touch_minutes = sum(float(t.get("minutes", 0.0) or 0.0) for t in touches)
    failed_checks = [c for c in res["checks"] if c["applicable"] and not c["passed"]]
    latest_run = res.get("latest_run")
    latest_mut = res.get("latest_mutation")
    latest_blind = res.get("latest_blind")

    if lang == "en":
        if all_passed and not parking:
            verdict = "Ready to use"
        elif all_passed:
            verdict = "Ready to use, with a couple of small notes to review"
        else:
            verdict = "Not ready yet — please hold off before using"

        lines = [
            f"# One-Page Receipt — {name}",
            "",
            f"**Bottom line:** {verdict}",
            "",
            "## What I tried for you",
        ]
        for ac in contract.get("acceptance_criteria") or []:
            mark = "✅" if all_passed else "⚠️"
            lines.append(f"- {mark} {_strip_jargon_if_needed(str(ac.get('description', '')))}")
        for mn in contract.get("must_never_happen") or []:
            mark = "✅" if all_passed else "⚠️"
            lines.append(f"- {mark} Must never happen: {_strip_jargon_if_needed(str(mn.get('description', '')))}")
        for key in contract.get("common_sense_checks") or []:
            label = COMMON_SENSE_LABELS.get(key, {}).get("en", key.replace("_", " "))
            mark = "✅" if all_passed else "⚠️"
            lines.append(f"- {mark} {label}")
        if latest_mut and latest_mut.get("mutation_killed"):
            lines.append("- ✅ Deliberately planted a mistake to make sure our checker catches real bugs")
        if latest_blind and latest_blind.get("verdict") == "PASS":
            lines.append("- ✅ Had an independent helper with fresh eyes double-check the output")

        lines.extend(["", "## Things to look at (at most 3)"])
        issues: list[str] = []
        if not all_passed:
            for fc in failed_checks[:3]:
                if fc["name"] in ("contract_exists", "contract_lock_intact"):
                    issues.append("The agreed checklist is missing or changed after you approved it — please confirm it again.")
                elif fc["name"] == "latest_run_passed":
                    issues.append("The latest automated tryout hit a problem and did not finish cleanly.")
                elif fc["name"] == "zero_work_guard":
                    issues.append("No real checks actually ran (or some were skipped), so this does not count as finished.")
                elif fc["name"] == "exact_code_state":
                    issues.append("Files were changed after the last tryout — it needs one fresh check.")
                elif fc["name"] == "baseline_passed":
                    issues.append("The comparison run with the previous behavior did not pass cleanly.")
                elif fc["name"] == "mutation_killed":
                    issues.append("When we planted a sample mistake, the checker missed it and needs tightening.")
                elif fc["name"] == "blind_eval_passed":
                    issues.append("The fresh-eyes helper did not give a passing result yet.")
                elif fc["name"] == "supervisor_independent":
                    issues.append("The fresh-eyes helper must be separate from the builder.")
        for note in parking:
            if len(issues) >= 3:
                break
            issues.append(_strip_jargon_if_needed(str(note.get("note", ""))))
        if issues:
            for item in issues[:3]:
                lines.append(f"- ⚠️ {item}")
        else:
            lines.append("- None — everything on your checklist looked good.")

        lines.extend(["", "## What wasn't tested / honest limits"])
        for b in contract.get("boundaries") or ["Only items on the agreed checklist were tested."]:
            lines.append(f"- {_strip_jargon_if_needed(str(b))}")

        effort = f"You stepped in {len(touches)} time(s) (~{touch_minutes:.1f} min) · AI tried {len(all_runs)} round(s) ({total_wall:.1f}s total)"
        if total_cost > 0:
            effort += f" · est. cost ${total_cost:.4f}"
        if latest_run and latest_run.get("tests_total") is not None:
            effort += f" · {latest_run['tests_total']} checks in latest run"
        lines.extend(
            [
                "",
                "## Time & effort",
                f"- {effort}",
                "",
                "## Your decision",
                "- [ ] Looks good, accept it",
                "- [ ] Send it back (tell me: looks off / confusing / wrong result / too slow / missing something)",
                "",
                "**One quick question to make next time smarter:** Was there anything you feel I should have caught, but missed?",
                "",
            ]
        )
        return "\n".join(lines)

    # Chinese everyday receipt
    if all_passed and not parking:
        verdict = "可以用了"
    elif all_passed:
        verdict = "能用，但有几点建议先看一眼"
    else:
        verdict = "先别用，还有关键问题没过"

    lines = [
        f"# 一页收货单 — {name}",
        "",
        f"**一句话结论：** {verdict}",
        "",
        "## 我替你试了这些",
    ]
    for ac in contract.get("acceptance_criteria") or []:
        mark = "✅" if all_passed else "⚠️"
        lines.append(f"- {mark} {_strip_jargon_if_needed(str(ac.get('description', '')))}")
    for mn in contract.get("must_never_happen") or []:
        mark = "✅" if all_passed else "⚠️"
        lines.append(f"- {mark} 绝对不能发生：{_strip_jargon_if_needed(str(mn.get('description', '')))}")
    for key in contract.get("common_sense_checks") or []:
        label = COMMON_SENSE_LABELS.get(key, {}).get("zh", key.replace("_", " "))
        mark = "✅" if all_passed else "⚠️"
        lines.append(f"- {mark} {label}")
    if latest_mut and latest_mut.get("mutation_killed"):
        lines.append("- ✅ 故意埋了一个小错验证过，检查工具确实抓住了")
    if latest_blind and latest_blind.get("verdict") == "PASS":
        lines.append("- ✅ 另请了一位不知内情的独立帮手重新看过一遍，结论通过")

    lines.extend(["", "## 最值得你看的问题（最多 3 个）"])
    issues = []
    if not all_passed:
        for fc in failed_checks[:3]:
            if fc["name"] in ("contract_exists", "contract_lock_intact"):
                issues.append("开场定好的验收清单缺失，或者后来被改过了，需要你重新确认。")
            elif fc["name"] == "latest_run_passed":
                issues.append("最近一次自动试用出错了，还没顺畅跑通。")
            elif fc["name"] == "zero_work_guard":
                issues.append("这一次没有真正执行有效检查（或有跳过项），不能算做完。")
            elif fc["name"] == "exact_code_state":
                issues.append("上次试用完以后文件又动过，需要再重新核对一遍。")
            elif fc["name"] == "baseline_passed":
                issues.append("和旧做法的对照试用还没干净通过。")
            elif fc["name"] == "mutation_killed":
                issues.append("故意塞进去的小错没被抓出来，说明检查太松了。")
            elif fc["name"] == "blind_eval_passed":
                issues.append("独立帮手换着顺序复查后，还没给出通过结论。")
            elif fc["name"] == "supervisor_independent":
                issues.append("独立帮手不能和写代码的模型是同一个。")
    for note in parking:
        if len(issues) >= 3:
            break
        issues.append(_strip_jargon_if_needed(str(note.get("note", ""))))
    if issues:
        for item in issues[:3]:
            lines.append(f"- ⚠️ {item}")
    else:
        lines.append("- 暂时没有——清单上的重点都试过了。")

    lines.extend(["", "## 这次没测到 / 测不了什么"])
    for b in contract.get("boundaries") or ["我只保证按你定的清单查过，清单外的内容需要你留心。"]:
        lines.append(f"- {_strip_jargon_if_needed(str(b))}")

    effort = f"你一共介入了 {len(touches)} 次（约 {touch_minutes:.1f} 分钟）· AI 自己试了 {len(all_runs)} 轮（共 {total_wall:.1f} 秒）"
    if total_cost > 0:
        effort += f" · 记录花费约 ${total_cost:.4f}"
    if latest_run and latest_run.get("tests_total") is not None:
        effort += f" · 最近一轮核对了 {latest_run['tests_total']} 项"
    lines.extend(
        [
            "",
            "## 时间和精力账单",
            f"- {effort}",
            "",
            "## 交给你决定",
            "- [ ] 可以，收货",
            "- [ ] 不行，打回去（点一下哪里不对：不好看 / 不会用 / 结果不对 / 太慢 / 少了某功能）",
            "",
            "**顺便问一句（让下次更省心）：** 这次有没有你觉得它该发现、但漏掉的问题？",
            "",
        ]
    )
    return "\n".join(lines)


def render_engineer_report(
    project: Path,
    res: dict[str, Any],
    state: dict[str, Any],
) -> str:
    contract = res.get("contract") or {}
    lock = res.get("lock") or {}
    lock_hash = (lock.get("files") or {}).get(".smt/contract.json", "unlocked")
    rounds = state.get("rounds") or []
    touches = state.get("human_touches") or []
    parking = state.get("parking_lot") or []
    escaped = state.get("escaped_defects") or []
    all_runs = rounds
    all_cost_runs = load_runs(project)
    total_wall = sum(float(r.get("duration_seconds", 0.0) or 0.0) for r in all_runs)
    total_tokens = sum(int(r.get("tokens_used", 0) or 0) for r in all_cost_runs)
    total_cost = sum(float(r.get("cost_usd", 0.0) or 0.0) for r in all_cost_runs)
    touch_minutes = sum(float(t.get("minutes", 0.0) or 0.0) for t in touches)
    verdict = "PASS" if res["passed"] else "FAIL CLOSED"
    rec = "ACCEPT" if res["passed"] else "REJECT / FIX BEFORE MERGE"

    lines = [
        f"# Convergence Report — {contract.get('project_name', 'Project')}",
        "",
        f"- **Gate Verdict:** `{verdict}`",
        f"- **Recommendation:** **{rec}**",
        f"- **Exact Git SHA:** `{res['current_git_head']}`",
        f"- **Workspace Fingerprint:** `{res['current_workspace_fingerprint']}`",
        f"- **Contract Lock Hash:** `{lock_hash}`",
        "",
        "## Gate Verification",
        "",
        "| Check | Applicable | Status | Detail |",
        "|---|---|---|---|",
    ]
    for c in res["checks"]:
        status = "SKIP" if not c["applicable"] else ("PASS" if c["passed"] else "FAIL")
        lines.append(f"| `{c['name']}` | {c['applicable']} | {status} | {c['detail']} |")

    lines.extend(["", "## Round-by-Round Convergence Trajectory", ""])
    if rounds:
        lines.append("| Round | Run ID | Label | Exit | Checks (P/F/S/T) | Duration | Tokens | Cost | Pass |")
        lines.append("|---:|---|---|---:|---|---:|---:|---:|---|")
        for r in rounds:
            counts = f"{r.get('tests_passed')}/{r.get('tests_failed')}/{r.get('tests_skipped')}/{r.get('tests_total')}"
            lines.append(
                f"| {r.get('round')} | `{r.get('run_id')}` | {r.get('label')} | {r.get('exit_code')} | {counts} | {r.get('duration_seconds')}s | {r.get('tokens_used', 0)} | ${float(r.get('cost_usd', 0.0)):.4f} | {'YES' if r.get('passed') else 'NO'} |"
            )
    else:
        lines.append("_No check/candidate rounds recorded._")

    latest_mut = res.get("latest_mutation")
    latest_blind = res.get("latest_blind")
    if latest_mut or latest_blind:
        lines.extend(["", "## Shift-Left & Blinded Review", ""])
        if latest_mut:
            lines.append(
                f"- **Mutation Kill:** `{latest_mut.get('run_id')}` — killed={latest_mut.get('mutation_killed')}, target=`{latest_mut.get('mutation_target') or 'env/cmd'}`, restored={latest_mut.get('restored')}"
            )
        if latest_blind:
            lines.append(
                f"- **Blinded ABBA Eval:** `{latest_blind.get('session_id')}` — verdict=`{latest_blind.get('verdict')}`, baseline={latest_blind.get('baseline_mean')}, candidate={latest_blind.get('candidate_mean')}, delta={latest_blind.get('delta')}, position_bias={latest_blind.get('position_bias_detected')}"
            )

    lines.extend(
        [
            "",
            "## North-Star & Cost Ledger",
            "",
            f"- `human_touches`: {len(touches)} (target <= {((contract.get('budget') or {}).get('max_human_touches', 2))})",
            f"- `human_minutes`: {touch_minutes:.2f}",
            f"- `rounds`: {len(rounds)}",
            f"- `wall_seconds`: {total_wall:.3f}",
            f"- `tokens_used`: {total_tokens}",
            f"- `cost_usd`: ${total_cost:.4f}",
            f"- `escaped_defects`: {len(escaped)}",
            "",
            "## Residual Risks & Unverified Boundaries",
            "",
        ]
    )
    for b in contract.get("boundaries") or ["None recorded."]:
        lines.append(f"- {b}")

    lines.extend(["", "## Parking Lot (Non-Blocking)", ""])
    if parking:
        for p in parking:
            lines.append(f"- [{p.get('severity', 'low')}] {p.get('note')}")
    else:
        lines.append("- None.")
    lines.append("")
    return "\n".join(lines)


def cmd_report(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    paths = smt_paths(project)
    res = evaluate_checks(project)
    state = load_state(project)
    contract = res.get("contract") or {}
    mode = contract.get("audience_mode", "everyday") if args.mode == "auto" else args.mode
    if mode == "everyday":
        body = render_everyday_report(project, res, state, args.lang)
    else:
        body = render_engineer_report(project, res, state)

    out_path = Path(args.out) if args.out else paths["report"]
    if not out_path.is_absolute():
        out_path = project / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(body, encoding="utf-8")

    payload = {
        "ok": True,
        "mode": mode,
        "lang": args.lang,
        "gate_passed": res["passed"],
        "report_path": str(out_path),
    }
    emit(args, payload, f"Wrote {mode} report to {out_path} (gate_passed={res['passed']}).")
    return 0


def resolve_git_hook_path(project: Path) -> Path | None:
    if not (project / ".git").exists():
        return None
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--git-path", "hooks/pre-commit"],
            cwd=project,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            raw = Path(proc.stdout.strip())
            return raw if raw.is_absolute() else (project / raw)
    except Exception:
        pass
    return project / ".git" / "hooks" / "pre-commit"


def build_hook_block(fallback_script: Path) -> str:
    return "\n".join(
        [
            HOOK_START,
            'SMT_RUNNER=".smt/smt.py"',
            'if [ ! -f "$SMT_RUNNER" ]; then',
            f'  SMT_RUNNER="{fallback_script}"',
            "fi",
            'if [ -f ".smt/contract.json" ]; then',
            '  python3 "$SMT_RUNNER" --project . check || exit 1',
            "fi",
            HOOK_END,
        ]
    )


def cmd_install_hook(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    hook_path = resolve_git_hook_path(project)
    if hook_path is None:
        err = f"Not a git repository: {project}"
        emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
        return 2

    block = build_hook_block(Path(__file__).resolve())
    hook_path.parent.mkdir(parents=True, exist_ok=True)
    if hook_path.exists():
        existing = hook_path.read_text(encoding="utf-8")
        if HOOK_START in existing and HOOK_END in existing:
            if not args.force and not args.append:
                new_text = re.sub(
                    re.escape(HOOK_START) + r".*?" + re.escape(HOOK_END),
                    block,
                    existing,
                    flags=re.DOTALL,
                )
            elif args.force:
                new_text = "#!/usr/bin/env bash\nset -e\n\n" + block + "\n"
            else:
                new_text = existing
        elif args.force:
            new_text = "#!/usr/bin/env bash\nset -e\n\n" + block + "\n"
        elif args.append:
            sep = "" if existing.endswith("\n") else "\n"
            new_text = existing + sep + "\n" + block + "\n"
        else:
            err = f"Existing non-SMT hook found at {hook_path}. Pass --force or --append."
            emit(args, {"ok": False, "error": err}, f"ERROR: {err}")
            return 2
    else:
        new_text = "#!/usr/bin/env bash\nset -e\n\n" + block + "\n"

    hook_path.write_text(new_text, encoding="utf-8")
    st = hook_path.stat()
    hook_path.chmod(st.st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    payload = {"ok": True, "hook_path": str(hook_path)}
    emit(args, payload, f"Installed fail-closed pre-commit hook at {hook_path}.")
    return 0


# ---------------------------------------------------------------------------
# CLI Parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="smt.py",
        description="stop-manual-testing v2 zero-dependency verification engine",
    )
    parser.add_argument(
        "--project",
        default=".",
        help="Target project root directory (default: current directory)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output machine-readable JSON",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # init
    p_init = sub.add_parser("init", help="Initialize .smt/ contract and state")
    p_init.add_argument("--name", default="", help="Project display name")
    p_init.add_argument("--mode", choices=["everyday", "engineer"], default="everyday")
    p_init.add_argument(
        "--preset",
        choices=list(PRESET_COMMON_SENSE.keys()),
        default="custom",
    )
    p_init.add_argument("--automation", choices=["ui-first", "aci"], default=None)
    p_init.add_argument("--check-cmd", default="", help="Default verification command")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing contract.json")
    p_init.add_argument("--no-copy-runner", action="store_true", help="Do not copy smt.py into .smt/")
    p_init.set_defaults(func=cmd_init)

    # lock
    p_lock = sub.add_parser("lock", help="Validate and SHA-256 lock contract & locked files")
    p_lock.add_argument("--reapprove", action="store_true", help="Re-lock after human re-approval")
    p_lock.add_argument("--minutes", type=float, default=3.0, help="Human minutes spent (default: 3.0)")
    p_lock.add_argument("--note", default="", help="Optional approval note")
    p_lock.set_defaults(func=cmd_lock)

    # run
    p_run = sub.add_parser("run", help="Run checks with manifest, zero-work guard, and code-state binding")
    p_run.add_argument("--cmd", default="", help="Command to execute")
    p_run.add_argument("--label", choices=["check", "baseline", "candidate"], default="check")
    p_run.add_argument("--env", action="append", default=[], help="KEY=VAL override (repeatable)")
    p_run.add_argument("--tokens", type=int, default=0, help="Optional token count used this round")
    p_run.add_argument("--cost", type=float, default=0.0, help="Optional USD cost for this round")
    p_run.add_argument("--model", default="", help="Model name used for generation")
    p_run.add_argument("--seed", default="", help="Deterministic seed if applicable")
    p_run.add_argument("--timeout", type=int, default=600, help="Command timeout seconds")
    p_run.set_defaults(func=cmd_run)

    # mutate
    p_mut = sub.add_parser("mutate", help="Verify the verifier by injecting a fault (mutant must be killed)")
    p_mut.add_argument("--cmd", default="", help="Check command to run against injected fault")
    p_mut.add_argument("--env", action="append", default=[], help="Fault env KEY=VAL (repeatable)")
    p_mut.add_argument("--target", default=None, help="File to temporarily mutate in-place")
    p_mut.add_argument("--find", default=None, help="Exact substring to replace")
    p_mut.add_argument("--replace", default=None, help="Replacement string introducing the fault")
    p_mut.add_argument("--all", action="store_true", help="Replace all occurrences instead of requiring uniqueness")
    p_mut.add_argument("--description", default="", help="Short description of planted fault")
    p_mut.add_argument("--timeout", type=int, default=600, help="Command timeout seconds")
    p_mut.set_defaults(func=cmd_mutate)

    # blind
    p_blind = sub.add_parser("blind", help="Blinded ABBA independent review & rule-eval workflow")
    bsub = p_blind.add_subparsers(dest="blind_command", required=True)

    pb_prep = bsub.add_parser("prepare", help="Prepare anonymized ABBA evaluation prompts")
    pb_prep.add_argument("--baseline-file", required=True)
    pb_prep.add_argument("--candidate-file", required=True)
    pb_prep.add_argument("--session", default="")
    pb_prep.add_argument("--repeats", type=int, default=1)
    pb_prep.add_argument("--criteria-file", default="")
    pb_prep.add_argument("--purpose", choices=["feature_ab", "rule_eval"], default="feature_ab")
    pb_prep.set_defaults(func=cmd_blind_prepare)

    pb_rec = bsub.add_parser("record", help="Record judge scores for a blind round")
    pb_rec.add_argument("--session", required=True)
    pb_rec.add_argument("--round", type=int, required=True)
    pb_rec.add_argument("--score-a", type=float, required=True)
    pb_rec.add_argument("--score-b", type=float, required=True)
    pb_rec.add_argument("--winner", choices=["A", "B", "TIE"], required=True)
    pb_rec.add_argument("--judge-model", default="")
    pb_rec.add_argument("--notes", default="")
    pb_rec.set_defaults(func=cmd_blind_record)

    pb_unb = bsub.add_parser("unblind", help="Unblind scores and compute verdict + position bias")
    pb_unb.add_argument("--session", required=True)
    pb_unb.set_defaults(func=cmd_blind_unblind)

    # brake
    p_brake = sub.add_parser("brake", help="Evaluate loop brakes and escalation guard")
    p_brake.set_defaults(func=cmd_brake)

    # touch
    p_touch = sub.add_parser("touch", help="Record a human touch point")
    p_touch.add_argument("--stage", choices=["start_contract", "escalation", "final_review"], required=True)
    p_touch.add_argument("--minutes", type=float, required=True)
    p_touch.add_argument("--note", default="")
    p_touch.set_defaults(func=cmd_touch)

    # park
    p_park = sub.add_parser("park", help="Park a non-blocking observation for the final report")
    p_park.add_argument("--note", required=True)
    p_park.add_argument("--severity", choices=["low", "medium"], default="low")
    p_park.set_defaults(func=cmd_park)

    # learn
    p_learn = sub.add_parser("learn", help="Add a learned criterion (and optional escaped defect) to contract")
    p_learn.add_argument("--criterion", required=True)
    p_learn.add_argument("--kind", choices=["acceptance", "must_never"], default="acceptance")
    p_learn.add_argument("--escaped-defect", action="store_true")
    p_learn.set_defaults(func=cmd_learn)

    # check
    p_check = sub.add_parser("check", help="Fail-closed gate verification across all rules")
    p_check.set_defaults(func=cmd_check)

    # report
    p_rep = sub.add_parser("report", help="Generate everyday receipt or engineer convergence report")
    p_rep.add_argument("--mode", choices=["auto", "everyday", "engineer"], default="auto")
    p_rep.add_argument("--lang", choices=["zh", "en"], default="zh")
    p_rep.add_argument("--out", default="")
    p_rep.set_defaults(func=cmd_report)

    # install-hook
    p_hook = sub.add_parser("install-hook", help="Install fail-closed git pre-commit hook")
    p_hook.add_argument("--force", action="store_true", help="Replace existing pre-commit hook")
    p_hook.add_argument("--append", action="store_true", help="Append SMT gate to existing pre-commit hook")
    p_hook.set_defaults(func=cmd_install_hook)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
