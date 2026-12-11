"""Config flow and options flow for Energy Notifier."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CONF_DELTA,
    CONF_HYSTERESIS,
    CONF_MIN_INTERVAL,
    CONF_NOTIFY,
    CONF_PRODUCTION_THRESHOLDS,
    CONF_SENSOR,
    CONF_THRESHOLDS,
    DEFAULT_DELTA,
    DEFAULT_HYSTERESIS,
    DEFAULT_MIN_INTERVAL,
    DEFAULT_THRESHOLDS,
    DOMAIN,
    format_thresholds,
    parse_thresholds,
)

DEFAULTS = {
    CONF_THRESHOLDS: DEFAULT_THRESHOLDS,
    CONF_DELTA: DEFAULT_DELTA,
    CONF_HYSTERESIS: DEFAULT_HYSTERESIS,
    CONF_MIN_INTERVAL: DEFAULT_MIN_INTERVAL,
}


def _watts(max_value: float) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=0, max=max_value, step=10, unit_of_measurement="W",
            mode=NumberSelectorMode.BOX,
        )
    )


def _settings_schema(hass: HomeAssistant) -> dict:
    """Fields shared by the setup step and the options step."""
    services = sorted(
        f"notify.{name}" for name in hass.services.async_services_for_domain("notify")
    )
    return {
        vol.Required(CONF_NOTIFY): SelectSelector(
            SelectSelectorConfig(
                options=services,
                multiple=True,
                custom_value=True,
                mode=SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Optional(CONF_THRESHOLDS): TextSelector(),
        vol.Optional(CONF_PRODUCTION_THRESHOLDS): TextSelector(),
        vol.Required(CONF_DELTA): _watts(10000),
        vol.Required(CONF_HYSTERESIS): _watts(10000),
        vol.Required(CONF_MIN_INTERVAL): NumberSelector(
            NumberSelectorConfig(
                min=0, max=3600, step=5, unit_of_measurement="s",
                mode=NumberSelectorMode.BOX,
            )
        ),
    }


def _validate(user_input: dict[str, Any]) -> dict[str, str]:
    """Validate and normalise the input in place; return form errors."""
    errors: dict[str, str] = {}
    for key in (CONF_THRESHOLDS, CONF_PRODUCTION_THRESHOLDS):
        try:
            thresholds = parse_thresholds(user_input.get(key))
        except (ValueError, TypeError):
            errors[key] = "invalid_thresholds"
            continue
        if thresholds:
            user_input[key] = format_thresholds(thresholds)
        else:
            user_input.pop(key, None)
    if not errors and not (
        user_input.get(CONF_THRESHOLDS) or user_input.get(CONF_PRODUCTION_THRESHOLDS)
    ):
        errors["base"] = "no_thresholds"
    if not user_input.get(CONF_NOTIFY):
        errors[CONF_NOTIFY] = "no_notify"
    return errors


class EnergyNotifierConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create a notifier from the UI."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                await self.async_set_unique_id(user_input[CONF_SENSOR])
                self._abort_if_unique_id_configured()
                title = user_input.pop(CONF_NAME)
                sensor = user_input.pop(CONF_SENSOR)
                return self.async_create_entry(
                    title=title, data={CONF_SENSOR: sensor}, options=user_input
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): TextSelector(),
                vol.Required(CONF_SENSOR): EntitySelector(
                    EntitySelectorConfig(domain="sensor")
                ),
                **_settings_schema(self.hass),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                schema, user_input or DEFAULTS
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> EnergyNotifierOptionsFlow:
        return EnergyNotifierOptionsFlow()


class EnergyNotifierOptionsFlow(OptionsFlowWithReload):
    """Change thresholds, hysteresis and the rest after setup."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                return self.async_create_entry(data=user_input)

        schema = vol.Schema(_settings_schema(self.hass))
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                schema,
                user_input
                or {
                    **{k: v for k, v in DEFAULTS.items() if k != CONF_THRESHOLDS},
                    **self.config_entry.options,
                },
            ),
            errors=errors,
        )
