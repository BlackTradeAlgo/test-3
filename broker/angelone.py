"""
Angel One Broker Connection
Login, token loading, and data parsing functions.
"""

import pyotp
import json
import struct
import os
import requests
from datetime import datetime
from SmartApi import SmartConnect

from config.settings import (
    # NIFTY
    NIFTY_TOKEN,
    NIFTY_LOT_SIZE,
    NIFTY_STRIKE_INTERVAL,
    NIFTY_NUM_STRIKES,
    STRIKE_INTERVAL,  # Backward compatibility
    NUM_STRIKES,      # Backward compatibility
    # SENSEX
    SENSEX_TOKEN,
    SENSEX_LOT_SIZE,
    SENSEX_STRIKE_INTERVAL,
    SENSEX_NUM_STRIKES,
    # Token file
    TOKEN_FILE_PATH,
    TOKEN_DOWNLOAD_URL,
    TOKEN_MAX_AGE_HOURS
)


# =============================================================================
# STRICT VALIDATION FUNCTIONS (ONLY NIFTY & SENSEX - NO OTHER INDEX)
# =============================================================================

def is_valid_nifty_symbol(symbol):
    """
    STRICT CHECK: Only pure NIFTY options/futures
    Returns True ONLY for: NIFTY09JAN2624000CE, NIFTY26JANFUT
    Returns False for: BANKNIFTY, FINNIFTY, MIDCPNIFTY, NIFTYNXT, etc.
    """
    if not symbol:
        return False
    if not symbol.startswith('NIFTY'):
        return False
    # After "NIFTY" (5 chars), next char must be DIGIT (date starts)
    # This eliminates: BANKNIFTY, FINNIFTY, MIDCPNIFTY, NIFTYNXT, NIFTYIT
    if len(symbol) > 5 and not symbol[5].isdigit():
        return False
    return True


def is_valid_sensex_symbol(symbol):
    """
    STRICT CHECK: Only pure SENSEX options/futures (NOT SENSEX50)
    Returns True ONLY for: SENSEX10JAN2680000CE, SENSEX26JANFUT
    Returns False for: SENSEX50 (different index)
    """
    if not symbol:
        return False
    if not symbol.startswith('SENSEX'):
        return False
    # Exclude SENSEX50 (different index)
    if symbol.startswith('SENSEX50'):
        return False
    # After "SENSEX" (6 chars), next char must be DIGIT
    if len(symbol) > 6 and not symbol[6].isdigit():
        return False
    return True

# =============================================================================
# CREDENTIALS
# =============================================================================

CREDENTIALS = {
    "client_id": "H124854",
    "password": "4794",
    "api_key": "5dZpj3Dg",
    "totp_secret": "L2AAG25BMVUICSO52GIMMHBPOE",
}


# =============================================================================
# LOGIN & AUTHENTICATION
# =============================================================================

def login():
    """Login to Angel One and return SmartConnect object with tokens"""
    print("Logging in to Angel One...")

    totp = pyotp.TOTP(CREDENTIALS["totp_secret"]).now()
    obj = SmartConnect(api_key=CREDENTIALS["api_key"])

    data = obj.generateSession(
        clientCode=CREDENTIALS["client_id"],
        password=CREDENTIALS["password"],
        totp=totp
    )

    if data['status']:
        print("Login successful!")
        return obj, data['data']['jwtToken'], obj.getfeedToken()
    else:
        print(f"Login failed: {data}")
        return None, None, None


def get_nifty_spot(obj):
    """Get current NIFTY spot price"""
    try:
        ltp_data = obj.ltpData(
            exchange="NSE",
            tradingsymbol="NIFTY",
            symboltoken=NIFTY_TOKEN
        )
        if ltp_data['status']:
            return ltp_data['data']['ltp']
    except Exception as e:
        print(f"Error getting NIFTY spot: {e}")
    return None


def calculate_atm_strike(spot):
    """Calculate ATM strike based on spot price"""
    return round(spot / STRIKE_INTERVAL) * STRIKE_INTERVAL


# =============================================================================
# TOKEN LOADING
# =============================================================================

def load_all_tokens():
    """Load all tokens from file or download fresh"""
    try:
        if os.path.exists(TOKEN_FILE_PATH):
            with open(TOKEN_FILE_PATH, 'r') as f:
                return json.load(f)
    except:
        pass

    print("Downloading token file...")
    response = requests.get(TOKEN_DOWNLOAD_URL, timeout=120)
    tokens = response.json()

    # Save for future use
    try:
        with open(TOKEN_FILE_PATH, 'w') as f:
            json.dump(tokens, f)
        print(f"Saved tokens to: {TOKEN_FILE_PATH}")
    except:
        pass

    return tokens


def is_token_file_stale(max_age_hours=TOKEN_MAX_AGE_HOURS):
    """Check if token file needs refresh"""
    if not os.path.exists(TOKEN_FILE_PATH):
        return True

    import time
    file_mtime = os.path.getmtime(TOKEN_FILE_PATH)
    file_age_hours = (time.time() - file_mtime) / 3600

    return file_age_hours > max_age_hours


def load_tokens_with_refresh():
    """Load tokens, refresh if stale"""
    if is_token_file_stale():
        print("Token file is stale, downloading fresh...")
        try:
            response = requests.get(TOKEN_DOWNLOAD_URL, timeout=120)
            tokens = response.json()
            with open(TOKEN_FILE_PATH, 'w') as f:
                json.dump(tokens, f)
            print(f"Downloaded {len(tokens)} tokens")
            return tokens
        except Exception as e:
            print(f"Download failed: {e}, using existing file")

    return load_all_tokens()


# =============================================================================
# EXPIRY & FUTURES
# =============================================================================

def get_current_expiry(all_tokens):
    """Get nearest NIFTY weekly expiry"""
    nifty_opts = [t for t in all_tokens
                  if t.get('exch_seg') == 'NFO'
                  and 'NIFTY' in t.get('symbol', '')
                  and t.get('instrumenttype') == 'OPTIDX'
                  and 'BANKNIFTY' not in t.get('symbol', '')]

    expiries = set(t.get('expiry', '') for t in nifty_opts)

    today = datetime.now()
    nearest_expiry = None
    min_days = 999

    for exp in expiries:
        try:
            exp_date = datetime.strptime(exp, '%d%b%Y').replace(hour=15, minute=30)
            time_diff = (exp_date - today).total_seconds()
            days = (exp_date.date() - today.date()).days

            if time_diff >= 0 and days < min_days:
                min_days = days
                nearest_expiry = exp
        except:
            continue

    return nearest_expiry


def get_nearest_futures_token(all_tokens):
    """Get nearest NIFTY futures token and symbol"""
    nifty_fut = [t for t in all_tokens
                 if t.get('exch_seg') == 'NFO'
                 and t.get('symbol', '').startswith('NIFTY')
                 and t.get('instrumenttype') == 'FUTIDX'
                 and 'BANKNIFTY' not in t.get('symbol', '')
                 and 'FINNIFTY' not in t.get('symbol', '')
                 and 'MIDCPNIFTY' not in t.get('symbol', '')
                 and 'NIFTYNXT' not in t.get('symbol', '')]

    today = datetime.now()
    valid_futures = []

    for t in nifty_fut:
        try:
            exp_date = datetime.strptime(t.get('expiry', ''), '%d%b%Y').replace(hour=15, minute=30)
            if exp_date >= today:
                valid_futures.append((exp_date, t))
        except:
            pass

    if valid_futures:
        valid_futures.sort(key=lambda x: x[0])
        nearest = valid_futures[0][1]
        return nearest.get('token'), nearest.get('symbol')

    return None, None


# =============================================================================
# NIFTY EXPIRY FUNCTIONS (STRICT - Current & Next)
# =============================================================================

def get_nifty_expiries(all_tokens):
    """
    Get NIFTY current and next expiry using STRICT validation.
    NO FALLBACK to other indices.
    Returns: {'current': 'DDMMMYYYY', 'next': 'DDMMMYYYY'}
    """
    # STRICT filter - only pure NIFTY options
    nifty_options = []
    for t in all_tokens:
        if t.get('exch_seg') != 'NFO':
            continue
        if t.get('instrumenttype') != 'OPTIDX':
            continue
        if is_valid_nifty_symbol(t.get('symbol', '')):
            nifty_options.append(t)

    # Extract unique expiries
    expiries = set(t.get('expiry', '') for t in nifty_options)

    # Parse and sort by date
    today = datetime.now()
    valid_expiries = []
    for exp in expiries:
        try:
            exp_date = datetime.strptime(exp, '%d%b%Y').replace(hour=15, minute=30)
            if exp_date > today:
                valid_expiries.append((exp_date, exp))
        except:
            continue

    valid_expiries.sort(key=lambda x: x[0])

    # Return current and next
    result = {'current': None, 'next': None}
    if len(valid_expiries) >= 1:
        result['current'] = valid_expiries[0][1]
    if len(valid_expiries) >= 2:
        result['next'] = valid_expiries[1][1]

    return result


# =============================================================================
# SENSEX FUNCTIONS (STRICT)
# =============================================================================

def get_sensex_spot(obj):
    """Get current SENSEX spot price"""
    try:
        ltp_data = obj.ltpData(
            exchange="BSE",
            tradingsymbol="SENSEX",
            symboltoken=SENSEX_TOKEN
        )
        if ltp_data['status']:
            return ltp_data['data']['ltp']
    except Exception as e:
        print(f"Error getting SENSEX spot: {e}")
    return None


def calculate_atm_strike_sensex(spot):
    """Calculate ATM strike for SENSEX"""
    return round(spot / SENSEX_STRIKE_INTERVAL) * SENSEX_STRIKE_INTERVAL


def get_sensex_expiries(all_tokens):
    """
    Get SENSEX current and next expiry using STRICT validation.
    NO FALLBACK to other indices.
    Returns: {'current': 'DDMMMYYYY', 'next': 'DDMMMYYYY'}
    """
    # STRICT filter - only pure SENSEX options
    sensex_options = []
    for t in all_tokens:
        if t.get('exch_seg') != 'BFO':
            continue
        if t.get('instrumenttype') != 'OPTIDX':
            continue
        if is_valid_sensex_symbol(t.get('symbol', '')):
            sensex_options.append(t)

    # Extract unique expiries
    expiries = set(t.get('expiry', '') for t in sensex_options)

    # Parse and sort by date
    today = datetime.now()
    valid_expiries = []
    for exp in expiries:
        try:
            exp_date = datetime.strptime(exp, '%d%b%Y').replace(hour=15, minute=30)
            if exp_date > today:
                valid_expiries.append((exp_date, exp))
        except:
            continue

    valid_expiries.sort(key=lambda x: x[0])

    # Return current and next
    result = {'current': None, 'next': None}
    if len(valid_expiries) >= 1:
        result['current'] = valid_expiries[0][1]
    if len(valid_expiries) >= 2:
        result['next'] = valid_expiries[1][1]

    return result


def get_sensex_futures_token(all_tokens):
    """Get nearest SENSEX futures token and symbol (STRICT)"""
    sensex_fut = []
    for t in all_tokens:
        if t.get('exch_seg') != 'BFO':
            continue
        if t.get('instrumenttype') != 'FUTIDX':
            continue
        if is_valid_sensex_symbol(t.get('symbol', '')):
            sensex_fut.append(t)

    today = datetime.now()
    valid_futures = []
    for t in sensex_fut:
        try:
            exp_date = datetime.strptime(t.get('expiry', ''), '%d%b%Y').replace(hour=15, minute=30)
            if exp_date >= today:
                valid_futures.append((exp_date, t))
        except:
            pass

    if valid_futures:
        valid_futures.sort(key=lambda x: x[0])
        nearest = valid_futures[0][1]
        return nearest.get('token'), nearest.get('symbol')

    return None, None


def load_sensex_option_tokens(all_tokens, expiry, atm_strike, num_strikes=SENSEX_NUM_STRIKES):
    """
    Load SENSEX option tokens for ATM ± num_strikes.
    STRICT: Only pure SENSEX options.
    """
    strikes = [atm_strike + (i * SENSEX_STRIKE_INTERVAL) for i in range(-num_strikes, num_strikes + 1)]
    option_tokens = {'CE': {}, 'PE': {}}

    for token in all_tokens:
        if token.get('exch_seg') != 'BFO':
            continue
        if token.get('instrumenttype') != 'OPTIDX':
            continue
        if token.get('expiry', '') != expiry:
            continue

        symbol = token.get('symbol', '')

        # STRICT CHECK
        if not is_valid_sensex_symbol(symbol):
            continue

        try:
            strike = int(float(token.get('strike', '0')) / 100)
            if strike in strikes:
                if symbol.endswith('CE'):
                    option_tokens['CE'][strike] = {'token': token['token'], 'symbol': symbol}
                elif symbol.endswith('PE'):
                    option_tokens['PE'][strike] = {'token': token['token'], 'symbol': symbol}
        except:
            continue

    return option_tokens, strikes


# =============================================================================
# OPTION TOKENS
# =============================================================================

def load_option_tokens(all_tokens, expiry, atm_strike, num_strikes=NUM_STRIKES):
    """Load option tokens for ATM ± num_strikes"""

    # Generate strikes
    strikes = []
    for i in range(-num_strikes, num_strikes + 1):
        strikes.append(atm_strike + (i * STRIKE_INTERVAL))

    option_tokens = {'CE': {}, 'PE': {}}

    for token in all_tokens:
        if token.get('exch_seg') != 'NFO':
            continue
        if token.get('instrumenttype') != 'OPTIDX':
            continue

        symbol = token.get('symbol', '')
        if not symbol.startswith('NIFTY') or 'BANKNIFTY' in symbol:
            continue

        if token.get('expiry', '') != expiry:
            continue

        try:
            strike_str = token.get('strike', '0')
            strike = int(float(strike_str) / 100)

            if strike in strikes:
                if symbol.endswith('CE'):
                    option_tokens['CE'][strike] = {
                        'token': token['token'],
                        'symbol': symbol
                    }
                elif symbol.endswith('PE'):
                    option_tokens['PE'][strike] = {
                        'token': token['token'],
                        'symbol': symbol
                    }
        except:
            continue

    return option_tokens, strikes


# =============================================================================
# WEBSOCKET PACKET PARSING
# =============================================================================

def parse_best_5_data(data):
    """Parse Best 5 Bid/Ask from binary data"""
    bids = []
    asks = []
    bid_qty = []
    ask_qty = []

    try:
        for i in range(10):
            offset = i * 20
            if offset + 20 > len(data):
                break

            flag = struct.unpack('<H', data[offset:offset+2])[0]
            qty = struct.unpack('<q', data[offset+2:offset+10])[0]
            price = struct.unpack('<q', data[offset+10:offset+18])[0] / 100

            if flag == 0:  # Ask
                asks.append(price)
                ask_qty.append(qty)
            else:  # Bid
                bids.append(price)
                bid_qty.append(qty)
    except:
        pass

    return {'bids': bids, 'asks': asks, 'bid_qty': bid_qty, 'ask_qty': ask_qty}


def parse_snapquote_packet(data):
    """Parse SnapQuote mode binary packet (mode 3)"""
    try:
        if len(data) < 155:
            return None

        token = data[2:27].decode('utf-8').strip('\x00')
        ltp = struct.unpack('<q', data[43:51])[0] / 100
        ltq = struct.unpack('<q', data[51:59])[0]
        atp = struct.unpack('<q', data[59:67])[0] / 100
        volume = struct.unpack('<q', data[67:75])[0]
        total_buy_qty = struct.unpack('<q', data[75:83])[0]
        total_sell_qty = struct.unpack('<q', data[83:91])[0]
        open_price = struct.unpack('<q', data[91:99])[0] / 100
        high = struct.unpack('<q', data[99:107])[0] / 100
        low = struct.unpack('<q', data[107:115])[0] / 100
        close = struct.unpack('<q', data[115:123])[0] / 100
        oi = struct.unpack('<q', data[131:139])[0]

        best_5 = {'bids': [], 'asks': [], 'bid_qty': [], 'ask_qty': []}
        if len(data) >= 347:
            best_5 = parse_best_5_data(data[147:347])

        return {
            'token': token,
            'ltp': ltp,
            'ltq': ltq,
            'atp': atp,
            'volume': volume,
            'total_buy_qty': total_buy_qty,
            'total_sell_qty': total_sell_qty,
            'open': open_price,
            'high': high,
            'low': low,
            'close': close,
            'oi': oi,
            'best_bids': best_5['bids'],
            'best_asks': best_5['asks'],
            'bid_qty': best_5['bid_qty'],
            'ask_qty': best_5['ask_qty']
        }
    except Exception as e:
        return None


def parse_ltp_packet(data):
    """Parse LTP mode binary packet (mode 1)"""
    try:
        if len(data) < 51:
            return None

        token = data[2:27].decode('utf-8').strip('\x00')
        ltp = struct.unpack('<q', data[43:51])[0] / 100

        return {'token': token, 'ltp': ltp}
    except:
        return None
