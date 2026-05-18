import asyncio
import time
from functools import wraps
from typing import Callable, Any, Tuple, Optional
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    RetryError,
    before_sleep_log,
)
import logging

logger = logging.getLogger(__name__)


class LLMTimeoutError(Exception):
    def __init__(self, message: str = "LLM request timed out"):
        super().__init__(message)


class LLMRateLimitError(Exception):
    def __init__(self, message: str = "Rate limit exceeded", retry_after: Optional[float] = None):
        self.retry_after = retry_after
        super().__init__(message)


class LLMAuthenticationError(Exception):
    pass


class LLMAPIError(Exception):
    def __init__(self, message: str = "LLM API error", status_code: Optional[int] = None):
        self.status_code = status_code
        super().__init__(message)


RETRYABLE_EXCEPTIONS = (
    LLMTimeoutError,
    LLMRateLimitError,
    LLMAPIError,
    asyncio.TimeoutError,
    TimeoutError,
    ConnectionError,
)


def with_timeout(timeout_seconds: float = 30.0):
    def decorator(func: Callable) -> Callable:
        if asyncio.iscoroutinefunction(func):
            @wraps(func)
            async def async_wrapper(*args, **kwargs) -> Any:
                try:
                    return await asyncio.wait_for(
                        func(*args, **kwargs),
                        timeout=timeout_seconds
                    )
                except asyncio.TimeoutError:
                    logger.error(f"Function {func.__name__} timed out after {timeout_seconds}s")
                    raise LLMTimeoutError(
                        f"Operation timed out after {timeout_seconds} seconds"
                    )
            return async_wrapper
        else:
            @wraps(func)
            def sync_wrapper(*args, **kwargs) -> Any:
                import signal

                def timeout_handler(signum, frame):
                    raise LLMTimeoutError(
                        f"Operation timed out after {timeout_seconds} seconds"
                    )

                try:
                    signal.signal(signal.SIGALRM, timeout_handler)
                    signal.alarm(int(timeout_seconds))
                    result = func(*args, **kwargs)
                    signal.alarm(0)
                    return result
                except LLMTimeoutError:
                    logger.error(f"Function {func.__name__} timed out after {timeout_seconds}s")
                    raise
                finally:
                    signal.alarm(0)
            return sync_wrapper
    return decorator


def with_llm_retry(
    max_attempts: int = 3,
    min_wait: float = 1.0,
    max_wait: float = 10.0,
    timeout: float = 30.0
):
    def decorator(func: Callable) -> Callable:
        if asyncio.iscoroutinefunction(func):
            @retry(
                stop=stop_after_attempt(max_attempts),
                wait=wait_exponential(multiplier=1, min=min_wait, max=max_wait),
                retry=retry_if_exception_type(RETRYABLE_EXCEPTIONS),
                before_sleep=before_sleep_log(logger, logging.WARNING),
                reraise=True,
            )
            @wraps(func)
            async def async_wrapper(*args, **kwargs) -> Any:
                return await func(*args, **kwargs)
            return async_wrapper
        else:
            @retry(
                stop=stop_after_attempt(max_attempts),
                wait=wait_exponential(multiplier=1, min=min_wait, max=max_wait),
                retry=retry_if_exception_type(RETRYABLE_EXCEPTIONS),
                before_sleep=before_sleep_log(logger, logging.WARNING),
                reraise=True,
            )
            @wraps(func)
            def sync_wrapper(*args, **kwargs) -> Any:
                return func(*args, **kwargs)
            return sync_wrapper
    return decorator


async def execute_with_fallback<T>(
    primary_func: Callable,
    fallback_func: Callable,
    *args,
    **kwargs
) -> Tuple[T, bool]:
    try:
        result = await primary_func(*args, **kwargs)
        return result, False
    except Exception as e:
        logger.warning(
            f"Primary function {primary_func.__name__} failed: {e}, "
            f"falling back to {fallback_func.__name__}"
        )
        try:
            result = await fallback_func(*args, **kwargs)
            return result, True
        except Exception as fallback_error:
            logger.error(
                f"Fallback function {fallback_func.__name__} also failed: {fallback_error}"
            )
            raise


def safe_execute(
    func: Callable,
    *args,
    default_value: Any = None,
    log_errors: bool = True,
    **kwargs
) -> Any:
    try:
        return func(*args, **kwargs)
    except Exception as e:
        if log_errors:
            logger.error(f"Error executing {func.__name__}: {e}", exc_info=True)
        return default_value


async def async_safe_execute(
    func: Callable,
    *args,
    default_value: Any = None,
    log_errors: bool = True,
    **kwargs
) -> Any:
    try:
        return await func(*args, **kwargs)
    except Exception as e:
        if log_errors:
            logger.error(f"Error executing {func.__name__}: {e}", exc_info=True)
        return default_value
