# Order Flow Review - Industry Standard Analysis

**Created:** 7th January 2026
**File Reviewed:** `decision_engine/order_flow.py`
**Purpose:** Deep review of Order Flow implementation against professional trading standards

---

## Executive Summary

| Metric | Score |
|--------|-------|
| Core Concept | 6/10 |
| Volume Tracking | 2/10 |
| Initiative Detection | 5/10 |
| Absorption Detection | 5/10 |
| Edge Cases | 4/10 |
| **OVERALL** | **4.5/10** |

**Main Problem:** Code uses TRADE COUNTS instead of VOLUME. This is fundamentally incorrect for Order Flow analysis.

---

## What is Order Flow?

Order Flow analysis studies the actual buy/sell pressure by examining:
- **WHO** is aggressive (buyer or seller)
- **HOW MUCH** volume they're trading
- **WHERE** in the order book trades happen

### Key Industry Concepts

| Concept | Definition |
|---------|------------|
| **Delta** | Volume at Ask - Volume at Bid |
| **Cumulative Delta** | Running sum of Delta across session |
| **Initiative** | Aggressive large volume trades |
| **Absorption** | Large volume traded but price doesn't move |
| **Imbalance** | One-sided volume dominance |

---

## Issue #1: Trade Count vs Volume (CRITICAL)

### Industry Standard
```
Delta = Σ(Volume at ASK) - Σ(Volume at BID)
```

### Current Code (Line 170)
```python
diff = self.buy_initiative_count - self.sell_initiative_count  # ❌ Count, not volume
```

### Problem Example

| Scenario | Trade Count | Volume (Lots) | Current Code Says | Reality |
|----------|-------------|---------------|-------------------|---------|
| 1 big buyer | 1 trade at ASK | 500 lots | Weak signal | STRONG BUY |
| 500 small buyers | 500 trades at ASK | 500 lots | Very strong | Same as above |

**Current code treats 1 trade = 1 trade, regardless of size.**

### Fix Required
```python
# Track volume, not just count
self.volume_at_ask += ltq   # Sum of LTQ when trade at ASK
self.volume_at_bid += ltq   # Sum of LTQ when trade at BID
```

---

## Issue #2: Missing Volume Tracking

### Current State

| Variable | What it tracks | Industry Need |
|----------|----------------|---------------|
| `trades_at_ask` | Count of trades | ❌ Need volume |
| `trades_at_bid` | Count of trades | ❌ Need volume |
| `buy_initiative_count` | Count | ❌ Need volume |
| `sell_initiative_count` | Count | ❌ Need volume |

### Required Variables

```python
# Volume tracking (MISSING)
self.volume_at_ask = 0        # Sum of LTQ at ASK
self.volume_at_bid = 0        # Sum of LTQ at BID
self.total_volume = 0         # Sum of all LTQ

# Initiative volume (MISSING)
self.buy_initiative_volume = 0   # Volume of aggressive buys
self.sell_initiative_volume = 0  # Volume of aggressive sells

# Delta (MISSING)
self.minute_delta = 0         # volume_at_ask - volume_at_bid
self.cumulative_delta = 0     # Running session delta
```

---

## Issue #3: Initiative Detection Logic

### Current Logic (Line 84-88)
```python
if trade_side == "ASK":
    self.trades_at_ask += 1
    if ltq > avg_ltq and price_up:
        self.buy_initiative_count += 1  # ❌ Just increments count
```

### Problems

1. **No volume tracking** - 500-lot trade counted same as 1-lot
2. **Threshold too simple** - `ltq > avg_ltq` (should be 1.5x or 2x)
3. **No large trade flag** - Trades > 100 lots should be special

### Industry Standard

```python
if trade_side == "ASK":
    self.trades_at_ask += 1
    self.volume_at_ask += ltq  # ✅ Track volume

    if ltq > avg_ltq * 1.5 and price_up:  # ✅ 50% above average
        self.buy_initiative_count += 1
        self.buy_initiative_volume += ltq  # ✅ Track initiative volume

        if ltq >= 100:  # ✅ Large trade detection
            self.large_buy_trades.append({
                'time': timestamp,
                'volume': ltq,
                'price': ltp
            })
```

---

## Issue #4: Absorption Detection Logic

### Current Logic (Line 198-202)
```python
ask_absorption = (
    self.trades_at_ask >= self.absorption_trades and  # ❌ Count-based
    price_change <= self.absorption_price_threshold and
    initiative_balanced
)
```

### Problems

1. **Count-based** - 5 trades of 1 lot ≠ 5 trades of 100 lots
2. **No volume ratio** - Should check volume vs average
3. **No directional absorption** - Who is being absorbed?

### Industry Standard

```python
avg_minute_volume = self.get_average_minute_volume()

ask_absorption = (
    self.volume_at_ask >= avg_minute_volume * 1.5 and  # ✅ Volume-based
    price_change <= 2 and  # Price didn't move
    abs(self.minute_delta) < avg_minute_volume * 0.2  # ✅ Delta near zero
)
```

### Absorption Interpretation

| Scenario | Volume at ASK | Price Change | Meaning |
|----------|---------------|--------------|---------|
| Buyers absorbed | High | Near zero | Sellers absorbing buy pressure |
| Sellers absorbed | High at BID | Near zero | Buyers absorbing sell pressure |

---

## Issue #5: LTQ History Reset Bug

### Current Code (Line 126)
```python
def _reset_minute(self, minute, ltp):
    self.ltq_history = []  # ❌ Resets to empty
```

### Problem

1. First 5-10 ticks of new minute have very low `avg_ltq`
2. Almost every trade looks "above average"
3. False initiative signals at minute boundaries

### Timeline Example

```
Minute 09:31:
  - Tick 1: ltq=50, history=[50], avg=50
  - Tick 2: ltq=30, history=[50,30], avg=40
  - Tick 3: ltq=35, history=[50,30,35], avg=38

Minute 09:32 starts:
  - history = [] (RESET!)
  - Tick 1: ltq=25, history=[25], avg=25 ← Any trade > 25 is "above average"
  - Tick 2: ltq=30, history=[25,30], avg=27.5

  A normal 30-lot trade looks like initiative because avg is artificially low!
```

### Fix Options

```python
# Option 1: Keep last N values (recommended)
self.ltq_history = self.ltq_history[-10:] if self.ltq_history else []

# Option 2: Don't reset at all (rolling window handles it)
# Remove the reset line entirely

# Option 3: Use session average
# Keep a separate session_avg_ltq that never resets
```

---

## Issue #6: Missing Industry Features

| Feature | Description | Current Status | Priority |
|---------|-------------|----------------|----------|
| **Cumulative Delta** | Running delta across session | ❌ Missing | HIGH |
| **Delta Divergence** | Price up but delta down = weakness | ❌ Missing | HIGH |
| **Volume Profile** | Volume at each price level | ❌ Missing | MEDIUM |
| **Imbalance Ratio** | ask_vol / bid_vol | ❌ Missing | MEDIUM |
| **Large Trade Detection** | Flag trades > 100 lots | ❌ Missing | HIGH |
| **POC (Point of Control)** | Price with most volume | ❌ Missing | LOW |

### Cumulative Delta Importance

```
Session Start: Cumulative Delta = 0

09:15: Delta = +500  → Cumulative = +500 (buyers leading)
09:16: Delta = -200  → Cumulative = +300 (still bullish)
09:17: Delta = -400  → Cumulative = -100 (sellers took over!)
09:18: Delta = +50   → Cumulative = -50  (still bearish overall)
```

**Current code has NO session-level view. Each minute is isolated.**

### Delta Divergence

```
Bullish Divergence:
  - Price making lower lows
  - But Cumulative Delta making higher lows
  - = Hidden buying, reversal likely

Bearish Divergence:
  - Price making higher highs
  - But Cumulative Delta making lower highs
  - = Hidden selling, reversal likely
```

---

## Issue #7: Bias Calculation Weakness

### Current Code (Line 164-177)
```python
def _calculate_bias(self):
    diff = self.buy_initiative_count - self.sell_initiative_count

    if diff > self.initiative_threshold:  # threshold = 3
        return "BULLISH"
    elif diff < -self.initiative_threshold:
        return "BEARISH"
    else:
        return "NEUTRAL"
```

### Problems

1. **Count-based** - Volume ignored
2. **Fixed threshold** - 3 trades regardless of market activity
3. **No strength indicator** - BULLISH could be barely bullish or very bullish

### Industry Standard

```python
def _calculate_bias(self):
    # Use volume-based delta
    delta = self.volume_at_ask - self.volume_at_bid
    total = self.volume_at_ask + self.volume_at_bid

    if total == 0:
        return "NEUTRAL", 0

    # Delta ratio (-1 to +1)
    delta_ratio = delta / total

    if delta_ratio > 0.2:  # More than 60% at ASK
        strength = min(100, int(delta_ratio * 100))
        return "BULLISH", strength
    elif delta_ratio < -0.2:  # More than 60% at BID
        strength = min(100, int(abs(delta_ratio) * 100))
        return "BEARISH", strength
    else:
        return "NEUTRAL", 0
```

---

## Recommended Rewrite

### New Variables to Add

```python
def __init__(self, ...):
    # Existing
    self.ltq_window = ltq_window
    self.current_minute = None
    self.prev_ltp = None

    # NEW: Volume tracking
    self.volume_at_ask = 0
    self.volume_at_bid = 0
    self.volume_at_mid = 0
    self.total_volume = 0

    # NEW: Initiative volume
    self.buy_initiative_volume = 0
    self.sell_initiative_volume = 0

    # NEW: Delta tracking
    self.minute_delta = 0
    self.cumulative_delta = 0  # Session-level, never resets

    # NEW: Large trade tracking
    self.large_trades = []  # Trades > 100 lots

    # Keep counts for reference
    self.trades_at_ask = 0
    self.trades_at_bid = 0
    self.buy_initiative_count = 0
    self.sell_initiative_count = 0
```

### New Update Logic

```python
def update(self, ltp, ltq, best_bids, best_asks, timestamp):
    # ... existing minute check ...

    trade_side = self._detect_trade_side(ltp, best_bids, best_asks)

    # Track volume (NEW)
    self.total_volume += ltq

    if trade_side == "ASK":
        self.trades_at_ask += 1
        self.volume_at_ask += ltq  # NEW

        if ltq > avg_ltq * 1.5 and price_up:
            self.buy_initiative_count += 1
            self.buy_initiative_volume += ltq  # NEW

    elif trade_side == "BID":
        self.trades_at_bid += 1
        self.volume_at_bid += ltq  # NEW

        if ltq > avg_ltq * 1.5 and price_down:
            self.sell_initiative_count += 1
            self.sell_initiative_volume += ltq  # NEW

    else:
        self.trades_at_mid += 1
        self.volume_at_mid += ltq  # NEW

    # Large trade detection (NEW)
    if ltq >= 100:
        self.large_trades.append({
            'time': timestamp,
            'price': ltp,
            'volume': ltq,
            'side': trade_side
        })
```

### New Delta Calculation

```python
def _calculate_delta(self):
    """Calculate minute delta and update cumulative"""
    self.minute_delta = self.volume_at_ask - self.volume_at_bid
    self.cumulative_delta += self.minute_delta
    return self.minute_delta
```

### New Bias Calculation

```python
def _calculate_bias(self):
    """Volume-weighted bias with strength"""
    delta = self.volume_at_ask - self.volume_at_bid
    total = self.volume_at_ask + self.volume_at_bid

    if total < 100:  # Not enough volume
        return "NEUTRAL", 0

    ratio = delta / total  # -1 to +1

    if ratio > 0.15:
        strength = min(100, int(ratio * 150))
        return "BULLISH", strength
    elif ratio < -0.15:
        strength = min(100, int(abs(ratio) * 150))
        return "BEARISH", strength
    else:
        return "NEUTRAL", 0
```

---

## Summary of Required Changes

| # | Change | Priority | Complexity |
|---|--------|----------|------------|
| 1 | Add volume tracking variables | 🔴 HIGH | Easy |
| 2 | Track volume_at_ask/bid instead of just count | 🔴 HIGH | Easy |
| 3 | Add initiative volume tracking | 🔴 HIGH | Easy |
| 4 | Fix LTQ history reset bug | 🔴 HIGH | Easy |
| 5 | Add Delta calculation (minute + cumulative) | 🔴 HIGH | Medium |
| 6 | Volume-weighted bias calculation | 🟡 MEDIUM | Medium |
| 7 | Large trade detection | 🟡 MEDIUM | Easy |
| 8 | Delta divergence detection | 🟢 LOW | Medium |
| 9 | Volume profile | 🟢 LOW | Complex |

---

## Files to Modify

| File | Changes |
|------|---------|
| `decision_engine/order_flow.py` | Complete rewrite with volume tracking |
| `main_decision.py` | Update to use new OF output format |
| `config/settings.py` | Add OF config (large_trade_threshold, etc.) |

---

## Next Steps

1. **Phase 1:** Add volume tracking (keep existing logic working)
2. **Phase 2:** Add Delta calculation
3. **Phase 3:** Update bias to use volume
4. **Phase 4:** Add large trade detection
5. **Phase 5:** Add cumulative delta and divergence

---

*Document Version: 1.0*
*Last Updated: 7th January 2026*
