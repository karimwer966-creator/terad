# Changelog

## v6.6.28 — the ranking now knows WHERE an area is, not just how strong it claims to be (2026-12-08)

**Branch:** `arena/71ae3e14-terad` (base `482ca14`, the v6.6.27 merge).<br>
**Why:** the owner asked for the system to act as a strong gold analyser that
finds the strongest **areas of interest**. The audit below is what that question
turned up in the v6.6.27 zone intelligence. The score was arithmetically honest
and told you nothing about the one thing that decides whether a gold level is
worth looking at: *where it sits in the range the market is using.*

### 1. The score could not see location

v6.6.27's 100 points were: strength 30, confluence 20, session 20, HTF
alignment ±12, freshness 10, reach 8. **Every one of those is a fact about the
AREA.** None is a fact about *where the area is*. So a supply band sitting on
the session high and the identical band floating in mid-range scored the same,
and the card could not tell the operator which one it was showing him.

v6.6.28 adds a fourth kind of evidence and folds it into the same single score:

| fact | range | why it matters on gold |
|---|---|---|
| at / near the session extreme, on the side the area trades from | 0 … +10 | a reaction there is a rejection of the range |
| mid-third of the range, touching neither edge | −8 … 0 | "no-man's land": where the why-did-I-take-that trades live |
| price on the VWAP side the area's role agrees with | −6 … +4 | demand below VWAP is discount; demand above it is buying the premium |
| a wick already traded through, a close did not | 0 … +4 | the stop-run has happened; what is left is the reversal |

The term is clamped to −14 … +14, is stated in the breakdown string
(`loc +12 (edge@session high+below VWAP)`), and is what the new card line
(`why: …`) is generated from — the card and the arithmetic cannot disagree.
`InpZoneIntelUseLocation` (default **true**) restores the v6.6.27 score
bit-for-bit when off.

### 2. An unmeasured fact scores zero, never "good"

`ctx.pd_pos` is **−1 = unknown**, not 0.5; the VWAP term needs both VWAP *and*
its deviation; the edge term needs a session range. When none is available the
breakdown says `loc +0 (no range/VWAP)` instead of quietly awarding points.
This is the single rule that keeps a display from becoming a lie, and it is
pinned by the engine self-test (ZNI-35).

### 3. PDH/PDL/PWH/PWL and the session extremes are now harvested

`ZNI_HarvestAreas` accepted only `EQH`/`EQL` — it dropped **every other
liquidity level**, including the prior-day and prior-week extremes the profile
module already publishes and the session extremes. Those are the pools a gold
reversal is actually taken from. All of `PDH/PDL/PWH/PWL/SESS_H/SESS_L/BSL/SSL`
are now read; a high is supply and a low is demand **by role**
(`c.htf_side=(is_low?1:-1)`), and the prior-period four also carry
`ZNI_KIND_PD`, which is a second independent kind rather than a re-count of the
same evidence. A wick-through-close-back-inside (`swept`) is carried through to
the location term.

### 4. A stated floor: reported, not ranked

`InpZoneIntelMinScore` (default **55**; 0 disables) retires an area with the
reason `below the display floor - score N of 100`. It is still visible in the
pass counters — the operator can see that it exists and that the model rejected
it — but it can never be one of the "strongest". The four v6.6.26 thresholds are
unchanged: `TopShown=2`, `MinStrength=35`, `MaxTouches=6`, `MinRoomATR=1.0`.

### 5. What was NOT changed

- `opposing_room_atr` is still filled by `ZNI_FillRoom`, D1–D5 keep their order
  and their numbers, and the module is still **display only** — no buffer, no
  order, no alert, no push (`test_zone_intel_location.py` pins it).
- The engine stays pure: no terminal call, no `_Digits`, no `Print`, no host
  global. Every new fact arrives as a context field.
- The canonical PDH/PDL is read from `g_pmi_loc`, not recomputed, so there is
  still one source for a prior-period price.

### 6. Evidence

- `tools/test_zone_intel_location.py` — new suite: the term is bounded, folded
  into the one score, **says** when location could not be measured, the switch
  restores the old score, the harvest reads the levels it used to drop, the card
  states the reason, the section stays display-only, and the header compiles
  strict with `ZNI_SelfTest` (now **Z1–Z10**) executing.
- `tools/test_zone_intel.py`, the 90-suite sweep, `pinmap --check`,
  `check_repo_layout.py`, `check_release_gate.py` (GO) all green.
- **Still required before this is a fact:** MetaEditor **F7** on the real file,
  and a chart review. The offline gates do not compile MQL5.

## v6.6.27 — the F7 fix: the zone-intelligence block was compiled 12 000 lines too early (2026-12-08)

**Branch:** `arena/42094af4-terad` (base `64e2958`, the v6.6.26 merge).<br>
**Why:** v6.6.26 shipped with 76/76 offline curated checks green, all 88 suites
green and a byte-identical mirror — and MetaEditor answered **F7 with 102 errors
and 31 warnings**. This release is that fix, and it is the reason the offline
gates no longer claim more than they can prove.

### 1. The real cause was one moved block, not 102 bugs

The zone-intelligence section (`ZNI_*`, ~478 lines) sat at **35 108–35 585**,
immediately after `DrawQuantumDashboard()`. It uses `SZniZone`, `SZniCandidate`,
`ZNI_CAPACITY`, `ZNI_MAX_TOP` and `ZNI_KIND_*` — all declared by
`QSMC_ZoneIntel.mqh`, which the host includes at **47 130**. MQL5 reads one
translation unit top to bottom and does not hoist a **type**: the first
`SZniZone` at 35 150 is
`'SZniZone' - unexpected token, probably type is missing?`, and every
`ZNI_*` signature after it loses its return type
(`declaration without type`), which is why `list`, `alive`, `c`, `birth_bar`
and the `ArrayResize` targets were all "undeclared" for the next 230 lines.

`tools/qats_native.py`, `static_check.py`, `mql5_rules.py` and every suite that
"compiled" this file concatenated the include list up front, so the type
existed *early* in the test build and never in F7. The block now lives **after**
the eight tail includes, with forward prototypes for the four functions
`DrawQuantumDashboard()` calls (`ZNI_Update`, `ZNI_AppendRows`,
`ZNI_ProfileValid`, `ZNI_HostSessionIdsAgree`) — the same arrangement
`A2_SelfTest` already used.

### 2. Four genuine defects in the block itself

- `SZniZone g_zni_top[ZNI_MAX_TOP];` → `SZniZone g_zni_top[];`. `ZNI_Rank()`
  `ArrayResize()`s its output; a fixed array cannot be resized (`35240:
  ArrayResize ... lvalue required`).
- `GroupedDashContextText(g_market_direction)` → `...(market_direction)`. That
  global never existed; the dashboard's own local is `market_direction`
  (MetaEditor: `undeclared identifier 'g_market_direction'`).
- The hover tooltip lost its assignment in the one-card merge: `string
  tooltip="";` followed by fourteen `"text"+value+…` **statements**. Nothing was
  ever appended (MetaEditor: `result of expression not used`, ×14). The chain is
  now the initialiser it was always meant to be — so the tooltip surface that
  the one-card contract promised actually exists.
- `ZNI_EraseRetired(const SZniZone &alive[], …)` was defined before the type it
  takes; `ZNI_SelfTest()` was called from `OnInit()` (line 15 901) with no
  prototype and never at all. Both are declared before use now, and the engine's
  self-test plus `ZNI_HostSessionIdsAgree()` run at init.

### 3. The four zone-intelligence inputs moved to the module that reads them

`InpZoneIntelTopShown/MinStrength/MaxTouches/MinRoomATR` were declared in
`QSMC_ChartLayers.mqh` — also a tail include. They now live in
`QSMC_ZoneIntel.mqh`, beside the ranking that reads them; the input dialog still
shows the same four defaults (2 / 35 / 6 / 1.0) and the fingerprint manifest
still hashes 617 entries.

### 4. A new rule, so this class cannot ship again

`tools/mql5_rules.py` gains **D19 decl-order**. It splices the translation unit
the way the MQL preprocessor does (`#include` in place, guards honoured) and
reports any **type, macro or enum member** used before the include that declares
it. Run against the pre-fix tree it reports exactly the F7 family, starting at
line 35 150. Its scope is set by the F7 transcript itself: a name declared later
in the *same* file is not flagged (`SMVPProfile` at 31 250 / 35 945 compiled
silently), only one that arrives from a later `#include`.

`tools/test_f7_2026_12_08.py` (36 checks) replays the four classes: declaration
order, discarded string statements, phantom globals, duplicate/undeclared
inputs, engine purity, and the byte-identical mirror.

### What did not change

Display-only contract intact: `indicator_buffers` 27, `indicator_plots` 7, no
buffer, plot, alert count, gate or execution authority touched; the engine still
opens no object, order or alert. One card, sized from its widest row, no number
truncated.


## v6.6.26 — ZONE INTELLIGENCE and the one-card dashboard (2026-12-08)

**Branch:** `arena/1d748d13-terad` (base `acd0fbd`, v6.6.25).<br>
**Why:** two asks from the operator, both about what the chart *shows*: the
dashboard was **two panels** printed over each other, and zones that had been
invalidated long ago **never left the chart**. This release answers both, and
adds the strongest-area ranking the operator asked for.

**Display / analysis only.** Nothing here opens, gates, sizes or closes a trade.
No buffer, plot, alert count or execution authority changed: `indicator_buffers`
is still 27, `indicator_plots` still 7, and the section calls no trade, alert or
push API (`tools/test_zone_intel.py` asserts both).

### 1. One card, not two

`DrawGroupedSMCDashboard()` is **deleted**. Its rows are appended to the one and
only card, inside `DrawQuantumDashboard()`, under the same paint and
`InpShowAIDashboard` gates. The duplicate came from the second surface's
`if(y+height>chart_h-6) y=8;` fallback, which redrew it on top of the first.

- The card array is `SCN_DASH_MAX_ROWS`, and the operator's row budget is
  applied **last**, after status, grouped and zone rows are all assembled. What
  the budget hides is named once (`... +N more (hover)`) and its full text is in
  the tooltip.
- **No row is ever dropped for width.** The card is measured from its widest row
  and clamped to the room left of the newest candles
  (`room_w = min(chart_w-16, InpDashboardMaxWidthPx)`); the old 430 px / 40 %
  cap and the row-deleting width loop are gone. A number can no longer be cut
  mid-string.
- The retired `CORE_DASH_GRP_*` object family is swept at init, so a chart that
  upgrades in place cannot keep a stale second panel.

### 2. ZONE INTELLIGENCE — ranked reversal areas, dead ones deleted

New module `MQL5/Include/QSMC/QSMC_ZoneIntel.mqh` (pure: no terminal call, no
object, no order, no global — its own self-test executes on a host compiler).
Once per closed bar it harvests the areas the indicator already tracks (ZRE
registry, order blocks, FVGs, the liquidity ledger, the volume profile),
decomposes the ZRE `sources` string into independent kinds, evaluates each area,
**retires the dead ones by rule** and ranks the survivors.

- **Session weights (owner decision):** LDN/NY overlap 100 > London 96 > New
  York 92 > Asia 45 > off-session 30.
- **Score 0-100:** base 30 + confluence 20 (independent kinds) + session 20 +
  HTF alignment ±12 + freshness 10 + reach 8.
- **Death rules, in a fixed order:** invalid → malformed band → no ATR → no role
  → consumed (swept/mitigated) → closed break → exhausted → aged → weak → no
  room. Each sets `dead=true` **and** a reason string.
- **A dead area's box is deleted in the same pass** and leaves the ranking. Not
  hidden, not faded, not kept: the purge walks every `ZNI_A_` object and removes
  whatever the current ranking does not own.
- **Merging:** areas overlapping by ≥ 70 % of the *smaller* band on the same
  side are merged (kinds/sessions/strength unioned) instead of drawn twice —
  fewer, stronger boxes.

### New inputs

`nadir2.mq5` (547 own inputs):

| Input | Default | Effect |
|---|---|---|
| `InpShowZoneIntel` | `true` | rank the strongest reversal areas and delete the dead ones (display only) |
| `InpShowGroupedRows` | `true` | append the grouped SMC rows to the same card |

`MQL5/Include/QSMC/QSMC_ChartLayers.mqh` (next to the layer policy they belong
to; the file is a tail include):

| Input | Default | Effect |
|---|---|---|
| `InpZoneIntelTopShown` | `2` | areas ranked and drawn, clamped to 1-3 |
| `InpZoneIntelMinStrength` | `35` | below this structural strength an area is retired |
| `InpZoneIntelMaxTouches` | `6` | a further closed-bar touch is exhaustion, not strength |
| `InpZoneIntelMinRoomATR` | `1.0` | an opposing barrier closer than this retires the area |

### Carried note — AUD-08 (replay diagnostics, unchanged)

`nadir2.mq5` still carries the AUD-08 comment and the two write-only replay
flags (`g_replay_equivalence_ok`, `g_replay_audit_status`). They are **recorded
here, not changed**: the audit (docs/QSMC_AUDIT_2026-11-25.md AUD-08) found them
dead state with no displayed verdict, and deleting them would alter executable
text without a demonstrated correctness benefit. Nothing reads them, so the
release note says so instead of leaving an operator to find the comment and
wonder.

### Other changes

- Version triple v6.6.25 → **v6.6.26** / `"6.626"` across every shipped program,
  the `[QSMC_ARB]` banner and the ArbiterTest harness (one-version rule).
- `QSMC_ChartLayers.mqh`: `ZNI_A_` classified as `SECONDARY` (a ranked area is a
  level, not a dashboard row); self-test check **QCL-17** added.
- Include graph 34 → **35 headers** (edges unchanged at 54; the new header
  includes nothing). Input fingerprint 611 → **617** entries.
- `ObjectCreate(` sites 16 → **17** (one, for the ranked bands). `ChartRedraw()`
  unchanged at 3.
- Release gate `G2` now lists `QSMC_ZoneIntel.mqh` and `QSMC_OpportunityFunnel.mqh`
  in the documented layout (the latter was already shipped but unlisted).
- Dead code removed while wiring: `ZNI_RoomToOpposing()` (an unwired stub),
  `ZNI_RoomToOpposing`'s host wrapper and `GroupedDashMarketDirection()` (the
  second panel's direction helper, unused once the panel was merged). G3 is
  clean.
- `docs/INPUTS_REFERENCE.md` regenerated (941 inputs across 16 files);
  `presets/nadir2_PRODUCTION_XAUUSD.set` regenerated with the two new switches.

### Verification

`tools/test_zone_intel.py` (new, in the curated gate) compiles and **executes**
the engine's 33 self-test checks on a host C++17 compiler, lints it against the
MQL5 dialect rules, then audits the host wiring (order of harvest → rank → erase
→ draw → purge, the deletion predicate, and the absence of any trade/alert API).
Full offline gate: **75/75 PASS**. Not MetaEditor: F7 and a chart review on a
demo account are still the operator's step.


## v6.6.25 — missed-trade fixes (2026-11-27)

**Branch:** `arena/b7726771-terad` (Arena fixes the branch name; the requested
`fix/structure-rearm-continuation` is disclosed as a deviation in the PR).<br>
**Base:** `4bba08e` (v6.6.24).<br>
**Why:** the 2026-11-27 XAUUSD M15 Asia rally (3562–3570 range, vertical leg to ~3684) produced
no CORE signal. Root causes and evidence: [`docs/MISSED_TRADE_2026-11-27_HYPOTHESES.md`](docs/MISSED_TRADE_2026-11-27_HYPOTHESES.md).

**Every new switch defaults OFF. With all of them OFF the signal path behaves exactly as
v6.6.24** (buffers 0–25, journal, SigLog CSV, causal fingerprint, refusal/purge paths) —
proved bar by bar against the frozen v6.6.24 body by `tools/test_missed_trade_fixes_native.py`.

*That equivalence covers the signal path only.* Three later fixes refuse work **without any
switch to turn them off**, so "all switches OFF" is no longer the same as "behaves as v6.6.24":
AUD-06 and the sizing-input check refuse the **attach** with `INIT_PARAMETERS_INCORRECT`, and
AUD-07 refuses the **arbitration feed** at runtime. All ten shipped presets pass the two
attach checks — measured — so nothing that loaded before stops loading; what changed is that a
hand-edited value the EA used to rewrite silently now stops the attach and says why. See
*Repair round merged after the release* below.

### New inputs — `nadir2.mq5` (group *v6.6.25 MISSED-TRADE FIXES*)

| Input | Default | Fix | Effect when ON |
|---|---|---|---|
| `InpRearmStructureAfterBreak` | `false` | B | after a break, re-arm a provisional reference = highest high / lowest low of the K closed bars after it; a confirmed fractal replaces it |
| `InpRearmStructureBars` | `5` | B | K (clamped to ≥ 2) |
| `InpAllowContinuationChain` | `false` | C | sweep-less CONTINUATION chain: with-trend BOS + displacement leg (impulse body ≥ `InpDisplacementATR` × ATR) bound to an unmitigated OB/FVG + H1 bias agreeing as of the BOS close |
| `InpSweepToStructureMaxBarsContinuation` | `12` | C | max bars from the continuation leg origin to the BOS (`InpSweepToStructureMaxBars` untouched) |
| `InpTargetLiquidityAware` | `false` | D | top-down TP1 = nearest liquidity pool / swing / ATR multiple that pays `InpTopDownMinRR`; WEAK only with H1 bias + Asia/London + RR1 ≥ `InpWeakSignalMinRR` |
| `InpWarmupWaitHTFData` | `false` | E | defer CORE (log `[WARMUP]`, class `WARMUP`) until the Sniper HTF buffers are ready, then re-evaluate the closed bar |
| `InpLogCompactBarLine` | `false` | G | one `[BAR]` diagnostic line per closed bar |

### New inputs — `MQL5/Experts/QSMC_AutoTrader.mq5`

| Input | Default | Fix | Effect when ON |
|---|---|---|---|
| `InpPinIdleOnMismatch` | `false` | F(a) | stay attached but idle on a non-pinned timeframe; one 300-s rate-limited warning naming the required timeframe; resume on the pinned timeframe |
| `InpKeepStateOnChartChange` | `false` | F(b) | keep seen-keys and ladder memory on deinit reason 3 (chart change) |
| `InpLogTradeEvents` | `false` | F(c) | `TRADE_EVENT` line per account deal (any magic) and per own request: BUY/SELL, symbol, volume, price, SL, TP, comment, magic, owner, retcode |

### Other changes

- Export buffer **26** (`indicator_buffers` 26 → 27): CORE chain kind, 0 = none / switch OFF,
  1 = REVERSAL, 2 = CONTINUATION. Buffers 0–25 unchanged.
- Version triple v6.6.24 → **v6.6.25** / `"6.625"` across every shipped program and the
  `[QSMC_ARB]` banner (one-version rule, `check_repo_layout.py` L6 / release gate G1).
- Presets regenerated / extended with the new keys at their defaults; input-fingerprint
  manifest regenerated (610 inputs).
- `tools/test_missed_trade_fixes_native.py` (+ frozen `tools/fixtures/v6624_DetectStructure.mqh`):
  host-compiled real MQL5 bodies — B OFF ≡ v6.6.24 bar by bar, B ON incremental ≡ full, C leg
  helpers without lookahead, D target picker.
- Suites that pin counts / versions / literal line numbers were moved to the new values
  (buffers 27, inputs 612 / 71, version v6.6.25, re-anchored citations); no assertion was removed.

### Review fixes merged into the same release (`aa09275`, `9025e8e`, `287289c`, AUD-05)

These are behaviour changes, so they are listed even though they add no new input.

| Fix | What changed for the operator |
|---|---|
| AUD-03 | The 12-point `[QSMC_ENTRY_REVIEW]` checklist is a **gate**, not a print option. `RunEntryReview()` always runs and its verdict decides the order; `InpPrintEntryReview` now controls only whether the twelve lines are written to the Experts log. Before this fix, turning the input off also disabled the review. |
| AUD-04 | `QER_SpreadOk()` compares the spread as a real number of points. The old `(int)spread_points<=cap_points` truncated first, so a 20.9-point spread passed a 20-point cap. A non-finite or negative spread now fails closed, and `cap_points<=0` disables the absolute cap instead of vetoing every order. |
| AUD-05 | The data-freshness guard fails **closed**. When `SymbolInfoTick()` returns false the terminal holds no tick for the symbol, so the feed's age is unknown; the guard had no `else` and such a symbol fell through to the order send. It is now refused like a stale tick, with the cause in the journal line. |
| Input validation | The seven new inputs are validated in `OnInit()` and rejected by name (`nadir2.mq5:15335`), so a bad value cannot reach the signal path silently. |
| H1 bias cache | `H1StructureBiasAsOf()` caches only answers computed from data that was present (a true `NEUTRAL` 0 included); a `NO_DATA` 0 is not cached and is retried. |
| Docs | [`docs/SIGNAL_VISIBILITY_DIAGNOSIS.md`](docs/SIGNAL_VISIBILITY_DIAGNOSIS.md) records the seven threshold relaxations and what each one is load-bearing for. [`docs/QSMC_V6.6.25_F7_AND_TESTER_HANDOFF.md`](docs/QSMC_V6.6.25_F7_AND_TESTER_HANDOFF.md) is the F7 / Strategy Tester plan. `test_tool_reference_integrity.py` now fails on a `docs/` citation that points at a file that does not exist. |

### Repair round merged after the release (PR #90, `ee262b9`)

Twenty-seven commits landed on this release after it was cut. Most are documents and gates, but
**three change behaviour**, and none of the three is behind a switch:

| Fix | What changed for the operator |
|---|---|
| AUD-06 | `OnInit()` refuses the attach when `InpSessionStartHour` / `InpSessionEndHour` is outside `0..23` (`QSMC_AutoTrader.mq5:4523`–`4540`). Before this a window no hour could satisfy returned `INIT_SUCCEEDED` and then refused every signal for the whole session with no cause line. Wrap over midnight (`22 -> 6`) and `Start == End` (filter OFF) both stay legal. |
| AUD-07 | `QSMC_RootCreate()` reports `Ready()` for an existing root instead of a bare `true`, and destroys the root when `Init()` fails so the next attempt starts clean (`QSMC_Root.mqh:1118`–`1134`). The host no longer discards the verdict (`nadir2.mq5:15276`) and the arbiter feed refuses a root that is allocated but not ready (`nadir2.mq5:15107`). Arbitration is analytical, so signals and buffers are unaffected. |
| Sizing inputs | `InpWeakRiskMultiplier` / `InpModerateRiskMultiplier` / `InpStrongRiskMultiplier` are refused outside `0.00`…`1.00` and `InpMaxAggregateRiskPercent` outside `0.00`…`HardMaxAggregateRiskPercent()` (`QSMC_AutoTrader.mq5:4548`–`4582`). Each was previously clamped at use, so `InpWeakRiskMultiplier = 3` sized a WEAK signal like a STRONG one and the only trace was `risk_mult=1.00` in a per-signal line. The bounds are the enforcement's own numbers, so **no size changed**; `0.00` stays legal for all four. |

All ten presets in `presets/` still load — measured against both attach checks. The REAL
profile's `InpRealMaxRiskPercent` / `InpRealMaxAggregateRiskPercent` are **still** clamp-at-use
only; see [`docs/EA_RISK_INPUTS.md`](docs/EA_RISK_INPUTS.md) §5.

The rest of the round is evidence, not behaviour: [`docs/F7_CHECKLIST.md`](docs/F7_CHECKLIST.md)
and [`docs/F7_RESULTS_TEMPLATE.md`](docs/F7_RESULTS_TEMPLATE.md) are the F7 / Tester plan and its
answer sheet; [`docs/BUFFER_CONTRACT.md`](docs/BUFFER_CONTRACT.md),
[`docs/SEVEN_THRESHOLDS_2026-11-27.md`](docs/SEVEN_THRESHOLDS_2026-11-27.md),
[`docs/EA_RISK_INPUTS.md`](docs/EA_RISK_INPUTS.md),
[`docs/INPUTS_REFERENCE.md`](docs/INPUTS_REFERENCE.md) (generated, 934 rows) and
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) are new, each with a gate that fails when the
document and the source disagree. Six suites were added, twenty-two that were green but unrun
were wired into `qsmc-verify.yml`, and the pin-drift suites were promoted to blocking.

### Not done here

MetaEditor F7, the Strategy Tester and a replay of the real 2026-11-27 bars were not available
in this environment; the tester plan is in the hypotheses report. No RR floor, risk control or
`availability_time` rule was changed.

---

# Changelog — Confirmation Engine Phase 2

**Date:** 2026-11-25<br>
**Branch:** `arena/13d1250e-terad` (Arena fixed the branch name; the requested `feature/confirmation-engine` is disclosed as a deviation in the PR).<br>
**Base:** `ea298c9` after the committed Phase 1 audit `8f51623`.<br>
**Version:** additive on QSMC v6.6.24; no host indicator, production EA, preset, include-layer, input-fingerprint, or REAL-authorization version is changed.

## 1. What changed

- Added `AUDIT.md` (Phase 1, committed) and this `DESIGN.md` / `CHANGELOG.md` pair. Root documentation is limited to these three files; reports live under `docs/` and are indexed in `docs/INDEX.md`.
- Added the optional additive EA `MQL5/Experts/QSMC_ConfirmationEngine.mq5`. It reads chart objects/tooltips directly, keeps a canonical zone registry, scores eight components, logs `CE|key=value` lines and a 42-column CSV, renders a top-three `Comment()` panel and computes a plan. `MQL5/Experts/QSMC_AutoTrader.mq5`, `nadir2.mq5`, the 34-header include layer, presets and REAL authorization are unchanged.
- Added host-only native verification: `tools/confirmation_native.py`, `tools/qats_sim/qsmc_ce_shim.h`, `tools/qats_sim/qsmc_ce_driver.inc`, `tools/qats_sim/qsmc_ce_replay.inc` and M1/partial-close support in `tools/qats_sim/mql5_shim.h`. The strict C++17 build and selftest are **not** MetaEditor F7, **not** Strategy Tester and **not** a live demo.
- Added replay/backtest deliverables: `tools/confirmation_replay.py`, `tools/test_confirmation_replay.py`, `docs/CONFIRMATION_ENGINE_REPLAY_2026-11-25.md`, `docs/confirmation_replay_2026-11-25.csv`, `tools/confirmation_backtest.py`, `tools/test_confirmation_backtest.py` and `docs/CONFIRMATION_ENGINE_TEST_BACKTEST_2026-11-25.md`.
- Added `tools/test_confirmation_engine.py`, a named G4 by-name exception plus **G9** in `tools/check_release_gate.py`, a separate CE unit in `tools/mql5_rules.py`, and the four new offline contracts in `.github/workflows/qsmc-verify.yml`.
- Tightened the new EA after review: `OnInit()` refuses REAL and CONTEST accounts, and `CE_ManagePositions()` short-circuits before any `PositionModify` / `PositionClosePartial` while dry-run is ON or live orders are OFF. No shipped setting enables live trading.

## 2. Shipping safety defaults

| Switch | Default | Contract |
|---|---|---|
| `InpDryRun` | `true` | demo/dry-run is ON; `CE_PlaceOrder()` returns `DRY_RUN` without an order |
| `InpAllowLiveOrders` | `false` | explicit executor arming switch stays OFF |
| `InpAllowRealTrading` | `false` | REAL is always refused; no REAL confirmation is shipped |
| `InpMasterEnable` | `true` | evaluation/logging can run while the executor is disarmed |
| `InpKillSwitch` | `false` | operator can stop entries without deleting zones |
| `InpUseAIAgent` | `false` | optional local-file opinion is off by default |
| `InpRiskPercent` | `0.25` | below the documented 0.50% risk ceiling |
| `InpMaxDailyLossPercent` | `0.50` | below the documented 2.00% daily-loss ceiling |

G9 pins these defaults, the REAL/CONTEST init refusal, the account/per-order REAL re-check, the early dry-run guard for position management, bounded risk, no `WebRequest`, no martingale and the named G4 exception. A REAL account is not a supported runtime for this engine.

## 3. New input surface (55 inputs)

The table is derived from the `input` declarations in `MQL5/Experts/QSMC_ConfirmationEngine.mq5`; the source remains the authority.

| Input | Type | Default | Purpose |
|---|---|---|---|
| `InpMasterEnable` | `bool` | `true` | master evaluation switch |
| `InpDryRun` | `bool` | `true` | demo/dry-run default ON |
| `InpAllowLiveOrders` | `bool` | `false` | explicit opt-in for orders |
| `InpAllowRealTrading` | `bool` | `false` | REAL is always refused |
| `InpKillSwitch` | `bool` | `false` | operator kill switch |
| `InpMagic` | `int` | `20261125` | order magic |
| `InpDeviationPoints` | `int` | `20` | CTrade deviation |
| `InpTradeComment` | `string` | `"CE"` | order comment |
| `InpMaxOrderRetries` | `int` | `2` | transient retcode retries |
| `InpUseLimitOrders` | `bool` | `true` | retest uses limit orders |
| `InpBrokerUtcOffsetWinterMinutes` | `int` | `120` | server = UTC + winter |
| `InpBrokerUtcOffsetSummerMinutes` | `int` | `180` | server = UTC + summer |
| `InpBrokerUsesEuDst` | `bool` | `true` | EU DST broker offset |
| `InpRequireSessionPermission` | `bool` | `true` | session entry permission |
| `InpAllowAsiaEntries` | `bool` | `false` | Asia entries |
| `InpAllowOffPeakEntries` | `bool` | `false` | off-peak entries |
| `InpTierA` | `int` | `75` | full risk at or above |
| `InpTierB` | `int` | `55` | reduced risk at or above |
| `InpMinHtfPoints` | `int` | `3` | HTF component floor |
| `InpTierBRiskScale` | `double` | `0.50` | B-tier risk scale |
| `InpHtfCounterRiskScale` | `double` | `0.60` | counter-H4 risk scale |
| `InpRiskPercent` | `double` | `0.25` | equity risk per trade |
| `InpMinLots` | `double` | `0.01` | minimum lots |
| `InpMaxLots` | `double` | `1.00` | maximum lots |
| `InpLotStep` | `double` | `0.01` | lot step |
| `InpMinStopPoints` | `int` | `20` | minimum stop points |
| `InpAtrBuffer` | `double` | `0.30` | SL ATR buffer |
| `InpInvalidationATR` | `double` | `1.00` | invalidation beyond zone |
| `InpTpRRMultiple` | `double` | `2.00` | final TP in R |
| `InpPartialTpFraction` | `double` | `0.50` | partial close fraction |
| `InpBreakEvenAtR` | `double` | `1.00` | trail to BE after 1R |
| `InpMinRRAtFill` | `double` | `1.20` | minimum RR at fill |
| `InpMaxSpreadPoints` | `double` | `60.0` | maximum spread points |
| `InpAtrPercentileLow` | `double` | `20.0` | ATR percentile low |
| `InpAtrPercentileHigh` | `double` | `80.0` | ATR percentile high |
| `InpAtrPeriod` | `int` | `14` | ATR period |
| `InpAtrPercentileLookback` | `int` | `100` | ATR percentile window |
| `InpHtfLookbackBars` | `int` | `50` | H1/H4 bias lookback |
| `InpLiquidityLookbackBars` | `int` | `50` | opposing liquidity lookback |
| `InpProfileLookbackBars` | `int` | `50` | volume profile lookback |
| `InpMaxZoneAgeHours` | `int` | `48` | zone lifecycle TTL |
| `InpEntryMode` | `int` | `0` | 0 retest, 1 momentum, 2 reversal |
| `InpRetestEntryPercent` | `double` | `50.0` | 0 edge, 50 midpoint |
| `InpMaxChaseATR` | `double` | `1.50` | momentum max chase |
| `InpUseAIAgent` | `bool` | `false` | optional opinion component |
| `InpAIFile` | `string` | `"QSMC\\ai_opinion.json"` | opinion JSON |
| `InpAITimeoutMs` | `int` | `250` | file-read deadline |
| `InpAIMaxAgeSec` | `int` | `60` | opinion max age |
| `InpMaxDailyLossPercent` | `double` | `0.50` | hard daily loss lock |
| `InpMaxConcurrentTrades` | `int` | `1` | hard max positions |
| `InpMaxTradesPerDay` | `int` | `3` | hard daily trade cap |
| `InpCooldownMinutes` | `int` | `60` | minutes after any entry |
| `InpCsvLog` | `bool` | `true` | structured CSV |
| `InpCsvFile` | `string` | `"QSMC\\confirmation_evaluations.csv"` | — |
| `InpRegistryFile` | `string` | `"QSMC\\confirmation_registry.txt"` | — |

## 4. Behavioural contract

- Parses both user-described `Z|BUY|<epoch>` / `Z|SELL|<epoch>` object names and current `QSVP_ZN_B*/S*` chart objects with `Z|...` tooltip/setup IDs.
- Keeps zones alive across Asia, London, New York, off-peak and UTC day boundaries. Sessions affect score and entry permission, not existence.
- `TESTED_MITIGATED` is a second-reaction state, not a rejection; `EXPIRED`/`INVALIDATED` are terminal states.
- H1/H4 bias contributes score and reduces size for counter-H4 plans; it is not a rigid directional veto. The only HTF floor is `InpMinHtfPoints` on the HTF component itself.
- Optional AI opinion requires `direction`, `confidence`, `reasons`, `invalidation`, `as_of`; disabled, missing, timed-out, malformed, stale and direction-mismatch cases fall back. A valid opinion adds at most 5 of 100 points and never loosens account/session/RR gates.
- Score, state, parser, UTC/DST and risk layers are replayable from the native harness. Every evaluation emits a structured log line, a 42-column CSV row and a panel update.
- Transient order retcodes can be retried with unchanged size only after explicit operator arming; a refused plan never burns a zone.

## 5. Verification and limits

Offline: `tools/confirmation_native.py` (strict host build + selftest), `tools/test_confirmation_engine.py`, `tools/confirmation_replay.py --check`, `tools/test_confirmation_replay.py`, `tools/confirmation_backtest.py --check`, `tools/test_confirmation_backtest.py`, `tools/check_release_gate.py` (G9), `tools/mql5_rules.py`, `tools/static_check.py`, layout, preset, include-graph and QATS/QSVP native regression suites.

Not performed here: MetaEditor/MT5/wine are unavailable, so there is no F7 compile, no Strategy Tester result, no broker-latency measurement and no live or demo MT5 run. The 3-month report is a deterministic synthetic M1 surrogate with a written operator plan; it is not broker tick data and not evidence of profitability.

## 6. Assumptions carried to the PR

- Broker winter offset is ambiguous: configured UTC+2 vs owner-observed UTC+1; both are configurable and the replay uses the shipped UTC+2 / EU-DST UTC+3 default.
- No runtime Experts log, trial CSV, `.set`, exact account type, broker symbol suffix or tick data was supplied.
- No AI endpoint, API key or structured opinion schema sample was supplied; the optional opinion is a bounded local JSON file.
- `Z|...` is currently a tooltip/setup ID, not the chart object name; the engine parses both forms rather than renaming shipped objects.
- No AutoTrader consumption of QSVP objects existed before this additive engine; the legacy CORE-buffer execution path is deliberately untouched.
- No approval was inferred for AUD-03/AUD-04/AUD-05 or other behaviour-changing patches to production execution logic.
