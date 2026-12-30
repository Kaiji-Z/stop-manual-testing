# Walkthrough Example: Family Grocery Tracker (家庭买菜记账)

An end-to-end Everyday Mode example showing how a non-programmer stays out of the middle of testing — **2 touches total (~4 minutes)** — while `scripts/smt.py` enforces real mechanical checks behind the scenes.

---

## Setup

The user built a single-page web app with an AI coding tool and loads `stop-manual-testing`.

- **User:** "我做了一个家庭买菜记账小程序，想给我妈也能用。你能替我先用一遍吗？"
- **Agent** silently scans the repo (finds `index.html`, `app.js`, `styles.css`, no test framework, local preview possible), switches to **Everyday Mode**, and avoids all technical jargon.

---

## Touch #1 — Story & Draft Acceptance Card (~3 minutes)

**Agent asks 5 short questions in one message:**
1. 主要是给谁用？（你和妈妈）
2. 最常会用它干哪件事？（买完菜随手记一笔钱、看今天/本月一共花了多少）
3. 做到什么样算「成了」？（记一笔 35.8 元，刷新页面还在，总数对）
4. 什么事绝对不能发生？（算错钱、重复记两笔、误删整月记录、把账单发给别人）
5. 主要在手机上看还是电脑上看？会发链接给别人吗？（主要手机上用，不公开）

**User answers casually (even via voice note):**
> "就我和我妈手机上用，最怕算错钱或者点两下记重复，字别太小她老花眼。删记录最好先问一句。"

**Agent drafts the Acceptance Card (recognition over recall — user just ticks/edits):**

- ✅ 记一笔 35.8 元的菜钱，刷新或关掉重开后，这笔钱和总数还在
- ✅ 连续记几笔带小数的菜钱（如 12.1 + 23.7），合计刚好是 35.8，不会变成 35.800000000004
- ✅ 连点两次「保存」，只记一笔
- ✅ 手机窄屏下字够大、按钮好点，不用放大屏幕
- ✅ 刚打开一条记录都没有时，会提示「先记第一笔吧」
- ✅ 绝对不能发生：金额算错、丢记录、没有二次确认就删掉记录、页面里暴露密码或密钥
- 范围与上限：只允许改当前项目页面代码；最多自己试 8 轮；不安装新东西、不对外发布

**User replies:** "对，就这样，开始吧。" *(Touch #1 complete — ~3 min.)*

---

<details>
<summary>Behind the scenes (hidden from the user): the silent mechanically-gated loop</summary>

1. Agent runs `python3 scripts/smt.py --project . init --name "家庭买菜记账" --mode everyday --preset tracker --automation ui-first`.
2. Writes approved criteria into `.smt/contract.json` (`approved_by_human: true`) and runs `python3 scripts/smt.py --project . lock --minutes 3`.
3. Builds a headless browser check script covering every story item + mobile width (390×844) + double-click + refresh + decimal math + delete confirmation + empty state + secret scan, printing `SMT_CHECKS_RUN=8 SMT_CHECKS_PASSED=...`.
4. **Round 1** (`smt.py run`): catches **3 real bugs**:
   - `12.1 + 23.7` renders `35.800000000000004` (floating-point bug)
   - Double-clicking Save within 150ms inserts **2 identical rows**
   - Save button height on 390px phone screen is only `28px` (hard to tap)
5. Agent fixes all 3 bugs (integer-cent math, disable button while saving, 48px touch target).
6. **Round 2** (`smt.py run`): `8/8` checks pass (`exit 0`, zero skipped).
7. **Planted-mistake check** (`smt.py mutate`): temporarily flips `cents + itemCents` to `cents - itemCents` in `app.js` → checker exits `1` (`KILLED`), exact original `app.js` restored automatically.
8. **Fresh-eyes check** (`smt.py blind`): anonymized phone screenshots reviewed in clean context by a different model (swapped order) — confirms text is readable for older eyes; flags one minor polish note ("空状态提示语气可以更暖一点") which is parked via `smt.py park`.
9. **Final gate** (`smt.py check`): exits `0` (contract intact, workspace matches exact tested code, 8 checks executed, zero skipped).
10. Generates receipt via `smt.py report --mode everyday --lang zh`.

</details>

---

## Touch #2 — One-Page Receipt (~1 minute)

```markdown
# 一页收货单 — 家庭买菜记账

**一句话结论：** 能用，但有几点建议先看一眼

## 我替你试了这些
- ✅ 记一笔 35.8 元的菜钱，刷新或关掉重开后，这笔钱和总数还在
- ✅ 连续记几笔带小数的菜钱（如 12.1 + 23.7），合计刚好是 35.8
- ✅ 连点两次「保存」，只记一笔
- ✅ 手机窄屏下字够大、按钮好点，不用放大屏幕
- ✅ 刚打开是空白时，会引导第一步怎么用
- ✅ 绝对不能发生：金额算错、丢记录、没有二次确认就删掉记录
- ✅ 故意埋了一个小错验证过，检查工具确实抓住了
- ✅ 另请了一位不知内情的独立帮手重新看过一遍，结论通过

## 最值得你看的问题（最多 3 个）
- ⚠️ 空状态提示现在写的是「暂无数据」，对妈妈来说可以更亲切一点（比如「今天还没记账，点下面记第一笔」）

## 这次没测到 / 测不了什么
- 这里只检查约定清单里的内容；真实收款、法律合规、医疗或隐私安全风险需要额外请专业人士核对。
- 没有在真正的微信内置浏览器和老人手机真机上点过（只在模拟手机屏幕里试过）。

## 时间和精力账单
- 你一共介入了 1 次（约 3.0 分钟）· AI 自己试了 2 轮（共 18.4 秒）· 最近一轮核对了 8 项

## 交给你决定
- [ ] 可以，收货
- [ ] 不行，打回去（点一下哪里不对：不好看 / 不会用 / 结果不对 / 太慢 / 少了某功能）

**顺便问一句（让下次更省心）：** 这次有没有你觉得它该发现、但漏掉的问题？
```

**User replies:** "可以收货！哦对，妈妈喜欢打汉字金额或者不小心输了负数，下次帮我把负数也拦一下。" *(Touch #2 complete — ~1 min.)*

**Agent logs Touch #2 & learns automatically:**
```bash
python3 scripts/smt.py --project . touch --stage final_review --minutes 1
python3 scripts/smt.py --project . learn --criterion "输入负数金额时要拦截并提示，不许算进总账" --kind must_never --escaped-defect
```
Next time the user adds a feature, "拦截负数金额" is already waiting on their Acceptance Card.
