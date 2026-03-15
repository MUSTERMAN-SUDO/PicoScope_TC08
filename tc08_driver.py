"""USB TC-08 thermocouple data logger driver wrapper using picosdk."""

import ctypes

try:
    from picosdk.usbtc08 import usbtc08 as tc08
    from picosdk.functions import assert_pico2000_ok
    _HAS_PICOSDK = True
except ImportError:
    _HAS_PICOSDK = False


# Thermocouple type constants (ASCII codes used by the API)
TC_TYPES = {
    'B': 66, 'E': 69, 'J': 74, 'K': 75,
    'N': 78, 'R': 82, 'S': 83, 'T': 84,
    'X': 88,   # voltage reading mode
    ' ': 32,   # disabled
}

# Temperature unit constants
UNITS = {
    'CENTIGRADE': 0,
    'FAHRENHEIT': 1,
    'KELVIN': 2,
    'RANKINE': 3,
}

# Number of channels (cold junction + 8 thermocouple channels)
NUM_CHANNELS = 9  # index 0 = cold junction, 1-8 = thermocouple channels


class TC08Driver:
    """Wrapper for Pico USB TC-08 thermocouple data logger."""

    def __init__(self):
        self.handle = None
        self._connected = False
        self._channel_config = {}  # {channel_num: tc_type_char}

    @property
    def connected(self):
        return self._connected

    def open(self):
        """Open connection to the TC-08."""
        if not _HAS_PICOSDK:
            raise RuntimeError("picosdk package is not installed")
        handle = tc08.usb_tc08_open_unit()
        if handle == 0:
            raise RuntimeError("TC-08: No unit found")
        if handle < 0:
            raise RuntimeError(f"TC-08: Failed to open unit (error {handle})")
        self.handle = ctypes.c_int16(handle)
        self._connected = True

    def close(self):
        """Stop and close the TC-08."""
        if not self._connected:
            return
        try:
            tc08.usb_tc08_stop(self.handle)
        except Exception:
            pass
        try:
            tc08.usb_tc08_close_unit(self.handle)
        except Exception:
            pass
        self._connected = False

    def set_mains(self, freq_50hz=True):
        """Set mains rejection frequency.

        Args:
            freq_50hz: True for 50 Hz (Europe), False for 60 Hz (US)
        """
        status = tc08.usb_tc08_set_mains(
            self.handle,
            ctypes.c_int16(0 if freq_50hz else 1),
        )
        if status == 0:
            raise RuntimeError("TC-08: Failed to set mains frequency")

    def set_channel(self, channel_num, tc_type_char='K'):
        """Configure a thermocouple channel.

        Args:
            channel_num: Channel number (0=cold junction, 1-8=thermocouple channels)
            tc_type_char: Thermocouple type character ('K', 'J', 'T', 'E', 'B', 'N', 'R', 'S', 'X', ' ')
                         Use ' ' (space) to disable a channel.
        """
        if channel_num < 0 or channel_num > 8:
            raise ValueError(f"Channel number must be 0-8, got {channel_num}")
        tc_code = TC_TYPES.get(tc_type_char)
        if tc_code is None:
            raise ValueError(f"Unknown thermocouple type: {tc_type_char}")

        status = tc08.usb_tc08_set_channel(
            self.handle,
            ctypes.c_int16(channel_num),
            ctypes.c_int8(tc_code),
        )
        if status == 0:
            raise RuntimeError(f"TC-08: Failed to set channel {channel_num}")

        self._channel_config[channel_num] = tc_type_char

    def configure_channels(self, channel_dict):
        """Configure multiple channels at once.

        Channels not in the dict are disabled.

        Args:
            channel_dict: {channel_num: tc_type_char}, e.g. {1: 'K', 2: 'K', 5: 'T'}
        """
        for ch in range(1, 9):
            tc_type = channel_dict.get(ch, ' ')
            self.set_channel(ch, tc_type)

    def get_single_reading(self, units='CENTIGRADE'):
        """Get a single temperature reading from all channels.

        This is the simplest reading mode, suitable for digital indicators.

        Args:
            units: Temperature units ('CENTIGRADE', 'FAHRENHEIT', 'KELVIN', 'RANKINE')

        Returns:
            list of 9 floats: [cold_junction, ch1, ch2, ..., ch8] in the specified units.
            A value of -999.0 indicates a channel error or disabled channel.
        """
        temp_buffer = (ctypes.c_float * NUM_CHANNELS)()
        overflow = ctypes.c_int16()
        unit_code = UNITS.get(units, 0)

        status = tc08.usb_tc08_get_single(
            self.handle,
            ctypes.byref(temp_buffer),
            ctypes.byref(overflow),
            ctypes.c_int16(unit_code),
        )
        if status == 0:
            raise RuntimeError("TC-08: Failed to get single reading")

        return [temp_buffer[i] for i in range(NUM_CHANNELS)]

    def start_streaming(self, interval_ms=1000):
        """Start streaming mode for continuous data collection.

        Args:
            interval_ms: Sampling interval in milliseconds

        Returns:
            Actual interval used (may differ from requested)
        """
        actual_interval = tc08.usb_tc08_run(
            self.handle,
            ctypes.c_int32(interval_ms),
        )
        if actual_interval == 0:
            raise RuntimeError("TC-08: Failed to start streaming")
        return actual_interval

    def get_streaming_temps(self, buffer_len=1, channel=0, units='CENTIGRADE'):
        """Get temperature data from streaming buffer for one channel.

        Args:
            buffer_len: Number of readings to retrieve
            channel: Channel number (0-8)
            units: Temperature units

        Returns:
            (temperatures, times_ms, overflow) where:
                temperatures: list of float values
                times_ms: list of timestamps in ms
                overflow: overflow flags
        """
        temp_buffer = (ctypes.c_float * buffer_len)()
        times_buffer = (ctypes.c_int32 * buffer_len)()
        overflow = ctypes.c_int16()
        unit_code = UNITS.get(units, 0)

        num_readings = tc08.usb_tc08_get_temp(
            self.handle,
            ctypes.byref(temp_buffer),
            ctypes.byref(times_buffer),
            ctypes.c_int32(buffer_len),
            ctypes.byref(overflow),
            ctypes.c_int16(channel),
            ctypes.c_int16(unit_code),
            ctypes.c_int16(0),  # fill_missing = 0
        )

        temps = [temp_buffer[i] for i in range(num_readings)]
        times = [times_buffer[i] for i in range(num_readings)]
        return temps, times, overflow.value

    def stop(self):
        """Stop streaming mode."""
        tc08.usb_tc08_stop(self.handle)

    def get_info(self, info_type=1):
        """Get device information.

        Args:
            info_type: 1=driver version, 2=kernel version, 3=hardware version,
                      4=variant, 5=batch/serial, 6=calibration date

        Returns:
            Info string
        """
        buf = ctypes.create_string_buffer(256)
        status = tc08.usb_tc08_get_formatted_info(
            self.handle,
            ctypes.byref(buf),
            ctypes.c_int16(256),
        )
        if status == 0:
            return "Unknown"
        return buf.value.decode('utf-8', errors='replace')
