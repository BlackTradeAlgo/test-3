# Phase-6B: Probability Enhancement Design

## Overview

Phase-6B focuses on **improving trading probability** through analytics, backtesting, and signal enhancement - all from a **Quant Trader/Engineer perspective**.

```
PHASE-6A (Complete)              →        PHASE-6B (This Document)
═══════════════════                       ════════════════════════

Basic Decision Engine                     Enhanced Decision Engine
Fixed Parameters                          Adaptive Parameters
No Historical Analysis                    Backtesting Framework
No Performance Metrics                    Full Analytics Suite
Single-factor Signals                     Multi-factor Confirmation
Fixed Position Size                       Dynamic Position Sizing
No Time Awareness                         Time-based Filters
Basic IV Calculation                      IV Regime Detection
```

---

## Why Phase-6B?

```
┌─────────────────────────────────────────────────────────────────────────┐
│                                                                          │
│   CURRENT GAPS (Quant Perspective)                                      │
│   ════════════════════════════════                                      │
│                                                                          │
│   ❌ No backtesting → Trading blind without historical validation       │
│   ❌ No analytics → Don't know what works and what doesn't              │
│   ❌ No IV regime → Missing volatility-based strategy selection         │
│   ❌ No time filters → Trading same way in good and bad hours           │
│   ❌ Fixed sizing → Same risk in high and low confidence trades         │
│   ❌ Single signals → Lower probability without confirmation            │
│                                                                          │
│   PHASE-6B GOAL: Increase win rate from ~55% to ~65%+                   │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Component Overview

| # | Component | Impact | Effort | Priority |
|---|-----------|--------|--------|----------|
| 1 | **Backtesting Framework** | HIGH | Medium | P0 |
| 2 | **Performance Analytics** | HIGH | Low | P0 |
| 3 | **IV Regime Detection** | MEDIUM | Medium | P1 |
| 4 | **Time-Based Filters** | MEDIUM | Low | P1 |
| 5 | **Dynamic Position Sizing** | MEDIUM | Medium | P1 |
| 6 | **Signal Confirmation** | MEDIUM | Medium | P2 |
| 7 | **Volatility Adjustment** | LOW | Medium | P2 |
| 8 | **Dashboard & Monitoring** | LOW | Medium | P2 |

---

## 1. Backtesting Framework (P0 - Critical)

### Purpose

```
Without Backtesting:
    ❌ Don't know historical win rate
    ❌ Don't know maximum drawdown
    ❌ Don't know which conditions work best
    ❌ Flying blind into live trading!

With Backtesting:
    ✅ Test strategy on 6-12 months historical data
    ✅ Find optimal parameters
    ✅ Know expected drawdown before it happens
    ✅ Confidence in strategy before risking real money
```

### Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                                                                          │
│   BACKTESTING ENGINE                                                     │
│                                                                          │
│   Historical Data                                                        │
│        │                                                                 │
│        ├── 1-min NIFTY futures candles                                  │
│        ├── Option chain snapshots (strikes, premiums)                   │
│        ├── Open Interest data                                           │
│        └── IV data                                                      │
│        │                                                                 │
│        ▼                                                                 │
│   Replay Engine                                                          │
│        │                                                                 │
│        ├── Feed data minute-by-minute (simulate live)                   │
│        ├── Run decision engine on each candle                           │
│        ├── Simulate entries at ask, exits at bid                        │
│        └── Track virtual portfolio PnL                                  │
│        │                                                                 │
│        ▼                                                                 │
│   Results & Metrics                                                      │
│        │                                                                 │
│        ├── Total PnL                                                    │
│        ├── Win Rate                                                     │
│        ├── Profit Factor                                                │
│        ├── Max Drawdown                                                 │
│        ├── Sharpe Ratio                                                 │
│        ├── Expectancy                                                   │
│        └── Strategy-wise breakdown                                      │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

### Files to Create

| File | Purpose |
|------|---------|
| `backtesting/__init__.py` | Package init |
| `backtesting/data_loader.py` | Load and validate historical data |
| `backtesting/replay_engine.py` | Simulate market replay minute-by-minute |
| `backtesting/backtest_runner.py` | Orchestrate backtest execution |
| `backtesting/metrics.py` | Calculate performance metrics |
| `backtesting/report_generator.py` | Generate HTML/PDF reports |

### Data Requirements

```python
# Historical data structure needed

FuturesCandle = {
    "timestamp": "2024-01-15 09:30:00",
    "open": 24500.0,
    "high": 24520.0,
    "low": 24485.0,
    "close": 24510.0,
    "volume": 125000,
    "oi": 8500000
}

OptionSnapshot = {
    "timestamp": "2024-01-15 09:30:00",
    "strike": 24500,
    "type": "CE",
    "ltp": 150.0,
    "bid": 149.5,
    "ask": 150.5,
    "oi": 250000,
    "volume": 15000,
    "iv": 14.5
}

# Minimum data needed:
# - 3 months of 1-min futures candles
# - Daily option chain snapshots (or 5-min if available)
# - OI data for GEX calculation
```

### Data Loader Implementation

```python
# backtesting/data_loader.py

"""
DATA LOADER

Responsibilities:
    1. Load historical futures data
    2. Load historical option chain data
    3. Validate data quality
    4. Handle missing data
    5. Align timestamps across datasets
"""

import pandas as pd
import json
import os
from datetime import datetime, timedelta


class DataLoader:
    """
    Loads and prepares historical data for backtesting
    """

    def __init__(self, data_dir="data/historical"):
        self.data_dir = data_dir
        self.futures_data = None
        self.options_data = None

    # ─────────────────────────────────────────
    # FUTURES DATA
    # ─────────────────────────────────────────

    def load_futures_data(self, start_date, end_date):
        """
        Load 1-min futures candles

        Args:
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)

        Returns:
            DataFrame with OHLCV data
        """
        file_path = os.path.join(self.data_dir, "nifty_futures_1min.csv")

        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Futures data not found: {file_path}")

        df = pd.read_csv(file_path, parse_dates=["timestamp"])

        # Filter date range
        df = df[(df["timestamp"].dt.date >= pd.to_datetime(start_date).date()) &
                (df["timestamp"].dt.date <= pd.to_datetime(end_date).date())]

        # Validate
        self._validate_futures_data(df)

        self.futures_data = df
        return df

    def _validate_futures_data(self, df):
        """Validate futures data quality"""
        issues = []

        # Check for missing columns
        required_cols = ["timestamp", "open", "high", "low", "close", "volume", "oi"]
        missing = [col for col in required_cols if col not in df.columns]
        if missing:
            issues.append(f"Missing columns: {missing}")

        # Check for NaN values
        nan_counts = df[required_cols].isna().sum()
        if nan_counts.sum() > 0:
            issues.append(f"NaN values found: {nan_counts.to_dict()}")

        # Check for price anomalies
        if (df["high"] < df["low"]).any():
            issues.append("High < Low detected")

        if (df["close"] > df["high"]).any() or (df["close"] < df["low"]).any():
            issues.append("Close outside High-Low range")

        if issues:
            print(f"[WARNING] Data quality issues: {issues}")

        return len(issues) == 0

    # ─────────────────────────────────────────
    # OPTIONS DATA
    # ─────────────────────────────────────────

    def load_options_data(self, start_date, end_date):
        """
        Load option chain snapshots

        Args:
            start_date: Start date
            end_date: End date

        Returns:
            DataFrame with option data
        """
        file_path = os.path.join(self.data_dir, "nifty_options.csv")

        if not os.path.exists(file_path):
            print("[WARNING] Options data not found, will use synthetic data")
            return None

        df = pd.read_csv(file_path, parse_dates=["timestamp"])

        # Filter date range
        df = df[(df["timestamp"].dt.date >= pd.to_datetime(start_date).date()) &
                (df["timestamp"].dt.date <= pd.to_datetime(end_date).date())]

        self.options_data = df
        return df

    # ─────────────────────────────────────────
    # DATA ALIGNMENT
    # ─────────────────────────────────────────

    def get_aligned_data(self, timestamp):
        """
        Get futures and options data for a specific timestamp

        Args:
            timestamp: datetime object

        Returns:
            dict with futures candle and option chain
        """
        # Get futures candle
        futures_candle = None
        if self.futures_data is not None:
            mask = self.futures_data["timestamp"] == timestamp
            if mask.any():
                futures_candle = self.futures_data[mask].iloc[0].to_dict()

        # Get options chain
        options_chain = None
        if self.options_data is not None:
            mask = self.options_data["timestamp"] == timestamp
            if mask.any():
                options_chain = self.options_data[mask].to_dict("records")

        return {
            "timestamp": timestamp,
            "futures": futures_candle,
            "options": options_chain
        }

    # ─────────────────────────────────────────
    # ITERATION
    # ─────────────────────────────────────────

    def get_trading_days(self):
        """Get list of unique trading days"""
        if self.futures_data is None:
            return []
        return self.futures_data["timestamp"].dt.date.unique().tolist()

    def get_minutes_for_day(self, trading_date):
        """Get all minute timestamps for a trading day"""
        if self.futures_data is None:
            return []

        mask = self.futures_data["timestamp"].dt.date == trading_date
        return self.futures_data[mask]["timestamp"].tolist()

    def iterate_minutes(self):
        """
        Generator that yields data minute-by-minute

        Yields:
            dict with timestamp, futures candle, options chain
        """
        if self.futures_data is None:
            return

        for _, row in self.futures_data.iterrows():
            yield self.get_aligned_data(row["timestamp"])
```

### Replay Engine Implementation

```python
# backtesting/replay_engine.py

"""
REPLAY ENGINE

Responsibilities:
    1. Simulate market minute-by-minute
    2. Feed data to decision engine
    3. Track virtual positions
    4. Calculate simulated PnL
"""

from datetime import datetime
from decision_engine.candle_1m import OneMinuteCandle
from decision_engine.base_score import calculate_base_score
from decision_engine.state_store import StateStore
from decision_engine.market_mode import MarketModeDetector
from decision_engine.order_flow import OrderFlowAnalyzer
from decision_engine.gex_atm import GEXAnalyzer
from decision_engine.strategy_engine.strategy_selector import StrategySelector
from decision_engine.strategy_engine.position_tracker import PositionTracker
from decision_engine.strategy_engine.exit_engine import ExitEngine


class ReplayEngine:
    """
    Replays historical data through decision engine
    """

    def __init__(self, data_loader):
        self.data_loader = data_loader

        # Initialize decision engine components
        self.candle = OneMinuteCandle()
        self.state = StateStore()
        self.mode_detector = MarketModeDetector(history_length=5)
        self.of_analyzer = OrderFlowAnalyzer()
        self.gex_analyzer = GEXAnalyzer()
        self.strategy_selector = StrategySelector()
        self.position_tracker = PositionTracker()
        self.exit_engine = ExitEngine()

        # Virtual portfolio
        self.portfolio = {
            "cash": 100000,
            "positions": [],
            "trades": [],
            "pnl": 0
        }

    def reset(self):
        """Reset engine state for new backtest"""
        self.candle = OneMinuteCandle()
        self.state = StateStore()
        self.mode_detector = MarketModeDetector(history_length=5)
        self.position_tracker = PositionTracker()
        self.portfolio = {
            "cash": 100000,
            "positions": [],
            "trades": [],
            "pnl": 0
        }

    def run_day(self, trading_date):
        """
        Run backtest for a single day

        Args:
            trading_date: date object

        Returns:
            dict with day's results
        """
        day_trades = []
        day_pnl = 0

        minutes = self.data_loader.get_minutes_for_day(trading_date)

        for timestamp in minutes:
            data = self.data_loader.get_aligned_data(timestamp)

            if data["futures"] is None:
                continue

            # Process candle
            result = self._process_minute(data)

            if result.get("trade"):
                day_trades.append(result["trade"])
                day_pnl += result["trade"].get("pnl", 0)

        return {
            "date": trading_date,
            "trades": day_trades,
            "pnl": day_pnl,
            "trade_count": len(day_trades)
        }

    def _process_minute(self, data):
        """
        Process a single minute of data

        Returns:
            dict with signals and any trades
        """
        futures = data["futures"]
        timestamp = data["timestamp"]
        minute_str = timestamp.strftime("%H:%M")

        # Feed candle
        self.candle.update(
            open_price=futures["open"],
            high=futures["high"],
            low=futures["low"],
            close=futures["close"],
            volume=futures["volume"],
            oi=futures["oi"],
            timestamp=timestamp
        )

        completed = self.candle.get_completed_candle()
        if not completed:
            return {}

        # Run decision engine
        ltp = completed["close"]

        # Calculate base score
        score = calculate_base_score(
            close=ltp,
            volume=completed["volume"],
            oi_change=completed.get("oi_change", 0),
            # ... other inputs
        )

        # Market mode
        market_mode, direction = self.mode_detector.detect(score)

        # Strategy selection (simplified for backtest)
        strategy, regime, confidence = self.strategy_selector.select(
            market_mode=market_mode,
            direction=direction,
            gex_mode="NEUTRAL",  # Simplified
            of_state="BALANCED"
        )

        result = {
            "minute": minute_str,
            "score": score,
            "market_mode": market_mode,
            "direction": direction,
            "strategy": strategy
        }

        # Check for entry/exit
        if self.position_tracker.has_position():
            # Check exit
            exit_result = self._check_exit(ltp, minute_str)
            if exit_result:
                result["trade"] = exit_result
        else:
            # Check entry
            entry_result = self._check_entry(strategy, direction, ltp, minute_str)
            if entry_result:
                result["trade"] = entry_result

        return result

    def _check_entry(self, strategy, direction, ltp, minute):
        """Check if we should enter a trade"""
        if strategy == "NO_TRADE":
            return None

        # Simulate entry
        # ... entry logic
        return None

    def _check_exit(self, ltp, minute):
        """Check if we should exit"""
        # ... exit logic
        return None
```

### Metrics Implementation

```python
# backtesting/metrics.py

"""
PERFORMANCE METRICS

Calculates standard quant metrics:
    - Win Rate
    - Profit Factor
    - Expectancy
    - Sharpe Ratio
    - Sortino Ratio
    - Maximum Drawdown
    - Calmar Ratio
"""

import numpy as np
from typing import List, Dict


class PerformanceMetrics:
    """
    Calculates trading performance metrics
    """

    def __init__(self, trades: List[Dict], initial_capital: float = 100000):
        self.trades = trades
        self.initial_capital = initial_capital
        self.pnls = [t.get("pnl", 0) for t in trades]

    # ─────────────────────────────────────────
    # BASIC METRICS
    # ─────────────────────────────────────────

    def total_trades(self) -> int:
        return len(self.trades)

    def winning_trades(self) -> int:
        return len([p for p in self.pnls if p > 0])

    def losing_trades(self) -> int:
        return len([p for p in self.pnls if p < 0])

    def win_rate(self) -> float:
        """Percentage of winning trades"""
        if self.total_trades() == 0:
            return 0
        return (self.winning_trades() / self.total_trades()) * 100

    def total_pnl(self) -> float:
        return sum(self.pnls)

    def gross_profit(self) -> float:
        return sum([p for p in self.pnls if p > 0])

    def gross_loss(self) -> float:
        return abs(sum([p for p in self.pnls if p < 0]))

    # ─────────────────────────────────────────
    # AVERAGES
    # ─────────────────────────────────────────

    def average_win(self) -> float:
        """Average profit per winning trade"""
        wins = [p for p in self.pnls if p > 0]
        return np.mean(wins) if wins else 0

    def average_loss(self) -> float:
        """Average loss per losing trade"""
        losses = [p for p in self.pnls if p < 0]
        return abs(np.mean(losses)) if losses else 0

    def average_trade(self) -> float:
        """Average PnL per trade"""
        return np.mean(self.pnls) if self.pnls else 0

    # ─────────────────────────────────────────
    # RATIOS
    # ─────────────────────────────────────────

    def profit_factor(self) -> float:
        """
        Gross Profit / Gross Loss

        > 1.0 = Profitable
        > 1.5 = Good
        > 2.0 = Excellent
        """
        if self.gross_loss() == 0:
            return float('inf') if self.gross_profit() > 0 else 0
        return self.gross_profit() / self.gross_loss()

    def expectancy(self) -> float:
        """
        Expected value per trade

        (Win% * Avg Win) - (Loss% * Avg Loss)
        """
        win_rate = self.win_rate() / 100
        loss_rate = 1 - win_rate
        return (win_rate * self.average_win()) - (loss_rate * self.average_loss())

    def risk_reward_ratio(self) -> float:
        """Average Win / Average Loss"""
        if self.average_loss() == 0:
            return float('inf') if self.average_win() > 0 else 0
        return self.average_win() / self.average_loss()

    # ─────────────────────────────────────────
    # DRAWDOWN
    # ─────────────────────────────────────────

    def calculate_drawdown(self) -> Dict:
        """
        Calculate maximum drawdown

        Returns:
            dict with max_drawdown, max_drawdown_pct, drawdown_duration
        """
        if not self.pnls:
            return {"max_drawdown": 0, "max_drawdown_pct": 0}

        # Calculate cumulative PnL
        cumulative = np.cumsum(self.pnls)
        running_max = np.maximum.accumulate(cumulative)

        # Drawdown at each point
        drawdown = running_max - cumulative

        max_dd = np.max(drawdown)
        max_dd_pct = (max_dd / self.initial_capital) * 100

        return {
            "max_drawdown": max_dd,
            "max_drawdown_pct": max_dd_pct
        }

    # ─────────────────────────────────────────
    # RISK-ADJUSTED RETURNS
    # ─────────────────────────────────────────

    def sharpe_ratio(self, risk_free_rate: float = 0.06) -> float:
        """
        Sharpe Ratio (annualized)

        (Return - Risk Free) / Std Dev

        Interpretation:
            < 1.0 = Suboptimal
            1.0-2.0 = Good
            2.0-3.0 = Very Good
            > 3.0 = Excellent
        """
        if len(self.pnls) < 2:
            return 0

        returns = np.array(self.pnls) / self.initial_capital

        # Annualize (assuming 250 trading days)
        avg_return = np.mean(returns) * 250
        std_return = np.std(returns) * np.sqrt(250)

        if std_return == 0:
            return 0

        return (avg_return - risk_free_rate) / std_return

    def sortino_ratio(self, risk_free_rate: float = 0.06) -> float:
        """
        Sortino Ratio (annualized)

        Like Sharpe but only considers downside volatility

        Better measure as upside volatility is good
        """
        if len(self.pnls) < 2:
            return 0

        returns = np.array(self.pnls) / self.initial_capital

        # Downside returns only
        downside_returns = returns[returns < 0]

        if len(downside_returns) == 0:
            return float('inf') if np.mean(returns) > 0 else 0

        # Annualize
        avg_return = np.mean(returns) * 250
        downside_std = np.std(downside_returns) * np.sqrt(250)

        if downside_std == 0:
            return 0

        return (avg_return - risk_free_rate) / downside_std

    def calmar_ratio(self) -> float:
        """
        Calmar Ratio

        Annual Return / Max Drawdown

        Higher is better
        """
        dd = self.calculate_drawdown()
        if dd["max_drawdown"] == 0:
            return 0

        annual_return = (self.total_pnl() / self.initial_capital) * 250 / len(self.pnls)
        return annual_return / (dd["max_drawdown_pct"] / 100)

    # ─────────────────────────────────────────
    # STRATEGY BREAKDOWN
    # ─────────────────────────────────────────

    def by_strategy(self) -> Dict:
        """Breakdown metrics by strategy type"""
        strategies = {}

        for trade in self.trades:
            strategy = trade.get("strategy_type", "UNKNOWN")
            if strategy not in strategies:
                strategies[strategy] = []
            strategies[strategy].append(trade.get("pnl", 0))

        results = {}
        for strategy, pnls in strategies.items():
            wins = len([p for p in pnls if p > 0])
            total = len(pnls)
            results[strategy] = {
                "trades": total,
                "pnl": sum(pnls),
                "win_rate": (wins / total * 100) if total > 0 else 0,
                "avg_pnl": np.mean(pnls) if pnls else 0
            }

        return results

    def by_hour(self) -> Dict:
        """Breakdown metrics by trading hour"""
        hours = {}

        for trade in self.trades:
            hour = trade.get("entry_time", "00:00")[:2]
            if hour not in hours:
                hours[hour] = []
            hours[hour].append(trade.get("pnl", 0))

        results = {}
        for hour, pnls in hours.items():
            wins = len([p for p in pnls if p > 0])
            total = len(pnls)
            results[hour] = {
                "trades": total,
                "pnl": sum(pnls),
                "win_rate": (wins / total * 100) if total > 0 else 0
            }

        return sorted(results.items())

    # ─────────────────────────────────────────
    # SUMMARY
    # ─────────────────────────────────────────

    def get_summary(self) -> Dict:
        """Get complete metrics summary"""
        dd = self.calculate_drawdown()

        return {
            # Counts
            "total_trades": self.total_trades(),
            "winning_trades": self.winning_trades(),
            "losing_trades": self.losing_trades(),

            # PnL
            "total_pnl": round(self.total_pnl(), 2),
            "gross_profit": round(self.gross_profit(), 2),
            "gross_loss": round(self.gross_loss(), 2),

            # Rates
            "win_rate": round(self.win_rate(), 2),
            "avg_win": round(self.average_win(), 2),
            "avg_loss": round(self.average_loss(), 2),
            "avg_trade": round(self.average_trade(), 2),

            # Ratios
            "profit_factor": round(self.profit_factor(), 2),
            "expectancy": round(self.expectancy(), 2),
            "risk_reward": round(self.risk_reward_ratio(), 2),

            # Risk
            "max_drawdown": round(dd["max_drawdown"], 2),
            "max_drawdown_pct": round(dd["max_drawdown_pct"], 2),
            "sharpe_ratio": round(self.sharpe_ratio(), 2),
            "sortino_ratio": round(self.sortino_ratio(), 2),
            "calmar_ratio": round(self.calmar_ratio(), 2),

            # Breakdowns
            "by_strategy": self.by_strategy(),
            "by_hour": self.by_hour()
        }
```

### Backtest Runner Implementation

```python
# backtesting/backtest_runner.py

"""
BACKTEST RUNNER

Main orchestrator for backtesting:
    1. Load data
    2. Run replay
    3. Calculate metrics
    4. Generate report
"""

from backtesting.data_loader import DataLoader
from backtesting.replay_engine import ReplayEngine
from backtesting.metrics import PerformanceMetrics
from datetime import datetime


class BacktestRunner:
    """
    Runs complete backtest
    """

    def __init__(self, data_dir="data/historical"):
        self.data_loader = DataLoader(data_dir)
        self.replay_engine = None
        self.results = None

    def run(self, start_date, end_date, config=None):
        """
        Run backtest for date range

        Args:
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)
            config: Optional config overrides

        Returns:
            dict with complete results
        """
        print(f"[BACKTEST] Running from {start_date} to {end_date}")
        start_time = datetime.now()

        # Load data
        print("[BACKTEST] Loading data...")
        self.data_loader.load_futures_data(start_date, end_date)
        self.data_loader.load_options_data(start_date, end_date)

        # Initialize replay engine
        self.replay_engine = ReplayEngine(self.data_loader)

        # Run day by day
        all_trades = []
        daily_results = []

        trading_days = self.data_loader.get_trading_days()
        print(f"[BACKTEST] Processing {len(trading_days)} trading days...")

        for i, day in enumerate(trading_days):
            day_result = self.replay_engine.run_day(day)
            daily_results.append(day_result)
            all_trades.extend(day_result["trades"])

            if (i + 1) % 10 == 0:
                print(f"[BACKTEST] Processed {i + 1}/{len(trading_days)} days")

        # Calculate metrics
        print("[BACKTEST] Calculating metrics...")
        metrics = PerformanceMetrics(all_trades)
        summary = metrics.get_summary()

        # Compile results
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()

        self.results = {
            "config": {
                "start_date": start_date,
                "end_date": end_date,
                "trading_days": len(trading_days),
                "run_time_seconds": duration
            },
            "metrics": summary,
            "daily_results": daily_results,
            "trades": all_trades
        }

        print(f"[BACKTEST] Complete in {duration:.1f} seconds")
        print(f"[BACKTEST] Total trades: {summary['total_trades']}")
        print(f"[BACKTEST] Win rate: {summary['win_rate']}%")
        print(f"[BACKTEST] Total PnL: Rs {summary['total_pnl']}")

        return self.results

    def print_summary(self):
        """Print formatted summary"""
        if not self.results:
            print("No results. Run backtest first.")
            return

        m = self.results["metrics"]

        print("\n" + "=" * 60)
        print("                    BACKTEST RESULTS")
        print("=" * 60)
        print(f"Period: {self.results['config']['start_date']} to {self.results['config']['end_date']}")
        print(f"Trading Days: {self.results['config']['trading_days']}")
        print("-" * 60)

        print("\nPERFORMANCE")
        print(f"  Total Trades    : {m['total_trades']}")
        print(f"  Win/Loss        : {m['winning_trades']}/{m['losing_trades']}")
        print(f"  Win Rate        : {m['win_rate']}%")
        print(f"  Total PnL       : Rs {m['total_pnl']:,.0f}")

        print("\nRATIOS")
        print(f"  Profit Factor   : {m['profit_factor']}")
        print(f"  Expectancy      : Rs {m['expectancy']:,.0f} per trade")
        print(f"  Risk/Reward     : {m['risk_reward']}")

        print("\nRISK")
        print(f"  Max Drawdown    : Rs {m['max_drawdown']:,.0f} ({m['max_drawdown_pct']}%)")
        print(f"  Sharpe Ratio    : {m['sharpe_ratio']}")
        print(f"  Sortino Ratio   : {m['sortino_ratio']}")

        print("\nBY STRATEGY")
        for strategy, data in m["by_strategy"].items():
            print(f"  {strategy}: {data['trades']} trades, {data['win_rate']:.1f}% win, Rs {data['pnl']:,.0f}")

        print("=" * 60)
```

---

## 2. Performance Analytics (P0 - Critical)

### Purpose

```
Analyze paper trading results to find:
    ✅ Which strategies work best
    ✅ What times are most profitable
    ✅ Which conditions lead to losses
    ✅ Where to improve
```

### Implementation

```python
# analytics/trade_analyzer.py

"""
TRADE ANALYZER

Analyzes trade logs from paper/live trading to find patterns
"""

import json
import os
from datetime import datetime, date
from collections import defaultdict


class TradeAnalyzer:
    """
    Analyzes trade logs to find patterns and insights
    """

    def __init__(self, log_dir="data/trades"):
        self.log_dir = log_dir
        self.trades = []

    def load_trades(self, start_date=None, end_date=None):
        """Load trades from log files"""
        self.trades = []

        for filename in os.listdir(self.log_dir):
            if not filename.endswith("_trades.json"):
                continue

            file_date = filename.split("_")[0]

            # Filter by date
            if start_date and file_date < start_date:
                continue
            if end_date and file_date > end_date:
                continue

            file_path = os.path.join(self.log_dir, filename)
            with open(file_path, "r") as f:
                day_trades = json.load(f)
                self.trades.extend(day_trades)

        print(f"Loaded {len(self.trades)} trade records")
        return self.trades

    def analyze_by_strategy(self):
        """Analyze performance by strategy type"""
        strategies = defaultdict(lambda: {"trades": 0, "wins": 0, "pnl": 0})

        for trade in self.trades:
            if trade.get("type") != "EXIT":
                continue

            strategy_type = trade.get("strategy_type", "UNKNOWN")
            pnl = trade.get("pnl", 0) or 0

            strategies[strategy_type]["trades"] += 1
            strategies[strategy_type]["pnl"] += pnl
            if pnl > 0:
                strategies[strategy_type]["wins"] += 1

        # Calculate win rates
        results = {}
        for strategy, data in strategies.items():
            results[strategy] = {
                "trades": data["trades"],
                "wins": data["wins"],
                "win_rate": (data["wins"] / data["trades"] * 100) if data["trades"] > 0 else 0,
                "pnl": data["pnl"]
            }

        return results

    def analyze_by_time(self):
        """Analyze performance by hour"""
        hours = defaultdict(lambda: {"trades": 0, "wins": 0, "pnl": 0})

        for trade in self.trades:
            if trade.get("type") != "ENTRY":
                continue

            minute = trade.get("minute", "00:00")
            hour = minute.split(":")[0]
            pnl = self._get_trade_pnl(trade)

            hours[hour]["trades"] += 1
            hours[hour]["pnl"] += pnl
            if pnl > 0:
                hours[hour]["wins"] += 1

        return dict(hours)

    def analyze_by_regime(self):
        """Analyze performance by market regime"""
        regimes = defaultdict(lambda: {"trades": 0, "wins": 0, "pnl": 0})

        for trade in self.trades:
            if trade.get("type") != "ENTRY":
                continue

            regime = trade.get("regime", "UNKNOWN")
            pnl = self._get_trade_pnl(trade)

            regimes[regime]["trades"] += 1
            regimes[regime]["pnl"] += pnl
            if pnl > 0:
                regimes[regime]["wins"] += 1

        return dict(regimes)

    def analyze_by_gex(self):
        """Analyze performance by GEX mode"""
        gex_modes = defaultdict(lambda: {"trades": 0, "wins": 0, "pnl": 0})

        for trade in self.trades:
            if trade.get("type") != "ENTRY":
                continue

            gex_mode = trade.get("gex_mode", "UNKNOWN")
            pnl = self._get_trade_pnl(trade)

            gex_modes[gex_mode]["trades"] += 1
            gex_modes[gex_mode]["pnl"] += pnl
            if pnl > 0:
                gex_modes[gex_mode]["wins"] += 1

        return dict(gex_modes)

    def find_losing_patterns(self):
        """Find common patterns in losing trades"""
        losing_trades = []

        for trade in self.trades:
            if trade.get("type") == "EXIT" and (trade.get("pnl", 0) or 0) < 0:
                losing_trades.append(trade)

        # Analyze patterns
        patterns = {
            "by_regime": defaultdict(int),
            "by_gex": defaultdict(int),
            "by_hour": defaultdict(int),
            "by_exit_reason": defaultdict(int)
        }

        for trade in losing_trades:
            # These would come from matching entry
            patterns["by_exit_reason"][trade.get("exit_reason", "UNKNOWN")] += 1

        return {
            "total_losses": len(losing_trades),
            "patterns": patterns
        }

    def get_summary_report(self):
        """Generate complete summary report"""
        return {
            "total_trades": len([t for t in self.trades if t.get("type") == "ENTRY"]),
            "by_strategy": self.analyze_by_strategy(),
            "by_time": self.analyze_by_time(),
            "by_regime": self.analyze_by_regime(),
            "by_gex": self.analyze_by_gex(),
            "losing_patterns": self.find_losing_patterns()
        }

    def _get_trade_pnl(self, entry_trade):
        """Find PnL for an entry trade by matching with exit"""
        # Match entry with exit
        entry_minute = entry_trade.get("minute")
        strategy = entry_trade.get("strategy")

        for trade in self.trades:
            if trade.get("type") == "EXIT":
                if trade.get("entry_minute") == entry_minute:
                    return trade.get("pnl", 0) or 0

        return 0

    def print_report(self):
        """Print formatted report"""
        report = self.get_summary_report()

        print("\n" + "=" * 60)
        print("                    TRADE ANALYSIS REPORT")
        print("=" * 60)

        print(f"\nTotal Trades: {report['total_trades']}")

        print("\nBY STRATEGY:")
        for strategy, data in report["by_strategy"].items():
            print(f"  {strategy}: {data['trades']} trades, "
                  f"{data['win_rate']:.1f}% win, Rs {data['pnl']:,.0f}")

        print("\nBY HOUR:")
        for hour, data in sorted(report["by_time"].items()):
            win_rate = (data["wins"] / data["trades"] * 100) if data["trades"] > 0 else 0
            print(f"  {hour}:00 - {data['trades']} trades, {win_rate:.1f}% win")

        print("\nBY REGIME:")
        for regime, data in report["by_regime"].items():
            win_rate = (data["wins"] / data["trades"] * 100) if data["trades"] > 0 else 0
            print(f"  {regime}: {data['trades']} trades, {win_rate:.1f}% win")

        print("\nLOSING PATTERNS:")
        patterns = report["losing_patterns"]
        print(f"  Total Losses: {patterns['total_losses']}")

        print("=" * 60)
```

---

## 3. IV Regime Detection (P1)

### Purpose

```
IV (Implied Volatility) tells market expectation:

    HIGH IV (>70th percentile):
        → Premiums are expensive
        → CREDIT spreads favorable (sell expensive premium)
        → Market expects big move

    LOW IV (<30th percentile):
        → Premiums are cheap
        → DEBIT spreads favorable (buy cheap options)
        → Market is calm

Current system calculates IV but doesn't use it for strategy bias!
```

### Implementation

```python
# decision_engine/iv_analyzer.py

"""
IV ANALYZER

Analyzes Implied Volatility for strategy optimization:
    1. Calculate IV percentile (where is IV vs history)
    2. Detect IV regime (HIGH/NORMAL/LOW)
    3. Provide strategy bias
    4. Detect IV crush/expansion
"""

from collections import deque
from datetime import datetime, date


class IVAnalyzer:
    """
    IV Regime Detection for Strategy Optimization
    """

    def __init__(self, lookback_days=30, history_size=2000):
        """
        Args:
            lookback_days: Days to consider for percentile
            history_size: Max IV values to store
        """
        self.lookback_days = lookback_days
        self.iv_history = deque(maxlen=history_size)
        self.daily_iv = {}  # date -> [iv values]

    # ─────────────────────────────────────────
    # IV TRACKING
    # ─────────────────────────────────────────

    def update(self, iv, timestamp=None):
        """
        Update IV history

        Args:
            iv: Current ATM IV
            timestamp: Current timestamp
        """
        if iv is None or iv <= 0:
            return

        self.iv_history.append(iv)

        # Track daily for percentile calculation
        today = timestamp.date() if timestamp else date.today()
        if today not in self.daily_iv:
            self.daily_iv[today] = []
        self.daily_iv[today].append(iv)

    # ─────────────────────────────────────────
    # PERCENTILE CALCULATION
    # ─────────────────────────────────────────

    def calculate_iv_percentile(self, current_iv):
        """
        Calculate IV percentile vs history

        IV Percentile = What % of historical IVs is current IV higher than

        Returns:
            float: 0-100 percentile
        """
        if len(self.iv_history) < 20:
            return 50.0  # Not enough data, assume normal

        sorted_ivs = sorted(self.iv_history)
        rank = sum(1 for iv in sorted_ivs if iv <= current_iv)
        percentile = (rank / len(sorted_ivs)) * 100

        return round(percentile, 1)

    def calculate_iv_rank(self, current_iv):
        """
        Calculate IV Rank

        IV Rank = (Current - Min) / (Max - Min) * 100

        Returns:
            float: 0-100 rank
        """
        if len(self.iv_history) < 20:
            return 50.0

        min_iv = min(self.iv_history)
        max_iv = max(self.iv_history)

        if max_iv == min_iv:
            return 50.0

        rank = (current_iv - min_iv) / (max_iv - min_iv) * 100
        return round(rank, 1)

    # ─────────────────────────────────────────
    # REGIME DETECTION
    # ─────────────────────────────────────────

    def get_iv_regime(self, current_iv):
        """
        Classify IV into regime

        Returns:
            str: HIGH_IV, NORMAL_IV, or LOW_IV
        """
        percentile = self.calculate_iv_percentile(current_iv)

        if percentile >= 70:
            return "HIGH_IV"
        elif percentile <= 30:
            return "LOW_IV"
        else:
            return "NORMAL_IV"

    def get_strategy_bias(self, iv_regime):
        """
        Get strategy recommendation based on IV regime

        Returns:
            dict with bias, reason, multipliers
        """
        if iv_regime == "HIGH_IV":
            return {
                "bias": "CREDIT",
                "reason": "High IV = expensive premiums = sell premium",
                "debit_multiplier": 0.8,    # Reduce DEBIT confidence
                "credit_multiplier": 1.2,   # Boost CREDIT confidence
                "naked_multiplier": 0.5     # Reduce NAKED even more
            }
        elif iv_regime == "LOW_IV":
            return {
                "bias": "DEBIT",
                "reason": "Low IV = cheap premiums = buy options",
                "debit_multiplier": 1.2,
                "credit_multiplier": 0.8,
                "naked_multiplier": 0.7
            }
        else:
            return {
                "bias": "NEUTRAL",
                "reason": "Normal IV = no strategy bias",
                "debit_multiplier": 1.0,
                "credit_multiplier": 1.0,
                "naked_multiplier": 1.0
            }

    # ─────────────────────────────────────────
    # IV CHANGE DETECTION
    # ─────────────────────────────────────────

    def detect_iv_change(self, current_iv, lookback_minutes=30):
        """
        Detect significant IV changes

        Returns:
            dict with change direction and magnitude
        """
        if len(self.iv_history) < lookback_minutes:
            return {"change": "STABLE", "magnitude": 0}

        past_iv = list(self.iv_history)[-lookback_minutes]
        change_pct = ((current_iv - past_iv) / past_iv) * 100

        if change_pct > 10:
            return {"change": "IV_SPIKE", "magnitude": change_pct}
        elif change_pct < -10:
            return {"change": "IV_CRUSH", "magnitude": change_pct}
        else:
            return {"change": "STABLE", "magnitude": change_pct}

    # ─────────────────────────────────────────
    # STATUS
    # ─────────────────────────────────────────

    def get_status(self, current_iv):
        """Get complete IV analysis"""
        percentile = self.calculate_iv_percentile(current_iv)
        rank = self.calculate_iv_rank(current_iv)
        regime = self.get_iv_regime(current_iv)
        bias = self.get_strategy_bias(regime)
        change = self.detect_iv_change(current_iv)

        return {
            "current_iv": current_iv,
            "percentile": percentile,
            "rank": rank,
            "regime": regime,
            "bias": bias,
            "change": change,
            "history_size": len(self.iv_history)
        }
```

### Integration with Strategy Selector

```python
# In strategy_selector.py - add IV bias

def select_strategy(self, market_mode, direction, gex_mode, of_state,
                    of_bias, nearest_support, nearest_resistance, ltp,
                    wall_strength, iv_regime=None):
    """
    Select strategy with IV regime consideration
    """
    # ... existing logic ...

    # Apply IV bias to confidence
    if iv_regime:
        iv_bias = self._get_iv_adjustment(iv_regime, strategy_type)
        confidence_score *= iv_bias

    # ... rest of logic ...

def _get_iv_adjustment(self, iv_regime, strategy_type):
    """Get confidence adjustment based on IV"""
    adjustments = {
        "HIGH_IV": {"DEBIT": 0.8, "CREDIT": 1.2, "NAKED": 0.5},
        "LOW_IV": {"DEBIT": 1.2, "CREDIT": 0.8, "NAKED": 0.7},
        "NORMAL_IV": {"DEBIT": 1.0, "CREDIT": 1.0, "NAKED": 1.0}
    }
    return adjustments.get(iv_regime, {}).get(strategy_type, 1.0)
```

---

## 4. Time-Based Filters (P1)

### Purpose

```
Market behavior varies throughout the day:

    09:15-09:30  = Opening chaos, unpredictable
    09:30-10:30  = Trend establishment, BEST window
    10:30-12:00  = Mid-morning, moderate
    12:00-14:00  = Lunch lull, low volume, choppy
    14:00-15:00  = Afternoon pickup, can be tricky
    15:00-15:30  = Closing, high gamma risk

Trading the same way all day = leaving money on table!
```

### Implementation

```python
# decision_engine/time_filter.py

"""
TIME FILTER

Adjusts trading based on time of day:
    1. Block trading in bad windows
    2. Boost confidence in good windows
    3. Exit-only mode near close
"""


class TimeFilter:
    """
    Time-based trading adjustments
    """

    # Time windows with characteristics
    TIME_WINDOWS = {
        "OPENING": {
            "start": "09:15",
            "end": "09:30",
            "action": "NO_TRADE",
            "confidence_boost": 0,
            "reason": "Opening auction volatility, unpredictable"
        },
        "MORNING_TREND": {
            "start": "09:30",
            "end": "10:30",
            "action": "AGGRESSIVE",
            "confidence_boost": 1.3,
            "reason": "Best trend establishment window"
        },
        "MID_MORNING": {
            "start": "10:30",
            "end": "12:00",
            "action": "NORMAL",
            "confidence_boost": 1.0,
            "reason": "Moderate activity, normal trading"
        },
        "LUNCH": {
            "start": "12:00",
            "end": "13:30",
            "action": "CAUTIOUS",
            "confidence_boost": 0.7,
            "reason": "Low volume, choppy price action"
        },
        "AFTERNOON": {
            "start": "13:30",
            "end": "14:45",
            "action": "NORMAL",
            "confidence_boost": 1.0,
            "reason": "Activity picks up"
        },
        "CLOSING": {
            "start": "14:45",
            "end": "15:30",
            "action": "EXIT_ONLY",
            "confidence_boost": 0,
            "reason": "High gamma risk, exit existing positions"
        }
    }

    def __init__(self):
        self.current_window = None

    def get_time_window(self, current_minute):
        """
        Get current time window

        Args:
            current_minute: Time string (HH:MM)

        Returns:
            tuple: (window_name, window_config)
        """
        for window_name, config in self.TIME_WINDOWS.items():
            if config["start"] <= current_minute < config["end"]:
                self.current_window = window_name
                return window_name, config

        return "AFTER_HOURS", {"action": "NO_TRADE", "confidence_boost": 0}

    def should_trade(self, current_minute):
        """
        Should we take new trades now?

        Returns:
            tuple: (allowed: bool, reason: str)
        """
        window_name, config = self.get_time_window(current_minute)

        if config["action"] == "NO_TRADE":
            return False, f"No trading: {config['reason']}"
        elif config["action"] == "EXIT_ONLY":
            return False, f"Exit only: {config['reason']}"
        else:
            return True, f"Trading allowed: {window_name}"

    def get_confidence_adjustment(self, current_minute):
        """
        Get confidence multiplier for current time

        Returns:
            float: Multiplier (0.7 - 1.3)
        """
        window_name, config = self.get_time_window(current_minute)
        return config.get("confidence_boost", 1.0)

    def is_exit_only(self, current_minute):
        """Check if we're in exit-only mode"""
        window_name, config = self.get_time_window(current_minute)
        return config["action"] == "EXIT_ONLY"

    def get_status(self, current_minute):
        """Get complete time filter status"""
        window_name, config = self.get_time_window(current_minute)

        return {
            "current_time": current_minute,
            "window": window_name,
            "action": config["action"],
            "confidence_boost": config["confidence_boost"],
            "reason": config["reason"],
            "can_trade": config["action"] in ["NORMAL", "AGGRESSIVE", "CAUTIOUS"]
        }
```

---

## 5. Dynamic Position Sizing (P1)

### Purpose

```
Fixed position sizing ignores valuable information:

    HIGH confidence + MOMENTUM regime = Should take more risk
    LOW confidence + BALANCED regime = Should take less risk

Current: Always 1-2 lots regardless of conditions
Better: Size based on multiple factors
```

### Implementation

```python
# decision_engine/position_sizer.py

"""
DYNAMIC POSITION SIZER

Calculates optimal position size based on:
    1. Signal confidence
    2. Market regime
    3. IV regime
    4. Recent performance
    5. Consecutive losses
"""

from config.risk_config import MAX_LOTS_PER_TRADE


class DynamicPositionSizer:
    """
    Intelligent position sizing
    """

    def __init__(self, base_lots=1, max_lots=None):
        """
        Args:
            base_lots: Starting lot count
            max_lots: Maximum lots (from config if None)
        """
        self.base_lots = base_lots
        self.max_lots = max_lots or MAX_LOTS_PER_TRADE
        self.recent_pnl = 0
        self.consecutive_losses = 0

    def update_performance(self, pnl):
        """Update with latest trade result"""
        self.recent_pnl += pnl

        if pnl < 0:
            self.consecutive_losses += 1
        else:
            self.consecutive_losses = 0

    def reset_daily(self):
        """Reset at start of day"""
        self.recent_pnl = 0
        self.consecutive_losses = 0

    def calculate_lots(self, confidence, regime, iv_regime=None,
                       time_window=None, confirmation_score=None):
        """
        Calculate optimal lot size

        Args:
            confidence: "HIGH", "MEDIUM", "LOW"
            regime: Market regime
            iv_regime: IV regime (optional)
            time_window: Current time window (optional)
            confirmation_score: Signal confirmation score (optional)

        Returns:
            int: Optimal lot count
        """
        lots = float(self.base_lots)
        adjustments = []

        # 1. Confidence adjustment
        if confidence == "HIGH":
            lots += 0.5
            adjustments.append("+0.5 (HIGH confidence)")
        elif confidence == "LOW":
            lots -= 0.5
            adjustments.append("-0.5 (LOW confidence)")

        # 2. Regime adjustment
        if regime == "MOMENTUM_TREND":
            lots += 0.5
            adjustments.append("+0.5 (MOMENTUM regime)")
        elif regime == "BALANCED_RANGE":
            lots -= 0.5
            adjustments.append("-0.5 (BALANCED regime)")

        # 3. IV regime adjustment
        if iv_regime == "HIGH_IV":
            lots -= 0.25  # More cautious in high vol
            adjustments.append("-0.25 (HIGH_IV)")
        elif iv_regime == "LOW_IV":
            lots += 0.25  # More confident in low vol
            adjustments.append("+0.25 (LOW_IV)")

        # 4. Time window adjustment
        if time_window == "MORNING_TREND":
            lots += 0.5
            adjustments.append("+0.5 (MORNING window)")
        elif time_window == "LUNCH":
            lots -= 0.5
            adjustments.append("-0.5 (LUNCH window)")

        # 5. Confirmation score adjustment
        if confirmation_score is not None:
            if confirmation_score >= 4:
                lots += 0.5
                adjustments.append("+0.5 (STRONG confirmation)")
            elif confirmation_score <= 2:
                lots -= 0.5
                adjustments.append("-0.5 (WEAK confirmation)")

        # 6. Recent performance adjustment
        if self.recent_pnl < -3000:
            lots -= 0.5
            adjustments.append("-0.5 (recent losses)")

        # 7. Consecutive losses adjustment
        if self.consecutive_losses >= 2:
            lots -= 0.5
            adjustments.append(f"-0.5 ({self.consecutive_losses} consecutive losses)")

        # Apply limits
        lots = max(1, min(self.max_lots, round(lots)))

        return {
            "lots": int(lots),
            "base": self.base_lots,
            "max": self.max_lots,
            "adjustments": adjustments,
            "reason": self._format_reason(adjustments)
        }

    def _format_reason(self, adjustments):
        """Format adjustment reason"""
        if not adjustments:
            return "Base lots (no adjustments)"
        return " | ".join(adjustments)
```

---

## 6. Signal Confirmation (P2)

### Purpose

```
Single signal → Lower probability
Multiple confirmations → Higher probability

Check if multiple factors agree before trading
```

### Implementation

```python
# decision_engine/signal_confirmer.py

"""
SIGNAL CONFIRMER

Multi-factor signal confirmation:
    1. Score direction matches trade direction
    2. OrderFlow confirms direction
    3. OrderFlow is INITIATIVE
    4. GEX supports the move
    5. No strong wall blocking
"""


class SignalConfirmer:
    """
    Multi-factor signal confirmation
    """

    CONFIRMATIONS = {
        "SCORE_ALIGNED": "Base score confirms direction",
        "OF_ALIGNED": "OrderFlow bias confirms direction",
        "OF_INITIATIVE": "OrderFlow is INITIATIVE (active buyers/sellers)",
        "GEX_SUPPORTIVE": "GEX mode supports extended move",
        "NO_WALL_BLOCK": "No strong wall blocking within range"
    }

    def confirm_signal(self, direction, score, of_bias, of_state,
                       gex_mode, wall_strength, wall_distance):
        """
        Check how many factors confirm the signal

        Args:
            direction: "Bullish" or "Bearish"
            score: Base score
            of_bias: OrderFlow bias
            of_state: OrderFlow state
            gex_mode: GEX mode
            wall_strength: Nearest wall strength
            wall_distance: Distance to nearest wall

        Returns:
            dict with confirmation details
        """
        confirmations = []
        missing = []

        # 1. Score confirms direction
        if direction == "Bullish" and score > 20:
            confirmations.append("SCORE_ALIGNED")
        elif direction == "Bearish" and score < -20:
            confirmations.append("SCORE_ALIGNED")
        else:
            missing.append("SCORE_ALIGNED")

        # 2. OrderFlow confirms direction
        if direction == "Bullish" and of_bias == "BULLISH":
            confirmations.append("OF_ALIGNED")
        elif direction == "Bearish" and of_bias == "BEARISH":
            confirmations.append("OF_ALIGNED")
        else:
            missing.append("OF_ALIGNED")

        # 3. OrderFlow is INITIATIVE
        if of_state == "INITIATIVE":
            confirmations.append("OF_INITIATIVE")
        else:
            missing.append("OF_INITIATIVE")

        # 4. GEX supports
        if gex_mode == "SHORT_GAMMA":
            confirmations.append("GEX_SUPPORTIVE")
        else:
            missing.append("GEX_SUPPORTIVE")

        # 5. No strong wall blocking
        if wall_strength != "STRONG" or wall_distance > 30:
            confirmations.append("NO_WALL_BLOCK")
        else:
            missing.append("NO_WALL_BLOCK")

        # Calculate score
        score = len(confirmations)
        max_score = len(self.CONFIRMATIONS)

        # Recommendation
        if score >= 4:
            recommendation = "STRONG_ENTRY"
            action = "Full size position"
        elif score >= 3:
            recommendation = "NORMAL_ENTRY"
            action = "Standard position"
        elif score >= 2:
            recommendation = "WEAK_ENTRY"
            action = "Reduced size or skip"
        else:
            recommendation = "AVOID"
            action = "Do not trade"

        return {
            "score": score,
            "max_score": max_score,
            "percentage": round(score / max_score * 100, 1),
            "confirmations": confirmations,
            "missing": missing,
            "recommendation": recommendation,
            "action": action
        }

    def get_confirmation_details(self, confirmations):
        """Get readable details for confirmations"""
        return [
            {"code": c, "description": self.CONFIRMATIONS.get(c, c)}
            for c in confirmations
        ]
```

---

## 7. Volatility Adjustment (P2)

### Purpose

```
High volatility = Wider stops, bigger targets, smaller size
Low volatility = Tighter stops, smaller targets, normal size

Adapt parameters to market conditions
```

### Implementation

```python
# decision_engine/volatility_adjuster.py

"""
VOLATILITY ADJUSTER

Adjusts trading parameters based on current volatility:
    1. ATR-based volatility measurement
    2. Dynamic stop loss
    3. Dynamic targets
    4. Position size adjustment
"""

from collections import deque
import numpy as np


class VolatilityAdjuster:
    """
    Adjusts parameters based on volatility
    """

    def __init__(self, atr_period=14, history_size=100):
        self.atr_period = atr_period
        self.atr_history = deque(maxlen=history_size)
        self.candle_history = deque(maxlen=atr_period + 1)

    def update(self, high, low, close):
        """Update with new candle data"""
        self.candle_history.append({
            "high": high,
            "low": low,
            "close": close
        })

        if len(self.candle_history) >= 2:
            atr = self._calculate_atr()
            if atr:
                self.atr_history.append(atr)

    def _calculate_atr(self):
        """Calculate Average True Range"""
        if len(self.candle_history) < 2:
            return None

        true_ranges = []
        candles = list(self.candle_history)

        for i in range(1, len(candles)):
            high = candles[i]["high"]
            low = candles[i]["low"]
            prev_close = candles[i - 1]["close"]

            tr = max(
                high - low,
                abs(high - prev_close),
                abs(low - prev_close)
            )
            true_ranges.append(tr)

        if len(true_ranges) >= self.atr_period:
            return np.mean(true_ranges[-self.atr_period:])
        return np.mean(true_ranges) if true_ranges else None

    def get_current_atr(self):
        """Get current ATR value"""
        if self.atr_history:
            return self.atr_history[-1]
        return None

    def get_volatility_regime(self):
        """
        Classify current volatility

        Returns:
            str: HIGH_VOLATILITY, NORMAL_VOLATILITY, LOW_VOLATILITY
        """
        current_atr = self.get_current_atr()
        if current_atr is None or len(self.atr_history) < 20:
            return "NORMAL_VOLATILITY"

        avg_atr = np.mean(list(self.atr_history)[-20:])

        if current_atr > avg_atr * 1.5:
            return "HIGH_VOLATILITY"
        elif current_atr < avg_atr * 0.7:
            return "LOW_VOLATILITY"
        else:
            return "NORMAL_VOLATILITY"

    def get_adjusted_parameters(self):
        """
        Get volatility-adjusted trading parameters

        Returns:
            dict with adjusted parameters
        """
        regime = self.get_volatility_regime()
        current_atr = self.get_current_atr() or 20  # Default

        if regime == "HIGH_VOLATILITY":
            return {
                "regime": regime,
                "score_threshold": 35,       # Higher threshold
                "wall_distance": 30,         # Need more room
                "stop_loss_pts": current_atr * 2,   # Wider stop
                "target_pts": current_atr * 3,      # Bigger target
                "lot_multiplier": 0.7,       # Reduce size
                "reason": "High volatility - wider stops, smaller size"
            }
        elif regime == "LOW_VOLATILITY":
            return {
                "regime": regime,
                "score_threshold": 20,       # Lower threshold OK
                "wall_distance": 15,         # Tighter OK
                "stop_loss_pts": current_atr * 1.5,
                "target_pts": current_atr * 2,
                "lot_multiplier": 1.0,       # Normal size
                "reason": "Low volatility - tighter stops, normal size"
            }
        else:
            return {
                "regime": regime,
                "score_threshold": 25,
                "wall_distance": 20,
                "stop_loss_pts": current_atr * 1.75,
                "target_pts": current_atr * 2.5,
                "lot_multiplier": 1.0,
                "reason": "Normal volatility - standard parameters"
            }
```

---

## 8. Dashboard & Monitoring (P2)

### Purpose

```
Real-time visibility into:
    - Current market conditions
    - Open positions and PnL
    - Recent signals and trades
    - System health
```

### Implementation

```python
# dashboard/live_monitor.py

"""
LIVE MONITOR

Real-time dashboard for trading system:
    1. Market status display
    2. Position tracking
    3. Today's performance
    4. Signal log
"""

import os
from datetime import datetime


class LiveMonitor:
    """
    Console-based live monitoring dashboard
    """

    def __init__(self):
        self.last_update = None

    def clear_screen(self):
        """Clear console"""
        os.system('cls' if os.name == 'nt' else 'clear')

    def display(self, market_data, position_data, performance_data, signals):
        """
        Display dashboard

        Args:
            market_data: Current market conditions
            position_data: Current position status
            performance_data: Today's performance
            signals: Recent signals
        """
        self.clear_screen()
        self.last_update = datetime.now()

        width = 70

        # Header
        print("=" * width)
        print(f"{'NIFTY DECISION ENGINE - LIVE MONITOR':^{width}}")
        print(f"{'Last Update: ' + self.last_update.strftime('%H:%M:%S'):^{width}}")
        print("=" * width)

        # Market Status
        self._print_market_section(market_data, width)

        # Position Status
        self._print_position_section(position_data, width)

        # Performance
        self._print_performance_section(performance_data, width)

        # Recent Signals
        self._print_signals_section(signals, width)

        print("=" * width)

    def _print_market_section(self, data, width):
        """Print market status section"""
        print("\n" + "-" * width)
        print("MARKET STATUS")
        print("-" * width)

        ltp = data.get("ltp", 0)
        change = data.get("change_pct", 0)
        mode = data.get("market_mode", "UNKNOWN")
        direction = data.get("direction", "Neutral")
        gex = data.get("gex_mode", "UNKNOWN")
        of_bias = data.get("of_bias", "NEUTRAL")
        of_state = data.get("of_state", "BALANCED")
        iv = data.get("iv", 0)
        iv_pct = data.get("iv_percentile", 50)

        print(f"  NIFTY      : {ltp:,.0f} ({change:+.2f}%)")
        print(f"  Mode       : {mode} ({direction})")
        print(f"  GEX        : {gex}")
        print(f"  OrderFlow  : {of_bias} ({of_state})")
        print(f"  IV         : {iv:.1f} ({iv_pct:.0f}th percentile)")

    def _print_position_section(self, data, width):
        """Print position section"""
        print("\n" + "-" * width)
        print("POSITION STATUS")
        print("-" * width)

        if data.get("has_position"):
            strategy = data.get("strategy", "UNKNOWN")
            direction = data.get("direction", "")
            entry = data.get("entry_price", 0)
            entry_time = data.get("entry_time", "")
            current_pnl = data.get("unrealized_pnl", 0)
            lots = data.get("lots", 0)

            pnl_color = "+" if current_pnl >= 0 else ""
            print(f"  Status     : OPEN")
            print(f"  Strategy   : {strategy} ({direction})")
            print(f"  Entry      : {entry:,.0f} @ {entry_time}")
            print(f"  Lots       : {lots}")
            print(f"  MTM PnL    : Rs {pnl_color}{current_pnl:,.0f}")
        else:
            print(f"  Status     : NO POSITION")

    def _print_performance_section(self, data, width):
        """Print performance section"""
        print("\n" + "-" * width)
        print("TODAY'S PERFORMANCE")
        print("-" * width)

        trades = data.get("total_trades", 0)
        wins = data.get("winning_trades", 0)
        losses = data.get("losing_trades", 0)
        pnl = data.get("realized_pnl", 0)
        win_rate = (wins / trades * 100) if trades > 0 else 0

        pnl_color = "+" if pnl >= 0 else ""
        print(f"  Trades     : {trades} (W:{wins} / L:{losses})")
        print(f"  Win Rate   : {win_rate:.1f}%")
        print(f"  Realized   : Rs {pnl_color}{pnl:,.0f}")

    def _print_signals_section(self, signals, width):
        """Print recent signals"""
        print("\n" + "-" * width)
        print("RECENT SIGNALS")
        print("-" * width)

        if not signals:
            print("  No recent signals")
            return

        for signal in signals[-5:]:  # Last 5
            time = signal.get("time", "")
            action = signal.get("action", "")
            reason = signal.get("reason", "")
            print(f"  {time} | {action:12} | {reason[:40]}")
```

---

## File Structure Summary

```
decision_engine/
├── ... existing files ...
├── iv_analyzer.py           # NEW - IV regime detection
├── time_filter.py           # NEW - Time-based filters
├── position_sizer.py        # NEW - Dynamic sizing
├── signal_confirmer.py      # NEW - Multi-factor confirmation
└── volatility_adjuster.py   # NEW - Volatility adjustments

analytics/
├── __init__.py              # NEW
├── trade_analyzer.py        # NEW - Trade analysis
├── performance_metrics.py   # NEW - Metric calculations
└── report_generator.py      # NEW - Report generation

backtesting/
├── __init__.py              # NEW
├── data_loader.py           # NEW - Load historical data
├── replay_engine.py         # NEW - Market simulation
├── backtest_runner.py       # NEW - Run backtests
└── metrics.py               # NEW - Backtest metrics

dashboard/
├── __init__.py              # NEW
└── live_monitor.py          # NEW - Real-time dashboard

data/
├── trades/                  # Existing - Trade logs
└── historical/              # NEW - Historical data for backtesting
    ├── nifty_futures_1min.csv
    └── nifty_options.csv
```

---

## Implementation Roadmap

```
┌─────────────────────────────────────────────────────────────────────────┐
│                                                                          │
│   PHASE-6B IMPLEMENTATION TIMELINE                                      │
│                                                                          │
│   WEEK 1-2: Analytics Foundation (P0)                                   │
│   ─────────────────────────────────────                                 │
│   ☐ Create analytics/trade_analyzer.py                                  │
│   ☐ Create analytics/performance_metrics.py                            │
│   ☐ Analyze existing paper trading logs                                 │
│   ☐ Generate first insights report                                      │
│   ☐ Identify winning/losing patterns                                    │
│                                                                          │
│   WEEK 2-3: Backtesting Framework (P0)                                  │
│   ─────────────────────────────────────                                 │
│   ☐ Collect 3+ months historical data                                   │
│   ☐ Create backtesting/data_loader.py                                  │
│   ☐ Create backtesting/replay_engine.py                                │
│   ☐ Create backtesting/metrics.py                                      │
│   ☐ Run first backtest, calculate Sharpe                               │
│                                                                          │
│   WEEK 3-4: Signal Enhancement (P1)                                     │
│   ─────────────────────────────────────                                 │
│   ☐ Create iv_analyzer.py                                               │
│   ☐ Create time_filter.py                                               │
│   ☐ Integrate IV regime into strategy selector                         │
│   ☐ Add time-based entry restrictions                                   │
│   ☐ Test improvements via backtest                                      │
│                                                                          │
│   WEEK 4-5: Position & Risk (P1)                                        │
│   ─────────────────────────────────────                                 │
│   ☐ Create position_sizer.py                                            │
│   ☐ Create signal_confirmer.py                                          │
│   ☐ Integrate dynamic sizing                                            │
│   ☐ Add confirmation scoring                                            │
│                                                                          │
│   WEEK 5-6: Volatility & Dashboard (P2)                                 │
│   ─────────────────────────────────────                                 │
│   ☐ Create volatility_adjuster.py                                       │
│   ☐ Create dashboard/live_monitor.py                                   │
│   ☐ Add real-time monitoring                                            │
│                                                                          │
│   ONGOING: Iterate & Improve                                            │
│   ─────────────────────────────────────                                 │
│   ☐ Run paper trading with all improvements                            │
│   ☐ Analyze weekly results                                              │
│   ☐ Tune parameters based on data                                       │
│   ☐ Target: 60%+ win rate before Phase-7                               │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Expected Impact

| Improvement | Expected Impact | Measurement |
|-------------|-----------------|-------------|
| Backtesting | Know historical performance | Sharpe > 1.0 |
| Analytics | Identify what works | Data-driven decisions |
| IV Regime | 10-15% better strategy selection | Higher win rate on matched trades |
| Time Filters | Avoid 30% of losing trades | Fewer losses in bad hours |
| Dynamic Sizing | Better risk-adjusted returns | Higher Sharpe ratio |
| Confirmation | 15-20% higher win rate | Confirmed signals outperform |
| Volatility Adj | Fewer stopped out trades | Lower drawdown |
| Dashboard | Real-time awareness | Faster reaction to issues |

---

## Success Criteria

Before moving to Phase-7 (Live Trading):

| Metric | Target | Current |
|--------|--------|---------|
| Win Rate | > 58% | TBD |
| Profit Factor | > 1.5 | TBD |
| Sharpe Ratio | > 1.0 | TBD |
| Max Drawdown | < 15% | TBD |
| Expectancy | > Rs 200/trade | TBD |

---

## Summary

Phase-6B transforms the trading system from basic to professional-grade:

1. **Backtesting** - Know your edge before risking money
2. **Analytics** - Data-driven improvement
3. **IV Regime** - Volatility-aware strategy selection
4. **Time Filters** - Trade in profitable windows only
5. **Dynamic Sizing** - Risk more when confident
6. **Confirmation** - Multiple factors = higher probability
7. **Volatility Adjustment** - Adapt to market conditions
8. **Dashboard** - Real-time monitoring

**Goal: Increase probability from ~55% to 65%+ before live trading**
