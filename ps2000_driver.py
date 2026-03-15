"""PicoScope 2000 Series driver wrapper using picosdk."""

import ctypes
import numpy as np

try:
    from picosdk.ps2000 import ps2000 as ps
    from picosdk.functions import adc2mV, assert_pico2000_ok
    _HAS_PICOSDK = True
except ImportError:
    _HAS_PICOSDK = False


# Wave type constants for signal generator
WAVE_SINE = 0
WAVE_SQUARE = 1
WAVE_TRIANGLE = 2
WAVE_RAMP_UP = 3
WAVE_RAMP_DOWN = 4
WAVE_DC = 5

WAVE_TYPES = {
    'Sine': WAVE_SINE,
    'Square': WAVE_SQUARE,
    'Triangle': WAVE_TRIANGLE,
    'Ramp Up': WAVE_RAMP_UP,
    'Ramp Down': WAVE_RAMP_DOWN,
    'DC Voltage': WAVE_DC,
}

# Voltage range enum mapping (mV -> ps2000 range enum)
RANGE_MAP = {
    20: 1, 50: 2, 100: 3, 200: 4, 500: 5,
    1000: 6, 2000: 7, 5000: 8, 10000: 9, 20000: 10,
}

RANGE_LIST = [20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000]

# Coupling
COUPLING_AC = 0
COUPLING_DC = 1

# Trigger direction
TRIGGER_RISING = 0
TRIGGER_FALLING = 1

# Channel
CHANNEL_A = 0
CHANNEL_B = 1


class PicoScope2000:
    """Wrapper for PicoScope 2000 series (ps2000 API, not ps2000a)."""

    def __init__(self):
        self.handle = None
        self._channel_ranges = {CHANNEL_A: 5000, CHANNEL_B: 5000}  # default 5V
        self._connected = False

    @property
    def connected(self):
        return self._connected

    def open(self):
        """Open connection to the PicoScope 2000."""
        if not _HAS_PICOSDK:
            raise RuntimeError("picosdk package is not installed")
        status = ps.ps2000_open_unit()
        assert_pico2000_ok(status)
        self.handle = ctypes.c_int16(status)
        self._connected = True

    def close(self):
        """Stop and close the PicoScope."""
        if not self._connected:
            return
        try:
            ps.ps2000_stop(self.handle)
        except Exception:
            pass
        try:
            ps.ps2000_close_unit(self.handle)
        except Exception:
            pass
        self._connected = False

    def set_channel(self, channel, enabled=True, coupling=COUPLING_DC, range_mv=5000):
        """Configure a channel.

        Args:
            channel: CHANNEL_A (0) or CHANNEL_B (1)
            enabled: True to enable
            coupling: COUPLING_AC (0) or COUPLING_DC (1)
            range_mv: Voltage range in mV (20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000)
        """
        range_enum = RANGE_MAP.get(range_mv, 8)  # default 5V
        self._channel_ranges[channel] = range_mv
        status = ps.ps2000_set_channel(
            self.handle,
            ctypes.c_int16(channel),
            ctypes.c_int16(1 if enabled else 0),
            ctypes.c_int16(coupling),
            ctypes.c_int16(range_enum),
        )
        assert_pico2000_ok(status)

    def set_trigger(self, source=0, threshold=0, direction=TRIGGER_RISING,
                    delay=0, auto_ms=1000):
        """Configure the trigger.

        Args:
            source: Trigger source (0=ChA, 1=ChB, 5=None)
            threshold: Trigger threshold in ADC counts
            direction: TRIGGER_RISING (0) or TRIGGER_FALLING (1)
            delay: Trigger delay in percent
            auto_ms: Auto-trigger timeout in ms (0 = wait forever)
        """
        status = ps.ps2000_set_trigger(
            self.handle,
            ctypes.c_int16(source),
            ctypes.c_int16(threshold),
            ctypes.c_int16(direction),
            ctypes.c_int16(delay),
            ctypes.c_int16(auto_ms),
        )
        assert_pico2000_ok(status)

    def set_sig_gen(self, offset_uv=0, pk_to_pk_uv=2000000, wave_type=WAVE_SINE,
                    start_freq=1000.0, stop_freq=1000.0, increment=0.0,
                    dwell=0.0, sweep_type=0, sweeps=0):
        """Configure the built-in signal generator.

        Args:
            offset_uv: DC offset in microvolts
            pk_to_pk_uv: Peak-to-peak amplitude in microvolts
            wave_type: Waveform type (0-5)
            start_freq: Start frequency in Hz
            stop_freq: Stop frequency in Hz
            increment: Frequency increment for sweep
            dwell: Time between frequency steps in seconds
            sweep_type: Sweep direction (0=up, 1=down, 2=updown, 3=downup)
            sweeps: Number of sweeps (0 = continuous)
        """
        status = ps.ps2000_set_sig_gen_built_in(
            self.handle,
            ctypes.c_int32(offset_uv),
            ctypes.c_uint32(pk_to_pk_uv),
            ctypes.c_int16(wave_type),
            ctypes.c_float(start_freq),
            ctypes.c_float(stop_freq),
            ctypes.c_float(increment),
            ctypes.c_float(dwell),
            ctypes.c_int16(sweep_type),
            ctypes.c_uint16(sweeps),
        )
        assert_pico2000_ok(status)

    def get_timebase(self, timebase_n, num_samples):
        """Get timebase information.

        Returns:
            (interval_ns, max_samples) or raises on error
        """
        interval = ctypes.c_int32()
        time_units = ctypes.c_int16()
        max_samples = ctypes.c_int32()
        status = ps.ps2000_get_timebase(
            self.handle,
            ctypes.c_int16(timebase_n),
            ctypes.c_int32(num_samples),
            ctypes.byref(interval),
            ctypes.byref(time_units),
            ctypes.c_int16(1),  # oversample
            ctypes.byref(max_samples),
        )
        assert_pico2000_ok(status)
        return interval.value, max_samples.value

    def acquire_block(self, num_samples=1000, timebase=8, oversample=1):
        """Perform a complete block acquisition.

        Returns:
            dict with keys: 'times_ns', 'channel_a_mv', 'channel_b_mv', 'interval_ns'
        """
        # Run block
        time_indisposed = ctypes.c_int32()
        status = ps.ps2000_run_block(
            self.handle,
            ctypes.c_int32(num_samples),
            ctypes.c_int16(timebase),
            ctypes.c_int16(oversample),
            ctypes.byref(time_indisposed),
        )
        assert_pico2000_ok(status)

        # Wait for ready
        while ps.ps2000_ready(self.handle) == 0:
            pass

        # Allocate buffers
        buffer_a = (ctypes.c_int16 * num_samples)()
        buffer_b = (ctypes.c_int16 * num_samples)()
        buffer_c = (ctypes.c_int16 * num_samples)()
        buffer_d = (ctypes.c_int16 * num_samples)()
        times = (ctypes.c_int32 * num_samples)()
        overflow = ctypes.c_int16()

        # Get values
        status = ps.ps2000_get_times_and_values(
            self.handle,
            ctypes.byref(times),
            ctypes.byref(buffer_a),
            ctypes.byref(buffer_b),
            ctypes.byref(buffer_c),
            ctypes.byref(buffer_d),
            ctypes.byref(overflow),
            ctypes.c_int16(0),  # time units
            ctypes.c_int32(num_samples),
        )
        assert_pico2000_ok(status)

        # Convert to mV
        range_a = RANGE_MAP.get(self._channel_ranges[CHANNEL_A], 8)
        range_b = RANGE_MAP.get(self._channel_ranges[CHANNEL_B], 8)

        mv_a = adc2mV(buffer_a, range_a, ctypes.c_int16(32767))
        mv_b = adc2mV(buffer_b, range_b, ctypes.c_int16(32767))

        times_array = np.array([times[i] for i in range(num_samples)], dtype=np.float64)

        return {
            'times_ns': times_array,
            'channel_a_mv': np.array(mv_a, dtype=np.float64),
            'channel_b_mv': np.array(mv_b, dtype=np.float64),
            'overflow': overflow.value,
        }

    @staticmethod
    def compute_dc_rms(data):
        """Compute DC offset and RMS of a signal.

        Args:
            data: numpy array of voltage values in mV

        Returns:
            (dc_value, rms_value) in mV
        """
        data = np.asarray(data, dtype=np.float64)
        dc = np.mean(data)
        rms = np.sqrt(np.mean(data ** 2))
        return dc, rms

    @staticmethod
    def extract_single_tone(data, sample_rate_hz):
        """Extract dominant frequency and amplitude using FFT.

        Args:
            data: numpy array of voltage values in mV
            sample_rate_hz: Sample rate in Hz

        Returns:
            (frequency_hz, amplitude_mv)
        """
        data = np.asarray(data, dtype=np.float64)
        n = len(data)
        if n == 0:
            return 0.0, 0.0

        # Remove DC
        data = data - np.mean(data)

        # FFT
        fft_vals = np.fft.rfft(data)
        fft_mag = np.abs(fft_vals) * 2.0 / n
        freqs = np.fft.rfftfreq(n, d=1.0 / sample_rate_hz)

        # Find peak (skip DC bin)
        if len(fft_mag) > 1:
            peak_idx = np.argmax(fft_mag[1:]) + 1
            return freqs[peak_idx], fft_mag[peak_idx]
        return 0.0, 0.0
