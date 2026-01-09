# decision_engine/market_mode.py

class MarketModeDetector:
    """
    Detects market mode: TREND, RANGE, or COMPRESSION
    Based on candle patterns, BaseScore, and IV behaviour
    """

    def __init__(self, history_length=5):
        self.history_length = history_length
        self.candle_history = []  # List of candle dicts
        self.score_history = []   # List of BaseScore values
        self.iv_history = []      # List of ATM IV values

    def add_data(self, candle, base_score, atm_iv):
        """
        Add new minute data to history

        Args:
            candle: dict with open, high, low, close, oi_open, oi_close
            base_score: BaseScore value (-100 to +100)
            atm_iv: ATM IV value
        """
        self.candle_history.append(candle)
        self.score_history.append(base_score)
        self.iv_history.append(atm_iv)

        # Keep only last N entries
        if len(self.candle_history) > self.history_length:
            self.candle_history.pop(0)
        if len(self.score_history) > self.history_length:
            self.score_history.pop(0)
        if len(self.iv_history) > self.history_length:
            self.iv_history.pop(0)

    def detect_mode(self, atm_strike=None):
        """
        Detect current market mode

        Args:
            atm_strike: ATM strike price (for RANGE detection)

        Returns:
            tuple: (mode, direction)
            mode: "TREND", "RANGE", or "COMPRESSION"
            direction: "Bullish", "Bearish", or "Neutral"
        """
        if len(self.candle_history) < 3:
            return "UNKNOWN", "Neutral"

        # Check in priority order: COMPRESSION → TREND → RANGE
        if self._is_compression():
            mode = "COMPRESSION"
        elif self._is_trend():
            mode = "TREND"
        elif self._is_range(atm_strike):
            mode = "RANGE"
        else:
            mode = "RANGE"  # Default

        direction = self._get_direction()

        return mode, direction

    def _is_trend(self):
        """
        TREND conditions:
        - Last 3 candles same direction
        - |BaseScore| >= 40
        - Candle range expanding
        """
        if len(self.candle_history) < 3 or len(self.score_history) < 1:
            return False

        # Check last 3 candles same direction
        last_3 = self.candle_history[-3:]
        directions = [self._candle_direction(c) for c in last_3]

        all_bullish = all(d == 1 for d in directions)
        all_bearish = all(d == -1 for d in directions)
        same_direction = all_bullish or all_bearish

        if not same_direction:
            return False

        # Check |BaseScore| >= 40
        latest_score = self.score_history[-1]
        if abs(latest_score) < 40:
            return False

        # Check range expanding (current > previous * 1.1) - FIX: Require meaningful expansion
        if len(self.candle_history) >= 2:
            current_range = last_3[-1]["high"] - last_3[-1]["low"]
            previous_range = last_3[-2]["high"] - last_3[-2]["low"]
            # Require 10% expansion to avoid false signals from spikes
            if current_range <= previous_range * 1.1:
                return False

        return True

    def _is_compression(self):
        """
        COMPRESSION conditions:
        - Candle range shrinking (3 consecutive)
        - IV falling (ΔIV < -0.2%)
        - BaseScore near 0 (±15)
        """
        if len(self.candle_history) < 3 or len(self.iv_history) < 2:
            return False

        # Check BaseScore near 0 (±15)
        latest_score = self.score_history[-1]
        if abs(latest_score) > 15:
            return False

        # Check IV falling (ΔIV < -0.3%) - FIX: Use percentage, not points
        prev_iv = self.iv_history[-2]
        curr_iv = self.iv_history[-1]

        if prev_iv > 0:
            iv_pct_change = ((curr_iv - prev_iv) / prev_iv) * 100
        else:
            iv_pct_change = 0

        if iv_pct_change >= -0.3:
            return False

        # Check range shrinking (3 consecutive)
        last_3 = self.candle_history[-3:]
        ranges = [c["high"] - c["low"] for c in last_3]

        range_shrinking = ranges[0] > ranges[1] > ranges[2]
        if not range_shrinking:
            return False

        return True

    def _is_range(self, atm_strike=None):
        """
        RANGE conditions:
        - Direction flip in last 3 candles
        - Price staying within ATM ±20 points
        - IV flat or falling
        """
        if len(self.candle_history) < 3:
            return False

        # Check direction flip in last 3 candles
        last_3 = self.candle_history[-3:]
        directions = [self._candle_direction(c) for c in last_3]

        # Flip means not all same (e.g., 1, -1, 1 or -1, 1, -1)
        has_flip = not (all(d == directions[0] for d in directions))

        if not has_flip:
            return False

        # Check price within ATM ±20 (if atm_strike provided)
        if atm_strike is not None:
            latest_close = last_3[-1]["close"]
            if abs(latest_close - atm_strike) > 20:
                return False

        # Check IV flat (|ΔIV| < 0.3%) or falling - FIX: Use percentage
        if len(self.iv_history) >= 2:
            prev_iv = self.iv_history[-2]
            curr_iv = self.iv_history[-1]

            if prev_iv > 0:
                iv_pct_change = ((curr_iv - prev_iv) / prev_iv) * 100
            else:
                iv_pct_change = 0

            # IV should be flat or falling (not rising significantly)
            iv_flat_or_falling = iv_pct_change < 0.3
            if not iv_flat_or_falling:
                return False

        return True

    def _candle_direction(self, candle):
        """
        Get candle direction

        Returns:
            1 = Bullish (close > open)
            -1 = Bearish (close < open)
            0 = Neutral (close == open)
        """
        if candle["close"] > candle["open"]:
            return 1
        elif candle["close"] < candle["open"]:
            return -1
        else:
            return 0

    def _get_direction(self):
        """
        Get market direction

        Primary: BaseScore sign (if |score| > 15)
        Fallback: Latest candle direction
        """
        if len(self.score_history) < 1:
            return "Neutral"

        latest_score = self.score_history[-1]

        # Primary: BaseScore sign (if |score| > 15)
        if latest_score > 15:
            return "Bullish"
        elif latest_score < -15:
            return "Bearish"

        # Fallback: Latest candle direction
        if len(self.candle_history) >= 1:
            direction = self._candle_direction(self.candle_history[-1])
            if direction == 1:
                return "Bullish"
            elif direction == -1:
                return "Bearish"

        return "Neutral"
