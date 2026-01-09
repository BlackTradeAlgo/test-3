# strategy_engine/exit_engine.py
# Phase-5: Exit Decision Logic

from config.risk_config import CREDIT_EXIT_TIME

"""
EXIT ENGINE - DECISION TREE

Question: "Jo reason se trade liya tha, kya woh abhi bhi zinda hai?"

STEP-1: HARD INVALIDATION (Immediate Full Exit)
    - Regime Collapse: MOMENTUM_TREND → BALANCED_RANGE
    - GEX Flip Against: SHORT_GAMMA → LONG_GAMMA
    - OrderFlow Aggressive Opposite: opposite direction + INITIATIVE

STEP-1.5: CREDIT TIME EXIT
    - CREDIT spreads must exit by 14:45 (late day gamma risk)

STEP-2: STRUCTURAL RISK (Partial / Modify)
    Case A: CREDIT Momentum Reversal
        - Opposite INITIATIVE = instant exit (even if wall present)
    Case B: CREDIT Wall Break Risk
        - Weak/Normal wall + SHORT_GAMMA = exit
    Case C: Strong Wall Ahead (Debit/Naked)
        - Wall ≤20 pts + STRONG = partial exit / convert
    Case D: Momentum Weakening
        - ABSORPTION + Score drops = trail tighter

STEP-3: PROFIT PROTECTION / TRAILING
    - MOMENTUM_TREND: Hold till structure breaks
    - DIRECTIONAL_RANGE: Small expectations, fast book

GOLDEN RULE:
    Entry Engine: "Kya lena hai?"
    Exit Engine:  "Abhi rehna chahiye ya nahi?"
    Dono ALAG brains hain.

CREDIT SPECIAL RULES:
    1. Time Exit: Must exit by 14:45 (gamma spike risk)
    2. Momentum Reversal: Opposite INITIATIVE = instant death
    3. Wall Break Risk: Weak wall + SHORT_GAMMA = unsafe
"""


class ExitEngine:
    """
    Exit Decision Engine

    Evaluates whether to exit, hold, or modify existing position
    based on current market conditions vs entry conditions.

    Does NOT create new signals.
    Only judges existing position.
    """

    def __init__(self, wall_distance_threshold=20):
        """
        Args:
            wall_distance_threshold: Distance within which wall affects exit
        """
        self.wall_distance_threshold = wall_distance_threshold

    def evaluate(self, entry_context, current_regime, market_mode, direction,
                 base_score, of_bias, of_state, gex_mode,
                 nearest_support, nearest_resistance, wall_strength, ltp,
                 spot_ltp=None, current_minute=None):
        """
        Main exit evaluation function

        Args:
            entry_context: dict from PositionTracker.get_entry_context()
            current_regime: Current regime from strategy_selector
            market_mode: Current market mode
            direction: Current direction
            base_score: Current base score
            of_bias: Current OrderFlow bias
            of_state: Current OrderFlow state
            gex_mode: Current GEX mode
            nearest_support: Nearest support wall
            nearest_resistance: Nearest resistance wall
            wall_strength: Current wall strength
            ltp: Current FUTURES price
            spot_ltp: Current SPOT price (for wall distance calculation)
            current_minute: Current time (e.g., "14:45")

        Returns:
            dict with action, reason, details
        """
        if entry_context is None:
            return {"action": "NO_POSITION", "reason": "No open position", "details": ""}

        # Extract entry data
        entry_regime = entry_context["entry_regime"]
        entry_gex_mode = entry_context["entry_gex_mode"]
        entry_direction = entry_context["direction"]
        strategy_type = entry_context["strategy_type"]

        # ─────────────────────────────────────────
        # STEP-1: HARD INVALIDATION (Immediate Exit)
        # ─────────────────────────────────────────
        hard_exit = self._check_hard_invalidation(
            entry_regime, entry_gex_mode, entry_direction,
            current_regime, gex_mode, of_bias, of_state
        )
        if hard_exit:
            return hard_exit

        # ─────────────────────────────────────────
        # STEP-1.5: CREDIT TIME EXIT (Late Day Risk)
        # ─────────────────────────────────────────
        if strategy_type == "CREDIT" and current_minute:
            if current_minute >= CREDIT_EXIT_TIME:
                return {
                    "action": "FULL_EXIT",
                    "reason": "TIME_EXIT",
                    "details": f"Late day gamma risk - Credit must exit by {CREDIT_EXIT_TIME}"
                }

        # ─────────────────────────────────────────
        # STEP-2: STRUCTURAL RISK (Partial / Modify)
        # ─────────────────────────────────────────
        structural_risk = self._check_structural_risk(
            entry_direction, strategy_type, base_score,
            of_bias, of_state, gex_mode, ltp,
            nearest_support, nearest_resistance, wall_strength,
            spot_ltp=spot_ltp
        )
        if structural_risk:
            return structural_risk

        # ─────────────────────────────────────────
        # STEP-3: PROFIT PROTECTION
        # ─────────────────────────────────────────
        profit_action = self._check_profit_protection(
            entry_regime, current_regime, base_score, of_state
        )
        if profit_action:
            return profit_action

        # ─────────────────────────────────────────
        # DEFAULT: HOLD
        # ─────────────────────────────────────────
        return {
            "action": "HOLD",
            "reason": "Entry logic valid",
            "details": f"Regime: {current_regime}, GEX: {gex_mode}"
        }

    # ─────────────────────────────────────────────────────────────────
    # STEP-1: HARD INVALIDATION
    # ─────────────────────────────────────────────────────────────────

    def _check_hard_invalidation(self, entry_regime, entry_gex_mode, entry_direction,
                                  current_regime, gex_mode, of_bias, of_state):
        """
        Check for immediate exit conditions

        Rule 1: Regime Collapse (MOMENTUM → BALANCED)
        Rule 2: GEX Flip Against (SHORT_GAMMA → LONG_GAMMA)
        Rule 3: OrderFlow Aggressive Opposite
        """

        # Rule 1: Regime Collapse
        if entry_regime == "MOMENTUM_TREND" and current_regime == "BALANCED_RANGE":
            return {
                "action": "FULL_EXIT",
                "reason": "REGIME_COLLAPSE",
                "details": f"{entry_regime} → {current_regime}"
            }

        # Rule 2: GEX Flip Against You
        if entry_gex_mode == "SHORT_GAMMA" and gex_mode == "LONG_GAMMA":
            return {
                "action": "FULL_EXIT",
                "reason": "GEX_FLIP",
                "details": f"{entry_gex_mode} → {gex_mode}"
            }

        # Rule 3: OrderFlow Aggressive Opposite
        of_opposite = (
            (entry_direction == "Bullish" and of_bias == "BEARISH") or
            (entry_direction == "Bearish" and of_bias == "BULLISH")
        )
        if of_opposite and of_state == "INITIATIVE":
            return {
                "action": "FULL_EXIT",
                "reason": "OF_AGGRESSIVE_OPPOSITE",
                "details": f"Entry: {entry_direction}, OF: {of_bias} + INITIATIVE"
            }

        return None

    # ─────────────────────────────────────────────────────────────────
    # STEP-2: STRUCTURAL RISK
    # ─────────────────────────────────────────────────────────────────

    def _check_structural_risk(self, entry_direction, strategy_type, base_score,
                                of_bias, of_state, gex_mode, ltp,
                                nearest_support, nearest_resistance, wall_strength,
                                spot_ltp=None):
        """
        Check for structural risk conditions

        Case A: Credit Momentum Reversal (opposite INITIATIVE)
        Case B: Credit Wall Break Risk (weak wall + SHORT_GAMMA)
        Case C: Strong Wall Ahead
        Case D: Momentum Weakening
        """

        # ─────────────────────────────────────────
        # Case A: CREDIT Momentum Reversal
        # ─────────────────────────────────────────
        # Opposite INITIATIVE is deadly for Credit spreads
        if strategy_type == "CREDIT":
            opposite = (
                (entry_direction == "Bullish" and of_bias == "BEARISH") or
                (entry_direction == "Bearish" and of_bias == "BULLISH")
            )
            if opposite and of_state == "INITIATIVE":
                return {
                    "action": "FULL_EXIT",
                    "reason": "CREDIT_MOMENTUM_REVERSAL",
                    "details": f"Opposite INITIATIVE against credit - {of_bias}"
                }

        # ─────────────────────────────────────────
        # Case B: CREDIT Wall Break Risk
        # ─────────────────────────────────────────
        # Weak/Normal wall + SHORT_GAMMA = breakout risk
        # BUT only if SPOT is actually near a wall (within 30 pts)
        if strategy_type == "CREDIT" and gex_mode == "SHORT_GAMMA":
            # Use SPOT for wall distance (walls are SPOT-based from GEX)
            # Fallback to FUTURES ltp if spot not available
            price_for_wall_check = spot_ltp if spot_ltp else ltp

            # Calculate distance from nearest walls using SPOT
            WALL_DANGER_ZONE = 30  # pts - only exit if within this distance

            support_distance = float('inf')
            resistance_distance = float('inf')

            if nearest_support:
                support_distance = price_for_wall_check - nearest_support

            if nearest_resistance:
                resistance_distance = nearest_resistance - price_for_wall_check

            min_wall_distance = min(support_distance, resistance_distance)

            # Only trigger WALL_BREAK_RISK if actually near a wall
            if min_wall_distance < WALL_DANGER_ZONE:
                wall_type = "support" if support_distance < resistance_distance else "resistance"
                return {
                    "action": "FULL_EXIT",
                    "reason": "WALL_BREAK_RISK",
                    "details": f"SPOT {min_wall_distance:.0f} pts from {wall_type} wall in SHORT_GAMMA"
                }
            # If SPOT is safely between walls (>30 pts from both), DON'T EXIT
            # Even if wall_strength is WEAK, distance matters more

        # ─────────────────────────────────────────
        # Case C: Strong Wall Ahead (within threshold)
        # ─────────────────────────────────────────
        if entry_direction == "Bullish" and nearest_resistance:
            distance = nearest_resistance - ltp
            if distance <= self.wall_distance_threshold and wall_strength == "STRONG":
                if gex_mode in ["LONG_GAMMA", "NEUTRAL"]:
                    return self._get_wall_action(strategy_type, "resistance", distance)

        if entry_direction == "Bearish" and nearest_support:
            distance = ltp - nearest_support
            if distance <= self.wall_distance_threshold and wall_strength == "STRONG":
                if gex_mode in ["LONG_GAMMA", "NEUTRAL"]:
                    return self._get_wall_action(strategy_type, "support", distance)

        # ─────────────────────────────────────────
        # Case D: Momentum Weakening (but not opposite)
        # ─────────────────────────────────────────
        if of_state == "ABSORPTION" and abs(base_score) < 20:
            return {
                "action": "TRAIL_TIGHTER",
                "reason": "MOMENTUM_WEAKENING",
                "details": f"Score: {base_score}, OF: ABSORPTION"
            }

        return None

    def _get_wall_action(self, strategy_type, wall_type, distance):
        """Get action based on strategy type when wall is ahead"""

        if strategy_type == "DEBIT":
            return {
                "action": "PARTIAL_EXIT",
                "reason": "STRONG_WALL_AHEAD",
                "details": f"{wall_type.upper()} wall {distance:.0f} pts away - Book 50%"
            }

        if strategy_type == "NAKED":
            return {
                "action": "CONVERT_TO_SPREAD",
                "reason": "STRONG_WALL_AHEAD",
                "details": f"{wall_type.upper()} wall {distance:.0f} pts away - Add hedge"
            }

        if strategy_type == "CREDIT":
            # Wall is friend for credit spreads
            return {
                "action": "HOLD",
                "reason": "WALL_PROTECTION",
                "details": f"{wall_type.upper()} wall protecting position"
            }

        return None

    # ─────────────────────────────────────────────────────────────────
    # STEP-3: PROFIT PROTECTION
    # ─────────────────────────────────────────────────────────────────

    def _check_profit_protection(self, entry_regime, current_regime, base_score, of_state):
        """
        Check profit protection conditions

        MOMENTUM_TREND: Hold till structure breaks
        DIRECTIONAL_RANGE: Small expectations, fast book
        """

        # DIRECTIONAL_RANGE trades - small expectations
        if entry_regime == "DIRECTIONAL_RANGE":
            if abs(base_score) < 10:
                return {
                    "action": "CONSIDER_EXIT",
                    "reason": "WEAK_SCORE",
                    "details": f"DIRECTIONAL trade, score dropped to {base_score}"
                }

        # MOMENTUM trades - hold unless structure breaks
        if entry_regime == "MOMENTUM_TREND":
            # If still in momentum, hold
            if current_regime == "MOMENTUM_TREND" and of_state == "INITIATIVE":
                return {
                    "action": "HOLD_STRONG",
                    "reason": "MOMENTUM_INTACT",
                    "details": "INITIATIVE continuing, hold position"
                }

        return None
