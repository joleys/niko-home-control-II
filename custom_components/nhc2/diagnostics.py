"""The diagnostics download.

People attach this file to public GitHub issues, so names are shortened, and secrets and
addresses are removed. UUIDs become numbered labels: the same UUID gets the same label
everywhere in the file, so the parts still fit together.
"""
from collections.abc import Iterable
import re
from typing import Any

from homeassistant.components.diagnostics import REDACTED
from homeassistant.const import CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry

from .const import CONF_VIDEO_DOOR_STATION_PASSWORD, DEFAULT_USERNAME, DOMAIN
from .data import Nhc2ConfigEntry
from .hobbytoken import HobbyToken
from .nhccoco.coco import CoCo
from .nhccoco.const import (
    DEVICE_DESCRIPTOR_UUID,
    MQTT_DATA_PARAMS,
    MQTT_DATA_PARAMS_DEVICES,
)
from .nhccoco.helpers import extract_versions

NAME_MASK = '*****'
NAME_LETTERS = 3
# "Emma" would still be readable as "Emm*****"
SHORT_NAME_LENGTH = 5
SHORT_NAME_LETTERS = 1

# Texts somebody typed: Name, LocationName, ButtonName01, OnText, ...
NAME_KEYS = re.compile(r'(name|text)\d*$|^title', re.IGNORECASE)
# Niko adds new keys now and then, so this is broader than what we know of
SECRET_KEYS = re.compile(
    r'macaddress|ipaddress|password|token|secret|serial|mail|phone|latitude|longitude|url$|householdid|playerid',
    re.IGNORECASE,
)
ID_KEYS = {'Uuid', 'Identifier', 'LocationId', 'device'}

UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', re.IGNORECASE)
ADDRESS = re.compile(
    r'\b(?:[0-9a-f]{2}[:-]){5,7}[0-9a-f]{2}\b'
    r'|(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])',
    re.IGNORECASE,
)


def mask_name(name: str) -> str:
    """Keep the start of a name, so that its owner still recognises the device."""
    name = name.strip()
    if not name:
        return name
    letters = SHORT_NAME_LETTERS if len(name) <= SHORT_NAME_LENGTH else NAME_LETTERS
    return name[:letters] + NAME_MASK


class Anonymizer:
    """Hides personal data, with the same label for the same UUID everywhere."""

    def __init__(self, device_uuids: Iterable[str]) -> None:
        self._labels: dict[str, str] = {}
        for number, uuid in enumerate(device_uuids, start=1):
            self._labels[str(uuid).lower()] = f'device-{number}'
        self._others = 0

    def _label(self, identifier: str) -> str:
        key = identifier.lower()
        if key not in self._labels:
            self._others += 1
            self._labels[key] = f'id-{self._others}'
        return self._labels[key]

    def _text(self, text: str) -> str:
        return ADDRESS.sub(REDACTED, UUID.sub(lambda match: self._label(match.group()), text))

    def _value(self, key: str, value: Any) -> Any:
        if isinstance(value, (dict, list)):
            # Also for a property definition: {"IpAddress": {"HasStatus": "true"}}
            return self.clean(value)
        if value in (None, ''):
            return value
        if SECRET_KEYS.search(key):
            return REDACTED
        if key in ID_KEYS:
            return self._text(value) if UUID.search(str(value)) else self._label(str(value))
        if NAME_KEYS.search(key):
            return mask_name(str(value))
        return self.clean(value)

    def clean(self, data: Any) -> Any:
        """Return a copy without personal data."""
        if isinstance(data, dict):
            return {self._text(str(key)): self._value(str(key), value) for key, value in data.items()}
        if isinstance(data, (list, tuple)):
            return [self.clean(item) for item in data]
        if isinstance(data, str):
            return self._text(data)
        return data


def _entry(entry: Nhc2ConfigEntry) -> dict[str, Any]:
    token = HobbyToken(entry.data[CONF_PASSWORD])
    return {
        'profile': 'hobby' if entry.data[CONF_USERNAME] == DEFAULT_USERNAME else 'touch',
        'port': entry.data.get(CONF_PORT),
        'token_expires': token.get_expiration_date().isoformat() if token.is_a_token() else None,
        'options': {key: value for key, value in entry.options.items() if key != CONF_VIDEO_DOOR_STATION_PASSWORD},
    }


def _controller(gateway: CoCo) -> dict[str, Any]:
    """Only the versions: the rest of the system info is about the installation."""
    try:
        coco_image, nhc_version = extract_versions(gateway.system_info)
    except (KeyError, TypeError):
        # Not received yet, or without versions
        coco_image = nhc_version = None
    return {'nhc_version': nhc_version, 'coco_image': coco_image}


def _device(gateway: CoCo, uuid: str, record: dict[str, Any]) -> dict[str, Any]:
    device = gateway.get_device(uuid) if record['status'] == 'supported' else None
    return {
        'device': uuid,
        **record,
        # The description is from the moment the devices list was received
        'now': None if device is None else {'online': device.is_online, 'properties': dict(device.properties)},
    }


def _only_device(messages: list[dict], uuid: str) -> list[dict]:
    """The messages about one device, without the other devices in them."""
    result = []
    for entry in messages:
        devices = [
            device
            for param in entry['message'].get(MQTT_DATA_PARAMS) or [] if param
            for device in param.get(MQTT_DATA_PARAMS_DEVICES) or []
            if device.get(DEVICE_DESCRIPTOR_UUID) == uuid
        ]
        if devices:
            message = {**entry['message'], MQTT_DATA_PARAMS: [{MQTT_DATA_PARAMS_DEVICES: devices}]}
            result.append({**entry, 'message': message})
    return result


def _only_device_streams(status: dict[str, Any] | None, uuid: str) -> dict[str, Any] | None:
    if status is None:
        return None
    return {
        **status,
        'streams': [stream for stream in status['streams'] if any(d['device'] == uuid for d in stream['devices'])],
        'devices': [device for device in status['devices'] if device['device'] == uuid],
    }


def _diagnostics(entry: Nhc2ConfigEntry, only_uuid: str | None = None) -> dict[str, Any]:
    gateway = entry.runtime_data.gateway
    records = gateway.device_records
    events, commands = gateway.activity.recent()
    streams = gateway.stream_status()
    # Number all devices, so a device has the same label in both downloads
    anonymizer = Anonymizer(records)

    if only_uuid is not None:
        records = {uuid: record for uuid, record in records.items() if uuid == only_uuid}
        events = _only_device(events, only_uuid)
        commands = _only_device(commands, only_uuid)
        streams = _only_device_streams(streams, only_uuid)

    return {
        'entry': _entry(entry),
        'controller': _controller(gateway),
        'connection': gateway.activity.connection(),
        **anonymizer.clean({
            'devices': [_device(gateway, uuid, record) for uuid, record in records.items()],
            'live_streams': streams,
            'recent_events': events,
            'recent_commands': commands,
        }),
    }


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: Nhc2ConfigEntry) -> dict[str, Any]:
    """Everything we know about a controller."""
    return _diagnostics(entry)


async def async_get_device_diagnostics(
        hass: HomeAssistant, entry: Nhc2ConfigEntry, device: DeviceEntry
) -> dict[str, Any]:
    """The same for one device, or everything when it is the controller itself."""
    if (DOMAIN, entry.data[CONF_USERNAME]) in device.identifiers:
        return _diagnostics(entry)
    uuid = next((identifier[1] for identifier in device.identifiers if identifier[0] == DOMAIN), '')
    return _diagnostics(entry, uuid)
