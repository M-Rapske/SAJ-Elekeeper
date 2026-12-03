from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Mapping
from datetime import timedelta
import logging
from typing import Any, Final, TypeVar

import httpx

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    ElekeeperApiError,
    ElekeeperAuthenticationError,
    ElekeeperInvalidResponseError,
    ElekeeperV2Client,
    async_authenticate_v2,
    async_create_client,
    async_post_v2,
)
from .const import (
    CONF_PLANT_NAME,
    CONF_PLANT_UID,
    CONF_REGION,
    CONF_SCAN_INTERVAL_MINUTES,
    DEFAULT_REGION,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL_MINUTES,
    MIN_SCAN_INTERVAL_MINUTES,
)
from .models import (
    ElekeeperDevice,
    ElekeeperPlantData,
    ElekeeperPlantInfo,
    is_smart_plug,
)

_LOGGER = logging.getLogger(__name__)
_AUTH_STATUS_CODES: Final = {401, 403}
_LOGIN_REQUIRED_API_CODE: Final = 10002
_PLANT_CAPABILITY_V3_PATH: Final = "/api/v2/monitor/plant/getPlantCapabilityV3"
_PLANT_ENERGY_FLOW_V2_PATH: Final = (
    "/api/v2/monitor/plantHome/getDeviceEnergyFlowDiagram"
)
_PLANT_ENERGY_STATISTICS_V2_PATH: Final = (
    "/api/v2/monitor/plantHome/getPlantEnergyStatistics"
)
_SMART_DEVICE_LIST_PATH: Final = "/api/v2/monitor/plantDevice/listSmartDeviceForWeb"
_PLANT_DEVICE_LIST_PATH: Final = "/api/v2/monitor/plantDevice/listForWeb"
_T = TypeVar("_T")


def _device_discovery_rows(
    source: Mapping[str, Any] | list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    rows = source.get("list") if isinstance(source, Mapping) else source
    if not isinstance(rows, list):
        return []

    summary: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        serial = row.get("deviceSn") or row.get("batterySn")
        summary.append(
            {
                "serial_suffix": str(serial)[-6:] if serial else None,
                "model": row.get("deviceModel") or row.get("smartDeviceTypeName"),
                "device_type": row.get("deviceType") or row.get("smartDeviceType"),
                "field_names": sorted(row),
            }
        )
    return summary


def _is_login_required_error(error: ElekeeperApiError) -> bool:
    error_code = getattr(error, "code", getattr(error, "error_code", None))
    return str(error_code) == str(_LOGIN_REQUIRED_API_CODE) or (
        f"Elekeeper API error {_LOGIN_REQUIRED_API_CODE}:" in str(error)
    )


def _get_scan_interval(entry: ConfigEntry) -> timedelta:
    try:
        minutes = int(entry.options.get(CONF_SCAN_INTERVAL_MINUTES))
    except (TypeError, ValueError):
        return DEFAULT_SCAN_INTERVAL
    minutes = min(max(minutes, MIN_SCAN_INTERVAL_MINUTES), MAX_SCAN_INTERVAL_MINUTES)
    return timedelta(minutes=minutes)


class ElekeeperDataUpdateCoordinator(DataUpdateCoordinator[ElekeeperPlantData]):

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=_get_scan_interval(entry),
            always_update=False,
        )
        self.config_entry = entry
        self._client: ElekeeperV2Client | None = None
        self._org_code: str | None = None
        self.last_optional_errors: dict[str, str] = {}
        self.device_discovery: dict[str, list[dict[str, Any]]] = {}

    async def _async_setup(self) -> None:
        self._client = await async_create_client(
            self.hass,
            region=self.config_entry.data.get(CONF_REGION, DEFAULT_REGION),
        )
        try:
            await self._async_authenticate()
        except UpdateFailed as err:
            _LOGGER.debug("Elekeeper login response was invalid; retrying once: %s", err)
            await asyncio.sleep(2)
            await self._async_authenticate()

    async def _async_authenticate(self) -> None:
        if self._client is None:
            self._client = await async_create_client(
                self.hass,
                region=self.config_entry.data.get(CONF_REGION, DEFAULT_REGION),
            )
        try:
            await async_authenticate_v2(
                self._client,
                self.config_entry.data[CONF_USERNAME],
                self.config_entry.data[CONF_PASSWORD],
            )
            self._org_code = self._client.org_code
        except ElekeeperAuthenticationError as err:
            raise ConfigEntryAuthFailed("Elekeeper rejected the credentials") from err
        except ElekeeperApiError as err:
            raise UpdateFailed(f"Unable to authenticate with Elekeeper: {err}") from err
        except (ElekeeperInvalidResponseError, httpx.HTTPError, ValueError) as err:
            raise UpdateFailed(f"Unable to authenticate with Elekeeper: {err}") from err

    async def _async_update_data(self) -> ElekeeperPlantData:
        try:
            return await self._async_fetch_data()
        except ElekeeperAuthenticationError:
            pass
        except ElekeeperApiError as err:
            if not _is_login_required_error(err):
                raise UpdateFailed(f"Error communicating with Elekeeper: {err}") from err
        except httpx.HTTPStatusError as err:
            if err.response.status_code not in _AUTH_STATUS_CODES:
                raise UpdateFailed(f"Error communicating with Elekeeper: {err}") from err
        except (ElekeeperInvalidResponseError, ValueError) as err:
            _LOGGER.debug("Elekeeper returned an invalid response; retrying once: %s", err)
        except httpx.HTTPError as err:
            raise UpdateFailed(f"Error communicating with Elekeeper: {err}") from err

        await self._async_authenticate()
        try:
            return await self._async_fetch_data()
        except (
            ElekeeperInvalidResponseError,
            ElekeeperApiError,
            httpx.HTTPError,
            ValueError,
        ) as err:
            raise UpdateFailed(f"Error communicating with Elekeeper: {err}") from err

    async def _async_fetch_data(self) -> ElekeeperPlantData:
        if self._client is None:
            raise RuntimeError("Elekeeper client was not initialized")

        self.last_optional_errors = {}
        plant_uid = self.config_entry.data[CONF_PLANT_UID]
        capability = await async_post_v2(
            self._client,
            _PLANT_CAPABILITY_V3_PATH,
            {"plantUid": plant_uid},
            org_code=self._org_code,
        )
        capability_data = (
            (capability.get("plantCapability") or capability)
            if isinstance(capability, Mapping)
            else None
        )
        selected_device = (
            capability_data.get("selectedSn")
            if isinstance(capability_data, Mapping)
            else None
        )
        if not isinstance(selected_device, Mapping) and isinstance(
            capability_data, Mapping
        ):
            sn_list = capability_data.get("snList")
            if isinstance(sn_list, list):
                selected_device = next(
                    (item for item in sn_list if isinstance(item, Mapping)),
                    None,
                )
        flow_request: dict[str, Any] = {"plantUid": plant_uid}
        statistics_request: dict[str, Any] = {"plantUid": plant_uid}
        if isinstance(selected_device, Mapping):
            selected_sn = selected_device.get("sn")
            selected_sn_type = selected_device.get("snType")
            if selected_sn is not None:
                flow_request["sn"] = selected_sn
                statistics_request["sn"] = selected_sn
            if selected_sn_type is not None:
                flow_request["snType"] = selected_sn_type
                statistics_request["snType"] = selected_sn_type
            sub_inverter_sn = selected_device.get("subInverterSn")
            if sub_inverter_sn is not None:
                flow_request["subInverterSn"] = sub_inverter_sn
        device_sn = (
            str(selected_device["sn"])
            if isinstance(selected_device, Mapping)
            and selected_device.get("sn") not in (None, "")
            else None
        )

        v2_flow = await async_post_v2(
            self._client,
            _PLANT_ENERGY_FLOW_V2_PATH,
            flow_request,
            org_code=self._org_code,
        )
        v2_statistics = await async_post_v2(
            self._client,
            _PLANT_ENERGY_STATISTICS_V2_PATH,
            statistics_request,
            org_code=self._org_code,
        )

        device_list = await self._optional_call(
            "plant_device_list_v2", self._async_fetch_v2_plant_devices(plant_uid)
        )
        smart_device_list = await self._optional_call(
            "smart_device_list", self._async_fetch_v2_smart_devices(plant_uid)
        )
        self.device_discovery = {
            "v2_devices": _device_discovery_rows(
                device_list if isinstance(device_list, list) else []
            ),
            "v2_smart_devices": _device_discovery_rows(
                smart_device_list if isinstance(smart_device_list, list) else []
            ),
        }
        _LOGGER.debug("Elekeeper device discovery: %s", self.device_discovery)
        devices = await self._async_build_devices(
            device_list if isinstance(device_list, list) else [],
            smart_device_list if isinstance(smart_device_list, list) else [],
        )

        return ElekeeperPlantData.from_api(
            plant_uid,
            ElekeeperPlantInfo(
                name=self.config_entry.data.get(CONF_PLANT_NAME, plant_uid),
                primary_device_sn=device_sn,
            ),
            None,
            None,
            None,
            None,
            devices,
            v2_statistics=(
                v2_statistics if isinstance(v2_statistics, Mapping) else None
            ),
            v2_flow=v2_flow if isinstance(v2_flow, Mapping) else None,
        )

    async def _optional_call(
        self, name: str, request: Awaitable[_T] | None
    ) -> _T | None:
        if request is None:
            return None
        try:
            return await request
        except (
            ElekeeperAuthenticationError,
            ElekeeperInvalidResponseError,
            ElekeeperApiError,
            httpx.HTTPError,
            ValueError,
        ) as err:
            self.last_optional_errors[name] = str(err)
            _LOGGER.debug("Elekeeper optional endpoint %s failed: %s", name, err)
            return None

    async def _async_fetch_v2_smart_devices(
        self, plant_uid: str
    ) -> list[dict[str, Any]]:
        if self._client is None:
            return []
        response = await async_post_v2(
            self._client,
            _SMART_DEVICE_LIST_PATH,
            {"plantUid": plant_uid},
            org_code=self._org_code,
        )
        devices = response.get("smartDeviceList")
        if not isinstance(devices, list):
            return []
        return [device for device in devices if isinstance(device, dict)]

    async def _async_fetch_v2_plant_devices(
        self, plant_uid: str
    ) -> list[dict[str, Any]]:
        if self._client is None:
            return []
        response = await async_post_v2(
            self._client,
            _PLANT_DEVICE_LIST_PATH,
            {"plantUid": plant_uid, "pageNo": 1, "pageSize": 100},
            org_code=self._org_code,
        )
        devices = next(
            (
                response.get(key)
                for key in ("list", "deviceList", "records")
                if isinstance(response.get(key), list)
            ),
            [],
        )
        return [device for device in devices if isinstance(device, dict)]

    async def _async_build_devices(
        self,
        device_list: list[dict[str, Any]],
        smart_device_list: list[dict[str, Any]],
    ) -> tuple[ElekeeperDevice, ...]:

        raw_devices: dict[str, dict[str, Any]] = {}
        for row in [*device_list, *smart_device_list]:
            if is_smart_plug(row):
                continue
            serial = row.get("deviceSn") or row.get("batterySn") or row.get("sn")
            if serial:
                raw_devices.setdefault(str(serial), {}).update(row)

        devices: list[ElekeeperDevice] = []
        for raw in raw_devices.values():
            device = ElekeeperDevice.from_raw(raw)
            if device is not None:
                devices.append(device)

        return tuple(devices)

    async def async_close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
