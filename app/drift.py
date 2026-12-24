"""Drift detection with the Population Stability Index (PSI) over the mix of request intents."""
import collections
import math

# The traffic mix the system was designed and tested for.
REFERENCE = {"discover": 0.2, "plan": 0.3, "act": 0.3, "policy": 0.2}
THRESHOLD = 0.2  # common rule of thumb: above 0.2 is a significant shift
WINDOW = 100
MINIMUM = 40


def psi(reference: dict, current: dict, floor: float = 0.001) -> float:
    """Sum over categories of (current - reference) * ln(current / reference), on proportions."""
    total_r, total_c = sum(reference.values()), sum(current.values())
    value = 0.0
    for key in set(reference) | set(current):
        r = max(reference.get(key, 0) / total_r, floor)
        c = max(current.get(key, 0) / total_c, floor)
        value += (c - r) * math.log(c / r)
    return value


class Monitor:
    """Keeps the last WINDOW intents and returns the PSI once there is enough data."""

    def __init__(self, reference: dict = REFERENCE):
        self.reference, self.recent = reference, collections.deque(maxlen=WINDOW)

    def add(self, intent: str) -> float | None:
        if intent not in self.reference:
            return None
        self.recent.append(intent)
        if len(self.recent) < MINIMUM:
            return None
        return psi(self.reference, collections.Counter(self.recent))
