//+------------------------------------------------------------------+
//|                                              QSMC_ZoneIntel.mqh  |
//|  ZONE INTELLIGENCE - the strongest reversal areas, ranked on      |
//|  CONFLUENCE + SESSION + FRESHNESS, and the death rules that       |
//|  retire an area instead of leaving it on the chart forever.       |
//|                                                                   |
//|  WHY IT EXISTS                                                    |
//|  The chart already knows a great deal about location: the ZRE     |
//|  zone registry, order blocks, fair value gaps, the liquidity      |
//|  ledger, the volume profile and the daily/weekly extremes. It has |
//|  no single answer to the only question a discretionary gold       |
//|  trader asks: "which ONE area would I trade a reversal from,      |
//|  right now, in THIS session, and at what price is that idea       |
//|  dead?" Every module answered a fragment, and a zone that was     |
//|  invalidated on a closed bar kept its box and its label because   |
//|  each module only ever ADDED.                                     |
//|                                                                   |
//|  WHAT IT DOES                                                     |
//|  1. EVALUATE one area from facts the host already owns: band,     |
//|     independent confluence kinds (OB / FVG / liquidity /          |
//|     structure / profile / PD), structural strength, closed-bar    |
//|     touch count, age, the session the area was born in, HTF       |
//|     alignment, room to the opposing area and the current ATR      |
//|     distance.                                                     |
//|  2. SCORE it 0-100 with a stated, testable weight model.          |
//|  3. RETIRE it: seven named death rules produce a REASON string    |
//|     and set dead=true. A dead area is never ranked, never drawn   |
//|     and never whispered as a plan.                                |
//|  4. RANK what is left and return the strongest few.               |
//|  5. PLAN the retest: entry band, invalidation and the first       |
//|     opposing barrier, with the reward/risk the host can veto.     |
//|                                                                   |
//|  SESSION WEIGHTS (owner decision, 2026-12-08): the London and New |
//|  York kill zones are where gold actually delivers, so they weigh  |
//|  most; the London/New York overlap weighs most of all; Asia is a  |
//|  building phase and weighs least; the dead hours between the New  |
//|  York close and the Asian open weigh least of all.                |
//|                                                                   |
//|  PURE. No terminal call, no chart object, no order, no global     |
//|  read or write: every input arrives in a struct. That is what     |
//|  lets tools/test_zone_intel.py EXECUTE these bodies on a host     |
//|  compiler, and it is what keeps a display feature unable to      |
//|  authorize a trade.                                              |
//+------------------------------------------------------------------+
#ifndef QSMC_ZONE_INTEL_MQH
#define QSMC_ZONE_INTEL_MQH

//------------------------------------------------------------------+
// INPUTS. These live HERE, not in the host body and not in another
// header: the ranking reads all four, and a declaration must precede its
// use in one translation unit. v6.6.27 declared them in QSMC_ChartLayers.mqh,
// which is included ~12 000 lines AFTER the ranking that reads them - so
// MetaEditor rejected every use ("undeclared identifier") on the real F7
// compile even though the host-compiled test build linked fine.
//------------------------------------------------------------------+
input group "====== v6.6.28 ZONE INTELLIGENCE (display only, never gates a trade) ======"
input int              InpZoneIntelTopShown    = 2;      // Ranked reversal areas drawn and printed (1-3)
input int              InpZoneIntelMinStrength = 35;     // Structural strength below which an area is retired
input int              InpZoneIntelMaxTouches  = 6;      // A 7th closed-bar touch = exhaustion, retire the area
input double           InpZoneIntelMinRoomATR  = 1.0;    // Opposing barrier closer than this = retire the area
// v6.6.28 (AUDIT-ZI1). Location is a fact, so it gets its own switches rather
// than being folded into the strength threshold.
input bool             InpZoneIntelUseLocation = true;   // Score WHERE the area is (session edge, VWAP side, mid-range veto)
input int              InpZoneIntelMinScore    = 55;     // Below this an area is reported but never ranked (0 = no floor)

#define ZNI_CAPACITY    96     // evaluated areas per pass (bounded, no growth)
#define ZNI_MAX_TOP      3     // areas the chart is allowed to call "strongest"
#define ZNI_MAX_TOUCHES  6     // a 7th closed-bar touch is exhaustion, not strength
#define ZNI_MIN_STRENGTH 35    // below this an area is not a candidate at all
#define ZNI_MAX_AGE_BARS 400   // a 400-bar-old area is history, not a level
#define ZNI_FULL_REACH_ATR 2.5 // an area further than this is not tradeable now

//--- Independent confluence kinds. A bit, not a count, so the same evidence
//--- cannot be paid for twice (one FVG is one unit however many times it is
//--- detected on consecutive bars).
#define ZNI_KIND_OB        1
#define ZNI_KIND_FVG       2
#define ZNI_KIND_LIQUIDITY 4
#define ZNI_KIND_STRUCTURE 8
#define ZNI_KIND_PROFILE   16
#define ZNI_KIND_PD        32
#define ZNI_KIND_ALL       63

//--- Session ids. These are the HOST's ENUM_PMI_SESSION values and the header
//--- cannot see that enum (it is declared below the includes in nadir2.mq5), so
//--- the pair is pinned against each other by ZNI_HostSessionIdsAgree() in the
//--- host self-test and by tools/test_zone_intel.py.
#define ZNI_SESS_OFF      0
#define ZNI_SESS_ASIA     1
#define ZNI_SESS_LONDON   2
#define ZNI_SESS_OVERLAP  3
#define ZNI_SESS_NEWYORK  4
#define ZNI_SESS_COUNT    5

struct SZniContext
  {
   double   atr;              // current ATR in price units (>0 or the pass is skipped)
   int      closed;           // last closed bar index
   int      htf_bias;         // +1 / -1 / 0 unknown
   int      d1_bias;          // +1 / -1 / 0 unknown
   double   min_room_atr;     // room an area must have to the opposing barrier
   int      max_age_bars;     // 0 = ZNI_MAX_AGE_BARS
   int      max_touches;      // 0 = ZNI_MAX_TOUCHES
   int      min_strength;     // 0 = ZNI_MIN_STRENGTH
   double   full_reach_atr;   // 0 = ZNI_FULL_REACH_ATR
   int      digits;           // symbol digits, for the label text only
   //--- v6.6.28 (AUDIT-ZI1). The session's own extreme, so a level can be
   //--- judged by WHERE it sits rather than by how strong it feels. 0 = the
   //--- host had no session range, and pd_pos then stays -1 = unknown.
   double   sess_high;
   double   sess_low;
   double   pd_pos;           // 0..1 where price sits in that range; -1 unknown
   double   vwap;             // session VWAP, 0 = unavailable
   double   vwap_sigma;       // VWAP standard deviation, 0 = unavailable
   double   min_score;        // 0 = no floor (the ranking still sorts everything)
   bool     use_location;     // false = the v6.6.26 score, unchanged
  };

struct SZniCandidate
  {
   bool     valid;
   string   id;               // stable identity, host-owned (zone / block / gap id)
   double   lo;
   double   hi;
   int      kind_mask;        // ZNI_KIND_* bits
   int      birth_session;    // ZNI_SESS_* of the session the area was born in
   int      session_mask;     // bits: every session the area was born in OR touched in
   int      birth_bar;        // closed-bar index of birth, -1 unknown
   int      touches;          // closed-bar touch episodes BEFORE this pass
   int      base_strength;    // the host module's own 0-100 strength
   int      htf_side;         // +1 bullish area, -1 bearish area
   bool     closed_break;     // a CLOSED bar traded through the far edge
   bool     consumed;         // the host flagged it used / swept / filled
   double   opposing_room_atr;// ATR to the nearest opposing barrier, <0 unknown
   //--- v6.6.28 (AUDIT-ZI1) locational facts about the area's own band.
   double   touched_hi;       // highest price a REJECTION left at this area, 0 unknown
   double   touched_lo;       // lowest  price a REJECTION left at this area, 0 unknown
   bool     swept;            // a wick traded through, a close did not (built-in)
  };

struct SZniZone
  {
   bool     valid;            // evaluated and geometry is sane
   bool     dead;             // retired this pass
   bool     strong;           // in the returned strongest set
   string   id;
   string   dead_reason;
   double   lo;
   double   hi;
   int      kind_mask;
   int      side;             // +1 demand / +2? no: +1 demand, -1 supply
   int      session;          // the best session this area carries
   int      session_mask;     // bits, one per ZNI_SESS_*
   int      touches;
   int      age_bars;
   double   distance_atr;
   double   peak;             // the price a reversal from this area is measured from
   double   opposing_room_atr;
   double   freshness;        // 0..1
   double   base_part;        //  0..30
   double   confluence_part;  //  0..20
   double   session_part;     //  0..20
   double   align_part;       // -12..12
   double   fresh_part;       //  0..10
   double   reach_part;       //  0..8
   double   pole_part;        // -14..+14 locational term (v6.6.28)
   bool     swept;            // a wick traded through, a close did not
   int      score;            // 0..100, clamped sum of the parts
   int      rank;             // 1..N among the survivors, 0 when not ranked
   double   entry;            // retest band, nearest edge of the area
   double   entry_lo;
   double   entry_hi;
   double   invalidation;     // a closed bar beyond this kills the idea
   double   target;           // first opposing barrier (0 when unknown)
   double   rr;               // (target-entry)/|entry-invalidation|, 0 unknown
   string   label;            // one-line chart tag
   string   breakdown;        // one-line score arithmetic for the tooltip
  };

//------------------------------------------------------------------+
// explicit zeroing. MQL5 does not promise that a local struct starts at
// zero, and a half-built candidate is exactly how a stale field becomes a
// signal, so every candidate the host fills starts here.
//------------------------------------------------------------------+
void ZNI_InitContext(SZniContext &ctx)
  {
   ctx.atr=0.0; ctx.closed=-1; ctx.htf_bias=0; ctx.d1_bias=0;
   ctx.min_room_atr=0.0; ctx.max_age_bars=0; ctx.max_touches=0;
   ctx.min_strength=0; ctx.full_reach_atr=0.0; ctx.digits=0;
   ctx.sess_high=0.0; ctx.sess_low=0.0; ctx.pd_pos=-1.0;
   ctx.vwap=0.0; ctx.vwap_sigma=0.0; ctx.min_score=0.0; ctx.use_location=true;
  }

void ZNI_InitCandidate(SZniCandidate &c)
  {
   c.valid=false; c.id=""; c.lo=0.0; c.hi=0.0; c.kind_mask=0;
   c.birth_session=ZNI_SESS_OFF; c.session_mask=0; c.birth_bar=-1;
   c.touches=0; c.base_strength=0; c.htf_side=0;
   c.closed_break=false; c.consumed=false; c.opposing_room_atr=-1.0;
   c.touched_hi=0.0; c.touched_lo=0.0; c.swept=false;
  }

//------------------------------------------------------------------+
// session weighting: kill zones first, Asia last
//------------------------------------------------------------------+
int ZNI_SessionWeight(const int session)
  {
   if(session==ZNI_SESS_OVERLAP) return 100;   // London / New York overlap
   if(session==ZNI_SESS_LONDON)  return 96;    // London kill zone
   if(session==ZNI_SESS_NEWYORK) return 92;    // New York kill zone
   if(session==ZNI_SESS_ASIA)    return 45;    // building phase
   return 25;                                  // no reference session
  }

string ZNI_SessionName(const int session)
  {
   if(session==ZNI_SESS_OVERLAP) return "LDN/NY OVERLAP";
   if(session==ZNI_SESS_LONDON)  return "LONDON";
   if(session==ZNI_SESS_NEWYORK) return "NEW YORK";
   if(session==ZNI_SESS_ASIA)    return "ASIA";
   return "OFF-SESSION";
  }

int ZNI_SessionBit(const int session)
  {
   if(session<0 || session>=ZNI_SESS_COUNT) return 0;
   return (1<<session);
  }

// The strongest session an area has ever been touched or born in.
int ZNI_BestSession(const int mask)
  {
   int best=ZNI_SESS_OFF;
   int best_w=-1;
   for(int s=0;s<ZNI_SESS_COUNT;s++)
     {
      if((mask & ZNI_SessionBit(s))==0) continue;
      int w=ZNI_SessionWeight(s);
      if(w>best_w) { best_w=w; best=s; }
     }
   return best;
  }

//------------------------------------------------------------------+
// confluence: independent KINDS, never re-counted evidence
//------------------------------------------------------------------+
int ZNI_ConfluenceUnits(const int kind_mask)
  {
   int units=0;
   for(int b=0;b<6;b++)
      if((kind_mask & (1<<b))!=0) units++;
   return units;
  }

string ZNI_KindList(const int kind_mask)
  {
   string s="";
   if((kind_mask & ZNI_KIND_OB)!=0)        s+=(s==""?"OB":"+OB");
   if((kind_mask & ZNI_KIND_FVG)!=0)       s+=(s==""?"FVG":"+FVG");
   if((kind_mask & ZNI_KIND_LIQUIDITY)!=0) s+=(s==""?"LIQ":"+LIQ");
   if((kind_mask & ZNI_KIND_STRUCTURE)!=0) s+=(s==""?"STRUCT":"+STRUCT");
   if((kind_mask & ZNI_KIND_PROFILE)!=0)   s+=(s==""?"POC":"+POC");
   if((kind_mask & ZNI_KIND_PD)!=0)        s+=(s==""?"PD":"+PD");
   if(s=="") s="none";
   return s;
  }

//------------------------------------------------------------------+
// freshness: a level that has already been tested is worth less
//------------------------------------------------------------------+
double ZNI_Freshness(const int touches)
  {
   if(touches<=0) return 1.00;
   if(touches==1) return 0.85;
   if(touches==2) return 0.65;
   if(touches==3) return 0.45;
   if(touches==4) return 0.28;
   return 0.12;
  }

double ZNI_Clip(const double x,const double lo,const double hi)
  {
   if(!MathIsValidNumber(x)) return lo;
   return MathMax(lo,MathMin(hi,x));
  }

//------------------------------------------------------------------+
// geometry helpers
//------------------------------------------------------------------+
double ZniMid(const SZniZone &z) { return (z.lo+z.hi)*0.5; }

double ZniGapToBand(const double lo,const double hi,const double price)
  {
   if(price<lo) return lo-price;
   if(price>hi) return price-hi;
   return 0.0;
  }

//--- The terminal always provides _Digits, but a host build of this module
//--- must not need a symbol to prove its arithmetic, so the digits arrive in
//--- the context and this is the one place they are defaulted.
int ZniDigits(const SZniContext &ctx)
  {
   if(ctx.digits>0 && ctx.digits<=10) return ctx.digits;
   return 2;
  }

//------------------------------------------------------------------+
// LOCATION (v6.6.28, AUDIT-ZI1): WHERE the area is, not how strong it
// claims to be.
//
// The v6.6.26 score could not tell a supply zone floating above the session
// high from the same band sitting at it, because nothing in the model knew
// where the session high was. On gold that is the whole question: a level
// only matters at an edge of the range the market is actually using.
//
// Four independent facts, each worth a stated number of points:
//
//   EDGE      the area is at (or just beyond) the session extreme. A reaction
//             here is a rejection of the range; the same band in mid-range is
//             a random level.                                   0 .. +10
//   TREND     price is on the side of the session VWAP that the area's role
//             agrees with (demand below VWAP, supply above it), within one
//             standard deviation.                              -6 .. +4
//   NO-MAN'S  the band sits in the middle third of the session and touches
//             neither edge. Every "why did I take that" trade lives in that
//             third.                                           -8 .. 0
//   SWEPT     a wick already traded through the band and a close did not. The
//             stop-run has happened, so what is left is the reversal the area
//             was built for.                                   0 .. +4  (only
//             when nothing else already carries the swept fact)
//
// A fact the host could not measure contributes NOTHING and is named as
// unknown in `why` - it is never silently scored as if it were favourable.
//------------------------------------------------------------------+
double ZNI_LocationPart(const SZniZone &z,const SZniCandidate &c,
                        const SZniContext &ctx,string &why)
  {
   why="";
   double part=0.0;
   double digits_atr=ctx.atr;

   //--- EDGE
   if(ctx.sess_high>ctx.sess_low && ctx.sess_high>0.0)
     {
      if(z.side<0)                       // supply: the session high is the edge
        {
         if(z.lo>=ctx.sess_high-digits_atr*0.25)
           { part+=10.0; why+=(why==""?"":"+")+"edge@session high"; }
         else if(z.lo>=ctx.sess_high-digits_atr*0.75)
           { part+=5.0;  why+=(why==""?"":"+")+"near session high"; }
        }
      else                               // demand: the session low is the edge
        {
         if(z.hi<=ctx.sess_low+digits_atr*0.25)
           { part+=10.0; why+=(why==""?"":"+")+"edge@session low"; }
         else if(z.hi<=ctx.sess_low+digits_atr*0.75)
           { part+=5.0;  why+=(why==""?"":"+")+"near session low"; }
        }
     }

   //--- NO-MAN'S LAND: only when the position in the range is actually known
   if(ctx.pd_pos>=0.0 && ctx.pd_pos<=1.0 && ctx.sess_high>ctx.sess_low)
     {
      bool mid=(ctx.pd_pos>0.34 && ctx.pd_pos<0.66);
      bool at_edge=(ctx.pd_pos>=0.85 || ctx.pd_pos<=0.15);
      if(mid && part<5.0)
        { part-=8.0; why+=(why==""?"":"-")+"mid-range (no-man's land)"; }
      else if(at_edge)
        { part+=2.0; why+=(why==""?"":"+")+"price at range edge"; }
     }

   //--- TREND: the side of VWAP the role agrees with
   if(ctx.vwap>0.0 && ctx.vwap_sigma>0.0)
     {
      double rel=(c.lo+c.hi)*0.5-ctx.vwap;
      if(z.side>0 && rel<0.0)             // demand below VWAP
        {
         if(rel>=-ctx.vwap_sigma) { part+=4.0; why+=(why==""?"":"+")+"below VWAP"; }
         else                     { part+=1.0; why+=(why==""?"":"+")+"deep below VWAP"; }
        }
      else if(z.side<0 && rel>0.0)        // supply above VWAP
        {
         if(rel<=ctx.vwap_sigma)  { part+=4.0; why+=(why==""?"":"+")+"above VWAP"; }
         else                     { part+=1.0; why+=(why==""?"":"+")+"deep above VWAP"; }
        }
      else if(z.side>0)                   // demand ABOVE vwap: buying the premium
        { part-=6.0; why+=(why==""?"":"-")+"demand above VWAP"; }
      else
        { part-=6.0; why+=(why==""?"":"-")+"supply below VWAP"; }
     }

   //--- SWEPT but not consumed: the wick is the gift
   if(c.swept && !c.consumed)
     { part+=4.0; why+=(why==""?"":"+")+"swept wick, close held"; }

   if(!MathIsValidNumber(part)) part=0.0;
   if(part>14.0) part=14.0;
   if(part<-14.0) part=-14.0;
   return part;
  }

//------------------------------------------------------------------+
// EVALUATE: score one area, or retire it with a reason.
//
// The order of the death rules is deliberate and is the contract the
// test suite pins: geometry first (a malformed band cannot be drawn),
// then CONSUMPTION, then exhaustion, then age, then strength, then
// room, then reach. A retired area keeps `dead_reason` even when it is
// also weak, so the panel can explain the FIRST thing that killed it.
//------------------------------------------------------------------+
bool ZNI_Evaluate(const SZniCandidate &c,const SZniContext &ctx,const double price,SZniZone &out)
  {
   out.valid=false; out.dead=false; out.strong=false; out.id=c.id;
   out.dead_reason=""; out.lo=c.lo; out.hi=c.hi; out.kind_mask=c.kind_mask;
   out.side=0; out.session=ZNI_SESS_OFF; out.session_mask=0;
   out.touches=c.touches; out.age_bars=-1; out.distance_atr=0.0; out.peak=0.0;
   out.opposing_room_atr=c.opposing_room_atr; out.freshness=0.0;
   out.base_part=0.0; out.confluence_part=0.0; out.session_part=0.0;
   out.align_part=0.0; out.fresh_part=0.0; out.reach_part=0.0;
   out.score=0; out.rank=0; out.entry=0.0; out.entry_lo=0.0; out.entry_hi=0.0;
   out.invalidation=0.0; out.target=0.0; out.rr=0.0; out.label=""; out.breakdown="";
   out.pole_part=0.0; out.swept=c.swept;

   if(!c.valid)                     { out.dead_reason="candidate invalid"; return false; }
   //--- a reversed or non-finite band is a DEAD area, not an unevaluated one:
   //--- it was drawn before, so the pass has to be able to erase it by name.
   if(!MathIsValidNumber(c.lo) || !MathIsValidNumber(c.hi) || c.hi<c.lo)
                                    { out.dead=true; out.dead_reason="malformed band"; return false; }
   if(!(ctx.atr>0.0) || !MathIsValidNumber(ctx.atr))
                                    { out.dead_reason="ATR unavailable"; return false; }
   out.valid=true;

   int max_age=(ctx.max_age_bars>0?ctx.max_age_bars:ZNI_MAX_AGE_BARS);
   int max_touch=(ctx.max_touches>0?ctx.max_touches:ZNI_MAX_TOUCHES);
   int min_str=(ctx.min_strength>0?ctx.min_strength:ZNI_MIN_STRENGTH);
   double full_reach=(ctx.full_reach_atr>0.0?ctx.full_reach_atr:ZNI_FULL_REACH_ATR);

   //--- side comes from the area's own birth role, never from where the last
   //--- close happened to sit (that is the relabelling defect ZRE fixed).
   if(c.htf_side>0) out.side=1;
   else if(c.htf_side<0) out.side=-1;
   else { out.dead= true; out.dead_reason="no demand/supply role"; return false; }

   out.session_mask=(c.session_mask!=0 ? c.session_mask : ZNI_SessionBit(c.birth_session));
   out.session=ZNI_BestSession(out.session_mask);
   out.age_bars=(c.birth_bar>=0 && ctx.closed>=c.birth_bar?ctx.closed-c.birth_bar:-1);
   out.distance_atr=ZniGapToBand(c.lo,c.hi,price)/ctx.atr;
   out.freshness=ZNI_Freshness(c.touches);

   //--- D1: consumption outranks everything else. A zone the market already
   //--- traded through on a closed bar is not support, whatever its strength
   //--- said the day it was born.
   if(c.consumed)
     { out.dead=true; out.dead_reason="consumed - already traded through"; return false; }
   if(c.closed_break)
     { out.dead=true; out.dead_reason="broken on a closed bar"; return false; }
   //--- D2: exhaustion. Six touches is a shelf, not a wall.
   if(c.touches>max_touch)
     { out.dead=true;
       out.dead_reason="exhausted - "+IntegerToString(c.touches)+" touches";
       return false; }
   //--- D3: age. A level born 400 bars ago is history.
   if(out.age_bars>max_age)
     { out.dead=true;
       out.dead_reason="aged out - "+IntegerToString(out.age_bars)+" bars";
       return false; }
   //--- D4: structural strength floor.
   if(c.base_strength<min_str)
     { out.dead=true;
       out.dead_reason="weak - strength "+IntegerToString(c.base_strength)+"/100";
       return false; }
   //--- D5: no room. An area with the opposing barrier on top of it is a
   //--- coin flip, and the host already refuses such a trade.
   if(ctx.min_room_atr>0.0 && c.opposing_room_atr>=0.0 && c.opposing_room_atr<ctx.min_room_atr)
     { out.dead=true;
       out.dead_reason="no room - opposing barrier "+DoubleToString(c.opposing_room_atr,2)+" ATR";
       return false; }

   //--- a live area: score it.
   //--- base 30 | confluence 20 | session 20 | alignment +-12 | freshness 10 | reach 8
   out.base_part=30.0*ZNI_Clip((double)c.base_strength/100.0,0.0,1.0);
   int units=ZNI_ConfluenceUnits(c.kind_mask);
   if(units>4) units=4;
   out.confluence_part=(units<=1 ? 5.0*(double)units : 5.0+5.0*(double)(units-1));
   out.session_part=20.0*ZNI_Clip((double)ZNI_SessionWeight(out.session)/100.0,0.0,1.0);
   if(ctx.htf_bias==0) out.align_part=0.0;
   else if(ctx.htf_bias==out.side) out.align_part=12.0;
   else out.align_part=-12.0;
   if(ctx.d1_bias!=0 && ctx.d1_bias==out.side) out.align_part+=4.0;
   else if(ctx.d1_bias!=0 && ctx.d1_bias==-out.side) out.align_part-=4.0;
   if(out.align_part>12.0) out.align_part=12.0;
   if(out.align_part<-12.0) out.align_part=-12.0;
   out.fresh_part=10.0*out.freshness;
   out.reach_part=8.0*ZNI_Clip(1.0-out.distance_atr/full_reach,0.0,1.0);
   //--- v6.6.28: WHERE the area is, folded in as its own stated term.
   string why_loc="";
   out.pole_part=(ctx.use_location ? ZNI_LocationPart(out,c,ctx,why_loc) : 0.0);
   double total=out.base_part+out.confluence_part+out.session_part+
                out.align_part+out.fresh_part+out.reach_part+out.pole_part;
   out.score=(int)MathRound(ZNI_Clip(total,0.0,100.0));
   //--- a stated floor. Below it the area is still REPORTED (the operator can
   //--- see it and hover it) but never ranked, so "the strongest" can never be
   //--- something this model would not act on.
   if(ctx.min_score>0.0 && (double)out.score<ctx.min_score)
     { out.dead=true;
       out.dead_reason="below the display floor - score "+IntegerToString(out.score)+
                       " of 100";
       return false; }

   //--- retest plan. The host's geometry gate still decides whether anything
   //--- may be published; this is the level the idea is measured from.
   //--- the near edge is where price arrives: demand from above, supply from below
   out.entry=(out.side>0 ? out.hi : out.lo);
   out.peak=out.entry;
   out.entry_lo=MathMin(out.lo,out.hi);
   out.entry_hi=MathMax(out.lo,out.hi);
   double brk=ctx.atr*0.25;
   out.invalidation=(out.side>0 ? out.lo-brk : out.hi+brk);
   if(c.opposing_room_atr>0.0)
     {
      out.target=price+(out.side>0 ? c.opposing_room_atr*ctx.atr : -c.opposing_room_atr*ctx.atr);
      double risk=MathAbs(out.entry-out.invalidation);
      out.rr=(risk>0.0 ? MathAbs(out.target-out.entry)/risk : 0.0);
     }

   out.breakdown=StringFormat("score %d = base %.0f + conf %.0f (%s) + sess %.0f (%s) + align %+.0f + fresh %.0f + reach %.0f + loc %+.0f%s | %.2f ATR away%s",
                              out.score,out.base_part,out.confluence_part,ZNI_KindList(c.kind_mask),
                              out.session_part,ZNI_SessionName(out.session),out.align_part,
                              out.fresh_part,out.reach_part,out.pole_part,
                              (why_loc==""?" (no range/VWAP)":" ("+why_loc+")"),
                              out.distance_atr,
                              (out.swept?" | swept wick":"")+" | rr "+
                              (out.rr>0.0?DoubleToString(out.rr,2):"n/a"));
   out.label=StringFormat("%s %s %s-%s | %d/100 | %s",
                          (out.side>0?"DEMAND":"SUPPLY"),ZNI_SessionName(out.session),
                          DoubleToString(out.lo,ZniDigits(ctx)),DoubleToString(out.hi,ZniDigits(ctx)),
                          out.score,ZNI_KindList(c.kind_mask));
   return (!out.dead);
  }

//------------------------------------------------------------------+
// MERGE: two overlapping bands of the SAME side are ONE area, and its
// evidence is the UNION of their kinds. Overlap is measured as a
// fraction of the SMALLER band, so a wide zone and a narrow gap inside it
// are one area rather than two (the same 0.70 rule the chart's
// DrawUniqueSMCZoneBox() already applies to its own boxes).
//------------------------------------------------------------------+
double ZNI_OverlapRatio(const double lo1,const double hi1,const double lo2,const double hi2)
  {
   double top=MathMin(hi1,hi2);
   double bot=MathMax(lo1,lo2);
   if(top<=bot) return 0.0;
   double h1=MathMax(hi1-lo1,0.0);
   double h2=MathMax(hi2-lo2,0.0);
   double smaller=MathMin(h1,h2);
   if(smaller<=0.0) return 0.0;
   return (top-bot)/smaller;
  }

bool ZNI_MergeCandidate(SZniCandidate &dst,const SZniCandidate &src,const double min_overlap)
  {
   if(!dst.valid || !src.valid) return false;
   if(dst.htf_side!=src.htf_side) return false;
   if(ZNI_OverlapRatio(dst.lo,dst.hi,src.lo,src.hi)<min_overlap) return false;
   if(src.lo<dst.lo) dst.lo=src.lo;
   if(src.hi>dst.hi) dst.hi=src.hi;
   dst.kind_mask|=src.kind_mask;
   if(dst.birth_session==ZNI_SESS_OFF) dst.birth_session=src.birth_session;
   dst.session_mask|=src.session_mask;
   dst.session_mask|=ZNI_SessionBit(src.birth_session);
   if(dst.birth_bar<0 || (src.birth_bar>=0 && src.birth_bar<dst.birth_bar))
      dst.birth_bar=src.birth_bar;
   if(src.base_strength>dst.base_strength) dst.base_strength=src.base_strength;
   if(src.touches>dst.touches) dst.touches=src.touches;
   if(dst.opposing_room_atr<0.0) dst.opposing_room_atr=src.opposing_room_atr;
   dst.consumed=(dst.consumed||src.consumed);
   dst.closed_break=(dst.closed_break||src.closed_break);
   return true;
  }

//------------------------------------------------------------------+
// RANK: keep the survivors, strongest first, ties broken by proximity
// (the area you can actually reach is the one you would trade).
// Insertion sort: the survivor count is bounded by ZNI_CAPACITY.
//------------------------------------------------------------------+
int ZNI_Rank(const SZniCandidate &cands[],const int n,const SZniContext &ctx,
             const double price,const int max_top,SZniZone &out[])
  {
   ArrayResize(out,0);
   if(n<=0 || !(ctx.atr>0.0)) return 0;
   SZniZone live[];
   int count=0;
   int cap=(n<ZNI_CAPACITY?n:ZNI_CAPACITY);
   for(int i=0;i<cap;i++)
     {
      SZniZone z;
      if(!ZNI_Evaluate(cands[i],ctx,price,z)) continue;
      ArrayResize(live,count+1);
      live[count]=z;
      count++;
     }
   //--- insertion sort, score desc then distance asc
   for(int a=1;a<count;a++)
     {
      SZniZone key=live[a];
      int b=a-1;
      while(b>=0 && (live[b].score<key.score ||
                     (live[b].score==key.score && live[b].distance_atr>key.distance_atr)))
        { live[b+1]=live[b]; b--; }
      live[b+1]=key;
     }
   int top=(max_top>0?max_top:ZNI_MAX_TOP);
   if(top>count) top=count;
   ArrayResize(out,top);
   for(int k=0;k<top;k++)
     {
      out[k]=live[k];
      out[k].rank=k+1;
      out[k].strong=true;
     }
   return top;
  }

//------------------------------------------------------------------+
// which previously drawn area must now be removed.
// `was_drawn` is the host's record of area ids it drew last pass;
// `still_alive` is the set returned by ZNI_Rank this pass.
//------------------------------------------------------------------+
bool ZNI_ShouldErase(const string id,const string &alive_ids[],const int alive_n)
  {
   if(id=="") return true;
   for(int i=0;i<alive_n;i++)
      if(alive_ids[i]==id) return false;
   return true;
  }

//------------------------------------------------------------------+
// SELF-TEST: the arithmetic and the death rules, in one place, callable
// from the host at init and from a host-compiled test offline.
//------------------------------------------------------------------+
bool ZNI_SelfTest(string &where)
  {
   where="";
   SZniContext ctx;
   ZNI_InitContext(ctx);
   ctx.atr=4.0; ctx.closed=1000; ctx.htf_bias=1; ctx.d1_bias=1;
   ctx.min_room_atr=1.0; ctx.max_age_bars=0; ctx.max_touches=0;
   ctx.min_strength=0; ctx.full_reach_atr=0.0;
   ctx.sess_high=3310.0; ctx.sess_low=3290.0; ctx.pd_pos=0.5;
   ctx.vwap=3300.0; ctx.vwap_sigma=4.0; ctx.min_score=0.0;

   //--- Z1: session weighting puts the kill zones above Asia
   if(ZNI_SessionWeight(ZNI_SESS_OVERLAP)<=ZNI_SessionWeight(ZNI_SESS_LONDON)) where="ZNI-1 overlap must weigh most";
   else if(ZNI_SessionWeight(ZNI_SESS_LONDON)<=ZNI_SessionWeight(ZNI_SESS_NEWYORK)) where="ZNI-2 London must weigh above New York";
   else if(ZNI_SessionWeight(ZNI_SESS_NEWYORK)<=ZNI_SessionWeight(ZNI_SESS_ASIA)) where="ZNI-3 New York must weigh above Asia";
   else if(ZNI_SessionWeight(ZNI_SESS_ASIA)<=ZNI_SessionWeight(ZNI_SESS_OFF)) where="ZNI-4 Asia must weigh above off-session";

   //--- Z2: confluence counts KINDS, not detections
   if(ZNI_ConfluenceUnits(ZNI_KIND_ALL)!=6) where="ZNI-5 six kinds are six units";
   else if(ZNI_ConfluenceUnits(0)!=0) where="ZNI-6 no kind is no unit";
   else if(ZNI_ConfluenceUnits(ZNI_KIND_OB|ZNI_KIND_FVG)!=2) where="ZNI-7 OB+FVG is two units";

   //--- Z3: a fresh high-quality area scores, and its parts add up
   SZniZone z;
   SZniCandidate c;
   ZNI_InitCandidate(c);
   c.valid=true; c.id="Z1"; c.lo=3300.0; c.hi=3304.0;
   c.kind_mask=ZNI_KIND_OB|ZNI_KIND_FVG|ZNI_KIND_PROFILE;
   c.birth_session=ZNI_SESS_LONDON; c.birth_bar=980; c.touches=0;
   c.base_strength=90; c.htf_side=1; c.closed_break=false; c.consumed=false;
   c.opposing_room_atr=2.0;
   bool alive=ZNI_Evaluate(c,ctx,3302.0,z);
   if(where=="" && (!alive || z.dead)) where="ZNI-8 a fresh London OB+FVG+POC must be alive";
   else if(where=="" && z.score<60) where="ZNI-9 a fresh aligned area must score >= 60";
   else if(where=="" && z.side!=1) where="ZNI-10 demand stays demand";
   else if(where=="" && z.session!=ZNI_SESS_LONDON) where="ZNI-11 the London birth session is reported";
   else if(where=="" && z.score!=(int)MathRound(ZNI_Clip(z.base_part+z.confluence_part+z.session_part+
                                                       z.align_part+z.fresh_part+z.reach_part+
                                                       z.pole_part,0.0,100.0)))
      where="ZNI-12 the score is exactly the sum of its stated parts (including location)";

   //--- Z4: each death rule fires with its own reason
   SZniZone d;
   SZniCandidate bad;
   bad=c;
   bad.consumed=true;
   ZNI_Evaluate(bad,ctx,3302.0,d);
   if(where=="" && (!d.dead || StringFind(d.dead_reason,"consumed")<0)) where="ZNI-13 consumption retires an area";
   bad=c; bad.closed_break=true;
   ZNI_Evaluate(bad,ctx,3302.0,d);
   if(where=="" && (!d.dead || StringFind(d.dead_reason,"closed bar")<0)) where="ZNI-14 a closed break retires an area";
   bad=c; bad.touches=ZNI_MAX_TOUCHES+1;
   ZNI_Evaluate(bad,ctx,3302.0,d);
   if(where=="" && (!d.dead || StringFind(d.dead_reason,"exhausted")<0)) where="ZNI-15 exhaustion retires an area";
   bad=c; bad.birth_bar=1;
   ZNI_Evaluate(bad,ctx,3302.0,d);
   if(where=="" && (!d.dead || StringFind(d.dead_reason,"aged out")<0)) where="ZNI-16 age retires an area";
   bad=c; bad.base_strength=10;
   ZNI_Evaluate(bad,ctx,3302.0,d);
   if(where=="" && (!d.dead || StringFind(d.dead_reason,"weak")<0)) where="ZNI-17 weakness retires an area";
   bad=c; bad.opposing_room_atr=0.2;
   ZNI_Evaluate(bad,ctx,3302.0,d);
   if(where=="" && (!d.dead || StringFind(d.dead_reason,"no room")<0)) where="ZNI-18 no room retires an area";
   bad=c; bad.hi=3299.0; bad.lo=3304.0;
   ZNI_Evaluate(bad,ctx,3302.0,d);
   if(where=="" && (!d.dead || StringFind(d.dead_reason,"malformed")<0)) where="ZNI-19 a reversed band retires an area";
   bad=c; bad.htf_side=0;
   ZNI_Evaluate(bad,ctx,3302.0,d);
   if(where=="" && (!d.dead || StringFind(d.dead_reason,"role")<0)) where="ZNI-20 no role retires an area";

   //--- Z5: ranking keeps the strongest, drops the dead, and ties break on proximity
   SZniCandidate many[];
   ArrayResize(many,4);
   for(int i=0;i<4;i++) many[i]=c;
   many[0].id="A"; many[0].birth_session=ZNI_SESS_ASIA; many[0].base_strength=40;
   many[1].id="B"; many[1].birth_session=ZNI_SESS_LONDON; many[1].base_strength=95;
   many[2].id="C"; many[2].consumed=true;
   many[3].id="D"; many[3].birth_session=ZNI_SESS_OVERLAP; many[3].base_strength=95;
   SZniZone top[];
   int got=ZNI_Rank(many,4,ctx,3302.0,2,top);
   if(where=="" && got!=2) where="ZNI-21 two strongest are returned";
   else if(where=="" && (top[0].id!="B" && top[0].id!="D")) where="ZNI-22 a killed area is never ranked first";
   else if(where=="" && top[0].id=="C") where="ZNI-23 a consumed area is never ranked";
   else if(where=="" && top[0].rank!=1) where="ZNI-24 rank numbers start at 1";

   //--- Z8 (v6.6.28): LOCATION. The same kind of band at the edge of the
   //--- session and in the middle of it must NOT score the same - that is the
   //--- whole point of the term. Two contexts, because "where price is" is a
   //--- fact about the pass, not about the area.
   SZniContext at_low;
   ZNI_InitContext(at_low);
   at_low.atr=ctx.atr; at_low.closed=ctx.closed; at_low.htf_bias=1; at_low.d1_bias=1;
   at_low.sess_high=3310.0; at_low.sess_low=3290.0; at_low.pd_pos=0.05;
   at_low.vwap=3300.0; at_low.vwap_sigma=4.0;

   SZniCandidate dem;
   ZNI_InitCandidate(dem);
   dem.valid=true; dem.id="LOC"; dem.lo=3290.0; dem.hi=3293.0;
   dem.kind_mask=ZNI_KIND_OB; dem.htf_side=1; dem.birth_session=ZNI_SESS_LONDON;
   dem.birth_bar=980; dem.touches=0; dem.base_strength=60;
   dem.opposing_room_atr=2.0;

   SZniZone edge_z;
   ZNI_Evaluate(dem,at_low,3291.0,edge_z);

   SZniCandidate mid=dem;
   mid.lo=3299.0; mid.hi=3302.0;
   SZniZone mid_z;
   ZNI_Evaluate(mid,ctx,3300.0,mid_z);      // ctx.pd_pos = 0.5, the middle

   if(where=="" && !(edge_z.pole_part>mid_z.pole_part))
      where="ZNI-32 the same band scores higher at the range edge than in the middle";
   else if(where=="" && !(edge_z.pole_part>0.0))
      where="ZNI-33 a demand at the session low earns a positive location term";
   else if(where=="" && !(mid_z.pole_part<0.0))
      where="ZNI-34 mid-range demand is penalised, not merely un-rewarded";

   //--- Z9: an unknown range is UNKNOWN, never a favourable fact
   SZniContext blind;
   ZNI_InitContext(blind);
   blind.atr=ctx.atr; blind.closed=ctx.closed; blind.htf_bias=1; blind.d1_bias=1;
   SZniZone blind_z;
   ZNI_Evaluate(dem,blind,3291.0,blind_z);
   if(where=="" && MathAbs(blind_z.pole_part)>0.0001)
      where="ZNI-35 with no session range and no VWAP, location must score exactly 0";

   //--- Z10: the floor reports an area but never ranks it
   SZniContext floored;
   ZNI_InitContext(floored);
   floored.atr=ctx.atr; floored.closed=ctx.closed; floored.htf_bias=1; floored.d1_bias=1;
   floored.sess_high=3310.0; floored.sess_low=3290.0; floored.pd_pos=0.5;
   floored.vwap=3300.0; floored.vwap_sigma=4.0; floored.min_score=99.0;
   SZniZone weak_z;
   bool scored=ZNI_Evaluate(mid,floored,3300.0,weak_z);
   if(where=="" && scored)
      where="ZNI-36 a score below the floor must not be ranked";
   else if(where=="" && (!weak_z.dead || weak_z.dead_reason==""))
      where="ZNI-37 the floor retires the area WITH a reason";

   //--- Z7: two overlapping bands of the same side are ONE area with the
   //--- union of their evidence; opposing sides never merge.
   SZniCandidate m1; SZniCandidate m2;
   m1=c; m2=c;
   m1.id="M1"; m1.lo=3300.0; m1.hi=3304.0; m1.kind_mask=ZNI_KIND_OB; m1.htf_side=1;
   m2.id="M2"; m2.lo=3301.0; m2.hi=3306.0; m2.kind_mask=ZNI_KIND_FVG; m2.htf_side=1;
   bool merged=ZNI_MergeCandidate(m1,m2,0.70);
   if(where=="" && (!merged || m1.lo!=3300.0 || m1.hi!=3306.0)) where="ZNI-27 an overlapping same-side band merges into one";
   else if(where=="" && m1.kind_mask!=(ZNI_KIND_OB|ZNI_KIND_FVG)) where="ZNI-28 merge unions the evidence kinds";
   else if(where=="" && (m1.session_mask&ZNI_SessionBit(ZNI_SESS_LONDON))==0) where="ZNI-29 a merged area carries its source's session";
   else if(where=="" && ZNI_MergeCandidate(m2,bad,0.70)) where="ZNI-30 opposing sides never merge";
   else if(where=="" && ZNI_MergeCandidate(m2,c,1.01)) where="ZNI-31 a ratio above 1 can never merge";
   else if(where=="" && ZNI_OverlapRatio(3300.0,3304.0,3300.0,3304.0)!=1.0) where="ZNI-32 an identical band overlaps fully";
   else if(where=="" && ZNI_OverlapRatio(3300.0,3304.0,3310.0,3314.0)!=0.0) where="ZNI-33 disjoint bands never overlap";

   //--- Z6: erasure decision
   string alive_ids[];
   ArrayResize(alive_ids,1);
   alive_ids[0]="B";
   if(where=="" && !ZNI_ShouldErase("C",alive_ids,1)) where="ZNI-25 a retired area must be erased";
   else if(where=="" && ZNI_ShouldErase("B",alive_ids,1)) where="ZNI-26 a live area must be kept";
   return (where=="");
  }

#endif
//+------------------------------------------------------------------+
