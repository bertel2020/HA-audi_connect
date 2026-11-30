"""Support for Audi Connect climate entities."""

from __future__ import annotations

import contextlib
import time
from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import AudiRuntimeData
from .errors import command_error
from .audi_entity import (
    ASSUMED_VALUE_TTL,
    AudiEntity,
    entity_unique_id,
    should_create_entity,
)
from .const import CLIMATISATION_NO_READING_STATES, CLIMATISATION_OFF_STATES
from .coordinator import AudiDataUpdateCoordinator

# One command to the car at a time: it answers slowly and Audi limits the requests.
PARALLEL_UPDATES = 1

_ATTR_KEY = "climatisation_state"
# services.yaml bounds the temp_c field the same way.
_MIN_TEMP_C = 15
_MAX_TEMP_C = 30
_DEFAULT_TEMP_C = 21.0
# What the car reports when climatisation is doing nothing. Anything else is a
# running mode, so unknown modes read as on rather than silently as off.
_INACTIVE_STATES = CLIMATISATION_OFF_STATES | CLIMATISATION_NO_READING_STATES

_ACTIONS = {
    "heating": HVACAction.HEATING,
    "cooling": HVACAction.COOLING,
    "ventilation": HVACAction.FAN,
}


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    runtime_data: AudiRuntimeData = config_entry.runtime_data
    async_add_entities(
        AudiClimate(runtime_data.coordinator, config_vehicle.vehicle)
        for config_vehicle in runtime_data.account.config_vehicles
        if should_create_entity(
            hass, "climate", "climatisation", config_vehicle.vehicle, _ATTR_KEY
        )
    )


class AudiClimate(AudiEntity, ClimateEntity, RestoreEntity):
    """Climatisation as a climate entity.

    Everything comes from the vehicle, including the target temperature, which
    the car reports in climatisationSettings. The locally held value is only a
    fallback for a car that does not report one, and for the moment between
    asking for a change and the car confirming it.
    """

    _backing_attr = _ATTR_KEY
    _attr_translation_key = "climatisation"
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT_COOL]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    # HA 2026.11+: native temperature unit. Keep the legacy shorthand for
    # older HA releases; HA 2026.11 prefers the native attribute and does not
    # warn when both are provided.
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    # The car stores half degrees, and both requests that carry the target
    # (the settings write and the start) send them.
    _attr_target_temperature_step = 0.5
    _attr_min_temp = _MIN_TEMP_C
    _attr_max_temp = _MAX_TEMP_C

    def __init__(
        self,
        coordinator: AudiDataUpdateCoordinator,
        vehicle: Any,
    ) -> None:
        super().__init__(coordinator, vehicle)
        self._attr_unique_id = entity_unique_id(vehicle, "climate", "climatisation")
        self._attr_native_target_temperature = _DEFAULT_TEMP_C
        # A value we asked for, shown until the car reports something other than
        # what it reported when we asked.
        self._requested_temperature: float | None = None
        self._reported_at_request: float | None = None
        self._requested_at = 0.0

    @property
    def _reported_temperature(self) -> float | None:
        reported = getattr(self._vehicle, "climatisation_target_temperature", None)
        return float(reported) if isinstance(reported, (int, float)) else None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._restore_target_temperature(await self.async_get_last_state())

    def _restore_target_temperature(self, last_state: Any) -> None:
        """Take the target back from the last recorded state, if there is one."""
        if last_state is None:
            return
        if (last := last_state.attributes.get(ATTR_TEMPERATURE)) is None:
            return
        # A recorded "unknown" must not wedge the entity on restart.
        with contextlib.suppress(TypeError, ValueError):
            self._attr_native_target_temperature = float(last)

    @property
    def _state(self) -> str:
        value = getattr(self._vehicle, _ATTR_KEY, None)
        return value.lower() if isinstance(value, str) else ""

    @property
    def _is_running(self) -> bool:
        return self._state not in _INACTIVE_STATES

    @property
    def native_target_temperature(self) -> float | None:
        """What we just asked for, until the car reports a change; else the car's."""
        reported = self._reported_temperature
        if self._requested_temperature is not None:
            if (
                reported == self._reported_at_request
                and time.monotonic() - self._requested_at < ASSUMED_VALUE_TTL
            ):
                return self._requested_temperature
            self._requested_temperature = None
        if reported is not None:
            return reported
        return self._attr_native_target_temperature

    @property
    def target_temperature(self) -> float | None:
        """Compatibility for Home Assistant releases older than 2026.11."""
        return self.native_target_temperature

    @property
    def hvac_mode(self) -> HVACMode:
        return HVACMode.HEAT_COOL if self._is_running else HVACMode.OFF

    @property
    def hvac_action(self) -> HVACAction:
        if not self._is_running:
            return HVACAction.OFF
        # A running mode the map does not name is still running; IDLE would read
        # as "on but doing nothing", which is the wrong thing to claim.
        return _ACTIONS.get(self._state, HVACAction.HEATING)

    # current_temperature is deliberately absent: the car reports outdoor
    # temperature, not cabin temperature, and showing the outside reading as the
    # climate entity's current temperature would misstate what it measures.
    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "climatisation_state": getattr(self._vehicle, _ATTR_KEY, None),
            "window_heating_enabled": getattr(
                self._vehicle, "climatisation_window_heating_enabled", None
            ),
            "climatisation_at_unlock": getattr(
                self._vehicle, "climatisation_at_unlock", None
            ),
            "remaining_climatisation_time": getattr(
                self._vehicle, "remaining_climatisation_time", None
            ),
        }

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            await self.async_turn_off()
        else:
            await self.async_turn_on()

    async def async_turn_on(
        self, *, force_temperature: bool = False, temperature: float | None = None
    ) -> None:
        connection = self.coordinator.account.connection
        # Some CARIAD cars accept start only with no body: use stored car
        # settings when explicitly enabled. Never silently override user temp.
        entry = getattr(self.coordinator, "config_entry", None)
        options = getattr(entry, "options", {}) if entry is not None else {}
        data = getattr(entry, "data", {}) if entry is not None else {}
        quick_start = bool(options.get("climate_quick_start", False))
        service = getattr(connection, "_audi_service", None)
        modern_api = (
            bool(getattr(service, "uses_auth0", False)) or data.get("api_level", 0) == 1
        )
        if temperature is None:
            temperature = (
                None
                if quick_start and modern_api and not force_temperature
                else self.native_target_temperature
            )
        started = self._command_started()
        if not await connection.start_climate_control(
            self._vehicle.vin, temp_c=temperature
        ):
            raise command_error("climate_start_failed")
        await self._refresh_after_command(started)

    async def async_turn_off(self) -> None:
        connection = self.coordinator.account.connection
        started = self._command_started()
        if not await connection.set_vehicle_climatisation(self._vehicle.vin, False):
            raise command_error("climate_stop_failed")
        await self._refresh_after_command(started)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (temperature := kwargs.get(ATTR_TEMPERATURE)) is None:
            return
        previous = (
            self._attr_native_target_temperature,
            self._requested_temperature,
            self._reported_at_request,
            self._requested_at,
        )
        self._attr_native_target_temperature = float(temperature)
        self._requested_temperature = float(temperature)
        self._reported_at_request = self._reported_temperature
        self._requested_at = time.monotonic()
        self.async_write_ha_state()
        try:
            await self._send_temperature(float(temperature))
        except Exception:
            # The car did not take it: do not keep showing it as requested.
            (
                self._attr_native_target_temperature,
                self._requested_temperature,
                self._reported_at_request,
                self._requested_at,
            ) = previous
            self.async_write_ha_state()
            raise

    async def _send_temperature(self, temperature: float) -> None:
        connection = self.coordinator.account.connection
        service = getattr(connection, "_audi_service", None)
        # Stopped: store it in the car, which is what the myAudi app does. This
        # does not start the climatisation. Without a way to write the setting
        # the value stays here and is used at the next start.
        if not self._is_running and getattr(service, "uses_auth0", False):
            started = self._command_started()
            if not await connection.set_climatisation_setting(
                self._vehicle.vin, "targetTemperature", float(temperature)
            ):
                raise command_error("climate_target_failed")
            await self._refresh_after_command(started)
            return
        # Re-send only if it is already running, so setting a temperature while
        # off does not start the car climatising.
        if self._is_running:
            # An explicit temperature change must never be silently discarded
            # by the optional bodyless quick-start mode.
            await self.async_turn_on(
                force_temperature=True, temperature=float(temperature)
            )


__all__ = ["AudiClimate", "async_setup_entry"]
