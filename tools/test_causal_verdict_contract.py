#!/usr/bin/env python3
"""The causal-graph invariant verdict must be LOUD and must not silently latch.

WHY THIS EXISTS
---------------
The owner's 2026-12-03 terad v6.6.25 journal contains:

    [CausalInvariant] FAIL XAUUSD PERIOD_H4 @ 2026.12.03 ... | HTF availability
    invariant: HTF pivot lacks the full right-side confirmation window | CE_HTF_...
    [CausalReplay] FAIL XAUUSD PERIOD_H1 incremental/full mismatch @ 2026.12.03 05:00

and then, for the rest of the session, **no invariant line at all** - not PASS,
not FAIL. Two source facts explain that silence, and both are defects:

  F8-2a  ``g_causal_invariants_ok`` is LATCHED. It is set ``false`` on the first
         failure and is only ever restored by the function that sets it, so every
         later pass that is clean still reports FAIL. The published state cannot
         distinguish "the graph is broken now" from "the graph was broken once,
         at load". The log's "all instances end with 0 signals" cannot be
         attributed to a live invariant failure or cleared of one.

  F8-2b  ``RunCausalGraphChecks`` returns early when
         ``InpEnableCausalInvariantChecks`` is false WITHOUT resetting or
         publishing anything, so the flag keeps whatever value the previous pass
         left. Combined with (a), a disabled check would still read as a live
         failure to anything that consumed the flag.

Both flags are currently write-only in the host (a separate, acknowledged
dead-state item - docs/QSMC_AUDIT_2026-11-25.md AUD-08). That is exactly why the
fix has to be in the ARITHMETIC, not in a consumer: a future consumer must not
inherit a latched false.

Fix: the verdict is per-pass. Each call recomputes it from scratch, and a
disabled check publishes "not evaluated" instead of leaving a stale value.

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
HOST = ROOT / "nadir2.mq5"
DEPLOYED = ROOT / "MQL5" / "Indicators" / "nadir2.mq5"

for path in (HOST, DEPLOYED):
    src = path.read_text(encoding="utf-8", errors="replace")
    name = path.relative_to(ROOT).as_posix()

    # Find the DEFINITION, not the forward declaration at the top of the file:
    # the declaration ends with ")" and the definition is followed by a body.
    start = -1
    for m in re.finditer(r"void RunCausalGraphChecks\(const datetime closed_time\)", src):
        tail = src[m.end():m.end() + 40]
        if "{" in tail.split("\n")[0] or re.match(r"\s*\n\s*\{", tail):
            start = m.start()
            break
    check(start >= 0, "%s: RunCausalGraphChecks definition located" % name)
    if start < 0:
        continue
    end = src.find("\nbool ResolveCausalPath(", start)
    body = src[start:end if end > start else start + 4000]
    code = "\n".join(ln for ln in body.splitlines() if not ln.strip().startswith("//"))

    # F8-2b: the disabled branch must publish a definite state, not leave the
    # previous one standing.
    off = re.search(r"if\(!InpEnableCausalInvariantChecks\)\s*\{(.*?)\n\s*\}", code, re.S)
    check(off is not None, "%s: the disabled branch was found" % name)
    if off:
        disabled = off.group(1)
        check(re.search(r"g_causal_invariants_ok\s*=\s*true", disabled) is None,
              "%s: F8-2b a disabled check no longer claims the invariants hold" % name)

    # F8-2a: the enabled path recomputes the verdict unconditionally each pass.
    enabled = code[off.end():] if off else code
    check(re.search(r"g_causal_invariants_ok\s*=\s*ValidateCausalGraphInvariants\(", enabled),
          "%s: F8-2a the verdict is recomputed from the graph every pass" % name)
    check(re.search(r"if\s*\(\s*g_causal_invariants_ok\s*\)\s*return", enabled) is None,
          "%s: F8-2a a still-false flag cannot short-circuit a later pass" % name)

    # The replay audit must not be able to install a latched false either: it
    # reports, it does not decide.
    replay = src.find("incremental/full mismatch")
    check(replay > 0, "%s: the replay mismatch report located" % name)
    if replay > 0:
        window = src[max(0, replay - 900):replay]
        check(re.search(r"g_causal_invariants_ok\s*=\s*false", window) is None,
              "%s: F8-2a the replay audit no longer writes the invariant verdict" % name)

if FAILS:
    raise SystemExit("%d causal-verdict contract test(s) failed" % len(FAILS))
print("All causal-verdict contract checks passed; this is not an MQL5 compile.")
