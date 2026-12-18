"""Niko Home Control thermostat v2 (CocoNhcthermostatv2Thermostatpanel), issue #336.

The device data is the devices.list entry reported in the issue (identifiers replaced).
"""
import sys

from custom_components.nhc2.nhccoco import coco as coco_module
from custom_components.nhc2.nhccoco.devices.nhcthermostatv2_thermostatpanel import CocoNhcthermostatv2Thermostatpanel

UUID = '11111111-2222-3333-4444-555555555555'


def payload(**parameters):
    params = {'TemperatureCalibrationOffset': '0', 'Backlight': 'OffWhenNotUsed', 'HumidityReporting': 'Enabled',
              'HeatIndexReporting': 'Disabled', 'AmbientTemperatureReporting': 'Enabled', 'LocationName': 'Living',
              'LocationIcon': 'living', 'LocationId': 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'}
    params.update(parameters)
    return {
        'Uuid': UUID,
        'Identifier': '66666666-7777-8888-9999-000000000000',
        'Model': 'nhcthermostatv2',
        'Type': 'thermostatpanel',
        'Technology': 'nikohomecontrol',
        'Online': 'True',
        'Name': 'Thermostaat',
        'Parameters': [{k: v} for k, v in params.items()],
        'Properties': [
            {'Humidity': '58'}, {'AmbientTemperature': '18.50'}, {'HeatIndex': '25'},
            {'SetpointTemperature': '7.00'}, {'OverruleActive': 'False'}, {'OverruleSetpoint': '19.00'},
            {'OverruleTime': '120'}, {'Demand': 'Heating'}, {'Program': 'Off'},
        ],
        'PropertyDefinitions': [
            {'Humidity': {'HasStatus': 'true', 'CanControl': 'false', 'Description': 'Range(0.00,100.00,1.00)'}},
            {'OverruleActive': {'HasStatus': 'true', 'CanControl': 'true', 'Description': 'Boolean'}},
            {'SetpointTemperature': {'HasStatus': 'true', 'CanControl': 'true',
                                     'Description': 'Range(5.00,30.00,0.50)'}},
            {'Demand': {'HasStatus': 'true', 'CanControl': 'false', 'Description': 'Choice(Heating,Cooling,None)'}},
            {'AmbientTemperature': {'HasStatus': 'true', 'CanControl': 'false',
                                    'Description': 'Range(0.00,50.00,0.10)'}},
            {'OverruleSetpoint': {'HasStatus': 'true', 'CanControl': 'true', 'Description': 'Range(5.00,30.00,0.50)'}},
            {'HeatIndex': {'HasStatus': 'true', 'CanControl': 'false', 'Description': 'Range(13.00,45.00,1.00)'}},
            {'OverruleTime': {'HasStatus': 'true', 'CanControl': 'true', 'Description': 'Range(1.00,1439.00,1.00)'}},
            {'Program': {'HasStatus': 'true', 'CanControl': 'true',
                         'Description': 'Choice(Day,Night,Eco,Off,Cool,Prog1,Prog2,Prog3)'}},
        ],
    }


class FakeGateway:
    def __init__(self):
        self.controls = []

    def add_device_control(self, uuid, prop, value):
        self.controls.append((uuid, prop, value))


def test_the_device_type_resolves_to_its_own_class():
    # CoCo derives the class name from Model and Type and looks it up in the coco module.
    assert getattr(sys.modules[coco_module.__name__], 'CocoNhcthermostatv2Thermostatpanel') \
        is CocoNhcthermostatv2Thermostatpanel


def test_thermostat_values():
    device = CocoNhcthermostatv2Thermostatpanel(payload())

    assert device.program == 'Off'
    assert device.possible_programs == ['Day', 'Night', 'Eco', 'Off', 'Cool', 'Prog1', 'Prog2', 'Prog3']
    assert device.setpoint_temperature == 7.0
    assert device.ambient_temperature == 18.5
    assert not device.is_overrule_active
    assert device.overrule_setpoint == 19.0
    assert list(device.overrule_setpoint_range) == [5.0, 30.0, 0.5]
    assert device.overrule_time == 120
    assert device.is_demand_heating and not device.is_demand_cooling and not device.is_demand_none


def test_sensor_values_follow_the_reporting_parameters():
    device = CocoNhcthermostatv2Thermostatpanel(payload())
    assert device.supports_ambient_temperature and device.ambient_temperature == 18.5
    assert device.supports_humidity and device.humidity == 58.0
    assert not device.supports_heat_index, 'HeatIndexReporting is Disabled'

    device = CocoNhcthermostatv2Thermostatpanel(payload(HeatIndexReporting='Enabled', HumidityReporting='Disabled',
                                                        AmbientTemperatureReporting='Disabled'))
    assert device.supports_heat_index and device.heat_index == 25
    assert not device.supports_humidity
    assert not device.supports_ambient_temperature


def test_controls():
    device = CocoNhcthermostatv2Thermostatpanel(payload())
    gateway = FakeGateway()

    device.set_program(gateway, 'Prog1')
    device.set_temperature(gateway, 21.5)
    device.set_overrule_active(gateway, False)

    assert gateway.controls == [
        (UUID, 'Program', 'Prog1'),
        (UUID, 'OverruleSetpoint', '21.5'),
        (UUID, 'OverruleTime', '240'),
        (UUID, 'OverruleActive', 'True'),
        (UUID, 'OverruleActive', 'False'),
    ]


def test_switching_overrule_on_sends_the_stored_overrule_setpoint_and_time():
    """Switching only OverruleActive on keeps the program setpoint on the v2 (#336)."""
    device = CocoNhcthermostatv2Thermostatpanel(payload())
    gateway = FakeGateway()

    device.set_overrule_active(gateway, True)

    assert gateway.controls == [
        (UUID, 'OverruleSetpoint', '19.0'),
        (UUID, 'OverruleTime', '120'),
        (UUID, 'OverruleActive', 'True'),
    ]


def test_the_climate_entity_shows_humidity_only_when_reported():
    from custom_components.nhc2.entities.nhcthermostatv2_thermostatpanel_climate import \
        Nhc2Nhcthermostatv2ThermostatpanelClimateEntity as Entity

    def entity(**parameters):
        climate = Entity.__new__(Entity)  # skip __init__: it needs a hub
        climate._device = CocoNhcthermostatv2Thermostatpanel(payload(**parameters))
        climate._supports_humidity = climate._device.supports_humidity
        return climate

    assert entity().current_humidity == 58.0
    assert entity(HumidityReporting='Disabled').current_humidity is None


def test_the_climate_mode_follows_the_program_not_the_demand():
    """Program Off with Demand Heating reported hvac_mode heat (#336); the mode now follows the program."""
    from homeassistant.components.climate import HVACMode, HVACAction
    from custom_components.nhc2.entities.nhcthermostatv2_thermostatpanel_climate import \
        Nhc2Nhcthermostatv2ThermostatpanelClimateEntity as Entity

    def entity(program):
        data = payload()
        data['Properties'] = [
            {'Program': program} if 'Program' in prop else prop for prop in data['Properties']
        ]
        climate = Entity.__new__(Entity)  # skip __init__: it needs a hub
        climate._device = CocoNhcthermostatv2Thermostatpanel(data)
        return climate

    assert entity('Off').hvac_mode == HVACMode.OFF
    assert entity('Off').hvac_action == HVACAction.OFF
    assert entity('Eco').hvac_mode == HVACMode.AUTO
    assert entity('Eco').hvac_action == HVACAction.HEATING
    assert entity('Prog1').hvac_mode == HVACMode.AUTO
