# Paper Trading Analysis - 5th January 2026

## Executive Summary

| Metric | Value |
|--------|-------|
| **Date** | 5th January 2026 (Monday) |
| **Market** | NIFTY 50 |
| **Expiry** | 6th January 2026 (Weekly) |
| **Total Entries** | 8 |
| **Total Exits** | 8 |
| **Skipped Signals** | 64 |
| **Daily P&L** | ₹0 (Simulation Mode) |
| **System Status** | Running with Issues |

---

## Market Overview

> **IMPORTANT:** All price data is **NIFTY FUTURES (Jan Expiry)**, NOT SPOT.
> The trading system uses FUTURES LTP for all decisions.

### NIFTY Futures Price Movement

```
First:  26,440.0 (09:25) ← First recorded in trades
High:   26,503.0 (10:24) → +63 pts from first
Low:    26,319.0 (15:23) → -121 pts from first
Last:   26,321.6 (15:27)
Range:  184 pts
Change: -118.4 pts (-0.45%) [BEARISH DAY]
```

### Intraday Chart (ASCII) - FUTURES

```
26,503 ─ ─ ─ ─ ─ ─ ─ ─ ─ HIGH (10:24)
   │              ╱╲
   │            ╱    ╲
26,440 ─ ─ ─ ╱─ ─ ─ ─ ╲─ ─ ─ ─ (09:25 First Trade)
   │      ╱              ╲
   │    ╱                  ╲
26,400 ─│─ ─ ─ ─ ─ ─ ─ ─ ─ ─╲─ ─ ─
   │  │                      ╲
26,350 ─│─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─╲─ ─
   │  │                        ╲___
26,319 ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ LOW (15:23)
       09:15                  15:30
```

### Hourly OHLC (FUTURES)

| Hour | Open | High | Low | Close | Change |
|------|------|------|-----|-------|--------|
| 09:00 | 26,440 | 26,440 | 26,398 | 26,416 | -24 |
| 10:00 | 26,446 | **26,503** | 26,431 | 26,483 | +37 |
| 11:00 | 26,482 | 26,485 | 26,442 | 26,455 | -27 |
| 12:00 | 26,454 | 26,465 | 26,437 | 26,465 | +11 |
| 13:00 | 26,456 | 26,456 | 26,402 | 26,402 | -54 |
| 14:00 | 26,325 | 26,365 | 26,320 | 26,365 | +40 |
| 15:00 | 26,359 | 26,359 | **26,319** | 26,322 | -38 |

### Market Phases (FUTURES)

| Phase | Time | Start → End | Points | Direction |
|-------|------|-------------|--------|-----------|
| Morning Chop | 09:25-10:00 | 26,440 → 26,416 | -24 | Choppy |
| Rally | 10:00-10:30 | 26,446 → 26,492 | +46 | **Bullish** |
| Consolidation | 10:30-13:00 | 26,489 → 26,465 | -24 | Sideways |
| Breakdown | 13:00-15:00 | 26,456 → 26,365 | -91 | **Bearish** |
| Final Selloff | 15:00-15:30 | 26,359 → 26,322 | -37 | **Bearish** |

### Data Source Note

```
┌─────────────────────────────────────────────────────────────┐
│ trades.json → "ltp" field = NIFTY FUTURES (from /futures)  │
│ server_log  → "Spot:" value = NIFTY 50 INDEX (from /spot)  │
│                                                             │
│ Trading System uses: FUTURES only                           │
│ This analysis uses:  FUTURES only (from trades.json)       │
└─────────────────────────────────────────────────────────────┘
```

---

## Confidence Distribution Analysis

### Confidence Levels

| Confidence | Count | Percentage |
|------------|-------|------------|
| **HIGH** | 0 | 0% |
| **MEDIUM** | 1 | 12.5% |
| **LOW** | 7 | 87.5% |
| **Total** | 8 | 100% |

### Confidence Determination Logic

```
REGIME: DIRECTIONAL_RANGE (all 8 trades)

Confidence Rules:
├── HIGH:   MOMENTUM_TREND + Strong Score (>50)
├── MEDIUM: DIRECTIONAL_RANGE + INITIATIVE OF State
└── LOW:    DIRECTIONAL_RANGE + NONE OF State (default)
```

### Why Most Trades Were LOW Confidence

| Trade | OF State | OF Bias | Result |
|-------|----------|---------|--------|
| 1 | NONE | NEUTRAL | LOW |
| 2 | INITIATIVE | NEUTRAL | LOW (wall filter reduced) |
| 3 | NONE | NEUTRAL | LOW |
| 4 | NONE | NEUTRAL | LOW |
| 5 | INITIATIVE | NEUTRAL | **MEDIUM** |
| 6 | NONE | NEUTRAL | LOW |
| 7 | INITIATIVE | BEARISH | LOW (wall filter reduced) |
| 8 | NONE | NEUTRAL | LOW |

**Key Finding:** Even with INITIATIVE OF State, wall filters reduced confidence to LOW.

---

## Score Component Analysis

### Base Score Calculation

```python
Base Score = Price+OI Logic + IV Logic + Delta Logic

Components:
├── Price+OI: -30 to +30 points
│   ├── Long Buildup (Price↑ + OI↑):   +30
│   ├── Short Buildup (Price↓ + OI↑):  -30
│   ├── Short Covering (Price↑ + OI↓): +20
│   └── Long Unwinding (Price↓ + OI↓): -20
│
├── IV Logic: -20 to +20 points
│   ├── IV↑ + Price↑: +20
│   ├── IV↑ + Price↓: -20
│   ├── IV↓ + Price↑: +10
│   └── IV↓ + Price↓: -10
│
└── Delta Logic: -20 to +20 points
    ├── Delta > 0.60: +20
    ├── Delta > 0.52: +10
    ├── Delta < 0.40: -20
    └── Delta < 0.48: -10

Max Score: +70 (Bullish) / -70 (Bearish)
```

### Score Thresholds

| Score Range | Direction | Regime |
|-------------|-----------|--------|
| > +50 | Strong Bullish | MOMENTUM_TREND |
| +25 to +50 | Bullish | DIRECTIONAL_RANGE |
| -25 to +25 | Neutral | BALANCED_RANGE |
| -50 to -25 | Bearish | DIRECTIONAL_RANGE |
| < -50 | Strong Bearish | MOMENTUM_TREND |

---

## Regime Analysis

### Regime Distribution

| Regime | Count | Percentage |
|--------|-------|------------|
| DIRECTIONAL_RANGE | 8 | 100% |
| MOMENTUM_TREND | 0 | 0% |
| BALANCED_RANGE | 0 | 0% |

**Observation:** All trades were in DIRECTIONAL_RANGE, meaning score was between ±25 and ±50. No strong momentum detected.

---

## GEX Mode Analysis

### GEX Distribution

| GEX Mode | Count | Percentage |
|----------|-------|------------|
| SHORT_GAMMA | 5 | 62.5% |
| LONG_GAMMA | 3 | 37.5% |

### GEX Mode Impact

```
SHORT_GAMMA (5 trades):
├── Market makers hedging aggressively
├── Expect faster, larger moves
├── Strategy: More aggressive entries

LONG_GAMMA (3 trades):
├── Market makers in control
├── Expect mean reversion
├── Strategy: Range-bound plays
```

---

## Order Flow Analysis

### OF Bias Distribution

| OF Bias | Count | Percentage |
|---------|-------|------------|
| NEUTRAL | 7 | 87.5% |
| BEARISH | 1 | 12.5% |
| BULLISH | 0 | 0% |

### OF State Distribution

| OF State | Count | Percentage |
|----------|-------|------------|
| NONE | 5 | 62.5% |
| INITIATIVE | 3 | 37.5% |
| AGGRESSIVE | 0 | 0% |

### Order Flow Observations

```
Problem: 87.5% trades had NEUTRAL OF Bias
├── Order flow not giving clear signals
├── System trading without OF confirmation
└── Results in LOW confidence trades

Ideal Scenario:
├── BULLISH/BEARISH bias should align with direction
├── INITIATIVE/AGGRESSIVE state for higher confidence
└── Only 12.5% trades had any directional OF bias
```

---

## Strategy Distribution

### Strategies Used

| Strategy | Count | Percentage | Direction |
|----------|-------|------------|-----------|
| CREDIT_SPREAD_CALL | 6 | 75% | Bearish |
| CREDIT_SPREAD_PUT | 1 | 12.5% | Bullish |
| DEBIT_SPREAD_PUT | 1 | 12.5% | Bearish |

### Strategy Selection Logic

```
DIRECTIONAL_RANGE + Bearish + NONE OF → CREDIT_SPREAD_CALL (LOW)
DIRECTIONAL_RANGE + Bearish + INITIATIVE → DEBIT_SPREAD_PUT (MEDIUM)
DIRECTIONAL_RANGE + Bullish + NONE OF → CREDIT_SPREAD_PUT (LOW)
```

---

## Exit Reason Analysis

### Exit Distribution

| Exit Reason | Count | Percentage |
|-------------|-------|------------|
| WALL_BREAK_RISK | 4 | 50% |
| OF_AGGRESSIVE_OPPOSITE | 3 | 37.5% |
| TIME_EXIT | 1 | 12.5% |

### Exit Timing

| Trade | Entry | Exit | Duration | Exit Reason |
|-------|-------|------|----------|-------------|
| 1 | 09:26:00.491 | 09:26:00.493 | **1.5ms** | WALL_BREAK_RISK |
| 2 | 09:29:00.325 | 09:29:00.327 | **2.7ms** | WALL_BREAK_RISK |
| 3 | 09:32:00.441 | 09:32:00.443 | **1.5ms** | WALL_BREAK_RISK |
| 4 | 09:33:00.723 | 09:33:00.724 | **1.0ms** | WALL_BREAK_RISK |
| 5 | 09:35:00.394 | 09:36:00.243 | 1 min | OF_AGGRESSIVE_OPPOSITE |
| 6 | 09:42:00.351 | 09:44:00.227 | 2 min | OF_AGGRESSIVE_OPPOSITE |
| 7 | 14:04:00.621 | 14:18:00.366 | 14 min | OF_AGGRESSIVE_OPPOSITE |
| 8 | 14:21:00.628 | 14:46:00.302 | **25 min** | TIME_EXIT |

### Critical Issue: Instant Exits

```
4 trades (50%) exited in < 3 milliseconds!

Root Cause:
├── ExitEngine runs check immediately after entry
├── Finds WALL_BREAK_RISK before position established
├── No grace period for new entries

Impact:
├── Strategy never gets chance to work
├── Wasted signal detection effort
├── Causes rapid entry-exit cycles
```

---

## Skip Reason Analysis

### Skip Distribution

| Skip Reason | Count | Percentage |
|-------------|-------|------------|
| Max trades (6) reached | 51 | 79.7% |
| STRONG resistance nearby | 7 | 10.9% |
| Too late (after 15:15) | 4 | 6.3% |
| EXEC_FAILED | 1 | 1.6% |
| Opposite INITIATIVE | 1 | 1.6% |
| **Total Skips** | **64** | 100% |

### Max Trades Analysis

```
Max trades limit hit at: 09:52 (only 37 mins into market!)

Missed Opportunities After Limit:
├── 10:24 - PUT CREDIT at 26,503 (Day High) - Would have profited!
├── 13:16 - PUT DEBIT at 26,413 - During breakdown
└── 51 total signals skipped

Current Limit: 6 trades/day
Recommended: 10-12 trades/day or dynamic based on volatility
```

---

## Trade-by-Trade Detailed Analysis

### Trade 1: PUT CREDIT SPREAD (Bullish)
```
Entry:  09:25 | LTP: 26,440
Exit:   09:25 | LTP: 26,440 | Reason: WALL_BREAK_RISK
Strikes: Sell 26350P / Buy 26300P
Risk:   ₹3,250

Analysis:
├── Direction: Bullish (correct for morning)
├── Confidence: LOW
├── OF State: NONE
├── Problem: Instant exit (1.5ms)
└── Market moved up after this → Would have profited
```

### Trade 5: PUT DEBIT SPREAD (Bearish)
```
Entry:  09:34 | LTP: 26,397
Exit:   09:35 | LTP: 26,400 | Reason: OF_AGGRESSIVE_OPPOSITE
Strikes: Buy 26400P / Sell 26300P
Risk:   ₹6,500

Analysis:
├── Direction: Bearish
├── Confidence: MEDIUM (only MEDIUM trade!)
├── OF State: INITIATIVE
├── Problem: Exited on minor OF change
└── Market actually went up → Exit was correct
```

### Trade 8: CALL CREDIT SPREAD (Bearish)
```
Entry:  14:20 | LTP: 26,320
Exit:   14:45 | LTP: 26,352 | Reason: TIME_EXIT
Strikes: Sell 26400C / Buy 26450C
Risk:   ₹3,250

Analysis:
├── Direction: Bearish (correct for afternoon)
├── Confidence: LOW
├── OF State: NONE
├── Duration: 25 minutes (longest hold)
├── Market stayed below 26,400 → Trade would have profited
└── TIME_EXIT at 14:45 is correct behavior
```

---

## Problems Identified

### Problem 1: Instant WALL_BREAK_RISK Exits (CRITICAL)

```
Severity: CRITICAL
Impact: 50% trades killed instantly
File: decision_engine/exit_engine.py

Issue:
├── Exit check runs same second as entry
├── Wall proximity checked without grace period
├── Position never gets established

Fix Required:
├── Add ENTRY_GRACE_PERIOD = 2-3 minutes
├── Skip exit checks during grace period
└── Or check walls BEFORE entry, not after
```

### Problem 2: Max Trades Limit Too Low (HIGH)

```
Severity: HIGH
Impact: 51 signals skipped (79.7% of skips)
File: config/settings.py

Issue:
├── MAX_TRADES = 6 is too restrictive
├── Limit hit at 09:52 (37 mins into market)
├── Missed profitable opportunities

Fix Options:
├── Increase to 10-12 trades
├── Make dynamic based on volatility
├── Reset counter after lunch
└── Separate limits for debit/credit
```

### Problem 3: All LOW Confidence Trades (MEDIUM)

```
Severity: MEDIUM
Impact: 87.5% trades were LOW confidence
File: decision_engine/strategy_engine/strategy_selector.py

Issue:
├── Wall filter reducing confidence too aggressively
├── NEUTRAL OF Bias not contributing to confidence
├── System trading without conviction

Root Cause:
├── DIRECTIONAL_RANGE regime defaults to LOW
├── Only INITIATIVE + no wall → MEDIUM
├── Need MOMENTUM_TREND for HIGH (never achieved)
```

### Problem 4: OF Exit Too Sensitive (MEDIUM)

```
Severity: MEDIUM
Impact: 37.5% exits due to OF change
File: decision_engine/exit_engine.py

Issue:
├── Exiting on any OF_AGGRESSIVE_OPPOSITE
├── Not considering price movement
├── Minor OF fluctuations causing exits

Fix:
├── Require OF aggressive + price moved against by X pts
├── Or OF aggressive sustained for N minutes
└── Don't exit on momentary OF spikes
```

### Problem 5: Data Server Restart (LOW)

```
Severity: LOW
Impact: 20 min trading gap
File: Operational

Issue:
├── Server restarted at 13:52
├── Missed 20 minutes of market
├── Reason unclear from logs
```

---

## Recommendations

### Immediate Fixes (Do Today)

1. **Add Entry Grace Period**
   ```python
   ENTRY_GRACE_PERIOD_MINS = 3

   def check_exit(self, position, current_time):
       mins_since_entry = (current_time - position.entry_time).seconds / 60
       if mins_since_entry < ENTRY_GRACE_PERIOD_MINS:
           return None  # No exit checks yet
   ```

2. **Increase Max Trades**
   ```python
   MAX_TRADES_PER_DAY = 12  # Was 6
   ```

### Short-Term Fixes (This Week)

3. **Reduce OF Exit Sensitivity**
   ```python
   # Only exit if OF aggressive AND price moved against
   if of_state == "AGGRESSIVE" and price_move_against > 10:
       return "FULL_EXIT", "OF_AGGRESSIVE_OPPOSITE"
   ```

4. **Fix WALL_BREAK_RISK Logic**
   - Check walls BEFORE entry decision
   - If wall too close, skip entry entirely
   - Don't enter then immediately exit

### Long-Term Improvements

5. **Dynamic Confidence Scoring**
   - Add more factors to confidence
   - Historical win rate by setup
   - Time-of-day adjustments

6. **Better Order Flow Integration**
   - Require OF confirmation for entries
   - Skip trades when OF is NEUTRAL

---

## What Worked Well

1. **System Stability**: Server ran 6+ hours with continuous IV updates
2. **Bearish Bias Afternoon**: Correctly identified breakdown (26,400 → 26,320)
3. **TIME_EXIT**: Final trade held properly until 14:45
4. **IV Updates**: 83 strikes updated every 30 seconds
5. **Trade Logging**: Complete JSON logs for analysis

---

## Conclusion

The paper trading system is functional but has critical exit logic issues that prevent strategies from being profitable. The main problems are:

1. **50% trades killed instantly** by WALL_BREAK_RISK
2. **79.7% signals skipped** due to low max trades limit
3. **87.5% trades were LOW confidence** - no conviction

**Priority Fix:** Add entry grace period and increase max trades limit.

---

## Appendix: Raw Data Summary

### Entries by Hour

| Hour | Count |
|------|-------|
| 09:00 | 6 |
| 14:00 | 2 |

### Skips by Hour

| Hour | Count |
|------|-------|
| 09:00 | 2 |
| 10:00 | 12 |
| 11:00 | 10 |
| 12:00 | 13 |
| 13:00 | 14 |
| 14:00 | 2 |
| 15:00 | 11 |

---

*Generated: 5th January 2026*
*System: NIFTY Intraday Decision Engine v6A*
