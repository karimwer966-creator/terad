#!/usr/bin/env python3
"""Contract: the arbitration verdict must be MEASURED, not guessed.

WHY THIS EXISTS
---------------
The owner's goal is a profitable system, not merely an active one. To get
there, the first honest question is not "why no signal" but **"how far from a
signal was the bar?"** Today that question cannot be answered from the product:

  * `CSignalArbiter::EvaluateCandidate()` (QSMC_Arbiter.mqh:274-285) stops at the
    FIRST gate that returns `GATE_FAIL` and returns. `reject_first` therefore
    holds gate #1 in a fixed order (LOCATION -> BIAS -> ROOM -> ...), not the
    binding constraint. A candidate refused by LOCATION is never asked about
    ROOM, so "and it also had no room" is unknowable.
  * No gate reports a DISTANCE. `COUNTER-TREND: evidence score 64 < 70` is the
    only near-miss shape in the journal, and it exists by accident because that
    gate prints its own arithmetic.
  * Consequence for the owner: "relax one threshold" cannot be evaluated in
    advance, because nobody knows how many candidates each threshold alone
    blocks.

This suite pins the diagnosis contract that answers it - a READ-ONLY second
pass over the same gates, behind a default-OFF input, that

  F9-1  evaluates EVERY gate regardless of an earlier failure;
  F9-2  records, per gate, how many candidates it refuses alone (a counter-
        factual "what would relaxing this one buy you", without relaxing it);
  F9-3  never mutates the candidate, the report, the alert history or the send
        path - it cannot change which signal, if any, is published.

It is a source + arithmetic contract. Not a compile, not a backtest.

    rc=0   verified on this host
    rc=1   verified and FAILED
"""
import re
from pathlib import Path

FAILS = []


def check(ok, label):
    print(("PASS" if ok else "FAIL") + "  " + label)
    if not ok:
        FAILS.append(label)


ROOT = Path(__file__).resolve().parents[1]
ARB = ROOT / "MQL5" / "Include" / "QSMC" / "QSMC_Arbiter.mqh"
PRE = ROOT / "MQL5" / "Include" / "QSMC" / "QSMC_Preset.mqh"

arb = ARB.read_text(encoding="utf-8", errors="replace")
pre = PRE.read_text(encoding="utf-8", errors="replace")


def code_only(text):
    return "\n".join(ln for ln in text.splitlines() if not ln.strip().startswith("//"))


def _method_body(code, signature):
    """The body of one method, by brace depth - not by a guessed end marker.

    An earlier version ended the slice at the next line that looked like a
    declaration; the parameter lists in this class defeated that regex and the
    slice ran into Finalize(), so a read-only probe failed on Finalize's own
    writes. Brace depth cannot be fooled that way.
    """
    start = code.find(signature)
    if start < 0:
        return ""
    open_at = code.find("{", start)
    if open_at < 0:
        return ""
    depth = 0
    for i in range(open_at, len(code)):
        ch = code[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return code[open_at:i + 1]
    return code[open_at:]


arb_code = code_only(arb)

# --------------------------------------------------------------------------
# F9-1: the production path still stops at the first failure. If a future edit
# ever made the LIVE path evaluate everything, the counterfactual numbers would
# silently become the real ones. Pin the separation.
# --------------------------------------------------------------------------
ev_start = arb_code.find("bool              EvaluateCandidate(")
check(ev_start >= 0, "F9-1 EvaluateCandidate located")
if ev_start >= 0:
    ev_body = arb_code[ev_start:ev_start + 2600]
    check("return false;" in ev_body,
          "F9-1 the production path still short-circuits on the first refusal")
    # the diagnostic must be a SEPARATE method, not an edit to this one
    check("DiagnoseCandidate" in arb_code,
          "F9-1 a separate diagnostic method exists (production path untouched)")

# --------------------------------------------------------------------------
# F9-2: the diagnostic walks every gate and counts the counterfactual.
# --------------------------------------------------------------------------
diag_start = arb_code.find("DiagnoseCandidate(")
check(diag_start >= 0, "F9-2 DiagnoseCandidate located")
if diag_start >= 0:
    diag = _method_body(arb_code, "DiagnoseCandidate(")
    check(re.search(r"for\s*\(\s*int\s+g\s*=\s*0\s*;\s*g\s*<\s*gate_n", diag) is not None,
          "F9-2 it iterates over every gate")
    # The loop must not abandon the walk when one gate fails.
    loop_part = diag[diag.find("for(") if "for(" in diag else 0:]
    check(not re.search(r"GATE_FAIL\)\s*\{?[^}]*return", loop_part),
          "F9-2 a failing gate does NOT end the diagnostic walk")
    check("alone" in diag or "only" in diag,
          "F9-2 it distinguishes 'this gate alone blocks it' from 'several do'")

# --------------------------------------------------------------------------
# F9-3: read-only. The diagnostic must not touch the candidate's published
# state, the report's published flag, or the alert manager.
# --------------------------------------------------------------------------
if diag_start >= 0:
    diag = _method_body(arb_code, "DiagnoseCandidate(")
    for forbidden in ("rep.published", "rep.primary", "alerts.", "Submit(",
                      "c.state=", "out.state="):
        check(forbidden not in diag,
              "F9-3 diagnostic does not write %-14s" % forbidden)

# --------------------------------------------------------------------------
# F9-4: the feature is DEFAULT OFF. A diagnostic that ships on changes the
# journal of every existing install and costs CPU on every bar.
# --------------------------------------------------------------------------
m = re.search(r"input\s+bool\s+(InpArb[\w]*Diagnos\w*)\s*=\s*(true|false)", pre)
check(m is not None, "F9-4 a dedicated input exists")
if m:
    check(m.group(2) == "false",
          "F9-4 %s defaults to false" % m.group(1))

# --------------------------------------------------------------------------
# F9-5: the counterfactual is meaningful only if it is reported. The arbiter
# must be able to hand the numbers to the caller (the host prints them).
# --------------------------------------------------------------------------
check(re.search(r"struct\s+SGateDiagnosis", arb) is not None,
      "F9-5 a per-gate diagnosis struct exists")
if re.search(r"struct\s+SGateDiagnosis", arb):
    ds = arb[arb.find("struct SGateDiagnosis"):arb.find("struct SGateDiagnosis") + 500]
    for field in ("name", "refused", "blocked_alone"):
        check(field in ds, "F9-5 SGateDiagnosis carries '%s'" % field)

if FAILS:
    raise SystemExit("%d arbiter diagnosis contract test(s) failed" % len(FAILS))
print("All arbiter diagnosis contract checks passed; this is not a backtest.")

# --------------------------------------------------------------------------
# F9-6: the "alone" arithmetic. A gate is only a counterfactual candidate when
# it is the SOLE failure; with two failures, relaxing either changes nothing.
# Modelled independently of the MQL5 file and checked against the source text.
# --------------------------------------------------------------------------
def diagnose(verdicts):
    """verdicts: list of (name, passed:bool, reason). Returns [(name, refused, alone)]."""
    fails = [v for v in verdicts if not v[1]]
    out = []
    for name, passed, _reason in verdicts:
        refused = 0 if passed else 1
        alone = 1 if (not passed and len(fails) == 1) else 0
        out.append((name, refused, alone))
    return out


# two gates fail -> neither blocks alone
two = diagnose([("LOCATION", False, "r1"), ("ROOM_RR", False, "r2"),
                ("HTF_BIAS", True, "")])
check([a for n, r, a in two] == [0, 0, 0],
      "F9-6 with two failures no gate claims it blocks alone")
# one gate fails -> it blocks alone
one = diagnose([("LOCATION", True, ""), ("ROOM_RR", False, "LIMITED ROOM"),
                ("HTF_BIAS", True, "")])
check([a for n, r, a in one] == [0, 1, 0],
      "F9-6 with a single failure that gate is the counterfactual")
check([r for n, r, a in one] == [0, 1, 0],
      "F9-6 'refused' still counts the gate that fails")

# and the source must implement exactly that rule
src_diag = _method_body(code_only(arb), "DiagnoseCandidate(")
check(re.search(r"fail_n\s*==\s*1", src_diag) is not None,
      "F9-6 source: 'alone' is gated on exactly one failure (fail_n==1)")
check("refused=1" in src_diag.replace(" ", "") or "refused = 1" in src_diag,
      "F9-6 source: refused is set per failing gate")

if FAILS:
    raise SystemExit("%d arbiter diagnosis contract test(s) failed" % len(FAILS))
print("All arbiter diagnosis contract checks passed; this is not a backtest.")
