# Phase-7: Live Execution Design

## Overview

Phase-7 transforms the Decision Engine from **Simulation Mode** to **Live Trading** with real broker integration.

```
PHASE-6A (Complete)              →        PHASE-7 (This Document)
═══════════════════                       ════════════════════════

Simulation Mode                           Live Execution
Estimated Risk                            Actual Premium/Risk
Log-Only Slippage                         Slippage Blocking
Retry Defined                             Retry Active
Exit Signals Only                         Exit Actions Execute
Static Capital                            Dynamic Capital + MTM
No Real Orders                            Angel One Orders
```

---

## Phase-7 Scope

### What Phase-7 Covers:
- Real order placement via Angel One API
- Live position tracking and sync
- Real-time PnL calculation (MTM + Realized)
- Exit action execution (PARTIAL_EXIT, TRAIL_TIGHTER, etc.)
- Slippage blocking (not just logging)
- Order retry activation
- Margin management

### What Phase-7 Does NOT Cover:
- Multi-instrument trading (NIFTY only)
- Positional trades (Intraday only)
- Advanced order types (Bracket, Cover)
- Options Greeks-based position sizing

---

## Component Overview

| # | Component | Priority | New Files | Modified Files |
|---|-----------|----------|-----------|----------------|
| 1 | Order Execution | P0 | 2 | 1 |
| 2 | Position Management | P0 | 0 | 1 |
| 3 | PnL Tracking | P0 | 1 | 1 |
| 4 | Exit Actions | P1 | 0 | 1 |
| 5 | Slippage Control | P1 | 0 | 1 |
| 6 | Order Retry | P1 | 0 | 1 |
| 7 | Margin Management | P2 | 1 | 1 |

---

## 1. Order Execution (P0 - Critical)

### Current State (Phase-6A)

```python
# execution_manager.py - Simulation only
def _execute_single_order(self, symbol, action, qty, order_type, expected_price):
    # Simulates success/failure with random
    if random.random() > SIMULATED_SUCCESS_RATE:
        return {"success": False, ...}

    # Fake fill price with simulated slippage
    fill_price = expected_price + random.uniform(0, 1)
    return {"success": True, "fill_price": fill_price, ...}
```

### Phase-7 Implementation

#### Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                                                                          │
│   ExecutionManager                                                       │
│        │                                                                 │
│        │ if SIMULATION_MODE:                                            │
│        │     → _simulate_order()                                        │
│        │ else:                                                           │
│        │     → OrderRouter.place_order()                                │
│        │                                                                 │
│        ▼                                                                 │
│   OrderRouter (NEW)                                                      │
│        │                                                                 │
│        ├── place_order()         → SmartAPI.placeOrder()                │
│        ├── modify_order()        → SmartAPI.modifyOrder()               │
│        ├── cancel_order()        → SmartAPI.cancelOrder()               │
│        ├── get_order_status()    → SmartAPI.orderBook()                 │
│        └── get_positions()       → SmartAPI.position()                  │
│        │                                                                 │
│        ▼                                                                 │
│   Angel One SmartAPI                                                     │
│        │                                                                 │
│        ▼                                                                 │
│   Exchange (NSE/NFO)                                                     │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

#### New File: broker/order_router.py

```python
# broker/order_router.py
# Phase-7: Order Routing to Angel One

"""
ORDER ROUTER - Broker Interface

Responsibilities:
    1. Place orders via Angel One API
    2. Modify pending orders
    3. Cancel orders
    4. Track order status
    5. Fetch positions

IMPORTANT:
    All broker calls go through this single interface.
    ExecutionManager never calls SmartAPI directly.
"""

from SmartApi import SmartConnect
from datetime import datetime
import time


class OrderRouter:
    """
    Order Router for Angel One Integration

    Single point of contact for all broker operations.
    Handles order placement, modification, cancellation.
    """

    def __init__(self, smart_api_obj, trade_logger=None):
        """
        Args:
            smart_api_obj: Authenticated SmartConnect object
            trade_logger: TradeLogger for audit trail
        """
        self.api = smart_api_obj
        self.trade_logger = trade_logger
        self.order_cache = {}  # order_id -> order_details

    # ─────────────────────────────────────────
    # ORDER PLACEMENT
    # ─────────────────────────────────────────

    def place_order(self, symbol, token, action, qty, order_type,
                    price=None, trigger_price=None, product_type="INTRADAY"):
        """
        Place order via Angel One API

        Args:
            symbol: Trading symbol (e.g., "NIFTY24JAN24500CE")
            token: Symbol token from token master
            action: "BUY" or "SELL"
            qty: Quantity (must be multiple of lot size)
            order_type: "MARKET", "LIMIT", "SL", "SL-M"
            price: Limit price (required for LIMIT orders)
            trigger_price: Trigger price (required for SL orders)
            product_type: "INTRADAY" or "CARRYFORWARD"

        Returns:
            dict with success, order_id, message
        """
        try:
            order_params = {
                "variety": "NORMAL",
                "tradingsymbol": symbol,
                "symboltoken": token,
                "transactiontype": action,
                "exchange": "NFO",
                "ordertype": order_type,
                "producttype": product_type,
                "duration": "DAY",
                "quantity": str(qty)
            }

            if order_type == "LIMIT" and price:
                order_params["price"] = str(price)

            if order_type in ["SL", "SL-M"] and trigger_price:
                order_params["triggerprice"] = str(trigger_price)

            response = self.api.placeOrder(order_params)

            if response and response.get("status"):
                order_id = response.get("data", {}).get("orderid")

                # Cache order details
                self.order_cache[order_id] = {
                    "symbol": symbol,
                    "action": action,
                    "qty": qty,
                    "order_type": order_type,
                    "price": price,
                    "status": "PENDING",
                    "placed_at": datetime.now().isoformat()
                }

                return {
                    "success": True,
                    "order_id": order_id,
                    "message": "Order placed successfully"
                }
            else:
                error_msg = response.get("message", "Unknown error")
                return {
                    "success": False,
                    "order_id": None,
                    "message": f"Order failed: {error_msg}"
                }

        except Exception as e:
            return {
                "success": False,
                "order_id": None,
                "message": f"Order exception: {str(e)}"
            }

    # ─────────────────────────────────────────
    # ORDER MODIFICATION
    # ─────────────────────────────────────────

    def modify_order(self, order_id, new_price=None, new_qty=None, new_order_type=None):
        """
        Modify pending order

        Args:
            order_id: Order ID to modify
            new_price: New limit price
            new_qty: New quantity
            new_order_type: New order type

        Returns:
            dict with success, message
        """
        try:
            # Get original order details
            original = self.order_cache.get(order_id, {})

            modify_params = {
                "variety": "NORMAL",
                "orderid": order_id,
                "tradingsymbol": original.get("symbol"),
                "symboltoken": original.get("token"),
                "exchange": "NFO",
                "producttype": "INTRADAY",
                "duration": "DAY",
                "quantity": str(new_qty or original.get("qty"))
            }

            if new_price:
                modify_params["price"] = str(new_price)

            if new_order_type:
                modify_params["ordertype"] = new_order_type

            response = self.api.modifyOrder(modify_params)

            if response and response.get("status"):
                return {"success": True, "message": "Order modified"}
            else:
                return {"success": False, "message": response.get("message", "Modify failed")}

        except Exception as e:
            return {"success": False, "message": f"Modify exception: {str(e)}"}

    # ─────────────────────────────────────────
    # ORDER CANCELLATION
    # ─────────────────────────────────────────

    def cancel_order(self, order_id):
        """
        Cancel pending order

        Args:
            order_id: Order ID to cancel

        Returns:
            dict with success, message
        """
        try:
            response = self.api.cancelOrder(order_id, "NORMAL")

            if response and response.get("status"):
                if order_id in self.order_cache:
                    self.order_cache[order_id]["status"] = "CANCELLED"
                return {"success": True, "message": "Order cancelled"}
            else:
                return {"success": False, "message": response.get("message", "Cancel failed")}

        except Exception as e:
            return {"success": False, "message": f"Cancel exception: {str(e)}"}

    # ─────────────────────────────────────────
    # ORDER STATUS
    # ─────────────────────────────────────────

    def get_order_status(self, order_id):
        """
        Get current status of order

        Args:
            order_id: Order ID to check

        Returns:
            dict with status, fill_price, filled_qty, etc.
        """
        try:
            order_book = self.api.orderBook()

            if order_book and order_book.get("data"):
                for order in order_book["data"]:
                    if order.get("orderid") == order_id:
                        return {
                            "success": True,
                            "order_id": order_id,
                            "status": order.get("orderstatus"),
                            "fill_price": float(order.get("averageprice", 0)),
                            "filled_qty": int(order.get("filledshares", 0)),
                            "pending_qty": int(order.get("unfilledshares", 0)),
                            "reject_reason": order.get("text", "")
                        }

            return {
                "success": False,
                "order_id": order_id,
                "status": "NOT_FOUND",
                "message": "Order not found in order book"
            }

        except Exception as e:
            return {
                "success": False,
                "order_id": order_id,
                "status": "ERROR",
                "message": f"Status check exception: {str(e)}"
            }

    def wait_for_fill(self, order_id, timeout_seconds=10, poll_interval=0.5):
        """
        Wait for order to fill with timeout

        Args:
            order_id: Order ID to wait for
            timeout_seconds: Max wait time
            poll_interval: Check interval

        Returns:
            dict with final status and fill details
        """
        start_time = time.time()

        while time.time() - start_time < timeout_seconds:
            status = self.get_order_status(order_id)

            if status.get("status") == "complete":
                return {
                    "success": True,
                    "filled": True,
                    "fill_price": status.get("fill_price"),
                    "filled_qty": status.get("filled_qty")
                }

            if status.get("status") in ["rejected", "cancelled"]:
                return {
                    "success": False,
                    "filled": False,
                    "reason": status.get("reject_reason", "Order rejected/cancelled")
                }

            time.sleep(poll_interval)

        # Timeout - order still pending
        return {
            "success": False,
            "filled": False,
            "reason": f"Order timeout after {timeout_seconds}s"
        }

    # ─────────────────────────────────────────
    # POSITION FETCH
    # ─────────────────────────────────────────

    def get_positions(self):
        """
        Get all open positions from broker

        Returns:
            list of position dicts
        """
        try:
            response = self.api.position()

            if response and response.get("data"):
                positions = []
                for pos in response["data"]:
                    if pos.get("netqty", 0) != 0:  # Only open positions
                        positions.append({
                            "symbol": pos.get("tradingsymbol"),
                            "token": pos.get("symboltoken"),
                            "qty": int(pos.get("netqty", 0)),
                            "buy_qty": int(pos.get("buyqty", 0)),
                            "sell_qty": int(pos.get("sellqty", 0)),
                            "buy_avg": float(pos.get("buyavgprice", 0)),
                            "sell_avg": float(pos.get("sellavgprice", 0)),
                            "ltp": float(pos.get("ltp", 0)),
                            "pnl": float(pos.get("pnl", 0)),
                            "product": pos.get("producttype")
                        })
                return {"success": True, "positions": positions}

            return {"success": True, "positions": []}

        except Exception as e:
            return {"success": False, "positions": [], "error": str(e)}

    # ─────────────────────────────────────────
    # ORDER BOOK
    # ─────────────────────────────────────────

    def get_order_book(self):
        """
        Get today's order book

        Returns:
            list of order dicts
        """
        try:
            response = self.api.orderBook()

            if response and response.get("data"):
                return {"success": True, "orders": response["data"]}

            return {"success": True, "orders": []}

        except Exception as e:
            return {"success": False, "orders": [], "error": str(e)}
```

#### New File: broker/order_status.py

```python
# broker/order_status.py
# Phase-7: Order Status Tracking

"""
ORDER STATUS TRACKER

Responsibilities:
    1. Track order lifecycle
    2. Handle partial fills
    3. Detect hung orders
    4. Provide order history
"""

from datetime import datetime
from enum import Enum


class OrderState(Enum):
    """Order lifecycle states"""
    CREATED = "CREATED"
    SUBMITTED = "SUBMITTED"
    PENDING = "PENDING"
    PARTIAL = "PARTIAL"
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class OrderStatusTracker:
    """
    Tracks order status throughout lifecycle
    """

    def __init__(self):
        self.orders = {}  # order_id -> order_details

    def register_order(self, order_id, symbol, action, qty, order_type, price=None):
        """Register new order in tracker"""
        self.orders[order_id] = {
            "order_id": order_id,
            "symbol": symbol,
            "action": action,
            "qty": qty,
            "order_type": order_type,
            "price": price,
            "state": OrderState.CREATED,
            "filled_qty": 0,
            "fill_price": None,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "history": []
        }

    def update_status(self, order_id, new_state, fill_price=None, filled_qty=None, reason=None):
        """Update order status"""
        if order_id not in self.orders:
            return False

        order = self.orders[order_id]
        old_state = order["state"]

        # Record transition
        order["history"].append({
            "from": old_state.value,
            "to": new_state.value,
            "timestamp": datetime.now().isoformat(),
            "reason": reason
        })

        order["state"] = new_state
        order["updated_at"] = datetime.now().isoformat()

        if fill_price:
            order["fill_price"] = fill_price
        if filled_qty:
            order["filled_qty"] = filled_qty

        return True

    def get_order(self, order_id):
        """Get order details"""
        return self.orders.get(order_id)

    def get_pending_orders(self):
        """Get all pending orders"""
        return [
            order for order in self.orders.values()
            if order["state"] in [OrderState.PENDING, OrderState.PARTIAL]
        ]

    def get_filled_orders(self):
        """Get all filled orders"""
        return [
            order for order in self.orders.values()
            if order["state"] == OrderState.FILLED
        ]

    def is_order_complete(self, order_id):
        """Check if order is in terminal state"""
        order = self.orders.get(order_id)
        if not order:
            return False
        return order["state"] in [
            OrderState.FILLED,
            OrderState.REJECTED,
            OrderState.CANCELLED,
            OrderState.EXPIRED
        ]
```

#### Modified: execution_manager.py

```python
# Changes to execution_manager.py for Phase-7

from config.risk_config import SIMULATION_MODE
from broker.order_router import OrderRouter

class ExecutionManager:

    def __init__(self, trade_logger=None, order_router=None):
        """
        Args:
            trade_logger: TradeLogger instance
            order_router: OrderRouter instance (Phase-7)
        """
        self.trade_logger = trade_logger
        self.order_router = order_router  # NEW: Real broker interface
        # ... existing init code

    def _execute_single_order(self, symbol, token, action, qty, order_type, expected_price):
        """
        Execute single order - Simulation or Live
        """
        if SIMULATION_MODE:
            # Phase-6A: Simulation
            return self._simulate_order(symbol, action, qty, order_type, expected_price)
        else:
            # Phase-7: Real order
            return self._real_order(symbol, token, action, qty, order_type, expected_price)

    def _simulate_order(self, symbol, action, qty, order_type, expected_price):
        """Phase-6A simulation logic (existing code)"""
        # ... existing simulation code
        pass

    def _real_order(self, symbol, token, action, qty, order_type, expected_price):
        """Phase-7 real order execution"""

        # Place order
        place_result = self.order_router.place_order(
            symbol=symbol,
            token=token,
            action=action,
            qty=qty,
            order_type=order_type,
            price=expected_price if order_type == "LIMIT" else None
        )

        if not place_result["success"]:
            return {
                "success": False,
                "error": place_result["message"]
            }

        order_id = place_result["order_id"]

        # Wait for fill
        fill_result = self.order_router.wait_for_fill(
            order_id=order_id,
            timeout_seconds=ORDER_TIMEOUT_SECONDS
        )

        if not fill_result["filled"]:
            # Cancel unfilled order
            self.order_router.cancel_order(order_id)
            return {
                "success": False,
                "error": fill_result["reason"]
            }

        # Calculate slippage
        fill_price = fill_result["fill_price"]
        slippage_info = self.check_slippage(expected_price, fill_price, action)

        return {
            "success": True,
            "order_id": order_id,
            "symbol": symbol,
            "action": action,
            "qty": qty,
            "order_type": order_type,
            "expected_price": expected_price,
            "fill_price": fill_price,
            "slippage_info": slippage_info
        }
```

---

## 2. Position Management (P0 - Critical)

### Current State (Phase-6A)

```python
# position_tracker.py - Local tracking only
class PositionTracker:
    def open_position(self, regime, gex_mode, strategy, direction, minute):
        self.is_open = True
        self.entry_context = {...}

    def close_position(self):
        self.is_open = False
```

### Phase-7 Implementation

#### Modified: position_tracker.py

```python
# decision_engine/strategy_engine/position_tracker.py
# Phase-7: Enhanced Position Tracking with Broker Sync

class PositionTracker:
    """
    Position Tracker with Broker Synchronization

    Phase-7 Additions:
        - Store actual fill prices
        - Sync with broker positions
        - Calculate live MTM
        - Support partial positions
    """

    def __init__(self):
        self.is_open = False
        self.entry_context = None

        # Phase-7: Execution details
        self.fill_details = None
        self.current_lots = 0
        self.entry_premium = 0

    # ─────────────────────────────────────────
    # EXISTING METHODS (unchanged)
    # ─────────────────────────────────────────

    def has_position(self):
        return self.is_open

    def get_entry_context(self):
        return self.entry_context

    # ─────────────────────────────────────────
    # PHASE-7: ENHANCED METHODS
    # ─────────────────────────────────────────

    def open_position(self, regime, gex_mode, strategy, direction, minute,
                      strategy_type=None, strikes=None, fill_details=None):
        """
        Open position with execution details

        Args:
            ... existing args ...
            fill_details: dict with leg1_fill, leg2_fill, lots, net_premium
        """
        self.is_open = True
        self.entry_context = {
            "entry_regime": regime,
            "entry_gex_mode": gex_mode,
            "strategy": strategy,
            "strategy_type": strategy_type or self._get_strategy_type(strategy),
            "direction": direction,
            "entry_minute": minute,
            "strikes": strikes
        }

        # Phase-7: Store fill details
        if fill_details:
            self.fill_details = fill_details
            self.current_lots = fill_details.get("lots", 1)
            self.entry_premium = fill_details.get("net_premium", 0)

    def close_position(self, exit_fill_details=None):
        """
        Close position with exit details

        Args:
            exit_fill_details: dict with exit prices for PnL calculation
        """
        exit_details = {
            "entry_context": self.entry_context,
            "fill_details": self.fill_details,
            "exit_fill_details": exit_fill_details,
            "lots_closed": self.current_lots
        }

        self.is_open = False
        self.entry_context = None
        self.fill_details = None
        self.current_lots = 0
        self.entry_premium = 0

        return exit_details

    def reduce_position(self, lots_to_close, exit_fill_details=None):
        """
        Reduce position by specified lots (for PARTIAL_EXIT)

        Args:
            lots_to_close: Number of lots to close
            exit_fill_details: Fill details for closed portion

        Returns:
            dict with closed position details
        """
        if lots_to_close >= self.current_lots:
            return self.close_position(exit_fill_details)

        closed_details = {
            "lots_closed": lots_to_close,
            "lots_remaining": self.current_lots - lots_to_close,
            "exit_fill_details": exit_fill_details
        }

        self.current_lots -= lots_to_close

        return closed_details

    def get_lots(self):
        """Get current lot count"""
        return self.current_lots

    def get_fill_details(self):
        """Get entry fill details"""
        return self.fill_details

    def get_entry_premium(self):
        """Get entry premium for MTM calculation"""
        return self.entry_premium

    # ─────────────────────────────────────────
    # PHASE-7: BROKER SYNC
    # ─────────────────────────────────────────

    def sync_with_broker(self, broker_positions, option_symbols):
        """
        Reconcile local state with broker positions

        Args:
            broker_positions: list from OrderRouter.get_positions()
            option_symbols: dict with our position symbols

        Returns:
            dict with sync status and discrepancies
        """
        discrepancies = []

        # Find our positions in broker data
        our_buy_symbol = option_symbols.get("buy_symbol")
        our_sell_symbol = option_symbols.get("sell_symbol")

        broker_buy_pos = None
        broker_sell_pos = None

        for pos in broker_positions:
            if pos["symbol"] == our_buy_symbol:
                broker_buy_pos = pos
            elif pos["symbol"] == our_sell_symbol:
                broker_sell_pos = pos

        # Check for discrepancies
        if self.is_open:
            if not broker_buy_pos and not broker_sell_pos:
                discrepancies.append({
                    "type": "POSITION_MISSING",
                    "message": "Local shows open but broker has no position"
                })
        else:
            if broker_buy_pos or broker_sell_pos:
                discrepancies.append({
                    "type": "UNEXPECTED_POSITION",
                    "message": "Local shows closed but broker has position"
                })

        return {
            "synced": len(discrepancies) == 0,
            "discrepancies": discrepancies,
            "broker_buy": broker_buy_pos,
            "broker_sell": broker_sell_pos
        }

    def calculate_mtm(self, current_buy_ltp, current_sell_ltp):
        """
        Calculate Mark-to-Market PnL

        Args:
            current_buy_ltp: Current LTP of buy leg
            current_sell_ltp: Current LTP of sell leg

        Returns:
            dict with mtm_pnl, entry_value, current_value
        """
        if not self.fill_details:
            return {"mtm_pnl": 0, "error": "No fill details"}

        lot_size = 65  # NIFTY lot size

        # Entry values
        entry_buy = self.fill_details.get("leg1_fill", 0)
        entry_sell = self.fill_details.get("leg2_fill", 0)

        strategy_type = self.entry_context.get("strategy_type")

        if strategy_type == "DEBIT":
            # DEBIT: Paid (buy - sell), now worth (current_buy - current_sell)
            entry_value = (entry_buy - entry_sell) * lot_size * self.current_lots
            current_value = (current_buy_ltp - current_sell_ltp) * lot_size * self.current_lots
        else:
            # CREDIT: Received (sell - buy), now owe (current_sell - current_buy)
            entry_value = (entry_sell - entry_buy) * lot_size * self.current_lots
            current_value = (current_sell_ltp - current_buy_ltp) * lot_size * self.current_lots

        mtm_pnl = current_value - entry_value

        return {
            "mtm_pnl": round(mtm_pnl, 2),
            "entry_value": round(entry_value, 2),
            "current_value": round(current_value, 2),
            "lots": self.current_lots
        }
```

---

## 3. PnL Tracking (P0 - Critical)

### New File: decision_engine/pnl_tracker.py

```python
# decision_engine/pnl_tracker.py
# Phase-7: Real-time PnL Tracking

"""
PnL TRACKER

Responsibilities:
    1. Track realized PnL (closed trades)
    2. Track unrealized PnL (open positions MTM)
    3. Provide daily summary
    4. Feed RiskManager with actual PnL

Integration:
    - Receives fill details from ExecutionManager
    - Receives exit details from PositionTracker
    - Updates RiskManager.record_trade_result()
"""

from datetime import date, datetime
from config.settings import NIFTY_LOT_SIZE


class PnLTracker:
    """
    PnL Tracker for Real-time Profit/Loss Calculation

    Tracks both realized (closed) and unrealized (open) PnL.
    Resets daily.
    """

    def __init__(self, risk_manager=None):
        """
        Args:
            risk_manager: RiskManager instance for PnL updates
        """
        self.risk_manager = risk_manager
        self.lot_size = NIFTY_LOT_SIZE

        # Daily tracking
        self.today = date.today()
        self.realized_pnl = 0.0
        self.unrealized_pnl = 0.0
        self.trades = []

        # Current position
        self.open_trade = None

    # ─────────────────────────────────────────
    # DAILY RESET
    # ─────────────────────────────────────────

    def _check_day_reset(self):
        """Reset counters on new day"""
        if date.today() != self.today:
            self.today = date.today()
            self.realized_pnl = 0.0
            self.unrealized_pnl = 0.0
            self.trades = []
            self.open_trade = None

    # ─────────────────────────────────────────
    # ENTRY RECORDING
    # ─────────────────────────────────────────

    def record_entry(self, strategy, strategy_type, direction,
                     entry_premium, lots, strikes, fill_details):
        """
        Record trade entry

        Args:
            strategy: Strategy name
            strategy_type: DEBIT/CREDIT/NAKED
            direction: Bullish/Bearish
            entry_premium: Net premium paid/received
            lots: Number of lots
            strikes: dict with buy/sell strikes
            fill_details: Full execution details
        """
        self._check_day_reset()

        self.open_trade = {
            "trade_id": f"T_{datetime.now().strftime('%H%M%S')}",
            "strategy": strategy,
            "strategy_type": strategy_type,
            "direction": direction,
            "entry_premium": entry_premium,
            "lots": lots,
            "strikes": strikes,
            "fill_details": fill_details,
            "entry_time": datetime.now().isoformat(),
            "entry_value": self._calculate_entry_value(strategy_type, entry_premium, lots)
        }

    def _calculate_entry_value(self, strategy_type, premium, lots):
        """Calculate entry value in Rs"""
        if strategy_type == "DEBIT":
            # Paid premium
            return premium * self.lot_size * lots
        else:
            # Received premium
            return premium * self.lot_size * lots

    # ─────────────────────────────────────────
    # EXIT RECORDING
    # ─────────────────────────────────────────

    def record_exit(self, exit_premium, exit_fill_details, exit_reason):
        """
        Record trade exit and calculate realized PnL

        Args:
            exit_premium: Net premium at exit
            exit_fill_details: Exit execution details
            exit_reason: Why trade was exited

        Returns:
            dict with trade summary and PnL
        """
        self._check_day_reset()

        if not self.open_trade:
            return {"error": "No open trade to exit"}

        trade = self.open_trade
        strategy_type = trade["strategy_type"]
        entry_premium = trade["entry_premium"]
        lots = trade["lots"]

        # Calculate PnL
        if strategy_type == "DEBIT":
            # DEBIT: Profit = Exit value - Entry value
            # Entry: paid premium, Exit: received premium
            pnl = (exit_premium - entry_premium) * self.lot_size * lots
        else:
            # CREDIT: Profit = Entry value - Exit value
            # Entry: received premium, Exit: paid to close
            pnl = (entry_premium - exit_premium) * self.lot_size * lots

        # Record completed trade
        completed_trade = {
            **trade,
            "exit_premium": exit_premium,
            "exit_fill_details": exit_fill_details,
            "exit_reason": exit_reason,
            "exit_time": datetime.now().isoformat(),
            "pnl": round(pnl, 2),
            "pnl_pct": round((pnl / trade["entry_value"]) * 100, 2) if trade["entry_value"] else 0
        }

        self.trades.append(completed_trade)
        self.realized_pnl += pnl

        # Update RiskManager
        if self.risk_manager:
            self.risk_manager.record_trade_result(
                pnl=pnl,
                current_minute=datetime.now().strftime("%H:%M")
            )

        # Clear open trade
        self.open_trade = None

        return completed_trade

    def record_partial_exit(self, lots_closed, exit_premium, exit_fill_details):
        """
        Record partial exit

        Args:
            lots_closed: Number of lots closed
            exit_premium: Premium at exit
            exit_fill_details: Fill details for closed portion

        Returns:
            dict with partial exit summary
        """
        self._check_day_reset()

        if not self.open_trade:
            return {"error": "No open trade"}

        trade = self.open_trade
        strategy_type = trade["strategy_type"]
        entry_premium = trade["entry_premium"]

        # Calculate PnL for closed portion
        if strategy_type == "DEBIT":
            partial_pnl = (exit_premium - entry_premium) * self.lot_size * lots_closed
        else:
            partial_pnl = (entry_premium - exit_premium) * self.lot_size * lots_closed

        # Update realized PnL
        self.realized_pnl += partial_pnl

        # Update open trade
        self.open_trade["lots"] -= lots_closed
        self.open_trade["partial_exits"] = self.open_trade.get("partial_exits", [])
        self.open_trade["partial_exits"].append({
            "lots_closed": lots_closed,
            "exit_premium": exit_premium,
            "pnl": round(partial_pnl, 2),
            "timestamp": datetime.now().isoformat()
        })

        # Update RiskManager
        if self.risk_manager:
            self.risk_manager.record_trade_result(
                pnl=partial_pnl,
                current_minute=datetime.now().strftime("%H:%M")
            )

        return {
            "lots_closed": lots_closed,
            "lots_remaining": self.open_trade["lots"],
            "partial_pnl": round(partial_pnl, 2),
            "total_realized": round(self.realized_pnl, 2)
        }

    # ─────────────────────────────────────────
    # MTM CALCULATION
    # ─────────────────────────────────────────

    def update_mtm(self, current_buy_ltp, current_sell_ltp):
        """
        Update unrealized PnL based on current LTP

        Args:
            current_buy_ltp: Current LTP of buy leg
            current_sell_ltp: Current LTP of sell leg

        Returns:
            dict with unrealized PnL
        """
        self._check_day_reset()

        if not self.open_trade:
            self.unrealized_pnl = 0
            return {"unrealized_pnl": 0}

        trade = self.open_trade
        strategy_type = trade["strategy_type"]
        entry_premium = trade["entry_premium"]
        lots = trade["lots"]

        # Current spread value
        current_premium = abs(current_buy_ltp - current_sell_ltp)

        # Calculate unrealized PnL
        if strategy_type == "DEBIT":
            self.unrealized_pnl = (current_premium - entry_premium) * self.lot_size * lots
        else:
            self.unrealized_pnl = (entry_premium - current_premium) * self.lot_size * lots

        return {
            "unrealized_pnl": round(self.unrealized_pnl, 2),
            "entry_premium": entry_premium,
            "current_premium": current_premium
        }

    # ─────────────────────────────────────────
    # GETTERS
    # ─────────────────────────────────────────

    def get_realized_pnl(self):
        """Get today's realized PnL"""
        self._check_day_reset()
        return round(self.realized_pnl, 2)

    def get_unrealized_pnl(self):
        """Get current unrealized PnL"""
        self._check_day_reset()
        return round(self.unrealized_pnl, 2)

    def get_total_pnl(self):
        """Get total PnL (realized + unrealized)"""
        self._check_day_reset()
        return round(self.realized_pnl + self.unrealized_pnl, 2)

    def get_open_trade(self):
        """Get current open trade details"""
        return self.open_trade

    def get_trades_today(self):
        """Get all trades today"""
        self._check_day_reset()
        return self.trades

    def get_summary(self):
        """Get daily summary"""
        self._check_day_reset()

        winning_trades = [t for t in self.trades if t["pnl"] > 0]
        losing_trades = [t for t in self.trades if t["pnl"] < 0]

        return {
            "date": str(self.today),
            "total_trades": len(self.trades),
            "winning_trades": len(winning_trades),
            "losing_trades": len(losing_trades),
            "win_rate": round(len(winning_trades) / len(self.trades) * 100, 1) if self.trades else 0,
            "realized_pnl": round(self.realized_pnl, 2),
            "unrealized_pnl": round(self.unrealized_pnl, 2),
            "total_pnl": round(self.realized_pnl + self.unrealized_pnl, 2),
            "has_open_position": self.open_trade is not None
        }
```

---

## 4. Exit Actions Implementation (P1)

### Modified: main_decision.py

```python
# Exit action handling in main_decision.py - Phase-7

# Handle exit actions
if exit_result:
    exit_action = exit_result["action"]

    if exit_action == "FULL_EXIT":
        # Full exit - close entire position
        entry_context = position_tracker.get_entry_context()

        # Execute exit via ExecutionManager
        exec_result = execution_manager.execute_exit(
            strategy=entry_context["strategy"],
            strikes=entry_context["strikes"],
            direction=entry_context["direction"],
            lots=position_tracker.get_lots(),
            current_minute=completed["minute"],
            greeks=greeks
        )

        if exec_result["success"]:
            # Record in PnL tracker
            exit_premium = exec_result["net_premium"]
            pnl_result = pnl_tracker.record_exit(
                exit_premium=exit_premium,
                exit_fill_details=exec_result,
                exit_reason=exit_result["reason"]
            )

            # Log exit
            trade_logger.log_exit(
                minute=completed["minute"],
                strategy=entry_context["strategy"],
                exit_action=exit_action,
                exit_reason=exit_result["reason"],
                entry_minute=entry_context["entry_minute"],
                ltp=ltp,
                pnl=pnl_result["pnl"]
            )

            # Close position
            position_tracker.close_position(exec_result)
            position_closed = True

    elif exit_action == "PARTIAL_EXIT":
        # Partial exit - close 50% of position
        entry_context = position_tracker.get_entry_context()
        current_lots = position_tracker.get_lots()
        exit_lots = max(1, current_lots // 2)  # At least 1 lot

        exec_result = execution_manager.execute_exit(
            strategy=entry_context["strategy"],
            strikes=entry_context["strikes"],
            direction=entry_context["direction"],
            lots=exit_lots,
            current_minute=completed["minute"],
            greeks=greeks
        )

        if exec_result["success"]:
            # Record partial exit
            pnl_result = pnl_tracker.record_partial_exit(
                lots_closed=exit_lots,
                exit_premium=exec_result["net_premium"],
                exit_fill_details=exec_result
            )

            # Reduce position
            position_tracker.reduce_position(exit_lots, exec_result)

            print(f"  [PARTIAL_EXIT] Closed {exit_lots} lots, PnL: Rs {pnl_result['partial_pnl']}")

    elif exit_action == "TRAIL_TIGHTER":
        # Tighten stop loss
        entry_context = position_tracker.get_entry_context()
        direction = entry_context["direction"]

        # Calculate new stop loss
        if direction == "Bullish":
            # For bullish, SL moves up
            new_sl = ltp - (ltp * 0.005)  # 0.5% below current
        else:
            # For bearish, SL moves down
            new_sl = ltp + (ltp * 0.005)  # 0.5% above current

        stop_loss_manager.update_stop_loss(new_sl)
        print(f"  [TRAIL_TIGHTER] New SL: {new_sl:.0f}")

    elif exit_action == "CONSIDER_EXIT":
        # Log warning and continue monitoring
        print(f"  [WARNING] CONSIDER_EXIT: {exit_result['reason']}")
        print(f"  [WARNING] Score weak, manual review recommended")

    elif exit_action == "CONVERT_TO_SPREAD":
        # Add hedge leg to convert naked to spread
        entry_context = position_tracker.get_entry_context()

        # Calculate hedge strike
        current_strike = entry_context["strikes"].get("buy") or entry_context["strikes"].get("sell")

        if entry_context["direction"] == "Bullish":
            hedge_strike = current_strike + 100  # Sell OTM call
            hedge_action = "SELL"
        else:
            hedge_strike = current_strike - 100  # Sell OTM put
            hedge_action = "SELL"

        # Execute hedge leg
        exec_result = execution_manager.execute_hedge_leg(
            strike=hedge_strike,
            action=hedge_action,
            lots=position_tracker.get_lots(),
            current_minute=completed["minute"]
        )

        if exec_result["success"]:
            position_tracker.add_hedge_leg(hedge_strike, exec_result)
            print(f"  [CONVERT_TO_SPREAD] Added hedge at {hedge_strike}")
```

---

## 5. Slippage Control (P1)

### Modified: execution_manager.py

```python
# check_slippage with blocking - Phase-7

def check_slippage(self, expected_price, fill_price, action):
    """
    Check if slippage is acceptable

    Phase-7: BLOCKING ENABLED for REJECT level
    """
    if action == "BUY":
        slippage = fill_price - expected_price
    else:
        slippage = expected_price - fill_price

    if slippage <= SLIPPAGE_WARNING_PTS:
        return {
            "acceptable": True,
            "slippage_pts": slippage,
            "action": "CONTINUE",
            "message": f"Slippage OK: {slippage:.2f} pts"
        }
    elif slippage <= SLIPPAGE_LIMIT_PTS:
        return {
            "acceptable": True,
            "slippage_pts": slippage,
            "action": "MINOR_WARNING",
            "message": f"Slippage MINOR: {slippage:.2f} pts"
        }
    elif slippage <= SLIPPAGE_REJECT_PTS:
        return {
            "acceptable": True,  # Still continue but warn
            "slippage_pts": slippage,
            "action": "WARNING",
            "message": f"Slippage WARNING: {slippage:.2f} pts"
        }
    else:
        # Phase-7: NOW BLOCKS
        return {
            "acceptable": False,  # BLOCKING
            "slippage_pts": slippage,
            "action": "REJECT",
            "message": f"Slippage REJECT: {slippage:.2f} pts > {SLIPPAGE_REJECT_PTS}"
        }

# In execute_spread - check slippage before proceeding
def execute_spread(self, ...):
    # After Leg 1 fills
    leg1_result = self._execute_single_order(...)

    if leg1_result["success"]:
        slippage_check = leg1_result["slippage_info"]

        # Phase-7: Block on high slippage
        if not slippage_check["acceptable"]:
            # Cancel/exit leg 1 position
            self._emergency_exit(leg1_result)
            return {
                "success": False,
                "error": f"Leg 1 slippage too high: {slippage_check['message']}"
            }

    # Proceed with Leg 2...
```

---

## 6. Order Retry Activation (P1)

### Modified: execution_manager.py

```python
# Activate retry logic - Phase-7

def execute_spread(self, ...):
    # Execute Leg 1
    leg1_result = self._execute_single_order(
        symbol=leg1_symbol,
        token=leg1_token,
        action=leg1_action,
        qty=qty,
        order_type=order_type,
        expected_price=leg1_expected
    )

    # Phase-7: Retry on failure
    if not leg1_result["success"] and not SIMULATION_MODE:
        leg1_result = self._retry_order(
            symbol=leg1_symbol,
            token=leg1_token,
            action=leg1_action,
            qty=qty,
            expected_price=leg1_expected,
            max_retries=MAX_ORDER_RETRIES
        )

    if not leg1_result["success"]:
        return {"success": False, "error": f"Leg 1 failed after retries"}

    # Execute Leg 2 (same pattern)
    leg2_result = self._execute_single_order(...)

    if not leg2_result["success"] and not SIMULATION_MODE:
        # CRITICAL: Leg 1 filled, Leg 2 failed
        # Must complete Leg 2 or we have naked position
        leg2_result = self._retry_order(
            symbol=leg2_symbol,
            token=leg2_token,
            action=leg2_action,
            qty=qty,
            expected_price=leg2_expected,
            max_retries=MAX_ORDER_RETRIES + 2  # Extra retries for Leg 2
        )

        if not leg2_result["success"]:
            # EMERGENCY: Execute Leg 2 at MARKET
            leg2_result = self._execute_single_order(
                symbol=leg2_symbol,
                token=leg2_token,
                action=leg2_action,
                qty=qty,
                order_type="MARKET",  # Force MARKET
                expected_price=leg2_expected
            )
```

---

## 7. Margin Management (P2)

### New File: decision_engine/margin_manager.py

```python
# decision_engine/margin_manager.py
# Phase-7: Margin Management

"""
MARGIN MANAGER

Responsibilities:
    1. Check available margin from broker
    2. Calculate required margin for trade
    3. Block trades if insufficient margin
    4. Track margin utilization

NOTE:
    This is BROKER MARGIN, not risk.
    Margin is typically 10-20x higher than actual risk.
"""

from config.settings import NIFTY_LOT_SIZE


class MarginManager:
    """
    Margin Manager for Capital Checks

    Ensures sufficient margin before trade execution.
    """

    def __init__(self, order_router=None):
        """
        Args:
            order_router: OrderRouter for broker calls
        """
        self.order_router = order_router
        self.lot_size = NIFTY_LOT_SIZE

        # Margin estimates (will be fetched from broker in live)
        self.margin_per_lot = {
            "DEBIT": 15000,    # Approximate margin for DEBIT spread
            "CREDIT": 25000,   # Higher margin for CREDIT spread
            "NAKED": 100000    # Very high margin for NAKED
        }

    def get_available_margin(self):
        """
        Get available margin from broker

        Returns:
            float: Available margin in Rs
        """
        if self.order_router:
            try:
                funds = self.order_router.api.rmsLimit()
                if funds and funds.get("data"):
                    return float(funds["data"].get("availablecash", 0))
            except:
                pass

        return 0

    def calculate_required_margin(self, strategy_type, lots):
        """
        Calculate required margin for trade

        Args:
            strategy_type: DEBIT/CREDIT/NAKED
            lots: Number of lots

        Returns:
            float: Required margin in Rs
        """
        margin_per_lot = self.margin_per_lot.get(strategy_type, 50000)
        return margin_per_lot * lots

    def can_afford_trade(self, strategy_type, lots, buffer_pct=10):
        """
        Check if we can afford the trade

        Args:
            strategy_type: DEBIT/CREDIT/NAKED
            lots: Number of lots
            buffer_pct: Extra buffer percentage

        Returns:
            tuple: (can_afford: bool, reason: str)
        """
        available = self.get_available_margin()
        required = self.calculate_required_margin(strategy_type, lots)
        required_with_buffer = required * (1 + buffer_pct / 100)

        if available >= required_with_buffer:
            return True, f"Margin OK: {available:.0f} >= {required_with_buffer:.0f}"
        else:
            return False, f"Insufficient margin: {available:.0f} < {required_with_buffer:.0f}"

    def get_max_lots(self, strategy_type):
        """
        Get maximum lots we can trade

        Args:
            strategy_type: DEBIT/CREDIT/NAKED

        Returns:
            int: Maximum lots affordable
        """
        available = self.get_available_margin()
        margin_per_lot = self.margin_per_lot.get(strategy_type, 50000)

        if margin_per_lot > 0:
            return int(available / margin_per_lot)
        return 0

    def get_status(self):
        """Get margin status"""
        available = self.get_available_margin()

        return {
            "available_margin": available,
            "max_debit_lots": self.get_max_lots("DEBIT"),
            "max_credit_lots": self.get_max_lots("CREDIT"),
            "margin_estimates": self.margin_per_lot
        }
```

---

## Configuration Updates

### Modified: config/risk_config.py

```python
# config/risk_config.py
# Phase-7: Additional Configuration

# =============================================================================
# PHASE-7: LIVE TRADING SETTINGS
# =============================================================================

# Mode Switch
SIMULATION_MODE = False                # False = Live trading

# Order Execution
ORDER_TIMEOUT_SECONDS = 10             # Increased for live
LIVE_ORDER_TYPE = "LIMIT"              # Default for live orders
EMERGENCY_ORDER_TYPE = "MARKET"        # For forced fills

# Slippage (BLOCKING in Phase-7)
SLIPPAGE_BLOCKING_ENABLED = True       # Enable slippage blocking

# Retry (ACTIVE in Phase-7)
RETRY_ENABLED = True                   # Enable order retry
MAX_ORDER_RETRIES = 3
RETRY_PRICE_INCREMENT = 0.5
RETRY_DELAY_SECONDS = 2

# Leg-2 Emergency
LEG2_EMERGENCY_RETRIES = 5             # Extra retries for Leg-2
LEG2_FORCE_MARKET_AFTER = 3            # Force MARKET after 3 fails

# Position Sync
POSITION_SYNC_INTERVAL = 60            # Sync with broker every 60 seconds
POSITION_RECONCILE_ON_START = True     # Reconcile on startup

# MTM Updates
MTM_UPDATE_INTERVAL = 30               # Update MTM every 30 seconds

# =============================================================================
# MARGIN SETTINGS
# =============================================================================

MARGIN_BUFFER_PCT = 10                 # Keep 10% buffer
MIN_AVAILABLE_MARGIN = 50000           # Minimum margin to trade
```

---

## File Structure Summary

```
decision_engine/
├── execution_manager.py      # MODIFY - Real orders + retry
├── risk_manager.py           # MODIFY - Real PnL from PnLTracker
├── pnl_tracker.py            # NEW - PnL tracking
├── margin_manager.py         # NEW - Margin management
└── strategy_engine/
    └── position_tracker.py   # MODIFY - Broker sync + MTM

broker/
├── angelone.py               # EXISTS - Login, tokens
├── order_router.py           # NEW - Order placement
└── order_status.py           # NEW - Order status tracking

config/
└── risk_config.py            # MODIFY - Live mode settings

docs/
├── phase_6a_production_safety.md
├── phase_6a_execution_manager.md
└── phase_7_live_execution.md   # THIS FILE
```

---

## Implementation Priority

```
PHASE-7 IMPLEMENTATION ORDER
════════════════════════════

WEEK 1: Foundation (P0)
────────────────────────
☐ Create broker/order_router.py
☐ Create broker/order_status.py
☐ Basic order placement test
☐ Position fetch test

WEEK 2: Core Execution (P0)
────────────────────────────
☐ Modify execution_manager.py for live orders
☐ Create pnl_tracker.py
☐ Integrate PnL with RiskManager
☐ Modify position_tracker.py for broker sync

WEEK 3: Safety Features (P1)
─────────────────────────────
☐ Enable slippage blocking
☐ Activate order retry
☐ Implement PARTIAL_EXIT
☐ Test emergency scenarios

WEEK 4: Advanced Features (P1/P2)
──────────────────────────────────
☐ Implement TRAIL_TIGHTER
☐ Implement CONVERT_TO_SPREAD
☐ Create margin_manager.py
☐ Full integration testing
```

---

## Critical Safety Considerations

### 1. Simulation vs Live Switch

```python
# ALWAYS check mode before real orders
if SIMULATION_MODE:
    return self._simulate_order(...)
else:
    return self._real_order(...)
```

### 2. Leg-2 Failure Recovery

```
SCENARIO: Leg-1 fills, Leg-2 fails

DANGER: Naked position created!

RECOVERY FLOW:
    1. Retry Leg-2 with price adjustment (3 times)
    2. Force Leg-2 at MARKET (2 times)
    3. If still fails → Emergency exit Leg-1
    4. Log CRITICAL error
    5. Alert user
```

### 3. Position Reconciliation

```
BEFORE every trading decision:
    1. Fetch broker positions
    2. Compare with local state
    3. If mismatch:
        a. Log discrepancy
        b. Trust broker data
        c. Update local state
```

### 4. Network Failure Handling

```
IF order placed but no response:
    1. Wait ORDER_TIMEOUT_SECONDS
    2. Check order book for our order
    3. If found → Update status
    4. If not found → Assume not placed, retry
    5. NEVER place duplicate orders
```

### 5. Daily Startup Checklist

```
ON SYSTEM START:
    ☐ Login to broker
    ☐ Fetch and reconcile positions
    ☐ Check available margin
    ☐ Reset daily counters
    ☐ Verify token file freshness
    ☐ Test order router connection
```

---

## Testing Requirements

### Before Live Trading

| Test | Description | Pass Criteria |
|------|-------------|---------------|
| Order Place | Place and cancel test order | Order ID received |
| Order Status | Check order status | Correct status returned |
| Position Fetch | Get positions | List returned |
| Margin Check | Get available margin | Non-zero value |
| Slippage Block | High slippage order | Trade blocked |
| Retry Logic | Failed order retry | Retries executed |
| Partial Exit | Close 50% | Position reduced |
| MTM Calc | Live MTM update | Correct PnL |

---

## Summary

Phase-7 transforms the Decision Engine from simulation to live trading with:

1. **Real Order Execution** via Angel One API
2. **Live Position Tracking** with broker sync
3. **Real-time PnL** calculation (MTM + Realized)
4. **Exit Action Execution** (all 5 actions work)
5. **Slippage Blocking** (not just logging)
6. **Order Retry** activation
7. **Margin Management** (broker margin checks)

**Key Files:**
- 3 NEW files (order_router, order_status, pnl_tracker, margin_manager)
- 4 MODIFIED files (execution_manager, risk_manager, position_tracker, risk_config)

**Estimated Timeline:** 4 weeks
