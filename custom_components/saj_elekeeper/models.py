from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

ScalarValue = str | int | float | bool

_SENSITIVE_KEY_PARTS = frozenset(
    {"token", "password", "secret", "authorization", "credential"}
)
_IDENTITY_KEYS = frozenset(
    {
        "plantUid",
        "deviceSn",
        "batterySn",
        "deviceName",
        "deviceModel",
        "batteryModel",
        "deviceType",
        "deviceTypeName",
        "smartDeviceType",
        "smartDeviceTypeName",
    }
)
_KNOWN_PLANT_KEYS = frozenset(
    {
        "dataTime",
        "updateDate",
        "userModeName",
        "powerNow",
        "todayPvEnergy",
        "todayLoadEnergy",
        "todayBuyEnergy",
        "todaySellEnergy",
        "todayBatChgEnergy",
        "todayBatDischgEnergy",
        "totalPvEnergy",
        "totalLoadEnergy",
        "totalBuyEnergy",
        "totalSellEnergy",
        "totalBatChgEnergy",
        "totalBatDischgEnergy",
        "totalPvPower",
        "solarPower",
        "totalLoadPowerwatt",
        "sysGridPowerwatt",
        "gridDirection",
        "batteryDirection",
        "selfUsePower",
        "batEnergyPercent",
        "batSohPercent",
        "batPower",
        "batVoltage",
        "batCurrent",
        "batTemperature",
        "todayBatDisEnergy",
        "batteryWorkTime",
    }
)
_KNOWN_DEVICE_KEYS = _KNOWN_PLANT_KEYS | frozenset(
    {
        "deviceStatus",
        "deviceStatusName",
        "runningState",
        "onlineStatusName",
        "chargingStatus",
        "chargingStatusName",
        "chargepileStatusName",
        "invTemp",
        "temperature",
        "todayAlarmNum",
        "alarmCount",
        "todayEnergy",
        "todayChargeEnergy",
        "chargeEnergyToday",
        "totalEnergy",
        "totalChargeEnergy",
        "chargeEnergy",
        "chargePower",
        "chargingPower",
        "outputPower",
        "devicePower",
    }
)


def _as_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_str(value: Any) -> str | None:
    if value is None or value == "":
        return None
    return str(value)


def _first_value(data: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        value = data.get(key)
        if value is not None and value != "":
            return value
    return None


def _first_not_none(*values: Any) -> Any:
    return next((value for value in values if value is not None), None)


def _v2_energy_statistics(data: Mapping[str, Any] | None) -> dict[str, float | None]:
    entries = data.get("energyDataList") if isinstance(data, Mapping) else None
    if not isinstance(entries, list):
        return {}

    by_type = {
        str(entry.get("dataType") or entry.get("energyType")): entry
        for entry in entries
        if isinstance(entry, Mapping)
        and (entry.get("dataType") or entry.get("energyType"))
    }

    def value(data_type: str, field: str) -> float | None:
        entry = by_type.get(data_type)
        return _as_float(entry.get(field)) if entry else None

    return {
        "today_pv_energy_kwh": value("PV_ENERGY", "energy1Today"),
        "total_pv_energy_kwh": value("PV_ENERGY", "energy1Total"),
        "today_load_energy_kwh": value("LOAD_ENERGY", "energy1Today"),
        "total_load_energy_kwh": value("LOAD_ENERGY", "energy1Total"),
        "today_grid_import_kwh": value("BUY_AND_SELL", "energy1Today"),
        "total_grid_import_kwh": value("BUY_AND_SELL", "energy1Total"),
        "today_grid_export_kwh": value("BUY_AND_SELL", "energy2Today"),
        "total_grid_export_kwh": value("BUY_AND_SELL", "energy2Total"),
        "today_battery_charge_kwh": value("CHARGE_AND_DISCHARGE", "energy1Today"),
        "total_battery_charge_kwh": value("CHARGE_AND_DISCHARGE", "energy1Total"),
        "today_battery_discharge_kwh": value(
            "CHARGE_AND_DISCHARGE", "energy2Today"
        ),
        "total_battery_discharge_kwh": value(
            "CHARGE_AND_DISCHARGE", "energy2Total"
        ),
    }


def _scalar_values(
    raw_sources: Mapping[str, Mapping[str, Any]], known_keys: frozenset[str]
) -> dict[str, ScalarValue]:
    values: dict[str, ScalarValue] = {}
    for source, data in raw_sources.items():
        for key, value in data.items():
            normalized_key = key.casefold()
            if (
                key in known_keys
                or key in _IDENTITY_KEYS
                or any(part in normalized_key for part in _SENSITIVE_KEY_PARTS)
                or not isinstance(value, (str, int, float, bool))
            ):
                continue
            if isinstance(value, str) and len(value) > 255:
                continue
            values[f"{source}__{key}"] = value
    return values


def is_smart_plug(data: Mapping[str, Any]) -> bool:
    smart_device_type = data.get("smartDeviceType")
    if smart_device_type is not None:
        return str(smart_device_type) == "1"

    description = " ".join(
        str(data.get(key, ""))
        for key in (
            "smartDeviceTypeName",
            "deviceTypeName",
            "deviceModel",
            "batteryModel",
            "deviceName",
        )
    ).casefold().strip()
    return (
        "smart plug" in description
        or "smart socket" in description
        or description.startswith("sp16")
    )


def is_wallbox(data: Mapping[str, Any]) -> bool:
    if str(data.get("smartDeviceType")) == "6":
        return True
    description = " ".join(
        str(data.get(key, ""))
        for key in ("smartDeviceTypeName", "chargerType", "deviceModel")
    ).casefold()
    return "ev charger" in description or "wallbox" in description


@dataclass(frozen=True)
class ElekeeperPlantInfo:

    name: str | None = None
    primary_device_sn: str | None = None


@dataclass(frozen=True)
class ElekeeperDevice:

    serial: str
    name: str | None = None
    model: str | None = None
    kind: str | None = None
    status: str | None = None
    mode: str | None = None
    power_w: float | None = None
    charge_energy_kwh: float | None = None
    today_energy_kwh: float | None = None
    total_energy_kwh: float | None = None
    battery_soc_percent: float | None = None
    temperature_c: float | None = None
    today_alarm_count: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_raw(cls, data: Mapping[str, Any]) -> ElekeeperDevice | None:
        if is_smart_plug(data):
            return None
        serial = _first_value(data, "deviceSn", "batterySn", "sn")
        if serial is None:
            return None

        alarm_value = _first_value(data, "todayAlarmNum", "alarmCount")
        try:
            alarm_count = int(alarm_value) if alarm_value is not None else None
        except (TypeError, ValueError):
            alarm_count = None

        return cls(
            serial=str(serial),
            name=_as_str(_first_value(data, "deviceName", "batteryName")),
            model=_as_str(
                _first_value(
                    data,
                    "deviceModel",
                    "batteryModel",
                    "deviceTypeName",
                    "smartDeviceTypeName",
                    "chargerType",
                )
            ),
            kind=_as_str(
                _first_value(
                    data,
                    "deviceTypeName",
                    "smartDeviceTypeName",
                    "deviceType",
                    "batteryType",
                )
            ),
            status=_as_str(
                _first_value(
                    data,
                    "deviceStatusName",
                    "chargingStatusName",
                    "chargepileStatusName",
                    "onlineStatusName",
                    "deviceStatus",
                    "runningState",
                    "chargingStatus",
                )
            ),
            mode=_as_str(_first_value(data, "userModeName", "workModeName")),
            power_w=_as_float(
                _first_value(
                    data,
                    "solarPower",
                    "powerNow",
                    "power",
                    "chargePower",
                    "chargingPower",
                    "outputPower",
                    "devicePower",
                )
            ),
            charge_energy_kwh=_as_float(data.get("chargeEnergy")),
            today_energy_kwh=_as_float(
                _first_value(
                    data,
                    "todayEnergy",
                    "todayPvEnergy",
                    "todayChargeEnergy",
                    "chargeEnergyToday",
                )
            ),
            total_energy_kwh=_as_float(
                _first_value(data, "totalEnergy", "totalPvEnergy", "totalChargeEnergy")
            ),
            battery_soc_percent=_as_float(data.get("batEnergyPercent")),
            temperature_c=_as_float(_first_value(data, "invTemp", "temperature")),
            today_alarm_count=alarm_count,
            raw=dict(data),
        )

    @property
    def additional_values(self) -> dict[str, ScalarValue]:
        return _scalar_values({"api": self.raw}, _KNOWN_DEVICE_KEYS)

    @property
    def is_wallbox(self) -> bool:
        return is_wallbox(self.raw)


@dataclass(frozen=True)
class ElekeeperPlantData:

    uid: str
    name: str | None = None
    device_sn: str | None = None
    updated_at: str | None = None
    mode: str | None = None
    pv_power_w: float | None = None
    load_power_w: float | None = None
    grid_power_w: float | None = None
    grid_direction: str | None = None
    battery_power_w: float | None = None
    battery_direction: str | None = None
    battery_soc_percent: float | None = None
    battery_soh_percent: float | None = None
    battery_voltage_v: float | None = None
    battery_current_a: float | None = None
    battery_temperature_c: float | None = None
    self_use_power_w: float | None = None
    today_pv_energy_kwh: float | None = None
    today_load_energy_kwh: float | None = None
    today_grid_import_kwh: float | None = None
    today_grid_export_kwh: float | None = None
    today_battery_charge_kwh: float | None = None
    today_battery_discharge_kwh: float | None = None
    total_pv_energy_kwh: float | None = None
    total_load_energy_kwh: float | None = None
    total_grid_import_kwh: float | None = None
    total_grid_export_kwh: float | None = None
    total_battery_charge_kwh: float | None = None
    total_battery_discharge_kwh: float | None = None
    devices: tuple[ElekeeperDevice, ...] = ()
    raw: dict[str, Mapping[str, Any]] = field(default_factory=dict, repr=False)

    @classmethod
    def from_api(
        cls,
        plant_uid: str,
        plant_info: ElekeeperPlantInfo,
        statistics: Any | None,
        flow: Any | None,
        battery: Any | None,
        weather: Mapping[str, Any] | None,
        devices: tuple[ElekeeperDevice, ...],
        *,
        v2_statistics: Mapping[str, Any] | None = None,
        v2_flow: Mapping[str, Any] | None = None,
    ) -> ElekeeperPlantData:
        v2_energy = _v2_energy_statistics(v2_statistics)
        v2_flow = v2_flow or {}

        def flow_value(*keys: str) -> float | None:
            return _as_float(_first_value(v2_flow, *keys))

        def battery_value(*keys: str) -> float | None:
            value = flow_value(*keys)
            if value is not None:
                return value
            for device in devices:
                value = _as_float(_first_value(device.raw, *keys))
                if value is not None:
                    return value
            return None

        return cls(
            uid=plant_uid,
            name=plant_info.name,
            device_sn=plant_info.primary_device_sn,
            updated_at=_as_str(_first_value(v2_flow, "updateDate", "dataTime"))
            or (statistics.updated_at if statistics else None),
            mode=(battery.mode if battery else None)
            or _as_str(_first_value(v2_flow, "userModeName", "modeName"))
            or (statistics.mode if statistics else None),
            pv_power_w=_first_not_none(
                flow_value("totalPvPower", "solarPower"),
                flow.pv_power_w if flow else None,
                statistics.pv_power_w if statistics else None,
            ),
            load_power_w=_first_not_none(
                flow_value("totalLoadPowerwatt", "loadPower"),
                flow.load_power_w if flow else None,
            ),
            grid_power_w=_first_not_none(
                flow_value("sysGridPowerwatt", "gridPower"),
                flow.grid_power_w if flow else None,
            ),
            grid_direction=_as_str(
                _first_value(v2_flow, "gridDirectionName", "gridDirection")
            )
            or (flow.grid_direction if flow else None),
            battery_power_w=_first_not_none(
                flow_value("batPower", "batteryPower"),
                battery.power_w if battery else None,
            ),
            battery_direction=(battery.direction if battery else None)
            or _as_str(
                _first_value(v2_flow, "batteryDirectionName", "batteryDirection")
            )
            or (flow.battery_direction if flow else None),
            battery_soc_percent=_first_not_none(
                flow_value("batEnergyPercent", "batterySoc"),
                battery.soc_percent if battery else None,
            ),
            battery_soh_percent=_first_not_none(
                battery_value("batSohPercent", "batterySoh", "soh"),
                battery.soh_percent if battery else None,
            ),
            battery_voltage_v=_first_not_none(
                battery_value("batVoltage", "batteryVoltage"),
                battery.voltage_v if battery else None,
            ),
            battery_current_a=_first_not_none(
                battery_value("batCurrent", "batteryCurrent"),
                battery.current_a if battery else None,
            ),
            battery_temperature_c=_first_not_none(
                battery_value("batTemperature", "batteryTemperature"),
                battery.temperature if battery else None,
            ),
            self_use_power_w=_first_not_none(
                flow_value("selfUsePower", "selfUsePowerwatt", "selfConsumptionPower"),
                flow.self_use_power_w if flow else None,
            ),
            today_pv_energy_kwh=_first_not_none(
                v2_energy.get("today_pv_energy_kwh"),
                statistics.today_pv_energy_kwh if statistics else None,
            ),
            today_load_energy_kwh=_first_not_none(
                v2_energy.get("today_load_energy_kwh"),
                statistics.today_load_energy_kwh if statistics else None,
            ),
            today_grid_import_kwh=_first_not_none(
                v2_energy.get("today_grid_import_kwh"),
                statistics.today_grid_import_kwh if statistics else None,
            ),
            today_grid_export_kwh=_first_not_none(
                v2_energy.get("today_grid_export_kwh"),
                statistics.today_grid_export_kwh if statistics else None,
            ),
            today_battery_charge_kwh=_first_not_none(
                v2_energy.get("today_battery_charge_kwh"),
                statistics.today_battery_charge_kwh if statistics else None,
            ),
            today_battery_discharge_kwh=_first_not_none(
                v2_energy.get("today_battery_discharge_kwh"),
                statistics.today_battery_discharge_kwh if statistics else None,
            ),
            total_pv_energy_kwh=_first_not_none(
                v2_energy.get("total_pv_energy_kwh"),
                statistics.total_pv_energy_kwh if statistics else None,
            ),
            total_load_energy_kwh=_first_not_none(
                v2_energy.get("total_load_energy_kwh"),
                statistics.total_load_energy_kwh if statistics else None,
            ),
            total_grid_import_kwh=_first_not_none(
                v2_energy.get("total_grid_import_kwh"),
                statistics.total_grid_import_kwh if statistics else None,
            ),
            total_grid_export_kwh=_first_not_none(
                v2_energy.get("total_grid_export_kwh"),
                statistics.total_grid_export_kwh if statistics else None,
            ),
            total_battery_charge_kwh=_first_not_none(
                v2_energy.get("total_battery_charge_kwh"),
                statistics.total_battery_charge_kwh if statistics else None,
            ),
            total_battery_discharge_kwh=_first_not_none(
                v2_energy.get("total_battery_discharge_kwh"),
                statistics.total_battery_discharge_kwh if statistics else None,
            ),
            devices=devices,
            raw={
                "statistics": statistics.raw if statistics else {},
                "flow": flow.raw if flow else {},
                "v2_statistics": dict(v2_statistics or {}),
                "v2_flow": dict(v2_flow),
                "battery": battery.raw if battery else {},
                "weather": dict(weather or {}),
            },
        )

    @property
    def additional_values(self) -> dict[str, ScalarValue]:
        return _scalar_values(self.raw, _KNOWN_PLANT_KEYS)
