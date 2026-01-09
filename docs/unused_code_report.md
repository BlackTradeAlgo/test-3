# Unused Code Report - NIFTY Decision Engine

## Overview

This document lists all code, functions, and configurations that exist in the project but are not currently being used. Each item includes the reason why it's unused and the recommended action.

**Scan Date:** Phase-6A Implementation Complete

---

## Summary

| Category | Count | Action |
|----------|-------|--------|
| P0 - High Priority (Bugs) | 2 | Fix Immediately |
| P1 - Medium Priority (Quality) | 3 | Fix This Week |
| P2 - Low Priority (Utility) | 12 | Keep As-Is |
| Phase-7 (Deferred) | 7 | No Action Now |
| **Total Unused Items** | **24** | |

---

## P0 - High Priority (Fix Immediately)

> These are bugs or inconsistencies that could cause unexpected behavior.

### Issue 1: CREDIT_EXIT_TIME Hardcoded

| Field | Value |
|-------|-------|
| **File** | `decision_engine/strategy_engine/exit_engine.py` |
| **Line** | 109 |
| **Config Defined** | `config/risk_config.py:52` |
| **Problem** | Config value exists but hardcoded "14:45" used instead |
| **Risk** | User changes config, but code ignores it |

**Current Code:**
```python
# exit_engine.py line 109
if current_minute >= "14:45":  # HARDCODED
```

**Should Be:**
```python
from config.risk_config import CREDIT_EXIT_TIME
if current_minute >= CREDIT_EXIT_TIME:  # FROM CONFIG
```

---

### Issue 2: Exit Actions Not Handled

| Field | Value |
|-------|-------|
| **File** | `main_decision.py` |
| **Line** | ~393-407 |
| **Problem** | ExitEngine returns 6 actions, but only FULL_EXIT is handled |
| **Risk** | PARTIAL_EXIT, TRAIL_TIGHTER ignored = potential losses |

**Exit Actions Status:**

| Action | Returned By | Handled | Risk |
|--------|-------------|---------|------|
| `FULL_EXIT` | ExitEngine | YES | None |
| `PARTIAL_EXIT` | ExitEngine | NO | Position stays full open |
| `TRAIL_TIGHTER` | ExitEngine | NO | No trailing stop |
| `CONSIDER_EXIT` | ExitEngine | NO | Warning ignored |
| `HOLD_STRONG` | ExitEngine | NO | OK (just info) |
| `CONVERT_TO_SPREAD` | ExitEngine | NO | No hedge added |

**Current Code:**
```python
if exit_result and exit_result["action"] == "FULL_EXIT":
    # Only handles FULL_EXIT
```

**Should Handle:**
- `PARTIAL_EXIT` - Log warning (Phase-7 will implement actual partial)
- `TRAIL_TIGHTER` - Log warning for trailing
- `CONSIDER_EXIT` - Log as potential exit signal
- `HOLD_STRONG` - Already OK (just logging)
- `CONVERT_TO_SPREAD` - Log warning (Phase-7 will implement)

---

## P1 - Medium Priority (Fix This Week)

> These improve code quality and consistency.

### Issue 3: LEG2_ORDER_TYPE Not Used

| Field | Value |
|-------|-------|
| **File** | `decision_engine/execution_manager.py` |
| **Line** | ~250, ~350 |
| **Config Defined** | `config/risk_config.py:90` |
| **Problem** | Config exists but "MARKET" hardcoded |
| **Impact** | Low - default is correct, but inconsistent |

**Current Code:**
```python
# execution_manager.py
order_type="MARKET"  # Hardcoded
```

**Should Be:**
```python
from config.risk_config import LEG2_ORDER_TYPE
order_type=LEG2_ORDER_TYPE  # From config
```

---

### Issue 4: SLIPPAGE_WARNING_PTS Imported but Unused

| Field | Value |
|-------|-------|
| **File** | `decision_engine/execution_manager.py` |
| **Line** | 37 |
| **Problem** | Imported but never used in check_slippage() |
| **Impact** | Dead import, should be removed or used |

**Current Code:**
```python
from config.risk_config import (
    ...
    SLIPPAGE_WARNING_PTS,  # IMPORTED
    ...
)

def check_slippage(...):
    # SLIPPAGE_WARNING_PTS never used here
```

**Action:** Either use it or remove from import.

---

### Issue 5: TOKEN_MAX_AGE_HOURS Hardcoded

| Field | Value |
|-------|-------|
| **File** | `broker/angelone.py` |
| **Line** | 108 |
| **Config Defined** | `config/settings.py:42` |
| **Problem** | Config exists but 12 hardcoded as default |
| **Impact** | Low - token refresh timing |

**Current Code:**
```python
def is_token_file_stale(max_age_hours=12):  # Hardcoded default
```

**Should Be:**
```python
from config.settings import TOKEN_MAX_AGE_HOURS
def is_token_file_stale(max_age_hours=TOKEN_MAX_AGE_HOURS):
```

---

## P2 - Low Priority (Keep As-Is)

> These are utility functions for future use or debugging.

### StateStore Helper Functions

| Function | File | Line | Purpose | Action |
|----------|------|------|---------|--------|
| `get_prev_iv()` | state_store.py | 60 | Get previous IV | Keep - debugging |
| `get_last_score()` | state_store.py | 64 | Get last score | Keep - analysis |
| `get_prev_order_flow()` | state_store.py | 76 | Get previous OF | Keep - future use |
| `market_mode_changed()` | state_store.py | 84 | Transition detection | Keep - alerts |
| `gex_mode_changed()` | state_store.py | 90 | GEX transition | Keep - alerts |
| `of_bias_flipped()` | state_store.py | 96 | OF flip detection | Keep - signals |

### ErrorHandler Utilities

| Function | File | Line | Purpose | Action |
|----------|------|------|---------|--------|
| `get_error_summary()` | error_handler.py | 208 | Daily error stats | Keep - reporting |
| `reset_daily()` | error_handler.py | 225 | Manual reset | Keep - testing |

### TradeLogger Utilities

| Function | File | Line | Purpose | Action |
|----------|------|------|---------|--------|
| `get_today_trades()` | trade_logger.py | 267 | Get trade list | Keep - analysis |

### RiskManager Utilities

| Function | File | Line | Purpose | Action |
|----------|------|------|---------|--------|
| `get_daily_pnl()` | risk_manager.py | 303 | Quick PnL check | Keep - utility |
| `reset()` | risk_manager.py | 323 | Manual reset | Keep - testing |

### Greeks Values

| Value | File | Line | Purpose | Action |
|-------|------|------|---------|--------|
| `theta` | greeks/calculator.py | 197 | Time decay | Keep - future strategy |
| `vega` | greeks/calculator.py | 198 | IV sensitivity | Keep - future strategy |

---

## Phase-7 - Deferred Items

> These will be activated with broker integration.

### Functions Waiting for Broker

| Function | File | Reason |
|----------|------|--------|
| `record_trade_result()` | risk_manager.py | Needs real PnL from broker |
| `_retry_order()` | execution_manager.py | Needs real order failures |
| `execute_exit()` | execution_manager.py | Exit execution wiring |
| `get_status()` | execution_manager.py | Execution status display |

### Config Waiting for Broker

| Config | File | Reason |
|--------|------|--------|
| `PAPER_TRADING_CAPITAL` | risk_config.py | No capital tracking in simulation |
| `MAX_CAPITAL_PER_TRADE` | risk_config.py | Capital-based lot sizing |
| `ORDER_TIMEOUT_SECONDS` | risk_config.py | Real order timeout |
| `RETRY_DELAY_SECONDS` | risk_config.py | Retry activation |

---

## Fix Impact Analysis

### P0 Fixes Impact

| Fix | Files Affected | Changes |
|-----|----------------|---------|
| CREDIT_EXIT_TIME | 1 file | Add import, change 1 line |
| Exit Actions | 1 file | Add ~20 lines handling |

### P1 Fixes Impact

| Fix | Files Affected | Changes |
|-----|----------------|---------|
| LEG2_ORDER_TYPE | 1 file | Add import, change 2 lines |
| SLIPPAGE_WARNING_PTS | 1 file | Use in logic or remove import |
| TOKEN_MAX_AGE_HOURS | 1 file | Add import, change 1 line |

---

## Changelog

| Date | Action | Items Fixed |
|------|--------|-------------|
| Phase-6A | Report Created | Initial scan complete |
| Phase-6A | P0-1 Fixed | CREDIT_EXIT_TIME now uses config value |
| Phase-6A | P0-2 Fixed | Exit Actions (PARTIAL_EXIT, TRAIL_TIGHTER, etc.) now handled |
| Phase-6A | P1-1 Fixed | LEG2_ORDER_TYPE now uses config value |
| Phase-6A | P1-2 Fixed | SLIPPAGE_WARNING_PTS now used in check_slippage() |
| Phase-6A | P1-3 Fixed | TOKEN_MAX_AGE_HOURS now uses config value |

---

## Notes

1. **Phase-7 items are intentionally unused** - They are ready and waiting for broker integration.

2. **P2 utility functions should be kept** - They are useful for debugging, testing, and future enhancements.

3. **Greeks theta/vega** - Can be used in future for:
   - Theta: Better credit spread strike selection
   - Vega: IV crush detection, volatility strategies
