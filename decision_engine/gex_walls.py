# decision_engine/gex_walls.py

# Import LOT_SIZE for TRUE GEX formula (same as gex_atm.py)
from config.settings import NIFTY_LOT_SIZE


class GEXWallDetector:
    """
    GEX Wall Detection - Support & Resistance based on Gamma Exposure

    Uses ATM ±10 strikes
    Detects walls where dealer hedging creates price barriers

    TRUE GEX Formula (same as gex_atm.py):
        Strike_GEX = (CE_Gamma × CE_OI × Spot × LotSize) - (PE_Gamma × PE_OI × Spot × LotSize)

    GEX_MODE Awareness:
        LONG_GAMMA  → walls are STRONG (pinning effect)
        SHORT_GAMMA → walls are WEAK (breakable)

    Output:
        support_walls: List of support strike prices (max 2)
        resistance_walls: List of resistance strike prices (max 2)
        nearest_support: Closest support wall to ATM
        nearest_resistance: Closest resistance wall to ATM
        wall_strength: "STRONG" / "WEAK" / "NORMAL" based on GEX_MODE
    """

    def __init__(self, strike_range=10, wall_threshold=0.7, max_walls_per_side=2):
        """
        Args:
            strike_range: ATM ± this many strikes (default 10)
            wall_threshold: Normalized GEX threshold for wall detection (default 0.7)
            max_walls_per_side: Maximum walls to return per side (default 2)
        """
        self.strike_range = strike_range
        self.wall_threshold = wall_threshold
        self.max_walls_per_side = max_walls_per_side

    def detect_walls(self, atm_strike, spot, strikes, greeks, options, gex_mode="NEUTRAL"):
        """
        Detect GEX walls for current minute

        Args:
            atm_strike: Current ATM strike price
            spot: NIFTY SPOT price (index price, not futures)
            strikes: List of all available strikes
            greeks: Greeks data {strike: {'CE': {...}, 'PE': {...}}}
            options: Options data {strike: {'CE': {'oi': ...}, 'PE': {'oi': ...}}}
            gex_mode: Current GEX regime ("LONG_GAMMA" / "SHORT_GAMMA" / "NEUTRAL")

        Returns:
            dict with support_walls, resistance_walls, nearest_support, nearest_resistance, wall_strength
        """
        # Step 1: Get ATM ±10 strikes
        filtered_strikes = self._get_atm_range_strikes(atm_strike, strikes)

        if not filtered_strikes:
            return self._empty_result()

        # Step 2: Calculate per-strike GEX (pass spot directly - no hidden state)
        strike_gex_map = {}
        for strike in filtered_strikes:
            gex = self._calculate_strike_gex(strike, spot, greeks, options)
            strike_gex_map[strike] = gex

        # Step 3: Normalize GEX values
        normalized_map = self._normalize_gex(strike_gex_map)

        # Step 4: Adjust threshold based on GEX_MODE
        # LONG_GAMMA  → normal threshold (walls are strong, pinning)
        # SHORT_GAMMA → harder threshold (walls are weak, only extreme counts)
        # NEUTRAL     → normal threshold
        if gex_mode == "LONG_GAMMA":
            threshold = self.wall_threshold          # 0.5 (normal)
        elif gex_mode == "SHORT_GAMMA":
            threshold = self.wall_threshold * 1.2   # 0.6 (harder to qualify)
        else:
            threshold = self.wall_threshold

        # Step 5: Detect walls
        support_walls = []
        resistance_walls = []

        for strike, norm_gex in normalized_map.items():
            # Resistance: Normalized >= threshold AND strike > ATM
            if norm_gex >= threshold and strike > atm_strike:
                resistance_walls.append((strike, norm_gex))

            # Support: Normalized <= -threshold AND strike < ATM
            elif norm_gex <= -threshold and strike < atm_strike:
                support_walls.append((strike, norm_gex))

        # Step 6: Select top 2 strongest per side (by |Normalized_GEX|)
        support_walls = sorted(support_walls, key=lambda x: abs(x[1]), reverse=True)[:self.max_walls_per_side]
        resistance_walls = sorted(resistance_walls, key=lambda x: abs(x[1]), reverse=True)[:self.max_walls_per_side]

        # Extract just strike prices
        support_strikes = [s[0] for s in support_walls]
        resistance_strikes = [s[0] for s in resistance_walls]

        # Find nearest walls to ATM
        nearest_support = self._find_nearest(support_strikes, atm_strike, below=True)
        nearest_resistance = self._find_nearest(resistance_strikes, atm_strike, below=False)

        # Determine wall strength based on GEX_MODE
        # LONG_GAMMA  → walls STRONG (dealers hedge aggressively, pinning effect)
        # SHORT_GAMMA → walls WEAK (dealers hedge less, breakable)
        # NEUTRAL     → walls NORMAL
        wall_strength = self._get_wall_strength(gex_mode)

        return {
            "support_walls": sorted(support_strikes, reverse=True),  # Highest first (nearest to ATM)
            "resistance_walls": sorted(resistance_strikes),  # Lowest first (nearest to ATM)
            "nearest_support": nearest_support,
            "nearest_resistance": nearest_resistance,
            "wall_strength": wall_strength,  # Based on GEX_MODE
            "strike_gex": strike_gex_map,  # Raw GEX for debugging
            "normalized_gex": normalized_map  # Normalized for debugging
        }

    def _get_atm_range_strikes(self, atm_strike, strikes):
        """Get strikes within ATM ± strike_range"""
        if not strikes or not atm_strike:
            return []

        strike_interval = 50
        min_strike = atm_strike - (self.strike_range * strike_interval)
        max_strike = atm_strike + (self.strike_range * strike_interval)

        filtered = [s for s in strikes if min_strike <= s <= max_strike]
        return sorted(filtered)

    def _calculate_strike_gex(self, strike, spot, greeks, options):
        """
        Calculate GEX for a single strike using TRUE GEX formula

        TRUE GEX Formula (same as gex_atm.py):
            Strike_GEX = (CE_Gamma × CE_OI × Spot × LotSize) - (PE_Gamma × PE_OI × Spot × LotSize)

        Args:
            strike: Strike price
            spot: NIFTY SPOT price (index price, not futures)
            greeks: Greeks data
            options: Options data
        """
        # Get Greeks
        strike_greeks = greeks.get(strike, {})
        ce_gamma = strike_greeks.get("CE", {}).get("gamma", 0)
        pe_gamma = strike_greeks.get("PE", {}).get("gamma", 0)

        # Get OI from options
        strike_options = options.get(strike, {})
        ce_oi = strike_options.get("CE", {}).get("oi", 0)
        pe_oi = strike_options.get("PE", {}).get("oi", 0)

        # Calculate TRUE GEX (same formula as gex_atm.py)
        ce_gex = ce_gamma * ce_oi * spot * NIFTY_LOT_SIZE
        pe_gex = pe_gamma * pe_oi * spot * NIFTY_LOT_SIZE

        return ce_gex - pe_gex

    def _normalize_gex(self, strike_gex_map):
        """
        Normalize GEX values to -1 to +1 range

        Normalized_GEX = Strike_GEX / max(|Strike_GEX| of all strikes in same minute)
        """
        if not strike_gex_map:
            return {}

        # Find max absolute value
        max_abs_gex = max(abs(v) for v in strike_gex_map.values())

        if max_abs_gex == 0:
            return {k: 0 for k in strike_gex_map}

        # Normalize
        return {strike: gex / max_abs_gex for strike, gex in strike_gex_map.items()}

    def _find_nearest(self, wall_strikes, atm_strike, below=True):
        """
        Find nearest wall to ATM

        Args:
            wall_strikes: List of wall strike prices
            atm_strike: ATM strike
            below: True for support (below ATM), False for resistance (above ATM)

        Returns:
            Nearest strike or None
        """
        if not wall_strikes:
            return None

        if below:
            # Support: find highest strike that is < ATM
            candidates = [s for s in wall_strikes if s < atm_strike]
            return max(candidates) if candidates else None
        else:
            # Resistance: find lowest strike that is > ATM
            candidates = [s for s in wall_strikes if s > atm_strike]
            return min(candidates) if candidates else None

    def _get_wall_strength(self, gex_mode):
        """
        Determine wall strength based on GEX_MODE

        LONG_GAMMA  → STRONG (dealers hedge aggressively, pinning effect)
        SHORT_GAMMA → WEAK (dealers hedge less, breakable)
        NEUTRAL     → NORMAL

        Returns: "STRONG", "WEAK", or "NORMAL"
        """
        if gex_mode == "LONG_GAMMA":
            return "STRONG"
        elif gex_mode == "SHORT_GAMMA":
            return "WEAK"
        else:
            return "NORMAL"

    def _empty_result(self):
        """Return empty result structure"""
        return {
            "support_walls": [],
            "resistance_walls": [],
            "nearest_support": None,
            "nearest_resistance": None,
            "wall_strength": "NORMAL",
            "strike_gex": {},
            "normalized_gex": {}
        }
