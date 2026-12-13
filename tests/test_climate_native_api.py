"""Climate entities use the native temperature API.

Home Assistant 2026.11 renamed the climate temperature members to native_*
(native_current_temperature, native_target_temperature, _attr_native_temperature_unit,
_attr_native_target_temperature_high/_low). The old names log a deprecation warning
and stop working in Home Assistant 2027.11.
"""
import ast
import pathlib

import pytest

ENTITIES = pathlib.Path(__file__).parent.parent / 'custom_components' / 'nhc2' / 'entities'
CLIMATE_FILES = sorted(ENTITIES.glob('*_climate.py'))

OLD_PROPERTIES = {'current_temperature', 'target_temperature', 'target_temperature_high',
                  'target_temperature_low', 'temperature_unit'}
OLD_ATTRS = {'_attr_' + name for name in OLD_PROPERTIES}


def test_all_climate_entities_are_checked():
    assert len(CLIMATE_FILES) == 5


@pytest.mark.parametrize('path', CLIMATE_FILES, ids=lambda p: p.stem)
def test_no_deprecated_temperature_members(path):
    tree = ast.parse(path.read_text())

    defined = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    assigned = {node.attr for node in ast.walk(tree)
                if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store)}

    assert not defined & OLD_PROPERTIES
    assert not assigned & OLD_ATTRS


@pytest.mark.parametrize('path', CLIMATE_FILES, ids=lambda p: p.stem)
def test_native_temperatures_are_provided(path):
    tree = ast.parse(path.read_text())
    defined = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    assigned = {node.attr for node in ast.walk(tree)
                if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store)}

    assert {'native_current_temperature', 'native_target_temperature'} <= defined
    assert '_attr_native_temperature_unit' in assigned
