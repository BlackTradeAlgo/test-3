"""
NIFTY Data Server - Configuration
Simple, clean settings for data collection.
"""

# =============================================================================
# NIFTY INSTRUMENT
# =============================================================================

NIFTY_TOKEN = "99926000"          # NIFTY 50 Index token
NIFTY_LOT_SIZE = 65               # NIFTY lot size
NIFTY_STRIKE_INTERVAL = 50        # Strike price interval
NIFTY_NUM_STRIKES = 15            # ATM ± 15 strikes

# Backward compatibility (existing code uses these)
STRIKE_INTERVAL = NIFTY_STRIKE_INTERVAL
NUM_STRIKES = NIFTY_NUM_STRIKES

# =============================================================================
# SENSEX INSTRUMENT
# =============================================================================

SENSEX_TOKEN = "99919000"         # SENSEX Index token (BSE)
SENSEX_LOT_SIZE = 20              # SENSEX lot size
SENSEX_STRIKE_INTERVAL = 100      # Strike price interval
SENSEX_NUM_STRIKES = 10           # ATM ± 10 strikes (less liquid)

# =============================================================================
# SERVER
# =============================================================================

SERVER_PORT = 1212
DATA_SERVER_URL = f"http://127.0.0.1:{SERVER_PORT}"

# =============================================================================
# IV FETCH (Parallel for Multi-Expiry)
# =============================================================================

GREEKS_FETCH_INTERVAL = 1.5       # Legacy - kept for backward compatibility
IV_FETCH_INTERVAL = 3             # Seconds between parallel IV fetch cycles
IV_FETCH_TIMEOUT = 5              # Timeout per individual IV API call (seconds)

# =============================================================================
# GREEKS CALCULATION (Black-Scholes)
# =============================================================================

RISK_FREE_RATE = 0.065            # 6.5% (RBI repo rate approx)
EXPIRY_TIME_HOUR = 15             # Expiry at 3:30 PM
EXPIRY_TIME_MINUTE = 30

# =============================================================================
# TOKEN FILE
# =============================================================================

TOKEN_FILE_PATH = "/Users/harsh/Desktop/test 3/angelone_tokens.json"
TOKEN_DOWNLOAD_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
TOKEN_MAX_AGE_HOURS = 12          # Refresh if older than 12 hours

# =============================================================================
# DATA STORAGE
# =============================================================================

DATA_BASE_PATH = "/Users/harsh/Desktop/test 3/data"

# =============================================================================
# MINUTE DATA LOGGING (for Backtesting)
# =============================================================================

SAVE_MINUTE_DATA = True                # Enable/disable minute-by-minute data saving
MINUTE_DATA_PATH = "/Users/harsh/Desktop/test 3/data/market_data"
