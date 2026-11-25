"""Thread-safe event capture and a shared estimated API spending ceiling."""

import json
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from time import monotonic


class Trace:
    def __init__(self):
        self.events = []
        self.started = monotonic()
        self.lock = Lock()

    def add(self, event, **data):
        with self.lock:
            self.events.append({
                "event": event, "at_ms": round((monotonic() - self.started) * 1000, 3), **data
            })

    def write(self, path: Path, *, secrets=()):
        redact = [json.dumps(key, ensure_ascii=False)[1:-1] for key in secrets if key]
        with path.open("w", encoding="utf-8") as stream:
            for event in self.events:
                line = json.dumps(event, ensure_ascii=False)
                for key in redact:
                    line = line.replace(key, "[redacted]")
                stream.write(line + "\n")


class BudgetExceeded(Exception):
    pass


class Budget:
    """Reservations count against the cap until usage arrives, including concurrent calls."""

    def __init__(self, ceiling=5.0):
        if not 0 < ceiling <= 5.0:
            raise ValueError("the configured ceiling must be between $0 and $5")
        self.ceiling = ceiling
        self.committed = 0.0
        self.lock = Lock()

    def reserve(self, estimate):
        with self.lock:
            if self.committed + estimate > self.ceiling:
                raise BudgetExceeded("estimated API budget exhausted")
            self.committed += estimate

    def settle(self, reserved, actual):
        with self.lock:
            self.committed += actual - reserved


def clock_stamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
