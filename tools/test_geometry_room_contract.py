#!/usr/bin/env python3
"""Contract test for QSMC_BuildGeometry's stop-rounding / RR accounting (F8-1).

WHY THIS EXISTS
---------------
``QSMC_BuildGeometry`` (MQL5/Include/QSMC/QSMC_Zones.mqh:350) sizes TP1 from the
UNROUNDED stop, then rounds the stop, and only then recomputes ``rr`` from the
rounded value:

    double t1=entry+(double)dir*risk*cfg.min_rr;   // risk  = UNROUNDED
    ...
    sl=MathRound(sl/t)*t;                          // the published stop
    double r2=(dir>0 ? entry-sl : sl-entry);       // risk  = ROUNDED
    rr=MathAbs(tp1-entry)/r2;                      // mix of the two

When the rounding makes the published risk LARGER (MathRound can move the stop
away from the entry as easily as toward it), the published rr lands BELOW the
floor that was used to size the target. On a 3-decimal gold symbol the drift is
about half a tick over the risk, which is small in price and decisive against a
hard floor.

The ``CRoomGate`` then refuses the candidate with

    ROOM_RR: LIMITED ROOM - RR to TP1 is 1.50, minimum is 1.50

— a refusal that cannot be reasoned about, because both printed numbers are the
same. The gate's ``min_rr-1.0e-9`` tolerance absorbs one tick's worth of this
drift, which is why it is a rare refusal and not a constant one; the tolerance
is the symptom being held shut at the gate instead of the arithmetic being
fixed at the source.

The fix is ordering, not a threshold: round the stop FIRST, then size TP1 and
RR from that same price. Published rr can then only be >= min_rr (TP1 is
rounded away from the entry), and the gate's tolerance stops being load-bearing.

What this is NOT: a backtest, a market replay, or an MQL5 compile.

    rc=0   verified on this host
    rc=1   verified and FAILED
"""
import math
import re
from dataclasses import dataclass
from pathlib import Path

FAILS = []


def check(ok, label):
    print(("PASS" if ok else "FAIL") + "  " + label)
    if not ok:
        FAILS.append(label)


@dataclass
class Zone:
    lo: float
    hi: float


CFG = {"sl_buffer_atr": 0.20, "max_stop_atr": 4.00, "min_rr": 1.50}


def build_geometry_current(zone, direction, entry, atr, barrier, cfg, tick):
    """Today's QSMC_BuildGeometry, transcribed line for line."""
    t = tick if tick > 0.0 else 0.01
    buf = cfg["sl_buffer_atr"] * atr

    sl = (min(zone.lo, entry) - buf) if direction > 0 else (max(zone.hi, entry) + buf)
    if not sl > 0.0:
        return None
    risk = (entry - sl) if direction > 0 else (sl - entry)
    if not risk > 0.0 or risk > cfg["max_stop_atr"] * atr:
        return None

    t1 = entry + direction * risk * cfg["min_rr"]
    capped = False
    if barrier > 0.0:
        if direction > 0 and t1 > barrier:
            t1, capped = barrier, True
        if direction < 0 and t1 < barrier:
            t1, capped = barrier, True
    if not capped:
        t1 = math.ceil(t1 / t) * t if direction > 0 else math.floor(t1 / t) * t
    else:
        t1 = round(t1 / t) * t
    if not t1 > 0.0:
        return None

    sl = round(sl / t) * t                       # rounding happens AFTER sizing
    r2 = (entry - sl) if direction > 0 else (sl - entry)
    if not r2 > 0.0:
        return None
    rr = abs(t1 - entry) / r2
    return sl, t1, rr


def build_geometry_fixed(zone, direction, entry, atr, barrier, cfg, tick):
    """Required ordering: round the stop, THEN size TP1 and RR from it."""
    t = tick if tick > 0.0 else 0.01
    buf = cfg["sl_buffer_atr"] * atr

    sl = (min(zone.lo, entry) - buf) if direction > 0 else (max(zone.hi, entry) + buf)
    if not sl > 0.0:
        return None
    sl = round(sl / t) * t                       # round FIRST
    risk = (entry - sl) if direction > 0 else (sl - entry)
    if not risk > 0.0 or risk > cfg["max_stop_atr"] * atr:
        return None

    t1 = entry + direction * risk * cfg["min_rr"]
    capped = False
    if barrier > 0.0:
        if direction > 0 and t1 > barrier:
            t1, capped = barrier, True
        if direction < 0 and t1 < barrier:
            t1, capped = barrier, True
    if not capped:
        t1 = math.ceil(t1 / t) * t if direction > 0 else math.floor(t1 / t) * t
    else:
        t1 = round(t1 / t) * t
    if not t1 > 0.0:
        return None

    r2 = (entry - sl) if direction > 0 else (sl - entry)
    if not r2 > 0.0:
        return None
    rr = abs(t1 - entry) / r2
    return sl, t1, rr


# ---------------------------------------------------------------------
# The failing case. XAUUSD, 3 decimals, tick 0.001.
#
# zone.lo = 3499.9994 keeps the stop's tick rounding from being a no-op, and
# the entry sits above the zone edge, so the stop is derived from zone.lo.
# No opposing barrier: this is the pure arithmetic case, nothing to clamp.
# ---------------------------------------------------------------------
zone = Zone(lo=3499.9994, hi=3501.0)
entry, atr, tick = 3500.0, 5.0, 0.001

cur = build_geometry_current(zone, +1, entry, atr, 0.0, CFG, tick)
check(cur is not None, "baseline: the case returns a geometry")
if cur is not None:
    sl_c, tp1_c, rr_c = cur
    print("      current: sl=%.6f tp1=%.6f rr=%.9f" % (sl_c, tp1_c, rr_c))
    check(rr_c < CFG["min_rr"],
          "F8-1 reproduces: rounding the stop after sizing TP1 pushes rr below the floor")
    check(abs(rr_c - round(rr_c, 2)) < 0.005 and rr_c < CFG["min_rr"],
          "F8-1: the refusal prints 'is 1.50, minimum is 1.50' (indistinguishable numbers)")

fixed = build_geometry_fixed(zone, +1, entry, atr, 0.0, CFG, tick)
check(fixed is not None, "F8-1 fixed: the same case still produces a geometry")
if fixed is not None:
    sl_f, tp1_f, rr_f = fixed
    print("      fixed:   sl=%.6f tp1=%.6f rr=%.9f" % (sl_f, tp1_f, rr_f))
    check(rr_f >= CFG["min_rr"] - 1e-12,
          "F8-1 fixed: published rr is never below min_rr when no barrier caps it")
    # The published numbers must agree with each other: rr is what a reader
    # recomputes from sl and tp1.
    check(abs(rr_f - abs(tp1_f - entry) / abs(entry - sl_f)) < 1e-12,
          "F8-1 fixed: rr equals reward/risk recomputed from the published prices")

# ---------------------------------------------------------------------
# A barrier closer than the stop is a DOCUMENTED, INTENDED case: TP1 clamps to
# the barrier and the CRoomGate refuses it ("that is exactly the LIMITED ROOM
# case (R4)"). The journal's 0.50 is this path, not the rounding drift, so it
# is pinned here as intended behaviour and must keep working.
# ---------------------------------------------------------------------
narrow_atr = 40.0
risk_at = (entry - (zone.lo - CFG["sl_buffer_atr"] * narrow_atr))
barrier = entry + risk_at * 0.50             # opposing edge at half the risk
capped = build_geometry_current(zone, +1, entry, narrow_atr, barrier, CFG, tick)
check(capped is not None, "capped path: still returns a geometry for the gate to refuse")
if capped is not None:
    sl_z, tp1_z, rr_z = capped
    print("      capped:  sl=%.6f tp1=%.6f rr=%.3f" % (sl_z, tp1_z, rr_z))
    check(abs(rr_z - 0.50) < 0.02,
          "documented LIMITED ROOM path still yields rr ~0.50 (not changed by F8-1)")

# ---------------------------------------------------------------------
# Unbounded path must stay unbounded.
# ---------------------------------------------------------------------
plain = build_geometry_fixed(Zone(lo=3499.0, hi=3501.0), +1, 3500.0, 5.0, 0.0, CFG, 0.001)
check(plain is not None and plain[2] >= CFG["min_rr"] - 1e-12,
      "uncapped path still meets min_rr")

# Sell direction must mirror the same ordering.
sell = build_geometry_fixed(Zone(lo=3499.0, hi=3500.0006), -1, 3500.0, 5.0, 0.0, CFG, 0.001)
check(sell is not None and sell[2] >= CFG["min_rr"] - 1e-12,
      "sell direction mirrors the fix (rr >= min_rr after rounding)")

# ---------------------------------------------------------------------
# SOURCE CONTRACT. The model above proves the arithmetic; it cannot prove the
# shipped file implements it. Pin the ordering in the real source: the stop
# must be rounded BEFORE `risk` is derived from it, so `rr` cannot mix a
# rounded risk with an unrounded one.
# ---------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
GEOM = ROOT / "MQL5" / "Include" / "QSMC" / "QSMC_Zones.mqh"
src = GEOM.read_text(encoding="utf-8", errors="replace")

body_start = src.find("bool QSMC_BuildGeometry(")
body_end = src.find("\n#endif", body_start) if body_start >= 0 else -1
check(body_start >= 0 and body_end > body_start, "source: QSMC_BuildGeometry located")
body = src[body_start:body_end] if body_start >= 0 and body_end > body_start else ""

# Strip comment lines so a doc mention of MathRound cannot satisfy the pin.
code_lines = [ln for ln in body.splitlines() if not ln.strip().startswith("//")]
code = "\n".join(code_lines)


def line_of(pattern, text):
    for i, ln in enumerate(text.splitlines()):
        if re.search(pattern, ln):
            return i
    return -1


i_round_sl = line_of(r"^\s*sl\s*=\s*MathRound\(", code)
i_risk = line_of(r"^\s*double\s+risk\s*=", code)
check(i_round_sl >= 0, "source: the stop is rounded with MathRound")
check(i_risk >= 0, "source: risk is derived from the stop")
check(0 <= i_round_sl < i_risk,
      "F8-1 source: the stop is rounded BEFORE risk is derived from it")

# The published rr must be the last thing derived, from the published prices.
i_rr = line_of(r"^\s*rr\s*=", code)
check(i_rr > i_risk, "source: rr is derived after risk")
check("risk" not in code[code.find("rr="):].split(";")[0],
      "F8-1 source: rr is not computed from the pre-rounding risk variable")

if FAILS:
    raise SystemExit("%d geometry RR contract test(s) failed" % len(FAILS))
print("All geometry RR contract checks passed; this is not a backtest.")

