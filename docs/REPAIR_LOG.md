# Repair log — 2026-12-02 audit

Append-only. One row per repair: ID, what failed first, the fix, the proof, and
whether the proof is host-only or terminal-confirmed.

Status vocabulary (used strictly, per the audit brief):

* **host-verified** — a harness in `tools/` executed the shipped text and passed.
* **host-verified, terminal-pending** — the arithmetic is proven; terminal
  behaviour is not.
* **NOT RUN** — cannot be executed in this environment (no MetaEditor/MT5).

---

## NS1 — the news filter fails closed

**Commit** `fix(analysis): NS1 news filter fails closed`
**Severity** Critical · **Layer** Analysis / safety-adjacent · **Status**
host-verified, terminal-pending

### Evidence first (pre-fix)

`nadir2.mq5:45704`, the whole body:

```mql5
if(!InpSniperNewsFilter || g_is_backtest || bar_time<=0) return false;
...
if(CalendarValueHistory(values,from_t,to_t,NULL,NULL)>0) { ... }
return false;
```

`return false` from a function named `IsNewsBlackout` means **clear to trade**,
and it was reached on three "unknown" paths:

1. `g_is_backtest` — the Strategy Tester never applies the filter, so every
   tester result reports `news_ok=true`.
2. `CalendarValueHistory() <= 0` — 0 events *and* -1 (calendar unsynchronised,
   terminal offline, terminal just started) both fell through to `return false`.
3. `CalendarEventById()` failing was swallowed by `if(...)` with no `else`, so
   the event was skipped and the loop continued.

`InpSniperNewsFilter` defaults `true` (`nadir2.mq5:1984`) and
`presets/nadir2_PRODUCTION_XAUUSD.set:622` ships it on, so this is the shipped
configuration, not an opt-in experiment.

### Regression test (added first, RED before the fix)

`tools/test_news_failclosed.py`. Against the pre-fix source it reported:

```
FAIL A1 the news rule must not consult g_is_backtest ... returns the CLEAR answer
FAIL A2 the news rule must delegate its verdict to SNIPER_NewsDecide()
FAIL A2 SNIPER_NewsDecide()'s verdict is the function's return value
FAIL A3 CalendarEventById() must be followed by a block that reports the failure
FAIL B  SNIPER_NewsDecide() is missing
```

It fails for the right reason: it names the invariant ("a line that consults
`g_is_backtest` may not return the tradeable answer"), not a line number.

The suite extracts the shipped functions from `nadir2.mq5` by signature
(drift-safe), compiles them with `g++`, and executes the decisions, so the
assertions drive the same text the terminal runs:

* `SNIPER_NewsDecide` — every unknown input ⇒ `UNAVAILABLE`; only a covered,
  successfully-read, event-free window ⇒ `CLEAR`.
* `SNIPER_NewsInWindow` — the ±30 min boundary is **inclusive**: ±1799 and
  ±1800 block, ±1801 does not, event-time 0 never blocks *into* a clear.

### The fix (smallest safe change)

* Three verdicts, `SNIPER_NEWS_CLEAR / _BLACKOUT / _UNAVAILABLE`
  (`nadir2.mq5:45737-45740`).
* Two pure helpers, `SNIPER_NewsInWindow()` and `SNIPER_NewsDecide()`, so the
  contract is executable off-terminal.
* `MTF_SniperIsNewsBlackout()` keeps its name and its caller-visible shape
  (`true` = blocked) but returns `true` for **both** blackout and unavailable.
  No call site changed, so the four existing consumers
  (`:43046` weighted gates, `:6492` scalping, `:46049` sniper `news_ok`, `:46866` playbook `news_blackout`) keep working, and
  `tools/test_weighted_gates.py` / `tools/test_scalping.py` still pin those exact
  call-site texts.
* The calendar read is now `n>=0 && GetLastError()==0 && n==ArraySize(values)`,
  the query range is asserted to cover the judged window, non-USD rows are
  skipped explicitly, and an unreadable event or an event with `time<=0`
  invalidates the whole read instead of being dropped.
* The Strategy Tester is **blocked** on news, with one explanatory `Print`. The
  honest statement is that the tester cannot evidence Golden Rule 6; a
  declared-coverage server-time CSV is the documented path to enable it, and it
  is **not implemented** (see NS1-followup).
* The operator opt-out (`InpSniperNewsFilter=false`) still works and logs once.

The mirror `MQL5/Indicators/nadir2.mq5` is byte-identical, which
`tools/check_repo_layout.py`, `tools/test_el_data_integrity.py` and
`tools/test_el_sniper_readiness.py` all assert.

### Proof

* `python3 tools/test_news_failclosed.py` → `news-failclosed: all checks passed` (rc 0).
* Full host suite: **83/83 pass** (was 83/83 before; the new suite is the 84th).
* `python3 tools/check_release_gate.py` → **GO** (1 pre-existing warning, G2).

### Honest limits

* The suite proves the **decision arithmetic** and the **wiring**. It does not
  prove that `CalendarValueHistory` populates on the owner's terminal, nor what
  error code an unsynchronised calendar returns there. That is
  `docs/OWNER_RUN_LIST.md` §2.
* Behaviour change, stated plainly: with `InpSniperNewsFilter=true` (the
  shipped default) entries now require a **successfully read** calendar. On a
  terminal whose calendar is not synchronised, the indicator will publish no
  CORE signals. That is the intended fail-closed outcome, but it is a visible
  reduction in trade frequency and the owner must expect it.

### NS1-followup (open)

Tester CSV coverage (`COVERAGE;from;to;SERVER;1` header + `EVENT;time;CCY;HIGH;name`
rows, whole-file validation, block on any malformed row) as designed in the
layered repository's `CQSMCNewsFilter::LoadCsv`. Not built here: it needs a file
format contract with the owner and a tester to validate. The tester therefore
stays blocked on news, which is the truthful state.

---

## PH1 — the header documented a safety switch that does not exist

**Commit** `fix(execution): PH1 header names the real REAL gates`
**Severity** High · **Layer** Documentation/Safety UX · **Status** host-verified

### Evidence first

`QSMC_AutoTrader.mq5:27-29` claimed the shipping defaults include
`InpDemoOnly=true`. `grep -rn "InpDemoOnly" MQL5/` returns exactly one hit:
`QSMC_AutoTrader.mq5:28` — **inside that comment**. The input does not exist in
this EA (`InpDemoOnly` exists in `QuantumAutonomousTradingSystem.mq5:161`, a
different program).

### The fix

The header now names the three inputs that actually gate a REAL account
(`InpAllowRealTrading`, `InpRealAccountConfirm`, `InpRealServerConfirm`), says
there is no `InpDemoOnly` switch, and names the two functions that enforce it
(`RealAuthorized()`, `TradeEnvBlock()`).

### Proof

`grep -n "InpDemoOnly" MQL5/Experts/QSMC_AutoTrader.mq5` → no hits.
Full host suite still green. **Terminal compile: NOT RUN** (comment-only change,
but a compile is still the only certificate).

---

## Tooling and documentation maintained by this change

| File | Why it moved |
|---|---|
| `tools/test_news_failclosed.py` | new suite (A–D as described above) |
| `tools/test_docs_freshness.py` | two definition pins re-anchored to L45918 / L46071 after the intentional insertion; the suite's own maintenance path |
| `docs/QSMC_V6.6.13_SEVEN_STRATEGY_MODULES.md` | same two citations, plus a §15 recording the NS1 change and the current brace count |
| `docs/incident-20261101/README.md` | `test_*.py` count 83 → 84 (the contract checks the live tree) |
| `docs/AUDIT_2026-12-02.md` | new: findings register |
| `docs/PRODUCTION_CHECKLIST.md` | new |
| `docs/ROLLOUT_PLAN.md` | new |
| `docs/OWNER_RUN_LIST.md` | new |

---

## Open findings, deliberately not fixed

| ID | Why not fixed here |
|---|---|
| EX1 | Cannot be settled without terminal latency; a blind "bigger sleep" is exactly the kind of unverified change this audit forbids. Documented as the first owner run. |
| EX2 | `OrderCheck` needs `CTrade` replaced by raw `OrderSend` on the send path — not a smallest-safe change, and unverifiable here. |
| NS2 | Session-hour timezone is a behaviour change needing tester evidence. |
| NS3 | News scope widening is a strategy decision for the owner. |
| EX3 | The downstream risk fit-loop can only make it more conservative; leave it. |

---

## F7-1 — the NS1 fix did not compile (`MqlCalendarEvent.currency`)

**Commit** `fix(analysis): F7-1 remove invented MqlCalendarEvent field`
**Severity** High (release blocker) · **Layer** Analysis · **Status** fixed,
awaiting the owner's F7 re-run

### Evidence first — the owner's F7 output, 2026-12-02

```
undeclared identifier 'currency'                       nadir2.mq5  45863  19
implicit conversion from 'unknown' to 'string'         nadir2.mq5  45863  19
1 errors, 1 warnings
```

### Root cause

`MTF_SniperIsNewsBlackout()` read `ev.currency` to skip non-USD calendar rows.
`MqlCalendarEvent` has **no `currency` field** — currency lives on
`MqlCalendarValue.country_id` → `MqlCalendarCountry.currency`. The line was
written from memory instead of from the API contract.

It was also **redundant**: `CalendarValueHistory(values,q_from,q_to,NULL,"USD")`
already takes the currency as a query parameter, so every returned row is USD by
construction. The layered repository I cited as the design reference never reads
a currency field for the same reason (`QSMC_NewsFilter.mqh:93` passes `"USD"`,
`:104` tests only importance). I copied its intent and invented a field it had
deliberately avoided.

### The fix

The per-row currency test is removed; the USD scope remains the query argument,
with a comment naming where the currency actually lives so the next reader does
not re-add it.

### Regression test (added, RED proven)

`tools/test_news_failclosed.py` section **E** pins the struct members the news
rule may touch against an allowlist of real `MqlCalendarValue` /
`MqlCalendarEvent` members. Re-introducing the bug reproduces the failure:

```
FAIL E ev.currency is not a documented MQL5 MqlCalendarEvent member - this exact
       class of guess produced the F7 error "undeclared identifier 'currency'"
       on 2026-12-02
```

The host `g++` harness could never have caught this: it executes the *decision*
logic with the calendar stubbed out, so it never parses a field name. Section E
is the compensating control, not a substitute for F7.

### Why my own review missed it (recorded deliberately)

I grepped the domain functions I originally suspected
(`MQL5_NEWS`, `CalendarValueHistory`) and then wrote new API code from memory
without a compile in the loop. The audit brief forbids inventing MQL5
behaviour; this violated that rule. The mitigation is structural — an allowlist
test over the API surface plus, from now on, a statement in every commit that
touches terminal API that the field/call list was verified against the
documented struct rather than recalled.

### Full API surface re-audited after the fix

Every call and member in the inserted block, checked line by line:
`ArraySize`, `CalendarValueHistory`, `CalendarEventById`, `GetLastError`,
`ResetLastError`, `TimeToStruct`, `StructToTime`, `TimeToString`,
`IntegerToString`, `Print`; members `MqlDateTime.{hour,min,sec}`,
`MqlCalendarValue.{event_id,time}`, `MqlCalendarEvent.importance`. All exist.

### Proof

84/84 host suites, release gate GO, layout clean, mirror byte-identical.
**Terminal: awaiting the owner's F7 re-run — this is now the only item between
the current tree and a compile certificate.**

---

## F8-1 — the room gate was refusing its own arithmetic (`ROOM_RR`)

**Date:** 2026-12-03
**Layer:** 2.3 Decision / shared geometry
**File:** `MQL5/Include/QSMC/QSMC_Zones.mqh` — `QSMC_BuildGeometry()`
**Severity:** Medium (invalid candidate published, then correctly refused; no
order could be sent, but the refusal was unreadable and the geometry layer was
emitting a trade with reward < risk)

### Evidence

The owner's terad v6.6.25 journal (2026-12-03, `[QSMC_ARB]`, hourly) reports the
first refusal of every bar as:

```
ROOM_RR: LIMITED ROOM - RR to TP1 is 0.50, minimum is 1.50
```

`0.50` is the *documented* path: `QSMC_BuildGeometry` clamps TP1 to the nearest
opposing barrier, and `CRoomGate` refuses a sub-`min_rr` target — "that is
exactly the LIMITED ROOM case (R4)", per the source comment. Refusing it is
correct. But the same function had a second, undocumented defect that makes the
gate print numbers that cannot be reasoned about:

```
double t1=entry+(double)dir*risk*cfg.min_rr;   // risk = UNROUNDED stop
...
sl=MathRound(sl/t)*t;                          // stop rounded AFTER sizing
double r2=(dir>0 ? entry-sl : sl-entry);       // risk = ROUNDED stop
rr=MathAbs(tp1-entry)/r2;                      // mixes the two
```

When tick rounding moves the stop away from the entry, the published `rr` lands
just under the floor that sized the target, and `CRoomGate` refuses with
**"RR to TP1 is 1.50, minimum is 1.50"** — two identical printed numbers. The
gate's `min_rr-1.0e-9` tolerance and the "round TP1 away from entry" comment were
both compensating controls for this ordering, applied at the consumer instead of
the source.

### Fix

Ordering only. The stop is rounded once, before any risk is measured; TP1 and
`rr` are then sized from the same number the gate and the order will see. No
threshold moved, no gate weakened, no path removed.

### Proof

- New `tools/test_geometry_room_contract.py` — a failing-first contract test
  that models the arithmetic **and** pins the ordering in the shipped source.
  It reproduced the defect before the fix (`rr=1.499500500` against a 1.50
  floor, printing as "1.50") and passes after (`rr=1.500499500`).
- `tools/test_arbiter.py`'s shadow model computed `rr` from the *unrounded*
  risk, which is why it never saw the drift; it now mirrors the source order.
- `tools/check_production_ready.py` registers the new suite; `qsmc-verify.yml`
  runs it as its own step.
- 85 host suites pass (one, `test_qats_dual_direction.py`, exceeds the default
  timeout under load and passes at 300 s — a duration artifact, not a failure).
  Release gate GO (1 pre-existing warning), layout 9/9, include-graph 7/7,
  presets 10/10.

**Terminal-pending:** F7 compile and a live journal re-read. The arithmetic is
host-verified; the claim that this build prints a readable `ROOM_RR` refusal is
not.

---

## F8-2 — the invariant verdict latched, and a disabled check published a PASS

**Date:** 2026-12-03
**Layer:** 2.2 Analysis / causal graph
**File:** `nadir2.mq5` + `MQL5/Indicators/nadir2.mq5` (mirror pair) —
`RunCausalGraphChecks()`, the `g_causal_invariants_ok` declaration, the `OnInit`
reset, and the replay-audit mismatch branch
**Severity:** Medium (a diagnostic that could not be read; no order path
touched, and the trade-blocking semantics of the invariant are unchanged)

### Evidence

The owner's terad v6.6.25 journal shows one invariant failure at attach and then
**no verdict line for the rest of the session** — not PASS, not FAIL:

```
[CausalInvariant] FAIL XAUUSD PERIOD_H4 ... | HTF availability invariant: HTF
pivot lacks the full right-side confirmation window | CE_HTF_XAUUSD_...
```

Three source facts produced that silence:

1. The flag was **latched**. `g_causal_invariants_ok=false` was set on the first
   failure and restored only by `RunCausalGraphChecks` — but the replay branch
   wrote `false` too, and neither writer could express "clean now". The published
   state could not distinguish *broken now* from *broken once, at load*.
2. The **disabled** branch set `g_causal_invariants_ok=true`, i.e. it published
   "the invariants hold" for a check that never ran. That is the opposite of
   fail-closed.
3. Both the declaration and the `OnInit` reset initialised the flag to `true`,
   so a session that had verified nothing presented itself as verified.

A replay mismatch additionally wrote the invariant verdict, conflating a
**determinism** finding with a **graph-validity** verdict in one flag.

### Fix

The verdict is per-pass and "not evaluated" is its own answer:

- start `false` (unverified is not verified);
- disabled ⇒ `false` + `"INVARIANTS NOT CHECKED"`, never an unearned PASS;
- enabled ⇒ recomputed from the graph every pass;
- recovery prints `[CausalInvariant] RECOVERED ...` so the journal cannot read as
  a permanently broken graph that merely stopped complaining;
- the replay audit no longer writes the invariant verdict.

No threshold moved, no gate was weakened, and the invariant still blocks exactly
what it blocked before.

### Proof

- New `tools/test_causal_verdict_contract.py` — failing-first, over **both** host
  and deployed copies. It failed on all four defect probes before the fix and
  passes after.
- 86/86 host suites pass, including the five suites that pin line numbers in the
  shared audit document; the 46-line insertion was re-anchored mechanically from
  the exact diff (20 `ANCHORS`, 32 multi-line anchors, 19 `GUARDS`/`ORDER`
  coordinates, 171 `L####` citations in the document, and 8 literal citations in
  the sibling suites). Every re-anchored coordinate was verified by re-running
  its own content probe, not by assuming a shift.
- Release gate GO (1 pre-existing warning), layout 9/9, include-graph 7/7,
  presets 10/10, mirror md5 identical, CRLF preserved.

**Terminal-pending:** F7 compile, and one live session to confirm the journal now
prints a verdict per pass and a RECOVERED line when a graph is valid again.

---

## F9 — the arbitration verdict was a guess, so the gates were unmeasurable

**Date:** 2026-12-03
**Layer:** 2.3 Decision / arbiter observability
**Files:** `MQL5/Include/QSMC/QSMC_Arbiter.mqh` (`SGateDiagnosis`,
`SArbDiagnosis`, `DiagnoseCandidate`, `DiagnoseAccumulate`, `DiagnoseBar`),
`MQL5/Include/QSMC/QSMC_Preset.mqh` (`InpArbDiagnoseAllBars=false`),
`MQL5/Include/QSMC/QSMC_Root.mqh` (the only call site)
**Severity:** Medium (observability, not correctness — no trade is affected)

### Evidence

`EvaluateCandidate()` (`QSMC_Arbiter.mqh:274-285`) returns on the **first**
`GATE_FAIL`. The gate order is fixed and `LOCATION` is third
(`QSMC_Arbiter.mqh:194-198`), so:

* a candidate refused by `LOCATION` is never asked about `BIAS` or `ROOM`;
* `reject_first` names gate #1, not the binding constraint;
* no gate reports a distance, except `HTF_BIAS`, whose `evidence score 64 < 70`
  prints its arithmetic by accident.

Consequence for the owner's actual goal (a profitable system, not an active
one): "relax threshold X" cannot be evaluated before doing it, because the
number of signals it would admit is not measured anywhere.

### Fix

A **read-only** second pass, behind a default-OFF input:

* `DiagnoseCandidate()` asks **every** gate and records per gate `refused` and
  `blocked_alone`. `alone` is gated on `fail_n==1`: with two failures, relaxing
  one of them changes nothing, so counting it would overstate the payoff.
* `DiagnoseBar()` runs that over the bar's candidates **before** `Finalize()`
  consumes them, and writes only its own `out`.
* `Root` prints `[QSMC_DIAG]` per gate when the input is on.

The production path is untouched: `EvaluateCandidate()` still short-circuits,
and deleting the whole diagnostic would not change which signals are published
by one bar.

### Proof

- New `tools/test_arbiter_diagnosis_contract.py` — failing-first. Pins that the
  live path still short-circuits, that a separate method exists, that a failing
  gate does not end the diagnostic walk, that the method writes no candidate /
  report / alert state, that the input defaults to `false`, and the `alone`
  arithmetic both as a model and in the source.
- 87/87 host suites pass; release gate GO; layout 9/9; include-graph 7/7;
  presets 10/10; input manifest and `docs/INPUTS_REFERENCE.md` regenerated
  (611 inputs).
- `docs/OWNER_RUN_LIST.md` §2b tells the owner exactly how to run it for one
  week and how to read the two numbers.

**Deliberately not done:** no threshold was changed, and no signal was
manufactured. This commit buys **information**, not trades. Whether a relaxed
gate is worth it remains the owner's decision, to be made on the `alone` numbers.

**Terminal-pending:** F7 compile, and the one-week run that produces the numbers.
