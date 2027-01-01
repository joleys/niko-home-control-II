"""Credentials for the video door station's live stream and still images."""
import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.components.mjpeg.camera import MjpegCamera
from homeassistant.const import HTTP_BASIC_AUTHENTICATION

from custom_components.nhc2 import camera


@pytest.mark.parametrize(('options', 'password'), [
    ({}, '123qwe'),
    ({'video_door_station_password': ''}, '123qwe'),
    ({'video_door_station_password': 'door@home:123'}, 'door@home:123'),
])
def test_video_door_station_password(options, password):
    gateway = MagicMock()
    gateway.get_device_instances.return_value = [MagicMock(ip_address_readable='192.0.2.1')]
    entry = SimpleNamespace(
        data={'password': 'hobby-token'}, options=options, runtime_data=SimpleNamespace(gateway=gateway),
    )
    entities = []
    with patch.object(camera, 'async_get_hub'), patch.object(MjpegCamera, '__init__', return_value=None) as init:
        asyncio.run(camera.async_setup_entry(MagicMock(), entry, entities.extend))

    init.assert_called_once_with(
        entities[0],
        mjpeg_url='http://192.0.2.1/pbhelper/stream.mjpeg',
        still_image_url='http://192.0.2.1/camera/frame.jpeg',
        authentication=HTTP_BASIC_AUTHENTICATION,
        username='admin',
        password=password,
    )
