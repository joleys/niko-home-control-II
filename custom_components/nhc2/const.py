DOMAIN = 'nhc2'
KEY_GATEWAY = 'nhc2_gateway'
KEY_TOKEN_TIMER_CANCEL = 'nhc2_token_timer_cancel'
KEY_STATISTICS_TIMER_CANCEL = 'nhc2_statistics_timer_cancel'
KEY_MEASUREMENTS_CLIENT = 'nhc2_measurements_client'
KEY_STATISTICS_COORDINATOR = 'nhc2_statistics_coordinator'
KEY_RELOAD_SNAPSHOT = 'nhc2_reload_snapshot'
BRAND = 'Niko'

DEFAULT_USERNAME = 'hobby'
DEFAULT_PORT = 8884

SERVICE_SET_LIGHT_BRIGHTNESS = 'set_light_brightness'
ATTR_LIGHT_BRIGHTNESS = 'light_brightness'

SERVICE_SET_LIGHT_COLOR = 'set_light_color'
ATTR_LIGHT_COLOR = 'light_color'

CONF_ENABLE_STATISTICS = 'enable_statistics'
# FOR EVALUATION: receive live clamp values through a stream subscription
CONF_ENABLE_STREAMING = 'enable_streaming'
STREAM_ID_PREFIX = 'ha-nhc2-'
CONF_IMPORT_HISTORICAL_STATISTICS = 'import_statistics'
CONF_HISTORICAL_STATISTICS_IMPORTED = 'historical_statistics_imported'
CONF_PREFIX_LOCATION_IN_DEVICE_NAME = 'prefix_location_in_device_name'

# Properties starting with these prefixes will have their measurements retrieved from REST API
MEASUREMENT_PROPERTIES_FILTER = ['ElectricalEnergy', 'WaterVolume', 'GasVolume', 'GasCost', 'WaterCost']
# How far back to retrieve historical data (in days)
MEASUREMENT_HISTORY_DAYS = 3650  # 10 years
