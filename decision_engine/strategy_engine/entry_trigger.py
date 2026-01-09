# strategy_engine/entry_trigger.py
# Phase-5: Entry Trigger Logic

"""
ENTRY TRIGGER ENGINE

Question: "System bol raha hai STRATEGY = X, par trade kab open kare?"

ENTRY vs STRATEGY (Clear Difference):
    StrategySelector → Kya trade lena chahiye
    Entry Trigger    → Abhi lena chahiye ya rukna chahiye

ENTRY RULES:

RULE-0: Ek time par sirf 1 position
    - Already open → NO NEW ENTRY

RULE-1: NO_TRADE / IRON_CONDOR = NO ENTRY
    - Skip these strategies

RULE-2: Regime Stability
    - Already handled in strategy_selector (2 min same regime)

RULE-3: OrderFlow Rules
    - DEBIT/NAKED: INITIATIVE mandatory
    - CREDIT: INITIATIVE optional, but opposite INITIATIVE banned

RULE-4: NAKED Strict Rules
    - MOMENTUM_TREND only
    - BaseScore >= 60
    - GEX = SHORT_GAMMA

RULE-5: Wall Safety
    - Bullish + STRONG resistance <= 20 pts → SKIP
    - Bearish + STRONG support <= 20 pts → SKIP
"""


def should_open_position(strategy, regime, confidence, base_score,
                         of_bias, of_state, gex_mode, direction,
                         nearest_support, nearest_resistance,
                         wall_strength, ltp, position_tracker,
                         wall_distance_threshold=20):
    """
    Entry Trigger Decision Function

    Args:
        strategy: Strategy from strategy_selector (DEBIT_SPREAD_CALL, etc.)
        regime: Current regime (MOMENTUM_TREND, DIRECTIONAL_RANGE, etc.)
        confidence: LOW / MEDIUM / HIGH
        base_score: Current base score
        of_bias: OrderFlow bias (BULLISH / BEARISH / NEUTRAL)
        of_state: OrderFlow state (INITIATIVE / ABSORPTION / NONE)
        gex_mode: GEX mode (SHORT_GAMMA / LONG_GAMMA / NEUTRAL)
        direction: Trade direction (Bullish / Bearish)
        nearest_support: Nearest support wall strike
        nearest_resistance: Nearest resistance wall strike
        wall_strength: STRONG / WEAK / NORMAL
        ltp: Current price
        position_tracker: PositionTracker instance
        wall_distance_threshold: Distance within which wall blocks entry (20 pts)

    Returns:
        tuple: (allowed: bool, reason: str)
    """

    # ─────────────────────────────────────────
    # RULE-0: Already in position
    # ─────────────────────────────────────────
    if position_tracker.has_position():
        return False, "Position already open"

    # ─────────────────────────────────────────
    # RULE-1: Skip NO_TRADE and IRON_CONDOR
    # ─────────────────────────────────────────
    if strategy == "NO_TRADE":
        return False, "NO_TRADE strategy"

    if strategy == "IRON_CONDOR":
        return False, "IRON_CONDOR not implemented"

    # ─────────────────────────────────────────
    # RULE-2: Determine strategy type
    # ─────────────────────────────────────────
    strategy_type = _get_strategy_type(strategy)

    # ─────────────────────────────────────────
    # RULE-3: OrderFlow Rules (Strategy-specific)
    # ─────────────────────────────────────────

    # DEBIT: INITIATIVE mandatory
    if strategy_type == "DEBIT":
        if of_state != "INITIATIVE":
            return False, "DEBIT needs INITIATIVE"

    # NAKED: INITIATIVE mandatory
    if strategy_type == "NAKED":
        if of_state != "INITIATIVE":
            return False, "NAKED needs INITIATIVE"

    # CREDIT: Opposite INITIATIVE banned
    if strategy_type == "CREDIT":
        opposite_initiative = (
            (direction == "Bullish" and of_bias == "BEARISH" and of_state == "INITIATIVE") or
            (direction == "Bearish" and of_bias == "BULLISH" and of_state == "INITIATIVE")
        )
        if opposite_initiative:
            return False, "Opposite INITIATIVE - no CREDIT entry"

    # ─────────────────────────────────────────
    # RULE-4: NAKED Strict Rules
    # ─────────────────────────────────────────
    if strategy_type == "NAKED":
        if regime != "MOMENTUM_TREND":
            return False, "NAKED only in MOMENTUM_TREND"

        if abs(base_score) < 60:
            return False, f"NAKED needs score >= 60, got {base_score}"

        if gex_mode != "SHORT_GAMMA":
            return False, "NAKED only in SHORT_GAMMA"

    # ─────────────────────────────────────────
    # RULE-5: Wall Safety
    # ─────────────────────────────────────────

    # Bullish entry + STRONG resistance nearby → SKIP
    if direction == "Bullish" and nearest_resistance and wall_strength == "STRONG":
        distance = nearest_resistance - ltp
        if distance <= wall_distance_threshold:
            return False, f"STRONG resistance {distance:.0f} pts away"

    # Bearish entry + STRONG support nearby → SKIP
    if direction == "Bearish" and nearest_support and wall_strength == "STRONG":
        distance = ltp - nearest_support
        if distance <= wall_distance_threshold:
            return False, f"STRONG support {distance:.0f} pts away"

    # ─────────────────────────────────────────
    # ALL CHECKS PASSED → ENTRY ALLOWED
    # ─────────────────────────────────────────
    return True, "ENTRY_ALLOWED"


def _get_strategy_type(strategy):
    """
    Get strategy type from strategy name

    DEBIT: DEBIT_SPREAD_CALL, DEBIT_SPREAD_PUT
    CREDIT: CREDIT_SPREAD_CALL, CREDIT_SPREAD_PUT
    NAKED: NAKED_CALL, NAKED_PUT
    """
    if strategy in ["DEBIT_SPREAD_CALL", "DEBIT_SPREAD_PUT"]:
        return "DEBIT"
    elif strategy in ["CREDIT_SPREAD_CALL", "CREDIT_SPREAD_PUT"]:
        return "CREDIT"
    elif strategy in ["NAKED_CALL", "NAKED_PUT"]:
        return "NAKED"
    else:
        return "UNKNOWN"
