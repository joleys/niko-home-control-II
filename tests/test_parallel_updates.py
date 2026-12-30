"""Every platform states how many entities may update or act at the same time."""
import importlib

import pytest

from custom_components.nhc2 import FORWARD_PLATFORMS


@pytest.mark.parametrize('platform', FORWARD_PLATFORMS)
def test_parallel_updates_is_set(platform):
    module = importlib.import_module(f'custom_components.nhc2.{platform}')
    assert module.PARALLEL_UPDATES == 0
