# main_decision.py
# Phase-6A: Production Safety Integration

import time
from decision_engine.fetcher import fetch_futures, fetch_greeks, fetch_meta, fetch_options, fetch_spot
from decision_engine.candle_1m import OneMinuteCandle
from decision_engine.base_score import calculate_base_score
from decision_engine.state_store import StateStore
from decision_engine.market_mode import MarketModeDetector
from decision_engine.order_flow import OrderFlowAnalyzer
from decision_engine.gex_atm import GEXAnalyzer
from decision_engine.gex_walls import GEXWallDetector
from decision_engine.strategy_engine.strategy_selector import StrategySelector
from decision_engine.strategy_engine.strike_selector import StrikeSelector
from decision_engine.strategy_engine.position_tracker import PositionTracker
from decision_engine.strategy_engine.exit_engine import ExitEngine
from decision_engine.strategy_engine.entry_trigger import should_open_position

# Phase-6A: Production Safety
from decision_engine.risk_manager import RiskManager
from decision_engine.trade_logger import TradeLogger
from decision_engine.error_handler import ErrorHandler
from decision_engine.execution_manager import ExecutionManager
from decision_engine.minute_logger import MinuteLogger
from config.risk_config import DAILY_MAX_TRADES
from config.settings import SAVE_MINUTE_DATA

# =============================================================================
# CORE COMPONENTS
# =============================================================================
candle = OneMinuteCandle()
state = StateStore()
mode_detector = MarketModeDetector(history_length=5)
of_analyzer = OrderFlowAnalyzer()
gex_analyzer = GEXAnalyzer(strike_range=10, neutral_threshold_pct=5)
wall_detector = GEXWallDetector(strike_range=10, wall_threshold=0.5)
strategy_selector = StrategySelector(stability_minutes=2, wall_distance_threshold=20)
strike_selector = StrikeSelector(strike_interval=50, wall_buffer=20)
position_tracker = PositionTracker()
exit_engine = ExitEngine(wall_distance_threshold=20)

# =============================================================================
# PHASE-6A COMPONENTS
# =============================================================================
risk_manager = RiskManager()
trade_logger = TradeLogger()  # Auto uses data/trades
error_handler = ErrorHandler(trade_logger=trade_logger, max_retries=3)
execution_manager = ExecutionManager(trade_logger=trade_logger)

# =============================================================================
# MINUTE DATA LOGGER (for Backtesting)
# =============================================================================
minute_logger = MinuteLogger() if SAVE_MINUTE_DATA else None

# =============================================================================
# STATE VARIABLES
# =============================================================================
# OrderFlow result (updated per tick)
latest_of_result = None

# Options cache (avoid multiple fetches per minute)
last_options_minute = None
cached_options = None

# Current minute for error handling
current_minute_global = None

# =============================================================================
# STARTUP MESSAGE
# =============================================================================
print("=" * 60)
print("DECISION ENGINE STARTED (Phase-6A: Production Safety)")
print("=" * 60)
print("Features: RiskManager | TradeLogger | ErrorHandler | ExecutionManager")
print("Mode: SIMULATION (Paper Trading)")
print("Waiting for 1-minute candles...")
print()

# =============================================================================
# MAIN LOOP
# =============================================================================
while True:
    try:
        # ─────────────────────────────────────────
        # CHECK FOR SHUTDOWN
        # ─────────────────────────────────────────
        if error_handler.should_shutdown():
            print(f"\n[SHUTDOWN] {error_handler.get_shutdown_reason()}")
            trade_logger.log_daily_summary(risk_manager.get_status())
            break

        # ─────────────────────────────────────────
        # FETCH DATA
        # ─────────────────────────────────────────
        fut = fetch_futures()
        greeks = fetch_greeks()
        meta = fetch_meta()
        spot = fetch_spot()  # SPOT for minute logger

        ltp = fut.get("ltp")  # FUTURES ltp (for Order Flow only)
        if not ltp:
            continue  # Skip if no FUTURES data (market closed)
        spot_ltp = spot.get("ltp") if spot and spot.get("ltp") else ltp  # SPOT ltp (for everything else)
        oi = fut.get("oi", 0)  # OI always from FUTURES
        ts = fut.get("last_update", "")
        ltq = fut.get("ltq", 0)
        best_bids = fut.get("best_bids", [])
        best_asks = fut.get("best_asks", [])

        # ─────────────────────────────────────────
        # UPDATE ORDERFLOW ON EVERY TICK
        # ─────────────────────────────────────────
        of_result = of_analyzer.update(ltp, ltq, best_bids, best_asks, ts)
        if of_result:
            latest_of_result = of_result

        # ─────────────────────────────────────────
        # UPDATE CANDLE (SPOT price + FUTURES OI)
        # ─────────────────────────────────────────
        completed = candle.update(spot_ltp, oi, ts)

        # Process only VALID completed candles
        if completed:
            current_minute_global = completed["minute"]
            atm = meta.get("atm_strike")
            if not atm:
                continue  # Skip if no ATM data (market closed or meta not ready)
            strikes = meta.get("strikes", [])
            atm_data = greeks.get(atm, {})
            ce = atm_data.get("CE", {})

            atm_iv = ce.get("iv", 0)
            atm_delta = ce.get("delta", 0)

            # Only process if we have previous IV (skip first candle)
            if state.prev_atm_iv is not None:

                # ─────────────────────────────────────────
                # 1. Calculate BaseScore
                # ─────────────────────────────────────────
                score = calculate_base_score(
                    completed,
                    atm_iv,
                    state.prev_atm_iv,
                    atm_delta
                )
                state.update_score(score)

                # ─────────────────────────────────────────
                # 2. Update IV state
                # ─────────────────────────────────────────
                state.update_iv(atm_iv)

                # ─────────────────────────────────────────
                # 3. Update MarketMode
                # ─────────────────────────────────────────
                mode_detector.add_data(completed, score, atm_iv)
                market_mode, direction = mode_detector.detect_mode(atm_strike=atm)

                # ─────────────────────────────────────────
                # 4. Get OrderFlow (align with candle minute)
                # ─────────────────────────────────────────
                of_bias = "NEUTRAL"
                of_state = "NONE"
                if latest_of_result:
                    if latest_of_result.get("minute") == completed["minute"]:
                        of_bias = latest_of_result.get("of_bias", "NEUTRAL")
                        of_state = latest_of_result.get("of_state", "NONE")

                # ─────────────────────────────────────────
                # 5. Calculate GEX (cached options)
                # ─────────────────────────────────────────
                if last_options_minute != completed["minute"]:
                    cached_options = fetch_options()
                    last_options_minute = completed["minute"]

                options = cached_options if cached_options else {}

                # Use SPOT for GEX calculation (GEX is SPOT-based, not FUTURES)
                # Fallback to FUTURES ltp if SPOT not available
                spot_price_for_gex = spot.get("ltp") if spot else ltp

                gex_result = gex_analyzer.calculate_gex(atm, spot_price_for_gex, strikes, greeks, options)
                gex_mode = gex_result.get("gex_mode", "NEUTRAL")

                # ─────────────────────────────────────────
                # 6. Detect GEX Walls
                # ─────────────────────────────────────────
                # Use SPOT for wall detection (walls are relative to SPOT, not FUTURES)
                walls = wall_detector.detect_walls(atm, spot_price_for_gex, strikes, greeks, options, gex_mode)
                nearest_sup = walls.get("nearest_support")
                nearest_res = walls.get("nearest_resistance")
                wall_strength = walls.get("wall_strength", "NORMAL")

                sup_str = str(nearest_sup) if nearest_sup else "---"
                res_str = str(nearest_res) if nearest_res else "---"

                # ─────────────────────────────────────────
                # 7. Strategy Decision
                # ─────────────────────────────────────────
                strategy_result = strategy_selector.decide(
                    base_score=score,
                    market_mode=market_mode,
                    direction=direction,
                    of_bias=of_bias,
                    of_state=of_state,
                    gex_mode=gex_mode,
                    nearest_support=nearest_sup,
                    nearest_resistance=nearest_res,
                    wall_strength=wall_strength,
                    ltp=spot_ltp,
                    prev_market_mode=state.get_prev_market_mode(),
                    prev_gex_mode=state.get_prev_gex_mode()
                )

                regime = strategy_result["regime"]
                strategy = strategy_result["strategy"]
                confidence = strategy_result["confidence"]

                # Get strategy type for risk manager
                strategy_type = RiskManager.get_strategy_type(strategy)

                # ─────────────────────────────────────────
                # 8. Strike Selection
                # ─────────────────────────────────────────
                selected_strikes = None
                if strategy in ["DEBIT_SPREAD_CALL", "DEBIT_SPREAD_PUT",
                                "CREDIT_SPREAD_PUT", "CREDIT_SPREAD_CALL"]:
                    selected_strikes = strike_selector.select_strikes(
                        strategy=strategy,
                        confidence=confidence,
                        regime=regime,
                        ltp=spot_ltp,
                        nearest_support=nearest_sup,
                        nearest_resistance=nearest_res,
                        wall_strength=wall_strength
                    )

                # ─────────────────────────────────────────
                # 9. PHASE-6A: Entry Flow
                #    StrategySelector -> StrikeSelector -> EntryTrigger
                #    -> RiskManager -> ExecutionManager -> PositionTracker
                # ─────────────────────────────────────────
                entry_allowed = False
                entry_reason = ""
                position_closed = False
                execution_result = None

                if not position_tracker.has_position():
                    # STEP 9A: EntryTrigger (market permission)
                    trigger_allowed, trigger_reason = should_open_position(
                        strategy=strategy,
                        regime=regime,
                        confidence=confidence,
                        base_score=score,
                        of_bias=of_bias,
                        of_state=of_state,
                        gex_mode=gex_mode,
                        direction=direction,
                        nearest_support=nearest_sup,
                        nearest_resistance=nearest_res,
                        wall_strength=wall_strength,
                        ltp=spot_ltp,
                        position_tracker=position_tracker
                    )

                    if not trigger_allowed:
                        entry_allowed = False
                        entry_reason = trigger_reason
                        # Log skip only for tradable strategies
                        if strategy_type not in ["NO_TRADE", "IRON_CONDOR"]:
                            trade_logger.log_skip(
                                minute=completed["minute"],
                                strategy=strategy,
                                skip_reason=trigger_reason,
                                ltp=spot_ltp
                            )
                    else:
                        # STEP 9B: RiskManager (capital permission)
                        risk_allowed, risk_reason = risk_manager.can_take_trade(
                            strategy=strategy,
                            strategy_type=strategy_type,
                            current_minute=completed["minute"]
                        )

                        if not risk_allowed:
                            entry_allowed = False
                            entry_reason = risk_reason
                            trade_logger.log_skip(
                                minute=completed["minute"],
                                strategy=strategy,
                                skip_reason=risk_reason,
                                ltp=spot_ltp
                            )
                        else:
                            # STEP 9C: Entry approved - Execute via ExecutionManager

                            # Get risk budget from RiskManager
                            risk_status = risk_manager.get_status()
                            risk_remaining = risk_status["remaining_loss_budget"]

                            # Get LIVE premium from greeks
                            if selected_strikes:
                                buy_strike = selected_strikes["buy"]
                                option_type = "CE" if "CALL" in strategy else "PE"
                                live_premium = greeks.get(buy_strike, {}).get(option_type, {}).get("ltp", 100)
                            else:
                                live_premium = 100  # Fallback

                            # Calculate lots using ExecutionManager
                            lot_info = execution_manager.calculate_lots(
                                strategy_type=strategy_type,
                                premium=live_premium,
                                risk_remaining=risk_remaining
                            )

                            # Select order type
                            order_type = execution_manager.select_order_type(
                                strategy_type=strategy_type,
                                market_mode=market_mode,
                                of_state=of_state,
                                gex_mode=gex_mode
                            )

                            # Execute spread (SIMULATION)
                            exec_result = execution_manager.execute_spread(
                                strategy=strategy,
                                strikes=selected_strikes,
                                direction=direction,
                                lots=lot_info["lots"],
                                order_type=order_type,
                                current_minute=completed["minute"],
                                greeks=greeks
                            )

                            if exec_result["success"]:
                                entry_allowed = True
                                entry_reason = "ENTRY_EXECUTED"

                                # Calculate risk with actual lots
                                risk_info = risk_manager.calculate_max_risk(
                                    strategy_type=strategy_type,
                                    premium_paid=live_premium if strategy_type == "DEBIT" else None,
                                    premium_received=live_premium if strategy_type == "CREDIT" else None,
                                    lots=lot_info["lots"]
                                )

                                # Increment trade count on ENTRY
                                risk_manager.increment_trade_count()

                                # Open position (PositionTracker = single source of truth)
                                position_tracker.open_position(
                                    regime=regime,
                                    gex_mode=gex_mode,
                                    strategy=strategy,
                                    direction=direction,
                                    minute=completed["minute"]
                                )

                                # Log entry with execution details
                                trade_logger.log_entry(
                                    minute=completed["minute"],
                                    strategy=strategy,
                                    strategy_type=strategy_type,
                                    direction=direction,
                                    regime=regime,
                                    gex_mode=gex_mode,
                                    confidence=confidence,
                                    ltp=spot_ltp,
                                    strikes=selected_strikes,
                                    of_bias=of_bias,
                                    of_state=of_state,
                                    risk_info=risk_info
                                )

                                # Store execution result for display
                                execution_result = exec_result
                            else:
                                # Execution failed
                                entry_allowed = False
                                entry_reason = f"EXEC_FAILED: {exec_result.get('error', 'Unknown')}"
                                execution_result = None
                                trade_logger.log_skip(
                                    minute=completed["minute"],
                                    strategy=strategy,
                                    skip_reason=entry_reason,
                                    ltp=spot_ltp
                                )

                # ─────────────────────────────────────────
                # 10. Exit Engine (if position open)
                # ─────────────────────────────────────────
                exit_result = None
                if position_tracker.has_position():
                    entry_context = position_tracker.get_entry_context()
                    exit_result = exit_engine.evaluate(
                        entry_context=entry_context,
                        current_regime=regime,
                        market_mode=market_mode,
                        direction=direction,
                        base_score=score,
                        of_bias=of_bias,
                        of_state=of_state,
                        gex_mode=gex_mode,
                        nearest_support=nearest_sup,
                        nearest_resistance=nearest_res,
                        wall_strength=wall_strength,
                        ltp=spot_ltp,
                        spot_ltp=spot_ltp,
                        current_minute=completed["minute"]
                    )

                    # Handle exit actions
                    if exit_result:
                        exit_action = exit_result["action"]

                        if exit_action == "FULL_EXIT":
                            # Full exit - close position
                            trade_logger.log_exit(
                                minute=completed["minute"],
                                strategy=entry_context["strategy"],
                                exit_action=exit_action,
                                exit_reason=exit_result["reason"],
                                entry_minute=entry_context["entry_minute"],
                                ltp=spot_ltp,
                                pnl=None  # Phase-7 will provide actual PnL
                            )
                            position_tracker.close_position()
                            position_closed = True

                        elif exit_action == "PARTIAL_EXIT":
                            # Phase-6A: Log only, actual partial exit in Phase-7
                            print(f"  [SIGNAL] PARTIAL_EXIT recommended: {exit_result['reason']}")
                            # Phase-7: Close 50% of position

                        elif exit_action == "TRAIL_TIGHTER":
                            # Phase-6A: Log only, trailing stop in Phase-7
                            print(f"  [SIGNAL] TRAIL_TIGHTER: {exit_result['reason']}")
                            # Phase-7: Tighten stop loss

                        elif exit_action == "CONSIDER_EXIT":
                            # Weak signal - log as warning
                            print(f"  [SIGNAL] CONSIDER_EXIT: {exit_result['reason']}")

                        elif exit_action == "CONVERT_TO_SPREAD":
                            # Phase-6A: Log only, hedge leg in Phase-7
                            print(f"  [SIGNAL] CONVERT_TO_SPREAD: {exit_result['reason']}")
                            # Phase-7: Add hedge leg

                        # HOLD and HOLD_STRONG - no action needed (just logged in output)

                # ─────────────────────────────────────────
                # 11. Print output
                # ─────────────────────────────────────────
                print(f"[{completed['minute']}]")
                print(f"  BaseScore  : {score:+d}")
                print(f"  MarketMode : {market_mode} ({direction})")
                print(f"  OrderFlow  : {of_bias} ({of_state})")
                print(f"  GEX_MODE   : {gex_mode}")
                print(f"  GEX_WALLS  : SUP {sup_str} | RES {res_str} ({wall_strength})")
                print(f"  ────────────────────────────────")
                print(f"  REGIME     : {regime}")
                print(f"  STRATEGY   : {strategy} ({confidence})")
                if selected_strikes:
                    print(f"  STRIKES    : BUY {selected_strikes['buy']} | SELL {selected_strikes['sell']}")

                # Phase-6A: Risk status
                risk_status = risk_manager.get_status()
                print(f"  ────────────────────────────────")
                print(f"  RISK       : PnL Rs {risk_status['daily_pnl']:.0f} | Trades: {risk_status['trade_count']}/{DAILY_MAX_TRADES}")

                if entry_allowed and execution_result:
                    print(f"  ENTRY      : EXECUTED ({strategy})")
                    print(f"  EXECUTION  : {execution_result['lots']} lots @ {execution_result['net_premium']:.1f} premium")
                    print(f"  SLIPPAGE   : {execution_result['total_slippage_pts']:.1f} pts (Rs {execution_result['slippage_cost_rs']:.0f})")
                elif position_closed:
                    print(f"  ENTRY      : --- (Position closed)")
                elif position_tracker.has_position():
                    print(f"  ENTRY      : --- (Position already open)")
                elif entry_reason:
                    print(f"  ENTRY      : SKIPPED ({entry_reason})")

                if exit_result:
                    print(f"  EXIT       : {exit_result['action']} ({exit_result['reason']})")

                print(f"  ────────────────────────────────")
                print(f"  LTP: {completed['close']}  |  OI: {completed['oi_close']}  |  IV: {atm_iv:.1f}  |  Delta: {atm_delta:.2f}")
                print()

                # ─────────────────────────────────────────
                # MINUTE DATA LOGGING (for Backtesting)
                # ─────────────────────────────────────────
                if minute_logger:
                    # Prepare decision data
                    decision_data = {
                        "base_score": score,
                        "price_oi_score": 0,  # Component scores not available
                        "iv_score": 0,
                        "delta_score": 0,
                        "regime": regime,
                        "market_mode": market_mode,
                        "direction": direction,
                        "of_bias": of_bias,
                        "of_state": of_state,
                        "gex_mode": gex_mode,
                        "nearest_support": nearest_sup,
                        "nearest_resistance": nearest_res,
                        "wall_strength": wall_strength,
                        "strategy": strategy,
                        "confidence": confidence,
                        "ltp": spot_ltp,
                        "atm_iv": atm_iv,
                        "atm_delta": atm_delta
                    }

                    # Prepare signal data (exit signals or entry signals)
                    signal_data = None
                    if exit_result and exit_result.get("action") not in ["HOLD", "HOLD_STRONG"]:
                        signal_data = {
                            "type": "EXIT",
                            "name": exit_result.get("action", ""),
                            "reason": exit_result.get("reason", ""),
                            "position_active": position_tracker.has_position(),
                            "action_taken": "EXECUTED" if position_closed else "LOGGED"
                        }
                    elif not position_tracker.has_position() and strategy not in ["NO_TRADE", "IRON_CONDOR"]:
                        # Log entry signal even if skipped
                        signal_data = {
                            "type": "ENTRY",
                            "name": strategy,
                            "reason": entry_reason if not entry_allowed else "SIGNAL_GENERATED",
                            "position_active": False,
                            "action_taken": "EXECUTED" if entry_allowed else "SKIPPED"
                        }

                    # Prepare trade data
                    trade_data = None
                    if entry_allowed and execution_result:
                        trade_data = {
                            "action": "ENTRY",
                            "strategy": strategy,
                            "confidence": confidence,
                            "base_score": score,
                            "regime": regime
                        }
                    elif position_closed and exit_result:
                        trade_data = {
                            "action": "EXIT",
                            "strategy": entry_context.get("strategy", "") if entry_context else "",
                            "exit_time": completed["minute"]
                        }
                    elif not entry_allowed and entry_reason and strategy not in ["NO_TRADE", "IRON_CONDOR"]:
                        trade_data = {
                            "action": "SKIP",
                            "strategy": strategy,
                            "skip_reason": entry_reason,
                            "base_score": score,
                            "regime": regime
                        }

                    # Save all minute data
                    minute_logger.save_minute_data(
                        minute=completed["minute"],
                        spot_ltp=spot.get("ltp") if spot else None,
                        futures=fut,
                        greeks=greeks,
                        options=options,
                        decision=decision_data,
                        signal=signal_data,
                        trade=trade_data
                    )

                # ─────────────────────────────────────────
                # 12. Update state for next minute
                # ─────────────────────────────────────────
                state.update_market_mode(market_mode)
                state.update_gex_mode(gex_mode)
                state.update_order_flow(of_bias, of_state)

                # Reset retry counts on successful minute
                error_handler.reset_retry_counts()

            else:
                # First valid candle - just store IV, don't process
                state.update_iv(atm_iv)

        time.sleep(0.2)

    except KeyboardInterrupt:
        print("\n[SHUTDOWN] User interrupt")
        trade_logger.log_daily_summary(risk_manager.get_status())
        break

    except Exception as e:
        # Phase-6A: Error handling
        result = error_handler.handle_error(
            error=e,
            context="main_loop",
            current_minute=current_minute_global
        )

        print(f"  [{result['action']}] {result['message']}")

        if result["action"] == "SHUTDOWN":
            trade_logger.log_daily_summary(risk_manager.get_status())
            break
        elif result["should_retry"]:
            time.sleep(result.get("wait_seconds", 2))
        else:
            time.sleep(result.get("wait_seconds", 1))
