# config/risk_config.py
# Phase-6A: Risk Management Configuration

"""
NIFTY RISK CONFIGURATION

All monetary values in INR.
Lot size imported from config/settings.py = 65

IMPORTANT:
    Phase-6A uses ESTIMATION-BASED risk calculation.
    Actual premium-based risk will be in Phase-7.
"""

from config.settings import NIFTY_LOT_SIZE, STRIKE_INTERVAL

# =============================================================================
# DAILY LIMITS
# =============================================================================

DAILY_MAX_LOSS = 5000                  # Stop trading if daily loss exceeds Rs 5,000
DAILY_MAX_PROFIT = 15000               # Optional: Lock profits after Rs 15,000
DAILY_MAX_TRADES = 6                   # Maximum 6 ENTRIES per day (overtrading prevention)

# =============================================================================
# PER-TRADE LIMITS
# =============================================================================

MAX_CAPITAL_PER_TRADE = 15000          # Maximum Rs 15,000 risk per single trade
MAX_LOTS_PER_TRADE = 2                 # Maximum 2 lots per trade

# =============================================================================
# STRATEGY-WISE RISK LIMITS
# =============================================================================

# Max loss allowed per strategy type (in Rs)
STRATEGY_RISK_LIMITS = {
    "DEBIT": 10000,                    # Debit spreads: Max Rs 10,000 per trade
    "CREDIT": 5000,                    # Credit spreads: Max Rs 5,000 per trade
    "NAKED": 0                         # NAKED: DISABLED by default (too risky)
}

# Allow NAKED trades?
ALLOW_NAKED = False                    # Set True only if you understand the risk

# =============================================================================
# TIME RESTRICTIONS
# =============================================================================

TRADING_START_TIME = "09:20"           # No trades before 9:20 AM
TRADING_END_TIME = "15:15"             # No new trades after 3:15 PM
CREDIT_EXIT_TIME = "14:45"             # Credit spreads must exit by 2:45 PM

# =============================================================================
# CIRCUIT BREAKERS
# =============================================================================

CONSECUTIVE_LOSS_LIMIT = 3             # Stop after 3 consecutive losses
COOLDOWN_AFTER_LOSS_MINUTES = 5        # Wait 5 min after loss before new trade

# =============================================================================
# ESTIMATION DEFAULTS (Phase-6A Only)
# =============================================================================

# Used when actual premium not available
DEFAULT_DEBIT_PREMIUM = 100            # Estimated premium for DEBIT spreads
DEFAULT_CREDIT_PREMIUM = 20            # Estimated premium for CREDIT spreads
DEFAULT_SPREAD_WIDTH = 50              # Spread width in points

# =============================================================================
# EXECUTION SETTINGS (Phase-6A: ExecutionManager)
# =============================================================================

# Order Settings
DEFAULT_ORDER_TYPE = "LIMIT"           # LIMIT / MARKET
ORDER_TIMEOUT_SECONDS = 5              # Wait time before timeout

# Slippage Settings (LOG-ONLY in Phase-6A - no blocking)
SLIPPAGE_LIMIT_PTS = 2.0               # Acceptable slippage per leg
SLIPPAGE_WARNING_PTS = 1.0             # Log warning above this
SLIPPAGE_REJECT_PTS = 5.0              # Log reject (no blocking in Phase-6A)

# Order Retry (DEFINED but NOT ACTIVATED in Phase-6A)
MAX_ORDER_RETRIES = 3                  # Retry attempts
RETRY_PRICE_INCREMENT = 0.5            # Price adjustment per retry (pts)
RETRY_DELAY_SECONDS = 3                # Wait between retries

# Spread Execution
LEG_EXECUTION_DELAY_MS = 100           # Delay between legs
LEG2_ORDER_TYPE = "MARKET"             # Always MARKET for leg-2

# =============================================================================
# SIMULATION MODE (Phase-6A)
# =============================================================================

SIMULATION_MODE = True                 # True = no real orders
SIMULATED_SLIPPAGE_MIN = 0.0           # Min simulated slippage
SIMULATED_SLIPPAGE_MAX = 1.0           # Max simulated slippage
SIMULATED_SUCCESS_RATE = 0.95          # 95% success in simulation

# Capital (STATIC in Phase-6A)
PAPER_TRADING_CAPITAL = 100000         # Static capital for simulation
