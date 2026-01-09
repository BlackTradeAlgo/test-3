"""
Black-Scholes Greeks Calculator
Calculates Delta, Gamma, Theta, Vega using IV from API
"""

import math
from datetime import datetime


def norm_cdf(x):
    """Standard normal cumulative distribution function"""
    return (1.0 + math.erf(x / math.sqrt(2.0))) / 2.0


def norm_pdf(x):
    """Standard normal probability density function"""
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def calculate_d1_d2(S, K, T, r, sigma):
    """
    Calculate d1 and d2 for Black-Scholes formula

    Args:
        S: Spot price
        K: Strike price
        T: Time to expiry (in years)
        r: Risk-free rate (decimal, e.g., 0.065 for 6.5%)
        sigma: Implied volatility (decimal, e.g., 0.15 for 15%)

    Returns:
        (d1, d2) tuple
    """
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        return 0, 0

    sqrt_T = math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * sqrt_T)
    d2 = d1 - sigma * sqrt_T

    return d1, d2


def calculate_delta(S, K, T, r, sigma, option_type):
    """
    Calculate Delta

    Call Delta: N(d1) -> Range [0, 1]
    Put Delta: N(d1) - 1 -> Range [-1, 0]
    """
    d1, d2 = calculate_d1_d2(S, K, T, r, sigma)

    if d1 == 0 and d2 == 0:
        return 0.5 if option_type == 'CE' else -0.5

    if option_type == 'CE':
        return norm_cdf(d1)
    else:  # PE
        return norm_cdf(d1) - 1


def calculate_gamma(S, K, T, r, sigma):
    """
    Calculate Gamma (same for CE and PE)

    Gamma = N'(d1) / (S * sigma * sqrt(T))
    """
    d1, d2 = calculate_d1_d2(S, K, T, r, sigma)

    if T <= 0 or sigma <= 0 or S <= 0:
        return 0

    return norm_pdf(d1) / (S * sigma * math.sqrt(T))


def calculate_theta(S, K, T, r, sigma, option_type):
    """
    Calculate Theta (per day)

    Returns negative value (time decay)
    """
    d1, d2 = calculate_d1_d2(S, K, T, r, sigma)

    if T <= 0 or sigma <= 0:
        return 0

    sqrt_T = math.sqrt(T)

    # Common part for both CE and PE
    common = -(S * norm_pdf(d1) * sigma) / (2 * sqrt_T)

    if option_type == 'CE':
        theta = common - r * K * math.exp(-r * T) * norm_cdf(d2)
    else:  # PE
        theta = common + r * K * math.exp(-r * T) * norm_cdf(-d2)

    # Convert to per-day (divide by 365)
    theta_per_day = theta / 365

    return theta_per_day


def calculate_vega(S, K, T, r, sigma):
    """
    Calculate Vega (same for CE and PE)

    Returns vega per 1% change in IV
    """
    d1, d2 = calculate_d1_d2(S, K, T, r, sigma)

    if T <= 0:
        return 0

    # Vega = S * sqrt(T) * N'(d1)
    vega = S * math.sqrt(T) * norm_pdf(d1)

    # Convert to per 1% IV change (divide by 100)
    vega_per_percent = vega / 100

    return vega_per_percent


def calculate_time_to_expiry(expiry_str, expiry_hour=15, expiry_minute=30):
    """
    Calculate time to expiry in years

    Args:
        expiry_str: Expiry date string (e.g., "02Jan2026" or "02JAN2026")
        expiry_hour: Expiry hour (default 15 for 3 PM)
        expiry_minute: Expiry minute (default 30)

    Returns:
        Time to expiry in years (minimum 0.0001 to avoid division by zero)
    """
    try:
        # Handle both cases: "02Jan2026" and "02JAN2026"
        expiry_str_title = expiry_str[:2] + expiry_str[2:5].title() + expiry_str[5:]
        expiry_date = datetime.strptime(expiry_str_title, "%d%b%Y")

        # Set expiry time
        expiry_date = expiry_date.replace(hour=expiry_hour, minute=expiry_minute, second=0)

        now = datetime.now()

        # Calculate difference in seconds
        diff_seconds = (expiry_date - now).total_seconds()

        # Convert to years (365.25 days per year for precision)
        T = diff_seconds / (365.25 * 24 * 60 * 60)

        # Minimum value to avoid division by zero
        return max(T, 0.0001)

    except Exception:
        # Return 1 day as fallback
        return 1 / 365.25


def calculate_all_greeks(spot, strike, expiry, iv, option_type, risk_free_rate=0.065):
    """
    Calculate all Greeks for an option

    Args:
        spot: Current spot price
        strike: Strike price
        expiry: Expiry date string (e.g., "02Jan2026")
        iv: Implied volatility from API (percentage, e.g., 15.5 for 15.5%)
        option_type: 'CE' or 'PE'
        risk_free_rate: Risk-free rate (default 6.5%)

    Returns:
        Dictionary with delta, gamma, theta, vega
    """
    # Convert IV from percentage to decimal
    sigma = iv / 100.0 if iv > 0 else 0.001

    # Calculate time to expiry
    T = calculate_time_to_expiry(expiry)

    # Input validation
    if spot <= 0 or strike <= 0 or sigma <= 0:
        return {
            'delta': 0.5 if option_type == 'CE' else -0.5,
            'gamma': 0,
            'theta': 0,
            'vega': 0
        }

    S = float(spot)
    K = float(strike)
    r = float(risk_free_rate)

    return {
        'delta': round(calculate_delta(S, K, T, r, sigma, option_type), 4),
        'gamma': round(calculate_gamma(S, K, T, r, sigma), 6),
        'theta': round(calculate_theta(S, K, T, r, sigma, option_type), 2),
        'vega': round(calculate_vega(S, K, T, r, sigma), 2)
    }


# =============================================================================
# IV CALCULATION FROM OPTION PRICE (For SENSEX - API doesn't provide IV)
# =============================================================================

# Constants for IV calculation
IV_MIN = 0.05       # 5% minimum IV
IV_MAX = 1.50       # 150% maximum IV
IV_INITIAL = 0.20   # 20% initial guess
IV_TOLERANCE = 0.0001  # Convergence tolerance
IV_MAX_ITERATIONS = 50  # Max Newton-Raphson iterations
TIME_FLOOR = 0.003  # Minimum time (≈1 day) for expiry day handling


def calculate_option_price(S, K, T, r, sigma, option_type):
    """
    Calculate option price using Black-Scholes formula.

    Args:
        S: Spot price
        K: Strike price
        T: Time to expiry (years)
        r: Risk-free rate (decimal)
        sigma: Implied volatility (decimal)
        option_type: 'CE' or 'PE'

    Returns:
        Option price
    """
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        # Intrinsic value only
        if option_type == 'CE':
            return max(S - K, 0)
        else:
            return max(K - S, 0)

    d1, d2 = calculate_d1_d2(S, K, T, r, sigma)

    if option_type == 'CE':
        price = S * norm_cdf(d1) - K * math.exp(-r * T) * norm_cdf(d2)
    else:  # PE
        price = K * math.exp(-r * T) * norm_cdf(-d2) - S * norm_cdf(-d1)

    return max(price, 0)


def calculate_iv_from_price(option_price, spot, strike, expiry, option_type, risk_free_rate=0.065):
    """
    Calculate Implied Volatility from option price using Newton-Raphson method.
    Used for SENSEX where Angel One API doesn't provide IV.

    Features for expiry day handling:
    - Minimum time floor (TIME_FLOOR) to avoid division by zero
    - IV bounds (IV_MIN to IV_MAX) to prevent extreme values
    - Max iterations to prevent infinite loops
    - Intrinsic value check

    Args:
        option_price: Current market price of option
        spot: Current spot price
        strike: Strike price
        expiry: Expiry date string (e.g., "09Jan2026")
        option_type: 'CE' or 'PE'
        risk_free_rate: Risk-free rate (default 6.5%)

    Returns:
        Implied volatility as percentage (e.g., 15.5 for 15.5%), or 0 if calculation fails
    """
    if option_price <= 0 or spot <= 0 or strike <= 0:
        return 0

    S = float(spot)
    K = float(strike)
    r = float(risk_free_rate)
    market_price = float(option_price)

    # Calculate time to expiry with floor for expiry day
    T = calculate_time_to_expiry(expiry)
    T = max(T, TIME_FLOOR)  # Apply minimum time floor

    # Check intrinsic value
    if option_type == 'CE':
        intrinsic = max(S - K, 0)
    else:
        intrinsic = max(K - S, 0)

    # If option price is less than intrinsic value, return minimum IV
    if market_price < intrinsic:
        return IV_MIN * 100

    # If option price equals intrinsic (no time value), return minimum IV
    time_value = market_price - intrinsic
    if time_value < 0.01:  # Very small time value
        return IV_MIN * 100

    # Newton-Raphson iteration
    sigma = IV_INITIAL  # Initial guess

    for i in range(IV_MAX_ITERATIONS):
        # Calculate theoretical price at current sigma
        theo_price = calculate_option_price(S, K, T, r, sigma, option_type)

        # Calculate vega (derivative of price w.r.t sigma)
        d1, d2 = calculate_d1_d2(S, K, T, r, sigma)
        vega = S * math.sqrt(T) * norm_pdf(d1)

        # Avoid division by zero
        if vega < 0.0001:
            break

        # Price difference
        price_diff = theo_price - market_price

        # Check convergence
        if abs(price_diff) < IV_TOLERANCE:
            # Ensure IV is within bounds
            sigma = max(IV_MIN, min(sigma, IV_MAX))
            return round(sigma * 100, 2)  # Return as percentage

        # Newton-Raphson update
        sigma = sigma - price_diff / vega

        # Keep sigma within bounds
        sigma = max(IV_MIN, min(sigma, IV_MAX))

    # If didn't converge, return bounded sigma
    sigma = max(IV_MIN, min(sigma, IV_MAX))
    return round(sigma * 100, 2)
