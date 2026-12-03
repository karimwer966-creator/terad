# Owner run list — everything this audit could NOT run

Environment used by the audit: `python3` 3.11, `g++` 12.2, the repository at
commit on branch `arena/dc9c858a-terad`.

**Not available:** MetaEditor64, Wine, an MT5 terminal, the Strategy Tester, any
broker connection. Therefore **no MQL5 compile, no tester run, no fill has been
observed by this audit**. The host harnesses prove arithmetic and wiring; they
are not a compiler and not a backtest.

Run these in order. File each result under `docs/` so the next review has
evidence instead of memory.

---

## §1 Compile (blocking)

1. Copy `MQL5/Include/QSMC/` to `<terminal>/MQL5/Include/QSMC/`.
2. Copy `nadir2.mq5` to `<terminal>/MQL5/Indicators/` (the root copy is a
   byte-identical mirror; do not compile both).
3. Copy `QSMC_AutoTrader.mq5` to `<terminal>/MQL5/Experts/`.
4. In MetaEditor, compile each of: `nadir2.mq5`, `QSMC_AutoTrader.mq5`,
   `QSMC_SmcVpEngine.mq5`, `Scripts/QSMC_Selftest.mq5`.

**Expected:** `0 errors, 0 warnings` for each.

*What to look at if it fails:* this audit inserted ~190 lines into
`nadir2.mq5` (finding NS1) and edited one EA comment block (PH1). The inserted
code uses only `CalendarValueHistory`, `CalendarEventById`, `TimeToStruct`,
`StructToTime`, `GetLastError`, `Print`, `TimeToString`, `IntegerToString` —
all MQL5 standard. Any error naming `SNIPER_NewsDecide`,
`SNIPER_NewsInWindow`, `SNIPER_NEWS_*`, `g_sniper_news_last_status` or
`g_sniper_news_events` is a new-code error and should be reported back verbatim.

Also record the warning count **before** attaching anything: a warning in the
indicator is a warning you will otherwise stop reading.

---

## §2 Calendar behaviour (blocking for NS1)

Purpose: prove that a *synchronised* terminal actually returns events, and that
an *unsynchronised* one returns the failure the EA now treats as UNAVAILABLE.

1. Attach `nadir2.mq5` to XAUUSD M15 with defaults
   (`InpSniperNewsFilter=true`), `InpLogLifecycleTransitions=true`.
2. In the Experts log, find `QSMC NEWS [UNAVAILABLE]` / `[BLACKOUT]` lines.
3. Force an unsynchronised state: `Tools → Options → Community`, clear the
   calendar cache / disable news, restart the terminal, re-attach.
4. Repeat during a known high-impact USD release window (e.g. NFP, CPI).

**Expected:** (a) synchronised + a scheduled release within ±30 min →
`[BLACKOUT]`; (b) synchronised + no release → no `[UNAVAILABLE]` line;
(c) unsynchronised → `[UNAVAILABLE]` and **no** CORE signal is published while
the release is inside the window.

**Report back:** the exact `last_error=` value printed in the `[UNAVAILABLE]`
line. The audit could not determine what an unsynchronised calendar returns on
your build.

---

## §3 Duplicate-order window (finding EX1, blocking for live)

Purpose: settle whether a slow position list after a transient send outcome can
let the next poll open a second position.

1. Demo account. `InpPollSeconds=2`, `InpMaxOpenPositions=1`,
   `InpMaxTradesPerDay=0`, `InpRiskPercent=0.10`.
2. Enable the EA and let it trade, or inject latency on the trade server
   connection.
3. After every `[QSMC_AT] ORDER FAILED ... transient` line in the log, check the
   very next poll for a `SENT` line.

**Expected (designed):** no `SENT` while a position already exists.
**Feared:** `ORDER FAILED ... transient` followed by `SENT` for the *same*
signal bar within a few seconds.

Record: every `UNCONFIRMED` line, every transient failure, and the position count
visible in the terminal at that moment.

---

## §4 Retcode taxonomy on your broker

1. With `InpDryRun=false` on demo, log every `retcode=` value the EA prints over
   a few days.
2. Classify them into: fill class (`DONE`, `DONE_PARTIAL`, `PLACED`) vs.
   transient (`REQUOTE`, `PRICE_CHANGED`, `PRICE_OFF`, `TIMEOUT`, `CONNECTION`,
   `TOO_MANY_REQUESTS`, `FROZEN`) vs. permanent.
3. Report any retcode that appears **often** and falls into "permanent" — it is
   an avoidable refusal.

**Not verified:** the EA does not call `OrderCheck()` before sending
(finding EX2), so a rejection the terminal could have predicted locally is
discovered only from the send result.

---

## §5 Lot sizing on the real symbol suffix

1. Note `SYMBOL_VOLUME_MIN`, `SYMBOL_VOLUME_STEP`, `SYMBOL_VOLUME_MAX`,
   `SYMBOL_TRADE_TICK_SIZE`, `SYMBOL_TRADE_TICK_VALUE`,
   `SYMBOL_TRADE_STOPS_LEVEL` for your exact gold symbol (e.g. `XAUUSD.m`).
2. Compare with the `[QSMC_SAT SIZING]` / `[QSMC_AT FIXED_LOT_REPORT]` lines:
   `EST_SL_LOSS`, `EFFECTIVE_RISK_PCT`, `CAP_PCT`.
3. Confirm that a requested 0.10 % risk never prints an `EFFECTIVE_RISK_PCT`
   above 0.10.

**Expected:** equal or lower, never higher. The code steps volume *down*
(`QSMC_AutoTrader.mq5:1615`) and returns 0 below the broker minimum (`:990`) —
so an unaffordable setup must be **refused**, never rounded up.

---

## §6 Strategy Tester

1. Configure per `docs/QATS_STRATEGY_TESTER_CONFIG.md` (real ticks, realistic
   spread, commission, slippage).
2. Run the full period, a walk-forward split, and a spread +50 % variant.
3. Record in `docs/ROLLOUT_PLAN.md` Stage 2's table.

**Expect an empty or blocked run if you attach the EA in the tester:** the tester
has no calendar feed, so the news filter blocks entries by design
(`nadir2.mq5:45809`). A tester run of the *indicator* is unaffected for signals
that do not depend on the news rule, but do not describe any tester result as
news-filtered.

---

## §7 Tester news CSV (feature, not a fix)

The declared-coverage CSV reader is **not implemented**. Until it is, the tester
block stays. Implementing it needs a decision from the owner on the file format
and where the file lives; the layered repository's design is
`COVERAGE;from;to;SERVER;1` header plus `EVENT;time;CCY;HIGH;name` rows, sorted,
whole-file validated, and blocking on any malformed row.

---

## §2b Measure the gates before changing any threshold (finding F9)

**Why.** The journal can only name the FIRST gate that refuses a candidate
(`QSMC_Arbiter.mqh`: `EvaluateCandidate()` returns on the first `GATE_FAIL`).
`LOCATION` runs third, so a candidate refused for location is never asked about
room or bias. "Relax threshold X" therefore cannot be evaluated in advance: the
number of signals it would admit is unknown.

**What to do.**

1. Attach the indicator as usual, then set **`InpArbDiagnoseAllBars = true`** in
   the Inputs tab (it is the only new input, default `false`).
2. Leave every other input at its shipping default. Do **not** change a
   threshold in this run — the point is to measure the gates as they ship.
3. Run for **one full week** on XAUUSD in `ANALYSIS ONLY` mode. Keep the journal.
4. Send back every line beginning `[QSMC_DIAG]`.

**What you will get.** For each closed bar with a candidate, one summary line and
one line per refusing gate:

```
[QSMC_DIAG]   ROOM_RR refused=14 alone=3 | LIMITED ROOM - RR to TP1 is 0.50, minimum is 1.50
```

* `refused=` how many candidates this gate refused.
* `alone=` how many it refused **and no other gate did** — i.e. exactly what
  relaxing this one threshold would admit, counted instead of argued.

**Reading it honestly.** A gate with `alone=0` that keeps appearing is *not* the
constraint, however often it is named first in the journal. A gate with a high
`alone` is the one worth a real conversation. Neither number is evidence of
profit: a candidate that survives a relaxed gate is a candidate, not an edge.

**Cost.** `false` costs nothing and changes nothing. `true` adds one read-only
pass over the gates per closed bar and one journal line per refusing gate.

---

## §8 Run the host suite yourself

```
for f in tools/test_*.py; do python3 "$f" >/dev/null 2>&1 || echo "FAIL $f"; done
python3 tools/check_release_gate.py
python3 tools/check_repo_layout.py
python3 tools/check_include_graph.py
```

**Expected on this branch:** no `FAIL` line, release gate `GO`, layout and
include-graph clean. On a machine without `g++`, native suites exit **77**
("skipped, not verified") — that is a skip, not a pass.
