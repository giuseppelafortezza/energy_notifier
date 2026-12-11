"""Energy Notifier.

Sends a Companion app notification when a power sensor goes above one or more
thresholds, and updates that same notification (same tag, silently) only when
the value changes by at least `delta`. When usage drops back, the
notification is cleared.

Configurable from the UI (config entry + options) or from YAML.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.translation import async_get_translations
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .const import (
    CONF_DELTA,
    CONF_HYSTERESIS,
    CONF_MIN_INTERVAL,
    CONF_NOTIFY,
    CONF_SENSOR,
    CONF_TAG,
    CONF_THRESHOLDS,
    CONF_TITLE,
    DEFAULT_DELTA,
    DEFAULT_HYSTERESIS,
    DEFAULT_MIN_INTERVAL,
    DOMAIN,
    TRANSLATION_CATEGORY,
    parse_thresholds,
)

_LOGGER = logging.getLogger(__name__)

NOTIFIER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SENSOR): cv.entity_id,
        vol.Required(CONF_NOTIFY): vol.All(cv.ensure_list, [cv.service]),
        vol.Required(CONF_THRESHOLDS): parse_thresholds,
        vol.Optional(CONF_DELTA, default=DEFAULT_DELTA): vol.All(
            vol.Coerce(float), vol.Range(min=0)
        ),
        vol.Optional(CONF_HYSTERESIS, default=DEFAULT_HYSTERESIS): vol.All(
            vol.Coerce(float), vol.Range(min=0)
        ),
        vol.Optional(
            CONF_MIN_INTERVAL, default=timedelta(seconds=DEFAULT_MIN_INTERVAL)
        ): cv.positive_time_period,
        vol.Optional(CONF_TAG): cv.string,
        vol.Optional(CONF_TITLE): cv.string,
    }
)

CONFIG_SCHEMA = vol.Schema(
    {DOMAIN: vol.All(cv.ensure_list, [NOTIFIER_SCHEMA])},
    extra=vol.ALLOW_EXTRA,
)

# Used only if the translation files cannot be loaded
FALLBACK_TEXTS = {
    "title": "⚡ High power usage (above {threshold} W)",
    "message": "Current average: {value} W · updated {time}",
}


class EnergyNotifier:
    """Tracks one sensor and manages a single 'updatable' notification."""

    def __init__(self, hass: HomeAssistant, conf: dict[str, Any]) -> None:
        self.hass = hass
        self._sensor: str = conf[CONF_SENSOR]
        self._notify: list[str] = list(conf[CONF_NOTIFY])
        self._thresholds: list[float] = parse_thresholds(conf[CONF_THRESHOLDS])
        self._delta = float(conf.get(CONF_DELTA, DEFAULT_DELTA))
        self._hysteresis = float(conf.get(CONF_HYSTERESIS, DEFAULT_HYSTERESIS))
        interval = conf.get(CONF_MIN_INTERVAL, DEFAULT_MIN_INTERVAL)
        self._min_interval = (
            interval if isinstance(interval, timedelta) else timedelta(seconds=interval)
        )
        self._title_override: str | None = conf.get(CONF_TITLE)
        self._tag: str = conf.get(CONF_TAG) or f"energy_{self._sensor.split('.', 1)[1]}"

        self._level = 0  # 0 = below every threshold
        self._last_value: float | None = None
        self._last_sent = None

    @callback
    def async_start(self) -> Callable[[], None]:
        """Start listening; returns the function that stops listening."""
        return async_track_state_change_event(
            self.hass, [self._sensor], self._async_changed
        )

    def _level_for(self, value: float) -> int:
        """Reached level; active thresholds turn off only below threshold - hysteresis."""
        level = 0
        for i, threshold in enumerate(self._thresholds, start=1):
            limit = threshold - self._hysteresis if i <= self._level else threshold
            if value > limit:
                level = i
        return level

    @callback
    def _async_changed(self, event: Event[EventStateChangedData]) -> None:
        new_state = event.data["new_state"]
        if new_state is None or new_state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return
        try:
            value = float(new_state.state)
        except ValueError:
            return

        level = self._level_for(value)
        now = dt_util.utcnow()

        # Back below every threshold: clear the notification
        if level == 0:
            if self._level > 0:
                self._level = 0
                self._last_value = None
                self._last_sent = None
                self.hass.async_create_task(self._async_clear())
            return

        if level > self._level:
            loud = True  # new threshold crossed: notify with sound
        elif (
            self._last_value is not None
            and (abs(value - self._last_value) >= self._delta or level < self._level)
            and now - self._last_sent >= self._min_interval
        ):
            loud = False  # silent update
        else:
            return

        self._level = level
        self._last_value = value
        self._last_sent = now
        self.hass.async_create_task(self._async_send(value, level, loud))

    async def _async_texts(self) -> dict[str, str]:
        """Notification texts in the language set in Home Assistant."""
        try:
            translations = await async_get_translations(
                self.hass, self.hass.config.language, TRANSLATION_CATEGORY, [DOMAIN]
            )
        except Exception:  # noqa: BLE001
            translations = {}
        prefix = f"component.{DOMAIN}.{TRANSLATION_CATEGORY}."
        return {
            key: translations.get(prefix + key, default)
            for key, default in FALLBACK_TEXTS.items()
        }

    async def _async_call_all(self, data: dict[str, Any]) -> None:
        for svc in self._notify:
            domain, service = svc.split(".", 1)
            try:
                await self.hass.services.async_call(domain, service, data)
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Failed to send notification via %s", svc)

    async def _async_send(self, value: float, level: int, loud: bool) -> None:
        texts = await self._async_texts()
        placeholders = {
            "threshold": f"{self._thresholds[level - 1]:.0f}",
            "value": f"{value:.0f}",
            "time": dt_util.now().strftime("%H:%M"),
        }
        title = self._title_override or texts["title"]
        await self._async_call_all(
            {
                "title": title.format(**placeholders),
                "message": texts["message"].format(**placeholders),
                "data": {
                    "tag": self._tag,
                    "alert_once": not loud,  # Android
                    "push": {  # iOS
                        "interruption-level": "active" if loud else "passive"
                    },
                },
            }
        )

    async def _async_clear(self) -> None:
        await self._async_call_all(
            {"message": "clear_notification", "data": {"tag": self._tag}}
        )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up notifiers defined in YAML."""
    for conf in config.get(DOMAIN, []):
        EnergyNotifier(hass, conf).async_start()
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a notifier created from the UI."""
    notifier = EnergyNotifier(hass, {**entry.data, **entry.options})
    entry.async_on_unload(notifier.async_start())
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a notifier created from the UI."""
    return True
