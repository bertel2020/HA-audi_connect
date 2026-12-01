from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .errors import command_error
from .audi_connect_account import (
    AudiAuthError,
    AudiConnectAccount,
    AudiConnectObserver,
)
from .audi_models import VehicleData
from .util import mask_vins
from .vehicle_controls import engine_start_stop_supported
from .const import (
    CONF_ACTION,
    CONF_API_LEVEL,
    CONF_CLIMATE_AT_UNLOCK,
    CONF_CLIMATE_GLASS,
    CONF_CLIMATE_MODE,
    CONF_CLIMATE_SEAT_FL,
    CONF_CLIMATE_SEAT_FR,
    CONF_CLIMATE_SEAT_RL,
    CONF_CLIMATE_SEAT_RR,
    CONF_CLIMATE_TEMP_C,
    CONF_CLIMATE_TEMP_F,
    CONF_DEVICE_ID,
    CONF_DURATION,
    CONF_FILTER_VINS,
    CONF_LOG_RAW_RESPONSES,
    CONF_LOG_RAW_UNREDACTED,
    CONF_PASSWORD,
    CONF_REFRESH_AFTER_ACTION,
    CONF_REFRESH_TOKEN,
    CONF_REGION,
    CONF_SPIN,
    CONF_CHARGE_MODE,
    CONF_PROFILE_ID,
    CONF_TARGET_SOC,
    CONF_UPDATE_SLEEP,
    CONF_USERNAME,
    DEFAULT_API_LEVEL,
    DOMAIN,
    REFRESH_VEHICLE_DATA_COMPLETED_EVENT,
    REFRESH_VEHICLE_DATA_FAILED_EVENT,
    UPDATE_SLEEP,
)

_LOGGER = logging.getLogger(__name__)


def _single_device_id(value: Any) -> str:
    """Accept the device either as a string or as a one-item list.

    An action called from a dashboard (e.g. a picture-elements action-button
    with `data: {device_id: ...}`) arrives with device_id as a list, which a
    plain cv.string rejects with "value should be a string" (#873). The actions
    target exactly one vehicle, so more than one device is still refused.
    """
    if isinstance(value, list):
        if len(value) != 1:
            raise vol.Invalid("exactly one device is required")
        value = value[0]
    return cv.string(value)


SERVICE_REFRESH_VEHICLE_DATA = "refresh_vehicle_data"
SERVICE_REFRESH_VEHICLE_DATA_SCHEMA = vol.Schema(
    {vol.Required(CONF_DEVICE_ID): _single_device_id}
)

SERVICE_PROBE_API = "probe_api"
SERVICE_PROBE_API_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DEVICE_ID): _single_device_id,
        vol.Optional("jobs"): vol.All(
            cv.ensure_list, [vol.All(cv.string, vol.Match(r"^[A-Za-z0-9_]+$"))]
        ),
        vol.Optional("path"): cv.string,
        vol.Optional("graphql"): vol.In(
            ["list", "details", "render_pictures", "configuration"]
        ),
    }
)

SERVICE_EXECUTE_VEHICLE_ACTION = "execute_vehicle_action"
SERVICE_EXECUTE_VEHICLE_ACTION_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DEVICE_ID): _single_device_id,
        vol.Required(CONF_ACTION): cv.string,
    }
)

SERVICE_START_CLIMATE_CONTROL = "start_climate_control"
SERVICE_START_CLIMATE_CONTROL_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DEVICE_ID): _single_device_id,
        vol.Optional(CONF_CLIMATE_TEMP_F): vol.All(
            vol.Coerce(float), vol.Range(min=59, max=86)
        ),
        vol.Optional(CONF_CLIMATE_TEMP_C): vol.All(
            vol.Coerce(float), vol.Range(min=15, max=30)
        ),
        vol.Optional(CONF_CLIMATE_GLASS): cv.boolean,
        vol.Optional(CONF_CLIMATE_SEAT_FL): cv.boolean,
        vol.Optional(CONF_CLIMATE_SEAT_FR): cv.boolean,
        vol.Optional(CONF_CLIMATE_SEAT_RL): cv.boolean,
        vol.Optional(CONF_CLIMATE_SEAT_RR): cv.boolean,
        vol.Optional(CONF_CLIMATE_AT_UNLOCK): cv.boolean,
        vol.Optional(CONF_CLIMATE_MODE): vol.In(["comfort", "economy"]),
    }
)

SERVICE_START_AUXILIARY_HEATING = "start_auxiliary_heating"
SERVICE_START_AUXILIARY_HEATING_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DEVICE_ID): _single_device_id,
        vol.Optional(CONF_DURATION): cv.positive_int,
    }
)

SERVICE_SET_LOCATION_CHARGE_TARGET = "set_location_charge_target"
SERVICE_SET_LOCATION_CHARGE_TARGET_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DEVICE_ID): _single_device_id,
        vol.Optional(CONF_PROFILE_ID): vol.All(
            cv.positive_int, vol.Range(min=1, max=10)
        ),
        vol.Required(CONF_TARGET_SOC): vol.All(
            cv.positive_int, vol.Range(min=20, max=100)
        ),
    }
)

SERVICE_SET_CHARGE_MODE = "set_charge_mode"
SERVICE_SET_CHARGE_MODE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DEVICE_ID): _single_device_id,
        vol.Required(CONF_CHARGE_MODE): vol.In(["manual", "timer"]),
    }
)

SERVICE_SET_TARGET_SOC = "set_target_soc"
SERVICE_SET_TARGET_SOC_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DEVICE_ID): _single_device_id,
        vol.Required(CONF_TARGET_SOC): vol.All(
            cv.positive_int, vol.Range(min=20, max=100)
        ),
    }
)

SERVICE_TEST_CLIMATISATION_WRITE = "test_climatisation_write"
SERVICE_TEST_CLIMATISATION_WRITE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DEVICE_ID): _single_device_id,
        vol.Required("setting"): vol.In(
            [
                "targetTemperature",
                "climatizationAtUnlock",
                "windowHeatingEnabled",
                "zoneFrontLeftEnabled",
                "zoneFrontRightEnabled",
                "zoneRearLeftEnabled",
                "zoneRearRightEnabled",
            ]
        ),
        # A flag for the on/off settings, a number for the target temperature.
        vol.Required("value"): vol.Any(bool, vol.Coerce(float)),
        vol.Required("variant"): vol.In(
            [
                "full",
                "without_window_heating",
                "single_field",
                "full_json",
                "app_dto",
                "app_full",
            ]
        ),
        vol.Optional("method", default="PUT"): vol.In(["PUT", "POST"]),
    }
)

_WEEKDAYS = [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]

SERVICE_CREATE_CLIMATISATION_TIMER = "create_climatisation_timer"
SERVICE_CREATE_CLIMATISATION_TIMER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DEVICE_ID): _single_device_id,
        # The same shape the payload builder accepts: HH:MM, 00:00 to 23:59.
        vol.Required("time"): vol.All(
            cv.string, vol.Match(r"^\s*([01]?\d|2[0-3]):[0-5]\d\s*$")
        ),
        vol.Required("days"): vol.All(cv.ensure_list, [vol.In(_WEEKDAYS)]),
        vol.Optional("repeat", default=True): cv.boolean,
        vol.Optional("enabled", default=True): cv.boolean,
    }
)

SERVICE_SET_CLIMATISATION_TIMER_ENABLED = "set_climatisation_timer_enabled"
SERVICE_SET_CLIMATISATION_TIMER_ENABLED_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DEVICE_ID): _single_device_id,
        vol.Required("timer_id"): cv.positive_int,
        vol.Required("enabled"): cv.boolean,
    }
)

SERVICE_DELETE_CLIMATISATION_TIMER = "delete_climatisation_timer"
SERVICE_DELETE_CLIMATISATION_TIMER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DEVICE_ID): _single_device_id,
        vol.Required("timer_id"): cv.positive_int,
    }
)

SERVICE_START_ENGINE = "start_engine"
SERVICE_START_ENGINE_SCHEMA = vol.Schema(
    {vol.Required(CONF_DEVICE_ID): _single_device_id}
)

SERVICE_STOP_ENGINE = "stop_engine"
SERVICE_STOP_ENGINE_SCHEMA = vol.Schema(
    {vol.Required(CONF_DEVICE_ID): _single_device_id}
)

SERVICE_REFRESH_CLOUD_DATA = "refresh_cloud_data"


class AudiAccount(AudiConnectObserver):
    """Account wrapper that owns the Audi API client and discovered vehicles."""

    def __init__(self, hass: HomeAssistant, config_entry: Any) -> None:
        self.hass = hass
        self.config_entry = config_entry
        self._pending_refreshes = 0
        self.config_vehicles: list[VehicleData] = []
        self._known_vehicle_vins: set[str] = set()
        self._refresh_callback: Callable[[], Any] | None = None

        session = async_get_clientsession(self.hass)
        excluded_vins = [
            vin.strip().lower()
            for vin in self.config_entry.options.get(
                CONF_FILTER_VINS, self.config_entry.data.get(CONF_FILTER_VINS, "")
            ).split(",")
            if vin.strip()
        ]

        self.connection = AudiConnectAccount(
            session=session,
            country=self.config_entry.data.get(CONF_REGION),
            spin=self.config_entry.data.get(CONF_SPIN),
            api_level=self.config_entry.data.get(CONF_API_LEVEL, DEFAULT_API_LEVEL),
            excluded_vins=excluded_vins,
            refresh_token=self.config_entry.data.get(CONF_REFRESH_TOKEN),
            username=self.config_entry.data.get(CONF_USERNAME),
            password=self.config_entry.data.get(CONF_PASSWORD),
            raw_logging=(
                "off"
                if not self.config_entry.options.get(CONF_LOG_RAW_RESPONSES, False)
                else "full"
                if self.config_entry.options.get(CONF_LOG_RAW_UNREDACTED, False)
                else "redacted"
            ),
        )
        self.connection.add_observer(self)
        self.connection.set_confirmation_callback(self._confirmation_done)
        self.connection.set_refresh_token_listener(self._persist_refresh_token)

    async def _confirmation_done(self, vin: str, action: str, outcome: str) -> None:
        """A command's confirmation ended: read the car's state again.

        Whatever the outcome, the entities then show what the car reports, which
        also replaces a value assumed when the command was accepted.
        """
        _LOGGER.debug(
            "Confirmation of %s for %s ended: %s", action, mask_vins(vin), outcome
        )
        if self._refresh_callback:
            await self._refresh_callback()

    def set_refresh_callback(self, callback: Callable[[], Any]) -> None:
        self._refresh_callback = callback

    def _persist_refresh_token(self, refresh_token: str) -> None:
        """Persist a rotated IDK refresh token back to the config entry."""
        if self.config_entry.data.get(CONF_REFRESH_TOKEN) == refresh_token:
            return
        self.hass.config_entries.async_update_entry(
            self.config_entry,
            data={**self.config_entry.data, CONF_REFRESH_TOKEN: refresh_token},
        )

    def _build_vehicle_data(self, vehicle: Any) -> VehicleData:
        cfg_vehicle = VehicleData(self.config_entry)
        cfg_vehicle.vehicle = vehicle
        return cfg_vehicle

    async def async_refresh_data(self) -> list[VehicleData]:
        """Refresh cloud data and update discovered vehicles."""
        _LOGGER.debug("Starting refresh cloud data...")
        try:
            updated = await self.connection.update(None)
        except AudiAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        if not updated:
            _LOGGER.warning("Failed refresh cloud data")
            raise RuntimeError("Failed refresh cloud data")

        if getattr(self.connection, "vehicle_list_changed", False) is True:
            # The entities are created at setup; a reload makes them again for the
            # cars the account has now. Cleared first so it is scheduled once.
            self.connection.vehicle_list_changed = False
            self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)

        known = {
            vehicle.vehicle.vin.lower(): vehicle
            for vehicle in self.config_vehicles
            if vehicle.vehicle and vehicle.vehicle.vin
        }
        for vehicle in self.connection.vehicles:
            vin = vehicle.vin.lower()
            if vin in known:
                continue
            self._known_vehicle_vins.add(vin)
            self.config_vehicles.append(self._build_vehicle_data(vehicle))

        _LOGGER.debug("Successfully refreshed cloud data")
        return self.config_vehicles

    async def execute_vehicle_action(self, vin: str, service: ServiceCall) -> None:
        """Execute a vehicle action by VIN."""
        vin = vin.lower()
        action = service.data.get(CONF_ACTION).lower()

        if action == "lock":
            result = await self.connection.set_vehicle_lock(vin, True)
            self._raise_on_failed_command(result, action)
        elif action == "unlock":
            result = await self.connection.set_vehicle_lock(vin, False)
            self._raise_on_failed_command(result, action)
        elif action == "start_climatisation":
            # Existing HA scripts/automations still call this action; route
            # them to the supported start with car-stored settings instead
            # of the permanently disabled legacy start command.
            result = await self.connection.start_climate_control(vin)
            self._raise_on_failed_command(result, action)
        elif action == "stop_climatisation":
            result = await self.connection.set_vehicle_climatisation(vin, False)
            self._raise_on_failed_command(result, action)
        elif action == "start_charger":
            await self._charger_action(vin, action, True, False)
        elif action == "start_timed_charger":
            await self._charger_action(vin, action, True, True)
        elif action == "stop_charger":
            await self._charger_action(vin, action, False, False)
        elif action == "start_preheater":
            _LOGGER.warning(
                'The "Start Preheater (Legacy)" action is deprecated and will be removed in a future release. '
                'Please use the "Start Auxiliary Heating" service instead.'
            )
            result = await self.connection.set_vehicle_pre_heater(vin, True)
            self._raise_on_failed_command(result, action)
        elif action == "stop_preheater":
            result = await self.connection.set_vehicle_pre_heater(vin, False)
            self._raise_on_failed_command(result, action)
        elif action == "start_window_heating":
            result = await self.connection.set_vehicle_window_heating(vin, True)
            self._raise_on_failed_command(result, action)
        elif action == "stop_window_heating":
            result = await self.connection.set_vehicle_window_heating(vin, False)
            self._raise_on_failed_command(result, action)
        else:
            raise command_error("unknown_action", action=action)

    @staticmethod
    def _raise_on_failed_command(result: Any, action: str) -> None:
        """Do not return HA service success when the connection returned False."""
        if result is False:
            raise command_error("command_failed", action=action.replace("_", " "))

    async def _charger_action(
        self, vin: str, action: str, start: bool, timer: bool
    ) -> None:
        """Run a charger action and raise when it did not take.

        set_battery_charger logs its exceptions and returns None rather than
        propagating, so a charger command that never reached the car still
        answered 200 to whoever called the service. Anything driving a Start or
        Stop button needs to be able to tell the difference.
        """
        if not await self.connection.set_battery_charger(vin, start, timer):
            raise command_error(
                "command_failed_for_vin", action=action.replace("_", " "), vin=vin
            )

    async def start_climate_control(self, vin: str, service: ServiceCall) -> None:
        """Start climate control for a vehicle by VIN."""
        # Pass the fields through as supplied, without substituting defaults, so
        # the service layer can tell "the caller wants everything left alone"
        # apart from "the caller explicitly asked for all of it off".
        result = await self.connection.start_climate_control(
            vin.lower(),
            service.data.get(CONF_CLIMATE_TEMP_F),
            service.data.get(CONF_CLIMATE_TEMP_C),
            service.data.get(CONF_CLIMATE_GLASS),
            service.data.get(CONF_CLIMATE_SEAT_FL),
            service.data.get(CONF_CLIMATE_SEAT_FR),
            service.data.get(CONF_CLIMATE_SEAT_RL),
            service.data.get(CONF_CLIMATE_SEAT_RR),
            service.data.get(CONF_CLIMATE_AT_UNLOCK),
            service.data.get(CONF_CLIMATE_MODE),
        )
        self._raise_on_failed_command(result, "start_climate_control")

    async def start_auxiliary_heating(self, vin: str, service: ServiceCall) -> None:
        """Start auxiliary heating for a vehicle by VIN."""
        result = await self.connection.set_vehicle_pre_heater(
            vin=vin.lower(),
            activate=True,
            duration=service.data.get(CONF_DURATION),
        )
        self._raise_on_failed_command(result, "start_auxiliary_heating")

    async def set_location_charge_target(self, vin: str, service: ServiceCall) -> None:
        """Set a location profile's target SoC, the value that governs charging
        at that place. Omit profile_id to target where the car is parked now."""
        if not await self.connection.set_location_charge_target(
            vin.lower(),
            service.data.get(CONF_PROFILE_ID),
            service.data.get(CONF_TARGET_SOC),
        ):
            raise command_error("location_charge_target_failed", vin=vin)

    async def set_charge_mode(self, vin: str, service: ServiceCall) -> None:
        """Set which mode the car charges in, without starting or stopping one."""
        result = await self.connection.set_charge_mode(
            vin.lower(),
            service.data.get(CONF_CHARGE_MODE),
        )
        self._raise_on_failed_command(result, "set_charge_mode")

    async def set_target_soc(self, vin: str, service: ServiceCall) -> None:
        """Set target state of charge for a vehicle by VIN."""
        result = await self.connection.set_target_state_of_charge(
            vin.lower(),
            service.data.get(CONF_TARGET_SOC),
        )
        self._raise_on_failed_command(result, "set_target_soc")

    async def create_climatisation_timer(self, vin: str, service: ServiceCall) -> None:
        """Create a climatisation timer at a local time on the chosen days."""
        try:
            result = await self.connection.create_climatisation_timer(
                vin.lower(),
                service.data["time"],
                service.data["days"],
                service.data["repeat"],
                service.data["enabled"],
            )
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        self._raise_on_failed_command(result, "create_climatisation_timer")

    async def set_climatisation_timer_enabled(
        self, vin: str, service: ServiceCall
    ) -> None:
        try:
            result = await self.connection.set_climatisation_timer_enabled(
                vin.lower(), service.data["timer_id"], service.data["enabled"]
            )
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        self._raise_on_failed_command(result, "set_climatisation_timer_enabled")

    async def delete_climatisation_timer(self, vin: str, service: ServiceCall) -> None:
        result = await self.connection.delete_climatisation_timer(
            vin.lower(), service.data["timer_id"]
        )
        self._raise_on_failed_command(result, "delete_climatisation_timer")

    async def test_climatisation_write(self, vin: str, service: ServiceCall) -> None:
        """Write one climatisation setting with a chosen body, to find what the car takes."""
        setting, value = service.data["setting"], service.data["value"]
        if (setting == "targetTemperature") == isinstance(value, bool):
            raise command_error("climatisation_setting_invalid")
        result = await self.connection.set_climatisation_setting(
            vin.lower(),
            setting,
            value,
            service.data["variant"],
            service.data["method"],
        )
        self._raise_on_failed_command(result, "test_climatisation_write")

    def _require_remote_engine_support(self, vin: str) -> None:
        """Check direct-service calls as well as buttons; never infer capability."""
        for config_vehicle in self.config_vehicles:
            vehicle = config_vehicle.vehicle
            if (
                vehicle is not None
                and vehicle.vin.lower() == vin.lower()
                and engine_start_stop_supported(vehicle)
            ):
                return
        raise command_error("engine_control_not_verified")

    async def start_engine(self, vin: str) -> None:
        """Start only when the vehicle explicitly reports remote-start support."""
        self._require_remote_engine_support(vin)
        if not await self.connection.start_engine(vin.lower()):
            raise command_error("engine_start_failed")

    async def stop_engine(self, vin: str) -> None:
        """Stop only when the vehicle explicitly reports remote-start support."""
        self._require_remote_engine_support(vin)
        if not await self.connection.stop_engine(vin.lower()):
            raise command_error("engine_stop_failed")

    async def handle_notification(self, vin: str, action: str) -> None:
        """Schedule the follow-up refresh and return at once.

        The wait before the refresh and the refresh itself can take minutes. They
        used to run inside the service or entity call, which kept the call (and
        every other command queued behind PARALLEL_UPDATES) blocked. As a
        background task of the config entry it is also cancelled on unload.
        """
        self._pending_refreshes += 1
        self.config_entry.async_create_background_task(
            self.hass,
            self._refresh_after_action(vin, action),
            name=f"{DOMAIN} refresh after {action}",
        )

    @property
    def refresh_pending(self) -> bool:
        """True while a follow-up refresh scheduled by a command has not run yet."""
        return self._pending_refreshes > 0

    async def _refresh_after_action(self, vin: str, action: str) -> None:
        try:
            try:
                await self._handle_notification(vin, action)
            finally:
                self._pending_refreshes -= 1
        except asyncio.CancelledError:
            raise
        except Exception as ex:  # noqa: BLE001 - a refresh must never go unnoticed
            _LOGGER.warning(
                "Cloud refresh failed after %s for %s: %s",
                action,
                mask_vins(vin),
                ex,
            )

    async def _handle_notification(self, vin: str, action: str) -> None:
        if self.config_entry.options.get(CONF_REFRESH_AFTER_ACTION, False):
            await self._refresh_vehicle_data(vin)
        else:
            update_sleep = self.config_entry.options.get(
                CONF_UPDATE_SLEEP, UPDATE_SLEEP
            )
            _LOGGER.debug("Sleeping %s seconds before cloud data refresh", update_sleep)
            await asyncio.sleep(update_sleep)
            if self._refresh_callback:
                await self._refresh_callback()

    async def refresh_vehicle_data(self, vin: str) -> bool | str:
        """Refresh data for a specific vehicle by VIN.

        True when the request went out, ``"disabled"`` when the car has no such
        service, False when it failed.
        """
        return await self._refresh_vehicle_data(vin.lower())

    async def _refresh_vehicle_data(self, vin: str) -> bool | str:
        redacted_vin = "*" * (len(vin) - 4) + vin[-4:]
        result = await self.connection.refresh_vehicle_data(vin)

        if result is True:
            self.hass.bus.async_fire(
                f"{DOMAIN}_{REFRESH_VEHICLE_DATA_COMPLETED_EVENT}",
                {"vin": redacted_vin},
            )
        elif result != "disabled":
            self.hass.bus.async_fire(
                f"{DOMAIN}_{REFRESH_VEHICLE_DATA_FAILED_EVENT}", {"vin": redacted_vin}
            )

        update_sleep = self.config_entry.options.get(CONF_UPDATE_SLEEP, UPDATE_SLEEP)
        _LOGGER.debug("Sleeping %s seconds before cloud data refresh", update_sleep)
        await asyncio.sleep(update_sleep)
        if self._refresh_callback:
            await self._refresh_callback()
        return result


__all__ = [
    "SERVICE_EXECUTE_VEHICLE_ACTION",
    "SERVICE_EXECUTE_VEHICLE_ACTION_SCHEMA",
    "SERVICE_REFRESH_CLOUD_DATA",
    "SERVICE_PROBE_API",
    "SERVICE_PROBE_API_SCHEMA",
    "SERVICE_REFRESH_VEHICLE_DATA",
    "SERVICE_REFRESH_VEHICLE_DATA_SCHEMA",
    "SERVICE_SET_CHARGE_MODE",
    "SERVICE_SET_LOCATION_CHARGE_TARGET",
    "SERVICE_SET_LOCATION_CHARGE_TARGET_SCHEMA",
    "SERVICE_SET_CHARGE_MODE_SCHEMA",
    "SERVICE_SET_TARGET_SOC",
    "SERVICE_SET_TARGET_SOC_SCHEMA",
    "SERVICE_START_AUXILIARY_HEATING",
    "SERVICE_START_AUXILIARY_HEATING_SCHEMA",
    "SERVICE_START_CLIMATE_CONTROL",
    "SERVICE_START_CLIMATE_CONTROL_SCHEMA",
    "SERVICE_START_ENGINE",
    "SERVICE_START_ENGINE_SCHEMA",
    "SERVICE_TEST_CLIMATISATION_WRITE",
    "SERVICE_TEST_CLIMATISATION_WRITE_SCHEMA",
    "SERVICE_CREATE_CLIMATISATION_TIMER",
    "SERVICE_CREATE_CLIMATISATION_TIMER_SCHEMA",
    "SERVICE_SET_CLIMATISATION_TIMER_ENABLED",
    "SERVICE_SET_CLIMATISATION_TIMER_ENABLED_SCHEMA",
    "SERVICE_DELETE_CLIMATISATION_TIMER",
    "SERVICE_DELETE_CLIMATISATION_TIMER_SCHEMA",
    "SERVICE_STOP_ENGINE",
    "SERVICE_STOP_ENGINE_SCHEMA",
    "AudiAccount",
]
