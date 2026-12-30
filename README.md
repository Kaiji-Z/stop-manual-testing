# stop-manual-testing

> **Stop manually testing what AI builds. Show up twice — once at the start (~3 min) to approve a checklist, once at the end (~1 min) to read a one-page receipt. Everything in between is verified mechanically, not by goodwill.**
>
> **[中文](#中文版) · English**

---

# English

A skill + zero-dependency mechanical verification engine (`scripts/smt.py`) designed around one North Star: **minimize human involvement in testing to ≤ 2 touches per change** — whether you are a non-programmer vibe-coding a personal app or an engineer building an AI agent pipeline.

```
[ Touch #1 · ~3 min ]            [ Silent Closed Loop ]             [ Touch #2 · ~1 min ]
Story / Start Contract   ───▶    Locked checks · Run · Fix    ───▶  One-Page Receipt /
(Draft Card + Budget)            Plant-bug check · Blinded A/B      Convergence Report
                                 Loop brakes · Fail-closed gate     Accept / Send Back
                                                                    + 1-line Learning Loop
```

## Two Front Doors — Pick What Fits You

| Who you are | How to start | What you see |
|---|---|---|
| **Everyday vibe-coder** (Lovable, Bolt, v0, Replit, Cursor, ChatGPT, Claude) | Copy-paste [`QUICKSTART_PROMPT.md`](QUICKSTART_PROMPT.md) — zero install — or load the skill and say **"check my app for me"** | Plain-language Acceptance Card, built-in common-sense checks, zero jargon, One-Page Receipt. See [`examples/family-grocery-tracker.md`](examples/family-grocery-tracker.md). |
| **Engineer / AI-agent builder** (Claude Code, Codex, Cursor, ZCode, CI) | Install the skill + say **"start diagnosis"** (or **"diagnose only"**) | Local `VERIFICATION.md` + `AGENTS.md`, `.smt/smt.py` fail-closed engine, eval-tool wiring, mutation kill, blinded ABBA review, git pre-commit hook. |

## Install (Full Skill + Mechanical Engine)

```bash
git clone https://github.com/Kaiji-Z/stop-manual-testing.git
cp -r stop-manual-testing ~/.agents/skills/stop-manual-testing
# (or copy into a single repo's .agents/skills/)
```

Zero third-party dependencies. `scripts/smt.py` uses Python 3.10+ standard library only and is automatically copied into each project's `.smt/smt.py` during `init`.

Don't want to install anything? Open [`QUICKSTART_PROMPT.md`](QUICKSTART_PROMPT.md) and paste the prompt directly into your AI coding tool.

## Why v2 Works (What Changed from Prose-Only v1)

v1 relied on an agent self-declaring `GATE` steps in text. A determined model could still skip steps, weaken tests, or keep spinning. v2 applies a core engineering principle: **skills hold only durable judgment; mechanical rules live in code.**

| Mechanism | What `scripts/smt.py` enforces |
|---|---|
| **One-Shot Start Contract** | Eliminates v1's 3 mid-flow stops. Human approves criteria, boundaries, and budget once (`smt.py lock`). |
| **Anti-Tamper Contract Lock** | SHA-256 hashes `.smt/contract.json` + `locked_files`. Any silent edit to criteria or tests fails closed (`smt.py check`). |
| **No Self-Judging** | Rejects `judge_model == generator_model` in both `lock` and `blind record`. Clean-context judge prompts strip identity leaks (`flag=on/off`, `baseline`, `candidate`, filenames). |
| **Zero-Work & Skip Guard** | Parses `pytest`, `unittest`, `jest`, `vitest`, `playwright`, `node --test`, `go test`, TAP, and `SMT_CHECKS_RUN`. Exiting 0 with 0 executed checks or disallowed skips fails closed. |
| **Exact Code-State Binding** | Ties every run to `git rev-parse HEAD` + deterministic workspace fingerprint. Modifying code after passing invalidates the gate. |
| **Verify the Verifier (`mutate`)** | Plants a fault (env flag or temporary in-place edit restored byte-for-byte in `finally:`). If tests still pass, the mutant **SURVIVED** and the gate blocks. |
| **Blinded ABBA Review (`blind`)** | Randomizes A/B labels, swaps order (A-B / B-A) to detect position bias, and flags `ZERO_LIFT` on `--purpose rule_eval` so useless rules get deleted. |
| **Loop Brakes (`brake`)** | Automatically triggers `STOP_ESCALATE` on `max_rounds`, plateaued failures, duplicate failure signatures, wall-time cap, or cost cap — with a structured Problem / Options / Recommendation / Default packet. |
| **UI-First Track (No Forced Refactor)** | Everyday web apps don't get rejected for lacking a CLI/API; headless browser checks satisfy Track B directly. |
| **Fail-Closed Pre-Commit Hook** | `smt.py install-hook` blocks `git commit` until `smt.py check` exits `0`. |
| **Evidence-Bound Receipts & Cost Ledger** | `smt.py report` renders zero-jargon Everyday Receipts or Engineer Convergence Reports showing real `human_touches`, `human_minutes`, rounds, wall time, tokens, cost, and honest boundaries. |
| **1-Line Learning Loop** | `smt.py learn` captures any defect the human caught after review (`escaped_defects`) straight into the contract for next time. |

## Quick CLI Reference

```bash
# 1. Initialize & lock (Touch #1)
python3 scripts/smt.py --project . init --name "my-app" --mode everyday --preset tracker
python3 scripts/smt.py --project . lock --minutes 3

# 2. Run checks, plant a fault, check brakes (Silent Loop)
python3 scripts/smt.py --project . run --cmd "pytest -q tests/regression"
python3 scripts/smt.py --project . mutate --target src/calc.py --find "a + b" --replace "a - b"
python3 scripts/smt.py --project . brake

# 3. Optional blinded ABBA review (feature A/B or rule ablation)
python3 scripts/smt.py --project . blind prepare --baseline-file old.txt --candidate-file new.txt --purpose rule_eval
python3 scripts/smt.py --project . blind record --session <id> --round 1 --score-a 8 --score-b 6 --winner A --judge-model other-model
python3 scripts/smt.py --project . blind unblind --session <id>

# 4. Fail-closed gate, hook & receipt (Touch #2)
python3 scripts/smt.py --project . check
python3 scripts/smt.py --project . install-hook
python3 scripts/smt.py --project . report --mode auto --lang zh
python3 scripts/smt.py --project . touch --stage final_review --minutes 1
python3 scripts/smt.py --project . learn --criterion "Block negative prices" --kind must_never --escaped-defect
```

## Run the Engine's Own Tests

```bash
python3 -m unittest discover -s tests -v
```

## File Structure

```
stop-manual-testing/
├── SKILL.md                         # Thin entry point (durable judgment, ≤ 2 human touches)
├── QUICKSTART_PROMPT.md             # Zero-install copy-paste prompts (ZH + EN)
├── README.md                        # This file (bilingual)
├── LICENSE                          # MIT
├── scripts/
│   └── smt.py                       # Zero-dependency mechanical verification engine (Python 3.10+)
├── references/
│   ├── EVERYDAY_MODE.md             # Plain-language vibe-coder workflow & jargon ban
│   ├── VERIFICATION.md              # Engineering protocol v2.0 (template/instance)
│   └── ENGINEER_PATTERNS.md         # Eval wiring, mutate, blinded ABBA, hooks/CI, scale
├── templates/
│   ├── contract.example.json        # Example v2.0 contract
│   └── pre-commit.sh                # Reference fail-closed git pre-commit hook
├── examples/
│   └── family-grocery-tracker.md    # End-to-end Everyday Mode walkthrough
└── tests/
    └── test_smt.py                  # Stdlib unittest suite (14 tests)
```

## Honest Limits & Notes

- **The commonly cited "~90% of time spent manually testing" is a practitioner estimate**, not a controlled benchmark. Measure your own before/after using `smt.py`'s `human_touches`, `human_minutes`, `tokens_used`, `cost_usd`, and `escaped_defects`.
- **Copy-paste mode vs. engine mode:** `QUICKSTART_PROMPT.md` relies on prompt discipline only. Real enforcement requires running `scripts/smt.py` (plus `install-hook` and CI).
- **Not a replacement for existing test frameworks.** Orchestrates `pytest`, `unittest`, `jest`, `vitest`, `playwright`, `DeepEval`, `LangSmith`, `go test`, and custom scripts.
- **Not a guarantee of bug-free software.** Every report states honest boundaries ("what was *not* tested"). High-stakes apps (payments, medical, legal, sensitive privacy) still require domain/security review.
- **Template vs. instance:** keep the global skill directory generic; project-specific state lives in each project's `.smt/`, `VERIFICATION.md`, and `AGENTS.md`.

## Design Rationale & References

- **Verifier's Law** — Jason Wei (July 2025): [Asymmetry of verification and verifier's law](https://www.jasonwei.net/blog/asymmetry-of-verification-and-verifiers-law). AI progresses fastest where verification is cheap and reliable.
- **Mechanical Enforcement, Shift Left & Blinded Skill Evals** — inspired by Lauren Tan (@poteto)'s [Grok Build workflow](https://x.com/poteto/status/2137749795133354178): keep skills short and judgment-focused; enforce mechanics in code/types/tests; plant bugs that must be killed; blind-split builder and reviewer; eval every skill edit behind blinded A/B; add cost transparency and escaped-defect tracking (addressing the sharpest critiques from the comment thread).
- **30 Years of Chip-Industry Verification** — assertion / coverage / scoreboard methodology where verification protects against expensive failures.
- **Agent-Computer Interface (ACI)** — Yang et al., NeurIPS 2024: [SWE-agent (arXiv 2405.15793)](https://arxiv.org/abs/2405.15793).
- **Visible Checklist Pattern** — wharsojo: [The Visible Checklist Pattern](https://dev.to/wharsojo/the-visible-checklist-pattern-enforcing-multi-step-pipeline-compliance-in-llm-agents-j30) (used as fallback when `smt.py` cannot run).
- **Progressive disclosure in agent instructions** — [arXiv 2602.11988](https://arxiv.org/html/2602.11988v1), [HumanLayer](https://www.humanlayer.dev/blog/writing-a-good-claude-md), [AI Hero](https://www.aihero.dev/a-complete-guide-to-agents-md).

## License

MIT

---
---

# 中文版

> **[English](#english) · 中文**

一个围绕**单一北极星目标**设计的 skill + 零依赖机械验证引擎（`scripts/smt.py`）：**把人从测试中尽量抽离，每次改动人最多只出现 2 次——开头 3 分钟定验收卡，结尾 1 分钟看收货单，中间全靠机器核验，不靠 AI 自觉。** 无论你是用 vibe coding 做小工具的普通人，还是做 AI agent 系统的工程师，都能直接用。

```
【第 1 次出现 · 约 3 分钟】        【中间静默闭环】                  【第 2 次出现 · 约 1 分钟】
讲需求 / 开场契约          ───▶   锁定清单 · 自动试用 · 修 bug  ───▶ 一页收货单 / 收敛报告
（草稿验收卡 + 预算）              故意埋错自查 · 独立盲测换序       收货 / 打回
                                   死循环刹车 · 未核实不放行         + 一句话进化清单
```

## 两种入口，按需选择

| 你是谁 | 怎么开始 | 你会看到什么 |
|---|---|---|
| **普通人 / vibe coding 创作者**（Lovable / Bolt / v0 / Replit / Cursor / ChatGPT / Claude） | 直接复制 [`QUICKSTART_PROMPT.md`](QUICKSTART_PROMPT.md)（零安装），或加载 skill 后说 **「替我先用一遍」 / 「帮我验收」** | 大白话验收卡、内置常识体检、零黑话、一页收货单。完整示例见 [`examples/family-grocery-tracker.md`](examples/family-grocery-tracker.md)。 |
| **工程师 / AI agent 开发者**（Claude Code / Codex / Cursor / ZCode / CI） | 安装 skill 后说 **「开始诊断」**（只想只读审计可说 **「diagnose only」**） | 本地 `VERIFICATION.md` + `AGENTS.md`、`.smt/smt.py` 引擎、评测工具接入、埋错验证、盲测 ABBA、git 提交拦截钩子。 |

## 安装（完整 Skill + 机械引擎）

```bash
git clone https://github.com/Kaiji-Z/stop-manual-testing.git
cp -r stop-manual-testing ~/.agents/skills/stop-manual-testing
# （或放进单个仓库的 .agents/skills/）
```

零第三方依赖。`scripts/smt.py` 只用 Python 3.10+ 标准库，初始化时会自动复制到项目的 `.smt/smt.py`。

不想装任何东西？直接打开 [`QUICKSTART_PROMPT.md`](QUICKSTART_PROMPT.md)，把提示词粘进你正在用的 AI 编程工具就行。

## v2 核心升级（从“文字约定”到“代码卡死”）

v1 靠 agent 在文字里自报 `GATE`，想跳过、改考卷、死循环时仍拦不住。v2 贯彻同一条工程原则：**skill 只放长期判断，机械规则住进代码。**

| 机制 | `scripts/smt.py` 真正帮你卡住的事 |
|---|---|
| **一次性开场契约** | 合并 v1 中段 3 次打扰。人开场一次性确认清单、边界和预算（`smt.py lock`）。 |
| **防篡改锁定** | SHA-256 锁定 `.smt/contract.json` 与 `locked_files`。偷改验收标准或测试文件直接拒绝放行。 |
| **严禁自审** | `lock` 和 `blind record` 都会拒绝 `judge_model == generator_model`；盲测 prompt 自动剥离 `flag=on/off`、`baseline`、`candidate` 和文件名。 |
| **零工作与跳过守卫** | 原生解析 `pytest`、`unittest`、`jest`、`vitest`、`playwright`、`node --test`、`go test`、TAP 与 `SMT_CHECKS_RUN`。跑了 0 项或存在不允许的跳过项直接判失败。 |
| **精确版本绑定** | 每次运行绑定 `git rev-parse HEAD` 和项目文件指纹；测试通过后只要又改了代码，门禁立刻失效。 |
| **验证验证者（`mutate`）** | 故意埋错（环境变量或临时改文件，`finally:` 里字节级还原）。如果测试抓不住（`SURVIVED`），直接拦下。 |
| **盲测换序复查（`blind`）** | 随机分配 A/B，按 A-B / B-A 换序自动识别位置偏心；`--purpose rule_eval` 下无提升判 `ZERO_LIFT`，帮你在迭代规则时删掉废规则。 |
| **死循环刹车（`brake`）** | 达到轮数上限、连续没进展、同一报错重复两次、超时或超预算时立刻 `STOP_ESCALATE`，并生成「问题 / 两个选项 / 建议 / 默认做法」卡片。 |
| **UI 优先轨道（不强迫重构）** | 普通人的单页网页没有 CLI/API 也能直接走浏览器点验，不被判 P0 拒之门外。 |
| **Git 提交硬门禁** | `smt.py install-hook` 安装 pre-commit 钩子，`smt.py check` 不返回 `0` 不让提交。 |
| **证据绑定收货单与成本账单** | `smt.py report` 生成零黑话收货单或工程师收敛报告，如实列出人工介入次数/分钟、轮数、耗时、token、花费与未测边界。 |
| **一句话进化闭环** | `smt.py learn` 把你终审发现的漏网问题记进 `escaped_defects` 和个人验收卡，下次自动防住。 |

## 常用命令速查

```bash
# 1. 初始化并锁定（第 1 次人工触点）
python3 scripts/smt.py --project . init --name "买菜记账" --mode everyday --preset tracker
python3 scripts/smt.py --project . lock --minutes 3

# 2. 跑检查、故意埋错验证、检查刹车（静默闭环）
python3 scripts/smt.py --project . run --cmd "pytest -q tests/regression"
python3 scripts/smt.py --project . mutate --target src/calc.py --find "a + b" --replace "a - b"
python3 scripts/smt.py --project . brake

# 3. 可选盲测换序复查（新旧对照或规则消融）
python3 scripts/smt.py --project . blind prepare --baseline-file old.txt --candidate-file new.txt --purpose rule_eval
python3 scripts/smt.py --project . blind record --session <id> --round 1 --score-a 8 --score-b 6 --winner A --judge-model other-model
python3 scripts/smt.py --project . blind unblind --session <id>

# 4. 硬门禁校验、提交钩子与收货单（第 2 次人工触点）
python3 scripts/smt.py --project . check
python3 scripts/smt.py --project . install-hook
python3 scripts/smt.py --project . report --mode auto --lang zh
python3 scripts/smt.py --project . touch --stage final_review --minutes 1
python3 scripts/smt.py --project . learn --criterion "拦截负数金额" --kind must_never --escaped-defect
```

## 运行引擎自测

```bash
python3 -m unittest discover -s tests -v
```

## 文件结构

```
stop-manual-testing/
├── SKILL.md                         # 薄入口（核心判断原则，≤ 2 次人工触点）
├── QUICKSTART_PROMPT.md             # 零安装复制粘贴提示词（中英双语）
├── README.md                        # 本文件（双语）
├── LICENSE                          # MIT
├── scripts/
│   └── smt.py                       # 零依赖机械验证引擎（Python 3.10+）
├── references/
│   ├── EVERYDAY_MODE.md             # 普通人模式操作手册（大白话 + 黑话禁用表）
│   ├── VERIFICATION.md              # 工程协议 v2.0（模板/实例分离）
│   └── ENGINEER_PATTERNS.md         # 评测工具接入、埋错、盲测 ABBA、CI/钩子、多 agent 扩展
├── templates/
│   ├── contract.example.json        # v2.0 契约示例
│   └── pre-commit.sh                # 参考 pre-commit 拦截脚本
├── examples/
│   └── family-grocery-tracker.md    # 「家庭买菜记账」全流程示例
└── tests/
    └── test_smt.py                  # 标准库单元测试（14 个用例）
```

## 诚实边界与说明

- **「约 90% 开发时间花在手动测试」是经验估计**，不是严格实验结论。建议用 `smt.py` 记录你自己的 `human_touches`、`human_minutes`、`tokens_used`、`cost_usd` 和 `escaped_defects` 做前后对照。
- **提示词版 vs 引擎版**：`QUICKSTART_PROMPT.md` 零门槛，但靠模型自觉遵守提示词；真正硬拦截要靠 `scripts/smt.py`（配合 `install-hook` 与 CI）。
- **不替代现有测试框架**：直接编排 `pytest`、`unittest`、`jest`、`vitest`、`playwright`、`DeepEval`、`LangSmith`、`go test` 与自定义脚本。
- **不承诺零 bug**：每份收货单/报告都会诚实写出「这次没测到 / 测不了什么」。涉及真实收款、医疗、法律、高敏隐私的项目仍需专业复核。
- **模板与实例分离**：全局 skill 目录永远保持通用；项目状态只放在项目自己的 `.smt/`、`VERIFICATION.md` 和 `AGENTS.md` 里。

## 设计原理与参考

- **Verifier's Law（验证者定律）** — Jason Wei（2025 年 7 月）：[Asymmetry of verification and verifier's law](https://www.jasonwei.net/blog/asymmetry-of-verification-and-verifiers-law)。
- **机械约束、质量左移与 skill 盲测 A/B** — 汲取自 Lauren Tan（@poteto）公开分享的 [Grok Build 工作流](https://x.com/poteto/status/2137749795133354178)：skill 只留短判断、机械规则放进代码/测试、埋错必死、构建与评审盲测分离、每次改规则做盲测 A/B；并针对评论区最尖锐的质疑补上了成本账单、意图锁定与逃逸缺陷跟踪。
- **芯片行业 30 年验证先例** — assertion / coverage / scoreboard 工程方法论。
- **Agent-Computer Interface (ACI)** — Yang et al., NeurIPS 2024：[SWE-agent (arXiv 2405.15793)](https://arxiv.org/abs/2405.15793)。
- **Visible Checklist Pattern** — wharsojo：[The Visible Checklist Pattern](https://dev.to/wharsojo/the-visible-checklist-pattern-enforcing-multi-step-pipeline-compliance-in-llm-agents-j30)（无 Python 3.10+ 时的降级方案）。
- **指令渐进式披露** — [arXiv 2602.11988](https://arxiv.org/html/2602.11988v1)、[HumanLayer](https://www.humanlayer.dev/blog/writing-a-good-claude-md)、[AI Hero](https://www.aihero.dev/a-complete-guide-to-agents-md)。

## 开源协议

MIT
