"""
Schedule bounded simulation steps independently of display refreshes.
"""

import math


REFERENCE_FRAME_RATE = 50.0


class FixedStepClock:
    """
    Accumulate elapsed time into simulation steps with a bounded catch-up period.
    """

    def __init__(self, step_seconds: float = 1 / 60, max_elapsed_seconds: float = 0.25):
        if not math.isfinite(step_seconds) or step_seconds <= 0:
            raise ValueError("Simulation step must be finite and greater than zero.")
        if not math.isfinite(max_elapsed_seconds) or max_elapsed_seconds < step_seconds:
            raise ValueError("Catch-up period must be finite and at least one simulation step.")
        self.step_seconds = step_seconds
        self.max_elapsed_seconds = max_elapsed_seconds
        self.accumulated_seconds = 0.0

    def advance(self, elapsed_seconds: float) -> int:
        """
        Return due step count, discarding excess elapsed time after a long stall.
        """
        if not math.isfinite(elapsed_seconds) or elapsed_seconds < 0:
            raise ValueError("Elapsed time must be finite and non-negative.")
        self.accumulated_seconds += min(elapsed_seconds, self.max_elapsed_seconds)
        step_count = int((self.accumulated_seconds + self.step_seconds * 1e-9) / self.step_seconds)
        self.accumulated_seconds = max(0.0, self.accumulated_seconds - step_count * self.step_seconds)
        return step_count
