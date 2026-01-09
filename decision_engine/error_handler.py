# decision_engine/error_handler.py
# Phase-6A: Graceful Error Handling

"""
ERROR HANDLER - Graceful Degradation

Responsibilities:
    1. Catch and categorize errors
    2. Decide: Retry, Skip, or Shutdown
    3. Log errors for debugging
    4. Never crash the main loop

Error Categories:
    NETWORK  -> Retry 3 times (per context), then skip minute
    DATA     -> Skip minute (bad data)
    LOGIC    -> Log and continue
    CRITICAL -> Safe shutdown

RETRY SCOPE:
    Retries are context-based (e.g., "network_fetch_futures").
    Counter resets after skip or successful recovery.
    Each minute gets fresh retry budget.
"""


class ErrorHandler:
    """
    Error Handler for Graceful Degradation

    Catches errors, categorizes them, decides action.
    Never lets main loop crash.
    """

    def __init__(self, trade_logger=None, max_retries=3):
        """
        Initialize ErrorHandler

        Args:
            trade_logger: TradeLogger instance for error logging
            max_retries: Maximum retries for network errors (default 3)
        """
        self.trade_logger = trade_logger
        self.max_retries = max_retries
        self.retry_counts = {}      # {context_key: count} - resets after skip
        self.error_counts = {}      # {error_type: count} - daily totals
        self.is_shutdown = False
        self.shutdown_reason = None

    # ─────────────────────────────────────────
    # ERROR CATEGORIZATION
    # ─────────────────────────────────────────

    def categorize_error(self, error):
        """
        Categorize error by type

        Args:
            error: Exception object

        Returns:
            str: NETWORK, DATA, LOGIC, or CRITICAL
        """
        error_str = str(error).lower()
        error_type = type(error).__name__

        # Network errors
        network_keywords = [
            "connection", "timeout", "network", "socket",
            "refused", "unreachable", "reset", "broken pipe",
            "urlopen", "http", "request"
        ]
        if any(word in error_str for word in network_keywords):
            return "NETWORK"

        # Data errors
        data_keywords = [
            "key", "index", "none", "empty", "missing",
            "type", "value", "attribute", "parse", "decode"
        ]
        if any(word in error_str for word in data_keywords):
            return "DATA"

        # Check exception type for data errors
        if error_type in ["KeyError", "IndexError", "TypeError",
                          "ValueError", "AttributeError"]:
            return "DATA"

        # Critical errors
        if error_type in ["MemoryError", "SystemExit", "KeyboardInterrupt"]:
            return "CRITICAL"

        # Default: Logic error
        return "LOGIC"

    # ─────────────────────────────────────────
    # ERROR HANDLING
    # ─────────────────────────────────────────

    def handle_error(self, error, context="", current_minute=None):
        """
        Handle error and decide action

        Args:
            error: Exception object
            context: Where error occurred (used for retry tracking)
            current_minute: Current time

        Returns:
            dict with action, should_retry, message, wait_seconds
        """
        category = self.categorize_error(error)
        error_msg = str(error)

        # Track error counts (daily totals)
        self.error_counts[category] = self.error_counts.get(category, 0) + 1

        # Log error
        if self.trade_logger:
            self.trade_logger.log_error(
                minute=current_minute or "UNKNOWN",
                error_type=category,
                error_message=error_msg,
                context=context
            )

        # Handle by category
        if category == "NETWORK":
            return self._handle_network_error(error_msg, context)

        elif category == "DATA":
            return self._handle_data_error(error_msg, context)

        elif category == "CRITICAL":
            return self._handle_critical_error(error_msg, context)

        else:  # LOGIC
            return self._handle_logic_error(error_msg, context)

    def _handle_network_error(self, error_msg, context):
        """
        Handle network errors with retry

        Retries are context-based:
            - "network_fetch_futures" gets 3 retries
            - "network_fetch_greeks" gets 3 retries (separate)
            - Counter resets after skip
        """
        key = f"network_{context}"
        self.retry_counts[key] = self.retry_counts.get(key, 0) + 1

        if self.retry_counts[key] <= self.max_retries:
            return {
                "action": "RETRY",
                "should_retry": True,
                "message": f"Network error (attempt {self.retry_counts[key]}/{self.max_retries}): {error_msg[:50]}",
                "wait_seconds": 2
            }
        else:
            self.retry_counts[key] = 0  # Reset for next time
            return {
                "action": "SKIP_MINUTE",
                "should_retry": False,
                "message": f"Network error - skipping after {self.max_retries} retries",
                "wait_seconds": 1
            }

    def _handle_data_error(self, error_msg, context):
        """Handle data errors - skip minute"""
        return {
            "action": "SKIP_MINUTE",
            "should_retry": False,
            "message": f"Data error in {context}: {error_msg[:50]}",
            "wait_seconds": 1
        }

    def _handle_logic_error(self, error_msg, context):
        """Handle logic errors - log and continue"""
        return {
            "action": "CONTINUE",
            "should_retry": False,
            "message": f"Logic error in {context}: {error_msg[:50]}",
            "wait_seconds": 0
        }

    def _handle_critical_error(self, error_msg, context):
        """Handle critical errors - safe shutdown"""
        self.is_shutdown = True
        self.shutdown_reason = f"Critical error in {context}: {error_msg}"
        return {
            "action": "SHUTDOWN",
            "should_retry": False,
            "message": f"CRITICAL: {error_msg[:100]}",
            "wait_seconds": 0
        }

    # ─────────────────────────────────────────
    # STATUS
    # ─────────────────────────────────────────

    def should_shutdown(self):
        """Check if shutdown is required"""
        return self.is_shutdown

    def get_shutdown_reason(self):
        """Get reason for shutdown"""
        return self.shutdown_reason

    def get_error_summary(self):
        """Get summary of errors today"""
        return {
            "error_counts": self.error_counts.copy(),
            "total_errors": sum(self.error_counts.values()),
            "is_shutdown": self.is_shutdown,
            "shutdown_reason": self.shutdown_reason
        }

    # ─────────────────────────────────────────
    # RESET
    # ─────────────────────────────────────────

    def reset_retry_counts(self):
        """Reset retry counters (call after successful minute)"""
        self.retry_counts = {}

    def reset_daily(self):
        """Reset all counters for new day"""
        self.error_counts = {}
        self.retry_counts = {}
        self.is_shutdown = False
        self.shutdown_reason = None
