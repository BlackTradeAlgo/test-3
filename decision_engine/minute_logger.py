# decision_engine/minute_logger.py
# Minute-by-Minute Data Logger for Backtesting

"""
MINUTE LOGGER - Save All Market Data Every Minute

Folder Structure:
    data/market_data/YYYY-MM-DD/
    ├── spot.csv
    ├── futures.csv
    ├── options/
    │   ├── CE_26000.csv
    │   ├── CE_26050.csv
    │   ├── PE_26000.csv
    │   └── ...
    ├── decision.csv
    ├── signals.csv
    ├── trades.csv
    └── summary.json

Usage:
    logger = MinuteLogger()
    logger.save_minute_data(minute, spot, futures, options, greeks, decision, ...)
"""

import os
import csv
import json
from datetime import datetime, date


class MinuteLogger:
    """
    Minute-by-Minute Data Logger

    Saves all market data to CSV files for backtesting.
    Each day gets its own folder.
    """

    def __init__(self, base_path=None):
        """
        Initialize MinuteLogger

        Args:
            base_path: Base directory for market data (default from config)
        """
        if base_path is None:
            try:
                from config.settings import DATA_BASE_PATH
                base_path = os.path.join(DATA_BASE_PATH, "market_data")
            except ImportError:
                base_path = "data/market_data"

        self.base_path = base_path
        self.today = None
        self.day_folder = None
        self.options_folder = None

        # Track which files have headers written
        self._headers_written = {
            "spot": False,
            "futures": False,
            "decision": False,
            "signals": False,
            "trades": False
        }
        self._option_headers_written = set()  # Track per strike

        # Initialize day folder
        self._ensure_day_folder()

    # ─────────────────────────────────────────
    # FOLDER MANAGEMENT
    # ─────────────────────────────────────────

    def _ensure_day_folder(self):
        """Create today's folder structure if needed"""
        today = date.today()

        if self.today != today:
            self.today = today
            self.day_folder = os.path.join(
                self.base_path,
                today.strftime("%Y-%m-%d")
            )
            self.options_folder = os.path.join(self.day_folder, "options")

            # Create folders
            os.makedirs(self.day_folder, exist_ok=True)
            os.makedirs(self.options_folder, exist_ok=True)

            # Reset header tracking for new day
            self._headers_written = {k: False for k in self._headers_written}
            self._option_headers_written = set()

    def _get_file_path(self, filename):
        """Get full path for a file in today's folder"""
        self._ensure_day_folder()
        return os.path.join(self.day_folder, filename)

    def _get_option_file_path(self, strike, option_type):
        """Get full path for an option strike file"""
        self._ensure_day_folder()
        filename = f"{option_type}_{strike}.csv"
        return os.path.join(self.options_folder, filename)

    # ─────────────────────────────────────────
    # CSV WRITING HELPERS
    # ─────────────────────────────────────────

    def _write_csv_row(self, filepath, row, headers, file_key):
        """
        Write a row to CSV file, adding headers if first write

        Args:
            filepath: Full path to CSV file
            row: List of values to write
            headers: List of column headers
            file_key: Key to track if headers written
        """
        try:
            write_header = not self._headers_written.get(file_key, False)

            # Check if file exists and has content
            if os.path.exists(filepath) and os.path.getsize(filepath) > 0:
                write_header = False
                self._headers_written[file_key] = True

            with open(filepath, 'a', newline='') as f:
                writer = csv.writer(f)
                if write_header:
                    writer.writerow(headers)
                    self._headers_written[file_key] = True
                writer.writerow(row)

        except IOError as e:
            print(f"[MINUTE_LOGGER] Write error {filepath}: {e}")

    def _write_option_row(self, filepath, row, headers, strike_key):
        """Write option data row with strike-specific header tracking"""
        try:
            write_header = strike_key not in self._option_headers_written

            # Check if file exists and has content
            if os.path.exists(filepath) and os.path.getsize(filepath) > 0:
                write_header = False
                self._option_headers_written.add(strike_key)

            with open(filepath, 'a', newline='') as f:
                writer = csv.writer(f)
                if write_header:
                    writer.writerow(headers)
                    self._option_headers_written.add(strike_key)
                writer.writerow(row)

        except IOError as e:
            print(f"[MINUTE_LOGGER] Option write error {filepath}: {e}")

    # ─────────────────────────────────────────
    # SPOT DATA
    # ─────────────────────────────────────────

    def save_spot(self, minute, ltp, change=None, change_pct=None):
        """
        Save SPOT price data

        Args:
            minute: Time string (e.g., "09:15")
            ltp: Last traded price
            change: Price change from open
            change_pct: Percentage change
        """
        filepath = self._get_file_path("spot.csv")
        headers = ["time", "ltp", "change", "change_pct"]
        row = [minute, ltp, change or 0, change_pct or 0]
        self._write_csv_row(filepath, row, headers, "spot")

    # ─────────────────────────────────────────
    # FUTURES DATA
    # ─────────────────────────────────────────

    def save_futures(self, minute, ltp, oi, volume=None, premium=None):
        """
        Save FUTURES price data

        Args:
            minute: Time string
            ltp: Futures LTP
            oi: Open Interest
            volume: Volume (if available)
            premium: Futures premium over spot
        """
        filepath = self._get_file_path("futures.csv")
        headers = ["time", "ltp", "oi", "volume", "premium"]
        row = [minute, ltp, oi, volume or 0, premium or 0]
        self._write_csv_row(filepath, row, headers, "futures")

    # ─────────────────────────────────────────
    # OPTIONS DATA (Per Strike)
    # ─────────────────────────────────────────

    def save_option(self, minute, strike, option_type, ltp, iv, delta,
                    gamma, theta, vega, oi, volume=None):
        """
        Save single option strike data

        Args:
            minute: Time string
            strike: Strike price (e.g., 26000)
            option_type: "CE" or "PE"
            ltp: Option LTP
            iv: Implied Volatility
            delta, gamma, theta, vega: Greeks
            oi: Open Interest
            volume: Volume (if available)
        """
        filepath = self._get_option_file_path(strike, option_type)
        strike_key = f"{option_type}_{strike}"

        headers = ["time", "ltp", "iv", "delta", "gamma", "theta", "vega", "oi", "volume"]
        row = [
            minute,
            round(ltp, 2) if ltp else 0,
            round(iv, 2) if iv else 0,
            round(delta, 4) if delta else 0,
            round(gamma, 6) if gamma else 0,
            round(theta, 2) if theta else 0,
            round(vega, 2) if vega else 0,
            oi or 0,
            volume or 0
        ]
        self._write_option_row(filepath, row, headers, strike_key)

    def save_all_options(self, minute, greeks, options):
        """
        Save all option strikes from greeks data

        Args:
            minute: Time string
            greeks: Dict of {strike: {CE: {...}, PE: {...}}}
            options: Dict of {strike: {CE: {oi, ltp}, PE: {oi, ltp}}}
        """
        if not greeks:
            return

        for strike, data in greeks.items():
            for opt_type in ["CE", "PE"]:
                if opt_type in data:
                    opt_data = data[opt_type]
                    opt_market = options.get(strike, {}).get(opt_type, {}) if options else {}

                    self.save_option(
                        minute=minute,
                        strike=strike,
                        option_type=opt_type,
                        ltp=opt_data.get("ltp", opt_market.get("ltp", 0)),
                        iv=opt_data.get("iv", 0),
                        delta=opt_data.get("delta", 0),
                        gamma=opt_data.get("gamma", 0),
                        theta=opt_data.get("theta", 0),
                        vega=opt_data.get("vega", 0),
                        oi=opt_market.get("oi", 0),
                        volume=opt_market.get("volume", 0)
                    )

    # ─────────────────────────────────────────
    # DECISION ENGINE DATA
    # ─────────────────────────────────────────

    def save_decision(self, minute, base_score, price_oi_score, iv_score, delta_score,
                      regime, market_mode, direction, of_bias, of_state,
                      gex_mode, nearest_support, nearest_resistance, wall_strength,
                      strategy, confidence, ltp, atm_iv, atm_delta):
        """
        Save decision engine state

        Args:
            minute: Time string
            base_score: Total base score
            price_oi_score, iv_score, delta_score: Score components
            regime: Current regime
            market_mode: RANGE/COMPRESSION/TREND
            direction: Bullish/Bearish/Neutral
            of_bias, of_state: OrderFlow data
            gex_mode: LONG_GAMMA/SHORT_GAMMA/NEUTRAL
            nearest_support, nearest_resistance: GEX walls
            wall_strength: NORMAL/STRONG
            strategy: Suggested strategy
            confidence: LOW/MEDIUM/HIGH
            ltp: Current futures LTP
            atm_iv: ATM IV
            atm_delta: ATM Delta
        """
        filepath = self._get_file_path("decision.csv")
        headers = [
            "time", "base_score", "price_oi_score", "iv_score", "delta_score",
            "regime", "market_mode", "direction", "of_bias", "of_state",
            "gex_mode", "nearest_support", "nearest_resistance", "wall_strength",
            "strategy", "confidence", "ltp", "atm_iv", "atm_delta"
        ]
        row = [
            minute, base_score, price_oi_score, iv_score, delta_score,
            regime, market_mode, direction, of_bias, of_state,
            gex_mode, nearest_support or "", nearest_resistance or "", wall_strength,
            strategy, confidence, ltp,
            round(atm_iv, 2) if atm_iv else 0,
            round(atm_delta, 2) if atm_delta else 0
        ]
        self._write_csv_row(filepath, row, headers, "decision")

    # ─────────────────────────────────────────
    # SIGNALS DATA
    # ─────────────────────────────────────────

    def save_signal(self, minute, signal_type, signal_name, reason,
                    position_active, action_taken="LOGGED"):
        """
        Save signal (entry/exit/warning) even without position

        Args:
            minute: Time string
            signal_type: "ENTRY", "EXIT", "WARNING"
            signal_name: e.g., "TRAIL_TIGHTER", "CONSIDER_EXIT", "CREDIT_SPREAD_PUT"
            reason: Reason for signal
            position_active: True/False
            action_taken: "EXECUTED", "SKIPPED", "LOGGED", "IGNORED"
        """
        filepath = self._get_file_path("signals.csv")
        headers = ["time", "signal_type", "signal_name", "reason", "position_active", "action_taken"]
        row = [minute, signal_type, signal_name, reason, position_active, action_taken]
        self._write_csv_row(filepath, row, headers, "signals")

    # ─────────────────────────────────────────
    # TRADES DATA
    # ─────────────────────────────────────────

    def save_trade(self, minute, action, strategy, leg=None, strike=None,
                   option_type=None, qty=None, entry_price=None, exit_price=None,
                   exit_time=None, pnl=None, confidence=None, base_score=None,
                   regime=None, skip_reason=None):
        """
        Save trade entry/exit/skip

        Args:
            minute: Time string
            action: "ENTRY", "EXIT", "SKIP"
            strategy: Strategy name
            leg: "BUY" or "SELL" (for spreads)
            strike: Option strike
            option_type: "CE" or "PE"
            qty: Quantity
            entry_price: Entry premium
            exit_price: Exit premium
            exit_time: Exit time
            pnl: Profit/Loss
            confidence: Entry confidence
            base_score: Entry base score
            regime: Market regime
            skip_reason: Why skipped (for SKIP action)
        """
        filepath = self._get_file_path("trades.csv")
        headers = [
            "time", "action", "strategy", "leg", "strike", "option_type",
            "qty", "entry_price", "exit_price", "exit_time", "pnl",
            "confidence", "base_score", "regime", "skip_reason"
        ]
        row = [
            minute, action, strategy, leg or "", strike or "", option_type or "",
            qty or "", entry_price or "", exit_price or "", exit_time or "", pnl or "",
            confidence or "", base_score or "", regime or "", skip_reason or ""
        ]
        self._write_csv_row(filepath, row, headers, "trades")

    # ─────────────────────────────────────────
    # DAILY SUMMARY
    # ─────────────────────────────────────────

    def save_summary(self, spot_data=None, futures_data=None, trades_summary=None,
                     signals_summary=None, regimes_summary=None):
        """
        Save end-of-day summary as JSON

        Args:
            spot_data: dict with open, high, low, close
            futures_data: dict with open, high, low, close
            trades_summary: dict with total, wins, losses
            signals_summary: dict with total, acted, ignored
            regimes_summary: dict with regime counts
        """
        filepath = self._get_file_path("summary.json")

        summary = {
            "date": str(self.today),
            "generated_at": datetime.now().isoformat(),
            "spot": spot_data or {},
            "futures": futures_data or {},
            "trades": trades_summary or {},
            "signals": signals_summary or {},
            "regimes": regimes_summary or {}
        }

        try:
            with open(filepath, 'w') as f:
                json.dump(summary, f, indent=2)
        except IOError as e:
            print(f"[MINUTE_LOGGER] Summary write error: {e}")

    # ─────────────────────────────────────────
    # MAIN SAVE METHOD
    # ─────────────────────────────────────────

    def save_minute_data(self, minute, spot_ltp=None, futures=None, greeks=None,
                         options=None, decision=None, signal=None, trade=None):
        """
        Save all data for current minute

        Args:
            minute: Time string (e.g., "09:15")
            spot_ltp: SPOT price (if available)
            futures: dict with ltp, oi, volume
            greeks: dict of {strike: {CE: {...}, PE: {...}}}
            options: dict of {strike: {CE: {oi}, PE: {oi}}}
            decision: dict with all decision engine values
            signal: dict with signal info (if any)
            trade: dict with trade info (if any)
        """
        try:
            # Save SPOT
            if spot_ltp:
                self.save_spot(minute, spot_ltp)

            # Save FUTURES
            if futures:
                premium = None
                if spot_ltp and futures.get("ltp"):
                    premium = round(futures["ltp"] - spot_ltp, 2)

                self.save_futures(
                    minute=minute,
                    ltp=futures.get("ltp", 0),
                    oi=futures.get("oi", 0),
                    volume=futures.get("volume", 0),
                    premium=premium
                )

            # Save all OPTIONS
            if greeks:
                self.save_all_options(minute, greeks, options)

            # Save DECISION
            if decision:
                self.save_decision(
                    minute=minute,
                    base_score=decision.get("base_score", 0),
                    price_oi_score=decision.get("price_oi_score", 0),
                    iv_score=decision.get("iv_score", 0),
                    delta_score=decision.get("delta_score", 0),
                    regime=decision.get("regime", ""),
                    market_mode=decision.get("market_mode", ""),
                    direction=decision.get("direction", ""),
                    of_bias=decision.get("of_bias", ""),
                    of_state=decision.get("of_state", ""),
                    gex_mode=decision.get("gex_mode", ""),
                    nearest_support=decision.get("nearest_support"),
                    nearest_resistance=decision.get("nearest_resistance"),
                    wall_strength=decision.get("wall_strength", ""),
                    strategy=decision.get("strategy", ""),
                    confidence=decision.get("confidence", ""),
                    ltp=decision.get("ltp", 0),
                    atm_iv=decision.get("atm_iv", 0),
                    atm_delta=decision.get("atm_delta", 0)
                )

            # Save SIGNAL (even without position)
            if signal:
                self.save_signal(
                    minute=minute,
                    signal_type=signal.get("type", ""),
                    signal_name=signal.get("name", ""),
                    reason=signal.get("reason", ""),
                    position_active=signal.get("position_active", False),
                    action_taken=signal.get("action_taken", "LOGGED")
                )

            # Save TRADE
            if trade:
                self.save_trade(
                    minute=minute,
                    action=trade.get("action", ""),
                    strategy=trade.get("strategy", ""),
                    leg=trade.get("leg"),
                    strike=trade.get("strike"),
                    option_type=trade.get("option_type"),
                    qty=trade.get("qty"),
                    entry_price=trade.get("entry_price"),
                    exit_price=trade.get("exit_price"),
                    exit_time=trade.get("exit_time"),
                    pnl=trade.get("pnl"),
                    confidence=trade.get("confidence"),
                    base_score=trade.get("base_score"),
                    regime=trade.get("regime"),
                    skip_reason=trade.get("skip_reason")
                )

        except Exception as e:
            # Never crash - just log error
            print(f"[MINUTE_LOGGER] Error saving minute data: {e}")
