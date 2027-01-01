DOMAIN = 'nhc2'
BRAND = 'Niko'

DEFAULT_USERNAME = 'hobby'
DEFAULT_PORT = 8884
DEFAULT_VIDEO_DOOR_STATION_PASSWORD = '123qwe'

SERVICE_SET_LIGHT_BRIGHTNESS = 'set_light_brightness'
ATTR_LIGHT_BRIGHTNESS = 'light_brightness'

SERVICE_SET_LIGHT_COLOR = 'set_light_color'
ATTR_LIGHT_COLOR = 'light_color'

CONF_ENABLE_STATISTICS = 'enable_statistics'
# Read live clamp values from the controller's own streams
CONF_ENABLE_STREAMING = 'enable_streaming'
CONF_IMPORT_HISTORICAL_STATISTICS = 'import_statistics'
CONF_HISTORICAL_STATISTICS_IMPORTED = 'historical_statistics_imported'
CONF_PREFIX_LOCATION_IN_DEVICE_NAME = 'prefix_location_in_device_name'
CONF_VIDEO_DOOR_STATION_PASSWORD = 'video_door_station_password'

# Properties starting with these prefixes will have their measurements retrieved from REST API
MEASUREMENT_PROPERTIES_FILTER = ['ElectricalEnergy', 'WaterVolume', 'GasVolume', 'GasCost', 'WaterCost']
# How far back to retrieve historical data (in days)
MEASUREMENT_HISTORY_DAYS = 3650  # 10 years
