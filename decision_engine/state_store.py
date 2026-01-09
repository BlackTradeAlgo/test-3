# decision_engine/state_store.py


class StateStore:
    """
    Central state storage for Decision Engine
    Stores previous-minute values for regime & transition detection

    Used for:
        - IV change calculation
        - Regime transitions (TREND → RANGE, etc.)
        - Order flow flip detection
        - Phase-5 signal generation
    """

    def __init__(self):
        # Volatility
        self.prev_atm_iv = None

        # Scoring
        self.last_base_score = None

        # Regimes
        self.prev_market_mode = None
        self.prev_gex_mode = None

        # Order flow
        self.prev_of_bias = None
        self.prev_of_state = None

    # ─────────────────────────────────────────
    # Update methods (call at end of each minute)
    # ─────────────────────────────────────────

    def update_iv(self, atm_iv):
        """Update previous ATM IV"""
        self.prev_atm_iv = atm_iv

    def update_score(self, score):
        """Update last base score"""
        self.last_base_score = score

    def update_market_mode(self, mode):
        """Update previous market mode (TREND/RANGE/COMPRESSION)"""
        self.prev_market_mode = mode

    def update_gex_mode(self, gex_mode):
        """Update previous GEX mode (LONG_GAMMA/SHORT_GAMMA/NEUTRAL)"""
        self.prev_gex_mode = gex_mode

    def update_order_flow(self, bias, state):
        """Update previous order flow (bias + state)"""
        self.prev_of_bias = bias
        self.prev_of_state = state

    # ─────────────────────────────────────────
    # Getter methods
    # ─────────────────────────────────────────

    def get_prev_iv(self):
        """Get previous minute ATM IV"""
        return self.prev_atm_iv

    def get_last_score(self):
        """Get last calculated base score"""
        return self.last_base_score

    def get_prev_market_mode(self):
        """Get previous market mode"""
        return self.prev_market_mode

    def get_prev_gex_mode(self):
        """Get previous GEX mode"""
        return self.prev_gex_mode

    def get_prev_order_flow(self):
        """Get previous order flow (bias, state)"""
        return self.prev_of_bias, self.prev_of_state

    # ─────────────────────────────────────────
    # Transition detection helpers (for Phase-5)
    # ─────────────────────────────────────────

    def market_mode_changed(self, current_mode):
        """Check if market mode changed from previous minute"""
        if self.prev_market_mode is None:
            return False
        return self.prev_market_mode != current_mode

    def gex_mode_changed(self, current_gex_mode):
        """Check if GEX mode changed from previous minute"""
        if self.prev_gex_mode is None:
            return False
        return self.prev_gex_mode != current_gex_mode

    def of_bias_flipped(self, current_bias):
        """Check if order flow bias flipped (BULLISH ↔ BEARISH)"""
        if self.prev_of_bias is None:
            return False
        # Only count actual flips (BULLISH → BEARISH or vice versa)
        flip_pairs = [
            ("BULLISH", "BEARISH"),
            ("BEARISH", "BULLISH")
        ]
        return (self.prev_of_bias, current_bias) in flip_pairs
