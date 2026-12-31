import sys
import json
import threading

from time import sleep
from .mqtt import NHCMQTTClient
from .stream import CocoStreamListener
from .activity import ActivityLog

from .devices.accesscontrol_action import CocoAccesscontrolAction
from .devices.airco_hvac import CocoAircoHvac
from .devices.alarms_action import CocoAlarmsAction
from .devices.alloff_action import CocoAlloffAction
from .devices.amtron_chargingstation import CocoAmtronChargingstation
from .devices.audiocontrol_action import CocoAudiocontrolAction
from .devices.battery_clamp_centralmeter import CocoBatteryClampCentralmeter
from .devices.bellbutton_action import CocoBellbuttonAction
from .devices.color_action import CocoColorAction
from .devices.comfort_action import CocoComfortAction
from .devices.condition_action import CocoConditionAction
from .devices.controller import CocoController
from .devices.dimmer_action import CocoDimmerAction
from .devices.easee_chargingstation import CocoEaseeChargingstation
from .devices.electricalheating_action import CocoElectricalheatingAction
from .devices.electricity_clamp_centralmeter import CocoElectricityClampCentralmeter
from .devices.eve_chargingstation import CocoEveChargingstation
from .devices.fan_action import CocoFanAction
from .devices.flag_action import CocoFlagAction
from .devices.flag_virtual import CocoFlagVirtual
from .devices.garagedoor_action import CocoGaragedoorAction
from .devices.gas_centralmeter import CocoGasCentralmeter
from .devices.nhc_electricitymeter import CocoNhcElectricitymeter
from .devices.gate_action import CocoGateAction
from .devices.generic_action import CocoGenericAction
from .devices.generic_domestichotwaterunit import CocoGenericDomestichotwaterunit
from .devices.generic_energyhome import CocoGenericEnergyhome
from .devices.generic_energymanager import CocoGenericEnergymanager
from .devices.flux_fan import CocoFluxFan
from .devices.generic_fan import CocoGenericFan
from .devices.generic_hvac import CocoGenericHvac
from .devices.generic_inverter import CocoGenericInverter
from .devices.generic_smartplug import CocoGenericSmartplug
from .devices.generic_thermometer import CocoGenericThermometer
from .devices.heatingcooling_action import CocoHeatingcoolingAction
from .devices.hvacthermostat_hvac import CocoHvacthermostatHvac
from .devices.light_action import CocoLightAction
from .devices.myvaillant_domestichotwaterunit import CocoMyvaillantDomestichotwaterunit
from .devices.myvaillant_hvac import CocoMyvaillantHvac
from .devices.naso_smartplug import CocoNasoSmartplug
from .devices.nhcthermostatv2_thermostatpanel import CocoNhcthermostatv2Thermostatpanel
from .devices.overallcomfort_action import CocoOverallcomfortAction
from .devices.pir_action import CocoPirAction
from .devices.peakmode_action import CocoPeakmodeAction
from .devices.solarmode_action import CocoSolarmodeAction
from .devices.playerstatus_action import CocoPlayerstatusAction
from .devices.reynaers_action import CocoReynaersAction
from .devices.robinsip_videodoorstation import CocoRobinsipVideodoorstation
from .devices.rolldownshutter_action import CocoRolldownshutterAction
from .devices.simulation_action import CocoSimulationAction
from .devices.socket_action import CocoSocketAction
from .devices.sunblind_action import CocoSunblindAction
from .devices.switched_fan_action import CocoSwitchedFanAction
from .devices.switched_generic_action import CocoSwitchedGenericAction
from .devices.terra_chargingstation import CocoTerraChargingstation
from .devices.thermostat_hvac import CocoThermostatHvac
from .devices.thermostat_hvac_zigbee import CocoThermostatHvacZigbee
from .devices.thermostat_thermostat import CocoThermostatThermostat
from .devices.thermoswitchx_multisensor import CocoThermoswitchxMultisensor
from .devices.thermoswitchx1_multisensor import CocoThermoswitchx1Multisensor
from .devices.thermoswitchx1feedback_multisensor import CocoThermoswitchx1FeedbackMultisensor
from .devices.thermoswitchx2feedback_multisensor import CocoThermoswitchx2FeedbackMultisensor
from .devices.thermoswitchx4feedback_multisensor import CocoThermoswitchx4FeedbackMultisensor
from .devices.thermoswitchx6feedback_multisensor import CocoThermoswitchx6FeedbackMultisensor
from .devices.thermoventilationcontrollerfeedback_multisensor import CocoThermoventilationcontrollerfeedbackMultisensor
from .devices.timeschedule_action import CocoTimescheduleAction
from .devices.tunablewhite_action import CocoTunablewhiteAction
from .devices.tunablewhiteandcolor_action import CocoTunablewhiteandcolorAction
from .devices.touchswitch_hvac import CocoTouchswitchHvac
from .devices.velux_action import CocoVeluxAction
from .devices.venetianblind_action import CocoVenetianblindAction
from .devices.virtual_hvac import CocoVirtualHvac
from .devices.virtual_thermostat import CocoVirtualThermostat
from .devices.water_centralmeter import CocoWaterCentralmeter

from .const import *
from .helpers import *

import logging

_LOGGER = logging.getLogger(__name__)
sem = threading.Semaphore()


class CoCo:
    def __init__(self, address, username, password, port=8884, listen_to_streams=False):
        # The device control buffer fields
        self._keep_thread_running = True
        self._device_control_buffer = {}
        self._device_control_buffer_size = DEVICE_CONTROL_BUFFER_SIZE
        self._device_control_buffer_command_size = DEVICE_CONTROL_BUFFER_COMMAND_SIZE
        self._device_control_buffer_command_count = 0
        self._device_control_buffer_thread = threading.Thread(target=self._publish_device_control_commands)
        self._device_control_buffer_thread.start()

        # Configure the client
        self._client = NHCMQTTClient.create(username, password)
        self._address = address
        self._port = port
        self._profile_creation_id = username
        self._system_info_callback = lambda x: None
        self._devices_list_callback = lambda x: None
        self._device_instances = {
            'controller': CocoController()
        }
        self._entries_initialized = False
        # None until the first connection, False while a connection is lost
        self._connected = None
        # Device types we have already reported as unsupported, so each one is
        # named once instead of on every devices.list.
        self._unsupported_classnames = set()

        # For the diagnostics download: the devices as the controller described them, also those
        # we do not support, and what happened recently.
        self._device_records = {}
        self._system_info = None
        self._activity = ActivityLog()

        # Read live clamp values from the controller's own streams instead
        # of relying on ReportInstantUsage. We only listen to the controller's streams; we only
        # publish on stream/control under our own stream id, for clamps it does not stream.
        self._stream = CocoStreamListener(self._client, on_stale=self._on_stream_stale) \
            if listen_to_streams else None
        # Starts and renews our own streams for clamps the controller does not stream.
        self._stream_manager_thread = None
        self._stream_manager_wakeup = threading.Event()
        self._stream_manager_stop = threading.Event()
        self._stream_channel_warned = set()

    @property
    def address(self):
        return self._address

    def __del__(self):
        self._keep_thread_running = False
        self._client.disconnect()

    def connect(self, on_connection_refused=None):
        def _on_message(client, userdata, message):
            topic = message.topic
            self._activity.message_received()

            # Controller-owned streams (stream/control/+ and stream/data/+), see stream.py
            if self._stream is not None and CocoStreamListener.handles(topic):
                self._process_stream_message(topic, message.payload)
                return

            response = json.loads(message.payload)
            if topic == self._profile_creation_id + MQTT_TOPIC_SUFFIX_EVT:
                self._activity.event(response)

            # System info response (/system/rsp, method: systeminfo.publish)
            if topic == self._profile_creation_id + MQTT_TOPIC_PUBLIC_RSP and \
                    response[MQTT_DATA_METHOD] == MQTT_DATA_METHOD_SYSINFO_PUBLISH:
                self._system_info = response
                self._system_info_callback(response)

            # Device list response (/control/devices/rsp, method: devices.list)
            elif topic == (self._profile_creation_id + MQTT_TOPIC_SUFFIX_RSP) and \
                    (response[MQTT_DATA_METHOD] == MQTT_DATA_METHOD_DEVICES_LIST):
                # No need to listen for devices anymore. So unsubscribe.
                self._client.unsubscribe(self._profile_creation_id + MQTT_TOPIC_SUFFIX_RSP)
                # The first list always counts, also when it holds no supported devices: the
                # setup waits for it.
                if self._process_devices_list(response) or not self._entries_initialized:
                    # Select the stream targets before the entities are created, so the
                    # metering entities already know whether they are streamed.
                    self._update_stream_targets()
                    self._device_instances['controller'].on_change(topic, response)
                    if self._devices_list_callback:
                        self._devices_list_callback()
                        self._entries_initialized = True

            # System info published (/system/evt, method: systeminfo.published)
            elif topic == (self._profile_creation_id + MQTT_TOPIC_SUFFIX_SYS_EVT) and \
                    response[MQTT_DATA_METHOD] == MQTT_DATA_METHOD_SYSINFO_PUBLISHED:
                # If the connected controller publishes sysinfo we expect something to have changed.
                # So ask the list of devices again.
                # To be honest: I don't think this will do anything usefull, as no new entities will be created.
                client.subscribe(self._profile_creation_id + MQTT_TOPIC_SUFFIX_RSP, qos=1)
                client.publish(
                    self._profile_creation_id + MQTT_TOPIC_SUFFIX_CMD,
                    json.dumps({MQTT_DATA_METHOD: MQTT_DATA_METHOD_DEVICES_LIST}),
                    1
                )

            # Device events (/control/devices/evt, method: devices.added)
            elif topic == (self._profile_creation_id + MQTT_TOPIC_SUFFIX_EVT) and \
                    response[MQTT_DATA_METHOD] == MQTT_DATA_METHOD_DEVICES_ADDED:
                if self._process_devices_list(response):
                    self._update_stream_targets()
                    self._device_instances['controller'].on_change(topic, response)
                    if self._devices_list_callback:
                        self._devices_list_callback()

            # Device events (/control/devices/evt, method: devices.removed)
            elif topic == (self._profile_creation_id + MQTT_TOPIC_SUFFIX_EVT) and \
                    response[MQTT_DATA_METHOD] == MQTT_DATA_METHOD_DEVICES_REMOVED:
                if self._remove_from_devices_list(response):
                    self._update_stream_targets()
                    self._device_instances['controller'].on_change(topic, response)
                    if self._devices_list_callback:
                        self._devices_list_callback()

            # Device events (/control/devices/evt, method: devices.status or devices.changed)
            elif topic == (self._profile_creation_id + MQTT_TOPIC_SUFFIX_EVT) and (
                    response[MQTT_DATA_METHOD] == MQTT_DATA_METHOD_DEVICES_STATUS or
                    response[MQTT_DATA_METHOD] == MQTT_DATA_METHOD_DEVICES_CHANGED
            ):
                self._device_instances['controller'].on_change(topic, response)

                devices = extract_devices(response)

                changes_processed = False
                for device in devices:
                    if MQTT_DATA_PARAMS_DEVICES_UUID not in device:
                        continue

                    try:
                        self._device_instances[device[MQTT_DATA_PARAMS_DEVICES_UUID]].on_change(topic, device)
                        changes_processed = True
                    except KeyError as e:
                        _LOGGER.debug(
                            f'Device not in our instances list, therefor failed to invoke callback: {device[MQTT_DATA_PARAMS_DEVICES_UUID]}. Topic: {topic} | Data: {device}')
                    except Exception as e:
                        _LOGGER.debug(
                            f'Failed to invoke callback: {device[MQTT_DATA_PARAMS_DEVICES_UUID]}. Topic: {topic} | Data: {device}')
                        _LOGGER.exception(e)

                if changes_processed and response[
                    MQTT_DATA_METHOD] == MQTT_DATA_METHOD_DEVICES_CHANGED and self._devices_list_callback:
                    self._devices_list_callback()

        def _on_connect(client, userdata, flags, rc):
            if rc == 0:
                if self._connected is False:
                    _LOGGER.info('Connection to the controller at %s is restored', self._address)
                else:
                    _LOGGER.debug('Connected to MQTT broker')
                self._connected = True

                # Subscribe to the MQTT topics
                client.subscribe(self._profile_creation_id + MQTT_TOPIC_SUFFIX_RSP, qos=1)
                client.subscribe(self._profile_creation_id + MQTT_TOPIC_PUBLIC_RSP, qos=1)
                client.subscribe(self._profile_creation_id + MQTT_TOPIC_SUFFIX_EVT, qos=1)
                client.subscribe(self._profile_creation_id + MQTT_TOPIC_SUFFIX_SYS_EVT, qos=1)

                # Listen to the controller's streams. Subscribed before asking the devices
                # list, so the retained stream subscriptions are known when entities are made.
                if self._stream is not None:
                    self._stream.on_connected()
                    self._start_stream_manager()

                self._activity.connected()

                # ask the system information
                client.publish(
                    self._profile_creation_id + MQTT_TOPIC_PUBLIC_CMD,
                    json.dumps({MQTT_DATA_METHOD: MQTT_DATA_METHOD_SYSINFO_PUBLISH}),
                    1
                )

                # ask the devices list
                client.publish(
                    self._profile_creation_id + MQTT_TOPIC_SUFFIX_CMD,
                    json.dumps({MQTT_DATA_METHOD: MQTT_DATA_METHOD_DEVICES_LIST}),
                    1
                )

            elif rc in (1, 2, 3, 4, 5) and on_connection_refused is not None:
                # Possible reasons for Connection refused:
                # 1: Connection refused - incorrect protocol version
                # 2: Connection refused - invalid client identifier
                # 3: Connection refused - server unavailable
                # 4: Connection refused - bad username or password
                # 5: Connection refused - not authorised
                on_connection_refused(rc)
            elif MQTT_RC_CODES[rc]:
                raise Exception(MQTT_RC_CODES[rc])
            else:
                raise Exception('Unknown error')

        def _on_disconnect(client, userdata, rc):
            if not self._keep_thread_running:
                # We are disconnecting ourselves (unload or shutdown)
                return
            # Also called for every refused reconnect: report the loss only once
            if self._connected:
                _LOGGER.info('Connection to the controller at %s is lost, reconnecting', self._address)
                self._connected = False
            for device in list(self._device_instances.values()):
                device.set_disconnected()
            self._activity.disconnected()

        # Configure the callbacks
        self._client.on_message = _on_message
        self._client.on_connect = _on_connect
        self._client.on_disconnect = _on_disconnect

        self._client.connect_async(self._address, self._port)
        self._client.loop_start()

    def disconnect(self):
        self._keep_thread_running = False
        if getattr(self, '_stream', None) is not None:
            self._stream.stop()
        if getattr(self, '_stream_manager_stop', None) is not None:
            # Our own streams are left to their end_time: they stop by themselves within the hour.
            self._stream_manager_stop.set()
            self._stream_manager_wakeup.set()
        if hasattr(self, '_device_control_buffer_thread') and self._device_control_buffer_thread.is_alive():
            self._device_control_buffer_thread.join(timeout=5)
        self._client.loop_stop()
        self._client.disconnect()

    def get_device_instances(self, device_class):
        return [device for device in self._device_instances.values() if isinstance(device, device_class)]

    @property
    def device_records(self) -> dict:
        """Every device in the devices list by uuid: its description and what we did with it."""
        return dict(self._device_records)

    @property
    def system_info(self) -> dict | None:
        return self._system_info

    @property
    def activity(self) -> ActivityLog:
        return self._activity

    def get_device(self, uuid):
        return self._device_instances.get(uuid)

    def stream_status(self) -> dict | None:
        """The live streams and the measuring channels in use, None when streaming is off."""
        if self._stream is None:
            return None
        return {
            'measuring_channels': STREAM_MEASURING_CHANNELS,
            'measuring_channels_in_use': len(self._measuring_channels_in_use()),
            **self._stream.status(),
        }

    def _measuring_channels_in_use(self) -> set:
        """The devices that use a measuring channel, through a stream or ReportInstantUsage."""
        return self._stream.streamed_devices() | {
            clamp.uuid for clamp in self.get_device_instances(CocoElectricityClampCentralmeter)
            if clamp.is_report_instant_usage}

    @property
    def streaming_enabled(self) -> bool:
        return self._stream is not None

    def is_device_streamed(self, uuid) -> bool:
        """True while the controller streams this device and its values keep arriving."""
        return self._stream is not None and self._stream.is_streamed(uuid)

    def _update_stream_targets(self):
        """Tell the listener which devices to act on, and prepare their stream-only properties.

        Only the Electricity and Battery Metering modules (clamps) and the
        digital electricity meter are read from the streams. Other metering devices (Energy
        Home, smart plugs, inverters) keep ReportInstantUsage.
        """
        if self._stream is None:
            return
        clamps = self.get_device_instances(CocoElectricityClampCentralmeter)
        meters = self.get_device_instances(CocoNhcElectricitymeter)
        for device in clamps + meters:
            # Stream-only properties (e.g. ElectricalPower1-3 have HasStatus "false") are not in
            # Properties until the first stream value arrives. Entity discovery runs right after
            # this and checks Properties, and stream updates do not trigger a new discovery, so
            # register them now; they read as unknown until data arrives. Take both the HasStream
            # flags and what the controller's subscription actually covers: they do not always
            # match (the controller also streams ElectricalEnergy, which is not flagged).
            for prop in set(device.streamable_properties) | set(self._stream.covered_properties(device.uuid)):
                device.ensure_property(prop)
        self._stream.set_tracked_devices(device.uuid for device in clamps + meters)

    def start_stream(self, device) -> bool:
        """Start (or renew) a live stream of our own for this device.

        Uses its own stream id, so a controller stream is never changed, and an end_time,
        so the controller stops it by itself when it is not renewed. Published NOT retained:
        although the API docs ask for retained control messages, controllers refuse a retained
        STREAM_SUB from a Hobby profile (0x87 Not authorized, see issue #304). After a reconnect
        the stream manager simply sends it again. The values come in through the listener like
        those of any other stream. Returns False when nothing was sent.
        """
        if self._stream is None:
            _LOGGER.warning('Live streaming is off: enable it in the integration options first')
            return False
        if self._stream.controller_covers(device.uuid):
            _LOGGER.info('The controller already streams %s, not starting a stream of our own', device.uuid)
            return False
        properties = sorted(device.streamable_properties)
        if not properties:
            _LOGGER.warning('%s has no properties that can be streamed', device.uuid)
            return False
        topic, payload = self._stream.own_subscription(device.uuid, properties)
        _LOGGER.info('Starting live stream %s for %s (%s)', topic, device.uuid, ', '.join(properties))
        self._stream.expect_values(device.uuid)
        self._client.publish(topic, payload, qos=1)
        return True

    def stop_own_stream(self, uuid) -> None:
        """Stop our own stream for this device (not retained, like the subscription)."""
        if self._stream is None:
            return
        topic, payload = self._stream.own_unsubscription(uuid)
        _LOGGER.info('Stopping live stream %s', topic)
        self._client.publish(topic, payload, qos=1)

    def manage_own_streams(self) -> None:
        """Start or renew our own streams where the controller runs none; never touch its streams.

        * A clamp covered by a controller stream gets no stream of ours; if it had one, ours stops.
        * Any other clamp gets one, renewed each run so it does not reach its end_time.
        * The six measuring channels are shared by streams and ReportInstantUsage. A clamp that
          already uses one (ReportInstantUsage on) just swaps it; a clamp that uses none only
          gets a stream while a channel is free, because past six the controller sends nothing.
        """
        if self._stream is None:
            return
        clamps = [device for device in self.get_device_instances(CocoElectricityClampCentralmeter)
                  if device.streamable_properties]
        for device in clamps:
            if self._stream.controller_covers(device.uuid):
                if self._stream.own_stream_active(device.uuid):
                    _LOGGER.info('The controller now streams %s itself, stopping our stream', device.uuid)
                    self.stop_own_stream(device.uuid)
                continue
            in_use = self._measuring_channels_in_use()
            if device.uuid not in in_use and len(in_use) >= STREAM_MEASURING_CHANNELS:
                if device.uuid not in self._stream_channel_warned:
                    self._stream_channel_warned.add(device.uuid)
                    _LOGGER.warning('All %s measuring channels of the controller are in use, not starting a '
                                    'live stream for %s', STREAM_MEASURING_CHANNELS, device.uuid)
                continue
            self._stream_channel_warned.discard(device.uuid)
            self.start_stream(device)

    def _stream_manager_loop(self):
        # Runs STREAM_AUTO_START_DELAY_SECONDS after every (re)connect, then every
        # STREAM_OWN_RENEW_SECONDS, until disconnect.
        while not self._stream_manager_stop.is_set():
            self._stream_manager_wakeup.wait(STREAM_OWN_RENEW_SECONDS)
            if self._stream_manager_wakeup.is_set():
                self._stream_manager_wakeup.clear()
                if self._stream_manager_stop.wait(STREAM_AUTO_START_DELAY_SECONDS):
                    return
            if self._stream_manager_stop.is_set():
                return
            try:
                self.manage_own_streams()
            except Exception:  # pylint: disable=broad-except
                _LOGGER.exception('Managing live streams failed')

    def _start_stream_manager(self):
        """Call on every connect: (re)schedules the check of our own streams."""
        if self._stream is None:
            return
        self._stream_manager_wakeup.set()
        if self._stream_manager_thread is None or not self._stream_manager_thread.is_alive():
            self._stream_manager_thread = threading.Thread(target=self._stream_manager_loop,
                                                           name='nhc2-stream-manager', daemon=True)
            self._stream_manager_thread.start()

    def _on_stream_stale(self, uuid):
        """Called by the listener (watchdog thread) when a streamed device goes silent."""
        device = self._device_instances.get(uuid)
        if device is not None and hasattr(device, 'mark_stream_stale'):
            # The digital meter has no ReportInstantUsage: its sensors go unavailable instead.
            device.mark_stream_stale()
        elif device is not None and hasattr(device, 'enable_report_instant_usage'):
            # is_device_streamed() is now False, so this really sends ReportInstantUsage=True.
            device.enable_report_instant_usage(self)

    def _process_stream_message(self, topic, raw_payload):
        for uuid, prop, value in self._stream.handle_message(topic, raw_payload):
            device = self._device_instances.get(uuid)
            if device is None:
                continue
            if hasattr(device, 'mark_stream_alive'):
                device.mark_stream_alive()
            try:
                # Feed the value through the normal change path, so entities need no changes.
                device.on_change(topic, {DEVICE_DESCRIPTOR_PROPERTIES: [{prop: value}]})
            except Exception as e:
                _LOGGER.debug(f'Failed to apply stream value {prop}={value} to {uuid}')
                _LOGGER.exception(e)

    def _publish_device_control_commands(self):
        while self._keep_thread_running:
            device_commands_to_process = None
            sem.acquire()
            if len(self._device_control_buffer.keys()) > 0:
                device_commands_to_process = self._device_control_buffer
            self._device_control_buffer = {}
            self._device_control_buffer_command_count = 0
            sem.release()
            if device_commands_to_process is not None:
                command = process_device_commands(device_commands_to_process)
                self._activity.command(command)
                _LOGGER.debug(f'→ Publishing device control command: {json.dumps(command)}')
                self._client.publish(
                    self._profile_creation_id + MQTT_TOPIC_SUFFIX_CMD,
                    json.dumps(command),
                    1
                )
            sleep(0.05)

    def add_device_control(self, uuid, property_key, property_value):
        while len(self._device_control_buffer.keys()) >= self._device_control_buffer_size or \
                self._device_control_buffer_command_count >= self._device_control_buffer_command_size:
            pass
        sem.acquire()
        self._device_control_buffer_command_count += 1
        if uuid not in self._device_control_buffer:
            self._device_control_buffer[uuid] = {}
        self._device_control_buffer[uuid][property_key] = property_value
        sem.release()

    def _remove_from_devices_list(self, response):
        changes = False
        devices = extract_devices(response)
        for device in devices:
            self._device_records.pop(device[MQTT_DATA_PARAMS_DEVICES_UUID], None)
            if device[MQTT_DATA_PARAMS_DEVICES_UUID] in self._device_instances:
                _LOGGER.info(f"Removing device {device[MQTT_DATA_PARAMS_DEVICES_UUID]} from devices list")
                self._device_instances.pop(device[MQTT_DATA_PARAMS_DEVICES_UUID])
                changes = True
        return changes

    def _process_devices_list(self, response):
        """Convert the response of devices.list or devices.added into device instances."""
        _LOGGER.debug(f'Received device list: {response}')

        devices = extract_devices(response)
        changes = False
        # A devices list replaces what we knew, devices.added only adds to it
        if response.get(MQTT_DATA_METHOD) != MQTT_DATA_METHOD_DEVICES_ADDED:
            self._device_records = {}

        def remember(device, classname, status, error=None):
            self._device_records[device.get(MQTT_DATA_PARAMS_DEVICES_UUID)] = {
                'status': status, 'class': classname, 'error': error, 'description': device,
            }

        for device in devices:
            classname = None
            try:
                # Try to find the class for the device with the technology included
                # This is the most specific class, as for some devices the technology is important.
                # For example the Generic ZigBee Heating/Cooling Implementation is exposed as CocoThermostatHvac, but it
                # should actually be mapped to CocoGenericHvac, as this is a very similar implementation.
                classname = str.replace(
                    str.title(
                        str.replace(
                            'Coco ' + device["Model"] + ' ' + device["Type"] + ' ' + device["Technology"].lower(),
                            '-',
                            ' '
                        )
                    ),
                    ' ',
                    ''
                )

                # Ignore some devices. These are devices that:
                # * are not supported by the API / MQTT broker
                # * don't have any (usefull) properties
                if classname in [
                    'CocoGenericDomestichotwaterunitInterface',
                    'CocoGenericHvacInterface'
                ]:
                    _LOGGER.debug(f"Skipping {device[MQTT_DATA_PARAMS_DEVICES_UUID]} of {classname}")
                    remember(device, classname, 'skipped')
                    continue

                try:
                    getattr(sys.modules[__name__], classname)
                except AttributeError as e:
                    # Try to find the class for the device, but **without** the technology included
                    classname = str.replace(
                        str.title(
                            str.replace(
                                'Coco ' + device["Model"] + ' ' + device["Type"],
                                '-',
                                ' '
                            )
                        ),
                        ' ',
                        ''
                    )

                # Ignore some devices. These are devices that:
                # * are not supported by the API / MQTT broker
                # * don't have any (usefull) properties
                if classname in [
                    'CocoAvout010VDimmer',
                    'CocoAvout010VFanFan',
                    'CocoAvout110VDimmer',
                    'CocoBatterypoweredmotiondetectorMotiondetector',
                    'CocoBatterypushbuttonx1Smartpanel',
                    'CocoBatterypushbuttonx2Smartpanel',
                    'CocoBatterypushbuttonx4Smartpanel',
                    'CocoChimeRelay',
                    'CocoDalicolorRgbw',
                    'CocoDalidimmerDimmer',
                    'CocoDalidimmergroupDimmer',
                    'CocoDalitunablewhiteandcolorRgbw',
                    'CocoDalitunablewhiteRgbw',
                    'CocoDigitalsensorDigitalsensor',
                    'CocoDimcontrollerSmartpanel',
                    'CocoDimcontrollerfeedbackPanel',
                    'CocoDimcontrollerfeedbackSmartpanel',
                    'CocoDimcontrollerx2FeedbackPanel',
                    'CocoDimcontrollerx2Panel',
                    'CocoDimmerDimmer',
                    'CocoDimmerSmartdimmer',
                    'CocoDoorlockLock',
                    'CocoElectricalheatingHvac',
                    'CocoElectricityPulseCentralmeter',
                    'CocoEnergydisplayPanel',
                    'CocoExtensionbuttonx1Smartextensionpanel',
                    'CocoExternalsystemDigitalsensor',
                    'CocoFanFan',
                    'CocoGenericAudiocontrol',
                    'CocoGenericBrick',
                    'CocoGenericChargingstation',
                    'CocoGenericGatewayfw',
                    'CocoGenericHybridinverter',
                    'CocoGenericLightsensor',
                    'CocoGenericRadio',
                    'CocoGenericStick',
                    'CocoGenericWindsensor',
                    'CocoHeatingcoolingsystemHvac',
                    'CocoHeatingsystemHvac',
                    'CocoIndoormotiondetectorMotiondetector',
                    'CocoLightRelay',
                    'CocoLightSmartrelay',
                    'CocoMinidetectorMotiondetector',
                    'CocoMoodbuttonPanel',
                    'CocoMotorcontrollerfeedbackPanel',
                    'CocoMotorcontrollerfeedbackSmartpanel',
                    'CocoMotorcontrollerPanel',
                    'CocoMotorcontrollerSmartpanel',
                    'CocoMotorcontrollerx2FeedbackPanel',
                    'CocoMotorcontrollerx2Panel',
                    'CocoNhc2301RTouchswitch',
                    'CocoNhc24Touchswitch',
                    'CocoNhcGasmeter',
                    'CocoOutdoormotiondetectorMotiondetector',
                    'CocoPumpHvac',
                    'CocoPushbuttonx1FeedbackPanel',
                    'CocoPushbuttonx2FeedbackPanel',
                    'CocoPushbuttonx4FeedbackPanel',
                    'CocoPushbuttonx6FeedbackPanel',
                    'CocoPushbuttonx1FeedbackSmartpanel',
                    'CocoPushbuttonx2FeedbackSmartpanel',
                    'CocoPushbuttonx4FeedbackSmartpanel',
                    'CocoPushbuttonx1Panel',
                    'CocoPushbuttonx2Panel',
                    'CocoPushbuttonx4Panel',
                    'CocoPushbuttonx6Panel',
                    'CocoPushbuttonx4Pushbuttoninterface',
                    'CocoPushbuttonx1Smartpanel',
                    'CocoPushbuttonx2Smartpanel',
                    'CocoRemotex1Easywavepanel',
                    'CocoRemotex1Panel',
                    'CocoRemotex4Easywavepanel',
                    'CocoRemotex4Panel',
                    'CocoRemotex15Easywavepanel',
                    'CocoRemotex15Panel',
                    'CocoRolldownshutterSmartmotor',
                    'CocoRolldownshutterMotor',
                    'CocoSocketRelay',
                    'CocoSunblindMotor',
                    'CocoSunblindSmartmotor',
                    'CocoSwitchedFanRelay',
                    'CocoSwitchedGenericRelay',
                    'CocoVdsVds',
                    'CocoVeluxKlf200Motor',
                    'CocoVenetianblindMotor',
                    'CocoVentilationcontrollerfeedbackPanel',
                    'CocoZonevalveHvac'
                ]:
                    _LOGGER.debug(f"Skipping {device[MQTT_DATA_PARAMS_DEVICES_UUID]} of {classname}")
                    remember(device, classname, 'skipped')
                    continue

                if (not device.get(MQTT_DATA_PARAMS_DEVICES_PROPERTIES) and classname in [
                    'CocoGenericFan'
                ]):
                    _LOGGER.debug(f"Skipping {device[MQTT_DATA_PARAMS_DEVICES_UUID]} of {classname} - no properties")
                    remember(device, classname, 'skipped')
                    continue

                device_class = getattr(sys.modules[__name__], classname, None)
                if device_class is None:
                    # Niko keeps adding device types and the skip list above
                    # only covers the ones we know about, so a type we have no
                    # class for is unsupported rather than broken. Say so once
                    # per type -- these reports are how device support grows --
                    # and then stop repeating it on every devices.list.
                    remember(device, classname, 'unsupported')
                    if classname in self._unsupported_classnames:
                        _LOGGER.debug(
                            f"Skipping {device[MQTT_DATA_PARAMS_DEVICES_UUID]} "
                            f"of unsupported device type {classname}"
                        )
                    else:
                        self._unsupported_classnames.add(classname)
                        _LOGGER.warning(
                            f"Device type {classname} is not supported yet, "
                            f"skipping {device[MQTT_DATA_PARAMS_DEVICES_UUID]}. "
                            f"Please report it with the diagnostics of the integration so it can be added: "
                            f"https://github.com/joleys/niko-home-control-II#download-diagnostics"
                        )
                    continue

                instance = device_class(json_to_map(device))
                self._device_instances[instance.uuid] = instance
                remember(device, classname, 'supported')
                _LOGGER.debug(f"Added device {instance.uuid} of class {classname}")
                changes = True
            except Exception as e:
                remember(device, classname, 'failed', f'{type(e).__name__}: {e}')
                _LOGGER.warning(f"Could not add device of class {classname}: {e}")

        return changes

    def set_devices_list_callback(self, callback):
        self._devices_list_callback = callback

    def set_systeminfo_callback(self, callback):
        self._system_info_callback = callback
