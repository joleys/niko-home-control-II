"""Setting up a controller reports connection and login problems.

The login check counted a controller that never answered as a successful login, the
form dropped the error it was asked to show, and the host step refused every address
without a reverse DNS name.
"""
import ast
import asyncio
import json
import pathlib
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import jwt
import pytest

from custom_components.nhc2 import config_flow
from custom_components.nhc2.nhccoco import coco_login_validation
from custom_components.nhc2.nhccoco.coco_login_validation import CONNECTION_TIMED_OUT, CoCoLoginValidation

TOKEN = jwt.encode({'exp': 4102444800}, 'a-secret-that-is-only-used-by-the-tests')
COMPONENT = pathlib.Path(__file__).parent.parent / 'custom_components' / 'nhc2'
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


def test_the_flow_starts_with_the_host_form():
    assert asyncio.run(make_flow().async_step_user())['step_id'] == 'host'
    assert asyncio.run(make_flow().async_step_host())['step_id'] == 'host'


def test_credentials_without_a_host_return_to_the_host_form():
    result = submit_credentials(make_flow(), CREDENTIALS)

    assert result['step_id'] == 'host'
    assert result['errors'] == {'base': 'no_controller_found'}


# --- creating the entry ----------------------------------------------------------

def test_the_full_flow_creates_an_entry():
    flow = make_flow('nhc2.local')

    submit_credentials(flow, CREDENTIALS)
    result = asyncio.run(flow.async_step_statistics_options({'enable_statistics': True}))

    assert result['type'] == 'create_entry'
    assert result['title'] == 'hobby (nhc2.local)'
    assert result['data'] == {'host': 'nhc2.local', 'port': 8884, 'username': 'hobby', 'password': TOKEN}
    assert result['options'] == {
        'enable_statistics': True, 'import_statistics': False, 'historical_statistics_imported': False,
    }


def test_the_same_controller_cannot_be_added_twice():
    flow = make_flow('nhc2.local')
    flow.hass.config_entries.async_entries.return_value = [SimpleNamespace(data={'host': 'nhc2.local'})]

    result = submit_credentials(flow, CREDENTIALS)

    assert result['type'] == 'abort'
    assert result['reason'] == 'single_instance_allowed'


@pytest.mark.parametrize(('existing', 'expected'), [([], 'create_entry'), ([MagicMock()], 'abort')])
def test_import_from_yaml_only_without_existing_entries(existing, expected):
    flow = make_flow()
    data = {**CREDENTIALS, 'host': 'nhc2.local', 'port': 8884}
    with patch.object(flow, '_async_current_entries', return_value=existing):
        assert asyncio.run(flow.async_step_import(data))['type'] == expected


# --- reconfigure -----------------------------------------------------------------

def reconfigure(username, user_input=None, check=0, step='reconfigure'):
    flow = make_flow()
    entry = SimpleNamespace(data={'host': 'nhc2.local', 'port': 8883, 'username': username, 'password': TOKEN})
    validator = MagicMock()
    validator.return_value.check_connection = AsyncMock(return_value=check)
    with patch.object(flow, '_get_reconfigure_entry', return_value=entry), \
            patch.object(config_flow, 'CoCoLoginValidation', validator), \
            patch.object(config_flow, 'update_data_and_reload') as update:
        result = asyncio.run(getattr(flow, f'async_step_{step}')(user_input))
    return result, update


def test_reconfigure_shows_when_the_token_expires():
    result, _ = reconfigure('hobby')

    assert result['step_id'] == 'reconfigure'
    assert result['description_placeholders'] == {'host': 'nhc2.local', 'expiration': '01/01/00'}


@pytest.mark.parametrize(('username', 'step'), [
    ('hobby', 'reconfigure'),
    # A touch profile switches to the Hobby API. Submitting this form used to fail: the step did not exist.
    ('touch-profile-uuid', 'reconfigure_use_token'),
])
def test_reconfigure_stores_the_new_token(username, step):
    assert reconfigure(username)[0]['step_id'] == step

    result, update = reconfigure(username, CREDENTIALS, step=step)

    assert result['type'] == 'abort'
    assert result['reason'] == 'reconfigure_successful'
    assert update.call_args.args[2] == {'host': 'nhc2.local', 'port': 8884, 'username': 'hobby', 'password': TOKEN}


@pytest.mark.parametrize(('password', 'check', 'error'), [
    ('secret', 0, 'password_not_a_token'),
    (TOKEN, 4, 'login_check_fail_4'),
    (TOKEN, CONNECTION_TIMED_OUT, 'login_check_fail_100'),
])
def test_reconfigure_reports_a_token_that_does_not_work(password, check, error):
    result, update = reconfigure('hobby', {**CREDENTIALS, 'password': password}, check=check)

    assert result['type'] == 'form'
    assert result['errors'] == {'base': error}
    update.assert_not_called()


@pytest.mark.parametrize('username', ['hobby', 'touch-profile-uuid'])
def test_reauthentication_asks_for_a_new_token(username):
    flow = make_flow()
    entry = SimpleNamespace(data={'host': 'nhc2.local', 'port': 8883, 'username': username, 'password': TOKEN})
    validator = MagicMock()
    validator.return_value.check_connection = AsyncMock(side_effect=[5, 0])
    with patch.object(flow, '_get_reauth_entry', return_value=entry), \
            patch.object(config_flow, 'CoCoLoginValidation', validator), \
            patch.object(config_flow, 'update_data_and_reload') as update:
        assert asyncio.run(flow.async_step_reauth(entry.data))['step_id'] == 'reauth_confirm'

        refused = asyncio.run(flow.async_step_reauth_confirm(CREDENTIALS))
        assert refused['errors'] == {'base': 'login_check_fail_5'}
        update.assert_not_called()

        result = asyncio.run(flow.async_step_reauth_confirm(CREDENTIALS))

    assert result['reason'] == 'reauth_successful'
    assert update.call_args.args[2] == {'host': 'nhc2.local', 'port': 8884, 'username': 'hobby', 'password': TOKEN}


# --- options ---------------------------------------------------------------------

def test_options_show_the_current_values_and_keep_the_import_settings():
    entry = SimpleNamespace(options={
        'enable_statistics': True, 'import_statistics': True, 'historical_statistics_imported': True,
    })
    flow = config_flow.Nhc2FlowHandler.async_get_options_flow(entry)
    flow.hass, flow.flow_id, flow.handler = MagicMock(), 'flow', 'nhc2'

    form = asyncio.run(flow.async_step_init())
    assert form['data_schema']({}) == {
        'enable_statistics': True, 'prefix_location_in_device_name': False, 'enable_streaming': False,
    }

    result = asyncio.run(flow.async_step_init({'enable_statistics': False, 'enable_streaming': True}))
    assert result['data'] == {
        'enable_statistics': False, 'enable_streaming': True,
        'import_statistics': True, 'historical_statistics_imported': True,
    }


def test_the_video_door_station_password_is_separate_from_the_hobby_token():
    entry = SimpleNamespace(data=dict(CREDENTIALS), options={})
    flow = config_flow.Nhc2FlowHandler.async_get_options_flow(entry)
    flow.hass, flow.flow_id, flow.handler = MagicMock(), 'flow', 'nhc2'

    schema = asyncio.run(flow.async_step_init())['data_schema']
    assert schema.schema['video_door_station_password'].config['type'] == 'password'
    result = asyncio.run(flow.async_step_init(schema({'video_door_station_password': 'front-door'})))
    assert result['data']['video_door_station_password'] == 'front-door'
    assert entry.data['password'] == TOKEN

    entry.options = result['data']
    schema = asyncio.run(flow.async_step_init())['data_schema']
    assert 'video_door_station_password' not in schema({})
    for changes in ({'enable_statistics': True}, {'video_door_station_password': ''}):
        result = asyncio.run(flow.async_step_init(schema(changes)))
        assert result['data']['video_door_station_password'] == 'front-door'

    result = asyncio.run(flow.async_step_init(schema({'video_door_station_password': '123qwe'})))
    assert 'video_door_station_password' not in result['data']


# --- the texts -------------------------------------------------------------------

@pytest.mark.parametrize('path', ['strings.json', 'translations/en.json', 'translations/nl.json'])
def test_every_field_and_error_has_a_text(path):
    texts = json.loads((COMPONENT / path).read_text())
    steps = {**texts['config']['step'], **texts['options']['step']}
    for name, step in steps.items():
        assert step['data'].keys() == step['data_description'].keys(), name

    source = ast.parse((COMPONENT / 'config_flow.py').read_text())
    step_ids = {
        keyword.value.value for node in ast.walk(source) if isinstance(node, ast.Call)
        for keyword in node.keywords if keyword.arg == 'step_id'
    }
    assert step_ids == steps.keys()
    assert {f'login_check_fail_{code}' for code in (1, 2, 3, 4, 5, CONNECTION_TIMED_OUT)} \
        | {'no_controller_found', 'password_not_a_token'} <= texts['config']['error'].keys()
