"""The controller link in device_info.

`via_device` is deprecated and stops working in Home Assistant 2027.8.0, and
the replacement is not a rename: `via_device` took the controller's
identifiers, `via_device_id` takes its device registry id.
"""
from custom_components.nhc2.hub import Nhc2Hub
from custom_components.nhc2.nhccoco.devices.device import CoCoDevice

HUB = Nhc2Hub('hobby', 'c0ffee1234')

# One entry as it arrives in a devices.list response.
DEVICE_PAYLOAD = {
    'Uuid': 'de305d54-75b4-431b-adb2-eb6b9e546014',
    'Type': 'action',
    'Technology': 'nikohomecontrol',
    'Model': 'light',
    'Identifier': 'lamp-keuken',
    'Name': 'Keuken',
    'Online': 'True',
    'Parameters': [{'LocationName': 'Keuken'}],
}


def make_device(**overrides) -> CoCoDevice:
    return CoCoDevice({**DEVICE_PAYLOAD, **overrides})


def test_device_info_links_to_the_controller_by_registry_id():
    assert make_device().device_info(HUB)['via_device_id'] == 'c0ffee1234'


def test_device_info_no_longer_emits_the_deprecated_key():
    """Passing both is rejected outright by the device registry."""
    assert 'via_device' not in make_device().device_info(HUB)


def test_device_info_still_identifies_the_device_by_its_own_uuid():
    """The link to the controller changed; the device's own identity must not."""
    info = make_device().device_info(HUB)

    assert info['identifiers'] == {('nhc2', 'de305d54-75b4-431b-adb2-eb6b9e546014')}
    assert info['name'] == 'Keuken'
    assert info['suggested_area'] == 'Keuken'


# Opt-in: prefix device names with their Niko location.
HUB_PREFIX = Nhc2Hub('hobby', 'c0ffee1234', True)


def test_device_name_is_unchanged_by_default():
    """Existing installations keep their names unless they turn the option on."""
    device = make_device(Name='Licht')

    assert HUB.prefix_location_in_device_name is False
    assert device.device_info(HUB)['name'] == 'Licht'


def test_device_name_gets_the_location_prefix_when_enabled():
    assert make_device(Name='Licht').device_info(HUB_PREFIX)['name'] == 'Keuken Licht'


def test_device_name_that_already_mentions_its_location_is_left_alone():
    """'Licht Keuken' or 'Keuken' must not become 'Keuken Licht Keuken'."""
    assert make_device(Name='Licht keuken').device_info(HUB_PREFIX)['name'] == 'Licht keuken'
    assert make_device(Name='Keuken').device_info(HUB_PREFIX)['name'] == 'Keuken'


def test_device_without_location_keeps_its_name():
    device = make_device(Name='Alles uit', Parameters=[])

    assert device.device_info(HUB_PREFIX)['name'] == 'Alles uit'


def test_blank_location_is_ignored():
    device = make_device(Name='Licht', Parameters=[{'LocationName': '  '}])

    assert device.device_info(HUB_PREFIX)['name'] == 'Licht'


def test_prefix_does_not_change_the_device_identity():
    """Renaming must not create a new device in the registry."""
    info = make_device(Name='Licht').device_info(HUB_PREFIX)

    assert info['identifiers'] == {('nhc2', 'de305d54-75b4-431b-adb2-eb6b9e546014')}
    assert info['suggested_area'] == 'Keuken'
