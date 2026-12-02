# Staged rollout plan — the owner executes this

Written 2026-12-02. Nothing in this plan has been executed by the audit. Each
stage has an **entry condition**, a **duration**, **pass criteria** and **abort
criteria** that must be written down *before* the stage starts.

> No review can guarantee profit or eliminate loss. Gaps, slippage,
> commissions, swap and broker behaviour (requotes, partial fills, stop hunting)
> can exceed any modelled risk. Position sizing bounds the loss you *intend*;
> it does not bound the loss the market can deliver.

## Stage 0 — prerequisites (not a trading stage)

1. `docs/PRODUCTION_CHECKLIST.md` items **1, 5, 8** cleared.
2. `docs/OWNER_RUN_LIST.md` §1–§5 executed, results filed under `docs/`.
3. A written record of what "good" means: max daily loss, max trades/day, max
   account drawdown, and the kill-switch procedure.

## Stage 1 — ANALYSIS only, live chart, ≥ 2 weeks

* Configuration: `QSMC_AutoTrader` **not** attached. Indicator only
  (`InpEnableTrading` irrelevant; nothing sends).
* Collect: the decision journal, `[QSMC_SIGNAL_AUDIT]` lines, and the news-state
  lines (`QSMC NEWS [UNAVAILABLE]` / `[BLACKOUT]`).
* **Daily manual review**: for each published CORE signal, write down whether a
  human would have taken it, and why not if not.
* Pass: ≥ 20 signals reviewed; every rejection has a named reason in the log;
  zero `QSMC NEWS [UNAVAILABLE]` lines that went unnoticed.
* Abort: the log cannot explain a published signal.

**Important consequence of finding NS1:** with `InpSniperNewsFilter=true`, CORE
signals require a synchronised calendar. If you see no signals at all, read
`QSMC NEWS [UNAVAILABLE]` first — this is the intended fail-closed behaviour,
not a broken indicator.

## Stage 2 — Strategy Tester, real ticks, realistic costs

* Model: *Every tick based on real ticks*. Spread from the broker, not a fixed
  value. Commission and swap per your contract. Slippage modelled.
* Run (a) the full period, (b) walk-forward with an untouched out-of-sample
  tail, (c) the same run with **spread +50 %**.
* Report: profit factor, expectancy per trade, max drawdown (absolute and %),
  trade count, longest losing streak, and the spread-sensitivity delta.
* **Known limitation, must be stated in the report:** the tester has **no
  calendar feed**. The news filter now blocks in the tester rather than
  pretending there is no news (`nadir2.mq5:45809`). A tester result is therefore
  **not** news-filtered. Do not present it as such.
* Pass: out-of-sample expectancy > 0 after costs, and the spread +50 % case does
  not invert the sign of expectancy.
* Abort: out-of-sample expectancy ≤ 0, or the strategy only survives with the
  original spread.

## Stage 3 — Broker DEMO account, ≥ 4 weeks, minimum lot

* `InpLotMode=QSMC_LOT_FIXED`, `InpFixedLots` = the broker minimum.
* `InpEnableTrading=true`, `InpDryRun=false`. REAL stays off
  (`InpAllowRealTrading=false`) — no action needed, that is the default.
* Compare **fill prices vs. signal prices**: the `slip_points` field in the
  `fill` journal row is the measurement.
* Compare demo fills against the Stage-2 model: if the demo slippage distribution
  is materially worse, the model was optimistic.
* Pass: ≥ 4 weeks, no unconfirmed order, no unprotected position event, no
  duplicate position, demo expectancy within the Stage-2 confidence band.
* Abort: any duplicate position (EX1), any unprotected position, or expectancy
  sign inversion.

## Stage 4 — Live, minimum lot, 0.10–0.25 % risk

Only after the owner **manually** sets, on the live chart:

* `InpAllowRealTrading = true`
* `InpRealAccountConfirm = <the exact login>`
* `InpRealServerConfirm  = <the exact server name>`
* `InpRiskPercent = 0.10`, `InpRealMaxRiskPercent = 0.25`
* `InpRealMaxDailyLossPercent = 1.00`, `InpRealMaxAccountDrawdownPct = 5.00`
* `InpMaxTradesPerDay = 3`, `InpMaxOpenPositions = 1`

Nobody else flips these. The audit does not, and cannot.

* **Hard daily-loss cap**, reviewed manually every day.
* Manual daily review of: signals published, orders sent, fills, slippage,
  news-unavailable events.
* Pass: 4 weeks live with drawdown inside the Stage-0 limits and fill quality
  consistent with Stage 3.
* Abort immediately (set `InpEnableTrading=false`, close manually, re-read the
  journal): daily loss cap hit, any duplicate position, any unprotected
  position, or live-vs-demo fill divergence beyond the Stage-0 threshold.

## Stage 5 — Scale

Scale risk (e.g. 0.10 % → 0.25 %) only after Stage 4 pass criteria are met over
the **whole** four weeks, one step at a time, with the previous step's evidence
filed. Never scale in response to a good week.

## Abort criteria to write down in advance

| Condition | Action |
|---|---|
| Daily loss ≥ cap | `InpEnableTrading=false`, flat by hand, review |
| Account DD ≥ 5 % | Disarm, full review before any re-arm |
| Duplicate position observed | Disarm; this is finding EX1 |
| Position without server SL | The EA already closes it and locks out; disarm anyway |
| Live fill vs demo divergence > threshold | Disarm, re-run Stage 2 with the measured slippage |
| News-unavailable persists > 1 day | Fix the terminal calendar, do not disarm the filter |
