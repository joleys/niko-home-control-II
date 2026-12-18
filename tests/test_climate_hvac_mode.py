"""The HVAC mode of the program-based climate entities follows the program.

The entities offer AUTO, HEAT_COOL and OFF. The mode used to be derived from Demand, which
gave HEAT/COOL (not offered) while heating and OFF while a program was running but idle.
Whether the room heats or cools right now is reported by hvac_action instead.
"""
import pytest
from homeassistant.components.climate import HVACAction, HVACMode

from custom_components.nhc2.entities.thermostat_hvac_climate import Nhc2ThermostatHvacClimateEntity
from custom_components.nhc2.entities.thermostat_thermostat_climate import Nhc2ThermostatThermostatClimateEntity
from custom_components.nhc2.entities.virtual_hvac_climate import Nhc2VirtualHvacClimateEntity

ENTITY_CLASSES = [Nhc2ThermostatThermostatClimateEntity, Nhc2ThermostatHvacClimateEntity,
                  Nhc2VirtualHvacClimateEntity]


class FakeDevice:
    supports_demand = True

    def __init__(self, program, demand):
        self.program = program
        self.is_demand_heating = demand == 'Heating'
        self.is_demand_cooling = demand == 'Cooling'
        self.is_demand_none = demand == 'None'


def make_entity(entity_class, program, demand):
    # Skip __init__ (it needs a hub and a full device); the properties only read _device.
    entity = entity_class.__new__(entity_class)
    entity._device = FakeDevice(program, demand)
    return entity


@pytest.mark.parametrize('entity_class', ENTITY_CLASSES, ids=lambda c: c.__name__)
@pytest.mark.parametrize('program, demand, mode, action', [
    ('Eco', 'None', HVACMode.AUTO, HVACAction.IDLE),
    ('Eco', 'Heating', HVACMode.AUTO, HVACAction.HEATING),
    ('Day', 'Cooling', HVACMode.AUTO, HVACAction.COOLING),
    ('Prog1', 'None', HVACMode.AUTO, HVACAction.IDLE),
    ('Off', 'None', HVACMode.OFF, HVACAction.OFF),
])
def test_mode_follows_program_and_action_follows_demand(entity_class, program, demand, mode, action):
    entity = make_entity(entity_class, program, demand)

    assert entity.hvac_mode == mode
    assert entity.hvac_action == action


@pytest.mark.parametrize('entity_class', ENTITY_CLASSES, ids=lambda c: c.__name__)
def test_mode_is_always_one_of_the_offered_modes(entity_class):
    offered = {HVACMode.AUTO, HVACMode.HEAT_COOL, HVACMode.OFF}
    for program in ['Day', 'Night', 'Eco', 'Off', 'Cool', 'Prog1', 'Prog2', 'Prog3']:
        for demand in ['Heating', 'Cooling', 'None']:
            assert make_entity(entity_class, program, demand).hvac_mode in offered


@pytest.mark.parametrize('entity_class', ENTITY_CLASSES, ids=lambda c: c.__name__)
def test_unknown_program_gives_unknown_mode(entity_class):
    assert make_entity(entity_class, None, 'None').hvac_mode is None
