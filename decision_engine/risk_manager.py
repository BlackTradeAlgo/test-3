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

Trade Count Definition:
    - trade_count = number of ENTRIES taken, not exits
    - Partial exits or trailing exits do NOT increment trade_count
    - Purpose: prevent overtrading, not count executions
"""

from datetime import date
from config.settings import NIFTY_LOT_SIZE
from config.risk_config import (
    DAILY_MAX_LOSS,
    DAILY_MAX_PROFIT,
    DAILY_MAX_TRADES,
    STRATEGY_RISK_LIMITS,
    ALLOW_NAKED,
    TRADING_START_TIME,
    TRADING_END_TIME,
    CONSECUTIVE_LOSS_LIMIT,
    COOLDOWN_AFTER_LOSS_MINUTES,
    DEFAULT_DEBIT_PREMIUM,
    DEFAULT_CREDIT_PREMIUM,
    DEFAULT_SPREAD_WIDTH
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
    # STRATEGY TYPE DETECTION
    # ─────────────────────────────────────────

    @staticmethod
    def get_strategy_type(strategy):
        """
        Get strategy type from strategy name

        Args:
            strategy: Strategy name (e.g., "DEBIT_SPREAD_CALL")

        Returns:
            str: "DEBIT", "CREDIT", "NAKED", "IRON_CONDOR", or "NO_TRADE"
        """
        if strategy in ["DEBIT_SPREAD_CALL", "DEBIT_SPREAD_PUT"]:
            return "DEBIT"
        elif strategy in ["CREDIT_SPREAD_CALL", "CREDIT_SPREAD_PUT"]:
            return "CREDIT"
        elif strategy in ["NAKED_CALL", "NAKED_PUT"]:
            return "NAKED"
        elif strategy == "IRON_CONDOR":
            return "IRON_CONDOR"
        else:
            return "NO_TRADE"

    # ─────────────────────────────────────────
    # RISK CALCULATION (Strategy-Specific)
    # ─────────────────────────────────────────

    def calculate_max_risk(self, strategy_type, premium_paid=None,
                           premium_received=None, spread_width=None, lots=1):
        """
        Calculate maximum possible loss for a trade (ESTIMATE-BASED)

        Args:
            strategy_type: "DEBIT", "CREDIT", or "NAKED"
            premium_paid: Premium paid (for DEBIT) - uses DEFAULT if None
            premium_received: Premium received (for CREDIT) - uses DEFAULT if None
            spread_width: Spread width in points - uses DEFAULT if None
            lots: Number of lots (default 1)

        Returns:
            dict with max_risk, risk_per_lot, formula used, is_estimate

        NOTE: Uses default estimates when actual premium not provided.
              This is for capital discipline, not exact PnL.
        """
        lot_size = NIFTY_LOT_SIZE  # 65

        # Use defaults if not provided
        if spread_width is None:
            spread_width = DEFAULT_SPREAD_WIDTH

        if strategy_type == "DEBIT":
            # Max Loss = Premium Paid x Lot Size x Lots
            is_estimate = premium_paid is None
            if premium_paid is None:
                premium_paid = DEFAULT_DEBIT_PREMIUM
            risk_per_lot = premium_paid * lot_size
            max_risk = risk_per_lot * lots
            formula = f"Premium({premium_paid}) x LotSize({lot_size}) x Lots({lots})"

        elif strategy_type == "CREDIT":
            # Max Loss = (Spread Width - Premium Received) x Lot Size x Lots
            is_estimate = premium_received is None
            if premium_received is None:
                premium_received = DEFAULT_CREDIT_PREMIUM
            risk_per_lot = (spread_width - premium_received) * lot_size
            max_risk = risk_per_lot * lots
            formula = f"(Spread({spread_width}) - Premium({premium_received})) x LotSize({lot_size}) x Lots({lots})"

        elif strategy_type == "NAKED":
            # Unlimited risk - use maximum allowed estimate
            is_estimate = True
            risk_per_lot = spread_width * 10 * lot_size  # 10x spread as estimate
            max_risk = risk_per_lot * lots
            formula = f"UNLIMITED (estimate: {spread_width}x10 x {lot_size} x {lots})"

        else:
            max_risk = 0
            risk_per_lot = 0
            formula = "UNKNOWN_STRATEGY"
            is_estimate = True

        return {
            "max_risk": max_risk,
            "risk_per_lot": risk_per_lot,
            "formula": formula,
            "strategy_type": strategy_type,
            "lots": lots,
            "is_estimate": is_estimate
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

        # Skip check for NO_TRADE and IRON_CONDOR
        if strategy_type in ["NO_TRADE", "IRON_CONDOR"]:
            return False, f"{strategy_type} - no entry"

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
        except Exception:
            return time_str

    def reset(self):
        """Manual reset (for testing or new day)"""
        self.today = date.today()
        self.daily_pnl = 0.0
        self.trade_count = 0
        self.consecutive_losses = 0
        self.last_loss_time = None
        self.is_locked = False
        self.lock_reason = None
