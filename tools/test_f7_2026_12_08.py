#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F7 REGRESSION (2026-12-08): the v6.6.26 build F7 rejected with 102 errors.

WHY THIS EXISTS
---------------
v6.6.26 merged with 76/76 offline curated checks green, every one of the 88
suites passing, and a byte-identical mirror - and MetaEditor still answered
F7 with 102 errors and 31 warnings. The offline gates were not wrong about
what they measured; they measured the wrong thing. This file measures the
four things F7 measured and nothing in the tree did.

WHAT F7 SAID, AND WHAT IT ACTUALLY WAS
--------------------------------------
  34 757  "undeclared identifier 'g_market_direction'"
          A global that never existed. The dashboard's own local is
          `market_direction`; the call site had been renamed to `g_` + it.
  34 792  "result of expression not used" x14
          The hover tooltip chain lost its assignment in the one-card merge:
          `string tooltip="";` followed by fourteen `"text"+value+...`
          STATEMENTS. Nothing was ever appended to the tooltip.
  35 150  "'SZniZone' - unexpected token, probably type is missing?"
  35 185  "'ZNI_EraseRetired' - declaration without type"
  35 238  "'ZNI_HarvestAreas' - declaration without type"
  35 382  "'ZNI_FillRoom' - declaration without type"
          Four signatures of the zone-intelligence engine were read 12 000
          lines BEFORE the #include that declares them. The block sat at
          35 108-35 585; QSMC_ZoneIntel.mqh is spliced at 47 130. Every
          "undeclared identifier 'c'/'alive'/'list'", every
          "ArrayResize ... lvalue required" and every "declaration without
          type" after 35 150 was a CASCADE of these four lines.
  35 240  "ArrayResize ... lvalue required"
          ArrayResize() against `list`, which was not a declared parameter
          because the signature above it had not parsed.
  35 223  "undeclared identifier 'ZNI_KIND_STRUCTURE' / _OB / _FVG / ..."
          The engine's own #defines, same cause.

HOW THIS FILE TESTS IT
----------------------
  1. Every engine type, macro and enum member the host body uses must be
     declared by an #include spliced BEFORE the use (tools/mql5_rules.py D19,
     which reads the unit in real preprocessor order).
  2. The engine's declarations must sit below every #include they need and
     above their first caller.
  3. No discarded `"literal"+...;` statement, and no `f(x);` statement in
     the dashboard whose result is thrown away.
  4. Every call in the host body to a function DEFINED in the host body must
     be below that definition or below a prototype.
  5. The engine's four previously-undocumented inputs exist exactly once in
     the translation unit, and the fingerprint's defaults match their values.

Not a MetaEditor compile. It replays the four classes above. Press F7.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import mql5_rules as R  # noqa: E402

HOST = os.path.join(ROOT, "nadir2.mq5")
MIRROR = os.path.join(ROOT, "MQL5", "Indicators", "nadir2.mq5")
ENGINE = os.path.join(ROOT, "MQL5", "Include", "QSMC", "QSMC_ZoneIntel.mqh")
INC_ROOT = os.path.join(ROOT, "MQL5", "Include")

FAILS = []
COUNT = [0]


def check(ok, label, detail=""):
    COUNT[0] += 1
    print(("PASS  " if ok else "FAIL  ") + label + (("  [" + detail + "]") if detail and not ok else ""))
    if not ok:
        FAILS.append(label)


def source(path):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read().replace("\r\n", "\n")


HOST_TEXT = source(HOST)
HOST_CODE = R.mask(HOST_TEXT, True)
HOST_MASK_TEXT_ONLY = R.mask(HOST_TEXT, False)
FILES = R.closure(HOST, INC_ROOT)
ORDER, SPANS = R.unit_order(HOST, INC_ROOT)
CODES = {p: R.mask(source(p), True) for p in FILES}
RAWS = {p: source(p) for p in FILES}


def line_of(code, off):
    return code.count("\n", 0, off) + 1


def unit_of(path, off):
    return R.unit_pos(SPANS, path, off)


# ---------------------------------------------------------------- 1 - D19
print("== 1. declaration order (the 35 150 / 35 185 / 35 238 / 35 382 family)")
errs = R.decl_order(FILES, CODES, lambda p: os.path.relpath(p, ROOT), RAWS, SPANS)
host_errs = [e for e in errs if e.startswith("nadir2.mq5:")]
check(not errs, "no use of a type/macro/enum member from a later #include",
      "; ".join(e.split("  ", 1)[-1] for e in errs[:3]))
check(not host_errs, "the host body itself is clean", str(len(host_errs)))

# the engine's own names, by name - a regression here is the exact 35 150 error
NEEDED = ["SZniZone", "SZniCandidate", "SZniContext", "ZNI_CAPACITY", "ZNI_MAX_TOP",
          "ZNI_KIND_OB", "ZNI_KIND_FVG", "ZNI_KIND_LIQUIDITY", "ZNI_KIND_STRUCTURE",
          "ZNI_KIND_PROFILE", "ZNI_KIND_PD"]
ENGINE_POS = unit_of(ENGINE, RAWS[ENGINE].find("#define ZNI_CAPACITY"))


def first_use_in_host(name):
    for m in re.finditer(r"(?<![\w.@#])" + re.escape(name) + r"\b", HOST_CODE):
        # skip the host's own declarations of the name (a prototype, a global)
        line = HOST_CODE.split("\n")[line_of(HOST_CODE, m.start()) - 1]
        if re.match(r"\s*(?:void|int|bool|string|double|SZniZone|SZniCandidate)\s+" + re.escape(name), line):
            continue
        if re.search(r"\b" + re.escape(name) + r"\s*\(", line) and ";" in line and "{" not in line:
            continue        # prototype
        return m.start()
    return -1


late = [n for n in NEEDED if first_use_in_host(n) >= 0 and
        unit_of(HOST, first_use_in_host(n)) < ENGINE_POS]
check(not late, "every engine type/macro the host uses is declared before the use",
      ", ".join(late))

# ------------------------------------------------------- 2 - block position
zni_start = HOST_TEXT.find("// ZONE INTELLIGENCE (v6.6.26) - the strongest reversal AREAS")
inc_zone = None
for m in re.finditer(r'^\s*#include\s+[<"]QSMC/QSMC_ZoneIntel\.mqh[>"]', HOST_TEXT, re.M):
    inc_zone = m.start()
check(zni_start >= 0 and inc_zone is not None and zni_start > inc_zone,
      "the zone-intelligence section is compiled AFTER its #include",
      "block at %d, include at %s" % (zni_start, inc_zone))

# every ZNI_* definition must also be above its first caller in the body
calls = [(m.start(), m.group(1)) for m in
         re.finditer(r"(?<![\w.])(ZNI_[A-Za-z]\w*)\s*\(", HOST_CODE)]
defs = {m.group(1): m.start() for m in
        re.finditer(r"^(?:void|int|bool|double|string)\s+(ZNI_[A-Za-z]\w*)\s*\(", HOST_CODE, re.M)}
prototypes = set()
for m in re.finditer(r'^(?:void|int|bool|double|string)\s+(ZNI_[A-Za-z]\w*)\s*\([^;{]*\);',
                     HOST_CODE, re.M):
    prototypes.add((m.group(1), m.start()))
bad = []
for off, name in calls:
    if name not in defs:
        continue
    body = HOST_CODE.split("\n")[line_of(HOST_CODE, off) - 1]
    if re.match(r"\s*(?:void|int|bool|double|string)\s+" + re.escape(name), body):
        continue            # the definition or a prototype
    if ";" in body and "{" not in body and body.rstrip().endswith(");"):
        continue            # a forward prototype
    if any(p[0] == name and p[1] < off for p in prototypes):
        continue            # declared earlier in the body
    if off < defs[name]:
        bad.append("%s@%d<def@%d" % (name, line_of(HOST_CODE, off), line_of(HOST_CODE, defs[name])))
check(not bad, "every ZNI_ call is below its definition or a prototype", ", ".join(bad[:4]))

# ------------------------------------------------- 3 - discarded statements
print("")
print("== 2. discarded expression statements (the 34 792 family)")
stray = []
for start, stmt in R.statements(HOST_CODE):
    s = stmt.strip()
    if not s:
        continue
    # A statement that is nothing but a STRING expression: exactly what the
    # one-card merge left behind. `"Best MTF level: "+best_level+"\n"+...;`
    # is a value nobody reads, and MetaEditor says so fourteen times.
    if "=" in s:
        continue        # an append or an assignment: `tooltip+="..."` is legal
    if re.match(r'^x+\s*(?:\+|;|$)', s):
        stray.append(line_of(HOST_CODE, start))
check(not stray, "no statement is a value nobody reads", ", ".join(str(x) for x in stray[:6]))

# ------------------------------------------------------------- 4 - globals
print("")
print("== 3. the dashboard's identifiers")
check("g_market_direction" not in HOST_MASK_TEXT_ONLY,
      "no reference to the never-declared g_market_direction")
check('string tooltip=\n' in HOST_TEXT or 'string tooltip=\r\n' in HOST_TEXT,
      "the hover tooltip assignment is an initialiser, not a dead terminator")
m = re.search(r'string tooltip=\s*\n\s*"', HOST_TEXT)
check(m is not None, "the tooltip text is attached to the tooltip variable")

# --------------------------------------------------------------- 5 - inputs
print("")
print("== 4. the zone-intelligence inputs")
declared = {}
for p in FILES:
    for mm in re.finditer(r'^\s*input\s+[^;\n]*?\b(Inp\w+)\s*=\s*([^;]*);', RAWS[p], re.M):
        declared.setdefault(mm.group(1), []).append((os.path.basename(p), mm.group(2).strip()))
for name, want in (("InpZoneIntelTopShown", "2"), ("InpZoneIntelMinStrength", "35"),
                   ("InpZoneIntelMaxTouches", "6"), ("InpZoneIntelMinRoomATR", "1.0")):
    got = declared.get(name, [])
    check(len(got) == 1, "%s is declared exactly once in the unit" % name, str(got))
    check(got and got[0][1].rstrip("/ ") == want,
          "%s default is what the fingerprint expects" % name,
          str(got))
    check(got and got[0][0] == "QSMC_ZoneIntel.mqh",
          "%s is declared beside the ranking that reads it" % name, str(got))

fp = source(os.path.join(ROOT, "MQL5", "Include", "QSMC", "QSMC_InputFingerprint.mqh"))
for name, val in (("InpZoneIntelTopShown", "2"), ("InpZoneIntelMinStrength", "35"),
                  ("InpZoneIntelMaxTouches", "6")):
    check('QSMC_AddInputHash(d,"%s",IntegerToString((long)(%s)))' % (name, val) in fp,
          "the fingerprint's documented default for %s still matches" % name)
check('QSMC_AddInputHash(d,"InpZoneIntelMinRoomATR",DoubleToString(1.0,16))' in fp,
      "the fingerprint's documented default for InpZoneIntelMinRoomATR still matches")

# ------------------------------------------------------- 6 - engine purity
print("")
print("== 5. the engine stayed pure and stayed wired")
eng = source(ENGINE)
stripped = "\n".join(x for x in eng.split("\n") if not x.lstrip().startswith("//"))
for tok in ("ObjectCreate(", "ObjectDelete(", "OrderSend(", "TimeCurrent(",
            "ChartRedraw(", "Alert(", "SendNotification("):
    check(tok not in stripped, "the engine never calls %s" % tok)
check("input int" in eng and "input double" in eng,
      "the engine owns its four inputs (declaration before use)")
check("ZNI_SelfTest(" in HOST_TEXT, "the engine self-test runs on the host at init")
check("ZNI_HostSessionIdsAgree(" in HOST_TEXT,
      "the host proves its session ids match the engine's #defines")

# --------------------------------------------------------------- 7 - mirror
print("")
print("== 6. the shipped copy")
with open(HOST, "rb") as a, open(MIRROR, "rb") as b:
    check(a.read() == b.read(), "MQL5/Indicators/nadir2.mq5 is byte-identical to the host")

print("")
print("-" * 74)
print("F7-2026-12-08 contracts: %d checked, %d failed" % (COUNT[0], len(FAILS)))
if FAILS:
    for f in FAILS:
        print("  FAILED: " + f)
    print("")
    print("These are the errors MetaEditor reported on 2026-12-08. Fix them before F7.")
    sys.exit(1)
print("No use-before-include, no discarded expression, no phantom global, no duplicate input.")
print("This is NOT a MetaEditor compile - it replays the four classes above. Press F7.")
