# Enhanced Entry/Exit Rules - Signal Persistence Logic

**Created:** 6th January 2026
**Based on:** Deep analysis of 6th Jan 2026 trading data
**Purpose:** Prevent flip-flop entries, catch trend instead of bounces

---

## Problem Statement

Original system had these issues:
1. Signal flip-flop every 1-2 minutes causing multiple entries/exits
2. Catching bounces instead of actual trend
3. WALL_BREAK_RISK triggering without checking actual price vs wall distance
4. Entry Engine allowing trades that Exit Engine immediately rejects
5. No trend confirmation before trading

**Result on 6th Jan:** 6 trades, 6 instant exits, 0 profit

---

## Solution: Multi-Layer Filter System

### Layer 1: Opening Range Breakout (ORB) Filter

**Purpose:** Determine the day's trend direction before taking any trades

```
ORB CALCULATION:
────────────────
Time Range: 09:15 - 09:45 (First 30 minutes)
ORB_HIGH = Highest price in this range
ORB_LOW  = Lowest price in this range

BREAKOUT CONFIRMATION:
──────────────────────
- Price must break ORB level AND stay outside for 10+ consecutive minutes
- Break above ORB_HIGH + hold 10 min → BULLISH DAY
- Break below ORB_LOW + hold 10 min  → BEARISH DAY
- No breakout by 12:00 → RANGE DAY (only IRON_CONDOR allowed)

TRADING RULE:
─────────────
- BULLISH DAY: Only take Bullish directional trades
- BEARISH DAY: Only take Bearish directional trades
- RANGE DAY:   Only IRON_CONDOR or no trades
```

**Example from 6th Jan:**
```
ORB_HIGH: 26371.4 (at 09:15)
ORB_LOW:  26305.8 (at 09:28)

09:56: Price briefly broke above 26371.4 (26374.1)
09:57: Price fell back below (26368.5) → FALSE BREAKOUT

11:16: Price broke below 26305.8 (26290.0)
11:26: Still below after 10 minutes → BEARISH CONFIRMED

Result: Only Bearish trades allowed after 11:26
```

---

### Layer 2: Time Filter

**Purpose:** Avoid volatile open and close periods

```
TRADING WINDOW:
───────────────
Start: 09:30 (skip first 15 min opening volatility)
End:   15:15 (exit before last 15 min closing volatility)

RULES:
──────
- No new entries before 09:30
- No new entries after 15:15
- All positions must exit by 15:15 (Time Filter Exit)
- ORB calculation: 09:15-09:45 (observe but don't trade)
```

---

### Layer 3: Consecutive Signal Confirmation

**Purpose:** Avoid flip-flop entries, require persistence

```
ENTRY REQUIREMENT:
──────────────────
Need 3 CONSECUTIVE minutes with:
1. Same direction (all Bullish OR all Bearish)
2. |Score| >= 30 in each minute

TRACKING:
─────────
consecutive_count = 0
last_valid_direction = None

For each minute:
  if |score| >= 30:
    if direction == last_valid_direction:
      consecutive_count += 1
    else:
      consecutive_count = 1
      last_valid_direction = direction
  else:
    consecutive_count = 0  # Reset on weak signal

  if consecutive_count >= 3:
    # Entry signal confirmed!
```

**Example:**
```
09:45: Bullish +30 → consecutive=1
09:46: Bullish +50 → consecutive=2
09:47: Bullish +40 → consecutive=3 ✓ ENTRY SIGNAL!
```

---

### Layer 4: Price Alignment Check

**Purpose:** Confirm signal matches actual price movement

```
PRICE ALIGNMENT RULE:
─────────────────────
Before entry, check if direction matches 5-minute price trend:

price_5min_ago = LTP at (current_time - 5 minutes)
price_now = current LTP
price_change = price_now - price_5min_ago

For BULLISH entry: price_change must be > 0 (price going UP)
For BEARISH entry: price_change must be < 0 (price going DOWN)

If not aligned → SKIP entry (signal is noise)
```

**Example:**
```
At 11:57 Bearish entry signal:
  5-min ago (11:52): 26310.6
  Now (11:57): 26303.0
  Change: -7.6 pts (DOWN)
  Direction: Bearish
  Aligned: YES ✓ → Entry allowed
```

---

### Layer 5: Strong Opposite Exit

**Purpose:** Hold through noise, exit only on strong reversal

```
EXIT RULE:
──────────
Stay in position until:
1. Strong opposite signal: |Score| >= 40 in OPPOSITE direction
2. Time Filter: 15:15 reached
3. Stop Loss hit (separate risk management)

DO NOT EXIT on:
- Weak opposite signals (|score| < 40)
- Neutral signals
- Same direction signals (even if weak)
```

**Example:**
```
Position: Bearish (entered at 11:57)

12:47: Bullish +30 → Hold (not strong enough)
13:11: Bullish +30 → Hold (not strong enough)
13:47: Bullish +30 → Hold (not strong enough)
15:15: Time Filter → EXIT

No Bullish >= +40 signal all day → Held till time filter
```

---

## Complete Entry Checklist

```
┌─────────────────────────────────────────────────────────────────┐
│                    ENTRY CHECKLIST                              │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  □ 1. TIME FILTER                                              │
│       └── Current time between 09:30 and 15:15?                │
│                                                                 │
│  □ 2. ORB CONFIRMATION                                         │
│       └── ORB breakout confirmed (10 min hold)?                │
│       └── Trade direction matches ORB direction?               │
│                                                                 │
│  □ 3. CONSECUTIVE SIGNALS                                      │
│       └── 3 consecutive minutes same direction?                │
│       └── Each minute |score| >= 30?                           │
│                                                                 │
│  □ 4. PRICE ALIGNMENT                                          │
│       └── 5-min price trend matches direction?                 │
│                                                                 │
│  □ 5. NO CONFLICTING CONDITIONS                                │
│       └── Not already in a position?                           │
│       └── Max trades not reached?                              │
│                                                                 │
│  ALL CHECKED? → ENTRY ALLOWED                                  │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## Complete Exit Checklist

```
┌─────────────────────────────────────────────────────────────────┐
│                    EXIT CHECKLIST                               │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  EXIT if ANY of these conditions met:                          │
│                                                                 │
│  □ 1. STRONG OPPOSITE SIGNAL                                   │
│       └── |Score| >= 40 in opposite direction                  │
│                                                                 │
│  □ 2. TIME FILTER                                              │
│       └── Time >= 15:15                                        │
│                                                                 │
│  □ 3. STOP LOSS (Risk Management)                              │
│       └── Position loss exceeds max allowed                    │
│                                                                 │
│  DO NOT EXIT for:                                               │
│  ✗ Weak opposite signals (|score| < 40)                        │
│  ✗ Neutral signals                                             │
│  ✗ WALL_BREAK_RISK (removed - was causing instant exits)       │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## Simulation Results: 6th January 2026

### Without Enhanced Rules (Original System)
```
Trades: 6
Instant Exits: 6
Profit: 0
```

### With Enhanced Rules (No ORB)
```
Trades: 3
Wins: 0
Losses: 3
P/L: -56.6 pts
Problem: Caught bounces instead of trend
```

### With Enhanced Rules + ORB Filter
```
Trades: 1
Wins: 1
Losses: 0
P/L: +21.9 pts

Trade Details:
├── Entry: 11:57 BEARISH @ 26303.0
├── Exit:  15:15 (Time Filter) @ 26281.1
└── Profit: +21.9 pts
```

---

## Implementation Priority

### Phase 1: Critical (Immediate)
1. Add ORB calculation and tracking
2. Add ORB breakout confirmation logic
3. Block trades until ORB confirmed

### Phase 2: Entry Filters
4. Add consecutive signal tracking (3 min same direction)
5. Add score threshold check (|score| >= 30)
6. Add price alignment check (5-min trend)

### Phase 3: Exit Fixes
7. Remove WALL_BREAK_RISK instant exit
8. Add strong opposite exit (|score| >= 40)
9. Add time filter exit (15:15)

### Phase 4: Config Updates
10. Update MAX_TRADES to 15
11. Add ORB parameters to config
12. Add time filter parameters to config

---

## Config Parameters

```python
# ORB Settings
ORB_START_TIME = "09:15"
ORB_END_TIME = "09:45"
ORB_CONFIRMATION_MINUTES = 10  # Minutes to confirm breakout

# Time Filter
TRADING_START_TIME = "09:30"
TRADING_END_TIME = "15:15"

# Signal Persistence
CONSECUTIVE_SIGNALS_REQUIRED = 3
MIN_SCORE_THRESHOLD = 30
PRICE_ALIGNMENT_LOOKBACK = 5  # Minutes

# Exit Rules
STRONG_OPPOSITE_SCORE = 40
MAX_TRADES_PER_DAY = 15
```

---

## Files to Modify

| File | Changes |
|------|---------|
| `decision_engine/orb_tracker.py` | NEW: ORB calculation and tracking |
| `decision_engine/signal_persistence.py` | NEW: Consecutive signal tracking |
| `decision_engine/strategy_engine/entry_trigger.py` | Add all entry checks |
| `decision_engine/strategy_engine/exit_engine.py` | Remove WALL_BREAK_RISK, add strong opposite |
| `main_decision.py` | Integrate ORB and signal persistence |
| `config/risk_config.py` | Add new parameters |

---

## Flowchart

```
                         START
                           │
                           ▼
                 ┌─────────────────┐
                 │  09:15-09:45    │
                 │  Calculate ORB  │
                 └────────┬────────┘
                          │
                          ▼
                 ┌─────────────────┐
                 │ Wait for ORB    │
                 │ Breakout + 10min│
                 └────────┬────────┘
                          │
              ┌───────────┼───────────┐
              ▼           ▼           ▼
         ┌────────┐  ┌────────┐  ┌────────┐
         │BULLISH │  │BEARISH │  │ RANGE  │
         │  DAY   │  │  DAY   │  │  DAY   │
         └───┬────┘  └───┬────┘  └───┬────┘
             │           │           │
             ▼           ▼           ▼
        Only Bull   Only Bear   Only Iron
        Trades      Trades      Condor
             │           │           │
             └─────┬─────┘           │
                   ▼                 │
          ┌────────────────┐         │
          │ 3 Consecutive  │         │
          │ |Score| >= 30  │         │
          └───────┬────────┘         │
                  │                  │
                  ▼                  │
          ┌────────────────┐         │
          │ Price Aligned? │         │
          └───────┬────────┘         │
                  │                  │
                  ▼                  │
          ┌────────────────┐         │
          │     ENTRY      │◄────────┘
          └───────┬────────┘
                  │
                  ▼
          ┌────────────────┐
          │ Wait for Exit: │
          │ • Opposite >=40│
          │ • Time 15:15   │
          │ • Stop Loss    │
          └───────┬────────┘
                  │
                  ▼
          ┌────────────────┐
          │      EXIT      │
          └────────────────┘
```

---

*Document Version: 1.0*
*Last Updated: 6th January 2026*
