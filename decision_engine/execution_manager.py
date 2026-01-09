# decision_engine/execution_manager.py
# Phase-6A: ExecutionManager - Signal to Order Bridge (Simulation)

"""
EXECUTION MANAGER - Signal to Order Bridge

Phase-6A: SIMULATION MODE ONLY
    - No real broker calls
    - Simulates spread execution
    - Logs slippage (no blocking)
    - Retry defined but NOT activated

Responsibilities:
    1. Calculate lots (using RiskManager output)
    2. Select order type (MARKET/LIMIT)
    3. Simulate spread execution
    4. Track slippage (LOG-ONLY)
    5. Provide execution result for logging

Integration:
    - Uses RiskManager.get_status()["remaining_loss_budget"] for lots
    - Uses LIVE premium from greeks (not hardcoded)
    - PositionTracker remains single source of truth
    - ExitEngine operates on signal logic (not execution PnL)
"""

import random
import time
from datetime import datetime

from config.settings import NIFTY_LOT_SIZE
from config.risk_config import (
    MAX_LOTS_PER_TRADE,
    DEFAULT_SPREAD_WIDTH,
    DEFAULT_ORDER_TYPE,
    SLIPPAGE_LIMIT_PTS,
    SLIPPAGE_WARNING_PTS,
    SLIPPAGE_REJECT_PTS,
    MAX_ORDER_RETRIES,
    RETRY_PRICE_INCREMENT,
    LEG_EXECUTION_DELAY_MS,
    LEG2_ORDER_TYPE,
    SIMULATION_MODE,
    SIMULATED_SLIPPAGE_MIN,
    SIMULATED_SLIPPAGE_MAX,
    SIMULATED_SUCCESS_RATE
)


class ExecutionManager:
    """
    Execution Manager for Phase-6A (Simulation Mode)

    Converts trading signals to order execution.
    No real broker calls - simulation only.

    Key Methods:
        calculate_lots() - Determine position size
        select_order_type() - MARKET vs LIMIT
        execute_spread() - Simulate 2-leg spread
        execute_exit() - Simulate exit spread
        check_slippage() - LOG-ONLY check
    """

    def __init__(self, trade_logger=None):
        """
        Initialize ExecutionManager

        Args:
            trade_logger: TradeLogger instance for logging
        """
        self.trade_logger = trade_logger
        self.lot_size = NIFTY_LOT_SIZE
        self.max_lots = MAX_LOTS_PER_TRADE
        self.spread_width = DEFAULT_SPREAD_WIDTH
        self.order_counter = 0

    # ─────────────────────────────────────────
    # 1. QUANTITY CALCULATION
    # ─────────────────────────────────────────

    def calculate_lots(self, strategy_type, premium, risk_remaining, spread_width=None):
        """
        Calculate optimal lot size based on risk budget

        Args:
            strategy_type: "DEBIT", "CREDIT", or "NAKED"
            premium: LIVE premium from option LTP (NOT hardcoded)
            risk_remaining: From RiskManager.get_status()["remaining_loss_budget"]
            spread_width: Spread width in points (default from config)

        Returns:
            dict with lots, qty, max_risk_per_lot, reasoning
        """
        if spread_width is None:
            spread_width = self.spread_width

        # Calculate max risk per lot based on strategy type
        if strategy_type == "DEBIT":
            # DEBIT: Max loss = Premium paid
            max_risk_per_lot = premium * self.lot_size
        elif strategy_type == "CREDIT":
            # CREDIT: Max loss = Spread width - Premium received
            max_risk_per_lot = (spread_width - premium) * self.lot_size
        elif strategy_type == "NAKED":
            # NAKED: Unlimited risk - use 5x spread as estimate
            max_risk_per_lot = spread_width * 5 * self.lot_size
        else:
            # NO_TRADE or unknown
            return {
                "lots": 0,
                "qty": 0,
                "max_risk_per_lot": 0,
                "reasoning": f"Unknown strategy type: {strategy_type}"
            }

        # Calculate lots based on risk budget
        if max_risk_per_lot > 0:
            risk_lots = int(risk_remaining / max_risk_per_lot)
        else:
            risk_lots = 0

        # Apply limits
        lots = min(risk_lots, self.max_lots)
        lots = max(lots, 1)  # At least 1 lot if trading

        return {
            "lots": lots,
            "qty": lots * self.lot_size,
            "max_risk_per_lot": max_risk_per_lot,
            "total_risk": lots * max_risk_per_lot,
            "risk_remaining_used": risk_remaining,
            "reasoning": f"Risk-based: {risk_remaining}/{max_risk_per_lot:.0f} = {risk_lots} lots, capped at {self.max_lots}"
        }

    # ─────────────────────────────────────────
    # 2. ORDER TYPE SELECTION
    # ─────────────────────────────────────────

    def select_order_type(self, strategy_type, market_mode, of_state, gex_mode):
        """
        Decide MARKET vs LIMIT order type

        Args:
            strategy_type: "DEBIT", "CREDIT", "NAKED"
            market_mode: Current market mode
            of_state: OrderFlow state
            gex_mode: GEX mode

        Returns:
            str: "MARKET" or "LIMIT"
        """
        # Aggressive conditions → MARKET (need speed)
        if of_state == "INITIATIVE" and gex_mode == "SHORT_GAMMA":
            return "MARKET"

        # Momentum mode → MARKET (need speed)
        if market_mode == "MOMENTUM_TREND":
            return "MARKET"

        # CREDIT spreads → LIMIT (patient, capture premium)
        if strategy_type == "CREDIT":
            return "LIMIT"

        # DEBIT in range → LIMIT (no urgency)
        if strategy_type == "DEBIT" and market_mode in ["BALANCED_RANGE", "DIRECTIONAL_RANGE"]:
            return "LIMIT"

        # Default
        return DEFAULT_ORDER_TYPE

    # ─────────────────────────────────────────
    # 3. SLIPPAGE CHECK (LOG-ONLY)
    # ─────────────────────────────────────────

    def check_slippage(self, expected_price, fill_price, action):
        """
        Check if slippage is acceptable

        NOTE: Phase-6A = LOG-ONLY. Does not block trades.

        Args:
            expected_price: Expected fill price
            fill_price: Actual fill price
            action: "BUY" or "SELL"

        Returns:
            dict with acceptable, slippage_pts, action, message
        """
        if action == "BUY":
            slippage = fill_price - expected_price  # Positive = bad (paid more)
        else:  # SELL
            slippage = expected_price - fill_price  # Positive = bad (received less)

        if slippage <= SLIPPAGE_WARNING_PTS:
            # Perfect - minimal slippage
            return {
                "acceptable": True,
                "slippage_pts": slippage,
                "action": "CONTINUE",
                "message": f"Slippage OK: {slippage:.2f} pts"
            }
        elif slippage <= SLIPPAGE_LIMIT_PTS:
            # Minor warning - still acceptable
            return {
                "acceptable": True,
                "slippage_pts": slippage,
                "action": "MINOR_WARNING",
                "message": f"Slippage MINOR: {slippage:.2f} pts > {SLIPPAGE_WARNING_PTS}"
            }
        elif slippage <= SLIPPAGE_REJECT_PTS:
            # Major warning - exceeds limit
            return {
                "acceptable": True,  # Still continue in Phase-6A
                "slippage_pts": slippage,
                "action": "WARNING",
                "message": f"Slippage WARNING: {slippage:.2f} pts > {SLIPPAGE_LIMIT_PTS}"
            }
        else:
            # REJECT level - but still continue in Phase-6A (LOG-ONLY)
            return {
                "acceptable": True,  # Phase-6A: LOG-ONLY, no blocking
                "slippage_pts": slippage,
                "action": "REJECT_LOGGED",
                "message": f"Slippage REJECT (logged): {slippage:.2f} pts > {SLIPPAGE_REJECT_PTS}"
            }

    # ─────────────────────────────────────────
    # 4. SINGLE ORDER EXECUTION (SIMULATION)
    # ─────────────────────────────────────────

    def _execute_single_order(self, symbol, action, qty, order_type, expected_price):
        """
        Execute single order (SIMULATION)

        Args:
            symbol: Option symbol (e.g., "NIFTY24500CE")
            action: "BUY" or "SELL"
            qty: Quantity
            order_type: "MARKET" or "LIMIT"
            expected_price: Expected fill price (LTP)

        Returns:
            dict with success, fill_price, slippage_info, order_id
        """
        self.order_counter += 1
        order_id = f"SIM_{datetime.now().strftime('%H%M%S')}_{self.order_counter:03d}"

        # Simulate success/failure
        if random.random() > SIMULATED_SUCCESS_RATE:
            return {
                "success": False,
                "order_id": order_id,
                "error": "Simulated order failure",
                "fill_price": None,
                "slippage_info": None
            }

        # Simulate slippage
        slippage = random.uniform(SIMULATED_SLIPPAGE_MIN, SIMULATED_SLIPPAGE_MAX)

        if action == "BUY":
            fill_price = expected_price + slippage  # Pay more
        else:
            fill_price = expected_price - slippage  # Receive less

        # Check slippage (LOG-ONLY)
        slippage_info = self.check_slippage(expected_price, fill_price, action)

        # Simulate execution delay
        time.sleep(LEG_EXECUTION_DELAY_MS / 1000)

        return {
            "success": True,
            "order_id": order_id,
            "symbol": symbol,
            "action": action,
            "qty": qty,
            "order_type": order_type,
            "expected_price": expected_price,
            "fill_price": round(fill_price, 2),
            "slippage_info": slippage_info
        }

    # ─────────────────────────────────────────
    # 5. SPREAD EXECUTION (SIMULATION)
    # ─────────────────────────────────────────

    def execute_spread(self, strategy, strikes, direction, lots, order_type,
                       current_minute, greeks=None):
        """
        Execute spread order (SIMULATION)

        Args:
            strategy: Strategy name (e.g., "DEBIT_SPREAD_CALL")
            strikes: dict with "buy" and "sell" strikes
            direction: "Bullish" or "Bearish"
            lots: Number of lots
            order_type: "MARKET" or "LIMIT"
            current_minute: Current time string
            greeks: Greeks data for live premium (optional)

        Returns:
            ExecutionResult dict
        """
        spread_id = f"SPR_{datetime.now().strftime('%H%M%S')}_{self.order_counter:03d}"
        qty = lots * self.lot_size

        buy_strike = strikes.get("buy")
        sell_strike = strikes.get("sell")

        # Determine option type from strategy
        if "CALL" in strategy:
            option_type = "CE"
        else:
            option_type = "PE"

        # Get expected prices from greeks (LIVE) or use strike as approximation
        if greeks and buy_strike in greeks:
            buy_expected = greeks[buy_strike].get(option_type, {}).get("ltp", buy_strike / 100)
        else:
            # Fallback: use strike/100 as rough premium estimate
            buy_expected = buy_strike / 100 if buy_strike else 100

        if greeks and sell_strike in greeks:
            sell_expected = greeks[sell_strike].get(option_type, {}).get("ltp", sell_strike / 100)
        else:
            sell_expected = sell_strike / 100 if sell_strike else 50

        # Determine execution order based on strategy type
        if "DEBIT" in strategy:
            # DEBIT: BUY first, then SELL
            leg1_action = "BUY"
            leg1_strike = buy_strike
            leg1_expected = buy_expected
            leg2_action = "SELL"
            leg2_strike = sell_strike
            leg2_expected = sell_expected
        else:
            # CREDIT: SELL first, then BUY
            leg1_action = "SELL"
            leg1_strike = sell_strike
            leg1_expected = sell_expected
            leg2_action = "BUY"
            leg2_strike = buy_strike
            leg2_expected = buy_expected

        # Build symbols
        leg1_symbol = f"NIFTY{leg1_strike}{option_type}"
        leg2_symbol = f"NIFTY{leg2_strike}{option_type}"

        # Execute Leg 1
        leg1_result = self._execute_single_order(
            symbol=leg1_symbol,
            action=leg1_action,
            qty=qty,
            order_type=order_type,
            expected_price=leg1_expected
        )

        if not leg1_result["success"]:
            return {
                "success": False,
                "spread_id": spread_id,
                "strategy": strategy,
                "error": f"Leg1 failed: {leg1_result.get('error')}",
                "leg1_result": leg1_result,
                "leg2_result": None
            }

        # Execute Leg 2 (always MARKET after Leg 1 fills)
        leg2_result = self._execute_single_order(
            symbol=leg2_symbol,
            action=leg2_action,
            qty=qty,
            order_type=LEG2_ORDER_TYPE,
            expected_price=leg2_expected
        )

        if not leg2_result["success"]:
            # Leg 1 filled but Leg 2 failed - dangerous situation
            # In simulation, we'll mark as partial (Phase-7 handles recovery)
            return {
                "success": False,
                "spread_id": spread_id,
                "strategy": strategy,
                "error": f"Leg2 failed: {leg2_result.get('error')} (Leg1 filled!)",
                "leg1_result": leg1_result,
                "leg2_result": leg2_result,
                "partial_fill": True
            }

        # Both legs successful
        leg1_fill = leg1_result["fill_price"]
        leg2_fill = leg2_result["fill_price"]

        # Calculate net premium
        if "DEBIT" in strategy:
            # DEBIT: Paid for buy, received from sell
            net_premium = leg1_fill - leg2_fill
        else:
            # CREDIT: Received from sell, paid for buy
            net_premium = leg1_fill - leg2_fill

        # Calculate total slippage
        leg1_slippage = leg1_result["slippage_info"]["slippage_pts"]
        leg2_slippage = leg2_result["slippage_info"]["slippage_pts"]
        total_slippage_pts = leg1_slippage + leg2_slippage
        slippage_cost_rs = total_slippage_pts * self.lot_size * lots

        return {
            "success": True,
            "spread_id": spread_id,
            "strategy": strategy,
            "direction": direction,

            # Strikes
            "buy_strike": buy_strike,
            "sell_strike": sell_strike,
            "option_type": option_type,

            # Fill details
            "leg1_fill": leg1_fill,
            "leg2_fill": leg2_fill,
            "net_premium": round(abs(net_premium), 2),

            # Slippage (LOG-ONLY)
            "leg1_slippage": round(leg1_slippage, 2),
            "leg2_slippage": round(leg2_slippage, 2),
            "total_slippage_pts": round(total_slippage_pts, 2),
            "slippage_cost_rs": round(slippage_cost_rs, 2),

            # Quantity
            "lots": lots,
            "qty": qty,

            # Order details
            "leg1_order_id": leg1_result["order_id"],
            "leg2_order_id": leg2_result["order_id"],
            "order_type": order_type,

            # Timing
            "timestamp": current_minute,
            "execution_time": datetime.now().isoformat()
        }

    # ─────────────────────────────────────────
    # 6. EXIT EXECUTION (SIMULATION)
    # ─────────────────────────────────────────

    def execute_exit(self, strategy, strikes, direction, lots, current_minute, greeks=None):
        """
        Execute exit spread (SIMULATION)

        Closes existing position by reversing the spread.

        Args:
            strategy: Strategy name
            strikes: dict with "buy" and "sell" strikes
            direction: Original direction
            lots: Number of lots to exit
            current_minute: Current time string
            greeks: Greeks data for live premium

        Returns:
            ExecutionResult dict
        """
        # Exit is reverse of entry
        # If we bought X and sold Y, now we sell X and buy Y
        reversed_strategy = strategy  # Same strategy, just closing

        # Build exit spread (reverse actions)
        spread_id = f"EXIT_{datetime.now().strftime('%H%M%S')}_{self.order_counter:03d}"
        qty = lots * self.lot_size

        buy_strike = strikes.get("buy")
        sell_strike = strikes.get("sell")

        if "CALL" in strategy:
            option_type = "CE"
        else:
            option_type = "PE"

        # Get expected prices
        if greeks and buy_strike in greeks:
            buy_expected = greeks[buy_strike].get(option_type, {}).get("ltp", buy_strike / 100)
        else:
            buy_expected = buy_strike / 100 if buy_strike else 100

        if greeks and sell_strike in greeks:
            sell_expected = greeks[sell_strike].get(option_type, {}).get("ltp", sell_strike / 100)
        else:
            sell_expected = sell_strike / 100 if sell_strike else 50

        # Exit: Reverse the original positions
        # If DEBIT entry (bought ATM, sold OTM) → Exit (sell ATM, buy OTM)
        if "DEBIT" in strategy:
            leg1_action = "SELL"  # Sell what we bought
            leg1_strike = buy_strike
            leg1_expected = buy_expected
            leg2_action = "BUY"   # Buy what we sold
            leg2_strike = sell_strike
            leg2_expected = sell_expected
        else:
            # CREDIT entry (sold OTM, bought further OTM) → Exit (buy OTM, sell further OTM)
            leg1_action = "BUY"
            leg1_strike = sell_strike
            leg1_expected = sell_expected
            leg2_action = "SELL"
            leg2_strike = buy_strike
            leg2_expected = buy_expected

        # Execute both legs at MARKET (exit quickly)
        leg1_symbol = f"NIFTY{leg1_strike}{option_type}"
        leg2_symbol = f"NIFTY{leg2_strike}{option_type}"

        leg1_result = self._execute_single_order(
            symbol=leg1_symbol,
            action=leg1_action,
            qty=qty,
            order_type="MARKET",
            expected_price=leg1_expected
        )

        if not leg1_result["success"]:
            return {
                "success": False,
                "spread_id": spread_id,
                "strategy": strategy,
                "is_exit": True,
                "error": f"Exit Leg1 failed: {leg1_result.get('error')}"
            }

        leg2_result = self._execute_single_order(
            symbol=leg2_symbol,
            action=leg2_action,
            qty=qty,
            order_type="MARKET",
            expected_price=leg2_expected
        )

        if not leg2_result["success"]:
            return {
                "success": False,
                "spread_id": spread_id,
                "strategy": strategy,
                "is_exit": True,
                "error": f"Exit Leg2 failed: {leg2_result.get('error')}",
                "partial_fill": True
            }

        # Both legs successful
        leg1_fill = leg1_result["fill_price"]
        leg2_fill = leg2_result["fill_price"]

        # Calculate slippage
        leg1_slippage = leg1_result["slippage_info"]["slippage_pts"]
        leg2_slippage = leg2_result["slippage_info"]["slippage_pts"]
        total_slippage_pts = leg1_slippage + leg2_slippage
        slippage_cost_rs = total_slippage_pts * self.lot_size * lots

        return {
            "success": True,
            "spread_id": spread_id,
            "strategy": strategy,
            "is_exit": True,

            # Fill details
            "leg1_fill": leg1_fill,
            "leg2_fill": leg2_fill,

            # Slippage
            "total_slippage_pts": round(total_slippage_pts, 2),
            "slippage_cost_rs": round(slippage_cost_rs, 2),

            # Quantity
            "lots": lots,
            "qty": qty,

            # Timing
            "timestamp": current_minute,
            "execution_time": datetime.now().isoformat()
        }

    # ─────────────────────────────────────────
    # 7. ORDER RETRY (DEFINED, NOT ACTIVATED)
    # ─────────────────────────────────────────

    def _retry_order(self, symbol, action, qty, expected_price, max_retries=None):
        """
        Retry failed order with price adjustment

        NOTE: DEFINED but NOT ACTIVATED in Phase-6A.
              This function exists for Phase-7 activation.

        Args:
            symbol: Option symbol
            action: "BUY" or "SELL"
            qty: Quantity
            expected_price: Expected price
            max_retries: Max retry attempts

        Returns:
            Order result dict
        """
        if max_retries is None:
            max_retries = MAX_ORDER_RETRIES

        current_price = expected_price

        for attempt in range(1, max_retries + 1):
            # Attempt order
            result = self._execute_single_order(
                symbol=symbol,
                action=action,
                qty=qty,
                order_type="LIMIT" if attempt < max_retries else "MARKET",
                expected_price=current_price
            )

            if result["success"]:
                return result

            # Adjust price for next attempt
            if action == "BUY":
                current_price += RETRY_PRICE_INCREMENT
            else:
                current_price -= RETRY_PRICE_INCREMENT

            # Wait before retry
            time.sleep(0.1)  # Minimal delay in simulation

        return {
            "success": False,
            "error": f"All {max_retries} retry attempts failed"
        }

    # ─────────────────────────────────────────
    # 8. STATUS & UTILITIES
    # ─────────────────────────────────────────

    def get_status(self):
        """Get ExecutionManager status"""
        return {
            "mode": "SIMULATION" if SIMULATION_MODE else "LIVE",
            "lot_size": self.lot_size,
            "max_lots": self.max_lots,
            "spread_width": self.spread_width,
            "orders_executed": self.order_counter,
            "slippage_limit": SLIPPAGE_LIMIT_PTS,
            "success_rate": SIMULATED_SUCCESS_RATE
        }
