"""Setting up a controller reports connection and login problems.

The login check counted a controller that never answered as a successful login, the
form dropped the error it was asked to show, and the host step refused every address
without a reverse DNS name.
"""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import jwt
import pytest

from custom_components.nhc2 import config_flow
from custom_components.nhc2.nhccoco import coco_login_validation
from custom_components.nhc2.nhccoco.coco_login_validation import CONNECTION_TIMED_OUT, CoCoLoginValidation

TOKEN = jwt.encode({'exp': 4102444800}, 'a-secret-that-is-only-used-by-the-tests')
CREDENTIALS = {'username': 'hobby', 'password': TOKEN}


def make_flow(host=None):
    flow = config_flow.Nhc2FlowHandler()
    flow.hass = MagicMock()
    flow.hass.config_entries.async_entries.return_value = []
    flow.flow_id = 'flow'
    flow.handler = 'nhc2'
    flow.context = {'source': 'user'}
    flow._host = host
    return flow


def submit_credentials(flow, credentials, check=0):
    validator = MagicMock()
    validator.return_value.check_connection = AsyncMock(return_value=check)
    with patch.object(config_flow, 'CoCoLoginValidation', validator):
        return asyncio.run(flow.async_step_user(credentials))


# --- the login check -------------------------------------------------------------

def check_connection(reason_code):
    """Run the login check against a client that answers with reason_code, or never (None)."""
    client = MagicMock()

    def loop_start():
        if reason_code is not None:
            client.on_connect(client, None, None, reason_code)

    client.loop_start.side_effect = loop_start
    with patch.object(coco_login_validation.NHCMQTTClient, 'create', return_value=client):
        # The check adds two seconds to its timeout
        result = asyncio.run(CoCoLoginValidation('nhc2.local', 'hobby', TOKEN).check_connection(timeout=-1.9))
    client.disconnect.assert_called_once()
    client.loop_stop.assert_called_once()
    return result


def test_a_controller_that_does_not_answer_is_not_a_successful_login():
    assert check_connection(None) == CONNECTION_TIMED_OUT


@pytest.mark.parametrize('reason_code', [0, 4, 5])
def test_the_answer_of_the_controller_is_returned(reason_code):
    assert check_connection(reason_code) == reason_code


# --- the credentials form --------------------------------------------------------

@pytest.mark.parametrize('check', [4, 5, CONNECTION_TIMED_OUT])
def test_a_failed_login_is_shown_and_can_be_corrected(check):
    flow = make_flow('nhc2.local')

    result = submit_credentials(flow, CREDENTIALS, check=check)
    assert result['step_id'] == 'user'
    assert result['errors'] == {'base': f'login_check_fail_{check}'}

    assert submit_credentials(flow, CREDENTIALS)['step_id'] == 'statistics_options'


def test_a_password_that_is_not_a_token_is_reported():
    result = submit_credentials(make_flow('nhc2.local'), {**CREDENTIALS, 'password': 'secret'})

    assert result['step_id'] == 'user'
    assert result['errors'] == {'base': 'password_not_a_token'}


# --- the host form ---------------------------------------------------------------

def test_an_address_without_a_dns_name_is_accepted():
    """Only a connection is needed, no reverse lookup."""
    async def run():
        server = await asyncio.start_server(lambda reader, writer: writer.close(), '127.0.0.1', 0)
        port = server.sockets[0].getsockname()[1]
        with patch.object(config_flow, 'DEFAULT_PORT', port), \
                patch('socket.gethostbyaddr', side_effect=OSError('no reverse DNS')):
            result = await make_flow().async_step_host({'host': ' 127.0.0.1 '})
        server.close()
        return result

    result = asyncio.run(run())

    assert result['step_id'] == 'user'
    assert result['errors'] == {}
    assert result['description_placeholders'] == {'host': '127.0.0.1'}


def test_an_unreachable_host_can_be_corrected():
    with patch('asyncio.open_connection', side_effect=ConnectionRefusedError):
        result = asyncio.run(make_flow().async_step_host({'host': '192.0.2.1'}))

    assert result['type'] == 'form'
    assert result['step_id'] == 'host'
    assert result['errors'] == {'base': 'no_controller_found'}
