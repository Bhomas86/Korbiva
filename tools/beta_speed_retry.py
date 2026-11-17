"""Retry explicit DAV 423 responses in the isolated lab, never whole cycles."""
import time

from tools.beta_speed_diagnostics import resource


class RetryInterrupted(InterruptedError):
    """Stop/deadline reached before another request; pending work is preserved."""


class LockRetry:
    # At most four identical HTTP attempts, 3.5 seconds scheduled backoff.
    DELAYS = (0.5, 1.0, 2.0)

    def __init__(self, request, stop, deadline, emit, clock=time.monotonic):
        self.request = request
        self.stop = stop
        self.deadline = deadline
        self.emit = emit
        self.clock = clock

    def __call__(self, method, parts, *args, **kwargs):
        safe = method in ('GET', 'PROPFIND', 'PUT', 'DELETE')
        role = resource(parts)
        for attempt in range(1, 5):
            if self.stop.is_set() or self.clock() >= self.deadline:
                raise RetryInterrupted()
            if attempt > 1:
                self.emit(dict(kind='lock_retry_started', method=method, resource=role, attempts=attempt))
            # Reuse the original bytes, path and conditional headers exactly.
            # Network exceptions and non-423 statuses retain the old behavior.
            result = self.request(method, parts, *args, **kwargs)
            if result[0] != 423 or not safe:
                if attempt > 1:
                    self.emit(dict(kind='lock_retry_finished', method=method, resource=role,
                                   attempts=attempt, http_status=result[0], lock_cleared=result[0] != 423))
                return result
            if attempt == 4:
                self.emit(dict(kind='lock_retry_exhausted', method=method, resource=role,
                               attempts=attempt, http_status=423))
                return result
            delay = self.DELAYS[attempt - 1]
            self.emit(dict(kind='lock_retry_wait', method=method, resource=role,
                           attempts=attempt, next_attempt=attempt + 1,
                           http_status=423, scheduled_wait_ms=round(delay * 1000)))
            before = self.clock()
            interrupted = self.stop.wait(min(delay, max(0, self.deadline - before)))
            self.emit(dict(kind='lock_retry_wait_finished', method=method, resource=role,
                           actual_wait_ms=round((self.clock() - before) * 1000)))
            if interrupted or self.stop.is_set() or self.clock() >= self.deadline:
                raise RetryInterrupted()
