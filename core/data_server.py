"""
NIFTY Data Server - Clean Version
- WebSocket for real-time data (LTP, OI, Volume, Bid/Ask)
- REST API for Greeks (Delta, Gamma, Theta, Vega, IV)
- Data organized by strike (not by token)
"""

import json
import threading
import time
import logging
import os
from datetime import datetime
import websocket
from flask import Flask, jsonify
from flask_cors import CORS


# =============================================================================
# LOGGING SETUP
# =============================================================================

def setup_logging():
    """Setup logging to console and file with timestamps"""
    # Create logs folder
    log_dir = "/Users/harsh/Desktop/test 3/logs"
    os.makedirs(log_dir, exist_ok=True)

    # Log file name with date
    log_file = os.path.join(log_dir, f"server_{datetime.now().strftime('%Y-%m-%d')}.log")

    # Create logger
    logger = logging.getLogger("DataServer")
    logger.setLevel(logging.INFO)

    # Clear existing handlers
    logger.handlers.clear()

    # Format: [HH:MM:SS] message
    formatter = logging.Formatter('[%(asctime)s] %(message)s', datefmt='%H:%M:%S')

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # File handler
    file_handler = logging.FileHandler(log_file)
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger

# Initialize logger
logger = setup_logging()

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError

from config.settings import (
    # NIFTY
    NIFTY_TOKEN,
    NIFTY_LOT_SIZE,
    NIFTY_STRIKE_INTERVAL,
    NIFTY_NUM_STRIKES,
    STRIKE_INTERVAL,
    NUM_STRIKES,
    # SENSEX
    SENSEX_TOKEN,
    SENSEX_LOT_SIZE,
    SENSEX_STRIKE_INTERVAL,
    SENSEX_NUM_STRIKES,
    # Server
    SERVER_PORT,
    # IV Fetch
    IV_FETCH_INTERVAL,
    IV_FETCH_TIMEOUT,
    # Greeks
    GREEKS_FETCH_INTERVAL,
    RISK_FREE_RATE
)

from greeks.calculator import calculate_all_greeks, calculate_iv_from_price

from broker.angelone import (
    CREDENTIALS,
    login,
    load_tokens_with_refresh,
    # NIFTY functions
    get_current_expiry,
    get_nearest_futures_token,
    get_nifty_spot,
    calculate_atm_strike,
    load_option_tokens,
    get_nifty_expiries,
    # SENSEX functions
    get_sensex_spot,
    calculate_atm_strike_sensex,
    get_sensex_expiries,
    get_sensex_futures_token,
    load_sensex_option_tokens,
    # Packet parsing
    parse_snapquote_packet,
    parse_ltp_packet
)


# =============================================================================
# DATA STORE (Multi-Index Multi-Expiry Structure)
# =============================================================================

def create_spot_store():
    """Create spot data structure"""
    return {
        'ltp': 0, 'open': 0, 'high': 0, 'low': 0, 'close': 0, 'last_update': ''
    }

def create_futures_store():
    """Create futures data structure"""
    return {
        'token': '', 'symbol': '', 'ltp': 0, 'open': 0, 'high': 0, 'low': 0, 'close': 0,
        'oi': 0, 'volume': 0, 'ltq': 0, 'total_buy_qty': 0, 'total_sell_qty': 0,
        'best_bids': [], 'best_asks': [], 'bid_qty': [], 'ask_qty': [], 'last_update': ''
    }

def create_expiry_store():
    """Create expiry-specific data structure (options, greeks, meta)"""
    return {
        'options': {},    # strike -> {'CE': {...}, 'PE': {...}}
        'greeks': {},     # strike -> {'CE': {...}, 'PE': {...}}
        'meta': {'expiry': '', 'atm_strike': 0, 'strikes': []}
    }

data_store = {
    'NIFTY': {
        'spot': create_spot_store(),
        'CURRENT': {
            'futures': create_futures_store(),
            'options': {},
            'greeks': {},
            'meta': {'expiry': '', 'atm_strike': 0, 'strikes': []}
        },
        'NEXT': {
            'options': {},
            'greeks': {},
            'meta': {'expiry': '', 'atm_strike': 0, 'strikes': []}
        }
    },
    'SENSEX': {
        'spot': create_spot_store(),
        'CURRENT': {
            'futures': create_futures_store(),
            'options': {},
            'greeks': {},
            'meta': {'expiry': '', 'atm_strike': 0, 'strikes': []}
        },
        'NEXT': {
            'options': {},
            'greeks': {},
            'meta': {'expiry': '', 'atm_strike': 0, 'strikes': []}
        }
    },
    'status': {
        'connected': False,
        'last_tick': '',
        'tick_count': 0,
        'iv_fetch_count': 0,
        'iv_last_update': ''
    }
}

# Token to Strike/Type/Index/Expiry mapping
# token -> {'index': 'NIFTY'/'SENSEX', 'expiry_type': 'CURRENT'/'NEXT', 'strike': xxx, 'type': 'CE'/'PE'}
token_map = {}

# Special token mapping for spot and futures
# token -> {'index': 'NIFTY'/'SENSEX', 'data_type': 'spot'/'futures'}
special_token_map = {}

# IV Store (Parallel fetch for all 4 expiries)
iv_store = {
    'NIFTY_CURRENT': {},     # strike -> {'CE': iv, 'PE': iv}
    'NIFTY_NEXT': {},
    'SENSEX_CURRENT': {},
    'SENSEX_NEXT': {}
}

# Expiries store (for IV fetch)
expiries_store = {
    'NIFTY_CURRENT': None,
    'NIFTY_NEXT': None,
    'SENSEX_CURRENT': None,
    'SENSEX_NEXT': None
}

# IV fetch thread control
_iv_thread_running = False


# =============================================================================
# IV FETCH (Parallel for All 4 Expiries)
# =============================================================================

def fetch_single_iv(smart_api_obj, instrument_name, expiry):
    """
    Fetch IV for a single instrument/expiry combination.
    Called in parallel by ThreadPoolExecutor.
    """
    if smart_api_obj is None or not expiry:
        return None

    payload = {
        "name": instrument_name,
        "expirydate": expiry.upper()
    }

    try:
        response = smart_api_obj.optionGreek(payload)

        if response and response.get("status") and response.get("data"):
            return parse_iv_response(response["data"])
        return None

    except Exception as e:
        return None


def parse_iv_response(data):
    """
    Parse IV from API response.
    Apply Put-Call Parity for IV=0 (deep ITM options).
    Same logic as before, used for all indices.
    """
    iv_data = {}

    for item in data:
        try:
            strike = int(float(item.get("strikePrice", 0)))
            opt_type = item.get("optionType", "")

            if strike == 0 or opt_type not in ["CE", "PE"]:
                continue

            if strike not in iv_data:
                iv_data[strike] = {"CE": 0, "PE": 0}

            iv_data[strike][opt_type] = float(item.get("impliedVolatility", 0))

        except (ValueError, TypeError):
            continue

    # Apply Put-Call Parity for IV=0 (deep ITM)
    for strike, opts in iv_data.items():
        ce_iv = opts.get("CE", 0)
        pe_iv = opts.get("PE", 0)

        if ce_iv == 0 and pe_iv > 0:
            iv_data[strike]["CE"] = pe_iv
        if pe_iv == 0 and ce_iv > 0:
            iv_data[strike]["PE"] = ce_iv

    return iv_data


def calculate_sensex_iv_locally(expiry_type):
    """
    Calculate IV for SENSEX locally using option prices from WebSocket.
    Used because Angel One API doesn't provide IV for BSE F&O.

    Args:
        expiry_type: 'CURRENT' or 'NEXT'

    Returns:
        Dictionary of strike -> {'CE': iv, 'PE': iv}
    """
    global data_store

    spot = data_store['SENSEX']['spot']['ltp']
    if spot <= 0:
        return {}

    expiry = data_store['SENSEX'][expiry_type]['meta'].get('expiry', '')
    if not expiry:
        return {}

    strikes = data_store['SENSEX'][expiry_type]['meta'].get('strikes', [])
    options = data_store['SENSEX'][expiry_type]['options']

    iv_data = {}

    for strike in strikes:
        if strike not in options:
            continue

        iv_data[strike] = {'CE': 0, 'PE': 0}

        for opt_type in ['CE', 'PE']:
            opt_data = options[strike].get(opt_type, {})
            ltp = opt_data.get('ltp', 0)

            if ltp > 0:
                iv = calculate_iv_from_price(
                    option_price=ltp,
                    spot=spot,
                    strike=strike,
                    expiry=expiry,
                    option_type=opt_type,
                    risk_free_rate=RISK_FREE_RATE
                )
                iv_data[strike][opt_type] = iv

    # Apply Put-Call Parity for IV=0 (deep ITM)
    for strike, opts in iv_data.items():
        ce_iv = opts.get("CE", 0)
        pe_iv = opts.get("PE", 0)

        if ce_iv == 0 and pe_iv > 0:
            iv_data[strike]["CE"] = pe_iv
        if pe_iv == 0 and ce_iv > 0:
            iv_data[strike]["PE"] = ce_iv

    return iv_data


def fetch_all_iv_parallel(smart_api_obj):
    """
    Fetch IV for all 4 expiries in PARALLEL using ThreadPoolExecutor.
    Each call has individual timeout (IV_FETCH_TIMEOUT seconds).
    Fast calls are not blocked by slow ones.
    """
    global iv_store, expiries_store

    results = {}

    with ThreadPoolExecutor(max_workers=4) as executor:
        # Submit all 4 tasks in parallel
        futures = {
            'NIFTY_CURRENT': executor.submit(fetch_single_iv, smart_api_obj, "NIFTY", expiries_store.get('NIFTY_CURRENT')),
            'NIFTY_NEXT': executor.submit(fetch_single_iv, smart_api_obj, "NIFTY", expiries_store.get('NIFTY_NEXT')),
            'SENSEX_CURRENT': executor.submit(fetch_single_iv, smart_api_obj, "SENSEX", expiries_store.get('SENSEX_CURRENT')),
            'SENSEX_NEXT': executor.submit(fetch_single_iv, smart_api_obj, "SENSEX", expiries_store.get('SENSEX_NEXT')),
        }

        # Collect results with individual timeout
        for key, future in futures.items():
            try:
                result = future.result(timeout=IV_FETCH_TIMEOUT)
                if result:
                    iv_store[key] = result
                    results[key] = len(result)
                else:
                    results[key] = 'no_data'
            except FuturesTimeoutError:
                logger.warning(f"[IV Fetch] {key} timed out ({IV_FETCH_TIMEOUT}s)")
                results[key] = 'timeout'
            except Exception as e:
                logger.error(f"[IV Fetch] {key} error: {e}")
                results[key] = 'error'

    return results


def fetch_nifty_iv_parallel(smart_api_obj):
    """
    Fetch IV for NIFTY only (API supports NIFTY).
    SENSEX IV is calculated locally from option prices.
    """
    global iv_store, expiries_store

    results = {}

    with ThreadPoolExecutor(max_workers=2) as executor:
        # Only NIFTY from API
        futures = {
            'NIFTY_CURRENT': executor.submit(fetch_single_iv, smart_api_obj, "NIFTY", expiries_store.get('NIFTY_CURRENT')),
            'NIFTY_NEXT': executor.submit(fetch_single_iv, smart_api_obj, "NIFTY", expiries_store.get('NIFTY_NEXT')),
        }

        for key, future in futures.items():
            try:
                result = future.result(timeout=IV_FETCH_TIMEOUT)
                if result:
                    iv_store[key] = result
                    results[key] = len(result)
                else:
                    results[key] = 'no_data'
            except FuturesTimeoutError:
                logger.warning(f"[IV Fetch] {key} timed out ({IV_FETCH_TIMEOUT}s)")
                results[key] = 'timeout'
            except Exception as e:
                logger.error(f"[IV Fetch] {key} error: {e}")
                results[key] = 'error'

    return results


def iv_fetch_thread(smart_api_obj):
    """
    Background thread to fetch/calculate IV for all 4 expiries periodically.
    - NIFTY: Fetch from Angel One API (API supports NSE F&O)
    - SENSEX: Calculate locally from option prices (API doesn't support BSE F&O)
    """
    global _iv_thread_running, data_store, iv_store

    _iv_thread_running = True
    consecutive_errors = 0

    logger.info(f"[IV Fetch] Thread started - Every {IV_FETCH_INTERVAL}s")
    logger.info(f"[IV Fetch] NIFTY: API fetch ({expiries_store.get('NIFTY_CURRENT')}/{expiries_store.get('NIFTY_NEXT')})")
    logger.info(f"[IV Fetch] SENSEX: Local calculation ({expiries_store.get('SENSEX_CURRENT')}/{expiries_store.get('SENSEX_NEXT')})")

    while _iv_thread_running:
        try:
            results = {}

            # NIFTY: Fetch from API
            nifty_results = fetch_nifty_iv_parallel(smart_api_obj)
            results.update(nifty_results)

            # SENSEX: Calculate locally from option prices
            sensex_current_iv = calculate_sensex_iv_locally('CURRENT')
            if sensex_current_iv:
                iv_store['SENSEX_CURRENT'] = sensex_current_iv
                results['SENSEX_CURRENT'] = len(sensex_current_iv)
            else:
                results['SENSEX_CURRENT'] = 'no_data'

            sensex_next_iv = calculate_sensex_iv_locally('NEXT')
            if sensex_next_iv:
                iv_store['SENSEX_NEXT'] = sensex_next_iv
                results['SENSEX_NEXT'] = len(sensex_next_iv)
            else:
                results['SENSEX_NEXT'] = 'no_data'

            # Check if at least one succeeded
            success_count = sum(1 for v in results.values() if isinstance(v, int))

            if success_count > 0:
                if consecutive_errors > 0:
                    logger.info("[IV Fetch] Resumed - Market data available")
                consecutive_errors = 0

                data_store['status']['iv_fetch_count'] += 1
                data_store['status']['iv_last_update'] = datetime.now().strftime("%H:%M:%S")

                # Log every 20 fetches
                if data_store['status']['iv_fetch_count'] % 20 == 0:
                    logger.info(f"[IV Fetch] Results: {results}")

                time.sleep(IV_FETCH_INTERVAL)
            else:
                consecutive_errors += 1

                if consecutive_errors == 1:
                    logger.warning(f"[IV Fetch] No data - Market may be closed. Results: {results}")

                wait_time = min(30 * consecutive_errors, 60)
                time.sleep(wait_time)

        except Exception as e:
            consecutive_errors += 1
            if consecutive_errors == 1:
                logger.error(f"[IV Fetch] Error: {e}")
            time.sleep(30)

    logger.info("[IV Fetch] Thread stopped")


def stop_iv_thread():
    """Stop the IV fetch thread"""
    global _iv_thread_running
    _iv_thread_running = False


# =============================================================================
# GREEKS CALCULATION (On Every Tick - Multi-Index Support)
# =============================================================================

def recalculate_all_greeks_for_index(index, expiry_type):
    """
    Recalculate Greeks for ALL strikes of a specific index/expiry.
    Called when spot price changes.
    index: 'NIFTY' or 'SENSEX'
    expiry_type: 'CURRENT' or 'NEXT'
    """
    global data_store, iv_store

    spot = data_store[index]['spot']['ltp']
    if spot <= 0:
        return

    expiry = data_store[index][expiry_type]['meta'].get('expiry', '')
    if not expiry:
        return

    strikes = data_store[index][expiry_type]['meta'].get('strikes', [])
    iv_key = f"{index}_{expiry_type}"

    if iv_key not in iv_store:
        return

    for strike in strikes:
        if strike not in iv_store[iv_key]:
            continue

        for opt_type in ['CE', 'PE']:
            iv = iv_store[iv_key][strike].get(opt_type, 0)
            if iv <= 0:
                continue

            greeks = calculate_all_greeks(
                spot=spot,
                strike=strike,
                expiry=expiry,
                iv=iv,
                option_type=opt_type,
                risk_free_rate=RISK_FREE_RATE
            )

            if strike not in data_store[index][expiry_type]['greeks']:
                data_store[index][expiry_type]['greeks'][strike] = {'CE': {}, 'PE': {}}

            data_store[index][expiry_type]['greeks'][strike][opt_type] = {
                'delta': greeks['delta'],
                'gamma': greeks['gamma'],
                'theta': greeks['theta'],
                'vega': greeks['vega'],
                'iv': iv
            }


def recalculate_greeks_for_strike(index, expiry_type, strike):
    """
    Recalculate Greeks for a specific strike.
    Called when option tick arrives.
    """
    global data_store, iv_store

    spot = data_store[index]['spot']['ltp']
    if spot <= 0:
        return

    expiry = data_store[index][expiry_type]['meta'].get('expiry', '')
    if not expiry:
        return

    iv_key = f"{index}_{expiry_type}"

    if iv_key not in iv_store or strike not in iv_store[iv_key]:
        return

    for opt_type in ['CE', 'PE']:
        iv = iv_store[iv_key][strike].get(opt_type, 0)
        if iv <= 0:
            continue

        greeks = calculate_all_greeks(
            spot=spot,
            strike=strike,
            expiry=expiry,
            iv=iv,
            option_type=opt_type,
            risk_free_rate=RISK_FREE_RATE
        )

        if strike not in data_store[index][expiry_type]['greeks']:
            data_store[index][expiry_type]['greeks'][strike] = {'CE': {}, 'PE': {}}

        data_store[index][expiry_type]['greeks'][strike][opt_type] = {
            'delta': greeks['delta'],
            'gamma': greeks['gamma'],
            'theta': greeks['theta'],
            'vega': greeks['vega'],
            'iv': iv
        }


def recalculate_all_greeks_for_spot(index):
    """
    Recalculate Greeks for all expiries when spot changes.
    Called when NIFTY or SENSEX spot tick arrives.
    """
    recalculate_all_greeks_for_index(index, 'CURRENT')
    recalculate_all_greeks_for_index(index, 'NEXT')


# =============================================================================
# WEBSOCKET DATA PROCESSING (Multi-Index Support)
# =============================================================================

def update_spot_data(index, parsed, timestamp):
    """Update spot data for an index"""
    global data_store

    spot = data_store[index]['spot']

    if parsed.get('ltp', 0) > 0:
        spot['ltp'] = parsed['ltp']
    if parsed.get('open', 0) > 0:
        spot['open'] = parsed['open']
    if parsed.get('high', 0) > 0:
        spot['high'] = parsed['high']
    if parsed.get('low', 0) > 0:
        spot['low'] = parsed['low']
    if parsed.get('close', 0) > 0:
        spot['close'] = parsed['close']
    spot['last_update'] = timestamp

    # Recalculate ALL Greeks for this index when spot changes
    recalculate_all_greeks_for_spot(index)


def update_futures_data(index, parsed, timestamp):
    """Update futures data for an index"""
    global data_store

    futures = data_store[index]['CURRENT']['futures']

    if parsed.get('ltp', 0) > 0:
        futures['ltp'] = parsed['ltp']
    if parsed.get('open', 0) > 0:
        futures['open'] = parsed['open']
    if parsed.get('high', 0) > 0:
        futures['high'] = parsed['high']
    if parsed.get('low', 0) > 0:
        futures['low'] = parsed['low']
    if parsed.get('close', 0) > 0:
        futures['close'] = parsed['close']
    if parsed.get('oi', 0) > 0:
        futures['oi'] = parsed['oi']
    if parsed.get('volume', 0) > 0:
        futures['volume'] = parsed['volume']
    if parsed.get('ltq', 0) > 0:
        futures['ltq'] = parsed['ltq']
    if parsed.get('total_buy_qty', 0) > 0:
        futures['total_buy_qty'] = parsed['total_buy_qty']
    if parsed.get('total_sell_qty', 0) > 0:
        futures['total_sell_qty'] = parsed['total_sell_qty']

    # Depth
    if parsed.get('best_bids'):
        futures['best_bids'] = parsed['best_bids']
        futures['best_asks'] = parsed['best_asks']
        futures['bid_qty'] = parsed['bid_qty']
        futures['ask_qty'] = parsed['ask_qty']

    futures['last_update'] = timestamp


def update_option_data(index, expiry_type, strike, opt_type, parsed, timestamp):
    """Update option data for a specific strike"""
    global data_store

    options = data_store[index][expiry_type]['options']

    if strike not in options:
        options[strike] = {
            'CE': {'ltp': 0, 'oi': 0, 'volume': 0, 'open': 0, 'high': 0, 'low': 0, 'close': 0, 'last_update': ''},
            'PE': {'ltp': 0, 'oi': 0, 'volume': 0, 'open': 0, 'high': 0, 'low': 0, 'close': 0, 'last_update': ''}
        }

    opt = options[strike][opt_type]

    if parsed.get('ltp', 0) > 0:
        opt['ltp'] = parsed['ltp']
    if parsed.get('oi', 0) > 0:
        opt['oi'] = parsed['oi']
    if parsed.get('volume', 0) > 0:
        opt['volume'] = parsed['volume']
    if parsed.get('open', 0) > 0:
        opt['open'] = parsed['open']
    if parsed.get('high', 0) > 0:
        opt['high'] = parsed['high']
    if parsed.get('low', 0) > 0:
        opt['low'] = parsed['low']
    if parsed.get('close', 0) > 0:
        opt['close'] = parsed['close']
    opt['last_update'] = timestamp

    # Recalculate Greeks for this strike
    recalculate_greeks_for_strike(index, expiry_type, strike)


def update_data_store(parsed):
    """Update data store with parsed WebSocket tick (Multi-Index Support)"""
    global data_store, special_token_map, token_map

    token = parsed.get('token', '')
    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]

    data_store['status']['tick_count'] += 1
    data_store['status']['last_tick'] = timestamp

    # Check special tokens (spot and futures)
    if token in special_token_map:
        info = special_token_map[token]
        index = info['index']
        data_type = info['data_type']

        if data_type == 'spot':
            update_spot_data(index, parsed, timestamp)
        elif data_type == 'futures':
            update_futures_data(index, parsed, timestamp)

    # Check option tokens
    elif token in token_map:
        info = token_map[token]
        index = info['index']
        expiry_type = info['expiry_type']
        strike = info['strike']
        opt_type = info['type']

        update_option_data(index, expiry_type, strike, opt_type, parsed, timestamp)


def start_websocket(feed_token, nfo_tokens, bfo_tokens, nse_spot_tokens, bse_spot_tokens):
    """
    Start Angel One WebSocket connection.
    Multi-Index Support: Subscribe to NSE, BSE, NFO, and BFO tokens.
    """
    global data_store

    def on_message(ws, message):
        parsed = parse_snapquote_packet(message)
        if not parsed:
            parsed = parse_ltp_packet(message)
        if parsed:
            update_data_store(parsed)

    def on_error(ws, error):
        data_store['status']['connected'] = False
        if 'Connection closed' not in str(error):
            logger.error(f"[WS] Error: {error}")

    def on_close(ws, code, msg):
        data_store['status']['connected'] = False
        logger.warning("[WS] Closed")

    def on_open(ws):
        data_store['status']['connected'] = True
        logger.info("[WS] Connected!")

        # Subscribe to NFO tokens (NIFTY Options + Futures)
        if nfo_tokens:
            subscribe_nfo = {
                'correlationID': 'nfo_sub',
                'action': 1,
                'params': {
                    'mode': 3,  # SnapQuote
                    'tokenList': [{'exchangeType': 2, 'tokens': nfo_tokens}]
                }
            }
            ws.send(json.dumps(subscribe_nfo))
            logger.info(f"[WS] Subscribed {len(nfo_tokens)} NFO tokens (NIFTY)")

        # Subscribe to BFO tokens (SENSEX Options + Futures)
        if bfo_tokens:
            subscribe_bfo = {
                'correlationID': 'bfo_sub',
                'action': 1,
                'params': {
                    'mode': 3,  # SnapQuote
                    'tokenList': [{'exchangeType': 4, 'tokens': bfo_tokens}]  # BFO = 4
                }
            }
            ws.send(json.dumps(subscribe_bfo))
            logger.info(f"[WS] Subscribed {len(bfo_tokens)} BFO tokens (SENSEX)")

        # Subscribe to NSE spot tokens (NIFTY)
        if nse_spot_tokens:
            subscribe_nse = {
                'correlationID': 'nse_spot_sub',
                'action': 1,
                'params': {
                    'mode': 1,  # LTP
                    'tokenList': [{'exchangeType': 1, 'tokens': nse_spot_tokens}]
                }
            }
            ws.send(json.dumps(subscribe_nse))
            logger.info(f"[WS] Subscribed NIFTY Spot")

        # Subscribe to BSE spot tokens (SENSEX)
        if bse_spot_tokens:
            subscribe_bse = {
                'correlationID': 'bse_spot_sub',
                'action': 1,
                'params': {
                    'mode': 1,  # LTP
                    'tokenList': [{'exchangeType': 3, 'tokens': bse_spot_tokens}]  # BSE = 3
                }
            }
            ws.send(json.dumps(subscribe_bse))
            logger.info(f"[WS] Subscribed SENSEX Spot")

    ws_url = f"wss://smartapisocket.angelone.in/smart-stream?clientCode={CREDENTIALS['client_id']}&feedToken={feed_token}&apiKey={CREDENTIALS['api_key']}"

    while True:
        try:
            # Create fresh WebSocket on each connection attempt
            ws = websocket.WebSocketApp(
                ws_url,
                on_open=on_open,
                on_message=on_message,
                on_error=on_error,
                on_close=on_close
            )
            ws.run_forever()
        except Exception as e:
            logger.error(f"[WS] Exception: {e}")

        data_store['status']['connected'] = False
        logger.info("[WS] Reconnecting in 5s...")
        time.sleep(5)


# =============================================================================
# FLASK REST API (Multi-Index with Backward Compatibility)
# =============================================================================

app = Flask(__name__)
CORS(app)


# -----------------------------------------------------------------------------
# BACKWARD COMPATIBLE ENDPOINTS (Return NIFTY CURRENT - Same as before)
# main_decision.py uses these - DO NOT CHANGE RESPONSE FORMAT
# -----------------------------------------------------------------------------

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        'status': 'ok',
        'connected': data_store['status']['connected'],
        'tick_count': data_store['status']['tick_count']
    })


@app.route('/spot', methods=['GET'])
def get_spot():
    """BACKWARD COMPATIBLE: Returns NIFTY spot"""
    return jsonify(data_store['NIFTY']['spot'])


@app.route('/futures', methods=['GET'])
def get_futures():
    """BACKWARD COMPATIBLE: Returns NIFTY CURRENT futures"""
    return jsonify(data_store['NIFTY']['CURRENT']['futures'])


@app.route('/options', methods=['GET'])
def get_options():
    """BACKWARD COMPATIBLE: Returns NIFTY CURRENT options"""
    return jsonify(data_store['NIFTY']['CURRENT']['options'])


@app.route('/options/<int:strike>', methods=['GET'])
def get_option_by_strike(strike):
    """BACKWARD COMPATIBLE: Returns NIFTY CURRENT option for strike"""
    return jsonify(data_store['NIFTY']['CURRENT']['options'].get(strike, {}))


@app.route('/greeks', methods=['GET'])
def get_greeks():
    """BACKWARD COMPATIBLE: Returns NIFTY CURRENT Greeks"""
    return jsonify({
        'data': data_store['NIFTY']['CURRENT']['greeks'],
        'last_update': data_store['status']['iv_last_update'],
        'fetch_count': data_store['status']['iv_fetch_count']
    })


@app.route('/greeks/<int:strike>', methods=['GET'])
def get_greeks_by_strike(strike):
    """BACKWARD COMPATIBLE: Returns NIFTY CURRENT Greeks for strike"""
    return jsonify(data_store['NIFTY']['CURRENT']['greeks'].get(strike, {}))


@app.route('/tick', methods=['GET'])
def get_tick():
    """BACKWARD COMPATIBLE: Returns NIFTY CURRENT futures (for order flow)"""
    return jsonify(data_store['NIFTY']['CURRENT']['futures'])


@app.route('/meta', methods=['GET'])
def get_meta():
    """BACKWARD COMPATIBLE: Returns NIFTY CURRENT meta"""
    return jsonify(data_store['NIFTY']['CURRENT']['meta'])


# -----------------------------------------------------------------------------
# NEW MULTI-INDEX ENDPOINTS
# -----------------------------------------------------------------------------

# NIFTY Endpoints
@app.route('/nifty/spot', methods=['GET'])
def get_nifty_spot_endpoint():
    return jsonify(data_store['NIFTY']['spot'])


@app.route('/nifty/current/futures', methods=['GET'])
def get_nifty_current_futures():
    return jsonify(data_store['NIFTY']['CURRENT']['futures'])


@app.route('/nifty/current/options', methods=['GET'])
def get_nifty_current_options():
    return jsonify(data_store['NIFTY']['CURRENT']['options'])


@app.route('/nifty/current/options/<int:strike>', methods=['GET'])
def get_nifty_current_option_strike(strike):
    return jsonify(data_store['NIFTY']['CURRENT']['options'].get(strike, {}))


@app.route('/nifty/current/greeks', methods=['GET'])
def get_nifty_current_greeks():
    return jsonify({
        'data': data_store['NIFTY']['CURRENT']['greeks'],
        'expiry': data_store['NIFTY']['CURRENT']['meta']['expiry'],
        'atm_strike': data_store['NIFTY']['CURRENT']['meta']['atm_strike']
    })


@app.route('/nifty/current/meta', methods=['GET'])
def get_nifty_current_meta():
    return jsonify(data_store['NIFTY']['CURRENT']['meta'])


@app.route('/nifty/next/options', methods=['GET'])
def get_nifty_next_options():
    return jsonify(data_store['NIFTY']['NEXT']['options'])


@app.route('/nifty/next/options/<int:strike>', methods=['GET'])
def get_nifty_next_option_strike(strike):
    return jsonify(data_store['NIFTY']['NEXT']['options'].get(strike, {}))


@app.route('/nifty/next/greeks', methods=['GET'])
def get_nifty_next_greeks():
    return jsonify({
        'data': data_store['NIFTY']['NEXT']['greeks'],
        'expiry': data_store['NIFTY']['NEXT']['meta']['expiry'],
        'atm_strike': data_store['NIFTY']['NEXT']['meta']['atm_strike']
    })


@app.route('/nifty/next/meta', methods=['GET'])
def get_nifty_next_meta():
    return jsonify(data_store['NIFTY']['NEXT']['meta'])


# SENSEX Endpoints
@app.route('/sensex/spot', methods=['GET'])
def get_sensex_spot_endpoint():
    return jsonify(data_store['SENSEX']['spot'])


@app.route('/sensex/current/futures', methods=['GET'])
def get_sensex_current_futures():
    return jsonify(data_store['SENSEX']['CURRENT']['futures'])


@app.route('/sensex/current/options', methods=['GET'])
def get_sensex_current_options():
    return jsonify(data_store['SENSEX']['CURRENT']['options'])


@app.route('/sensex/current/options/<int:strike>', methods=['GET'])
def get_sensex_current_option_strike(strike):
    return jsonify(data_store['SENSEX']['CURRENT']['options'].get(strike, {}))


@app.route('/sensex/current/greeks', methods=['GET'])
def get_sensex_current_greeks():
    return jsonify({
        'data': data_store['SENSEX']['CURRENT']['greeks'],
        'expiry': data_store['SENSEX']['CURRENT']['meta']['expiry'],
        'atm_strike': data_store['SENSEX']['CURRENT']['meta']['atm_strike']
    })


@app.route('/sensex/current/meta', methods=['GET'])
def get_sensex_current_meta():
    return jsonify(data_store['SENSEX']['CURRENT']['meta'])


@app.route('/sensex/next/options', methods=['GET'])
def get_sensex_next_options():
    return jsonify(data_store['SENSEX']['NEXT']['options'])


@app.route('/sensex/next/options/<int:strike>', methods=['GET'])
def get_sensex_next_option_strike(strike):
    return jsonify(data_store['SENSEX']['NEXT']['options'].get(strike, {}))


@app.route('/sensex/next/greeks', methods=['GET'])
def get_sensex_next_greeks():
    return jsonify({
        'data': data_store['SENSEX']['NEXT']['greeks'],
        'expiry': data_store['SENSEX']['NEXT']['meta']['expiry'],
        'atm_strike': data_store['SENSEX']['NEXT']['meta']['atm_strike']
    })


@app.route('/sensex/next/meta', methods=['GET'])
def get_sensex_next_meta():
    return jsonify(data_store['SENSEX']['NEXT']['meta'])


# Combined Endpoints
@app.route('/all', methods=['GET'])
def get_all():
    """Get all data (both indices, all expiries)"""
    return jsonify(data_store)


@app.route('/status', methods=['GET'])
def get_status():
    return jsonify(data_store['status'])


@app.route('/all_meta', methods=['GET'])
def get_all_meta():
    """Get meta info for all indices and expiries"""
    return jsonify({
        'NIFTY': {
            'spot_ltp': data_store['NIFTY']['spot']['ltp'],
            'CURRENT': data_store['NIFTY']['CURRENT']['meta'],
            'NEXT': data_store['NIFTY']['NEXT']['meta']
        },
        'SENSEX': {
            'spot_ltp': data_store['SENSEX']['spot']['ltp'],
            'CURRENT': data_store['SENSEX']['CURRENT']['meta'],
            'NEXT': data_store['SENSEX']['NEXT']['meta']
        }
    })


# =============================================================================
# MAIN RUN FUNCTION (Multi-Index Multi-Expiry)
# =============================================================================

def run_server():
    """Main function to run data server - Multi-Index Multi-Expiry Support"""
    global data_store, token_map, special_token_map, expiries_store

    logger.info("=" * 60)
    logger.info("MULTI-INDEX DATA SERVER".center(60))
    logger.info("NIFTY + SENSEX | Current + Next Week".center(60))
    logger.info("=" * 60)

    # Login
    obj, auth_token, feed_token = login()
    if not obj:
        logger.error("Login failed!")
        return

    # Load tokens first
    all_tokens = load_tokens_with_refresh()
    if not all_tokens:
        logger.error("Failed to load tokens!")
        return
    logger.info(f"Loaded {len(all_tokens)} tokens")

    # =========================================================================
    # NIFTY SETUP
    # =========================================================================
    logger.info("-" * 60)
    logger.info("NIFTY SETUP")
    logger.info("-" * 60)

    # Get NIFTY spot price
    nifty_spot = get_nifty_spot(obj)
    if not nifty_spot:
        logger.error("Failed to get NIFTY spot price")
        return

    nifty_atm = calculate_atm_strike(nifty_spot)
    logger.info(f"NIFTY Spot: {nifty_spot}, ATM: {nifty_atm}")

    data_store['NIFTY']['spot']['ltp'] = nifty_spot

    # Get NIFTY expiries (current and next)
    nifty_expiries = get_nifty_expiries(all_tokens)
    if not nifty_expiries['current']:
        logger.error("CRITICAL: No NIFTY expiry found!")
        return

    logger.info(f"NIFTY Expiries: Current={nifty_expiries['current']}, Next={nifty_expiries['next']}")

    # Store expiries for IV fetch
    expiries_store['NIFTY_CURRENT'] = nifty_expiries['current']
    expiries_store['NIFTY_NEXT'] = nifty_expiries['next']

    # NIFTY Current Week
    data_store['NIFTY']['CURRENT']['meta']['expiry'] = nifty_expiries['current']
    data_store['NIFTY']['CURRENT']['meta']['atm_strike'] = nifty_atm

    nifty_current_opts, nifty_current_strikes = load_option_tokens(
        all_tokens, nifty_expiries['current'], nifty_atm, NIFTY_NUM_STRIKES
    )
    data_store['NIFTY']['CURRENT']['meta']['strikes'] = nifty_current_strikes
    logger.info(f"NIFTY Current: {len(nifty_current_opts['CE'])} CE + {len(nifty_current_opts['PE'])} PE")

    # NIFTY Next Week
    if nifty_expiries['next']:
        data_store['NIFTY']['NEXT']['meta']['expiry'] = nifty_expiries['next']
        data_store['NIFTY']['NEXT']['meta']['atm_strike'] = nifty_atm

        nifty_next_opts, nifty_next_strikes = load_option_tokens(
            all_tokens, nifty_expiries['next'], nifty_atm, NIFTY_NUM_STRIKES
        )
        data_store['NIFTY']['NEXT']['meta']['strikes'] = nifty_next_strikes
        logger.info(f"NIFTY Next: {len(nifty_next_opts['CE'])} CE + {len(nifty_next_opts['PE'])} PE")
    else:
        nifty_next_opts = {'CE': {}, 'PE': {}}
        nifty_next_strikes = []
        logger.warning("NIFTY Next Week expiry not found")

    # NIFTY Futures
    nifty_futures_token, nifty_futures_symbol = get_nearest_futures_token(all_tokens)
    logger.info(f"NIFTY Futures: {nifty_futures_symbol} ({nifty_futures_token})")

    data_store['NIFTY']['CURRENT']['futures']['token'] = nifty_futures_token
    data_store['NIFTY']['CURRENT']['futures']['symbol'] = nifty_futures_symbol

    # =========================================================================
    # SENSEX SETUP
    # =========================================================================
    logger.info("-" * 60)
    logger.info("SENSEX SETUP")
    logger.info("-" * 60)

    # Get SENSEX spot price
    sensex_spot = get_sensex_spot(obj)
    if not sensex_spot:
        logger.warning("Failed to get SENSEX spot price - SENSEX data may not be available")
        sensex_spot = 0
        sensex_atm = 0
    else:
        sensex_atm = calculate_atm_strike_sensex(sensex_spot)
        logger.info(f"SENSEX Spot: {sensex_spot}, ATM: {sensex_atm}")

    data_store['SENSEX']['spot']['ltp'] = sensex_spot

    # Get SENSEX expiries (current and next)
    sensex_expiries = get_sensex_expiries(all_tokens)
    if not sensex_expiries['current']:
        logger.warning("No SENSEX expiry found - SENSEX data will not be available")
        sensex_current_opts = {'CE': {}, 'PE': {}}
        sensex_current_strikes = []
        sensex_next_opts = {'CE': {}, 'PE': {}}
        sensex_next_strikes = []
        sensex_futures_token = None
        sensex_futures_symbol = None
    else:
        logger.info(f"SENSEX Expiries: Current={sensex_expiries['current']}, Next={sensex_expiries['next']}")

        # Store expiries for IV fetch
        expiries_store['SENSEX_CURRENT'] = sensex_expiries['current']
        expiries_store['SENSEX_NEXT'] = sensex_expiries['next']

        # SENSEX Current Week
        data_store['SENSEX']['CURRENT']['meta']['expiry'] = sensex_expiries['current']
        data_store['SENSEX']['CURRENT']['meta']['atm_strike'] = sensex_atm

        sensex_current_opts, sensex_current_strikes = load_sensex_option_tokens(
            all_tokens, sensex_expiries['current'], sensex_atm, SENSEX_NUM_STRIKES
        )
        data_store['SENSEX']['CURRENT']['meta']['strikes'] = sensex_current_strikes
        logger.info(f"SENSEX Current: {len(sensex_current_opts['CE'])} CE + {len(sensex_current_opts['PE'])} PE")

        # SENSEX Next Week
        if sensex_expiries['next']:
            data_store['SENSEX']['NEXT']['meta']['expiry'] = sensex_expiries['next']
            data_store['SENSEX']['NEXT']['meta']['atm_strike'] = sensex_atm

            sensex_next_opts, sensex_next_strikes = load_sensex_option_tokens(
                all_tokens, sensex_expiries['next'], sensex_atm, SENSEX_NUM_STRIKES
            )
            data_store['SENSEX']['NEXT']['meta']['strikes'] = sensex_next_strikes
            logger.info(f"SENSEX Next: {len(sensex_next_opts['CE'])} CE + {len(sensex_next_opts['PE'])} PE")
        else:
            sensex_next_opts = {'CE': {}, 'PE': {}}
            sensex_next_strikes = []
            logger.warning("SENSEX Next Week expiry not found")

        # SENSEX Futures
        sensex_futures_token, sensex_futures_symbol = get_sensex_futures_token(all_tokens)
        if sensex_futures_token:
            logger.info(f"SENSEX Futures: {sensex_futures_symbol} ({sensex_futures_token})")
            data_store['SENSEX']['CURRENT']['futures']['token'] = sensex_futures_token
            data_store['SENSEX']['CURRENT']['futures']['symbol'] = sensex_futures_symbol
        else:
            logger.warning("SENSEX Futures not found")

    # =========================================================================
    # BUILD TOKEN MAPS
    # =========================================================================
    logger.info("-" * 60)
    logger.info("BUILDING TOKEN MAPS")
    logger.info("-" * 60)

    # Special token map (spot and futures)
    special_token_map[NIFTY_TOKEN] = {'index': 'NIFTY', 'data_type': 'spot'}
    if nifty_futures_token:
        special_token_map[nifty_futures_token] = {'index': 'NIFTY', 'data_type': 'futures'}

    special_token_map[SENSEX_TOKEN] = {'index': 'SENSEX', 'data_type': 'spot'}
    if sensex_futures_token:
        special_token_map[sensex_futures_token] = {'index': 'SENSEX', 'data_type': 'futures'}

    # Option token map - NIFTY Current
    for strike in nifty_current_strikes:
        if strike in nifty_current_opts['CE']:
            token_map[nifty_current_opts['CE'][strike]['token']] = {
                'index': 'NIFTY', 'expiry_type': 'CURRENT', 'strike': strike, 'type': 'CE'
            }
        if strike in nifty_current_opts['PE']:
            token_map[nifty_current_opts['PE'][strike]['token']] = {
                'index': 'NIFTY', 'expiry_type': 'CURRENT', 'strike': strike, 'type': 'PE'
            }

    # Option token map - NIFTY Next
    for strike in nifty_next_strikes:
        if strike in nifty_next_opts['CE']:
            token_map[nifty_next_opts['CE'][strike]['token']] = {
                'index': 'NIFTY', 'expiry_type': 'NEXT', 'strike': strike, 'type': 'CE'
            }
        if strike in nifty_next_opts['PE']:
            token_map[nifty_next_opts['PE'][strike]['token']] = {
                'index': 'NIFTY', 'expiry_type': 'NEXT', 'strike': strike, 'type': 'PE'
            }

    # Option token map - SENSEX Current
    for strike in sensex_current_strikes:
        if strike in sensex_current_opts['CE']:
            token_map[sensex_current_opts['CE'][strike]['token']] = {
                'index': 'SENSEX', 'expiry_type': 'CURRENT', 'strike': strike, 'type': 'CE'
            }
        if strike in sensex_current_opts['PE']:
            token_map[sensex_current_opts['PE'][strike]['token']] = {
                'index': 'SENSEX', 'expiry_type': 'CURRENT', 'strike': strike, 'type': 'PE'
            }

    # Option token map - SENSEX Next
    for strike in sensex_next_strikes:
        if strike in sensex_next_opts['CE']:
            token_map[sensex_next_opts['CE'][strike]['token']] = {
                'index': 'SENSEX', 'expiry_type': 'NEXT', 'strike': strike, 'type': 'CE'
            }
        if strike in sensex_next_opts['PE']:
            token_map[sensex_next_opts['PE'][strike]['token']] = {
                'index': 'SENSEX', 'expiry_type': 'NEXT', 'strike': strike, 'type': 'PE'
            }

    logger.info(f"Special tokens: {len(special_token_map)}, Option tokens: {len(token_map)}")

    # =========================================================================
    # PREPARE WEBSOCKET TOKENS
    # =========================================================================

    # NFO tokens (NIFTY options + futures)
    nfo_tokens = []
    if nifty_futures_token:
        nfo_tokens.append(nifty_futures_token)

    for strike in nifty_current_strikes:
        if strike in nifty_current_opts['CE']:
            nfo_tokens.append(nifty_current_opts['CE'][strike]['token'])
        if strike in nifty_current_opts['PE']:
            nfo_tokens.append(nifty_current_opts['PE'][strike]['token'])

    for strike in nifty_next_strikes:
        if strike in nifty_next_opts['CE']:
            nfo_tokens.append(nifty_next_opts['CE'][strike]['token'])
        if strike in nifty_next_opts['PE']:
            nfo_tokens.append(nifty_next_opts['PE'][strike]['token'])

    # BFO tokens (SENSEX options + futures)
    bfo_tokens = []
    if sensex_futures_token:
        bfo_tokens.append(sensex_futures_token)

    for strike in sensex_current_strikes:
        if strike in sensex_current_opts['CE']:
            bfo_tokens.append(sensex_current_opts['CE'][strike]['token'])
        if strike in sensex_current_opts['PE']:
            bfo_tokens.append(sensex_current_opts['PE'][strike]['token'])

    for strike in sensex_next_strikes:
        if strike in sensex_next_opts['CE']:
            bfo_tokens.append(sensex_next_opts['CE'][strike]['token'])
        if strike in sensex_next_opts['PE']:
            bfo_tokens.append(sensex_next_opts['PE'][strike]['token'])

    # Spot tokens
    nse_spot_tokens = [NIFTY_TOKEN]
    bse_spot_tokens = [SENSEX_TOKEN]

    total_tokens = len(nfo_tokens) + len(bfo_tokens) + len(nse_spot_tokens) + len(bse_spot_tokens)
    logger.info(f"Total WebSocket tokens: {total_tokens}")
    logger.info(f"  NFO (NIFTY): {len(nfo_tokens)}")
    logger.info(f"  BFO (SENSEX): {len(bfo_tokens)}")
    logger.info(f"  NSE Spot: {len(nse_spot_tokens)}")
    logger.info(f"  BSE Spot: {len(bse_spot_tokens)}")

    # =========================================================================
    # START WEBSOCKET THREAD
    # =========================================================================
    logger.info("-" * 60)
    logger.info("Starting WebSocket...")
    ws_thread = threading.Thread(
        target=start_websocket,
        args=(feed_token, nfo_tokens, bfo_tokens, nse_spot_tokens, bse_spot_tokens),
        daemon=True
    )
    ws_thread.start()

    time.sleep(3)

    # =========================================================================
    # START IV FETCH THREAD (Parallel for all 4 expiries)
    # =========================================================================
    logger.info("Starting IV Fetch thread (Parallel)...")
    iv_th = threading.Thread(
        target=iv_fetch_thread,
        args=(obj,),
        daemon=True
    )
    iv_th.start()

    # =========================================================================
    # PRINT ENDPOINTS
    # =========================================================================
    logger.info("=" * 60)
    logger.info(f"SERVER RUNNING: http://127.0.0.1:{SERVER_PORT}".center(60))
    logger.info("=" * 60)
    logger.info("BACKWARD COMPATIBLE ENDPOINTS (NIFTY Current):")
    logger.info("  /spot         - NIFTY spot")
    logger.info("  /futures      - NIFTY futures + depth")
    logger.info("  /options      - NIFTY current options")
    logger.info("  /greeks       - NIFTY current Greeks")
    logger.info("  /tick         - Latest tick (for Order Flow)")
    logger.info("  /meta         - NIFTY current meta")
    logger.info("")
    logger.info("NEW MULTI-INDEX ENDPOINTS:")
    logger.info("  /nifty/spot, /nifty/current/options, /nifty/next/options")
    logger.info("  /sensex/spot, /sensex/current/options, /sensex/next/options")
    logger.info("  /all_meta     - All indices/expiries meta")
    logger.info("  /all          - Complete data store")
    logger.info("=" * 60)

    try:
        app.run(host='127.0.0.1', port=SERVER_PORT, debug=False, threaded=True)
    except KeyboardInterrupt:
        logger.info("Shutting down...")
    finally:
        stop_iv_thread()
        obj.terminateSession(CREDENTIALS["client_id"])
        logger.info("Server stopped.")


if __name__ == "__main__":
    run_server()
