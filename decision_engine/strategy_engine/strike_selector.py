# strategy_engine/strike_selector.py
# Phase-5: Strike Selection for Debit Spreads

"""
STRIKE SELECTION RULES:

BUY LEG:
    DIRECTIONAL_RANGE → ATM
    MOMENTUM_TREND    → ATM - 50 (ITM for CALL)
    MOMENTUM_TREND    → ATM + 50 (ITM for PUT)

SELL LEG (Distance from BUY):
    LOW confidence    → +50 pts
    MEDIUM confidence → +100 pts
    HIGH confidence   → +150 pts

WALL FILTER:
    STRONG resistance nearby (≤20 pts) → Shift CALL BUY to ITM
    STRONG support nearby (≤20 pts)    → Shift PUT BUY to ITM

HARD RULES:
    ❌ Never BUY inside STRONG wall
    ❌ Debit = always 2 legs (never naked)
    ❌ StrikeSelector doesn't change regime/strategy
"""


class StrikeSelector:
    """
    Strike Selector for Debit Spreads

    Responsibility:
        - Select optimal BUY and SELL strikes
        - Respect GEX walls
        - Optimize risk/reward based on confidence
    """

    def __init__(self, strike_interval=50, wall_buffer=20):
        """
        Args:
            strike_interval: NIFTY strike gap (50)
            wall_buffer: Distance within which wall affects strike (20 pts)
        """
        self.strike_interval = strike_interval
        self.wall_buffer = wall_buffer

    # ─────────────────────────────────────────
    # PUBLIC ENTRY
    # ─────────────────────────────────────────

    def select_strikes(self, strategy, confidence, regime, ltp,
                       nearest_support, nearest_resistance, wall_strength):
        """
        Main strike selection entry

        Args:
            strategy: "DEBIT_SPREAD_CALL" or "DEBIT_SPREAD_PUT"
            confidence: "LOW" / "MEDIUM" / "HIGH"
            regime: "DIRECTIONAL_RANGE" / "MOMENTUM_TREND"
            ltp: Current futures price
            nearest_support: Nearest support wall strike
            nearest_resistance: Nearest resistance wall strike
            wall_strength: "STRONG" / "WEAK" / "NORMAL"

        Returns:
            dict with type, buy, sell strikes
            None if strategy not supported
        """

        if strategy == "DEBIT_SPREAD_CALL":
            return self._debit_call(
                confidence, regime, ltp,
                nearest_resistance, wall_strength
            )

        if strategy == "DEBIT_SPREAD_PUT":
            return self._debit_put(
                confidence, regime, ltp,
                nearest_support, wall_strength
            )

        if strategy == "CREDIT_SPREAD_PUT":
            return self._credit_put(
                confidence, ltp,
                nearest_support, wall_strength
            )

        if strategy == "CREDIT_SPREAD_CALL":
            return self._credit_call(
                confidence, ltp,
                nearest_resistance, wall_strength
            )

        # Strategy not supported by StrikeSelector
        return None

    # ─────────────────────────────────────────
    # DEBIT CALL SPREAD
    # ─────────────────────────────────────────

    def _debit_call(self, confidence, regime, ltp,
                    nearest_resistance, wall_strength):
        """
        Select strikes for CALL Debit Spread (Bullish)

        BUY: ATM or ITM (based on regime/wall)
        SELL: BUY + distance (based on confidence)
        """
        atm = self._round_to_strike(ltp)

        # Default BUY strike = ATM
        buy_strike = atm

        # MOMENTUM_TREND → allow ITM (more delta)
        if regime == "MOMENTUM_TREND":
            buy_strike = atm - self.strike_interval  # 1 ITM

        # Wall safety check
        # If STRONG resistance nearby → shift BUY to ITM
        if nearest_resistance and wall_strength == "STRONG":
            distance_to_wall = nearest_resistance - ltp
            if distance_to_wall <= self.wall_buffer:
                buy_strike = atm - self.strike_interval  # Shift ITM

        # SELL strike based on confidence
        sell_strike = buy_strike + self._get_sell_distance(confidence)

        return {
            "type": "CALL_DEBIT",
            "buy": buy_strike,
            "sell": sell_strike
        }

    # ─────────────────────────────────────────
    # DEBIT PUT SPREAD
    # ─────────────────────────────────────────

    def _debit_put(self, confidence, regime, ltp,
                   nearest_support, wall_strength):
        """
        Select strikes for PUT Debit Spread (Bearish)

        BUY: ATM or ITM (based on regime/wall)
        SELL: BUY - distance (based on confidence)
        """
        atm = self._round_to_strike(ltp)

        # Default BUY strike = ATM
        buy_strike = atm

        # MOMENTUM_TREND → allow ITM (more delta)
        if regime == "MOMENTUM_TREND":
            buy_strike = atm + self.strike_interval  # 1 ITM for PUT

        # Wall safety check
        # If STRONG support nearby → shift BUY to ITM
        if nearest_support and wall_strength == "STRONG":
            distance_to_wall = ltp - nearest_support
            if distance_to_wall <= self.wall_buffer:
                buy_strike = atm + self.strike_interval  # Shift ITM

        # SELL strike based on confidence (lower strike for PUT)
        sell_strike = buy_strike - self._get_sell_distance(confidence)

        return {
            "type": "PUT_DEBIT",
            "buy": buy_strike,
            "sell": sell_strike
        }

    # ─────────────────────────────────────────
    # HELPERS
    # ─────────────────────────────────────────

    def _round_to_strike(self, ltp):
        """
        Round LTP to nearest strike

        Example: LTP 24437 → ATM 24450
        Example: LTP 24423 → ATM 24400
        """
        return round(ltp / self.strike_interval) * self.strike_interval

    def _get_sell_distance(self, confidence):
        """
        Get distance between BUY and SELL based on confidence

        LOW    → 50 pts  (tight spread, lower risk/reward)
        MEDIUM → 100 pts (balanced)
        HIGH   → 150 pts (wide spread, higher risk/reward)
        """
        if confidence == "HIGH":
            return 150
        elif confidence == "MEDIUM":
            return 100
        else:
            return 50

    # ─────────────────────────────────────────
    # CREDIT PUT SPREAD (Bullish)
    # ─────────────────────────────────────────

    def _credit_put(self, confidence, ltp, nearest_support, wall_strength):
        """
        Select strikes for PUT Credit Spread (Bullish)

        SELL PUT: OTM (below ATM) - collect premium
        BUY PUT:  Further OTM (SELL - 50) - hedge

        Confidence:
            LOW    → SELL 100 pts OTM
            MEDIUM → SELL 150 pts OTM
        """
        atm = self._round_to_strike(ltp)

        # SELL PUT distance based on confidence
        sell_distance = 100 if confidence == "LOW" else 150
        sell_strike = atm - sell_distance

        # Wall safety check
        # If STRONG support nearby, shift SELL further OTM
        if nearest_support and wall_strength == "STRONG":
            if abs(sell_strike - nearest_support) <= self.wall_buffer:
                sell_strike -= self.strike_interval  # Further OTM

        # BUY PUT = SELL - 50 (hedge)
        buy_strike = sell_strike - self.strike_interval

        return {
            "type": "PUT_CREDIT",
            "sell": sell_strike,
            "buy": buy_strike
        }

    # ─────────────────────────────────────────
    # CREDIT CALL SPREAD (Bearish)
    # ─────────────────────────────────────────

    def _credit_call(self, confidence, ltp, nearest_resistance, wall_strength):
        """
        Select strikes for CALL Credit Spread (Bearish)

        SELL CALL: OTM (above ATM) - collect premium
        BUY CALL:  Further OTM (SELL + 50) - hedge

        Confidence:
            LOW    → SELL 100 pts OTM
            MEDIUM → SELL 150 pts OTM
        """
        atm = self._round_to_strike(ltp)

        # SELL CALL distance based on confidence
        sell_distance = 100 if confidence == "LOW" else 150
        sell_strike = atm + sell_distance

        # Wall safety check
        # If STRONG resistance nearby, shift SELL further OTM
        if nearest_resistance and wall_strength == "STRONG":
            if abs(nearest_resistance - sell_strike) <= self.wall_buffer:
                sell_strike += self.strike_interval  # Further OTM

        # BUY CALL = SELL + 50 (hedge)
        buy_strike = sell_strike + self.strike_interval

        return {
            "type": "CALL_CREDIT",
            "sell": sell_strike,
            "buy": buy_strike
        }
