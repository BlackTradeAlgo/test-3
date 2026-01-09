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

Log Types:
    ENTRY        - Position opened
    EXIT         - Position closed
    SKIP         - Trade skipped (with reason)
    ERROR        - Error occurred
    DAILY_SUMMARY - End of day summary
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

    def __init__(self, log_dir=None):
        """
        Initialize TradeLogger

        Args:
            log_dir: Directory for trade logs (default: data/trades)
        """
        if log_dir is None:
            # Get base path from config or use default
            try:
                from config.settings import DATA_BASE_PATH
                log_dir = os.path.join(DATA_BASE_PATH, "trades")
            except ImportError:
                log_dir = "data/trades"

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
                    content = f.read().strip()
                    if content:
                        logs = json.loads(content)
            except (json.JSONDecodeError, IOError):
                logs = []

        # Append new record
        logs.append(record)

        # Write back
        try:
            with open(log_file, 'w') as f:
                json.dump(logs, f, indent=2)
        except IOError as e:
            print(f"[LOG ERROR] Failed to write log: {e}")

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
        print(f"  [LOG] ENTRY: {strategy} @ {minute}")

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
        print(f"  [LOG] EXIT: {exit_action} - {exit_reason}")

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
        pnl = risk_status.get("daily_pnl", 0)
        trades = risk_status.get("trade_count", 0)
        print(f"[LOG] Daily Summary: PnL Rs {pnl:.0f}, Trades: {trades}")

    # ─────────────────────────────────────────
    # ERROR LOGGING
    # ─────────────────────────────────────────

    def log_error(self, minute, error_type, error_message, context=None):
        """
        Log errors for debugging

        Args:
            minute: Time of error
            error_type: Type of error (NETWORK, DATA, LOGIC, CRITICAL)
            error_message: Error message
            context: Additional context
        """
        record = {
            "type": "ERROR",
            "timestamp": datetime.now().isoformat(),
            "minute": minute,
            "error_type": error_type,
            "error_message": str(error_message)[:200],  # Limit message length
            "context": context
        }
        self._append_log(record)

    # ─────────────────────────────────────────
    # UTILITY
    # ─────────────────────────────────────────

    def get_today_logs(self):
        """Get all logs for today"""
        log_file = self._get_log_file()
        if os.path.exists(log_file):
            try:
                with open(log_file, 'r') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                return []
        return []

    def get_today_trades(self):
        """Get only ENTRY and EXIT logs for today"""
        logs = self.get_today_logs()
        return [log for log in logs if log.get("type") in ["ENTRY", "EXIT"]]
