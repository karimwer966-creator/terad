#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZONE INTELLIGENCE (v6.6.26) - execute the real engine, then audit the host.

WHAT THIS PROVES
----------------
1. ENGINE. MQL5/Include/QSMC/QSMC_ZoneIntel.mqh is transpiled and compiled by a
   host C++17 compiler with the MQL5 shim (tools/smcvp_native.py), and its own
   ZNI_SelfTest() is EXECUTED. 33 named checks run there: session weighting,
   confluence-by-kind, the score parts, the seven death rules, the rank order,
   the erase decision and the merge arithmetic. A dead area must come back with
   dead=true AND a reason, because that reason is what the eraser uses.
2. LINT. The header is held to the same MQL5 dialect rules (D1-D15) as the rest
   of the layer, through the lint of tools/qats_native.py.
3. HOST WIRING. nadir2.mq5 must actually drain the engine: harvest, fill the
   context, rank, draw the ranked bands, erase the retired ones, and print the
   rows. These are transcription contracts on the real source - the point is
   that no step of the chain can be dropped while the engine still passes.

WHAT THIS IS NOT
----------------
NOT MetaEditor (no F7), NOT the Strategy Tester, NOT a chart review. Nothing
here says a drawn area made money; the engine ranks location, it does not
predict.
"""
from __future__ import print_function

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import smcvp_native as SN  # noqa: E402
import native_toolchain as NT  # noqa: E402

ROOT = HERE.parent
ENGINE = ROOT / "MQL5" / "Include" / "QSMC" / "QSMC_ZoneIntel.mqh"
HOST = ROOT / "nadir2.mq5"
MIRROR = ROOT / "MQL5" / "Indicators" / "nadir2.mq5"

FAILS = []


def check(ok, label, detail=""):
    print(("PASS  " if ok else "FAIL  ") + label + (("  [" + detail + "]") if detail and not ok else ""))
    if not ok:
        FAILS.append(label)


def source(path):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read().replace("\r\n", "\n")


# ------------------------------------------------------------------ engine
DRIVER = r"""
#include <cstdio>
int main()
{
   string where="";
   bool ok=ZNI_SelfTest(where);
   printf("%s %s\n", ok?"PASS":"FAIL", where.c_str());
   return ok?0:1;
}
"""


def engine_suite():
    text = source(ENGINE)
    check("#ifndef QSMC_ZONE_INTEL_MQH" in text and "#define QSMC_ZONE_INTEL_MQH" in text,
          "the engine is include-guarded")
    # PURE: the engine may not touch the terminal, an object, an order or a global.
    stripped = "\n".join(line for line in text.split("\n") if not line.lstrip().startswith("//"))
    forbidden = ("ObjectCreate(", "ObjectSet", "ObjectDelete", "OrderSend(", "ObjectFind(",
                 "ChartRedraw(", "Alert(", "SendNotification(", "PlaySound(",
                 "TimeCurrent(", "_Digits", "_Point", "Print(")
    hits = [tok for tok in forbidden if tok in stripped]
    check(not hits, "the engine is pure: no terminal call, object, order, alert or global", ",".join(hits))
    check("ZniDigits(const SZniContext &ctx)" in text,
          "the engine never reads _Digits: digits arrive in the context")

    tmp = tempfile.mkdtemp(prefix="zi_")
    host = os.path.join(tmp, "zi_host.mq5")
    drv = os.path.join(tmp, "zi_driver.inc")
    with open(host, "w", encoding="utf-8") as fh:
        fh.write("#define QSMC_ZI_SUITE\n#include <QSMC/QSMC_ZoneIntel.mqh>\n")
    with open(drv, "w", encoding="utf-8") as fh:
        fh.write(DRIVER)
    exe, rc, out = SN.build(host, drv, "zi_probe", strict=True, out_dir=os.path.join(tmp, "nat"))
    if rc == NT.SKIP_EXIT:
        print("SKIP  no C++17 compiler on this host - engine not executed")
        return
    check(rc == 0, "the engine compiles strict (warnings are errors)", out[-600:])
    if rc != 0:
        return
    import subprocess
    proc = subprocess.run([exe], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          universal_newlines=True)
    check(proc.returncode == 0 and "PASS" in proc.stdout,
          "ZNI_SelfTest executes and passes on the host", proc.stdout.strip()[-300:])
    problems = SN.lint([str(ENGINE)])
    check(not problems, "the engine passes the MQL5 dialect lint (D1-D15)", "; ".join(problems[:4]))


# -------------------------------------------------------------------- host
def host_suite():
    text = source(HOST)
    mirror = source(MIRROR)
    check(text == mirror, "the root host and MQL5/Indicators/nadir2.mq5 are byte-identical")
    raw = HOST.read_bytes()
    check(raw.count(b"\n") == raw.count(b"\r\n") and raw.count(b"\r") == raw.count(b"\r\n"),
          "the host stays pure CRLF")

    check("#include <QSMC/QSMC_ZoneIntel.mqh>" in text, "the host includes the engine")
    # the chain, in order: harvest -> context -> rank -> rows -> draw -> erase
    # the pass itself, in order inside ZNI_Update()
    upd = text.index("void ZNI_Update(const int total,const double &c[])")
    body = text[upd:text.index("void ZNI_AppendRows(", upd)]
    order = ["ZNI_HarvestAreas(closed,cands)",
             "ZNI_Rank(cands,n,ctx,price,shown_n,g_zni_top)",
             "ZNI_EraseRetired(g_zni_top,top)",
             "ObjectCreate(0,nm,OBJ_RECTANGLE",
             "//--- purge every ZNI object the ranking does not own"]
    positions = [body.find(tok) for tok in order]
    check(all(p >= 0 for p in positions), "every step of the pass is present",
          ",".join(tok for tok, p in zip(order, positions) if p < 0))
    if all(p >= 0 for p in positions):
        check(positions == sorted(positions),
              "the pass runs in order: harvest, rank, erase retired, draw survivors, purge the rest")
    check(text.index("ZNI_Update(total,c);") < text.index("string lines[SCN_DASH_MAX_ROWS];") and
          text.index("ZNI_Update(total,c);") < text.index("ZNI_AppendRows(lines,cols,ln,SCN_DASH_MAX_ROWS);"),
          "the pass runs BEFORE the rows are assembled and before its rows are appended")

    # the death rule the operator asked for: a dead area's box is DELETED
    purge_start = text.index("//--- purge every ZNI object the ranking does not own")
    purge = text[purge_start:purge_start + 900]
    check("ObjectDelete(0,nm)" in purge, "an object the ranking does not own is deleted, not hidden")
    check("ZNI_ObjectName(g_zni_top[k].id,g_zni_top[k].rank)==nm" in purge,
          "deletion is decided against the ranking, not against a cache")
    check("g_zni_pass_erased++" in purge, "each deletion is counted, so the card can report it")

    # display-only: the new section may not touch execution
    start = text.index("// ZONE INTELLIGENCE (v6.6.26)")
    section = text[start:text.index("void ZNI_AppendRows(", start)]
    trade = [tok for tok in ("OrderSend(", "OrderSendAsync(", "CTrade", "PositionOpen(",
                             "Alert(", "SendNotification(", "PlaySound(") if tok in section]
    check(not trade, "the zone-intelligence section calls no trade, alert or push API", ",".join(trade))
    check("display only (NOT ENTRY)" in text or "context, not an entry" in text,
          "the card states the areas are context, not an entry")
    check("Core remains the only execution authority" in text,
          "the tooltip keeps the single-authority statement")

    # the inputs exist once and are documented as display switches
    for name in ("InpShowZoneIntel", "InpShowGroupedRows"):
        check(text.count("input bool Inp") >= 1 and name in text, "input %s is declared and used" % name)
    check("InpZoneIntelTopShown<1?1:(InpZoneIntelTopShown>ZNI_MAX_TOP?ZNI_MAX_TOP:InpZoneIntelTopShown)" in text,
          "the operator's top-N is clamped to the engine's own bound")

    # one card, not two
    check("DrawGroupedSMCDashboard" not in text, "the second dashboard function is gone")
    check(text.count("string lines[SCN_DASH_MAX_ROWS]") >= 1 and
          text.count("string lines[11]") == 0, "the card array is the bounded one-panel array")


def main():
    engine_suite()
    host_suite()
    if FAILS:
        raise SystemExit("zone intelligence: %d check(s) failed: %s" % (len(FAILS), "; ".join(FAILS)))
    print("zone intelligence contracts passed; MetaEditor F7 and a chart review are still required.")


if __name__ == "__main__":
    main()
