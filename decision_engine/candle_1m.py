# decision_engine/candle_1m.py

class OneMinuteCandle:
    """1-minute candle builder for futures price + OI with validity check"""

    def __init__(self):
        self.current_minute = None

        # OHLC
        self.open = None
        self.high = None
        self.low = None
        self.close = None

        # OI
        self.oi_open = None
        self.oi_close = None

        # Tick counter (for validity check)
        self.tick_count = 0

    def update(self, ltp, oi, timestamp):
        """
        Update candle with new tick data

        Args:
            ltp: Last traded price
            oi: Open interest
            timestamp: Format "HH:MM:SS.xxx"

        Returns:
            Completed candle dict if minute changed AND valid, else None
        """
        minute = timestamp[:5]  # "HH:MM"

        # New minute started
        if self.current_minute != minute:
            finished = self._get_completed_candle()
            self._start_new(minute, ltp, oi)
            return finished

        # Same minute - update OHLC
        self.high = max(self.high, ltp)
        self.low = min(self.low, ltp)
        self.close = ltp
        self.oi_close = oi
        self.tick_count += 1

        return None

    def _start_new(self, minute, ltp, oi):
        """Start a new candle"""
        self.current_minute = minute
        self.open = ltp
        self.high = ltp
        self.low = ltp
        self.close = ltp
        self.oi_open = oi
        self.oi_close = oi
        self.tick_count = 1

    def _get_completed_candle(self):
        """
        Return completed candle ONLY if valid

        Valid candle:
            - tick_count >= 3 OR
            - |close - open| >= 5 OR
            - |oi_close - oi_open| > 0
        """
        if self.open is None:
            return None

        price_range = abs(self.close - self.open)
        oi_change = abs(self.oi_close - self.oi_open)

        # Validity check
        is_valid = (
            self.tick_count >= 3 or
            price_range >= 5 or
            oi_change > 0
        )

        if not is_valid:
            return None  # Skip invalid candle

        return {
            "minute": self.current_minute,
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "oi_open": self.oi_open,
            "oi_close": self.oi_close,
            "tick_count": self.tick_count,
            "range": price_range
        }
