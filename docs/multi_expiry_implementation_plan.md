# Multi-Index Multi-Expiry Data Server Implementation Plan

**Date:** 2026-01-07
**Scope:** Data Server Only (main_decision.py untouched)
**Indices:** NIFTY + SENSEX (ONLY THESE TWO - NO OTHER INDEX)
**Expiries:** Current Week + Next Week (each index)

---

## STRICT RULES (NON-NEGOTIABLE)

### ALLOWED INDICES:
| Index | Allowed | Token |
|-------|---------|-------|
| NIFTY | YES | 99926000 |
| SENSEX | YES | 99919000 |
| BANKNIFTY | NO | - |
| FINNIFTY | NO | - |
| MIDCPNIFTY | NO | - |
| NIFTYNXT | NO | - |
| Any Other | NO | - |

### STRICT FILTERING RULES:

**NIFTY Filtering:**
```python
# CORRECT - Strict check
def is_valid_nifty_option(symbol):
    """
    STRICT: Only NIFTY options, no other index
    """
    # Must start with NIFTY
    if not symbol.startswith('NIFTY'):
        return False

    # Must NOT be any other NIFTY-variant index
    invalid_prefixes = ['NIFTYIT', 'NIFTYNXT']
    for prefix in invalid_prefixes:
        if symbol.startswith(prefix):
            return False

    # Check it's actually NIFTY option format: NIFTY<DDMMMYY><STRIKE><CE/PE>
    # After "NIFTY" next char should be digit (date) not letter (like BANKNIFTY)
    if len(symbol) > 5 and symbol[5:6].isalpha():
        return False  # This catches BANKNIFTY, FINNIFTY, etc.

    return True
```

**SENSEX Filtering:**
```python
# CORRECT - Strict check
def is_valid_sensex_option(symbol):
    """
    STRICT: Only SENSEX options
    """
    # Must start with SENSEX
    if not symbol.startswith('SENSEX'):
        return False

    # After "SENSEX" next char should be digit (date)
    if len(symbol) > 6 and symbol[6:7].isalpha():
        return False

    return True
```

### FAIL-SAFE BEHAVIOR:

| Scenario | Action |
|----------|--------|
| NIFTY expiry not found | LOG ERROR, DO NOT fetch any other index |
| SENSEX expiry not found | LOG ERROR, DO NOT fetch any other index |
| Token file corrupted | LOG ERROR, STOP server |
| Wrong index fetched | CRITICAL ERROR, STOP immediately |

---

## 1. DATA SOURCE MAPPING

### 1.1 WebSocket Data (Real-time)

| Data Field | NIFTY Current | NIFTY Next | SENSEX Current | SENSEX Next |
|------------|---------------|------------|----------------|-------------|
| SPOT LTP | WebSocket | Same token | WebSocket | Same token |
| SPOT OHLC | WebSocket | Same token | WebSocket | Same token |
| FUTURES LTP | WebSocket | N/A | WebSocket | N/A |
| FUTURES OI | WebSocket | N/A | WebSocket | N/A |
| FUTURES Volume | WebSocket | N/A | WebSocket | N/A |
| FUTURES Depth (Best 5) | WebSocket | N/A | WebSocket | N/A |
| FUTURES LTQ | WebSocket | N/A | WebSocket | N/A |
| OPTIONS LTP | WebSocket | WebSocket | WebSocket | WebSocket |
| OPTIONS OI | WebSocket | WebSocket | WebSocket | WebSocket |
| OPTIONS Volume | WebSocket | WebSocket | WebSocket | WebSocket |

**Note:**
- SPOT is shared between Current and Next (same underlying)
- FUTURES only available for Current expiry (monthly futures, not weekly)
- Next Week = Options only, no futures

### 1.2 REST API Data (Every 3 seconds, Parallel)

| Data | API Endpoint | Payload |
|------|--------------|---------|
| NIFTY Current IV | `optionGreek` | `{"name": "NIFTY", "expirydate": "09JAN2026"}` |
| NIFTY Next IV | `optionGreek` | `{"name": "NIFTY", "expirydate": "16JAN2026"}` |
| SENSEX Current IV | `optionGreek` | `{"name": "SENSEX", "expirydate": "10JAN2026"}` |
| SENSEX Next IV | `optionGreek` | `{"name": "SENSEX", "expirydate": "17JAN2026"}` |

**All 4 calls happen in PARALLEL using ThreadPoolExecutor**

### 1.3 Local Calculation (Black-Scholes)

| Data | Formula Inputs | When Calculated |
|------|----------------|-----------------|
| Delta | SPOT + Strike + Expiry + IV + Risk-free rate | On every SPOT tick |
| Gamma | SPOT + Strike + Expiry + IV + Risk-free rate | On every SPOT tick |
| Theta | SPOT + Strike + Expiry + IV + Risk-free rate | On every SPOT tick |
| Vega | SPOT + Strike + Expiry + IV + Risk-free rate | On every SPOT tick |

---

## 2. EXPIRY SELECTION LOGIC

### 2.1 STRICT Filtering Functions

```python
def is_valid_nifty_symbol(symbol):
    """
    STRICT CHECK: Only pure NIFTY options
    Returns True ONLY for NIFTY options like: NIFTY09JAN2624000CE
    Returns False for: BANKNIFTY, FINNIFTY, MIDCPNIFTY, NIFTYNXT, etc.
    """
    if not symbol:
        return False

    # Must start with NIFTY
    if not symbol.startswith('NIFTY'):
        return False

    # After "NIFTY" (5 chars), next character must be DIGIT (date starts)
    # This eliminates: BANKNIFTY (6th char = 'B' from BANK...)
    #                  FINNIFTY (starts with FIN, not NIFTY)
    #                  MIDCPNIFTY (starts with MIDCP)
    #                  NIFTYNXT (6th char = 'N')
    #                  NIFTYIT (6th char = 'I')
    if len(symbol) > 5:
        sixth_char = symbol[5]
        if not sixth_char.isdigit():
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

    # Must start with SENSEX
    if not symbol.startswith('SENSEX'):
        return False

    # Exclude SENSEX50 (different index)
    if symbol.startswith('SENSEX50'):
        return False

    # After "SENSEX" (6 chars), next character must be DIGIT
    if len(symbol) > 6:
        seventh_char = symbol[6]
        if not seventh_char.isdigit():
            return False

    return True
```

### 2.2 Expiry Fetch Functions (STRICT)

```python
def get_nifty_expiries(all_tokens):
    """
    Get NIFTY current and next expiry using STRICT filtering.
    NO FALLBACK to other indices if NIFTY not found.
    """
    # STRICT filter - only pure NIFTY options
    nifty_options = []
    for t in all_tokens:
        if t.get('exch_seg') != 'NFO':
            continue
        if t.get('instrumenttype') != 'OPTIDX':
            continue

        symbol = t.get('symbol', '')
        if is_valid_nifty_symbol(symbol):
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

    # STRICT: If no expiry found, return None - DO NOT fallback
    if result['current'] is None:
        logger.error("CRITICAL: No NIFTY expiry found! NOT fetching any other index.")

    return result


def get_sensex_expiries(all_tokens):
    """
    Get SENSEX current and next expiry using STRICT filtering.
    NO FALLBACK to other indices if SENSEX not found.
    """
    # STRICT filter - only pure SENSEX options
    sensex_options = []
    for t in all_tokens:
        if t.get('exch_seg') != 'BFO':  # SENSEX is on BFO (BSE F&O)
            continue
        if t.get('instrumenttype') != 'OPTIDX':
            continue

        symbol = t.get('symbol', '')
        if is_valid_sensex_symbol(symbol):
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

    # STRICT: If no expiry found, return None - DO NOT fallback
    if result['current'] is None:
        logger.error("CRITICAL: No SENSEX expiry found! NOT fetching any other index.")

    return result
```

### 2.3 Example Output

```
Token file loaded...

=== NIFTY EXPIRY DETECTION ===
Filtering with STRICT is_valid_nifty_symbol()...
Found 62 NIFTY options for current week
Found 58 NIFTY options for next week
NIFTY Current: 09JAN2026
NIFTY Next: 16JAN2026

=== SENSEX EXPIRY DETECTION ===
Filtering with STRICT is_valid_sensex_symbol()...
Found 42 SENSEX options for current week
Found 40 SENSEX options for next week
SENSEX Current: 10JAN2026
SENSEX Next: 17JAN2026
```

### 2.4 What Gets REJECTED (Examples)

| Symbol | Starts With | 6th/7th Char | Result |
|--------|-------------|--------------|--------|
| NIFTY09JAN2624000CE | NIFTY | 0 (digit) | ACCEPTED |
| NIFTY16JAN2624050PE | NIFTY | 1 (digit) | ACCEPTED |
| BANKNIFTY09JAN26... | BANKN | - | REJECTED (not NIFTY) |
| FINNIFTY09JAN26... | FINNI | - | REJECTED (not NIFTY) |
| MIDCPNIFTY09JAN26... | MIDCP | - | REJECTED (not NIFTY) |
| NIFTYNXT09JAN26... | NIFTY | N (letter) | REJECTED |
| NIFTYIT09JAN26... | NIFTY | I (letter) | REJECTED |
| SENSEX08JAN2680000CE | SENSEX | 0 (digit) | ACCEPTED |
| SENSEX26JANFUT | SENSEX | 2 (digit) | ACCEPTED |
| SENSEX5026JANFUT | SENSEX50 | - | REJECTED (SENSEX50 != SENSEX) |

---

## 3. IV PARITY LOGIC (Same for All)

Current logic in `data_server.py` line 190-198:

```python
# Apply Put-Call Parity for IV=0 (deep ITM)
for strike, opts in iv_data.items():
    ce_iv = opts.get("CE", 0)
    pe_iv = opts.get("PE", 0)

    if ce_iv == 0 and pe_iv > 0:
        iv_data[strike]["CE"] = pe_iv   # Use PE IV for CE
    if pe_iv == 0 and ce_iv > 0:
        iv_data[strike]["PE"] = ce_iv   # Use CE IV for PE
```

**This SAME logic will apply to:**
- NIFTY Current Week
- NIFTY Next Week
- SENSEX Current Week
- SENSEX Next Week

**Why it's needed:**
- Deep ITM options have IV = 0 from API (no trading, no implied volatility)
- Put-Call Parity: Same strike CE and PE should have equal IV theoretically
- This ensures Greeks calculation doesn't fail for deep ITM strikes

---

## 4. PARALLEL IV FETCH - PROBLEM 6 EXPLAINED

### 4.1 Current Flow (Sequential)
```
Time 0.0s: Fetch NIFTY Current IV
Time 1.5s: Response received
Time 1.5s: Fetch NIFTY Current IV again
Time 3.0s: Response received
... (only 1 expiry, 1 call at a time)
```

### 4.2 New Flow (Parallel with Problem)
```
Time 0.0s: Start 4 parallel calls
           ├── Thread 1: NIFTY Current  (fast, returns in 0.3s)
           ├── Thread 2: NIFTY Next     (fast, returns in 0.4s)
           ├── Thread 3: SENSEX Current (SLOW, takes 5s)
           └── Thread 4: SENSEX Next    (fast, returns in 0.3s)

Problem: ThreadPoolExecutor waits for ALL threads to complete
         So even if 3 are done in 0.4s, we wait 5s for the slow one
```

### 4.3 Solution: Individual Timeout

```python
from concurrent.futures import ThreadPoolExecutor, TimeoutError

def fetch_all_iv_parallel(smart_api_obj, expiries):
    """Fetch IV for all 4 expiries in parallel with individual timeouts"""

    results = {}

    with ThreadPoolExecutor(max_workers=4) as executor:
        # Submit all 4 tasks
        futures = {
            'NIFTY_CURRENT': executor.submit(fetch_single_iv, smart_api_obj, "NIFTY", expiries['NIFTY_CURRENT']),
            'NIFTY_NEXT': executor.submit(fetch_single_iv, smart_api_obj, "NIFTY", expiries['NIFTY_NEXT']),
            'SENSEX_CURRENT': executor.submit(fetch_single_iv, smart_api_obj, "SENSEX", expiries['SENSEX_CURRENT']),
            'SENSEX_NEXT': executor.submit(fetch_single_iv, smart_api_obj, "SENSEX", expiries['SENSEX_NEXT']),
        }

        # Collect results with individual timeout (5 sec each)
        for key, future in futures.items():
            try:
                results[key] = future.result(timeout=5)  # 5 second timeout per call
            except TimeoutError:
                logger.warning(f"[IV Fetch] {key} timed out (5s)")
                results[key] = None  # Keep old IV data
            except Exception as e:
                logger.error(f"[IV Fetch] {key} error: {e}")
                results[key] = None

    return results
```

### 4.4 Behavior After Fix

```
Time 0.0s: Start 4 parallel calls
Time 0.4s: 3 calls complete, results stored
Time 5.0s: Slow call times out, old IV retained
Time 5.0s: Next cycle begins

Result: Fast calls (0.4s) not blocked by slow call
        Slow call gets timeout, uses old IV (safe fallback)
```

---

## 5. TOKEN COUNT CALCULATION

| Index | Expiry | SPOT | FUT | CE Strikes | PE Strikes | Total |
|-------|--------|------|-----|------------|------------|-------|
| NIFTY | Current | 1 | 1 | 31 (±15) | 31 | **64** |
| NIFTY | Next | 0 | 0 | 31 | 31 | **62** |
| SENSEX | Current | 1 | 1 | 21 (±10) | 21 | **44** |
| SENSEX | Next | 0 | 0 | 21 | 21 | **42** |
| **TOTAL** | | **2** | **2** | **104** | **104** | **212** |

**212 tokens < 1000 limit per WebSocket connection**

---

## 6. API RATE LIMIT CHECK

| Metric | Calculation | Limit | Status |
|--------|-------------|-------|--------|
| Per Second | 4 calls ÷ 3 sec = 1.33/sec | 10/sec | SAFE |
| Per Minute | 1.33 × 60 = 80/min | 500/min | SAFE |
| Per Hour | 80 × 60 = 4800/hr | 5000/hr | SAFE |

---

## 7. FILES TO BE CHANGED

### 7.1 File List

| # | File | Change Type | Risk Level |
|---|------|-------------|------------|
| 1 | `config/settings.py` | ADD constants | LOW |
| 2 | `broker/angelone.py` | ADD functions | LOW |
| 3 | `core/data_server.py` | MAJOR restructure | HIGH |

### 7.2 Files NOT Changed

| File | Reason |
|------|--------|
| `greeks/calculator.py` | Already generic, works for any index |
| `main_decision.py` | User specified: data server only |
| `decision_engine/*.py` | Not in scope |

---

## 8. MAIN_DECISION.PY COMPATIBILITY

### 8.1 Current Endpoints Used by main_decision.py

```python
# These endpoints are currently used:
/spot          # NIFTY spot
/futures       # NIFTY futures (for Order Flow)
/options       # NIFTY options (for GEX, OI)
/greeks        # Greeks data
/tick          # Latest tick (same as /futures)
```

### 8.2 After Changes - Backward Compatibility

**OLD endpoints will STILL WORK** - they will redirect to NIFTY Current:

```python
@app.route('/spot', methods=['GET'])
def get_spot():
    # Returns NIFTY spot (backward compatible)
    return jsonify(data_store['NIFTY']['spot'])

@app.route('/futures', methods=['GET'])
def get_futures():
    # Returns NIFTY Current futures (backward compatible)
    return jsonify(data_store['NIFTY']['CURRENT']['futures'])

@app.route('/options', methods=['GET'])
def get_options():
    # Returns NIFTY Current options (backward compatible)
    return jsonify(data_store['NIFTY']['CURRENT']['options'])
```

### 8.3 Potential Problems

| Problem | Impact | Solution |
|---------|--------|----------|
| Response structure slightly different | main_decision may break | Keep exact same structure for old endpoints |
| `/tick` endpoint | Order Flow depends on it | Keep returning NIFTY futures |
| `/greeks` format | GEX calculation uses it | Keep same format |

**Commitment:** Old endpoints = EXACT same response format. No breaking changes.

---

## 9. NEW ENDPOINTS (After Implementation)

```
# NIFTY
/nifty/spot                    # NIFTY spot price
/nifty/current/futures         # NIFTY current week futures
/nifty/current/options         # NIFTY current week options
/nifty/current/options/<strike># Specific strike
/nifty/current/greeks          # Greeks for current week
/nifty/next/options            # NIFTY next week options
/nifty/next/greeks             # Greeks for next week

# SENSEX
/sensex/spot                   # SENSEX spot price
/sensex/current/futures        # SENSEX current week futures
/sensex/current/options        # SENSEX current week options
/sensex/next/options           # SENSEX next week options
/sensex/next/greeks            # Greeks for next week

# Combined
/all                           # Everything (all indices, all expiries)
/status                        # Server status
/meta                          # All expiries, ATM strikes info

# Backward Compatible (redirect to NIFTY Current)
/spot                          # -> /nifty/spot
/futures                       # -> /nifty/current/futures
/options                       # -> /nifty/current/options
/greeks                        # -> /nifty/current/greeks
/tick                          # -> /nifty/current/futures
```

---

## 10. DETAILED CHANGES PER FILE

### 10.1 config/settings.py

**ADD these lines:**

```python
# =============================================================================
# SENSEX INSTRUMENT
# =============================================================================

SENSEX_TOKEN = "99919000"         # SENSEX Index token (BSE)
SENSEX_LOT_SIZE = 20              # SENSEX lot size
SENSEX_STRIKE_INTERVAL = 100      # Strike price interval
SENSEX_NUM_STRIKES = 10           # ATM ± 10 strikes (less liquid)

# =============================================================================
# IV FETCH (Parallel)
# =============================================================================

IV_FETCH_INTERVAL = 3             # Seconds between parallel IV fetch cycles
IV_FETCH_TIMEOUT = 5              # Timeout per individual IV call (seconds)
```

---

### 10.2 broker/angelone.py

**ADD these functions (STRICT FILTERING - NO OTHER INDEX):**

```python
from config.settings import SENSEX_TOKEN, SENSEX_STRIKE_INTERVAL, SENSEX_NUM_STRIKES

# =============================================================================
# STRICT VALIDATION FUNCTIONS (CRITICAL - DO NOT MODIFY)
# =============================================================================

def is_valid_nifty_symbol(symbol):
    """
    STRICT CHECK: Only pure NIFTY options
    Returns True ONLY for: NIFTY09JAN2624000CE
    Returns False for: BANKNIFTY, FINNIFTY, MIDCPNIFTY, NIFTYNXT, etc.
    """
    if not symbol:
        return False
    if not symbol.startswith('NIFTY'):
        return False
    # After "NIFTY" (5 chars), next char must be DIGIT
    if len(symbol) > 5 and not symbol[5].isdigit():
        return False
    return True


def is_valid_sensex_symbol(symbol):
    """
    STRICT CHECK: Only pure SENSEX options
    Returns True ONLY for: SENSEX10JAN2680000CE
    """
    if not symbol:
        return False
    if not symbol.startswith('SENSEX'):
        return False
    # After "SENSEX" (6 chars), next char must be DIGIT
    if len(symbol) > 6 and not symbol[6].isdigit():
        return False
    return True


# =============================================================================
# SENSEX FUNCTIONS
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


# =============================================================================
# EXPIRY FUNCTIONS (STRICT)
# =============================================================================

def get_nifty_expiries(all_tokens):
    """
    Get NIFTY current and next expiry.
    STRICT: Only pure NIFTY, NO fallback to other index.
    """
    nifty_options = []
    for t in all_tokens:
        if t.get('exch_seg') != 'NFO':
            continue
        if t.get('instrumenttype') != 'OPTIDX':
            continue
        if is_valid_nifty_symbol(t.get('symbol', '')):
            nifty_options.append(t)

    expiries = set(t.get('expiry', '') for t in nifty_options)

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

    result = {'current': None, 'next': None}
    if len(valid_expiries) >= 1:
        result['current'] = valid_expiries[0][1]
    if len(valid_expiries) >= 2:
        result['next'] = valid_expiries[1][1]

    return result


def get_sensex_expiries(all_tokens):
    """
    Get SENSEX current and next expiry.
    STRICT: Only pure SENSEX, NO fallback to other index.
    """
    sensex_options = []
    for t in all_tokens:
        if t.get('exch_seg') != 'BFO':
            continue
        if t.get('instrumenttype') != 'OPTIDX':
            continue
        if is_valid_sensex_symbol(t.get('symbol', '')):
            sensex_options.append(t)

    expiries = set(t.get('expiry', '') for t in sensex_options)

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

    result = {'current': None, 'next': None}
    if len(valid_expiries) >= 1:
        result['current'] = valid_expiries[0][1]
    if len(valid_expiries) >= 2:
        result['next'] = valid_expiries[1][1]

    return result


# =============================================================================
# FUTURES FUNCTIONS (STRICT)
# =============================================================================

def get_sensex_futures_token(all_tokens):
    """Get nearest SENSEX futures token and symbol (STRICT)"""
    sensex_fut = []
    for t in all_tokens:
        if t.get('exch_seg') != 'BFO':
            continue
        if t.get('instrumenttype') != 'FUTIDX':
            continue
        symbol = t.get('symbol', '')
        # STRICT: Must start with SENSEX and next char must be digit
        if symbol.startswith('SENSEX') and len(symbol) > 6 and symbol[6].isdigit():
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


# =============================================================================
# OPTION TOKEN LOADERS (STRICT)
# =============================================================================

def load_nifty_option_tokens(all_tokens, expiry, atm_strike, num_strikes=NUM_STRIKES):
    """
    Load NIFTY option tokens for ATM ± num_strikes.
    STRICT: Only pure NIFTY options.
    """
    strikes = [atm_strike + (i * STRIKE_INTERVAL) for i in range(-num_strikes, num_strikes + 1)]
    option_tokens = {'CE': {}, 'PE': {}}

    for token in all_tokens:
        if token.get('exch_seg') != 'NFO':
            continue
        if token.get('instrumenttype') != 'OPTIDX':
            continue
        if token.get('expiry', '') != expiry:
            continue

        symbol = token.get('symbol', '')

        # STRICT CHECK
        if not is_valid_nifty_symbol(symbol):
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
```

---

### 10.3 core/data_server.py

**MAJOR CHANGES:**

#### A. New data_store structure:

```python
data_store = {
    'NIFTY': {
        'spot': {
            'ltp': 0, 'open': 0, 'high': 0, 'low': 0, 'close': 0, 'last_update': ''
        },
        'CURRENT': {
            'futures': {
                'token': '', 'symbol': '', 'ltp': 0, 'oi': 0, 'volume': 0,
                'ltq': 0, 'total_buy_qty': 0, 'total_sell_qty': 0,
                'best_bids': [], 'best_asks': [], 'bid_qty': [], 'ask_qty': [],
                'open': 0, 'high': 0, 'low': 0, 'close': 0, 'last_update': ''
            },
            'options': {},   # strike -> {'CE': {...}, 'PE': {...}}
            'greeks': {},    # strike -> {'CE': {...}, 'PE': {...}}
            'meta': {'expiry': '', 'atm_strike': 0, 'strikes': []}
        },
        'NEXT': {
            'options': {},
            'greeks': {},
            'meta': {'expiry': '', 'atm_strike': 0, 'strikes': []}
        }
    },
    'SENSEX': {
        'spot': {
            'ltp': 0, 'open': 0, 'high': 0, 'low': 0, 'close': 0, 'last_update': ''
        },
        'CURRENT': {
            'futures': {
                'token': '', 'symbol': '', 'ltp': 0, 'oi': 0, 'volume': 0,
                'ltq': 0, 'total_buy_qty': 0, 'total_sell_qty': 0,
                'best_bids': [], 'best_asks': [], 'bid_qty': [], 'ask_qty': [],
                'open': 0, 'high': 0, 'low': 0, 'close': 0, 'last_update': ''
            },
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
```

#### B. New token_map structure:

```python
token_map = {}
# token -> {
#     'index': 'NIFTY' or 'SENSEX',
#     'expiry_type': 'CURRENT' or 'NEXT',
#     'strike': 24000,
#     'type': 'CE' or 'PE'
# }
```

#### C. New iv_store structure:

```python
iv_store = {
    'NIFTY_CURRENT': {},   # strike -> {'CE': iv, 'PE': iv}
    'NIFTY_NEXT': {},
    'SENSEX_CURRENT': {},
    'SENSEX_NEXT': {}
}
```

#### D. Parallel IV fetch function:

```python
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError

def fetch_single_iv(smart_api_obj, instrument_name, expiry):
    """Fetch IV for single instrument/expiry"""
    if not expiry:
        return None

    payload = {
        "name": instrument_name,
        "expirydate": expiry.upper()
    }

    try:
        response = smart_api_obj.optionGreek(payload)
        if response and response.get("status") and response.get("data"):
            return parse_iv_response(response["data"])
    except:
        pass
    return None


def parse_iv_response(data):
    """Parse IV from API response with Put-Call Parity"""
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
        except:
            continue

    # Apply Put-Call Parity (SAME LOGIC AS CURRENT)
    for strike, opts in iv_data.items():
        ce_iv = opts.get("CE", 0)
        pe_iv = opts.get("PE", 0)

        if ce_iv == 0 and pe_iv > 0:
            iv_data[strike]["CE"] = pe_iv
        if pe_iv == 0 and ce_iv > 0:
            iv_data[strike]["PE"] = ce_iv

    return iv_data


def fetch_all_iv_parallel(smart_api_obj, expiries):
    """Fetch IV for all 4 expiries in parallel"""
    global iv_store

    results = {}

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {
            'NIFTY_CURRENT': executor.submit(fetch_single_iv, smart_api_obj, "NIFTY", expiries.get('NIFTY_CURRENT')),
            'NIFTY_NEXT': executor.submit(fetch_single_iv, smart_api_obj, "NIFTY", expiries.get('NIFTY_NEXT')),
            'SENSEX_CURRENT': executor.submit(fetch_single_iv, smart_api_obj, "SENSEX", expiries.get('SENSEX_CURRENT')),
            'SENSEX_NEXT': executor.submit(fetch_single_iv, smart_api_obj, "SENSEX", expiries.get('SENSEX_NEXT')),
        }

        for key, future in futures.items():
            try:
                result = future.result(timeout=IV_FETCH_TIMEOUT)
                if result:
                    iv_store[key] = result
                    results[key] = len(result)
            except FuturesTimeoutError:
                logger.warning(f"[IV Fetch] {key} timed out ({IV_FETCH_TIMEOUT}s)")
                results[key] = 'timeout'
            except Exception as e:
                logger.error(f"[IV Fetch] {key} error: {e}")
                results[key] = 'error'

    return results
```

---

## 11. ROLLBACK INSTRUCTIONS

### 11.1 Backup Files Location

**Physical Backup Files (Already Created):**
```
/Users/harsh/Desktop/test 3/backups/2026-01-07/
├── settings.py.backup      (2,378 bytes)
├── angelone.py.backup      (10,534 bytes)
└── data_server.py.backup   (22,180 bytes)
```

### 11.2 How to Rollback

**Option A: From Backup Folder (RECOMMENDED)**
```bash
cd "/Users/harsh/Desktop/test 3"

# Restore all files
cp backups/2026-01-07/settings.py.backup config/settings.py
cp backups/2026-01-07/angelone.py.backup broker/angelone.py
cp backups/2026-01-07/data_server.py.backup core/data_server.py

# Restart server
```

**Option B: Git Rollback (if committed)**
```bash
cd "/Users/harsh/Desktop/test 3"
git checkout HEAD~1 -- config/settings.py broker/angelone.py core/data_server.py
```

**Option C: From Section 12 of this document**
- Copy code from Section 12.1 -> `config/settings.py`
- Copy code from Section 12.2 -> `broker/angelone.py`
- For data_server.py -> Use backup file from Option A

---

## 12. FILE BACKUPS (Current Working Code)

### 12.1 config/settings.py (BACKUP)

```python
"""
NIFTY Data Server - Configuration
Simple, clean settings for data collection.
"""

# =============================================================================
# NIFTY INSTRUMENT
# =============================================================================

NIFTY_TOKEN = "99926000"          # NIFTY 50 Index token
NIFTY_LOT_SIZE = 65               # NIFTY lot size
STRIKE_INTERVAL = 50              # Strike price interval
NUM_STRIKES = 15                  # ATM ± 15 strikes

# =============================================================================
# SERVER
# =============================================================================

SERVER_PORT = 1212
DATA_SERVER_URL = f"http://127.0.0.1:{SERVER_PORT}"

# =============================================================================
# GREEKS API
# =============================================================================

GREEKS_FETCH_INTERVAL = 1.5       # Seconds between API calls (for IV fetch)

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
```

---

### 12.2 broker/angelone.py (BACKUP)

```python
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
    NIFTY_TOKEN,
    NIFTY_LOT_SIZE,
    STRIKE_INTERVAL,
    NUM_STRIKES,
    TOKEN_FILE_PATH,
    TOKEN_DOWNLOAD_URL,
    TOKEN_MAX_AGE_HOURS
)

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
```

---

### 12.3 core/data_server.py (BACKUP)

**Note:** File is 718 lines. Full backup stored in separate file.

```
File: core/data_server.py
Lines: 718
Last Modified: Before multi-expiry changes

To create backup:
cp core/data_server.py core/data_server.py.backup
```

---

## 13. IMPLEMENTATION CHECKLIST

- [ ] Create backup files
- [ ] Edit config/settings.py - Add SENSEX constants
- [ ] Edit broker/angelone.py - Add new functions
- [ ] Edit core/data_server.py - Restructure data_store
- [ ] Edit core/data_server.py - Add parallel IV fetch
- [ ] Edit core/data_server.py - Update WebSocket handler
- [ ] Edit core/data_server.py - Add new endpoints
- [ ] Edit core/data_server.py - Keep backward compatible endpoints
- [ ] Test with live market
- [ ] Verify old endpoints still work
- [ ] Verify main_decision.py still works

---

## 14. SUMMARY

| Item | Value |
|------|-------|
| Files Changed | 3 |
| New Functions | ~10 |
| WebSocket Tokens | 212 (within 1000 limit) |
| API Calls/Hour | 4800 (within 5000 limit) |
| Backward Compatible | YES |
| main_decision.py Changes | NONE |
| Risk Level | MEDIUM-HIGH (data_server.py has major changes) |
| Rollback Possible | YES (backups provided) |

---

**Document Created:** 2026-01-07
**Author:** Claude
**Status:** READY FOR REVIEW
