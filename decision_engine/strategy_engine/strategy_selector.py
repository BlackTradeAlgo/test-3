# strategy_engine/strategy_selector.py
# Phase-5: Strategy Selection based on Market Regime

"""
REGIME DEFINITIONS:
    BALANCED_RANGE    - Market undecided, noise zyada, mean reversion zone
    DIRECTIONAL_RANGE - Bias hai, conviction nahi, whipsaw possible
    MOMENTUM_TREND    - Market ne decision le liya, price chase karta hai

STRATEGY OPTIONS:
    NO_TRADE          - Observe only
    IRON_CONDOR       - Neutral, range-bound
    CREDIT_SPREAD     - Mild directional (sell OTM)
    DEBIT_SPREAD      - Moderate directional (buy ATM/ITM, sell OTM)
    NAKED_CALL        - Strong bullish
    NAKED_PUT         - Strong bearish

CORE PHILOSOPHY:
    "Wrong trade rokna hai, perfect signal nahi dhundhna"
"""


class StrategySelector:
    """
    Selects trading strategy based on current market regime

    Uses:
        - BaseScore for conviction strength
        - MarketMode for regime type
        - OrderFlow for entry timing
        - GEX_MODE for dealer positioning
        - GEX_WALLS as filters (not signals)
        - StateStore for stability check
    """

    def __init__(self, stability_minutes=2, wall_distance_threshold=20):
        """
        Args:
            stability_minutes: Regime must be stable for N minutes before new entry
            wall_distance_threshold: Points within which wall affects strategy
        """
        self.stability_minutes = stability_minutes
        self.wall_distance_threshold = wall_distance_threshold

        # Track regime history for stability
        self.regime_history = []

    def decide(self, base_score, market_mode, direction, of_bias, of_state,
               gex_mode, nearest_support, nearest_resistance, wall_strength,
               ltp, prev_market_mode, prev_gex_mode):
        """
        Main decision function - called every minute

        Returns:
            dict with regime, strategy, confidence, reason
        """
        reasons = []

        # ─────────────────────────────────────────
        # STEP 1: Detect Current Regime
        # ─────────────────────────────────────────
        regime = self._detect_regime(
            base_score, market_mode, direction,
            of_bias, of_state, gex_mode, reasons
        )

        # ─────────────────────────────────────────
        # STEP 2: Check Regime Stability
        # ─────────────────────────────────────────
        is_stable = self._check_stability(regime, prev_market_mode)

        if not is_stable:
            reasons.append(f"Regime not stable (need {self.stability_minutes} min)")
            return {
                "regime": regime,
                "strategy": "NO_TRADE",
                "confidence": "LOW",
                "reason": reasons
            }

        reasons.append("Regime stable")

        # ─────────────────────────────────────────
        # STEP 3: Get Base Strategy for Regime
        # ─────────────────────────────────────────
        strategy, confidence = self._get_base_strategy(
            regime, direction, base_score, of_state, reasons
        )

        # ─────────────────────────────────────────
        # STEP 4: Apply GEX Wall Filter
        # ─────────────────────────────────────────
        strategy, confidence = self._apply_wall_filter(
            strategy, confidence, direction, ltp,
            nearest_support, nearest_resistance, wall_strength,
            gex_mode, reasons
        )

        return {
            "regime": regime,
            "strategy": strategy,
            "confidence": confidence,
            "reason": reasons
        }

    # ─────────────────────────────────────────────────────────────────
    # REGIME DETECTION
    # ─────────────────────────────────────────────────────────────────

    def _detect_regime(self, base_score, market_mode, direction,
                       of_bias, of_state, gex_mode, reasons):
        """
        Detect current market regime

        Priority: MOMENTUM_TREND > DIRECTIONAL_RANGE > BALANCED_RANGE
        """
        abs_score = abs(base_score)

        # ─────────────────────────────────────────
        # REGIME-3: MOMENTUM_TREND (Strongest)
        # ─────────────────────────────────────────
        # Conditions:
        #   - MarketMode = TREND
        #   - |BaseScore| >= 50
        #   - OrderFlow = INITIATIVE (same direction)
        #   - GEX_MODE = SHORT_GAMMA

        if market_mode == "TREND" and abs_score >= 50:
            # Check if OrderFlow aligns with direction
            of_aligned = (
                (direction == "Bullish" and of_bias == "BULLISH") or
                (direction == "Bearish" and of_bias == "BEARISH")
            )

            if of_aligned and of_state == "INITIATIVE" and gex_mode == "SHORT_GAMMA":
                reasons.append(f"TREND + BaseScore {base_score:+d} + OF aligned + SHORT_GAMMA")
                return "MOMENTUM_TREND"

            # Partial match - still MOMENTUM but lower confidence
            if of_aligned or gex_mode == "SHORT_GAMMA":
                reasons.append(f"TREND + BaseScore {base_score:+d} (partial confirmation)")
                return "MOMENTUM_TREND"

        # ─────────────────────────────────────────
        # REGIME-2: DIRECTIONAL_RANGE
        # ─────────────────────────────────────────
        # Conditions:
        #   - MarketMode = RANGE (Bullish/Bearish)
        #   - |BaseScore| = 20 to 50
        #   - OrderFlow = mixed
        #   - GEX_MODE = NEUTRAL or weak SHORT_GAMMA

        if market_mode == "RANGE" and direction in ["Bullish", "Bearish"]:
            if 20 <= abs_score < 50:
                reasons.append(f"RANGE {direction} + BaseScore {base_score:+d}")
                return "DIRECTIONAL_RANGE"

            # Strong score but RANGE mode - still directional
            if abs_score >= 50:
                reasons.append(f"RANGE {direction} + Strong score {base_score:+d}")
                return "DIRECTIONAL_RANGE"

        # Edge case: TREND mode but weak score
        if market_mode == "TREND" and 20 <= abs_score < 50:
            reasons.append(f"TREND but weak score {base_score:+d}")
            return "DIRECTIONAL_RANGE"

        # ─────────────────────────────────────────
        # REGIME-1: BALANCED_RANGE (Default)
        # ─────────────────────────────────────────
        # Conditions:
        #   - MarketMode = RANGE (Neutral)
        #   - |BaseScore| < 20
        #   - OrderFlow = NEUTRAL
        #   - GEX_MODE = LONG_GAMMA or NEUTRAL

        reasons.append(f"No strong conviction (score {base_score:+d}, mode {market_mode})")
        return "BALANCED_RANGE"

    # ─────────────────────────────────────────────────────────────────
    # STABILITY CHECK
    # ─────────────────────────────────────────────────────────────────

    def _check_stability(self, current_regime, prev_market_mode):
        """
        Check if regime has been stable for required minutes

        Rule: Same regime for >= stability_minutes before new entry
        """
        # Add current regime to history
        self.regime_history.append(current_regime)

        # Keep only last N entries
        if len(self.regime_history) > self.stability_minutes:
            self.regime_history.pop(0)

        # Check if all recent regimes are same
        if len(self.regime_history) < self.stability_minutes:
            return False

        return all(r == current_regime for r in self.regime_history)

    # ─────────────────────────────────────────────────────────────────
    # BASE STRATEGY SELECTION
    # ─────────────────────────────────────────────────────────────────

    def _get_base_strategy(self, regime, direction, base_score, of_state, reasons):
        """
        Get base strategy for regime (before wall filter)
        """

        # ─────────────────────────────────────────
        # BALANCED_RANGE → Iron Condor or No Trade
        # ─────────────────────────────────────────
        if regime == "BALANCED_RANGE":
            reasons.append("BALANCED_RANGE: Mean reversion zone")
            return "IRON_CONDOR", "LOW"

        # ─────────────────────────────────────────
        # DIRECTIONAL_RANGE → Debit/Credit Spread
        # ─────────────────────────────────────────
        if regime == "DIRECTIONAL_RANGE":
            abs_score = abs(base_score)

            # Stronger conviction → Debit Spread
            if abs_score >= 35 and of_state == "INITIATIVE":
                if direction == "Bullish":
                    reasons.append("DIRECTIONAL_RANGE Bullish + INITIATIVE")
                    return "DEBIT_SPREAD_CALL", "MEDIUM"
                else:
                    reasons.append("DIRECTIONAL_RANGE Bearish + INITIATIVE")
                    return "DEBIT_SPREAD_PUT", "MEDIUM"

            # Weaker conviction → Credit Spread (far OTM)
            if direction == "Bullish":
                reasons.append("DIRECTIONAL_RANGE Bullish (mild)")
                return "CREDIT_SPREAD_PUT", "LOW"
            else:
                reasons.append("DIRECTIONAL_RANGE Bearish (mild)")
                return "CREDIT_SPREAD_CALL", "LOW"

        # ─────────────────────────────────────────
        # MOMENTUM_TREND → Naked or Aggressive Debit
        # ─────────────────────────────────────────
        if regime == "MOMENTUM_TREND":
            abs_score = abs(base_score)

            # Very strong → Naked Option
            if abs_score >= 60 and of_state == "INITIATIVE":
                if direction == "Bullish":
                    reasons.append("MOMENTUM_TREND Strong Bullish")
                    return "NAKED_CALL", "HIGH"
                else:
                    reasons.append("MOMENTUM_TREND Strong Bearish")
                    return "NAKED_PUT", "HIGH"

            # Strong but not extreme → Aggressive Debit
            if direction == "Bullish":
                reasons.append("MOMENTUM_TREND Bullish")
                return "DEBIT_SPREAD_CALL", "HIGH"
            else:
                reasons.append("MOMENTUM_TREND Bearish")
                return "DEBIT_SPREAD_PUT", "HIGH"

        # Fallback
        return "NO_TRADE", "LOW"

    # ─────────────────────────────────────────────────────────────────
    # GEX WALL FILTER
    # ─────────────────────────────────────────────────────────────────

    def _apply_wall_filter(self, strategy, confidence, direction, ltp,
                           nearest_support, nearest_resistance, wall_strength,
                           gex_mode, reasons):
        """
        GEX Wall = FILTER, not SIGNAL

        Rules:
            1. STRONG wall nearby → reduce aggression
            2. Wall break + SHORT_GAMMA → momentum confirmed
        """

        # Skip if no walls detected
        if nearest_support is None and nearest_resistance is None:
            return strategy, confidence

        # Calculate distances
        sup_distance = abs(ltp - nearest_support) if nearest_support else 9999
        res_distance = abs(ltp - nearest_resistance) if nearest_resistance else 9999

        # ─────────────────────────────────────────
        # RULE 1: STRONG wall nearby → reduce aggression
        # ─────────────────────────────────────────

        # Bullish strategy but resistance wall nearby
        if direction == "Bullish" and res_distance <= self.wall_distance_threshold:
            if wall_strength == "STRONG":
                reasons.append(f"STRONG resistance {nearest_resistance} nearby ({res_distance} pts)")
                strategy, confidence = self._reduce_aggression(strategy, confidence)

        # Bearish strategy but support wall nearby
        if direction == "Bearish" and sup_distance <= self.wall_distance_threshold:
            if wall_strength == "STRONG":
                reasons.append(f"STRONG support {nearest_support} nearby ({sup_distance} pts)")
                strategy, confidence = self._reduce_aggression(strategy, confidence)

        # ─────────────────────────────────────────
        # RULE 2: WEAK walls in SHORT_GAMMA → momentum boost
        # ─────────────────────────────────────────
        if wall_strength == "WEAK" and gex_mode == "SHORT_GAMMA":
            reasons.append("WEAK walls + SHORT_GAMMA = momentum confirmed")
            # Don't reduce, keep aggressive

        return strategy, confidence

    def _reduce_aggression(self, strategy, confidence):
        """
        Reduce strategy aggression due to nearby wall

        NAKED_CALL/PUT → DEBIT_SPREAD
        DEBIT_SPREAD → CREDIT_SPREAD
        CREDIT_SPREAD → NO_TRADE
        """
        reduction_map = {
            "NAKED_CALL": ("DEBIT_SPREAD_CALL", "MEDIUM"),
            "NAKED_PUT": ("DEBIT_SPREAD_PUT", "MEDIUM"),
            "DEBIT_SPREAD_CALL": ("CREDIT_SPREAD_PUT", "LOW"),
            "DEBIT_SPREAD_PUT": ("CREDIT_SPREAD_CALL", "LOW"),
            "CREDIT_SPREAD_CALL": ("NO_TRADE", "LOW"),
            "CREDIT_SPREAD_PUT": ("NO_TRADE", "LOW"),
        }

        if strategy in reduction_map:
            return reduction_map[strategy]

        return strategy, confidence

    # ─────────────────────────────────────────────────────────────────
    # UTILITY
    # ─────────────────────────────────────────────────────────────────

    def reset(self):
        """Reset regime history (call on new day)"""
        self.regime_history = []
