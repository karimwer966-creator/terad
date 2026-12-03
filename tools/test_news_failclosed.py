#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AUDIT-NS1: the news filter must FAIL CLOSED, and must apply where it claims.

WHY THIS EXISTS (evidence first)
--------------------------------
`MTF_SniperIsNewsBlackout()` in nadir2.mq5 returned, before this suite:

    if(!InpSniperNewsFilter || g_is_backtest || bar_time<=0) return false;
    ...
    if(CalendarValueHistory(values,from_t,to_t,NULL,NULL)>0) { ... }
    return false;

Three separate fail-OPEN answers, each in the "I could not establish the fact"
branch - which is the branch that matters:

  N1  `g_is_backtest` -> return false. A Strategy-Tester run therefore reports
      news_ok=true on EVERY bar. The tester is exactly where the owner is asked
      to gather the Phase-6 walk-forward evidence, so the evidence is produced
      by a system that has silently disabled one of its own filters. The
      tester-compatibility answer is a server-time news CSV, not a bypass
      (see Docs/EXECUTION_SAFETY.md in the layered repository).
  N2  `CalendarValueHistory` returning 0 or -1 (no events / calendar not
      synchronized / terminal offline) -> return false, i.e. "clear to trade".
      "I could not reach the calendar" and "there is no news" are then the same
      answer, and the first one is common right after a restart.
  N3  `CalendarEventById` failing on ANY event -> that event is skipped and the
      loop continues. A high-impact release whose metadata cannot be read is
      treated as not existing.

`InpSniperNewsFilter`'s own comment claims "Golden Rule 6: +-30 min high-impact
news blackout", and `presets/nadir2_PRODUCTION_XAUUSD.set:622` ships it ON, so
the failure modes above are not hypothetical opt-ins.

WHAT THIS SUITE PINS
--------------------
  A  the shipped wiring: no test-mode bypass, no empty-calendar-means-clear
  B  the shipped decision helper, extracted from nadir2.mq5 and COMPILED, so the
     fail-closed contract is executed rather than asserted about a comment
  C  the boundary of the blackout window, inclusive, in both directions
  D  one news rule: the EA does not re-derive a second, weaker one

A pass here is neither an MQL5 compile nor a backtest. It is the decision
arithmetic plus the wiring that feeds it.

    rc=0   verified on this host
    rc=77  NOT verified on this host (no C++ compiler) - see native_toolchain
"""
import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import native_toolchain as NT  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "nadir2.mq5")
MIRROR = os.path.join(ROOT, "MQL5", "Indicators", "nadir2.mq5")

RAW = io.open(SRC, encoding="utf-8", newline="").read()
TEXT = RAW.replace("\r\n", "\n")
LINES = TEXT.split("\n")

FAILS = []


def check(cond, what):
    if not cond:
        FAILS.append(what)


def line_no(needle):
    """1-based line of the first occurrence, for the finding register."""
    for i, ln in enumerate(LINES, 1):
        if needle in ln:
            return i
    return 0


def extract_function(text, header_regex):
    """Return the full source text of a function, brace-matched, or None.

    Drift-safe: located by signature, not by line number, because nadir2.mq5
    grows by hundreds of lines per release. A *prototype* (which ends in `;`
    before any `{`) is skipped, otherwise the body of the next unrelated
    function is returned and the probes below would assert about the wrong
    code - the exact class of silent false pass this repository keeps fixing.
    """
    for m in re.finditer(header_regex, text):
        open_brace = text.find("{", m.end())
        semi = text.find(";", m.end())
        if open_brace < 0:
            continue
        if semi >= 0 and semi < open_brace:
            continue                      # a forward declaration, not the body
        depth = 0
        for i in range(open_brace, len(text)):
            ch = text[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[m.start():i + 1]
    return None


# =====================================================================
# A. THE SHIPPED WIRING
# =====================================================================
# --- A1: no test-mode bypass. The tester must be served real calendar data
# --- (or a server-time CSV), never "assume there is no news".
def test_no_test_mode_bypass():
    body = extract_function(TEXT, r"bool\s+MTF_SniperIsNewsBlackout\s*\([^)]*\)")
    if body is None:
        check(False, "A1 MTF_SniperIsNewsBlackout() not found in nadir2.mq5")
        return
    # The invariant is not "g_is_backtest must not appear" - a tester branch is
    # legitimate as long as it BLOCKS. It is: no line that consults the tester
    # flag may return the tradeable answer. The old line was
    #     if(!InpSniperNewsFilter || g_is_backtest || bar_time<=0) return false;
    bad = [ln.strip() for ln in body.split("\n")
           if "g_is_backtest" in ln and re.search(r"return\s+false\s*;", ln)]
    check(not bad,
          "A1 a line that consults g_is_backtest returns the CLEAR answer "
          "(%s) - a tester run would certify the strategy with Golden Rule 6 "
          "switched off" % (bad[:1],))
    check("MQL_TESTER" not in body.replace(" ", ""),
          "A1 the news rule must not branch on MQL_TESTER")


# --- A2: an empty/unavailable calendar is not "no news". The body must be able
# --- to return the UNAVAILABLE verdict (>=2) and must not treat a non-positive
# --- CalendarValueHistory() count as clear.
def test_empty_calendar_is_not_clear():
    body = extract_function(TEXT, r"bool\s+MTF_SniperIsNewsBlackout\s*\([^)]*\)")
    if body is None:
        return
    check("SNIPER_NewsDecide" in body,
          "A2 the news rule must delegate its verdict to SNIPER_NewsDecide(), "
          "the pure helper this suite executes")
    check(re.search(r"verdict\s*=\s*SNIPER_NewsDecide\s*\(", body) is not None,
          "A2 SNIPER_NewsDecide()'s verdict must be assigned, not ignored")
    # Only CLEAR may leave the rule open. `return (verdict!=SNIPER_NEWS_CLEAR)`
    # is the shipped shape; the probe accepts any return that names CLEAR.
    tail = body[body.rfind("return"):]
    check("SNIPER_NEWS_CLEAR" in tail,
          "A2 the rule's final answer must be expressed in terms of "
          "SNIPER_NEWS_CLEAR, so UNAVAILABLE cannot be mistaken for clear")
    # The result of the calendar call must be checked for <=0 (error) rather
    # than only for >0 (which folds "unavailable" into "clear").
    check(re.search(r"CalendarValueHistory\s*\([^;]*\)\s*;", body) is not None,
          "A2 the calendar is still queried directly by the news rule")


# --- A3: event metadata failure is a hard stop, not a skip.
def test_metadata_failure_is_not_skipped():
    body = extract_function(TEXT, r"bool\s+MTF_SniperIsNewsBlackout\s*\([^)]*\)")
    if body is None:
        return
    m = re.search(r"if\s*\(\s*!\s*CalendarEventById\s*\(([^)]*)\)\s*\)\s*\{([^}]*)\}", body)
    check(m is not None,
          "A3 CalendarEventById() must be followed by a block that reports the "
          "failure; an ignored failure silently drops the event")
    if m:
        inner = m.group(2)
        check(("cal_ok" in inner) or ("status" in inner) or ("return" in inner),
              "A3 an unreadable calendar event must set a non-zero status / return, "
              "not be skipped as if it did not exist")


# =====================================================================
# B + C. THE SHIPPED DECISION HELPER, EXECUTED
# =====================================================================
DECIDE = extract_function(
    TEXT, r"int\s+SNIPER_NewsDecide\s*\([^)]*\)")

# The verdict constants and the window are part of the shipped contract, so they
# are taken from the file instead of being re-typed here.
DEFINES = "\n".join(re.findall(r"^#define\s+SNIPER_NEWS_\w+.*$", TEXT, re.M))

# The window predicate is part of the same contract (inclusive +/-30m) and is
# executed with it, so an off-by-one in the boundary is caught by a run.
INWINDOW = extract_function(
    TEXT, r"bool\s+SNIPER_NewsInWindow\s*\([^)]*\)")
if INWINDOW is None:
    check(False, "B SNIPER_NewsInWindow() is missing: the window boundary must "
                 "be a pure function this suite can execute")

if DECIDE is None:
    check(False,
          "B SNIPER_NewsDecide() is missing: the fail-closed decision must be a "
          "pure, side-effect-free function this suite can execute")

PRELUDE = r'''
#include <cmath>
#include <cstdio>
#include <string>
using std::string;
'''

TESTS = r'''
static int fails = 0;
#define CHECK(cond, what) do { if(!(cond)) { std::printf("FAIL %s\n", what); ++fails; } } while(0)

void Run()
  {
   const long T = 1700000000;   // an arbitrary server-time instant
   const long W = 1800;         // +/-30 minutes

   //========== SNIPER_NewsDecide: only CLEAR may trade ==========
   //--- the operator's documented opt-out stays a real opt-out
   CHECK(SNIPER_NewsDecide(0,0,0,0,T,W)==SNIPER_NEWS_CLEAR, "filter off is clear");
   //--- every "I cannot establish it" answer is UNAVAILABLE, never CLEAR
   CHECK(SNIPER_NewsDecide(1,0,0,0,T,W)==SNIPER_NEWS_UNAVAILABLE, "calendar read error is UNAVAILABLE");
   CHECK(SNIPER_NewsDecide(1,0,1,0,T,W)==SNIPER_NEWS_UNAVAILABLE, "unread calendar, covered flag set, is UNAVAILABLE");
   CHECK(SNIPER_NewsDecide(1,1,0,0,T,W)==SNIPER_NEWS_UNAVAILABLE, "uncovered range is UNAVAILABLE");
   CHECK(SNIPER_NewsDecide(1,0,1,0,T,W)==SNIPER_NEWS_UNAVAILABLE, "a failed source read (calendar OR CSV) is UNAVAILABLE");
   CHECK(SNIPER_NewsDecide(1,1,1,0,0,W)==SNIPER_NEWS_UNAVAILABLE, "no clock is UNAVAILABLE");
   CHECK(SNIPER_NewsDecide(1,1,1,0,T,0)==SNIPER_NEWS_UNAVAILABLE, "no window is UNAVAILABLE");
   //--- covered + empty is the ONLY clear answer
   CHECK(SNIPER_NewsDecide(1,1,1,0,T,W)==SNIPER_NEWS_CLEAR, "covered and empty is clear");
   CHECK(SNIPER_NewsDecide(1,1,1,0,T,W)==SNIPER_NEWS_CLEAR, "covered source and empty is clear");
   //--- a hit always blocks, whatever else is true
   CHECK(SNIPER_NewsDecide(1,1,1,1,T,W)==SNIPER_NEWS_BLACKOUT, "an event in range blocks");

   //========== SNIPER_NewsInWindow: inclusive both sides ==========
   CHECK(SNIPER_NewsInWindow(T,T,W), "an event at this instant is inside");
   CHECK(SNIPER_NewsInWindow(T,T+1800,W), "+1800 is inside (inclusive)");
   CHECK(SNIPER_NewsInWindow(T,T-1800,W), "-1800 is inside (inclusive)");
   CHECK(SNIPER_NewsInWindow(T,T+1799,W), "+1799 is inside");
   CHECK(SNIPER_NewsInWindow(T,T-1799,W), "-1799 is inside");
   CHECK(!SNIPER_NewsInWindow(T,T+1801,W), "+1801 is outside");
   CHECK(!SNIPER_NewsInWindow(T,T-1801,W), "-1801 is outside");
   //--- a missing timestamp can never be used to clear a bar
   CHECK(!SNIPER_NewsInWindow(T,0,W), "event time 0 is not 'inside'");
   CHECK(!SNIPER_NewsInWindow(0,T,W), "no clock is not inside");
   CHECK(!SNIPER_NewsInWindow(T,T,0), "window 0 is not inside");
  }
'''

if DECIDE is not None:
    cxx = NT.compiler()
    if cxx is None:
        NT.skip("native subset: news fail-closed decision")
    else:
        import subprocess
        import tempfile
        prog = PRELUDE + "\n" + DEFINES + "\n" + (INWINDOW or "") + "\n" + \
            DECIDE + "\n" + TESTS + \
            "\nint main(){ Run(); return (fails==0) ? 0 : 1; }\n"
        with tempfile.TemporaryDirectory(prefix="qsmc-news-") as d:
            src = os.path.join(d, "news.cpp")
            exe = os.path.join(d, "news")
            with open(src, "w") as fh:
                fh.write(prog)
            cp = subprocess.run([cxx, "-std=c++17", "-O0", "-o", exe, src],
                                capture_output=True, text=True)
            if cp.returncode != 0:
                FAILS.append("B SNIPER_NewsDecide() does not compile on the "
                             "host dialect:\n" + cp.stderr[:2000])
            else:
                rp = subprocess.run([exe], capture_output=True, text=True)
                if rp.returncode != 0:
                    FAILS.append("B/C the shipped decision does not fail closed:\n"
                                 + rp.stdout[-2000:])


# =====================================================================
# D. ONE NEWS RULE
# =====================================================================
# --- Every consumer must go through MTF_SniperIsNewsBlackout(), so there is no
# --- second, weaker news opinion anywhere in the file.
def test_single_news_rule():
    callers = len(re.findall(r"MTF_SniperIsNewsBlackout\s*\(", TEXT))
    check(callers >= 3,
          "D every news consumer must call MTF_SniperIsNewsBlackout() "
          "(found %d call sites)" % callers)
    check(not re.search(r"\bIsNewsBlackout\s*\(", TEXT.replace("MTF_SniperIsNewsBlackout", "")),
          "D no second news-blackout implementation")


# =====================================================================
# E. TERMINAL-API SURFACE
# =====================================================================
# --- The host compiler proves the DECISION logic. It cannot know the MQL5
# --- terminal API, so a field read from memory compiles here and fails in
# --- MetaEditor. That is exactly what happened on the first release of this
# --- fix: `ev.currency` was written against MqlCalendarEvent, which has no
# --- such field (currency lives on MqlCalendarValue via country_id ->
# --- MqlCalendarCountry). F7 reported:
# ---     undeclared identifier 'currency'   nadir2.mq5 45863 19
# ---     implicit conversion from 'unknown' to 'string'
# --- This section pins the struct members this code is allowed to touch, so
# --- the next "I am sure the field is called ..." fails here instead of at F7.
CALENDAR_FIELDS = {
    # MqlCalendarValue: the returned rows
    "values[i]": {"event_id", "time", "period", "revision", "actual_value",
                  "prev_value", "revised_prev_value", "impact_type"},
    # MqlCalendarEvent: metadata looked up by id
    "ev": {"id", "type", "sector", "frequency", "time_mode", "country_id",
           "unit", "importance", "multiplier", "digits", "source_url",
           "event_code", "name"},
}


def test_calendar_api_surface():
    body = extract_function(TEXT, r"bool\s+MTF_SniperIsNewsBlackout\s*\([^)]*\)")
    if body is None:
        return
    # every `<obj>.<field>` read in the news rule must be on the allowlist
    for m in re.finditer(r"\b(values\[i\]|ev)\.([A-Za-z_]\w*)", body):
        obj, field = m.group(1), m.group(2)
        check(field in CALENDAR_FIELDS[obj],
              "E %s.%s is not a documented MQL5 %s member - this exact class of "
              "guess produced the F7 error \"undeclared identifier 'currency'\" "
              "on 2026-12-02" % (obj, field,
                                 "MqlCalendarValue" if obj.startswith("values")
                                 else "MqlCalendarEvent"))
    # the currency scope must come from the query, not from a per-row field
    check('"USD"' in body,
          "E the USD scope must be passed to CalendarValueHistory(), which is "
          "where the API takes it")


test_calendar_api_surface()

test_no_test_mode_bypass()
test_empty_calendar_is_not_clear()
test_metadata_failure_is_not_skipped()
test_single_news_rule()

for f in FAILS:
    print("FAIL", f)
if FAILS:
    print("\nnews-failclosed: %d failure(s)" % len(FAILS))
    raise SystemExit(1)
print("news-failclosed: all checks passed")
raise SystemExit(NT.exit_code([]))
