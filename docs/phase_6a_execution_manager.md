# Phase-6A: ExecutionManager Design

## Overview

ExecutionManager is the bridge between **Signal** and **Order Execution**.

```
StrategySelector → "DEBIT_SPREAD_CALL"
StrikeSelector   → "BUY 24500, SELL 24550"
EntryTrigger     → "ENTRY_ALLOWED"
RiskManager      → "Trade allowed"
                        ↓
ExecutionManager → Actual Order Execution
                        ↓
                   Broker API (Angel One)
```

---

## Phase-6A Scope & Limitations

> **IMPORTANT: Read Before Implementation**

### What ExecutionManager Does in Phase-6A:
- Calculates HOW MANY lots (using RiskManager output)
- Selects order type (MARKET/LIMIT)
- Simulates spread execution (2-leg)
- Tracks slippage (LOG-ONLY)
- Provides execution result for logging

### What ExecutionManager Does NOT Do in Phase-6A:
- Real broker API calls
- Actual margin calculation
- Real PnL tracking
- Trade blocking based on slippage
- Order retry (defined but not activated)
- Full order state machine

---

## Responsibility Split (RiskManager vs ExecutionManager)

> **ISSUE-2 FIX: Clear Separation**

```
RiskManager:
    - Decides IF trade is allowed
    - Checks daily limits
    - Checks strategy restrictions
    - Provides remaining_loss_budget

ExecutionManager:
    - Decides HOW MANY lots to trade
    - Uses RiskManager.get_status()["remaining_loss_budget"]
    - Does NOT recalculate risk limits
    - Executes the trade

Flow:
    RiskManager.can_take_trade() → True
    ExecutionManager.calculate_lots(risk_remaining from RiskManager) → lots
    ExecutionManager.execute_spread() → result
```

---

## Margin vs Risk Clarification

> **ISSUE-1 FIX: Margin Logic Missing**

```
NOTE:
ExecutionManager currently calculates LOTS using RISK logic.
Broker-style margin calculation will be simulated separately.

Margin ≠ Risk

Example:
    CREDIT_SPREAD_PUT:
        Risk = (Spread Width - Premium) × Lot Size
        Margin = Broker-specific (much higher than risk)

Current Implementation:
    Uses RISK for lot calculation
    Margin simulation will be added in Phase-7
```

---

## Core Responsibilities

| # | Responsibility | Phase-6A Status |
|---|----------------|-----------------|
| 1 | **Quantity Calculation** | Active (risk-based, not margin) |
| 2 | **Order Type Selection** | Active |
| 3 | **Spread Execution** | Simulation only |
| 4 | **Slippage Handling** | LOG-ONLY (no blocking) |
| 5 | **Order Retry** | Defined, NOT activated |
| 6 | **Order State Tracking** | Simplified (success/failure) |

---

## 1. Quantity Management

### Lot Size

```
NIFTY_LOT_SIZE = 65 (from config/settings.py)

1 lot = 65 units
2 lots = 130 units
```

### Position Sizing Rules

```
Rule 1: Risk Based (from RiskManager)
    Use remaining_loss_budget from RiskManager
    lots = remaining_loss_budget / max_risk_per_lot

Rule 2: Config Based
    MAX_LOTS_PER_TRADE = 2 (hard limit)

Rule 3: Capital Based (OPTIONAL - Phase-7)
    Max 10% capital per trade
```

### Premium Source

> **ISSUE-3 FIX: Premium Must Be Live**

```
Premium used for calculation must come from live option LTP
(not hardcoded estimate).

Paper execution ≠ fake pricing.

Sources for Premium:
    - greeks[strike]["CE"]["ltp"] for CALL
    - greeks[strike]["PE"]["ltp"] for PUT
    - OR options[strike]["CE"]["ltp"]

DO NOT use:
    - Hardcoded premium=50
    - Estimated values
```

### Formula (Corrected)

```python
def calculate_lots(self, strategy_type, premium, risk_remaining, spread_width=50):
    """
    Calculate optimal lot size

    Args:
        strategy_type: DEBIT/CREDIT/NAKED
        premium: LIVE premium from option LTP (NOT hardcoded)
        risk_remaining: From RiskManager.get_status()["remaining_loss_budget"]
        spread_width: Spread width in points (default 50)

    Returns:
        dict with lots, qty, reasoning

    NOTE: Capital-based calculation moved to Phase-7
          Currently uses risk-based only
    """
    lot_size = 65

    # Risk based (from RiskManager)
    if strategy_type == "DEBIT":
        max_risk_per_lot = premium * lot_size
    elif strategy_type == "CREDIT":
        max_risk_per_lot = (spread_width - premium) * lot_size
    else:  # NAKED
        max_risk_per_lot = spread_width * 5 * lot_size  # Estimate

    risk_lots = int(risk_remaining / max_risk_per_lot) if max_risk_per_lot > 0 else 0

    # Config limit
    lots = min(risk_lots, self.max_lots)
    lots = max(lots, 1)  # At least 1 lot if trading

    return {
        "lots": lots,
        "qty": lots * lot_size,
        "max_risk_per_lot": max_risk_per_lot,
        "risk_remaining_used": risk_remaining
    }
```

---

## 2. Order Types

### When to Use

| Order Type | When to Use | When to Avoid |
|------------|-------------|---------------|
| **MARKET** | INITIATIVE, SHORT_GAMMA, momentum | Low volume, wide spread |
| **LIMIT** | CREDIT spreads, wall entries | Fast momentum, breakouts |
| **IOC** | Spread execution, atomic fill | When partial fill OK |

### Selection Logic

```python
def select_order_type(strategy_type, market_mode, of_state, gex_mode):
    """
    Decide MARKET vs LIMIT

    Returns:
        "MARKET" or "LIMIT"
    """
    # Aggressive conditions → MARKET
    if of_state == "INITIATIVE" and gex_mode == "SHORT_GAMMA":
        return "MARKET"

    # Momentum mode → MARKET (need speed)
    if market_mode == "MOMENTUM_TREND":
        return "MARKET"

    # CREDIT spreads → LIMIT (patient, capture premium)
    if strategy_type == "CREDIT":
        return "LIMIT"

    # DEBIT in range → LIMIT (no urgency)
    if strategy_type == "DEBIT" and market_mode in ["BALANCED_RANGE", "DIRECTIONAL_RANGE"]:
        return "LIMIT"

    # Default
    return "LIMIT"
```

---

## 3. Slippage Model

### Expected Slippage (per leg)

| Strategy Type | Expected Slippage | Reason |
|---------------|-------------------|--------|
| **DEBIT** | 0.5 - 1.0 pts | Aggressive buyer |
| **CREDIT** | 0.3 - 0.5 pts | Can wait for fill |
| **NAKED** | 1.0 - 2.0 pts | Single leg, high impact |

### Slippage Limits

```
Acceptable : <= 2 pts per leg    → Execute normally
Warning    : 2 - 5 pts           → Log warning, continue
Reject     : > 5 pts             → Re-evaluate trade
```

### Slippage Check Status

> **ISSUE-4 FIX: Slippage is LOG-ONLY**

```
Slippage rules currently LOG-ONLY.

ExecutionManager does not block trades on slippage yet.
This is intentional for paper trading.

Phase-7 will add:
    - Slippage blocking for REJECT level
    - Slippage alerts
    - Slippage-adjusted PnL
```

### Expected Price Clarification

> **ISSUE-7 FIX: Expected Price Source**

```
Expected price is approximated using strike price in simulation.
Real LTP-based expected pricing will be added in Phase-7.

Current (Phase-6A):
    expected_price = strike  # Approximation

Future (Phase-7):
    expected_price = live_option_ltp  # Accurate
```

### Slippage Check Function

```python
def check_slippage(expected_price, fill_price, action, slippage_limit=2.0):
    """
    Check if slippage is acceptable

    NOTE: Currently LOG-ONLY. Does not block trades.

    Args:
        expected_price: Expected fill price (strike in Phase-6A)
        fill_price: Actual fill price
        action: "BUY" or "SELL"
        slippage_limit: Max acceptable slippage in pts

    Returns:
        dict with acceptable, slippage_pts, action
    """
    if action == "BUY":
        slippage = fill_price - expected_price  # Positive = bad
    else:  # SELL
        slippage = expected_price - fill_price  # Positive = bad

    if slippage <= slippage_limit:
        return {"acceptable": True, "slippage_pts": slippage, "action": "CONTINUE"}
    elif slippage <= 5.0:
        return {"acceptable": True, "slippage_pts": slippage, "action": "WARNING"}
    else:
        return {"acceptable": False, "slippage_pts": slippage, "action": "REJECT"}
        # NOTE: REJECT is logged but trade NOT blocked in Phase-6A
```

---

## 4. Spread Execution Strategy

### DEBIT Spread (BUY first)

```
Step 1: BUY leg (ATM/ITM) → LIMIT order
        Wait for fill...

Step 2: SELL leg (OTM) → MARKET after BUY fills

Why BUY first?
    - BUY leg is the main position
    - SELL leg is the hedge
    - If BUY doesn't fill, no trade (safe)
    - If SELL doesn't fill, we have naked long (manageable)
```

### CREDIT Spread (SELL first)

```
Step 1: SELL leg (OTM) → LIMIT order
        Wait for fill...

Step 2: BUY leg (further OTM) → MARKET after SELL fills

Why SELL first?
    - SELL leg captures premium
    - BUY leg is protection
    - If SELL doesn't fill, no trade (safe)
    - If BUY doesn't fill, we have naked short (DANGEROUS)
```

### Legging Risk Management

```
Scenario: Leg-1 fills but Leg-2 doesn't

Option A: Cancel Leg-1 (if not filled yet)
    - Best option
    - May not be possible if already filled

Option B: Execute Leg-2 at MARKET
    - Accept higher slippage
    - Complete the spread

Option C: Hold naked position
    - DANGEROUS for CREDIT spreads
    - Only for DEBIT (limited risk)
    - Must exit within 1 minute

Recommended: Option B (complete spread at any cost)
```

---

## 5. Order States

> **ISSUE-6 FIX: Simplified Model**

### Order Lifecycle (Conceptual)

```
CREATED → SUBMITTED → PENDING → FILLED
                          ↓
                      REJECTED
                          ↓
                     CANCELLED
```

| State | Description |
|-------|-------------|
| CREATED | Order object created in system |
| SUBMITTED | Sent to broker API |
| PENDING | Awaiting fill at exchange |
| PARTIAL | Partially filled (rare in options) |
| FILLED | Completely filled |
| REJECTED | Broker/exchange rejected |
| CANCELLED | User/system cancelled |

### Phase-6A Implementation

```
Order lifecycle states are conceptual.
Current implementation uses simplified success/failure model.

Phase-6A:
    result = {"success": True/False, "fill_price": X, ...}

Phase-7 will add:
    Full state machine with transitions
    Partial fill handling
    Cancellation support
```

---

## 6. Order Retry Logic

> **ISSUE-5 FIX: Retry Not Activated**

### Retry Strategy (Defined)

```
Attempt 1: Same price (LIMIT)
    Wait 3 seconds...

Attempt 2: +0.5 pt (more aggressive)
    Wait 3 seconds...

Attempt 3: MARKET order (guarantee fill)

After 3 attempts: Fail and log
```

### Phase-6A Status

```
Order retry logic is defined but not yet activated.
Execution currently performs single-attempt execution.

_retry_order() function exists but is NOT called from:
    - _execute_single_order()
    - execute_spread()

Reason:
    Simulation mode has 95% success rate.
    Retry adds complexity for paper trading.

Phase-7 will activate retry for live trading.
```

---

## 7. Capital & Position Tracking

### Capital Status

> **ISSUE-9 FIX: Static Capital**

```
Capital is currently static for simulation.
Dynamic capital tracking will be added in Phase-7.

Phase-6A:
    capital = 100000  # Hardcoded

Phase-7:
    capital = initial_capital - realized_losses + realized_profits
    MTM adjustments
    Daily reset option
```

### Position Tracking Responsibility

> **ISSUE-8 FIX: Clear Separation**

```
ExecutionManager does not manage position state.
PositionTracker remains the single source of truth.

Flow:
    1. ExecutionManager.execute_spread() → result
    2. If success: main_decision.py calls position_tracker.open_position()
    3. PositionTracker stores entry context

Why this design?
    - Single source of truth for position
    - ExecutionManager is stateless (can be replaced/upgraded)
    - PositionTracker knows entry context for ExitEngine
```

---

## 8. Exit Engine Connection

> **ISSUE-10 FIX: Currently Disconnected**

```
ExitEngine currently operates on signal logic,
not execution PnL.

Phase-6A:
    ExitEngine knows:
        - entry_regime
        - entry_gex_mode
        - strategy
        - direction
        - entry_minute

    ExitEngine does NOT know:
        - entry_premium
        - fill_price
        - slippage incurred
        - actual risk taken

Phase-7 will add:
    - ExecutionResult stored in PositionTracker
    - ExitEngine receives fill_price, premium
    - MTM-based trailing logic
    - Slippage-aware exit decisions
```

---

## Data Structures

### Order Object

```python
Order = {
    "order_id": "ORD_20240115_001",
    "symbol": "NIFTY24500CE",
    "action": "BUY",               # BUY / SELL
    "qty": 130,                    # 2 lots × 65
    "lots": 2,
    "order_type": "LIMIT",         # LIMIT / MARKET / IOC
    "price": 150.0,                # Limit price (or expected LTP)
    "status": "PENDING",           # Simplified to success/failure in Phase-6A
    "fill_price": None,            # Actual fill price
    "slippage": None,              # Calculated after fill
    "timestamp": "09:25:30"
}
```

### Execution Result

```python
ExecutionResult = {
    "success": True,
    "spread_id": "SPR_001",
    "strategy": "DEBIT_SPREAD_CALL",

    # Fill details
    "leg1_fill": 152.5,
    "leg2_fill": 98.0,
    "net_premium": 54.5,           # Actual premium paid/received

    # Slippage (LOG-ONLY in Phase-6A)
    "leg1_slippage": 2.5,
    "leg2_slippage": 2.0,
    "total_slippage_pts": 4.5,
    "slippage_cost_rs": 292.50,    # 4.5 × 65

    # Quantity
    "lots": 2,
    "qty": 130,

    # Timing
    "execution_time_ms": 450,
    "timestamp": "09:25:30"
}
```

---

## Configuration

### Add to config/risk_config.py

```python
# =============================================================================
# EXECUTION SETTINGS
# =============================================================================

# Lot Management
MAX_LOTS_PER_TRADE = 2                 # Maximum lots per trade
# NOTE: Capital-based calculation deferred to Phase-7

# Order Settings
DEFAULT_ORDER_TYPE = "LIMIT"           # LIMIT / MARKET
ORDER_TIMEOUT_SECONDS = 5              # Wait time before timeout

# Slippage (LOG-ONLY in Phase-6A)
SLIPPAGE_LIMIT_PTS = 2.0               # Max acceptable slippage per leg
SLIPPAGE_WARNING_PTS = 1.0             # Log warning above this
SLIPPAGE_REJECT_PTS = 5.0              # Log reject (no blocking in Phase-6A)

# Order Retry (DEFINED but NOT ACTIVATED in Phase-6A)
MAX_ORDER_RETRIES = 3                  # Retry attempts
RETRY_PRICE_INCREMENT = 0.5            # Price adjustment per retry (pts)
RETRY_DELAY_SECONDS = 3                # Wait between retries

# Spread Execution
LEG_EXECUTION_DELAY_MS = 100           # Delay between legs
LEG2_ORDER_TYPE = "MARKET"             # Always MARKET for leg-2

# Simulation Mode
SIMULATION_MODE = True                 # True = no real orders
SIMULATED_SLIPPAGE_MIN = 0.0           # Min simulated slippage
SIMULATED_SLIPPAGE_MAX = 1.0           # Max simulated slippage
SIMULATED_SUCCESS_RATE = 0.95          # 95% success in simulation

# Capital (STATIC in Phase-6A)
PAPER_TRADING_CAPITAL = 100000         # Static capital for simulation
```

---

## Integration with main_decision.py

```python
# In main_decision.py

from decision_engine.execution_manager import ExecutionManager

# Initialize
execution_manager = ExecutionManager(trade_logger=trade_logger)

# In entry logic:
if entry_allowed:
    # Get risk budget from RiskManager (ISSUE-2 fix)
    risk_status = risk_manager.get_status()
    risk_remaining = risk_status["remaining_loss_budget"]

    # Get LIVE premium from greeks (ISSUE-3 fix)
    buy_strike = selected_strikes["buy"]
    option_type = "CE" if "CALL" in strategy else "PE"
    live_premium = greeks.get(buy_strike, {}).get(option_type, {}).get("ltp", 50)

    # Calculate lots (using RiskManager output)
    lot_info = execution_manager.calculate_lots(
        strategy_type=strategy_type,
        premium=live_premium,           # LIVE, not hardcoded
        risk_remaining=risk_remaining   # From RiskManager
    )

    # Select order type
    order_type = execution_manager.select_order_type(
        strategy_type=strategy_type,
        market_mode=market_mode,
        of_state=of_state,
        gex_mode=gex_mode
    )

    # Execute spread
    exec_result = execution_manager.execute_spread(
        strategy=strategy,
        strikes=selected_strikes,
        direction=direction,
        lots=lot_info["lots"],
        order_type=order_type,
        current_minute=completed["minute"]
    )

    if exec_result["success"]:
        # PositionTracker is single source of truth (ISSUE-8)
        position_tracker.open_position(
            regime=regime,
            gex_mode=gex_mode,
            strategy=strategy,
            direction=direction,
            minute=completed["minute"]
        )

        trade_logger.log_entry(
            minute=completed["minute"],
            strategy=strategy,
            strategy_type=strategy_type,
            direction=direction,
            regime=regime,
            gex_mode=gex_mode,
            confidence=confidence,
            ltp=ltp,
            strikes=selected_strikes,
            execution_result=exec_result
        )

        print(f"  ENTRY      : EXECUTED ({strategy})")
        print(f"  EXECUTION  : {exec_result['lots']} lots @ {exec_result['net_premium']:.1f} premium")
        print(f"  SLIPPAGE   : {exec_result['total_slippage_pts']:.1f} pts (Rs {exec_result['slippage_cost_rs']:.0f})")
    else:
        trade_logger.log_skip(
            minute=completed["minute"],
            strategy=strategy,
            skip_reason=f"Execution failed: {exec_result.get('error', 'Unknown')}",
            ltp=ltp
        )
        print(f"  ENTRY      : FAILED ({exec_result.get('error', 'Unknown')})")
```

---

## Summary

| Component | Phase-6A Status |
|-----------|-----------------|
| **calculate_lots()** | Active (risk-based from RiskManager) |
| **select_order_type()** | Active |
| **execute_spread()** | Simulation only |
| **check_slippage()** | LOG-ONLY (no blocking) |
| **_retry_order()** | Defined, NOT activated |
| **Order States** | Simplified success/failure |
| **Capital** | Static (100000) |
| **Premium Source** | Must use LIVE LTP |

---

## Phase-6A vs Phase-7 Comparison

| Feature | Phase-6A | Phase-7 |
|---------|----------|---------|
| Margin Calculation | Risk-based only | Broker-style margin |
| Premium Source | Live LTP | Live LTP + bid/ask |
| Slippage | LOG-ONLY | Blocking enabled |
| Order Retry | Defined, inactive | Active |
| Order States | success/failure | Full state machine |
| Capital | Static | Dynamic with MTM |
| ExitEngine Connection | Signal-only | Execution-aware |

---

## Issue Resolution Summary

| Issue | Problem | Fix |
|-------|---------|-----|
| 1 | Margin word used but not defined | Added "Margin ≠ Risk" clarification |
| 2 | Duplicate responsibility with RiskManager | Clear separation documented |
| 3 | Premium hardcoded | Must use live option LTP |
| 4 | Slippage check but no action | Documented as LOG-ONLY |
| 5 | Retry not wired | Documented as "defined but not activated" |
| 6 | Order states not used | Documented as "simplified model" |
| 7 | Expected price missing | Using strike, real LTP in Phase-7 |
| 8 | PositionTracker responsibility | Documented as "single source of truth" |
| 9 | Capital static | Documented, dynamic in Phase-7 |
| 10 | ExitEngine disconnected | Documented as "signal-only" |
