"""Process-wide Groq cooldowns shared across workers and pipeline stages."""
from datetime import timezone
from email.utils import parsedate_to_datetime
import math
import threading
import time


class PoolCoolingDown(Exception):
    status_code = 429

    def __init__(self, delay):
        self.retry_seconds = max(1, math.ceil(delay))
        super().__init__(f"All Groq keys cooling down. Retry in {self.retry_seconds}s.")


def delay_seconds(error):
    headers = getattr(getattr(error, "response", None), "headers", {}) or {}
    value = headers.get("retry-after", headers.get("Retry-After", "60"))
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        try:
            stamp = parsedate_to_datetime(str(value))
            if not stamp.tzinfo:
                stamp = stamp.replace(tzinfo=timezone.utc)
            seconds = stamp.timestamp() - time.time()
        except (TypeError, ValueError, OverflowError):
            return 60
    return max(1, seconds) if math.isfinite(seconds) else 60


_lock = threading.Lock()
_until = {}


class GroqPool:
    def __init__(self, keys, factory):
        self._keys = keys
        self._factory = factory
        self._clients = {}

    def dispatch(self, send, reserve=None):
        # Each key gets at most one attempt per logical request.
        tried = set()
        reserved = False
        while True:
            with _lock:
                now = time.monotonic()
                available = [k for k in self._keys if k not in tried and _until.get(k, 0) <= now]
                if not available:
                    wait = min(_until.get(k, 0) for k in self._keys) - now
                    raise PoolCoolingDown(wait)
                key = available[0]
                if key not in self._clients:
                    self._clients[key] = self._factory(key)
                client = self._clients[key]
            if reserve is not None and not reserved:
                reserve()
                # Another worker may have received a 429 during the TPM wait.
                reserved = True
                continue
            if tried:
                print(f"  [Groq] Retrying with key #{self._keys.index(key)+1}")
            try:
                return send(client)
            except Exception as error:
                if getattr(error, "status_code", None) != 429:
                    raise
                delay = delay_seconds(error)
                with _lock:
                    _until[key] = max(_until.get(key, 0), time.monotonic() + delay)
                reserved = False
                tried.add(key)
                print(f"  [Groq] Key #{self._keys.index(key)+1} cooling down for {delay:.1f}s")

    def invoke(self, *args, **kwargs):
        return self.dispatch(lambda client: client.invoke(*args, **kwargs))
