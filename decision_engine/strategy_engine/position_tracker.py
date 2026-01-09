# strategy_engine/position_tracker.py
# Phase-5: Track Entry Context for Exit Engine

"""
POSITION TRACKER - Trade Memory (NOT Market Memory)

Stores:
    - is_open: Position currently open?
    - entry_regime: Regime when trade was taken
    - entry_gex_mode: GEX mode when trade was taken
    - strategy: DEBIT_SPREAD_CALL, CREDIT_SPREAD_PUT, etc.
    - direction: Bullish / Bearish
    - entry_minute: When position was opened

Purpose:
    Exit Engine needs to know ENTRY CONDITIONS
    to decide if exit is warranted.

Note:
    This is SIGNAL-BASED tracking only.
    No qty, PnL, or broker integration.
"""


class PositionTracker:
    """
    Tracks entry context for Exit Engine

    Separate from StateStore because:
        - StateStore = market memory (minute-to-minute)
        - PositionTracker = trade memory (entry to exit)
    """

    def __init__(self):
        self.is_open = False
        self.entry_regime = None
        self.entry_gex_mode = None
        self.strategy = None
        self.strategy_type = None  # DEBIT / CREDIT / NAKED
        self.direction = None
        self.entry_minute = None

    # ─────────────────────────────────────────
    # POSITION MANAGEMENT
    # ─────────────────────────────────────────

    def open_position(self, regime, gex_mode, strategy, direction, minute):
        """
        Open a new position (store entry context)

        Args:
            regime: Current regime (MOMENTUM_TREND, DIRECTIONAL_RANGE, etc.)
            gex_mode: Current GEX mode (SHORT_GAMMA, LONG_GAMMA, NEUTRAL)
            strategy: Strategy name (DEBIT_SPREAD_CALL, CREDIT_SPREAD_PUT, etc.)
            direction: Trade direction (Bullish, Bearish)
            minute: Entry minute (e.g., "09:20")
        """
        self.is_open = True
        self.entry_regime = regime
        self.entry_gex_mode = gex_mode
        self.strategy = strategy
        self.strategy_type = self._get_strategy_type(strategy)
        self.direction = direction
        self.entry_minute = minute

    def close_position(self):
        """Close position (reset all entry context)"""
        self.is_open = False
        self.entry_regime = None
        self.entry_gex_mode = None
        self.strategy = None
        self.strategy_type = None
        self.direction = None
        self.entry_minute = None

    # ─────────────────────────────────────────
    # GETTERS
    # ─────────────────────────────────────────

    def get_entry_context(self):
        """
        Get entry context for Exit Engine

        Returns:
            dict with all entry data, or None if no position
        """
        if not self.is_open:
            return None

        return {
            "entry_regime": self.entry_regime,
            "entry_gex_mode": self.entry_gex_mode,
            "strategy": self.strategy,
            "strategy_type": self.strategy_type,
            "direction": self.direction,
            "entry_minute": self.entry_minute
        }

    def has_position(self):
        """Check if position is currently open"""
        return self.is_open

    # ─────────────────────────────────────────
    # HELPERS
    # ─────────────────────────────────────────

    def _get_strategy_type(self, strategy):
        """
        Get strategy type from strategy name

        DEBIT: DEBIT_SPREAD_CALL, DEBIT_SPREAD_PUT
        CREDIT: CREDIT_SPREAD_CALL, CREDIT_SPREAD_PUT
        NAKED: NAKED_CALL, NAKED_PUT
        """
        if strategy in ["DEBIT_SPREAD_CALL", "DEBIT_SPREAD_PUT"]:
            return "DEBIT"
        elif strategy in ["CREDIT_SPREAD_CALL", "CREDIT_SPREAD_PUT"]:
            return "CREDIT"
        elif strategy in ["NAKED_CALL", "NAKED_PUT"]:
            return "NAKED"
        else:
            return "UNKNOWN"
