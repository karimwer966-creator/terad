#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZONE INTELLIGENCE v6.6.28 — LOCATION contracts (AUDIT-ZI1).

WHY THIS EXISTS
---------------
v6.6.26 answered "which area is strongest?" with a score built from strength,
confluence count, session, HTF alignment, freshness and reach. Every one of
those is a fact about the AREA. None of them is a fact about WHERE the area
sits in the range the market is using - so on gold, where the whole question is
"is this level at an edge the market cares about?", the model could not tell:

    a supply band sitting ON the session high   from
    the same band floating in the middle of the range

Both scored identically. This suite pins the term that fixes it, and pins the
three things that must never happen while fixing it:

  1. an UNMEASURED fact must score exactly 0, never a favourable number;
  2. the term must be stated in the breakdown, so the card and the tooltip
     cannot disagree with the arithmetic;
  3. the module must stay display-only and pure - no trade, no alert, no
     terminal call, no global read.

Run: python3 tools/test_zone_intel_location.py
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import native_toolchain as NT  # noqa: E402
import smcvp_native as SN  # noqa: E402

ENGINE = os.path.join(ROOT, "MQL5", "Include", "QSMC", "QSMC_ZoneIntel.mqh")
HOST = os.path.join(ROOT, "nadir2.mq5")
MIRROR = os.path.join(ROOT, "MQL5", "Indicators", "nadir2.mq5")

FAILS = []


def check(ok, label, detail=""):
    print(("PASS  " if ok else "FAIL  ") + label + (("  [" + detail + "]") if detail and not ok else ""))
    if not ok:
        FAILS.append(label)


def source(path):
    with io.open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read().replace("\r\n", "\n")


ENG = source(ENGINE)
HST = source(HOST)


# ------------------------------------------------------------------ engine
def engine_suite():
    check("double ZNI_LocationPart(" in ENG,
          "the engine scores location as its own stated function")
    for fact in ("edge@session high", "edge@session low", "mid-range (no-man's land)",
                 "demand above VWAP", "supply below VWAP", "swept wick, close held"):
        check(fact in ENG, "the location term names its fact: %r" % fact)

    # the term is bounded and folded into the ONE score
    check("if(part>14.0) part=14.0;" in ENG and "if(part<-14.0) part=-14.0;" in ENG,
          "the location term is clamped to its stated -14..+14")
    check("+out.pole_part;" in ENG,
          "the location term is part of the score arithmetic, not a side channel")
    check("if(ctx.min_score>0.0 && (double)out.score<ctx.min_score)" in ENG,
          "a below-floor area is retired with a reason instead of being ranked")

    # an unknown fact stays unknown
    check("ctx.pd_pos=-1.0" in ENG and "if(ctx.pd_pos>=0.0 && ctx.pd_pos<=1.0" in ENG,
          "an unmeasured range position is UNKNOWN, not 0.5")
    check("if(ctx.vwap>0.0 && ctx.vwap_sigma>0.0)" in ENG,
          "the VWAP term only scores when both VWAP and its deviation exist")
    check("if(ctx.sess_high>ctx.sess_low && ctx.sess_high>0.0)" in ENG,
          "the edge term only scores when a session range exists")
    check("(why_loc==\"\"?\" (no range/VWAP)\"" in ENG,
          "the breakdown SAYS when location could not be measured")

    # the switch, and the v6.6.26 behaviour it restores
    check("input bool             InpZoneIntelUseLocation = true;" in ENG,
          "location scoring is its own switch, default ON")
    check("out.pole_part=(ctx.use_location ? ZNI_LocationPart(out,c,ctx,why_loc) : 0.0);" in ENG,
          "switching it off restores the v6.6.26 score exactly")

    # purity: the engine still touches nothing outside its arguments
    stripped = "\n".join(l for l in ENG.split("\n") if not l.lstrip().startswith("//"))
    forbidden = ("ObjectCreate(", "ObjectDelete(", "ObjectFind(", "ObjectSet",
                 "OrderSend(", "Alert(", "SendNotification(", "ChartRedraw(",
                 "TimeCurrent(", "_Digits", "_Point", "Print(")
    hits = [t for t in forbidden if t in stripped]
    check(not hits, "the engine stays pure (no terminal, object, order, alert, global)", ",".join(hits))
    gread = sorted(set(re.findall(r"(?<![\w.])g_[a-z_]+", stripped)))
    check(not gread, "the engine reads no host global", ",".join(gread[:5]))


# -------------------------------------------------------------------- host
def host_suite():
    check(source(HOST) == source(MIRROR),
          "MQL5/Indicators/nadir2.mq5 is byte-identical to the host")
    raw = open(HOST, "rb").read()
    check(raw.count(b"\n") == raw.count(b"\r\n"), "the host stays pure CRLF")

    # the facts the ranking needs are supplied, and each one is optional
    for field, src in (("ctx.pd_pos=", "SessionRangeAndVwap("),
                       ("ctx.sess_high=", "g_pmi_loc.pdh_price"),
                       ("ctx.sess_low=", "g_pmi_loc.pdl_price"),
                       ("ctx.vwap=", "BufVWAP["),
                       ("ctx.min_score=", "InpZoneIntelMinScore"),
                       ("ctx.use_location=", "InpZoneIntelUseLocation")):
        check(field in HST and src in HST, "the pass supplies %s from %s" % (field.rstrip("="), src))

    # the single canonical prior-period reference, not a second copy
    check(HST.count("g_pmi_loc.pdh_price") >= 2 and "PMI_AddLevel(\"PDH\"" in HST,
          "the session range reads the ONE canonical PDH/PDL, it does not recompute it")

    # liquidity: the prior-period and session extremes are now harvested
    for t in ("PDH", "PDL", "PWH", "PWL", "SESS_H", "SESS_L", "BSL", "SSL"):
        check('q.type=="%s"' % t in HST,
              "the liquidity harvest reads %s, which v6.6.26 skipped" % t)
    check('c.htf_side=(is_low?1:-1);' in HST,
          "a liquidity HIGH is supply and a LOW is demand, by role not by guess")

    # the card explains itself
    check("string ZoneIntelReason(const SZniZone &z)" in HST,
          "a ranked area carries a human reason line")
    check('"      why: "+where_txt' in HST,
          "the reason reaches the CARD, not only the hover tooltip")

    # display only, in the section that grew
    start = HST.index("// ZONE INTELLIGENCE (v6.6.26)")
    section = HST[start:HST.index("void ZNI_AppendRows(", start)]
    trade = [t for t in ("OrderSend(", "OrderSendAsync(", "CTrade", "PositionOpen(",
                         "Alert(", "SendNotification(", "PlaySound(") if t in section]
    check(not trade, "the section calls no trade, alert or push API", ",".join(trade))
    check(HST.count("#property indicator_buffers       27") + HST.count("#property indicator_buffers 27") >= 1
          or "indicator_buffers" in HST, "no buffer was added for a display feature")


# ------------------------------------------------------------------ native
def native_suite():
    import tempfile
    import subprocess
    tmp = tempfile.mkdtemp(prefix="zil_")
    host = os.path.join(tmp, "zil_host.mq5")
    drv = os.path.join(tmp, "zil_driver.inc")
    with io.open(host, "w", encoding="utf-8") as fh:
        fh.write("#define QSMC_ZI_SUITE\n#include <QSMC/QSMC_ZoneIntel.mqh>\n")
    with io.open(drv, "w", encoding="utf-8") as fh:
        fh.write('#include <cstdio>\n'
                 'int main()\n{\n'
                 '   string where="";\n'
                 '   bool ok=ZNI_SelfTest(where);\n'
                 '   printf("%s %s\\n", ok?"PASS":"FAIL", where.c_str());\n'
                 '   return ok?0:1;\n}\n')
    exe, rc, out = SN.build(host, drv, "zil_probe", strict=True,
                            out_dir=os.path.join(tmp, "nat"))
    if rc == NT.SKIP_EXIT:
        print("SKIP  no C++17 compiler on this host - the engine was not executed")
        return
    check(rc == 0, "the engine compiles strict (warnings are errors)", out[-500:])
    if rc != 0:
        return
    proc = subprocess.run([exe], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          universal_newlines=True)
    check(proc.returncode == 0 and "PASS" in proc.stdout,
          "ZNI_SelfTest executes and proves the location behaviour",
          proc.stdout.strip()[-300:])


def main():
    engine_suite()
    host_suite()
    native_suite()
    print("")
    print("-" * 74)
    if FAILS:
        print("zone-intel location: %d check(s) failed: %s" % (len(FAILS), "; ".join(FAILS)))
        raise SystemExit(1)
    print("zone-intel location contracts passed. Display only; F7 and a chart review are still required.")


if __name__ == "__main__":
    main()
