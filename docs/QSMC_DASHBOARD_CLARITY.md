# QSMC decision dashboard clarity pass

The chart's Core decision card is a **compact, left-docked card** (v6.6.8). It
used to default to the full chart width with a 10-11pt font and ten rows, which
covered the candles it was supposed to explain. The defaults now are:

| Input | Default | Effect |
| --- | --- | --- |
| `InpDashboardFullWidth` | `false` | compact card; set `true` only for a wide strip |
| `InpDashboardMaxRows` | `6` | rows drawn on the card (3-10); the rest go to the tooltip |
| `InpDashboardMaxWidthPx` | `430` | pixel cap for the compact card |
| `InpPanelFontSize` | `0` | auto: 8pt compact, 9pt wide, hard-clamped to 7-10 |

The compact card is additionally capped at **40% of the chart width**, so it
cannot swallow a monitor of any size; even the wide mode stops at 900 px. Padding
is 6 px and the line pitch is `font+5`, and the card is still positioned so it
never covers the newest `InpPanelReserveBars` candles.

When the card shows fewer rows than it has facts, the last row reads
`... +N more (hover)` and the full list stays in the tooltip of every row. No
visible row is ever truncated mid-number, and no decision fact is deleted — only
moved into the tooltip.

The new-chart visual preset also keeps `InpUltraCleanMode=true` and
`InpDeclutterMode=true`. In those modes the long chart captions are shortened to
`> PREVIEW BULLISH STRUCTURE`, `> PREVIEW BREAK UP` and
`> PREVIEW <zone> - wait for the close`, with the full
`LIVE PREVIEW (NON-AUTHORITATIVE) …` sentence in the object tooltip. The card
surfaces decision facts that were previously split across several annotations:

1. The authoritative Core/RXN/ZRE primary status remains separate from the
   MTF level ranking.
2. `BEST LEVEL` reports the selected support/resistance price band, normalized
   structural strength, timeframe confluence, and zone type.
3. `ENTRY CHECK` reports the sniper engine's closed-bar grade and rejection
   evidence count (0-5), a confirmed entry or unconfirmed zone edge, advisory
   stop/TP1 levels, and the first reported blocking gate.
4. `DIRECTION` is explicitly `MIXED - WAIT` when the non-neutral HTF, D1, and
   enabled top-down directions disagree. It does not silently force one side.
5. Full details remain available in the chart-object tooltip. The card can be
   widened to a strip with `InpDashboardFullWidth=true`; it is capped at 900 px
   even then.

## Color key

- Green: bullish / buy-side information.
- Light red: bearish / sell-side information.
- Amber: waiting, blocked, or mixed direction.
- Silver: neutral context.

The decision card uses these four meanings consistently; it does not use color
as a substitute for the printed state. The rest of the indicator's legacy zone
colors are controlled by its existing display/zone inputs and are not changed by
this pass.

## Safety and interpretation

This is a display and explainability change only. It does not relax entry gates,
change zone ranking, create trades, or turn the strength/evidence scores into a
probability or win-rate estimate. `READY - CLOSED BAR` reflects the MTF sniper
engine's existing eligibility; if the macro direction display is mixed, the
card downgrades its wording to `LOCAL READY / DIRECTION MIXED - WAIT`. The
existing authoritative signal lifecycle remains the only signal authority.

## One card: grouped SMC rows + ZONE INTELLIGENCE (v6.6.26)

**v6.6.26 removed the second panel.** Until v6.6.25 the grouped SMC card was a
separate `DrawGroupedSMCDashboard()` surface with its own background, its own
`if(y+height>chart_h-6) y=8;` fallback and its own truncation rule — which is why
two cards were visible on the same chart, one of them half-drawn over the other.
Both surfaces are now **one array and one background**: `DrawQuantumDashboard()`
is the only card, and the grouped rows are appended to it.

The grouped rows keep their six headings — `MARKET CONTEXT`, `LIQUIDITY
ANALYSIS`, `MARKET STRUCTURE`, `ZONE ANALYSIS`, `SIGNAL ENGINE` — and the three
verdict rows `BUY`, `SELL`, `WATCH`, and they start with the line
`GROUPED SMC | display only (NOT ENTRY)`. The rows read existing Core / PMI /
ZRE / RXN / MTF-Sniper state; they publish no buffer, input, enum, preset, alert,
order or gate. `BUY` and `SELL` say `CONFIRMED`, `CANDIDATE (NOT ENTRY)` or `no
candidate`; `WATCH` names the Core state, its blocker and the existing
`AlertWhyNoPopup()` reason. `CONFIRMED` is a read-only mirror of the published
Core buffer / resolver verdict, never an entry authorization.

The rows degrade gracefully while higher-timeframe indicator handles are still
calculating. When `g_sniper_data_ready` is false, the data row starts with
`DATA_WAITING` and prints the existing `g_sniper_data_status` reason plus the
not-ready `ATR_*` / `ADX_H1` handles. This is the `4806` "indicator data not
ready" condition, **not** a short-history bug and not proof that the EA reader
failed. The tooltip says what to do: open `W1 / D1 / H4 / H1` once, raise
`Max bars in chart`, wait two to three minutes, then read the card; successful
recovery is silent.

### Row budget and width, in that order

The card draws its status rows, then the grouped rows, then the ranked zone
rows, and **only then** applies the operator's budget
(`InpDashboardMaxRows`, bounded by `SCN_DASH_MAX_ROWS`). What the budget hides
is named in one dim row (`... +N more (hover)`) and every full row — hidden or
not — is in the object tooltip.

Width no longer **deletes** anything. The card is measured from its own widest
row and clamped to the room left of the newest candles
(`room_w = min(chart_w - 16, InpDashboardMaxWidthPx)`), so a number can never be
cut mid-string; the old 430 px / 40 % cap plus row-dropping loop is gone.

## ZONE INTELLIGENCE — the strongest reversal areas

`InpShowZoneIntel` (default `true`, display only) turns on the ranked-area pass.
Once per closed bar the indicator harvests the areas it already tracks — the ZRE
zone registry (with its `sources` string decomposed into OB / FVG / liquidity /
structure / profile / PD kinds), order blocks, fair value gaps, the liquidity
ledger and the volume profile — evaluates each one in
`MQL5/Include/QSMC/QSMC_ZoneIntel.mqh`, retires the dead ones **by rule**, and
ranks what is left.

| Question | Rule |
|---|---|
| How strong is it? | `score` 0-100 = base 30 + confluence 20 (independent KINDS, never a re-counted detection) + session 20 + HTF alignment ±12 + freshness 10 + reach 8 |
| Which session matters? | `LDN/NY overlap` 100 > `LONDON` 96 > `NEW YORK` 92 > `ASIA` 45 > off-session 30 |
| Is it still alive? | seven named death rules, checked in a fixed order: invalid → malformed band → no ATR → no role → consumed (swept / mitigated) → closed-break → exhausted (`InpZoneIntelMaxTouches` + 1 touches) → aged → weak (`InpZoneIntelMinStrength`) → no room (`InpZoneIntelMinRoomATR`) |
| What happens to a dead area? | **it is deleted from the chart in the same pass**, and it leaves the ranking. It is not hidden, not faded, not kept "for reference" |
| What is drawn? | `InpZoneIntelTopShown` bands (default 2, clamped to 1-3). Rank 1 is solid and bright, lower ranks fade; each band names its retest edge, its invalidation and the first opposing barrier in the tooltip |
| Does it trade? | No. The area is context. `Core remains the only execution authority` is printed in the tooltip, and the section calls no trade, alert or push API |

Two identical questions are answered twice on the card: the **area rows**
(`#1 DEMAND 3770.10-3774.30 | 78/100 | LONDON | OB+FVG+LIQ`) and the **plan row**
behind each (`retest 3772.20 | inv 3766.40 | 0.8 ATR away`). The tooltip adds
the area census for the bar: `N evaluated, M live, K retired, E object(s)
removed this bar`.

An area whose band overlaps an already-taken area by ≥ 70 % of the **smaller**
band, on the same side, is merged into it (kinds, sessions and strength are
unioned) instead of being drawn twice — that is why the chart shows fewer,
stronger boxes rather than a wall of overlapping ones.

The ranked bands stay in the classified secondary level family (`PFX+"ZNI_A_"`,
`QCL-17`), so the clean chart profile keeps them and the layer switch can hide
them. `ObjectCreate()` sites went from 16 to 17 (one, for the ranked bands), no
`ChartRedraw()` was added, and both `nadir2.mq5` copies remain byte-identical
and pure CRLF.

This whole section is explainability and analysis only: it cannot arm live
trading, change CE's dry-run default, approve AUD-03/04/05, or replace the
authoritative signal lifecycle. F7 / MetaEditor compilation, Strategy Tester,
broker ticks, a live/demo MT5 run and 24-hour paper observation remain
operator-only evidence.

MetaEditor is not available in the repository test environment. Run
`python3 tools/test_dashboard_clarity.py`, `python3 tools/static_check.py`, and the
QSMC contract tests; then open `nadir2.mq5` in MetaEditor and compile with F7
before attaching it to a chart. Review on a demo chart first; no display score
proves future profitability.

## "A zone appeared on the chart but the system did not alert me"

This is the most common support question, and the answer is short: **a drawn zone
is not a signal.** The zone objects (`QSMC_..._ZONE_<id>_B`, `QSMC_..._FVG_...`)
are the Zones/ZRE layer showing where liquidity sits. Alerts come from a
different event: a **closed-bar rejection** of that zone that survived every gate.

The chain a popup must pass, in order:

| Step | What must be true | Where it is configured |
| --- | --- | --- |
| 1 | The bar is **closed**. A live-candle touch is `TOUCHED_PREVIEW` and is labelled `LIVE PREVIEW (NON-AUTHORITATIVE)`. Preview never alerts, by design | none — closed-bar only |
| 2 | A rejection was confirmed: touch, bounded penetration, reclaim close, and enough independent evidence groups | `InpZREMinEvidence` and the ZRE rejection rules |
| 3 | Zone strength reaches the alert floor | `InpZREAlertMinStrength` (default 70) |
| 4 | The zone is close enough to the closed price | `InpAlertMaxDistanceATR` (default 2.0) |
| 5 | The reaction level is high enough | `InpRXNAlertMinLevel` (default 4 = CONFIRMED) |
| 6 | The channel for that source is on | `InpPrimaryAlertPopup`, `InpZREAlertPopup`, `InpRXNAlerts`, push/sound switches |
| 7 | The same (zone, direction, level) is not in cooldown | `InpAlertCooldownBars` (default 5) |
| 8 | No other source already claimed this bar (one alert per bar) | automatic |
| 9 | The arbiter's gate chain accepted the candidate | `InpArbGate*`, `InpArbEnabled` |

Since v6.6.8 the panel answers this itself: when the closed bar produced no
directional candidate, the `NEEDS:` row and the panel tooltip print the specific
blocker, for example

```
NEEDS: zone 68640 is TOUCHED ON THE LIVE CANDLE only (3994.84, strength 91) - alerts are closed-bar, wait for this candle to close
NEEDS: REACTION CONFIRMED on zone 68640 but strength 62 < InpZREAlertMinStrength 70
NEEDS: nearest candidate is 3.20 ATR from the closed price, limit InpAlertMaxDistanceATR 2.00
NEEDS: deduplicated by InpAlertCooldownBars 5 on this exact (zone, direction, level)
NEEDS: already alerted on this bar by <event id> - one alert per bar
```

That explanation is **read-only** (`AlertWhyNoPopup()`): it never submits,
claims, commits or clears a candidate, and it never reads the forming bar. It
cannot change whether an alert fires; it only names the blocker. The dispatcher's
own journal line still exists behind `InpAlertDispatcherLog=true`.

### If your panel shows wording this build does not contain

A panel that prints `SCORE: n/a (no authoritative instance)` or
`CONTEXT: UNVALIDATED (… M15 disabled) - no weight or tiers` is **not** this
build: those exact strings do not exist in this repository or in its history.
Before debugging gates, confirm which build is on the chart — the first journal
line must read `[QSMC_ARB] v6.6.13 arbitration layer ON | …`. Any other version
means a stale compiled copy in the Data Folder, and no input you change on that
copy will add the behaviour documented here.

### Everyday checklist when a zone fires nothing

1. Read the `NEEDS:` row first — it names the blocker.
2. Confirm the bar closed: a touch on the current candle is a preview.
3. Check `InpZREAlertMinStrength` and `InpAlertMaxDistanceATR` before lowering
   anything: a zone 4 ATR away is not an entry, and a strength-40 zone is not an
   alert.
4. Check that Algorithmic trading is enabled only if you also run
   `QSMC_AutoTrader.mq5`; chart popups do not need it.
5. Only then look at the arbiter gates — and remember that a refusal is the
   system working, not the system failing.
