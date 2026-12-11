"""Constants for Energy Notifier."""
from __future__ import annotations

import re

DOMAIN = "energy_notifier"

CONF_SENSOR = "sensor"
CONF_NOTIFY = "notify"
CONF_THRESHOLDS = "thresholds"
CONF_DELTA = "delta"
CONF_HYSTERESIS = "hysteresis"
CONF_MIN_INTERVAL = "min_interval"
CONF_TAG = "tag"
CONF_TITLE = "title"

DEFAULT_THRESHOLDS = "3000, 4500"
DEFAULT_DELTA = 100.0
DEFAULT_HYSTERESIS = 100.0
DEFAULT_MIN_INTERVAL = 30  # seconds

# Custom translation category used for the notification texts
TRANSLATION_CATEGORY = "notification"


def parse_thresholds(value: str | list) -> list[float]:
    """Parse '3000, 4500' (or a list) into a sorted list of positive floats."""
    if isinstance(value, (list, tuple)):
        items = value
    else:
        items = [p for p in re.split(r"[,;\s]+", str(value).strip()) if p]
    thresholds = sorted({float(str(i).replace(",", ".")) for i in items})
    if not thresholds or any(t <= 0 for t in thresholds):
        raise ValueError("invalid thresholds")
    return thresholds


def format_thresholds(thresholds: list[float]) -> str:
    """Format thresholds back into the '3000, 4500' form."""
    return ", ".join(f"{t:g}" for t in thresholds)
