# decision_engine/order_flow.py

class OrderFlowAnalyzer:
    """
    Order Flow v1 - Entry/Exit timing using futures tick data

    Output:
        OF_BIAS  : BULLISH / BEARISH / NEUTRAL
        OF_STATE : INITIATIVE / ABSORPTION / NONE
    """

    def __init__(self, ltq_window=20, initiative_threshold=3, absorption_trades=5, absorption_price_threshold=2):
        # Config
        self.ltq_window = ltq_window                      # Rolling avg window for LTQ
        self.initiative_threshold = initiative_threshold  # Min difference for bias
        self.absorption_trades = absorption_trades        # Min trades for absorption
        self.absorption_price_threshold = absorption_price_threshold  # Max price move for absorption

        # Per-minute state
        self.current_minute = None
        self.ltq_history = []           # Last N LTQ values for avg
        self.minute_open_price = None   # First price of minute
        self.minute_close_price = None  # Latest price

        # FIX 1: Tick-based momentum tracking
        self.prev_ltp = None            # Previous tick price for tick-to-tick comparison

        # Counters (reset each minute)
        self.buy_initiative_count = 0
        self.sell_initiative_count = 0
        self.trades_at_ask = 0
        self.trades_at_bid = 0
        self.trades_at_mid = 0          # FIX 3: Track MID trades

    def update(self, ltp, ltq, best_bids, best_asks, timestamp):
        """
        Update with new tick data (call on every tick)

        Args:
            ltp: Last traded price
            ltq: Last traded quantity
            best_bids: List of best bid prices [best, 2nd, 3rd, ...]
            best_asks: List of best ask prices [best, 2nd, 3rd, ...]
            timestamp: Format "HH:MM:SS.xxx"

        Returns:
            dict if minute completed, None otherwise
        """
        minute = timestamp[:5]  # "HH:MM"

        # Check if new minute started
        if self.current_minute != minute:
            # Get summary of completed minute
            result = self._get_minute_summary()
            # Reset for new minute
            self._reset_minute(minute, ltp)
            return result

        # Update minute close price
        self.minute_close_price = ltp

        # FIX 1: Tick-based momentum (instead of minute_open comparison)
        price_up = False
        price_down = False

        if self.prev_ltp is not None:
            price_up = ltp > self.prev_ltp
            price_down = ltp < self.prev_ltp

        self.prev_ltp = ltp

        # Add LTQ to history (rolling window)
        self.ltq_history.append(ltq)
        if len(self.ltq_history) > self.ltq_window:
            self.ltq_history.pop(0)

        # Detect trade location (ASK / BID / MID)
        trade_side = self._detect_trade_side(ltp, best_bids, best_asks)

        # Calculate avg LTQ
        avg_ltq = sum(self.ltq_history) / len(self.ltq_history) if self.ltq_history else 0

        # Check for initiative (FIX 1: tick-to-tick price movement)
        if trade_side == "ASK":
            self.trades_at_ask += 1
            # Buy initiative: trade at ASK + LTQ > avg + price ticking UP
            if ltq > avg_ltq and price_up:
                self.buy_initiative_count += 1

        elif trade_side == "BID":
            self.trades_at_bid += 1
            # Sell initiative: trade at BID + LTQ > avg + price ticking DOWN
            if ltq > avg_ltq and price_down:
                self.sell_initiative_count += 1

        else:
            # FIX 3: Track MID trades
            self.trades_at_mid += 1

        return None

    def _detect_trade_side(self, ltp, best_bids, best_asks):
        """
        Detect if trade happened at ASK, BID, or MID

        Returns: "ASK", "BID", or "MID"
        """
        if not best_asks or not best_bids:
            return "MID"

        best_ask = best_asks[0] if best_asks else 0
        best_bid = best_bids[0] if best_bids else 0

        if best_ask > 0 and ltp >= best_ask:
            return "ASK"
        elif best_bid > 0 and ltp <= best_bid:
            return "BID"
        else:
            return "MID"

    def _reset_minute(self, minute, ltp):
        """Reset all counters for new minute"""
        self.current_minute = minute
        self.minute_open_price = ltp
        self.minute_close_price = ltp
        self.ltq_history = []
        self.buy_initiative_count = 0
        self.sell_initiative_count = 0
        self.trades_at_ask = 0
        self.trades_at_bid = 0
        self.trades_at_mid = 0  # FIX 3: Reset MID counter
        # Note: prev_ltp is NOT reset - we keep tick momentum across minutes

    def _get_minute_summary(self):
        """
        Get Order Flow summary for completed minute

        Returns:
            dict with of_bias and of_state, or None if no data
        """
        if self.current_minute is None:
            return None

        # Calculate price change for absorption detection
        price_change = abs(self.minute_close_price - self.minute_open_price) if self.minute_open_price else 0

        # Determine OF_BIAS
        of_bias = self._calculate_bias()

        # Determine OF_STATE
        of_state = self._calculate_state(price_change)

        return {
            "minute": self.current_minute,
            "of_bias": of_bias,
            "of_state": of_state,
            "buy_initiative": self.buy_initiative_count,
            "sell_initiative": self.sell_initiative_count,
            "trades_at_ask": self.trades_at_ask,
            "trades_at_bid": self.trades_at_bid,
            "trades_at_mid": self.trades_at_mid  # FIX 3: Include MID trades
        }

    def _calculate_bias(self):
        """
        Calculate OF_BIAS based on initiative counts

        Returns: "BULLISH", "BEARISH", or "NEUTRAL"
        """
        diff = self.buy_initiative_count - self.sell_initiative_count

        if diff > self.initiative_threshold:
            return "BULLISH"
        elif diff < -self.initiative_threshold:
            return "BEARISH"
        else:
            return "NEUTRAL"

    def _calculate_state(self, price_change):
        """
        Calculate OF_STATE (INITIATIVE / ABSORPTION / NONE)

        FIX 2: Absorption = effort without result
            - Many trades but initiative didn't convert
            - Price barely moved despite volume

        FIX 3: Include MID trades in total count

        Returns: "INITIATIVE", "ABSORPTION", or "NONE"
        """
        # FIX 3: Total trades including MID
        total_trades = self.trades_at_ask + self.trades_at_bid + self.trades_at_mid

        # FIX 2: Initiative didn't convert (balanced buy/sell despite trades)
        initiative_balanced = abs(self.buy_initiative_count - self.sell_initiative_count) <= 1

        # Check for absorption at ASK (buyers absorbed, price not rising)
        ask_absorption = (
            self.trades_at_ask >= self.absorption_trades and
            price_change <= self.absorption_price_threshold and
            initiative_balanced  # FIX 2: Effort without result
        )

        # Check for absorption at BID (sellers absorbed, price not falling)
        bid_absorption = (
            self.trades_at_bid >= self.absorption_trades and
            price_change <= self.absorption_price_threshold and
            initiative_balanced  # FIX 2: Effort without result
        )

        # FIX 3: Heavy activity but no price movement (includes MID trades)
        heavy_absorption = (
            total_trades >= self.absorption_trades * 2 and
            price_change <= self.absorption_price_threshold and
            initiative_balanced
        )

        if ask_absorption or bid_absorption or heavy_absorption:
            return "ABSORPTION"

        # Check for initiative
        if self.buy_initiative_count > self.initiative_threshold:
            return "INITIATIVE"
        elif self.sell_initiative_count > self.initiative_threshold:
            return "INITIATIVE"

        return "NONE"
