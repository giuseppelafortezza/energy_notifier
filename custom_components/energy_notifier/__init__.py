"""Energy Notifier.

Sends a Companion app notification when a power sensor goes above one or more
consumption thresholds, or below one or more negative production thresholds
(e.g. -1800 W when exporting to the grid). Each notification is updated in
place (same tag, silently) only when the value changes by at least `delta`,
and is cleared when the value goes back within range.

Configurable from the UI (config entry + options) or from YAML.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfPower
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.translation import async_get_translations
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import PowerConverter

from .const import (
    CONF_DELTA,
    CONF_HYSTERESIS,
    CONF_MIN_INTERVAL,
    CONF_NOTIFY,
    CONF_PRODUCTION_THRESHOLDS,
    CONF_PRODUCTION_TITLE,
    CONF_SENSOR,
    CONF_TAG,
    CONF_THRESHOLDS,
    CONF_TITLE,
    DEFAULT_DELTA,
    DEFAULT_HYSTERESIS,
    DEFAULT_MIN_INTERVAL,
    DOMAIN,
    KIND_CONSUMPTION,
    KIND_PRODUCTION,
    TRANSLATION_CATEGORY,
    parse_thresholds,
)

_LOGGER = logging.getLogger(__name__)


def _has_thresholds(conf: dict) -> dict:
    if not conf.get(CONF_THRESHOLDS) and not conf.get(CONF_PRODUCTION_THRESHOLDS):
        raise vol.Invalid(
            f"set at least one of '{CONF_THRESHOLDS}' or '{CONF_PRODUCTION_THRESHOLDS}'"
        )
    return conf


NOTIFIER_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Required(CONF_SENSOR): cv.entity_id,
            vol.Required(CONF_NOTIFY): vol.All(cv.ensure_list, [cv.service]),
            vol.Optional(CONF_THRESHOLDS, default=[]): parse_thresholds,
            vol.Optional(CONF_PRODUCTION_THRESHOLDS, default=[]): parse_thresholds,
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
            vol.Optional(CONF_PRODUCTION_TITLE): cv.string,
        }
    ),
    _has_thresholds,
)

CONFIG_SCHEMA = vol.Schema(
    {DOMAIN: vol.All(cv.ensure_list, [NOTIFIER_SCHEMA])},
    extra=vol.ALLOW_EXTRA,
)

# Used only if the translation files cannot be loaded
FALLBACK_TEXTS = {
    KIND_CONSUMPTION: {
        "title": "⚡ High power usage (above {threshold} W)",
        "message": "Current average: {value} W · updated {time}",
    },
    KIND_PRODUCTION: {
        "title": "☀️ High production (above {threshold} W)",
        "message": "Current average: {value} W exported · updated {time}",
    },
}


class _Tracker:
    """State of one notification (consumption or production)."""

    def __init__(
        self,
        kind: str,
        thresholds: list[float],
        tag: str,
        title_override: str | None,
    ) -> None:
        self.kind = kind
        self.thresholds = thresholds
        self.tag = tag
        self.title_override = title_override
        self.level = 0  # 0 = within range
        self.last_value: float | None = None
        self.last_sent: datetime | None = None

    def magnitude(self, value: float) -> float:
        """Consumption looks at the value, production at how negative it is."""
        return -value if self.kind == KIND_PRODUCTION else value


class EnergyNotifier:
    """Tracks one sensor and manages its 'updatable' notifications."""

    def __init__(self, hass: HomeAssistant, conf: dict[str, Any]) -> None:
        self.hass = hass
        self._sensor: str = conf[CONF_SENSOR]
        self._notify: list[str] = list(conf[CONF_NOTIFY])
        self._delta = float(conf.get(CONF_DELTA, DEFAULT_DELTA))
        self._hysteresis = float(conf.get(CONF_HYSTERESIS, DEFAULT_HYSTERESIS))
        interval = conf.get(CONF_MIN_INTERVAL, DEFAULT_MIN_INTERVAL)
        self._min_interval = (
            interval if isinstance(interval, timedelta) else timedelta(seconds=interval)
        )
        self._bad_units: set[str] = set()
        tag = conf.get(CONF_TAG) or f"energy_{self._sensor.split('.', 1)[1]}"

        self._trackers: list[_Tracker] = []
        consumption = parse_thresholds(conf.get(CONF_THRESHOLDS))
        production = parse_thresholds(conf.get(CONF_PRODUCTION_THRESHOLDS))
        if consumption:
            self._trackers.append(
                _Tracker(KIND_CONSUMPTION, consumption, tag, conf.get(CONF_TITLE))
            )
        if production:
            self._trackers.append(
                _Tracker(
                    KIND_PRODUCTION,
                    production,
                    f"{tag}_production",
                    conf.get(CONF_PRODUCTION_TITLE),
                )
            )

    @callback
    def async_start(self) -> Callable[[], None]:
        """Start listening; returns the function that stops listening."""
        _LOGGER.info(
            "Watching %s -> %s | %s | delta=%s hysteresis=%s min_interval=%s",
            self._sensor,
            ", ".join(self._notify),
            "; ".join(f"{t.kind}: {t.thresholds} (tag {t.tag})" for t in self._trackers),
            self._delta,
            self._hysteresis,
            self._min_interval,
        )
        async_at_started(self.hass, self._async_check_setup)
        return async_track_state_change_event(
            self.hass, [self._sensor], self._async_changed
        )

    @callback
    def _async_check_setup(self, _hass: HomeAssistant) -> None:
        """Once Home Assistant has started, warn about a wrong sensor or service."""
        state = self.hass.states.get(self._sensor)
        if state is None:
            _LOGGER.warning("Sensor %s does not exist", self._sensor)
        else:
            _LOGGER.info(
                "Sensor %s is now %s %s",
                self._sensor, state.state, state.attributes.get("unit_of_measurement", ""),
            )
        missing = [
            s for s in self._notify if not self.hass.services.has_service(*s.split(".", 1))
        ]
        if missing:
            _LOGGER.warning("Notify service(s) not found: %s", ", ".join(missing))

    def _level_for(self, tracker: _Tracker, magnitude: float) -> int:
        """Reached level; active thresholds turn off only below threshold - hysteresis."""
        level = 0
        for i, threshold in enumerate(tracker.thresholds, start=1):
            limit = threshold - self._hysteresis if i <= tracker.level else threshold
            if magnitude > limit:
                level = i
        return level

    @callback
    def _async_changed(self, event: Event[EventStateChangedData]) -> None:
        new_state = event.data["new_state"]
        if new_state is None or new_state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            _LOGGER.debug("%s is unavailable/unknown, skipped", self._sensor)
            return
        try:
            value = float(new_state.state)
        except ValueError:
            _LOGGER.debug("%s has a non-numeric state %r, skipped", self._sensor, new_state.state)
            return
        unit = new_state.attributes.get("unit_of_measurement")
        if unit and unit != UnitOfPower.WATT:
            try:
                watts = PowerConverter.convert(value, unit, UnitOfPower.WATT)
            except HomeAssistantError:
                if unit not in self._bad_units:
                    self._bad_units.add(unit)
                    _LOGGER.warning(
                        "%s is in %s, which is not a power unit: skipped "
                        "(use a power sensor in W, kW or MW)",
                        self._sensor, unit,
                    )
                return
            _LOGGER.debug("%s: %s %s = %s W", self._sensor, value, unit, watts)
            value = watts
        now = dt_util.utcnow()
        for tracker in self._trackers:
            self._process(tracker, value, now)

    @callback
    def _process(self, tracker: _Tracker, value: float, now: datetime) -> None:
        magnitude = tracker.magnitude(value)
        level = self._level_for(tracker, magnitude)
        _LOGGER.debug(
            "%s [%s] value=%s magnitude=%s level %s -> %s (last sent %s)",
            self._sensor, tracker.kind, value, magnitude, tracker.level, level,
            tracker.last_value,
        )

        # Back within range: clear the notification
        if level == 0:
            if tracker.level > 0:
                tracker.level = 0
                tracker.last_value = None
                tracker.last_sent = None
                self.hass.async_create_task(self._async_clear(tracker))
            return

        if level > tracker.level:
            loud = True  # new threshold crossed: notify with sound
        elif (
            tracker.last_value is not None
            and tracker.last_sent is not None
            and (abs(magnitude - tracker.last_value) >= self._delta or level < tracker.level)
            and now - tracker.last_sent >= self._min_interval
        ):
            loud = False  # silent update
        else:
            _LOGGER.debug(
                "%s [%s] no notification (change < %s W or within min_interval)",
                self._sensor, tracker.kind, self._delta,
            )
            return

        _LOGGER.debug(
            "%s [%s] sending %s notification", self._sensor, tracker.kind,
            "loud" if loud else "silent",
        )
        tracker.level = level
        tracker.last_value = magnitude
        tracker.last_sent = now
        self.hass.async_create_task(self._async_send(tracker, magnitude, level, loud))

    async def _async_texts(self, kind: str) -> dict[str, str]:
        """Notification texts in the language set in Home Assistant."""
        try:
            translations = await async_get_translations(
                self.hass, self.hass.config.language, TRANSLATION_CATEGORY, [DOMAIN]
            )
        except Exception:  # noqa: BLE001
            translations = {}
        prefix = f"component.{DOMAIN}.{TRANSLATION_CATEGORY}.{kind}."
        return {
            key: translations.get(prefix + key, default)
            for key, default in FALLBACK_TEXTS[kind].items()
        }

    async def _async_call_all(self, data: dict[str, Any]) -> None:
        for svc in self._notify:
            domain, service = svc.split(".", 1)
            try:
                await self.hass.services.async_call(domain, service, data)
                _LOGGER.debug("Sent via %s: %s", svc, data)
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Failed to send notification via %s", svc)

    async def _async_send(
        self, tracker: _Tracker, magnitude: float, level: int, loud: bool
    ) -> None:
        texts = await self._async_texts(tracker.kind)
        placeholders = {
            "threshold": f"{tracker.thresholds[level - 1]:.0f}",
            "value": f"{magnitude:.0f}",
            "time": dt_util.now().strftime("%H:%M"),
        }
        title = tracker.title_override or texts["title"]
        await self._async_call_all(
            {
                "title": title.format(**placeholders),
                "message": texts["message"].format(**placeholders),
                "data": {
                    "tag": tracker.tag,
                    "alert_once": not loud,  # Android
                    "push": {  # iOS
                        "interruption-level": "active" if loud else "passive"
                    },
                },
            }
        )

    async def _async_clear(self, tracker: _Tracker) -> None:
        await self._async_call_all(
            {"message": "clear_notification", "data": {"tag": tracker.tag}}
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
