# Production-readiness checklist — personal use

Date 2026-12-02. Every row states **how it was checked** and **who must check
it**. Nothing here is a guarantee of profit; it is a list of things that must be
*known* before money is at risk.

Legend: **HOST** = verified in this environment · **PENDING** = needs a
terminal/broker/owner · **FAIL** = known unmet.

| # | Item | Status | Evidence / what is missing |
|---|---|---|---|
| 1 | Zero compile errors **and** zero warnings in MetaEditor | **PENDING** | No MetaEditor/Wine here. `tools/static_check.py`, `tools/check_include_graph.py` and `mql5_rules.py` pass, but they are not a compiler. Owner: `OWNER_RUN_LIST.md` §1. |
| 2 | Pure safety/selftest suite passes in an isolated terminal | **PENDING** | `QSMC_Selftest.mqh` (1 341 lines) and `Scripts/QSMC_ResetGuards.mq5` exist; running them needs a terminal. |
| 3 | Input validation rejects every invalid combination | **HOST partial** | `OnInit` rejects bad risk ordering, `InpMaxSignalAgeBars/InpMaxOpenPositions/InpPollSeconds < 1`, session hours outside 0..23, non-positive magic, empty indicator name. **Gap:** `InpMinStopPoints > InpMaxStopPoints` is not rejected. |
| 4 | No look-ahead: prefix-only replay reproduces identical signals | **HOST partial** | Closed-bar-only is structural: the scan loop starts at `shift>=1` (`QSMC_AutoTrader.mq5:3335`). `tools/confirmation_replay.py` + `tools/test_confirmation_replay.py` exercise the confirmation engine on prefix data. The indicator's full recalculation path is **PENDING** a tester replay. |
| 5 | Execution path audit: sole send boundary identified and fully gated | **HOST** | Sends at `QSMC_AutoTrader.mq5:2988/2990` only, after `TradeEnvBlock` ×2, 12-condition review, `OpenCount`, stale-feed, connection and session gates. `tools/check_release_gate.py` G4 proves the QSMC layer contains no trade API. **Caveat:** two other EAs in the tree (`QuantumAutonomousTradingSystem.mq5`, `QSMC_ConfirmationEngine.mq5`) *can* trade and are excluded from G4 by name — they must not be attached to a production chart. |
| 6 | Lot sizing verified against the broker contract on the real symbol/suffix | **PENDING** | Arithmetic is `OrderCalcProfit`-measured and steps **down** to fit (`:1593-1630`), never up (`:990`). Verifying it against `SYMBOL_VOLUME_STEP/MIN/MAX` and the gold contract needs the broker. |
| 7 | News/session/rollover filters verified, including calendar-unavailable | **HOST (news, decision) / PENDING (terminal)** | The calendar-unavailable case now **blocks** (finding NS1, `tools/test_news_failclosed.py`). Terminal calendar behaviour and session-hour timezone (finding NS2, server time vs the "GMT" comment) are **PENDING**. Rollover is not modelled at all. |
| 8 | Restart/disconnect recovery: no duplicate order, no orphan position, state restored or entries blocked | **PENDING — known risk** | State (day baseline, trades-today, seen keys) is persisted via `GlobalVariable*` scoped by login+magic+symbol. **Finding EX1 is open:** the post-send position-resolve window is ~150 ms, and a transient send retcode is deliberately re-queued, so a slow position list can permit a duplicate. Must be tested on a latency-injected demo before live. |
| 9 | Daily-loss/drawdown limits survive restart and day rollover | **HOST partial** | `QSMC_ExecutionRules.mqh` day-index / floor / HWM arithmetic is executed by `tools/test_execution_rules.py`. Persistence uses terminal globals. Restart and rollover on a live terminal: **PENDING**. |
| 10 | Logging sufficient to reconstruct every decision and every order | **HOST partial** | `[QSMC_SIGNAL_AUDIT]`, `[QSMC_ENTRY_REVIEW]`, `JournalOrder(order_sent)` written **before** the send (`:2983`), `JournalOrder(fill)`, and `UNCONFIRMED`/emergency lines. Gaps: no `OrderCheck` result (EX2), and trade-event logging is off by default (`InpLogTradeEvents=false`). |
| 11 | Kill switch: documented way to stop new entries instantly | **HOST** | `InpEnableTrading=false` → `HandleSignal` returns before any send (`:2893`), printed as `INERT`. A running EA still manages open positions (BE/trail/partials) — that is deliberate. `InpDryRun=true` prints instead of sending. |
| 12 | Resource usage over 24 h+ (no handle/object leak) | **PENDING** | `OnDeinit` cleanup and indicator-handle lifetime need a 24 h run. `tools/test_qsmc_chart_hygiene.py` passes on the static object rules. |

## Gate for live

Items 1, 5 and 8 are **hard blockers**. Item 1 because no one has compiled the
current tree anywhere; item 8 because the duplicate-order window is open until
measured.
