# SENSEX vs NIFTY Pair Trading Strategy

## Overview

Inter-index pair trading strategy that exploits correlation divergence between SENSEX and NIFTY options during expiry days. When one index spikes, the premium NET between both indices compresses, creating mean-reversion opportunities.

---

## 1. Index Parameters

| Parameter | SENSEX | NIFTY |
|-----------|--------|-------|
| Lot Size | 20 | 65 |
| Spot Price (approx) | ~80,000 | ~26,000 |
| Notional/Lot | ₹16,00,000 | ₹16,90,000 |
| Expiry Day | **Thursday** | **Tuesday** |
| Correlation | ~95%+ |

**Lot Size Ratio:** 65 ÷ 20 = **3.25 (~3.2)**

**Notional Match:** 1 lot SENSEX ≈ 1 lot NIFTY (rupee exposure matched)

---

## 2. Trading Days

| Days | Focus Index | Reason |
|------|-------------|--------|
| **Monday - Tuesday** | NIFTY | NIFTY expiry Tuesday - High gamma, fast theta decay |
| **Wednesday - Thursday** | SENSEX | SENSEX expiry Thursday - High gamma, fast theta decay |

### Why Expiry Days Matter:
- Near-expiry options have **high gamma** = Premium reacts more to spot moves
- **Theta decay accelerates** = Premiums melt faster
- **Spike capture easier** = Divergence more pronounced

---

## 3. Trade Types

### Same Side Trading Only:
- **Call vs Call** - Both bullish legs
- **Put vs Put** - Both bearish legs

### Trade Direction:
| Spike Direction | Action |
|-----------------|--------|
| Call side spike | SELL spiked index CE + BUY other index CE |
| Put side spike | SELL spiked index PE + BUY other index PE |

---

## 4. Strike Selection Methods

### Method 1: ATM Based
Compare ATM strikes of both indices.

```
SENSEX Spot: 80,000 → ATM = 80,000 CE/PE
NIFTY Spot: 26,000 → ATM = 26,000 CE/PE
```

### Method 2: Percentage Distance
Same % away from spot for both indices.

```
Example: 0.5% OTM Calls
SENSEX: 80,000 × 1.005 = 80,400 CE
NIFTY: 26,000 × 1.005 = 26,130 → Round to 26,150 CE
```

### Method 3: Delta Based
Same delta strikes for both indices.

| Delta | Use Case |
|-------|----------|
| 0.5 (ATM) | Maximum gamma exposure |
| 0.4 | Balanced risk-reward |
| 0.3 | Lower premium, higher leverage |

```
Example: 0.4 Delta Calls
SENSEX: Find strike with 0.4 delta
NIFTY: Find strike with 0.4 delta
→ Delta exposure matched for better hedge
```

### Leg Positioning Optimization:
| Leg | Preferred Position | Reason |
|-----|-------------------|--------|
| BUY leg | ATM / Slightly ITM | Better delta, less theta decay |
| SELL leg | Slightly OTM | Higher premium capture on spike |

---

## 5. NET Calculation

### Formula:
```
NET = (NIFTY Premium × 65) - (SENSEX Premium × 20)
```

### Process:

#### Step 1: Normal State NET
```
SENSEX ATM CE: 150 × 20 = ₹3,000
NIFTY ATM CE: 70 × 65 = ₹4,550
NET = ₹4,550 - ₹3,000 = ₹1,550
```

#### Step 2: After Spike - Check NEW ATM
**IMPORTANT:** Always use NEW ATM after index moves, not old ATM.

```
Index moved → ATM shifted
Calculate NET on NEW ATM strikes
NEW NET = ₹1,395 (example: 10% drop)
```

#### Step 3: NET Change %
```
NET Change % = ((OLD NET - NEW NET) / OLD NET) × 100
NET Change % = ((1550 - 1395) / 1550) × 100 = 10%
```

---

## 6. Entry Rules

### Entry Condition:
```
NET DROP ≥ 10% from normal state = ENTRY SIGNAL
```

### Entry Process:
1. Monitor NET continuously (ATM / Delta / % OTM based)
2. Spike detected in one index
3. Calculate NEW ATM NET
4. If NET dropped ≥ 10% → **ENTRY**

### Trade Execution:
| Scenario | NIFTY Expiry Day (Mon-Tue) | SENSEX Expiry Day (Wed-Thu) |
|----------|---------------------------|----------------------------|
| Call Spike | BUY SENSEX CE + SELL NIFTY CE | BUY NIFTY CE + SELL SENSEX CE |
| Put Spike | BUY SENSEX PE + SELL NIFTY PE | BUY NIFTY PE + SELL SENSEX PE |

**Logic:** SELL the spiked (expiring) index, BUY the stable (non-expiring) index

---

## 7. Exit Rules

### Exit Condition 1: Spike Cooldown (Target)
```
NET recovers toward normal range
Exit when NET normalizes = PROFIT
```

### Exit Condition 2: Stop Loss
```
STOP LOSS TRIGGER:
Both indices' % change parity exceeds ±0.15%
```

#### Stop Loss Calculation:
```
SENSEX % Change = (Current - Entry) / Entry × 100
NIFTY % Change = (Current - Entry) / Entry × 100

Parity = |SENSEX % Change - NIFTY % Change|

IF Parity > 0.15% → STOP LOSS EXIT
```

#### Example:
```
Entry:
SENSEX Spot: 80,000
NIFTY Spot: 26,000

Current:
SENSEX Spot: 80,200 → +0.25%
NIFTY Spot: 26,030 → +0.115%

Parity = |0.25% - 0.115%| = 0.135% → HOLD (< 0.15%)

If SENSEX: +0.30%, NIFTY: +0.10%
Parity = |0.30% - 0.10%| = 0.20% → STOP LOSS (> 0.15%)
```

---

## 8. Quantity Management

### Current: 1:1 Lot Ratio
- 1 lot SENSEX (20) vs 1 lot NIFTY (65)
- Notional exposure approximately matched

### Advanced: Delta-Adjusted Ratio
```
SENSEX Delta Exposure = Delta × 20 × Spot
NIFTY Delta Exposure = Delta × 65 × Spot

Adjust quantity to match delta exposure
```

---

## 9. Monitoring Dashboard Requirements

| Feature | Description |
|---------|-------------|
| Real-time NET | Track NET for ATM, Delta-based, % OTM strikes |
| Historical NET Range | Store normal NET range for comparison |
| Auto ATM Update | Recalculate ATM when spot moves |
| Spike Alert | Alert when NET drops ≥ 10% |
| Parity Monitor | Track % change parity for stop loss |
| Entry/Exit Signals | Automated signal generation |

### Strike Pairs to Monitor:
1. ATM vs ATM
2. 0.3 Delta vs 0.3 Delta
3. 0.4 Delta vs 0.4 Delta
4. 0.5 Delta vs 0.5 Delta
5. 0.25% OTM vs 0.25% OTM
6. 0.5% OTM vs 0.5% OTM

---

## 10. Complete Trade Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                      PHASE 1: MONITORING                        │
├─────────────────────────────────────────────────────────────────┤
│  • Identify trading day focus (NIFTY Mon-Tue / SENSEX Wed-Thu) │
│  • Track multiple strike pairs NET continuously                 │
│  • Store baseline NET values                                    │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                   PHASE 2: SPIKE DETECTION                      │
├─────────────────────────────────────────────────────────────────┤
│  • Index moved significantly                                    │
│  • ATM shifted to new strike                                    │
│  • Calculate NEW ATM NET                                        │
│  • Compare: NET DROP ≥ 10%?                                     │
└─────────────────────────────────────────────────────────────────┘
                              │
                      ┌───────┴───────┐
                      │               │
                  NET < 10%       NET ≥ 10%
                      │               │
                      ▼               ▼
               [WAIT/MONITOR]   [ENTRY SIGNAL]
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────┐
│                   PHASE 3: TRADE EXECUTION                      │
├─────────────────────────────────────────────────────────────────┤
│  • Select strike pair (ATM / Delta / % OTM)                    │
│  • BUY leg: ATM/ITM preferred                                   │
│  • SELL leg: OTM preferred                                      │
│  • Execute: SELL expiring index + BUY non-expiring index       │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                   PHASE 4: POSITION MONITORING                  │
├─────────────────────────────────────────────────────────────────┤
│  • Track NET recovery                                           │
│  • Monitor % change parity                                      │
│  • Watch for exit signals                                       │
└─────────────────────────────────────────────────────────────────┘
                              │
                      ┌───────┴───────┐
                      │               │
              NET Recovers      Parity > 0.15%
                      │               │
                      ▼               ▼
               [TARGET EXIT]    [STOP LOSS EXIT]
                      │               │
                      └───────┬───────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                   PHASE 5: TRADE CLOSED                         │
├─────────────────────────────────────────────────────────────────┤
│  • Calculate P&L                                                │
│  • Log trade for analysis                                       │
│  • Return to PHASE 1                                            │
└─────────────────────────────────────────────────────────────────┘
```

---

## 11. Risk Parameters Summary

| Parameter | Value |
|-----------|-------|
| Entry Threshold | NET drop ≥ 10% |
| Stop Loss | % Parity > ±0.15% |
| Lot Ratio | 1:1 (SENSEX:NIFTY) |
| Trading Days | Mon-Tue (NIFTY exp) / Wed-Thu (SENSEX exp) |
| Trade Type | Same side (CE-CE or PE-PE) |

---

## 12. Key Formulas

### NET Calculation:
```
NET = (NIFTY_Premium × 65) - (SENSEX_Premium × 20)
```

### NET Change %:
```
NET_Change_% = ((Old_NET - New_NET) / Old_NET) × 100
```

### % Parity (Stop Loss):
```
SENSEX_% = ((SENSEX_Current - SENSEX_Entry) / SENSEX_Entry) × 100
NIFTY_% = ((NIFTY_Current - NIFTY_Entry) / NIFTY_Entry) × 100
Parity = |SENSEX_% - NIFTY_%|
```

### Percentage OTM Strike:
```
Strike = Spot × (1 ± OTM_%)
Round to nearest valid strike
```

---

## Notes

- Always use **NEW ATM** after spike, not old ATM
- Expiring index has higher gamma = spikes more
- Non-expiring index is relatively stable
- Correlation-based strategy = Mean reversion expected
- Both indices must be tracked for parity stop loss

---

## 13. Future Improvements & Enhancements

### 13.1 Entry Improvements

#### A. Scaled Entry (Pyramiding)
Instead of all-in at 10% NET drop:
```
NET Drop 10% → Entry 50% quantity
NET Drop 15% → Add 30% quantity
NET Drop 20% → Add 20% quantity

Benefit: Better average entry price
```

#### B. Volume Confirmation
```
Spike ke saath volume spike bhi check karo:
- High volume spike = Real move, jaldi cool down
- Low volume spike = Weak, may continue

Entry only when: NET drop ≥ 10% + Volume spike confirm
```

#### C. IV Divergence Check
```
Normal: SENSEX IV ≈ NIFTY IV (difference stable)

Entry Signal Enhanced:
- NET drop ≥ 10%
- IV difference bhi abnormal ho
- Double confirmation = Stronger signal
```

#### D. Time Filter
```
Avoid entries during:
- First 15 minutes (9:15-9:30) - Opening volatility
- Last 30 minutes (3:00-3:30) - Expiry chaos

Best entry window: 9:45 AM - 2:30 PM
```

---

### 13.2 Exit Improvements

#### A. Trailing NET Recovery
```
Current: Fixed exit on NET recovery

Better: Trailing exit
- NET recovers 5% → Trail stop at 3% recovery
- NET recovers 7% → Trail stop at 5% recovery
- Lock profits as NET recovers
```

#### B. Partial Profit Booking
```
NET Recovery 5% → Book 40% position
NET Recovery 7% → Book 30% position
NET Recovery 10% → Exit remaining

Benefit: Secure profits, let winners run
```

#### C. Time-Based Exit
```
NIFTY Expiry (Tuesday):
- Must exit by 3:00 PM Tuesday
- Don't hold into last 30 min chaos

SENSEX Expiry (Thursday):
- Must exit by 3:00 PM Thursday
```

#### D. IV Crush Exit
```
After spike, IV drops = Premium crush

Monitor IV:
- If IV drops 20%+ from spike = Exit signal
- Premium already crushed, limited upside
```

---

### 13.3 Strike Selection Improvements

#### A. Dynamic Delta Based on IV
```
High IV Environment (VIX > 18):
- Use 0.4 delta strikes
- Lower gamma risk

Low IV Environment (VIX < 14):
- Use 0.5 delta (ATM)
- Maximize gamma capture
```

#### B. Skew Comparison
```
Track IV skew between indices:
- SENSEX Call IV vs NIFTY Call IV
- SENSEX Put IV vs NIFTY Put IV

Entry when skew diverges abnormally
Better strike = Where skew divergence maximum
```

#### C. OI-Based Strike Selection
```
High OI strikes = More liquidity, better fills
Avoid strikes with very low OI

Filter: Only trade strikes with OI > 1 lakh
```

#### D. Bid-Ask Spread Filter
```
Wide spread = Slippage eats profit

Rule: Entry only if spread < 1% of premium
Both legs must pass this filter
```

---

### 13.4 Risk Management Improvements

#### A. Daily Drawdown Limit
```
Max loss per day: ₹X (define based on capital)

If daily loss hits limit → Stop trading for day
Benefit: Prevents revenge trading
```

#### B. Maximum Trades Per Day
```
Limit: 3-4 trades per day maximum

Overtrading = More slippage, more mistakes
Quality > Quantity
```

#### C. Position Sizing by Volatility
```
High VIX day: Reduce quantity by 30%
Normal VIX: Full quantity
Low VIX: Can increase slightly

Benefit: Risk-adjusted position sizing
```

#### D. Correlation Breakdown Alert
```
Normal correlation: ~95%

Alert if correlation drops below 90%
- Strategy may not work
- Indices moving independently
- Pause trading until correlation restores
```

---

### 13.5 Advanced Monitoring

#### A. Greeks Dashboard
```
Track real-time:
┌─────────────────────────────────────────┐
│  SENSEX CE    │  NIFTY CE    │  DIFF   │
├─────────────────────────────────────────┤
│  Delta: 0.45  │  Delta: 0.48 │  -0.03  │
│  Gamma: 0.002 │  Gamma: 0.003│  -0.001 │
│  Theta: -15   │  Theta: -12  │  -3     │
│  Vega: 18     │  Vega: 22    │  -4     │
│  IV: 14.5%    │  IV: 13.8%   │  +0.7%  │
└─────────────────────────────────────────┘
```

#### B. Historical NET Distribution
```
Collect NET data over time:
- Average NET
- Standard deviation
- 1σ, 2σ bands

Entry when NET crosses 2σ = Statistical edge
```

#### C. Optimal Entry Time Analysis
```
Track which hours give best results:
- 10:00-11:00 AM spikes
- 1:30-2:30 PM spikes
- Post-lunch volatility

Focus on high-probability windows
```

---

### 13.6 Data Analysis & Backtesting

#### A. Historical Backtest
```
Run strategy on past 6 months data:
- Win rate by day
- Average profit per trade
- Maximum drawdown
- Best performing delta/strike method
```

#### B. Day-wise Performance
```
Track separately:
- Monday performance
- Tuesday (NIFTY expiry) performance
- Wednesday performance
- Thursday (SENSEX expiry) performance

Identify best days
```

#### C. Holding Time Analysis
```
Track:
- Average time to target
- Average time to stop loss
- Optimal holding period

Maybe 5-10 min hold is optimal, not more
```

---

### 13.7 Advanced Strategy Additions

#### A. Vega Hedge
```
If Vega exposure unbalanced:
- Add small VIX futures position
- Or adjust strike selection for Vega neutral
```

#### B. Straddle NET Comparison
```
Instead of just CE-CE or PE-PE:
Track full straddle NET

SENSEX Straddle value vs NIFTY Straddle value
More comprehensive view
```

#### C. Futures Basis Check
```
Before entry, check futures premium:
- SENSEX futures premium
- NIFTY futures premium

Abnormal basis = Market stress, be cautious
```

---

### 13.8 Alert System

```
┌─────────────────────────────────────────────────────────────┐
│  ALERT LEVELS                                               │
├─────────────────────────────────────────────────────────────┤
│  YELLOW: NET drop 7-9%     → Prepare for entry             │
│  GREEN:  NET drop ≥ 10%    → Entry signal                  │
│  RED:    Parity > 0.12%    → Warning, watch closely        │
│  STOP:   Parity > 0.15%    → Exit immediately              │
│  INFO:   IV divergence     → Additional confirmation       │
└─────────────────────────────────────────────────────────────┘
```

---

### 13.9 Implementation Priority

| Priority | Improvement | Impact |
|----------|-------------|--------|
| **HIGH** | Time filter (avoid first/last 30 min) | Reduce bad entries |
| **HIGH** | Partial profit booking | Lock profits |
| **HIGH** | Daily drawdown limit | Capital protection |
| **MEDIUM** | Scaled entry | Better avg price |
| **MEDIUM** | IV divergence check | Better confirmation |
| **MEDIUM** | Historical NET bands | Statistical edge |
| **LOW** | Vega hedge | Advanced optimization |
| **LOW** | Correlation monitoring | Edge case protection |

---

### 13.10 Summary: Current vs Improved

| Category | Current | Suggested Improvement |
|----------|---------|----------------------|
| Entry | NET ≥ 10% | + Volume confirm + IV check + Time filter |
| Exit | Parity 0.15% | + Trailing NET + Partial booking + Time exit |
| Strikes | ATM/Delta | + Dynamic delta + OI filter + Spread filter |
| Risk | Basic SL | + Daily limit + Max trades + Vol-adjusted size |
| Monitoring | Manual | + Greeks dashboard + Historical bands + Alerts |
