# decision_engine/base_score.py

def calculate_base_score(candle, atm_iv_now, atm_iv_prev, atm_ce_delta):
    """
    Calculate Base Score (-100 to +100)

    Args:
        candle: 1-min candle dict with open, close, oi_open, oi_close
        atm_iv_now: Current ATM IV
        atm_iv_prev: Previous minute ATM IV
        atm_ce_delta: ATM CE delta (0 to 1)

    Returns:
        score: Integer between -100 and +100
    """
    score = 0

    # ==========================================================================
    # 1. PRICE + OI LOGIC (Correct Bullish/Bearish Mapping)
    # ==========================================================================
    #
    # | Price  | OI     | Interpretation    | Score |
    # |--------|--------|-------------------|-------|
    # | UP     | UP     | Long Buildup      | +30   |
    # | DOWN   | UP     | Short Buildup     | -30   |
    # | UP     | DOWN   | Short Covering    | +20   |
    # | DOWN   | DOWN   | Long Unwinding    | -20   |
    #
    price_change = candle["close"] - candle["open"]
    oi_change = candle["oi_close"] - candle["oi_open"]

    # FIX 1: Range-relative threshold (not hard 5 points)
    # Small candle = stricter, Big candle = flexible
    candle_range = candle.get("range", abs(candle["high"] - candle["low"]))
    price_threshold = max(5, candle_range * 0.3)

    if price_change > price_threshold and oi_change > 0:
        # Long Buildup - Bullish
        score += 30
    elif price_change < -price_threshold and oi_change > 0:
        # Short Buildup - Bearish
        score -= 30
    elif price_change > price_threshold and oi_change < 0:
        # Short Covering - Bullish
        score += 20
    elif price_change < -price_threshold and oi_change < 0:
        # Long Unwinding - Bearish
        score -= 20

    # ==========================================================================
    # 2. IV LOGIC - FIX 3: Use percentage for consistency with market_mode
    # ==========================================================================
    if atm_iv_prev is not None and atm_iv_prev > 0:
        iv_pct_change = ((atm_iv_now - atm_iv_prev) / atm_iv_prev) * 100

        if iv_pct_change > 0.3:
            # IV increasing significantly
            if price_change > 0:
                score += 20  # IV up + Price up = Strong bullish
            else:
                score -= 20  # IV up + Price down = Fear/bearish
        elif iv_pct_change < -0.3:
            # IV decreasing significantly
            if price_change > 0:
                score += 10  # IV down + Price up = Calm bullish
            else:
                score -= 10  # IV down + Price down = Calm bearish

    # ==========================================================================
    # 3. DELTA LOGIC - FIX 2: Reduced contribution (bias confirmation only)
    # ==========================================================================
    #
    # Delta > 0.55 = Bullish bias
    # Delta < 0.45 = Bearish bias
    # Delta ~ 0.50 = Neutral
    #
    # NOTE: Delta is slow-moving, Price+OI already captures direction
    # Delta should confirm bias, not amplify score
    #
    if atm_ce_delta is not None:
        if atm_ce_delta > 0.60:
            score += 20  # Strong bullish (was 30)
        elif atm_ce_delta > 0.52:
            score += 10  # Mild bullish (was 15)
        elif atm_ce_delta < 0.40:
            score -= 20  # Strong bearish (was 30)
        elif atm_ce_delta < 0.48:
            score -= 10  # Mild bearish (was 15)

    # ==========================================================================
    # CLAMP SCORE TO -100 to +100
    # ==========================================================================
    return max(-100, min(100, score))
