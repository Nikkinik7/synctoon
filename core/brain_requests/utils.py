from functools import wraps
import time
from typing import Any, Callable, Dict, Optional, Tuple, Type


def retry(
    func: Optional[Callable[..., Any]] = None,
    *,
    max_attempts: Optional[int] = None,
    retries: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    exceptions: Tuple[Type[BaseException], ...] = (Exception,),
    **_: Any,
) -> Any:
    """Retry decorator supporting @retry, @retry(...), max_attempts, and retries."""

    def decorator(target_func: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(target_func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            current_delay = float(delay)
            last_exc: Optional[BaseException] = None
            raw_attempts = max_attempts if max_attempts is not None else retries
            attempts = max(1, int(raw_attempts))

            for attempt in range(1, attempts + 1):
                try:
                    return target_func(*args, **kwargs)
                except exceptions as exc:
                    last_exc = exc
                    if attempt >= attempts:
                        raise
                    time.sleep(max(0.0, current_delay))
                    current_delay *= max(1.0, float(backoff))

            if last_exc is not None:
                raise last_exc
            return None

        return wrapper

    if callable(func):
        return decorator(func)
    return decorator


def _to_safe_int(value: Any, default: Optional[int] = None) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def get_direction_for_numbers(
    asset: Any,
    asset_type: str,
    max_items: Optional[int] = None,
) -> Dict[int, Any]:
    """Map word/segment indices to asset values using integer start/end ranges."""
    direction_map: Dict[int, Any] = {}
    if not isinstance(asset, list):
        return direction_map

    for item in asset:
        if not isinstance(item, dict):
            continue
        span = item.get("text")
        if not isinstance(span, dict):
            continue

        start = _to_safe_int(span.get("start"))
        end = _to_safe_int(span.get("end"))
        if start is None or end is None:
            continue

        if start < 0:
            start = 0

        if max_items is not None and max_items > 0:
            if start >= max_items:
                continue
            if end > max_items:
                end = max_items

        if end <= start:
            end = start + 1

        if max_items is not None and max_items > 0 and end > max_items:
            end = max_items

        val = item.get(asset_type)
        for num in range(start, end):
            direction_map[num] = val

    return direction_map


def update_values(
    response_json: Dict[str, Any],
    segments: Any,
    field_name: str,
    default_value: Any,
) -> Dict[str, Any]:
    """Populate field_name on each entry in response_json['words']."""
    if not isinstance(response_json, dict):
        return response_json

    words = response_json.get("words")
    if not isinstance(words, list):
        return response_json

    direction_map = get_direction_for_numbers(
        segments,
        field_name,
        max_items=len(words),
    )

    for idx, word in enumerate(words):
        if isinstance(word, dict):
            word[field_name] = direction_map.get(idx, default_value)

    return response_json
