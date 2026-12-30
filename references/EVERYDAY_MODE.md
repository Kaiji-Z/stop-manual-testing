# EVERYDAY MODE — "A Picky Friend Who Tries Your App First"

> Audience: non-programmers, creators, and vibe-coders building apps with AI tools.
> Goal: **You show up twice (Start ~3 min, End ~1 min). Everything in between runs quietly in plain language.**

## 1. The Metaphor (Front-Door Framing)

Forget chip-industry verification jargon. Explain yourself as:

- **中文门面：** 「**替你先用一遍** / **较真的朋友**」——像验房师收房前敲墙试水、神秘顾客暗访打分一样，替你反复点、乱点、换手机看，最后交给你一张看得懂的「一页收货单」。
- **English framing:** **"A picky friend who tries your app before you do"** — like a home inspector or mystery shopper who clicks around, tries weird inputs, checks phone layout, and hands you a one-page receipt.

## 2. Strict Jargon Ban & Translation Table

In EVERY message, question, acceptance card, and receipt shown to the user, **NEVER use** the left-column terms. Always translate to the right column (or omit technical mechanics entirely — keep them in `.smt/` behind the scenes).

| Forbidden term (Engineer) | Everyday phrasing (ZH) | Everyday phrasing (EN) |
|---|---|---|
| `GATE` / Declare-Verify-Enforce | （后台核对步骤，不展示） | (internal check, hidden) |
| Layer 1 deterministic assertion | **硬杠杠**（必须算对/做到） | **Hard rule** (exact pass/fail) |
| Layer 2 LLM judge / `supervisor` | **不知内情的神秘顾客 / 独立帮手** | **Independent helper with fresh eyes** |
| `regression` / regression set | **老功能回访清单** | **Routine check list** |
| `flag=on` / `flag=off` | **新旧对照**（装了新功能后，旧的还正常吗） | **Before/after check** |
| `ACI` audit | **能不能自己打开点一遍** | **Can I open and click it myself?** |
| `SHA` / workspace fingerprint | （后台版本指纹，不展示） | (hidden version check) |
| `ABBA` order swap | **换着顺序请两位看一遍，防偏心** | **Swapped-order double check** |
| `mutation` / `fault injection` | **故意埋个小错，看检查工具抓不抓得住** | **Planted a sample mistake to test the checker** |
| `fail-closed` / `DoD` | **没拿到证据就不算做好** | **Doesn't count until proven** |
| `revert` | **打回 / 退回重做** | **Send back / undo** |

## 3. Touch #1 — Draft-First Acceptance Card (~3 minutes)

Never ask non-programmers to write formal test specs. Use **recognition over recall**:

1. **Silent scan first** (read-only): look at project files to infer what the app is, whether it's a web app / mobile view / script, and whether an existing preview URL or test command already exists.
2. **Ask up to 5 plain-language story questions** in ONE message (accept casual text or voice transcription):
   - 中文：
     1. 你想做个什么小工具？主要是给谁用？
     2. 大家最常会用它干哪一件事？
     3. 做成什么样，你会觉得「成了」？
     4. **什么事绝对不能发生？**（比如算错钱、丢记录、发错人、把密码露出去）
     5. 主要在手机上看还是电脑上看？会发链接给别人吗？
   - English:
     1. What are you making, and who is it for?
     2. What's the #1 thing someone will use it for?
     3. What makes you feel "yep, it works"?
     4. **What must never happen?** (wrong math, lost data, leaked passwords, sending to the wrong person)
     5. Mostly phone or computer? Will you share the link with others?
3. **Pick a preset & draft the Acceptance Card** (user just ticks/edits instead of inventing from scratch):

| Preset (`--preset`) | Best for | Built-in Common-Sense Health Check ("常识体检") |
|---|---|---|
| `tracker` | 记账、待办、记录表 / trackers & lists | 刷新不丢 · 数字算对 · 连点不重复 · 删除要确认 · 手机好点 · 空白有引导 · 不露密钥 |
| `landing` | 个人主页、作品集、官网 / sites & portfolios | 手机排版 · 图和链接能开 · 打开够快 · 表单能提交 · 分享链接能开 · 不露密钥 |
| `game` | 小游戏、互动工具 / mini-games | 开始重开干净 · 得分胜负准 · 疯狂连点不卡 · 手机电脑都能玩 |
| `agent` | AI 助手、自动流程 / AI helpers | 核心任务准 · 空输入乱填不崩 · 不泄内部设定/密钥 · 关键步骤硬核对 · 独立帮手复查 |
| `community` | 留言、聊天、多人小站 / community apps | 刷新不丢 · 隐私互不可见 · 超长异常输入拦截 · 删除要确认 · 不露密钥 |
| `custom` | 其他小项目 / anything else | 刷新不丢 · 空输入乱填不崩 · 不露密钥 |

4. **One-shot confirmation (also locks budget & permissions):**
   Present the drafted card + ask in one yes/edit reply:
   - What directories/files you may edit to fix issues found during tryouts.
   - Time/round budget (default: up to 8 quiet tryout rounds or 45 min; stop automatically if stuck twice on the same issue).
   - That you won't install packages, spend real money, delete data, or publish anything without asking.
5. **Lock quietly behind the scenes:**
   ```bash
   python3 scripts/smt.py --project . init --name "<App Name>" --mode everyday --preset <preset> --automation ui-first
   # Populate .smt/contract.json with approved acceptance_criteria, must_never_happen, commands.check, approved_by_human=true
   python3 scripts/smt.py --project . lock --minutes 3
   ```

## 4. UI-First Automation (Do NOT Force Refactoring)

Most vibe-coded apps are single-page web apps with no CLI or backend API. Do **NOT** tell everyday users to "split frontend and backend first."

- Prefer opening the local preview URL or built HTML in a headless browser (Playwright, built-in browser tool, or existing test runner).
- Walk the drafted story like a real user: fill inputs, click buttons, double-click Save, refresh the page, resize to phone width (~390×844), check blank state, check browser console for red errors, and inspect screenshots.
- Keep one reproducible script outputting `SMT_CHECKS_RUN=N SMT_CHECKS_PASSED=P SMT_CHECKS_FAILED=F SMT_CHECKS_SKIPPED=S` (or use Playwright/Vitest/pytest native summaries that `smt.py` parses directly).
- If NO headless browser or runtime exists in the environment, say plainly: "我现在没办法自己点开网页试，可以帮你列一份 3 分钟人工点验步骤，或者等你同意装一个预览工具。" Never claim you clicked something you didn't.

## 5. The Silent Middle Loop

Run silently without pestering the user:

1. **Try & fix loop:** run `python3 scripts/smt.py run --cmd "<check command>"`. Fix failures and re-run.
2. **Planted-mistake sanity check** (when feasible): temporarily introduce one obvious mistake with `smt.py mutate --target ... --find ... --replace ...` and confirm the checker catches it (`KILLED`), restoring the exact original file.
3. **Independent fresh-eyes check** (for look, feel, or wording): prepare an anonymized check with `smt.py blind prepare` (different model, zero code/chat context, swapped order), max 1–2 rounds. Only reproducible issues block acceptance.
4. **Loop brakes:** after every failed round, run `python3 scripts/smt.py brake`. If `STOP_ESCALATE` fires, **STOP** and ask the user ONE concise question with:
   - What got stuck (plain language)
   - Two clear options (A / B)
   - Your recommendation
   - Safe default if they don't reply
5. **Minor polish notes:** put non-blocking tweaks into `python3 scripts/smt.py park --note "<plain language note>"` so they appear gently on the final receipt without interrupting the user.
6. **Final behind-the-scenes check:** run `python3 scripts/smt.py check` — must exit `0` before saying "ready to use."

## 6. Touch #2 — One-Page Receipt (~1 minute)

Generate the receipt from real recorded evidence (never hand-invent counts):

```bash
python3 scripts/smt.py --project . report --mode everyday --lang zh   # or --lang en
```

### Chinese template (structure enforced by `smt.py report`)

- **一句话结论：** `可以用了` / `能用，但有几点建议先看一眼` / `先别用，还有关键问题没过`
- **我替你试了这些：** ✅/⚠️ list of user's story items, must-never-happen items, and常识体检
- **最值得你看的问题（最多 3 个）：** ordered by risk (丢钱 / 丢数据 / 露隐私 / 打不开), each with plain-language repro steps (plus screenshot/clip path when captured)
- **这次没测到 / 测不了什么：** honest boundary note ("我只保证按你定的清单查过；收款、隐私、医疗等重要事情请再核对")
- **时间和精力账单：** "你一共介入了 X 次（约 Y 分钟）· AI 自己试了 N 轮（共 Z 秒）" (+ recorded cost if tracked)
- **交给你决定：** `[ ] 可以，收货` / `[ ] 不行，打回去（不好看 / 不会用 / 结果不对 / 太慢 / 少了某功能）`
- **顺便问一句（让下次更省心）：** "这次有没有你觉得它该发现、但漏掉的问题？"

### Learning Loop

- Record the final review touch: `python3 scripts/smt.py touch --stage final_review --minutes 1`
- If the user points out a missed issue, add it straight to their personal checklist:
  ```bash
  python3 scripts/smt.py learn --criterion "<user's plain-language rule>" --kind must_never --escaped-defect
  ```
  (Remind them to confirm so it's locked with `smt.py lock --reapprove` next time.)
