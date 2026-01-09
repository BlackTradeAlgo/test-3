# Phase-6A: Production Safety Design

## Overview

Phase-6A adds production-grade safety features to the Decision Engine:
- **RiskManager**: Strategy-wise risk calculation and daily limits
- **TradeLogger**: Complete trade audit trail
- **ErrorHandler**: Graceful error handling without crashes

---

## Strategy-Wise Risk Analysis

### Understanding Risk by Strategy Type

| Strategy Type | Max Loss Formula | Risk Level | Example (NIFTY) |
|--------------|------------------|------------|-----------------|
| **DEBIT** | Premium Paid x Lot Size | FIXED | Rs 150 x 65 = Rs 9,750 |
| **CREDIT** | (Spread Width - Premium) x Lot Size | FIXED | (50 - 20) x 65 = Rs 1,950 |
| **NAKED** | UNLIMITED | UNLIMITED | Theoretically infinite |

### Detailed Risk Calculation

#### 1. DEBIT SPREAD (CALL/PUT)
```
Max Loss = Premium Paid x Lot Size

Example:
- Buy CALL 24500 @ Rs 180
- Sell CALL 24600 @ Rs 130
- Net Premium = Rs 50 (paid)
- Max Loss = 50 x 65 = Rs 3,250

Risk: FIXED - You can only lose what you paid
Profit: Capped at (Spread Width - Premium) x Lot Size
```

#### 2. CREDIT SPREAD (CALL/PUT)
```
Max Loss = (Spread Width - Premium Received) x Lot Size

Example:
- Sell PUT 24300 @ Rs 45
- Buy PUT 24250 @ Rs 25
- Net Premium = Rs 20 (received)
- Spread Width = 50 pts
- Max Loss = (50 - 20) x 65 = Rs 1,950

Risk: FIXED - Limited to spread width minus premium
Profit: Capped at Premium Received x Lot Size
```

#### 3. NAKED OPTIONS (CALL/PUT)
```
Max Loss = UNLIMITED (theoretically)

Example:
- Sell naked CALL 24600 @ Rs 100
- If NIFTY goes to 24800: Loss = 200 x 65 = Rs 13,000
- If NIFTY goes to 25000: Loss = 400 x 65 = Rs 26,000
- No upper limit!

Risk: UNLIMITED - Never recommended without strict controls
Profit: Limited to Premium Received x Lot Size
```

---

## Risk Calculation Scope (Phase-6A Limitation)

> **IMPORTANT**

Phase-6A risk calculation is **ESTIMATION-BASED**, not execution-accurate.

### Current Assumptions:
- Spread width = default (50 pts)
- Premium paid / received = estimated values
- No live option price or fill confirmation

### Purpose:
- Capital discipline
- Strategy-level risk blocking
- NOT exact PnL accounting

### What This Means:
```
Phase-6A RiskManager uses DEFAULT estimates:
    DEBIT premium_paid = 100 (if not provided)
    CREDIT premium_received = 20 (if not provided)
    Spread width = 50 pts (always)

These are PLACEHOLDERS for capital discipline,
NOT actual trade values.
```

**Actual premium-based risk will be implemented in Phase-7 (Execution Layer).**

---

## Daily PnL Source (Phase-6A Scope)

Phase-6A does **NOT** calculate real PnL.

### What's Missing:
- No broker fills
- No mark-to-market
- No option price tracking after entry

### PnL Updates Expected From:
- Manual input (testing)
- OR future Execution Engine (Phase-7)

### Therefore:
```
DAILY_MAX_LOSS and DAILY_MAX_PROFIT act as
*logical circuit breakers*, not financial guarantees.

They will block new entries when limits hit,
but actual P&L calculation requires Phase-7.
```

---

## Entry Flow Order (Correct Logical Flow)

### Phase-6A Entry Flow:

```
StrategySelector
    ↓
StrikeSelector
    ↓
EntryTrigger (market permission)
    ↓
RiskManager (capital permission, estimate-based)
    ↓
PositionTracker.open_position()
```

> **NOTE:**
> RiskManager is executed AFTER strike selection,
> but BEFORE position opening.
>
> RiskManager in Phase-6A does NOT have actual premium info.
> It uses estimates for capital discipline only.

---

## Configuration

### config/risk_config.py

```python
# config/risk_config.py
# Phase-6A: Risk Management Configuration

"""
NIFTY RISK CONFIGURATION

All monetary values in INR.
Lot size from config/settings.py = 65
"""

# =============================================================================
# INSTRUMENT SETTINGS (from settings.py)
# =============================================================================

NIFTY_LOT_SIZE = 65                    # NIFTY lot size (1 lot = 65 units)
STRIKE_INTERVAL = 50                   # Strike gap in points

# =============================================================================
# DAILY LIMITS
# =============================================================================

DAILY_MAX_LOSS = 5000                  # Stop trading if daily loss exceeds Rs 5,000
DAILY_MAX_PROFIT = 15000               # Optional: Lock profits after Rs 15,000
DAILY_MAX_TRADES = 6                   # Maximum 6 trades per day (overtrading prevention)

# =============================================================================
# PER-TRADE LIMITS
# =============================================================================

MAX_CAPITAL_PER_TRADE = 15000          # Maximum Rs 15,000 risk per single trade
MAX_LOTS_PER_TRADE = 2                 # Maximum 2 lots per trade

# =============================================================================
# STRATEGY-WISE RISK LIMITS
# =============================================================================

# Max loss allowed per strategy type (in Rs)
STRATEGY_RISK_LIMITS = {
    "DEBIT": 10000,                    # Debit spreads: Max Rs 10,000 per trade
    "CREDIT": 5000,                    # Credit spreads: Max Rs 5,000 per trade
    "NAKED": 0                         # NAKED: DISABLED by default (too risky)
}

# Allow NAKED trades?
ALLOW_NAKED = False                    # Set True only if you understand the risk

# =============================================================================
# TIME RESTRICTIONS
# =============================================================================

TRADING_START_TIME = "09:20"           # No trades before 9:20 AM
TRADING_END_TIME = "15:15"             # No new trades after 3:15 PM
CREDIT_EXIT_TIME = "14:45"             # Credit spreads must exit by 2:45 PM

# =============================================================================
# CIRCUIT BREAKERS
# =============================================================================

CONSECUTIVE_LOSS_LIMIT = 3             # Stop after 3 consecutive losses
COOLDOWN_AFTER_LOSS_MINUTES = 5        # Wait 5 min after loss before new trade
```

---

## Core Components

### 1. RiskManager Class

**File: `decision_engine/risk_manager.py`**

#### Trade Count Definition (IMPORTANT)

- `trade_count` represents the number of **ENTRIES taken**, not exits.
- Partial exits or trailing exits do NOT increment trade_count.
- Purpose: prevent overtrading, not count executions.

```
Trade Lifecycle:
    ENTRY → trade_count +1
    EXIT  → PnL update only (trade_count unchanged)
```

This prevents confusion between:
- Number of positions opened (trade_count)
- Number of exit events (not tracked separately)

```python
# decision_engine/risk_manager.py
# Phase-6A: Risk Management with Strategy-Wise Risk Calculation

"""
RISK MANAGER - Production Safety

Responsibilities:
    1. Calculate max risk per trade (strategy-specific, ESTIMATE-BASED)
    2. Track daily P&L (from manual input or Phase-7)
    3. Enforce daily limits
    4. Block trades when limits hit

Key Features:
    - Strategy-wise risk calculation (estimates)
    - Daily P&L tracking
    - Trade count limits (ENTRIES only)
    - Consecutive loss tracking
    - Cooldown after losses

LIMITATION:
    Phase-6A uses estimated premiums, not actual fill prices.
    Real PnL requires Phase-7 Execution Layer.
"""

from datetime import datetime, date
from config.risk_config import (
    NIFTY_LOT_SIZE,
    STRIKE_INTERVAL,
    DAILY_MAX_LOSS,
    DAILY_MAX_PROFIT,
    DAILY_MAX_TRADES,
    MAX_CAPITAL_PER_TRADE,
    MAX_LOTS_PER_TRADE,
    STRATEGY_RISK_LIMITS,
    ALLOW_NAKED,
    TRADING_START_TIME,
    TRADING_END_TIME,
    CREDIT_EXIT_TIME,
    CONSECUTIVE_LOSS_LIMIT,
    COOLDOWN_AFTER_LOSS_MINUTES
)


class RiskManager:
    """
    Risk Manager for Production Safety

    Tracks daily P&L, enforces limits, calculates strategy-wise risk.
    Resets daily. No broker integration (signal-based only).

    NOTE: trade_count = number of ENTRIES, not exits.
    """

    def __init__(self):
        self.today = date.today()
        self.daily_pnl = 0.0
        self.trade_count = 0              # ENTRIES only
        self.consecutive_losses = 0
        self.last_loss_time = None
        self.is_locked = False
        self.lock_reason = None

    # ─────────────────────────────────────────
    # DAILY RESET
    # ─────────────────────────────────────────

    def _check_day_reset(self):
        """Reset counters on new day"""
        if date.today() != self.today:
            self.today = date.today()
            self.daily_pnl = 0.0
            self.trade_count = 0
            self.consecutive_losses = 0
            self.last_loss_time = None
            self.is_locked = False
            self.lock_reason = None

    # ─────────────────────────────────────────
    # RISK CALCULATION (Strategy-Specific)
    # ─────────────────────────────────────────

    def calculate_max_risk(self, strategy_type, premium_paid=None,
                           premium_received=None, spread_width=50, lots=1):
        """
        Calculate maximum possible loss for a trade (ESTIMATE-BASED)

        Args:
            strategy_type: "DEBIT", "CREDIT", or "NAKED"
            premium_paid: Premium paid (for DEBIT) - ESTIMATED if None
            premium_received: Premium received (for CREDIT) - ESTIMATED if None
            spread_width: Spread width in points (default 50)
            lots: Number of lots (default 1)

        Returns:
            dict with max_risk, risk_per_lot, formula used

        NOTE: Uses default estimates when actual premium not provided.
              This is for capital discipline, not exact PnL.
        """
        lot_size = NIFTY_LOT_SIZE  # 65

        if strategy_type == "DEBIT":
            # Max Loss = Premium Paid x Lot Size x Lots
            if premium_paid is None:
                premium_paid = 100  # Default ESTIMATE
            risk_per_lot = premium_paid * lot_size
            max_risk = risk_per_lot * lots
            formula = f"Premium({premium_paid}) x LotSize({lot_size}) x Lots({lots})"

        elif strategy_type == "CREDIT":
            # Max Loss = (Spread Width - Premium Received) x Lot Size x Lots
            if premium_received is None:
                premium_received = 20  # Default ESTIMATE
            risk_per_lot = (spread_width - premium_received) * lot_size
            max_risk = risk_per_lot * lots
            formula = f"(Spread({spread_width}) - Premium({premium_received})) x LotSize({lot_size}) x Lots({lots})"

        elif strategy_type == "NAKED":
            # Unlimited risk - use maximum allowed
            risk_per_lot = spread_width * 10 * lot_size  # 10x spread as estimate
            max_risk = risk_per_lot * lots
            formula = f"UNLIMITED (estimate: {spread_width}x10 x {lot_size} x {lots})"

        else:
            max_risk = 0
            risk_per_lot = 0
            formula = "UNKNOWN_STRATEGY"

        return {
            "max_risk": max_risk,
            "risk_per_lot": risk_per_lot,
            "formula": formula,
            "strategy_type": strategy_type,
            "lots": lots,
            "is_estimate": premium_paid is None or premium_received is None
        }

    # ─────────────────────────────────────────
    # PRE-TRADE CHECK
    # ─────────────────────────────────────────

    def can_take_trade(self, strategy, strategy_type, current_minute=None):
        """
        Check if trade is allowed based on all risk rules

        Args:
            strategy: Full strategy name (DEBIT_SPREAD_CALL, etc.)
            strategy_type: "DEBIT", "CREDIT", or "NAKED"
            current_minute: Current time string (e.g., "09:25")

        Returns:
            tuple: (allowed: bool, reason: str)
        """
        self._check_day_reset()

        # Check if locked
        if self.is_locked:
            return False, f"LOCKED: {self.lock_reason}"

        # Check time restrictions
        if current_minute:
            if current_minute < TRADING_START_TIME:
                return False, f"Too early - trading starts at {TRADING_START_TIME}"
            if current_minute > TRADING_END_TIME:
                return False, f"Too late - no new trades after {TRADING_END_TIME}"

        # Check daily loss limit
        if self.daily_pnl <= -DAILY_MAX_LOSS:
            self.is_locked = True
            self.lock_reason = f"Daily loss limit hit: Rs {abs(self.daily_pnl):.0f}"
            return False, self.lock_reason

        # Check daily profit limit (optional lock)
        if DAILY_MAX_PROFIT > 0 and self.daily_pnl >= DAILY_MAX_PROFIT:
            self.is_locked = True
            self.lock_reason = f"Daily profit target hit: Rs {self.daily_pnl:.0f}"
            return False, self.lock_reason

        # Check trade count (ENTRIES only)
        if self.trade_count >= DAILY_MAX_TRADES:
            return False, f"Max trades ({DAILY_MAX_TRADES}) reached for today"

        # Check consecutive losses
        if self.consecutive_losses >= CONSECUTIVE_LOSS_LIMIT:
            return False, f"Consecutive loss limit ({CONSECUTIVE_LOSS_LIMIT}) hit"

        # Check cooldown after loss
        if self.last_loss_time and current_minute:
            cooldown_end = self._add_minutes(self.last_loss_time, COOLDOWN_AFTER_LOSS_MINUTES)
            if current_minute < cooldown_end:
                return False, f"Cooldown until {cooldown_end}"

        # Check NAKED restriction
        if strategy_type == "NAKED" and not ALLOW_NAKED:
            return False, "NAKED trades disabled in config"

        # Check strategy-wise risk limit
        risk_limit = STRATEGY_RISK_LIMITS.get(strategy_type, 0)
        if risk_limit <= 0:
            return False, f"{strategy_type} trades disabled"

        # All checks passed
        return True, "Trade allowed"

    # ─────────────────────────────────────────
    # TRADE COUNT INCREMENT (on ENTRY only)
    # ─────────────────────────────────────────

    def increment_trade_count(self):
        """
        Increment trade count on ENTRY

        Called when position is opened, NOT on exit.
        """
        self._check_day_reset()
        self.trade_count += 1

    # ─────────────────────────────────────────
    # POST-TRADE UPDATE (on EXIT only)
    # ─────────────────────────────────────────

    def record_trade_result(self, pnl, current_minute=None):
        """
        Record trade result and update P&L counters (on EXIT)

        Args:
            pnl: Profit/Loss in Rs (positive = profit, negative = loss)
            current_minute: Current time string

        NOTE: This does NOT increment trade_count.
              trade_count is incremented on ENTRY via increment_trade_count().
        """
        self._check_day_reset()

        self.daily_pnl += pnl

        if pnl < 0:
            self.consecutive_losses += 1
            self.last_loss_time = current_minute
        else:
            self.consecutive_losses = 0
            self.last_loss_time = None

    # ─────────────────────────────────────────
    # GETTERS
    # ─────────────────────────────────────────

    def get_status(self):
        """Get current risk manager status"""
        self._check_day_reset()
        return {
            "date": str(self.today),
            "daily_pnl": self.daily_pnl,
            "trade_count": self.trade_count,
            "consecutive_losses": self.consecutive_losses,
            "is_locked": self.is_locked,
            "lock_reason": self.lock_reason,
            "remaining_loss_budget": DAILY_MAX_LOSS + self.daily_pnl
        }

    def get_daily_pnl(self):
        """Get current daily P&L"""
        self._check_day_reset()
        return self.daily_pnl

    # ─────────────────────────────────────────
    # HELPERS
    # ─────────────────────────────────────────

    def _add_minutes(self, time_str, minutes):
        """Add minutes to time string"""
        try:
            hour, minute = map(int, time_str.split(":"))
            total_minutes = hour * 60 + minute + minutes
            new_hour = total_minutes // 60
            new_minute = total_minutes % 60
            return f"{new_hour:02d}:{new_minute:02d}"
        except:
            return time_str
```

---

### 2. TradeLogger Class

**File: `decision_engine/trade_logger.py`**

#### TradeLogger Performance Note

Phase-6A TradeLogger uses JSON read-append-write per log event.

**This is acceptable for:**
- 1-minute decision engines
- Low trade frequency systems (< 10 trades/day)

**For high-frequency or tick-level systems:**
- Buffered logging will be implemented in Phase-7
- Consider SQLite or time-series DB for production scale

```python
# decision_engine/trade_logger.py
# Phase-6A: Trade Logging with JSON Storage

"""
TRADE LOGGER - Audit Trail

Responsibilities:
    1. Log all trade entries
    2. Log all trade exits
    3. Log skip reasons
    4. Store as JSON for analysis

File Structure:
    data/trades/YYYY-MM-DD_trades.json

PERFORMANCE NOTE:
    Uses JSON read-append-write per event.
    Suitable for 1-minute candle systems.
    High-frequency logging requires buffering (Phase-7).
"""

import json
import os
from datetime import datetime, date


class TradeLogger:
    """
    Trade Logger for Audit Trail

    Logs entries, exits, skips to JSON files.
    One file per day. Append mode.
    """

    def __init__(self, log_dir="data/trades"):
        self.log_dir = log_dir
        self.today = None
        self.log_file = None
        self._ensure_dir()

    def _ensure_dir(self):
        """Create log directory if not exists"""
        os.makedirs(self.log_dir, exist_ok=True)

    def _get_log_file(self):
        """Get today's log file path"""
        today = date.today()
        if self.today != today:
            self.today = today
            self.log_file = os.path.join(
                self.log_dir,
                f"{today.strftime('%Y-%m-%d')}_trades.json"
            )
        return self.log_file

    def _append_log(self, record):
        """Append record to today's log file"""
        log_file = self._get_log_file()

        # Load existing logs
        logs = []
        if os.path.exists(log_file):
            try:
                with open(log_file, 'r') as f:
                    logs = json.load(f)
            except json.JSONDecodeError:
                logs = []

        # Append new record
        logs.append(record)

        # Write back
        with open(log_file, 'w') as f:
            json.dump(logs, f, indent=2)

    # ─────────────────────────────────────────
    # ENTRY LOGGING
    # ─────────────────────────────────────────

    def log_entry(self, minute, strategy, strategy_type, direction,
                  regime, gex_mode, confidence, ltp, strikes=None,
                  of_bias=None, of_state=None, risk_info=None):
        """
        Log trade entry

        Args:
            minute: Entry time (e.g., "09:25")
            strategy: Strategy name (e.g., "DEBIT_SPREAD_CALL")
            strategy_type: "DEBIT", "CREDIT", or "NAKED"
            direction: "Bullish" or "Bearish"
            regime: Current regime
            gex_mode: Current GEX mode
            confidence: "LOW", "MEDIUM", "HIGH"
            ltp: Entry price
            strikes: dict with buy/sell strikes
            of_bias: OrderFlow bias
            of_state: OrderFlow state
            risk_info: dict from RiskManager.calculate_max_risk()
        """
        record = {
            "type": "ENTRY",
            "timestamp": datetime.now().isoformat(),
            "minute": minute,
            "strategy": strategy,
            "strategy_type": strategy_type,
            "direction": direction,
            "regime": regime,
            "gex_mode": gex_mode,
            "confidence": confidence,
            "ltp": ltp,
            "strikes": strikes,
            "of_bias": of_bias,
            "of_state": of_state,
            "risk_info": risk_info
        }
        self._append_log(record)
        print(f"[LOG] ENTRY recorded: {strategy} @ {minute}")

    # ─────────────────────────────────────────
    # EXIT LOGGING
    # ─────────────────────────────────────────

    def log_exit(self, minute, strategy, exit_action, exit_reason,
                 entry_minute=None, ltp=None, pnl=None):
        """
        Log trade exit

        Args:
            minute: Exit time
            strategy: Strategy that was exited
            exit_action: "FULL_EXIT", "PARTIAL_EXIT", etc.
            exit_reason: Reason for exit
            entry_minute: Original entry time
            ltp: Exit price
            pnl: P&L if available (None in Phase-6A)
        """
        record = {
            "type": "EXIT",
            "timestamp": datetime.now().isoformat(),
            "minute": minute,
            "strategy": strategy,
            "exit_action": exit_action,
            "exit_reason": exit_reason,
            "entry_minute": entry_minute,
            "ltp": ltp,
            "pnl": pnl
        }
        self._append_log(record)
        print(f"[LOG] EXIT recorded: {exit_action} @ {minute} - {exit_reason}")

    # ─────────────────────────────────────────
    # SKIP LOGGING
    # ─────────────────────────────────────────

    def log_skip(self, minute, strategy, skip_reason, ltp=None):
        """
        Log skipped trade

        Args:
            minute: Time of skip
            strategy: Strategy that was skipped
            skip_reason: Why trade was skipped
            ltp: Current price
        """
        record = {
            "type": "SKIP",
            "timestamp": datetime.now().isoformat(),
            "minute": minute,
            "strategy": strategy,
            "skip_reason": skip_reason,
            "ltp": ltp
        }
        self._append_log(record)
        # Don't print for every skip - too noisy

    # ─────────────────────────────────────────
    # DAILY SUMMARY
    # ─────────────────────────────────────────

    def log_daily_summary(self, risk_status):
        """
        Log end-of-day summary

        Args:
            risk_status: dict from RiskManager.get_status()
        """
        record = {
            "type": "DAILY_SUMMARY",
            "timestamp": datetime.now().isoformat(),
            "date": str(date.today()),
            "daily_pnl": risk_status.get("daily_pnl", 0),
            "trade_count": risk_status.get("trade_count", 0),
            "consecutive_losses": risk_status.get("consecutive_losses", 0),
            "was_locked": risk_status.get("is_locked", False),
            "lock_reason": risk_status.get("lock_reason", None)
        }
        self._append_log(record)
        print(f"[LOG] Daily summary: PnL Rs {risk_status.get('daily_pnl', 0):.0f}, Trades: {risk_status.get('trade_count', 0)}")

    # ─────────────────────────────────────────
    # ERROR LOGGING
    # ─────────────────────────────────────────

    def log_error(self, minute, error_type, error_message, context=None):
        """
        Log errors for debugging

        Args:
            minute: Time of error
            error_type: Type of error
            error_message: Error message
            context: Additional context
        """
        record = {
            "type": "ERROR",
            "timestamp": datetime.now().isoformat(),
            "minute": minute,
            "error_type": error_type,
            "error_message": error_message,
            "context": context
        }
        self._append_log(record)
        print(f"[LOG] ERROR recorded: {error_type} - {error_message}")
```

---

### 3. ErrorHandler Class

**File: `decision_engine/error_handler.py`**

#### ErrorHandler Retry Scope

Retry behavior is **context-based**.

```
Retries are counted per error context and reset after skip.

Example:
    - Network error in "fetch_futures" → retry_counts["network_fetch_futures"] +1
    - After 3 retries → skip minute, reset counter
    - Next minute starts fresh

Purpose:
    - Avoid infinite retry loops
    - Prevent engine freeze on flaky network
    - Each minute gets fresh retry budget
```

Future improvement (Phase-7): minute-based reset for all contexts.

```python
# decision_engine/error_handler.py
# Phase-6A: Graceful Error Handling

"""
ERROR HANDLER - Graceful Degradation

Responsibilities:
    1. Catch and categorize errors
    2. Decide: Retry, Skip, or Shutdown
    3. Log errors for debugging
    4. Never crash the main loop

Error Categories:
    NETWORK  → Retry 3 times (per context), then skip minute
    DATA     → Skip minute (bad data)
    LOGIC    → Log and continue
    CRITICAL → Safe shutdown

RETRY SCOPE:
    Retries are context-based (e.g., "network_fetch_futures").
    Counter resets after skip or successful recovery.
"""


class ErrorHandler:
    """
    Error Handler for Graceful Degradation

    Catches errors, categorizes them, decides action.
    Never lets main loop crash.
    """

    def __init__(self, trade_logger=None, max_retries=3):
        self.trade_logger = trade_logger
        self.max_retries = max_retries
        self.retry_counts = {}      # {context_key: count} - resets after skip
        self.error_counts = {}      # {error_type: count} - daily totals
        self.is_shutdown = False
        self.shutdown_reason = None

    # ─────────────────────────────────────────
    # ERROR CATEGORIZATION
    # ─────────────────────────────────────────

    def categorize_error(self, error):
        """
        Categorize error by type

        Returns: NETWORK, DATA, LOGIC, or CRITICAL
        """
        error_str = str(error).lower()
        error_type = type(error).__name__

        # Network errors
        if any(word in error_str for word in ["connection", "timeout", "network", "socket", "refused"]):
            return "NETWORK"

        # Data errors
        if any(word in error_str for word in ["key", "index", "none", "empty", "missing"]):
            return "DATA"

        # Critical errors
        if error_type in ["MemoryError", "SystemExit", "KeyboardInterrupt"]:
            return "CRITICAL"

        # Default: Logic error
        return "LOGIC"

    # ─────────────────────────────────────────
    # ERROR HANDLING
    # ─────────────────────────────────────────

    def handle_error(self, error, context="", current_minute=None):
        """
        Handle error and decide action

        Args:
            error: Exception object
            context: Where error occurred (used for retry tracking)
            current_minute: Current time

        Returns:
            dict with action, should_retry, message
        """
        category = self.categorize_error(error)
        error_msg = str(error)

        # Track error counts (daily totals)
        self.error_counts[category] = self.error_counts.get(category, 0) + 1

        # Log error
        if self.trade_logger:
            self.trade_logger.log_error(
                minute=current_minute or "UNKNOWN",
                error_type=category,
                error_message=error_msg,
                context=context
            )

        # Handle by category
        if category == "NETWORK":
            return self._handle_network_error(error_msg, context)

        elif category == "DATA":
            return self._handle_data_error(error_msg, context)

        elif category == "CRITICAL":
            return self._handle_critical_error(error_msg, context)

        else:  # LOGIC
            return self._handle_logic_error(error_msg, context)

    def _handle_network_error(self, error_msg, context):
        """
        Handle network errors with retry

        Retries are context-based:
            - "network_fetch_futures" gets 3 retries
            - "network_fetch_greeks" gets 3 retries (separate)
            - Counter resets after skip
        """
        key = f"network_{context}"
        self.retry_counts[key] = self.retry_counts.get(key, 0) + 1

        if self.retry_counts[key] <= self.max_retries:
            return {
                "action": "RETRY",
                "should_retry": True,
                "message": f"Network error (attempt {self.retry_counts[key]}/{self.max_retries})",
                "wait_seconds": 2
            }
        else:
            self.retry_counts[key] = 0  # Reset for next time
            return {
                "action": "SKIP_MINUTE",
                "should_retry": False,
                "message": f"Network error - skipping minute after {self.max_retries} retries"
            }

    def _handle_data_error(self, error_msg, context):
        """Handle data errors - skip minute"""
        return {
            "action": "SKIP_MINUTE",
            "should_retry": False,
            "message": f"Data error in {context}: {error_msg[:50]}"
        }

    def _handle_logic_error(self, error_msg, context):
        """Handle logic errors - log and continue"""
        return {
            "action": "CONTINUE",
            "should_retry": False,
            "message": f"Logic error in {context}: {error_msg[:50]}"
        }

    def _handle_critical_error(self, error_msg, context):
        """Handle critical errors - safe shutdown"""
        self.is_shutdown = True
        self.shutdown_reason = f"Critical error: {error_msg}"
        return {
            "action": "SHUTDOWN",
            "should_retry": False,
            "message": f"CRITICAL: {error_msg[:100]}"
        }

    # ─────────────────────────────────────────
    # STATUS
    # ─────────────────────────────────────────

    def should_shutdown(self):
        """Check if shutdown is required"""
        return self.is_shutdown

    def get_shutdown_reason(self):
        """Get reason for shutdown"""
        return self.shutdown_reason

    def get_error_summary(self):
        """Get summary of errors today"""
        return {
            "error_counts": self.error_counts.copy(),
            "total_errors": sum(self.error_counts.values()),
            "is_shutdown": self.is_shutdown,
            "shutdown_reason": self.shutdown_reason
        }

    def reset_daily(self):
        """Reset counters for new day"""
        self.error_counts = {}
        self.retry_counts = {}
        self.is_shutdown = False
        self.shutdown_reason = None
```

---

## Integration into main_decision.py

### Updated main_decision.py

```python
# main_decision.py (Phase-6A Integration)

import time
from decision_engine.fetcher import fetch_futures, fetch_greeks, fetch_meta, fetch_options
from decision_engine.candle_1m import OneMinuteCandle
from decision_engine.base_score import calculate_base_score
from decision_engine.state_store import StateStore
from decision_engine.market_mode import MarketModeDetector
from decision_engine.order_flow import OrderFlowAnalyzer
from decision_engine.gex_atm import GEXAnalyzer
from decision_engine.gex_walls import GEXWallDetector
from decision_engine.strategy_engine.strategy_selector import StrategySelector
from decision_engine.strategy_engine.strike_selector import StrikeSelector
from decision_engine.strategy_engine.position_tracker import PositionTracker
from decision_engine.strategy_engine.exit_engine import ExitEngine
from decision_engine.strategy_engine.entry_trigger import should_open_position

# Phase-6A: Production Safety
from decision_engine.risk_manager import RiskManager
from decision_engine.trade_logger import TradeLogger
from decision_engine.error_handler import ErrorHandler

# Core components
candle = OneMinuteCandle()
state = StateStore()
mode_detector = MarketModeDetector(history_length=5)
of_analyzer = OrderFlowAnalyzer()
gex_analyzer = GEXAnalyzer(strike_range=10, neutral_threshold_pct=5)
wall_detector = GEXWallDetector(strike_range=10, wall_threshold=0.5)
strategy_selector = StrategySelector(stability_minutes=2, wall_distance_threshold=20)
strike_selector = StrikeSelector(strike_interval=50, wall_buffer=20)
position_tracker = PositionTracker()
exit_engine = ExitEngine(wall_distance_threshold=20)

# Phase-6A components
risk_manager = RiskManager()
trade_logger = TradeLogger(log_dir="data/trades")
error_handler = ErrorHandler(trade_logger=trade_logger, max_retries=3)

# ...

# ENTRY FLOW (Correct Order):
# 1. StrategySelector → strategy, regime
# 2. StrikeSelector → selected_strikes
# 3. EntryTrigger → market permission
# 4. RiskManager → capital permission (estimate-based)
# 5. PositionTracker.open_position()

if entry_allowed:
    # Calculate risk (ESTIMATE-BASED in Phase-6A)
    risk_info = risk_manager.calculate_max_risk(
        strategy_type=strategy_type,
        spread_width=50,
        lots=1
    )

    # Increment trade count on ENTRY
    risk_manager.increment_trade_count()

    position_tracker.open_position(
        regime=regime,
        gex_mode=gex_mode,
        strategy=strategy,
        direction=direction,
        minute=completed["minute"]
    )

    # Log entry
    trade_logger.log_entry(...)

# On EXIT:
if exit_result and exit_result["action"] == "FULL_EXIT":
    # Log exit (PnL = None in Phase-6A, will come from Phase-7)
    trade_logger.log_exit(
        minute=completed["minute"],
        strategy=entry_context["strategy"],
        exit_action=exit_result["action"],
        exit_reason=exit_result["reason"],
        entry_minute=entry_context["entry_minute"],
        ltp=ltp,
        pnl=None  # Phase-7 will provide actual PnL
    )

    # Update PnL (when available from Phase-7)
    # risk_manager.record_trade_result(pnl=actual_pnl, current_minute=completed["minute"])

    position_tracker.close_position()
```

---

## Directory Structure

```
decision_engine/
├── __init__.py
├── risk_manager.py      # NEW - Phase-6A
├── trade_logger.py      # NEW - Phase-6A
├── error_handler.py     # NEW - Phase-6A
├── fetcher.py
├── candle_1m.py
├── base_score.py
├── state_store.py
├── market_mode.py
├── order_flow.py
├── gex_atm.py
├── gex_walls.py
└── strategy_engine/
    ├── strategy_selector.py
    ├── strike_selector.py
    ├── position_tracker.py
    ├── exit_engine.py
    └── entry_trigger.py

config/
├── settings.py          # NIFTY_LOT_SIZE = 65
└── risk_config.py       # NEW - Phase-6A

data/
└── trades/
    └── YYYY-MM-DD_trades.json  # Daily trade logs
```

---

## Risk Calculation Examples

### Example 1: DEBIT SPREAD (CALL)

```
Trade Setup:
- Buy CALL 24500 @ Rs 150
- Sell CALL 24550 @ Rs 120
- Net Premium Paid = Rs 30

Risk Calculation:
- Max Loss = Premium x Lot Size
- Max Loss = 30 x 65 = Rs 1,950

Max Profit:
- Spread Width = 50 pts
- Max Profit = (50 - 30) x 65 = Rs 1,300
```

### Example 2: CREDIT SPREAD (PUT)

```
Trade Setup:
- Sell PUT 24300 @ Rs 40
- Buy PUT 24250 @ Rs 22
- Net Premium Received = Rs 18

Risk Calculation:
- Max Loss = (Spread Width - Premium) x Lot Size
- Max Loss = (50 - 18) x 65 = Rs 2,080

Max Profit:
- Max Profit = Premium x Lot Size
- Max Profit = 18 x 65 = Rs 1,170
```

### Example 3: NAKED PUT (NOT RECOMMENDED)

```
Trade Setup:
- Sell PUT 24300 @ Rs 45

Risk Calculation:
- Max Loss = UNLIMITED
- If NIFTY drops 200 pts: Loss = 200 x 65 = Rs 13,000
- If NIFTY drops 500 pts: Loss = 500 x 65 = Rs 32,500
- NO UPPER LIMIT!

Max Profit:
- Premium x Lot Size = 45 x 65 = Rs 2,925
```

---

## Key Configuration Values

| Parameter | Value | Purpose |
|-----------|-------|---------|
| NIFTY_LOT_SIZE | 65 | Units per lot |
| DAILY_MAX_LOSS | Rs 5,000 | Stop trading limit |
| DAILY_MAX_TRADES | 6 | Overtrading prevention |
| CREDIT_EXIT_TIME | 14:45 | Late day gamma risk |
| CONSECUTIVE_LOSS_LIMIT | 3 | Tilt prevention |
| COOLDOWN_AFTER_LOSS | 5 min | Emotional reset |

---

## Summary

Phase-6A adds three critical production safety components:

1. **RiskManager**: Strategy-aware risk calculation (estimate-based), daily limits, circuit breakers
2. **TradeLogger**: Complete audit trail in JSON format
3. **ErrorHandler**: Graceful error handling without crashes

All components use NIFTY lot size = 65 from `config/settings.py` for risk calculations.

---

## Phase Boundary Summary

### Phase-6A Covers:
- Strategy-aware risk blocking (estimate-based)
- Capital discipline via daily limits
- Trade count limits (ENTRIES only)
- Trade audit trail (JSON logging)
- Engine survivability (error handling)
- Time-based restrictions

### Phase-6A Does NOT Cover:
- Broker execution
- Fill prices
- Slippage calculation
- Real PnL calculation
- Mark-to-market
- Actual premium tracking

**These are intentionally deferred to Phase-7 (Execution Layer).**

---

## Change Log

| Change | Description |
|--------|-------------|
| CHANGE-1 | Added Trade Count Definition - counts ENTRIES only |
| CHANGE-2 | Added Risk Calculation Scope - ESTIMATION-BASED disclaimer |
| CHANGE-3 | Fixed Entry Flow Order - correct logical sequence |
| CHANGE-4 | Added Daily PnL Source - explicit limitation |
| CHANGE-5 | Added ErrorHandler Retry Scope - context-based retries |
| CHANGE-6 | Added TradeLogger Performance Note - JSON limitations |
| OPTIONAL | Added Phase Boundary Summary - clear scope definition |
