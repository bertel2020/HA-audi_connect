from __future__ import annotations

import logging
import re
from datetime import datetime, UTC
from functools import reduce
from typing import Any

_LOGGER = logging.getLogger(__name__)


def get_attr(dictionary: dict[str, Any], keys: str, default: Any = None) -> Any:
    return reduce(
        lambda d, key: d.get(key, default) if isinstance(d, dict) else default,
        keys.split("."),
        dictionary,
    )


def to_byte_array(hexString: str) -> list[int]:
    result = []
    for i in range(0, len(hexString), 2):
        result.append(int(hexString[i : i + 2], 16))

    return result


def log_exception(exception: Exception, message: str) -> None:
    # aiohttp errors carry the request URL, and with it the full VIN.
    err = mask_vins(message + ": " + str(exception).rstrip("\n"))
    _LOGGER.error("%s", err)


def parse_int(val: Any) -> int | None:
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


def parse_float(val: Any) -> float | None:
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def parse_datetime(time_value: Any) -> datetime | None:
    """Converts timestamp to datetime object if it's a string, or returns it directly if already datetime."""
    if isinstance(time_value, datetime):
        return time_value  # Return the datetime object directly if already datetime
    elif isinstance(time_value, str):
        # ISO 8601 first: it keeps an offset (converted to UTC, not overwritten)
        # and takes any number of fractional digits, as the car sends them.
        try:
            parsed = datetime.fromisoformat(time_value)
        except ValueError:
            parsed = None
        if parsed is not None:
            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=UTC)
            return parsed.astimezone(UTC)
        formats = [
            "%Y-%m-%d %H:%M:%S%z",  # Format: 2024-04-12 05:56:17+00:00
            "%Y-%m-%dT%H:%M:%S.%fZ",  # Format: 2024-04-12T05:56:13.025Z
        ]
        for fmt in formats:
            try:
                return datetime.strptime(time_value, fmt).replace(tzinfo=UTC)
            except ValueError:
                continue
    return None


_VIN = re.compile(r"\b[A-HJ-NPR-Z0-9]{13}([A-HJ-NPR-Z0-9]{4})\b", re.IGNORECASE)


def mask_vins(text: str) -> str:
    """Hide all but the last four characters of any VIN in a log message."""
    return _VIN.sub(lambda m: "*" * 13 + m.group(1), text)


__all__ = [
    "mask_vins",
    "get_attr",
    "log_exception",
    "parse_datetime",
    "parse_float",
    "parse_int",
    "to_byte_array",
]
