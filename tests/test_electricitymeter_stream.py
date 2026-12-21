"""Digital (P1) electricity meter, read only from the controller's own live stream (FOR EVALUATION)."""
import json

from custom_components.nhc2.nhccoco.devices.nhc_electricitymeter import CocoNhcElectricitymeter
from tests.test_stream import Clock, FakeClient, NOW, make_gateway, published  # noqa: F401

METER_UUID = '5c173d81-9a84-474c-befa-0a2ef3f024b6'
PROPS = ['ElectricalPowerConsumption', 'ElectricalPowerProduction', 'ElectricalPowerConsumptionL1', 'ElectricalPowerConsumptionL2', 'ElectricalPowerConsumptionL3', 'ElectricalCurrentL1', 'ElectricalCurrentL2', 'ElectricalCurrentL3', 'ElectricalPowerConsumptionAverageDemand', 'ElectricalPowerConsumptionMonthlyPeak', 'ElectricalEnergyConsumptionTariff1', 'ElectricalEnergyConsumptionTariff2', 'ElectricalEnergyProductionTariff1', 'ElectricalEnergyProductionTariff2']

# As in a real devices.list: no Properties, every definition stream-only.
METER_PAYLOAD = {
    'Uuid': METER_UUID,
    'Identifier': '1LGZ0581755578',
    'Model': 'nhc',
    'Online': 'True',
    'Name': 'electricitymeter',
    'Technology': 'p1',
    'Type': 'electricitymeter',
    'Traits': [],
    'Parameters': [{'Segment': 'Central'}],
    'Properties': [],
    'PropertyDefinitions': [
        {p: {'HasStatus': 'false', 'CanControl': 'false', 'HasStream': 'true',
             'Description': 'Range(0.00,999999999.00,1.00)'}} for p in PROPS
    ],
}

STREAM_ID = METER_UUID + '-EnergyData'
# The controller's own subscription for the meter (copied from a real controller).
CONTROLLER_SUB = json.dumps({
    'stream_id': STREAM_ID, 'stream_type': 'STREAM_SUB', 'end_time': 0, 'pub_on_sub': False,
    'devices': [{'device': METER_UUID, 'property': p} for p in PROPS],
})


def meter_data(prop, value):
    return json.dumps({'device': METER_UUID, 'property': prop, 'value': value, 'timestamp': NOW})


def make_meter_gateway(clock=None):
    meter = CocoNhcElectricitymeter(METER_PAYLOAD)
    gateway = make_gateway(meter, clock)
    gateway._process_stream_message('stream/control/' + STREAM_ID, CONTROLLER_SUB)
    gateway._update_stream_targets()
    return meter, gateway


def test_the_meter_is_no_longer_skipped_as_unsupported():
    gateway = make_gateway(CocoNhcElectricitymeter(METER_PAYLOAD))
    gateway._device_instances = {}
    gateway._unsupported_classnames = set()

    gateway._process_devices_list({'Params': [{'Devices': [METER_PAYLOAD]}]})

    assert isinstance(gateway._device_instances.get(METER_UUID), CocoNhcElectricitymeter)


def test_all_streamed_properties_exist_before_entity_discovery():
    meter, _ = make_meter_gateway()

    assert all(meter.supports(p) for p in PROPS)
    assert meter.value('ElectricalPowerConsumptionL1') is None, 'unknown until the first value'
    assert not meter.is_online, 'unavailable until the stream delivers'


def test_stream_values_update_the_meter_and_make_it_available():
    meter, gateway = make_meter_gateway()
    notified = []
    meter.after_change_callbacks.append(lambda: notified.append(meter.is_online))

    gateway._process_stream_message('stream/data/' + STREAM_ID, meter_data('ElectricalPowerConsumptionL1', '137.000000'))
    gateway._process_stream_message('stream/data/' + STREAM_ID, meter_data('ElectricalCurrentL3', '2.000000'))

    assert meter.value('ElectricalPowerConsumptionL1') == 137.0
    assert meter.value('ElectricalCurrentL3') == 2.0
    assert meter.is_online
    assert notified == [True, True]


def test_a_silent_meter_goes_unavailable_and_comes_back():
    clock = Clock()
    meter, gateway = make_meter_gateway(clock)
    gateway._process_stream_message('stream/data/' + STREAM_ID, meter_data('ElectricalPowerConsumption', '683.000000'))
    notified = []
    meter.after_change_callbacks.append(lambda: notified.append(meter.is_online))

    clock.now += 181
    for uuid in gateway._stream.check_stale():
        gateway._on_stream_stale(uuid)

    assert not meter.is_online
    assert notified == [False]
    assert gateway._device_control_buffer == {}, 'no ReportInstantUsage for the meter'

    gateway._process_stream_message('stream/data/' + STREAM_ID, meter_data('ElectricalPowerConsumption', '690.000000'))
    assert meter.is_online


def test_we_never_start_a_stream_for_the_meter():
    """Jo's rule: only listen to the controller's stream, on every installation."""
    meter = CocoNhcElectricitymeter(METER_PAYLOAD)
    gateway = make_gateway(meter)  # no controller stream at all
    gateway._update_stream_targets()

    gateway.manage_own_streams()

    assert published(gateway) == []
    assert not meter.is_online


def test_every_streamed_property_has_its_own_sensor_file():
    import importlib
    import re
    for prop in PROPS:
        snake = re.sub(r'(?<!^)(?=[A-Z])', '_', prop).lower()
        module = importlib.import_module('custom_components.nhc2.entities.electricity_electricitymeter_' + snake)
        entity_class = getattr(module, 'Nhc2ElectricityElectricitymeter' + prop + 'Entity')

        class Hub:
            device_id = 'hub'
            prefix_location_in_device_name = False

        meter = CocoNhcElectricitymeter(METER_PAYLOAD)
        meter.ensure_property(prop)
        meter.on_change('stream', {'Properties': [{prop: '12.000000'}]})
        entity = entity_class(meter, Hub(), None)
        assert entity.unique_id == METER_UUID + '_' + snake, 'unchanged from beta.3, so no entity churn'
        assert entity.native_value == 12.0


def test_tariff_counters_are_in_wh_and_shown_in_kwh():
    """The Motiv device model docs give Wh for the P1 tariff counters."""
    from homeassistant.const import UnitOfEnergy
    from custom_components.nhc2.entities.electricity_electricitymeter_electrical_energy_consumption_tariff1 import \
        Nhc2ElectricityElectricitymeterElectricalEnergyConsumptionTariff1Entity as Entity

    class Hub:
        device_id = 'hub'
        prefix_location_in_device_name = False

    meter = CocoNhcElectricitymeter(METER_PAYLOAD)
    meter.on_change('stream', {'Properties': [{'ElectricalEnergyConsumptionTariff1': '28033503.000000'}]})
    entity = Entity(meter, Hub(), None)

    assert entity.native_unit_of_measurement == UnitOfEnergy.WATT_HOUR
    assert entity.suggested_unit_of_measurement == UnitOfEnergy.KILO_WATT_HOUR
    assert entity.native_value == 28033503.0
