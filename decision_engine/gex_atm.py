# decision_engine/gex_atm.py

# Import LOT_SIZE for TRUE GEX formula
from config.settings import NIFTY_LOT_SIZE


class GEXAnalyzer:
    """
    ATM-Focused GEX (Gamma Exposure) Regime Detection

    Uses ATM ±10 strikes only

    TRUE GEX Formula (Institutional Standard):
        CE_GEX = CE_Gamma × CE_OI × Spot × LotSize
        PE_GEX = PE_Gamma × PE_OI × Spot × LotSize × (-1)
        Net_GEX = Σ(CE_GEX + PE_GEX)

    Output:
        GEX_MODE: LONG_GAMMA / SHORT_GAMMA / NEUTRAL
    """

    def __init__(self, strike_range=10, neutral_threshold_pct=5, lookback=5):
        """
        Args:
            strike_range: ATM ± this many strikes (default 10 = 21 strikes total)
            neutral_threshold_pct: % of max Net_GEX for NEUTRAL zone (default 5%)
            lookback: Number of minutes to track for max calculation
        """
        self.strike_range = strike_range
        self.neutral_threshold_pct = neutral_threshold_pct
        self.lookback = lookback

        # History for threshold calculation
        self.net_gex_history = []

    def calculate_gex(self, atm_strike, spot, strikes, greeks, options):
        """
        Calculate Net GEX for ATM ±10 strikes

        Args:
            atm_strike: Current ATM strike price
            spot: NIFTY SPOT price (index price, not futures)
            strikes: List of all available strikes
            greeks: Greeks data {strike: {'CE': {...}, 'PE': {...}}}
            options: Options data {strike: {'CE': {'oi': ...}, 'PE': {'oi': ...}}}

        Returns:
            dict with net_gex, gex_mode, and per-strike breakdown
        """
        # Filter strikes to ATM ±10
        filtered_strikes = self._get_atm_range_strikes(atm_strike, strikes)

        if not filtered_strikes:
            return {
                "net_gex": 0,
                "gex_mode": "NEUTRAL",
                "strike_count": 0
            }

        # Calculate per-strike GEX
        total_ce_gex = 0
        total_pe_gex = 0

        for strike in filtered_strikes:
            # Get Greeks (gamma)
            strike_greeks = greeks.get(strike, {})
            ce_greeks = strike_greeks.get("CE", {})
            pe_greeks = strike_greeks.get("PE", {})

            ce_gamma = ce_greeks.get("gamma", 0)
            pe_gamma = pe_greeks.get("gamma", 0)

            # Get OI from options data
            strike_options = options.get(strike, {})
            ce_options = strike_options.get("CE", {})
            pe_options = strike_options.get("PE", {})

            ce_oi = ce_options.get("oi", 0)
            pe_oi = pe_options.get("oi", 0)

            # Calculate GEX contribution using TRUE GEX formula (Institutional Standard)
            # CE_GEX = CE_Gamma × CE_OI × Spot × LotSize
            # PE_GEX = PE_Gamma × PE_OI × Spot × LotSize × (-1)
            ce_contribution = ce_gamma * ce_oi * spot * NIFTY_LOT_SIZE
            pe_contribution = pe_gamma * pe_oi * spot * NIFTY_LOT_SIZE * (-1)

            total_ce_gex += ce_contribution
            total_pe_gex += pe_contribution

        # Net GEX
        net_gex = total_ce_gex + total_pe_gex

        # Update history
        self._update_history(net_gex)

        # Determine GEX mode
        gex_mode = self._determine_mode(net_gex)

        return {
            "net_gex": round(net_gex, 2),
            "gex_mode": gex_mode,
            "ce_gex": round(total_ce_gex, 2),
            "pe_gex": round(total_pe_gex, 2),
            "strike_count": len(filtered_strikes)
        }

    def _get_atm_range_strikes(self, atm_strike, strikes):
        """
        Get strikes within ATM ± strike_range

        Args:
            atm_strike: ATM strike price
            strikes: List of all strikes

        Returns:
            List of strikes within range
        """
        if not strikes or not atm_strike:
            return []

        # Assuming strike interval of 50
        strike_interval = 50
        min_strike = atm_strike - (self.strike_range * strike_interval)
        max_strike = atm_strike + (self.strike_range * strike_interval)

        filtered = [s for s in strikes if min_strike <= s <= max_strike]
        return sorted(filtered)

    def _update_history(self, net_gex):
        """Update Net GEX history for threshold calculation"""
        # Safety: Skip zero values to avoid spam in first few minutes
        if abs(net_gex) > 0:
            self.net_gex_history.append(abs(net_gex))

            if len(self.net_gex_history) > self.lookback:
                self.net_gex_history.pop(0)

    def _determine_mode(self, net_gex):
        """
        Determine GEX mode based on Net GEX value

        NEUTRAL: abs(Net_GEX) < 5% of max(abs(Net_GEX) over lookback)
        LONG_GAMMA: Net_GEX > 0 (and above threshold)
        SHORT_GAMMA: Net_GEX < 0 (and above threshold)
        """
        if not self.net_gex_history:
            return "NEUTRAL"

        max_gex = max(self.net_gex_history) if self.net_gex_history else 1
        threshold = max_gex * (self.neutral_threshold_pct / 100)

        # Minimum threshold to avoid division issues
        threshold = max(threshold, 0.01)

        if abs(net_gex) < threshold:
            return "NEUTRAL"
        elif net_gex > 0:
            return "LONG_GAMMA"
        else:
            return "SHORT_GAMMA"
