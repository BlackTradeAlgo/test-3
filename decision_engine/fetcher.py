# decision_engine/fetcher.py

import requests

BASE_URL = "http://127.0.0.1:1212"
TIMEOUT = 0.5  # 500ms timeout


def _safe_get(endpoint, default=None):
    """
    Safe GET request with timeout and error handling

    RULE: Fetcher will NEVER crash.
    Max case: returns empty dict/default.

    Args:
        endpoint: API endpoint (e.g., "futures")
        default: Default value to return on error

    Returns:
        JSON response or default value
    """
    if default is None:
        default = {}

    try:
        response = requests.get(f"{BASE_URL}/{endpoint}", timeout=TIMEOUT)

        if response.status_code != 200:
            return default

        return response.json()

    except requests.exceptions.Timeout:
        return default
    except requests.exceptions.ConnectionError:
        return default
    except requests.exceptions.RequestException:
        return default
    except ValueError:  # JSON decode error
        return default
    except Exception:
        return default


def fetch_futures():
    """Fetch futures data from data server"""
    return _safe_get("futures", {})


def fetch_greeks():
    """Fetch greeks data from data server"""
    raw = _safe_get("greeks", {})

    # Defensive parsing - don't assume "data" key exists
    data = raw.get("data", {})

    if not isinstance(data, dict):
        return {}

    # Convert string keys to integer keys
    try:
        return {int(k): v for k, v in data.items()}
    except (ValueError, TypeError):
        return {}


def fetch_meta():
    """Fetch meta data (expiry, atm_strike, strikes)"""
    return _safe_get("meta", {})


def fetch_options():
    """Fetch options data (OI, LTP, etc.) - used for GEX calculation"""
    raw = _safe_get("options", {})

    if not isinstance(raw, dict):
        return {}

    # Convert string keys to integer keys
    try:
        return {int(k): v for k, v in raw.items()}
    except (ValueError, TypeError):
        return {}


def fetch_spot():
    """
    Fetch NIFTY 50 SPOT price from data server

    Returns:
        dict with ltp, change, change_pct or empty dict on error
    """
    return _safe_get("spot", {})
