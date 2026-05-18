import time
import asyncio
from enum import Enum
from functools import wraps
from typing import Callable, Any, Optional, Tuple
import logging

logger = logging.getLogger(__name__)


class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreakerError(Exception):
    pass


class CircuitBreakerOpenError(CircuitBreakerError):
    def __init__(self, service_name: str, retry_after: float):
        self.service_name = service_name
        self.retry_after = retry_after
        super().__init__(
            f"Circuit breaker for {service_name} is open. "
            f"Retry after {retry_after:.1f} seconds."
        )


class CircuitBreaker:
    def __init__(
        self,
        service_name: str,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        expected_exceptions: Tuple[Exception, ...] = (Exception,),
        half_open_successes_needed: int = 2
    ):
        self.service_name = service_name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exceptions = expected_exceptions
        self.half_open_successes_needed = half_open_successes_needed

        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count_in_half_open = 0
        self.last_failure_time: Optional[float] = None

    def _can_attempt_call(self) -> bool:
        if self.state == CircuitState.CLOSED:
            return True
        elif self.state == CircuitState.OPEN:
            if (time.time() - self.last_failure_time) >= self.recovery_timeout:
                self.state = CircuitState.HALF_OPEN
                self.success_count_in_half_open = 0
                logger.info(
                    f"Circuit breaker for {self.service_name} transitioning "
                    f"from OPEN to HALF_OPEN"
                )
                return True
            return False
        elif self.state == CircuitState.HALF_OPEN:
            return True
        return False

    def _record_success(self):
        if self.state == CircuitState.HALF_OPEN:
            self.success_count_in_half_open += 1
            if self.success_count_in_half_open >= self.half_open_successes_needed:
                self.state = CircuitState.CLOSED
                self.failure_count = 0
                self.success_count_in_half_open = 0
                logger.info(
                    f"Circuit breaker for {self.service_name} "
                    f"transitioning from HALF_OPEN to CLOSED"
                )
        elif self.state == CircuitState.CLOSED:
            self.failure_count = 0

    def _record_failure(self):
        self.failure_count += 1
        self.last_failure_time = time.time()

        if self.state == CircuitState.HALF_OPEN:
            self.state = CircuitState.OPEN
            self.success_count_in_half_open = 0
            logger.warning(
                f"Circuit breaker for {self.service_name} "
                f"transitioning from HALF_OPEN to OPEN"
            )
        elif self.state == CircuitState.CLOSED and self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            logger.warning(
                f"Circuit breaker for {self.service_name} "
                f"transitioning from CLOSED to OPEN after {self.failure_count} failures"
            )

    def get_retry_after(self) -> float:
        if self.state != CircuitState.OPEN:
            return 0.0
        elapsed = time.time() - (self.last_failure_time or 0)
        return max(0.0, self.recovery_timeout - elapsed)

    def __call__(self, func: Callable) -> Callable:
        if asyncio.iscoroutinefunction(func):
            @wraps(func)
            async def async_wrapper(*args, **kwargs) -> Any:
                if not self._can_attempt_call():
                    raise CircuitBreakerOpenError(
                        self.service_name,
                        self.get_retry_after()
                    )
                try:
                    result = await func(*args, **kwargs)
                    self._record_success()
                    return result
                except self.expected_exceptions as e:
                    self._record_failure()
                    logger.error(
                        f"Failure in {self.service_name} (count: {self.failure_count}): {e}"
                    )
                    raise
                except Exception as e:
                    logger.error(f"Unexpected error in {self.service_name}: {e}")
                    raise
            return async_wrapper
        else:
            @wraps(func)
            def sync_wrapper(*args, **kwargs) -> Any:
                if not self._can_attempt_call():
                    raise CircuitBreakerOpenError(
                        self.service_name,
                        self.get_retry_after()
                    )
                try:
                    result = func(*args, **kwargs)
                    self._record_success()
                    return result
                except self.expected_exceptions as e:
                    self._record_failure()
                    logger.error(
                        f"Failure in {self.service_name} (count: {self.failure_count}): {e}"
                    )
                    raise
                except Exception as e:
                    logger.error(f"Unexpected error in {self.service_name}: {e}")
                    raise
            return sync_wrapper


class CircuitBreakerRegistry:
    _breakers: dict[str, CircuitBreaker] = {}

    @classmethod
    def get(cls, name: str, **kwargs) -> CircuitBreaker:
        if name not in cls._breakers:
            cls._breakers[name] = CircuitBreaker(name, **kwargs)
        return cls._breakers[name]

    @classmethod
    def reset_all(cls):
        for breaker in cls._breakers.values():
            breaker.state = CircuitState.CLOSED
            breaker.failure_count = 0
            breaker.success_count_in_half_open = 0
            breaker.last_failure_time = None
        cls._breakers.clear()

    @classmethod
    def get_status(cls) -> dict[str, dict]:
        return {
            name: {
                "state": breaker.state.value,
                "failure_count": breaker.failure_count,
                "last_failure_time": breaker.last_failure_time,
                "retry_after": breaker.get_retry_after()
            }
            for name, breaker in cls._breakers.items()
        }
