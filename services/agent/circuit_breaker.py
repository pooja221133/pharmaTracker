class CircuitBreaker:
    """Halts agent execution after MAX_FAILURES consecutive identical invalid tool calls."""

    MAX_FAILURES = 2

    def __init__(self) -> None:
        self._consecutive: int = 0
        self._last_sig: str | None = None
        self._tripped: bool = False

    # ── public API ────────────────────────────────────────────────────────────

    def record_failure(self, tool_name: str, args_repr: str) -> bool:
        """Record one invalid call. Returns True if the breaker just tripped."""
        if self._tripped:
            return True

        sig = f"{tool_name}:{args_repr}"

        if sig == self._last_sig:
            self._consecutive += 1
        else:
            # Different signature resets streak to 1 (not 0); this call counts as the first failure.
            self._consecutive = 1
            self._last_sig = sig

        if self._consecutive >= self.MAX_FAILURES:
            self._tripped = True

        return self._tripped

    def record_success(self) -> None:
        """Reset consecutive counter on a valid call."""
        self._consecutive = 0
        self._last_sig = None
        self._tripped = False

    def reset(self) -> None:
        """Manual reset (e.g. user presses Reset button)."""
        self._consecutive = 0
        self._last_sig = None
        self._tripped = False

    # ── properties ────────────────────────────────────────────────────────────

    @property
    def is_tripped(self) -> bool:
        return self._tripped

    @property
    def consecutive_failures(self) -> int:
        return self._consecutive
