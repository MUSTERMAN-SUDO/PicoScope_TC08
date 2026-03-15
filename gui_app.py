"""Combined PicoScope 2000 + TC-08 GUI application using Tkinter."""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import queue
import time

from ps2000_driver import (
    PicoScope2000, WAVE_TYPES, RANGE_LIST,
    CHANNEL_A, CHANNEL_B, COUPLING_AC, COUPLING_DC,
    TRIGGER_RISING, TRIGGER_FALLING,
)
from tc08_driver import TC08Driver, TC_TYPES, UNITS, NUM_CHANNELS
from data_logger import DataLogger


class DigitalIndicator(tk.Frame):
    """Custom widget mimicking a LabVIEW-style digital indicator."""

    def __init__(self, parent, label_text="Value", unit="", width=12, **kwargs):
        super().__init__(parent, **kwargs)
        self.label = ttk.Label(self, text=label_text, width=14, anchor='e')
        self.label.pack(side='left', padx=(0, 4))
        self.value_var = tk.StringVar(value="---")
        self.display = tk.Label(
            self, textvariable=self.value_var,
            font=('Courier', 14, 'bold'),
            bg='#1a1a2e', fg='#00ff41',
            relief='sunken', bd=2,
            width=width, anchor='e',
            padx=4,
        )
        self.display.pack(side='left')
        if unit:
            self.unit_label = ttk.Label(self, text=unit, width=4)
            self.unit_label.pack(side='left', padx=(2, 0))

    def set_value(self, value, fmt=".2f"):
        if value is None:
            self.value_var.set("---")
        else:
            self.value_var.set(f"{value:{fmt}}")

    def set_error(self):
        self.value_var.set("ERR")


class PicoScopeTab(ttk.Frame):
    """Tab for PicoScope 2000 controls and readings."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self._build_ui()

    def _build_ui(self):
        # --- Left: Channel & Trigger Controls ---
        ctrl_frame = ttk.LabelFrame(self, text="Channel & Trigger Settings", padding=8)
        ctrl_frame.grid(row=0, column=0, padx=5, pady=5, sticky='nsew')

        # Channel A
        ttk.Label(ctrl_frame, text="Channel A", font=('', 10, 'bold')).grid(row=0, column=0, columnspan=2, sticky='w')
        self.ch_a_enable = tk.BooleanVar(value=True)
        ttk.Checkbutton(ctrl_frame, text="Enable", variable=self.ch_a_enable).grid(row=1, column=0, sticky='w')
        self.ch_a_coupling = tk.StringVar(value='DC')
        ttk.Combobox(ctrl_frame, textvariable=self.ch_a_coupling, values=['AC', 'DC'], width=5, state='readonly').grid(row=1, column=1)
        self.ch_a_range = tk.IntVar(value=5000)
        ttk.Label(ctrl_frame, text="Range (mV):").grid(row=2, column=0, sticky='w')
        ttk.Combobox(ctrl_frame, textvariable=self.ch_a_range, values=RANGE_LIST, width=8, state='readonly').grid(row=2, column=1)

        # Channel B
        ttk.Separator(ctrl_frame, orient='horizontal').grid(row=3, column=0, columnspan=2, sticky='ew', pady=4)
        ttk.Label(ctrl_frame, text="Channel B", font=('', 10, 'bold')).grid(row=4, column=0, columnspan=2, sticky='w')
        self.ch_b_enable = tk.BooleanVar(value=True)
        ttk.Checkbutton(ctrl_frame, text="Enable", variable=self.ch_b_enable).grid(row=5, column=0, sticky='w')
        self.ch_b_coupling = tk.StringVar(value='DC')
        ttk.Combobox(ctrl_frame, textvariable=self.ch_b_coupling, values=['AC', 'DC'], width=5, state='readonly').grid(row=5, column=1)
        self.ch_b_range = tk.IntVar(value=5000)
        ttk.Label(ctrl_frame, text="Range (mV):").grid(row=6, column=0, sticky='w')
        ttk.Combobox(ctrl_frame, textvariable=self.ch_b_range, values=RANGE_LIST, width=8, state='readonly').grid(row=6, column=1)

        # Trigger
        ttk.Separator(ctrl_frame, orient='horizontal').grid(row=7, column=0, columnspan=2, sticky='ew', pady=4)
        ttk.Label(ctrl_frame, text="Trigger", font=('', 10, 'bold')).grid(row=8, column=0, columnspan=2, sticky='w')
        self.trig_source = tk.StringVar(value='None')
        ttk.Label(ctrl_frame, text="Source:").grid(row=9, column=0, sticky='w')
        ttk.Combobox(ctrl_frame, textvariable=self.trig_source, values=['Ch A', 'Ch B', 'None'], width=8, state='readonly').grid(row=9, column=1)
        self.trig_threshold = tk.IntVar(value=0)
        ttk.Label(ctrl_frame, text="Threshold (ADC):").grid(row=10, column=0, sticky='w')
        ttk.Entry(ctrl_frame, textvariable=self.trig_threshold, width=8).grid(row=10, column=1)
        self.trig_direction = tk.StringVar(value='Rising')
        ttk.Label(ctrl_frame, text="Direction:").grid(row=11, column=0, sticky='w')
        ttk.Combobox(ctrl_frame, textvariable=self.trig_direction, values=['Rising', 'Falling'], width=8, state='readonly').grid(row=11, column=1)
        self.trig_auto_ms = tk.IntVar(value=1000)
        ttk.Label(ctrl_frame, text="Auto (ms):").grid(row=12, column=0, sticky='w')
        ttk.Entry(ctrl_frame, textvariable=self.trig_auto_ms, width=8).grid(row=12, column=1)

        # Acquisition
        ttk.Separator(ctrl_frame, orient='horizontal').grid(row=13, column=0, columnspan=2, sticky='ew', pady=4)
        ttk.Label(ctrl_frame, text="Acquisition", font=('', 10, 'bold')).grid(row=14, column=0, columnspan=2, sticky='w')
        self.timebase = tk.IntVar(value=8)
        ttk.Label(ctrl_frame, text="Timebase:").grid(row=15, column=0, sticky='w')
        ttk.Spinbox(ctrl_frame, from_=0, to=255, textvariable=self.timebase, width=8).grid(row=15, column=1)
        self.num_samples = tk.IntVar(value=1000)
        ttk.Label(ctrl_frame, text="Samples:").grid(row=16, column=0, sticky='w')
        ttk.Entry(ctrl_frame, textvariable=self.num_samples, width=8).grid(row=16, column=1)

        self.btn_acquire = ttk.Button(ctrl_frame, text="Acquire Block", command=self._on_acquire)
        self.btn_acquire.grid(row=17, column=0, columnspan=2, pady=8)

        # --- Center: Signal Generator ---
        sig_frame = ttk.LabelFrame(self, text="Signal Generator", padding=8)
        sig_frame.grid(row=0, column=1, padx=5, pady=5, sticky='nsew')

        self.sig_offset = tk.IntVar(value=0)
        ttk.Label(sig_frame, text="Offset (uV):").grid(row=0, column=0, sticky='w')
        ttk.Entry(sig_frame, textvariable=self.sig_offset, width=12).grid(row=0, column=1)

        self.sig_pkpk = tk.IntVar(value=2000000)
        ttk.Label(sig_frame, text="Pk-Pk (uV):").grid(row=1, column=0, sticky='w')
        ttk.Entry(sig_frame, textvariable=self.sig_pkpk, width=12).grid(row=1, column=1)

        self.sig_wave = tk.StringVar(value='Sine')
        ttk.Label(sig_frame, text="Waveform:").grid(row=2, column=0, sticky='w')
        ttk.Combobox(sig_frame, textvariable=self.sig_wave, values=list(WAVE_TYPES.keys()), width=12, state='readonly').grid(row=2, column=1)

        self.sig_start_freq = tk.DoubleVar(value=1000.0)
        ttk.Label(sig_frame, text="Start Freq (Hz):").grid(row=3, column=0, sticky='w')
        ttk.Entry(sig_frame, textvariable=self.sig_start_freq, width=12).grid(row=3, column=1)

        self.sig_stop_freq = tk.DoubleVar(value=1000.0)
        ttk.Label(sig_frame, text="Stop Freq (Hz):").grid(row=4, column=0, sticky='w')
        ttk.Entry(sig_frame, textvariable=self.sig_stop_freq, width=12).grid(row=4, column=1)

        self.sig_increment = tk.DoubleVar(value=0.0)
        ttk.Label(sig_frame, text="Increment (Hz):").grid(row=5, column=0, sticky='w')
        ttk.Entry(sig_frame, textvariable=self.sig_increment, width=12).grid(row=5, column=1)

        self.sig_dwell = tk.DoubleVar(value=0.0)
        ttk.Label(sig_frame, text="Dwell Time (s):").grid(row=6, column=0, sticky='w')
        ttk.Entry(sig_frame, textvariable=self.sig_dwell, width=12).grid(row=6, column=1)

        self.btn_siggen = ttk.Button(sig_frame, text="Set Signal Generator", command=self._on_set_siggen)
        self.btn_siggen.grid(row=7, column=0, columnspan=2, pady=8)

        # --- Right: Digital Indicators ---
        ind_frame = ttk.LabelFrame(self, text="Measurements", padding=8)
        ind_frame.grid(row=0, column=2, padx=5, pady=5, sticky='nsew')

        self.ind_volt_a = DigitalIndicator(ind_frame, "Voltage A", "mV")
        self.ind_volt_a.pack(pady=2, anchor='w')
        self.ind_volt_b = DigitalIndicator(ind_frame, "Voltage B", "mV")
        self.ind_volt_b.pack(pady=2, anchor='w')

        ttk.Separator(ind_frame, orient='horizontal').pack(fill='x', pady=4)

        self.ind_dc = DigitalIndicator(ind_frame, "DC Value", "mV")
        self.ind_dc.pack(pady=2, anchor='w')
        self.ind_rms = DigitalIndicator(ind_frame, "RMS Value", "mV")
        self.ind_rms.pack(pady=2, anchor='w')

        ttk.Separator(ind_frame, orient='horizontal').pack(fill='x', pady=4)

        self.ind_freq = DigitalIndicator(ind_frame, "Frequency", "Hz")
        self.ind_freq.pack(pady=2, anchor='w')
        self.ind_amp = DigitalIndicator(ind_frame, "Amplitude", "mV")
        self.ind_amp.pack(pady=2, anchor='w')

        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)
        self.columnconfigure(2, weight=1)

    def _on_acquire(self):
        """Submit block acquisition to worker thread."""
        self.btn_acquire.config(state='disabled')
        self.app.picoscope_queue.put(('acquire', {
            'num_samples': self.num_samples.get(),
            'timebase': self.timebase.get(),
        }))

    def _on_set_siggen(self):
        """Submit signal generator configuration to worker thread."""
        self.app.picoscope_queue.put(('siggen', {
            'offset_uv': self.sig_offset.get(),
            'pk_to_pk_uv': self.sig_pkpk.get(),
            'wave_type': WAVE_TYPES.get(self.sig_wave.get(), 0),
            'start_freq': self.sig_start_freq.get(),
            'stop_freq': self.sig_stop_freq.get(),
            'increment': self.sig_increment.get(),
            'dwell': self.sig_dwell.get(),
        }))

    def update_readings(self, data):
        """Update digital indicators with acquisition results."""
        self.btn_acquire.config(state='normal')
        if data is None:
            return

        # Mean voltage for display
        mean_a = float(data['channel_a_mv'].mean()) if len(data['channel_a_mv']) > 0 else None
        mean_b = float(data['channel_b_mv'].mean()) if len(data['channel_b_mv']) > 0 else None
        self.ind_volt_a.set_value(mean_a)
        self.ind_volt_b.set_value(mean_b)

        # DC/RMS from channel A
        if len(data['channel_a_mv']) > 0:
            dc, rms = PicoScope2000.compute_dc_rms(data['channel_a_mv'])
            self.ind_dc.set_value(dc)
            self.ind_rms.set_value(rms)

            # Single tone extraction
            times = data['times_ns']
            if len(times) > 1:
                dt_s = (times[-1] - times[0]) / (len(times) - 1) / 1e9
                if dt_s > 0:
                    sr = 1.0 / dt_s
                    freq, amp = PicoScope2000.extract_single_tone(data['channel_a_mv'], sr)
                    self.ind_freq.set_value(freq, fmt=".1f")
                    self.ind_amp.set_value(amp)

    def get_channel_config(self):
        """Return current channel configuration for hardware setup."""
        return {
            'ch_a': {
                'enabled': self.ch_a_enable.get(),
                'coupling': COUPLING_DC if self.ch_a_coupling.get() == 'DC' else COUPLING_AC,
                'range_mv': self.ch_a_range.get(),
            },
            'ch_b': {
                'enabled': self.ch_b_enable.get(),
                'coupling': COUPLING_DC if self.ch_b_coupling.get() == 'DC' else COUPLING_AC,
                'range_mv': self.ch_b_range.get(),
            },
            'trigger': {
                'source': {'Ch A': 0, 'Ch B': 1, 'None': 5}.get(self.trig_source.get(), 5),
                'threshold': self.trig_threshold.get(),
                'direction': TRIGGER_RISING if self.trig_direction.get() == 'Rising' else TRIGGER_FALLING,
                'auto_ms': self.trig_auto_ms.get(),
            },
        }


class TC08Tab(ttk.Frame):
    """Tab for TC-08 temperature channels."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.channel_frames = {}
        self.channel_vars = {}       # BooleanVar for enable/disable
        self.tc_type_vars = {}       # StringVar for thermocouple type
        self.temp_indicators = {}    # DigitalIndicator for each channel
        self._build_ui()

    def _build_ui(self):
        # --- Top: Configuration ---
        config_frame = ttk.LabelFrame(self, text="TC-08 Configuration", padding=8)
        config_frame.pack(fill='x', padx=5, pady=5)

        self.mains_var = tk.StringVar(value='50 Hz')
        ttk.Label(config_frame, text="Mains:").pack(side='left', padx=(0, 4))
        ttk.Radiobutton(config_frame, text="50 Hz", variable=self.mains_var, value='50 Hz').pack(side='left')
        ttk.Radiobutton(config_frame, text="60 Hz", variable=self.mains_var, value='60 Hz').pack(side='left', padx=(8, 0))

        self.units_var = tk.StringVar(value='CENTIGRADE')
        ttk.Label(config_frame, text="  Units:").pack(side='left', padx=(16, 4))
        ttk.Combobox(config_frame, textvariable=self.units_var,
                     values=list(UNITS.keys()), width=12, state='readonly').pack(side='left')

        self.btn_connect = ttk.Button(config_frame, text="Connect TC-08", command=self._on_connect)
        self.btn_connect.pack(side='right', padx=4)

        # --- Cold Junction (always visible) ---
        cj_frame = ttk.LabelFrame(self, text="Cold Junction", padding=4)
        cj_frame.pack(fill='x', padx=5, pady=2)
        self.cj_indicator = DigitalIndicator(cj_frame, "Temperature", "\u00b0C")
        self.cj_indicator.pack(anchor='w')

        # --- Channel grid ---
        channels_frame = ttk.LabelFrame(self, text="Thermocouple Channels", padding=4)
        channels_frame.pack(fill='both', expand=True, padx=5, pady=5)

        tc_types_list = [t for t in TC_TYPES.keys() if t != ' ' and t != 'X']

        for ch in range(1, 9):
            frame = ttk.Frame(channels_frame)
            frame.grid(row=ch - 1, column=0, sticky='ew', pady=1)

            enable_var = tk.BooleanVar(value=(ch <= 2))  # default: ch1 & ch2 enabled
            self.channel_vars[ch] = enable_var

            cb = ttk.Checkbutton(frame, text=f"Ch {ch}", variable=enable_var,
                                 command=lambda c=ch: self._on_channel_toggle(c))
            cb.pack(side='left', padx=(0, 8))

            tc_var = tk.StringVar(value='K')
            self.tc_type_vars[ch] = tc_var
            ttk.Combobox(frame, textvariable=tc_var, values=tc_types_list,
                         width=3, state='readonly').pack(side='left', padx=(0, 8))

            indicator = DigitalIndicator(frame, "", "\u00b0C")
            indicator.pack(side='left')

            self.channel_frames[ch] = frame
            self.temp_indicators[ch] = indicator

            # Initially hide disabled channels
            if not enable_var.get():
                frame.grid_remove()

        channels_frame.columnconfigure(0, weight=1)

        # --- Start/Stop ---
        ctrl_frame = ttk.Frame(self)
        ctrl_frame.pack(fill='x', padx=5, pady=5)

        self.reading_interval = tk.IntVar(value=1000)
        ttk.Label(ctrl_frame, text="Interval (ms):").pack(side='left')
        ttk.Spinbox(ctrl_frame, from_=200, to=10000, textvariable=self.reading_interval, width=8).pack(side='left', padx=4)

        self.btn_start = ttk.Button(ctrl_frame, text="Start Reading", command=self._on_start_reading)
        self.btn_start.pack(side='left', padx=4)
        self.btn_stop = ttk.Button(ctrl_frame, text="Stop Reading", command=self._on_stop_reading, state='disabled')
        self.btn_stop.pack(side='left', padx=4)

        self.status_var = tk.StringVar(value="Not connected")
        ttk.Label(ctrl_frame, textvariable=self.status_var).pack(side='right')

    def _on_channel_toggle(self, channel_num):
        """Show/hide a channel row and reconfigure hardware."""
        if self.channel_vars[channel_num].get():
            self.channel_frames[channel_num].grid()
        else:
            self.channel_frames[channel_num].grid_remove()

        # Queue hardware reconfiguration
        self.app.tc08_queue.put(('configure_channel', {
            'channel': channel_num,
            'tc_type': self.tc_type_vars[channel_num].get() if self.channel_vars[channel_num].get() else ' ',
        }))

    def _on_connect(self):
        self.app.tc08_queue.put(('connect', {
            'mains_50hz': self.mains_var.get() == '50 Hz',
        }))

    def _on_start_reading(self):
        self.btn_start.config(state='disabled')
        self.btn_stop.config(state='normal')
        channels = {}
        for ch in range(1, 9):
            if self.channel_vars[ch].get():
                channels[ch] = self.tc_type_vars[ch].get()
        self.app.tc08_queue.put(('start_reading', {
            'channels': channels,
            'units': self.units_var.get(),
            'interval_ms': self.reading_interval.get(),
        }))

    def _on_stop_reading(self):
        self.btn_start.config(state='normal')
        self.btn_stop.config(state='disabled')
        self.app.tc08_queue.put(('stop_reading', {}))

    def update_temperatures(self, temps):
        """Update digital indicators with temperature readings.

        Args:
            temps: list of 9 floats [cold_junction, ch1, ..., ch8]
        """
        if temps is None:
            return
        unit_char = '\u00b0C'
        units = self.units_var.get()
        if units == 'FAHRENHEIT':
            unit_char = '\u00b0F'
        elif units == 'KELVIN':
            unit_char = 'K'
        elif units == 'RANKINE':
            unit_char = '\u00b0R'

        self.cj_indicator.set_value(temps[0])

        for ch in range(1, 9):
            if self.channel_vars[ch].get() and ch < len(temps):
                val = temps[ch]
                if val < -270:  # error value from TC-08
                    self.temp_indicators[ch].set_error()
                else:
                    self.temp_indicators[ch].set_value(val)

    def set_status(self, text):
        self.status_var.set(text)


class DataLoggingTab(ttk.Frame):
    """Tab for data logging configuration."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self._build_ui()

    def _build_ui(self):
        # File path
        path_frame = ttk.LabelFrame(self, text="Output File", padding=8)
        path_frame.pack(fill='x', padx=5, pady=5)

        self.filepath_var = tk.StringVar(value="")
        ttk.Entry(path_frame, textvariable=self.filepath_var, width=50).pack(side='left', fill='x', expand=True, padx=(0, 4))
        ttk.Button(path_frame, text="Browse...", command=self._on_browse).pack(side='left')

        # Format
        fmt_frame = ttk.LabelFrame(self, text="Format", padding=8)
        fmt_frame.pack(fill='x', padx=5, pady=5)

        self.format_var = tk.StringVar(value='CSV')
        ttk.Radiobutton(fmt_frame, text="CSV", variable=self.format_var, value='CSV').pack(side='left')
        ttk.Radiobutton(fmt_frame, text="XLSX (Excel)", variable=self.format_var, value='XLSX').pack(side='left', padx=(16, 0))

        # Columns
        col_frame = ttk.LabelFrame(self, text="Data Columns", padding=8)
        col_frame.pack(fill='x', padx=5, pady=5)

        self.log_timestamp = tk.BooleanVar(value=True)
        ttk.Checkbutton(col_frame, text="Timestamp", variable=self.log_timestamp).grid(row=0, column=0, sticky='w')
        self.log_ch_a = tk.BooleanVar(value=True)
        ttk.Checkbutton(col_frame, text="PicoScope Ch A (mV)", variable=self.log_ch_a).grid(row=0, column=1, sticky='w')
        self.log_ch_b = tk.BooleanVar(value=True)
        ttk.Checkbutton(col_frame, text="PicoScope Ch B (mV)", variable=self.log_ch_b).grid(row=0, column=2, sticky='w')

        self.log_tc = {}
        for ch in range(1, 9):
            var = tk.BooleanVar(value=(ch <= 2))
            self.log_tc[ch] = var
            r = 1 + (ch - 1) // 4
            c = (ch - 1) % 4
            ttk.Checkbutton(col_frame, text=f"TC Ch {ch}", variable=var).grid(row=r, column=c, sticky='w')

        # Start/Stop
        ctrl_frame = ttk.Frame(self)
        ctrl_frame.pack(fill='x', padx=5, pady=5)

        self.btn_start_log = ttk.Button(ctrl_frame, text="Start Logging", command=self._on_start_log)
        self.btn_start_log.pack(side='left', padx=4)
        self.btn_stop_log = ttk.Button(ctrl_frame, text="Stop Logging", command=self._on_stop_log, state='disabled')
        self.btn_stop_log.pack(side='left', padx=4)

        self.log_count_var = tk.StringVar(value="Entries: 0")
        ttk.Label(ctrl_frame, textvariable=self.log_count_var).pack(side='right')

    def _on_browse(self):
        fmt = self.format_var.get()
        if fmt == 'XLSX':
            filetypes = [("Excel files", "*.xlsx"), ("All files", "*.*")]
            default_ext = ".xlsx"
        else:
            filetypes = [("CSV files", "*.csv"), ("All files", "*.*")]
            default_ext = ".csv"
        path = filedialog.asksaveasfilename(defaultextension=default_ext, filetypes=filetypes)
        if path:
            self.filepath_var.set(path)

    def _on_start_log(self):
        filepath = self.filepath_var.get()
        if not filepath:
            messagebox.showwarning("No File", "Please select an output file first.")
            return

        columns = self._get_selected_columns()
        fmt = self.format_var.get().lower()

        try:
            self.app.start_logging(filepath, fmt, columns)
            self.btn_start_log.config(state='disabled')
            self.btn_stop_log.config(state='normal')
        except Exception as e:
            messagebox.showerror("Error", f"Failed to start logging: {e}")

    def _on_stop_log(self):
        self.app.stop_logging()
        self.btn_start_log.config(state='normal')
        self.btn_stop_log.config(state='disabled')

    def _get_selected_columns(self):
        cols = []
        if self.log_timestamp.get():
            cols.append('timestamp')
        if self.log_ch_a.get():
            cols.append('picoscope_ch_a')
        if self.log_ch_b.get():
            cols.append('picoscope_ch_b')
        for ch in range(1, 9):
            if self.log_tc[ch].get():
                cols.append(f'tc08_ch{ch}')
        return cols

    def update_count(self, count):
        self.log_count_var.set(f"Entries: {count}")


class CombinedInstrumentGUI(tk.Tk):
    """Main application combining PicoScope 2000 and TC-08."""

    def __init__(self):
        super().__init__()
        self.title("PicoScope 2000 + TC-08 Combined Instrument")
        self.geometry("1100x650")

        # Device drivers
        self.picoscope = PicoScope2000()
        self.tc08 = TC08Driver()

        # Communication queues
        self.picoscope_queue = queue.Queue()
        self.tc08_queue = queue.Queue()

        # State
        self._tc08_reading = False
        self._tc08_stop_event = threading.Event()
        self._logging = False
        self._data_logger = None
        self._log_count = 0
        self._last_picoscope_data = None
        self._last_tc08_data = None

        # Build tabs
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill='both', expand=True, padx=4, pady=4)

        self.picoscope_tab = PicoScopeTab(self.notebook, self)
        self.notebook.add(self.picoscope_tab, text="PicoScope 2000")

        self.tc08_tab = TC08Tab(self.notebook, self)
        self.notebook.add(self.tc08_tab, text="TC-08 Temperature")

        self.logging_tab = DataLoggingTab(self.notebook, self)
        self.notebook.add(self.logging_tab, text="Data Logging")

        # Status bar
        self.status_var = tk.StringVar(value="Ready")
        status_bar = ttk.Label(self, textvariable=self.status_var, relief='sunken', anchor='w')
        status_bar.pack(fill='x', side='bottom')

        # Connection buttons in menu
        menubar = tk.Menu(self)
        device_menu = tk.Menu(menubar, tearoff=0)
        device_menu.add_command(label="Connect PicoScope", command=self._connect_picoscope)
        device_menu.add_command(label="Disconnect PicoScope", command=self._disconnect_picoscope)
        device_menu.add_separator()
        device_menu.add_command(label="Connect TC-08", command=lambda: self.tc08_tab._on_connect())
        device_menu.add_separator()
        device_menu.add_command(label="Exit", command=self._on_close)
        menubar.add_cascade(label="Device", menu=device_menu)
        self.config(menu=menubar)

        # Start worker threads
        self._ps_thread = threading.Thread(target=self._picoscope_worker, daemon=True)
        self._ps_thread.start()
        self._tc08_thread = threading.Thread(target=self._tc08_worker, daemon=True)
        self._tc08_thread.start()

        # Graceful shutdown
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _connect_picoscope(self):
        self.picoscope_queue.put(('connect', {}))

    def _disconnect_picoscope(self):
        self.picoscope_queue.put(('disconnect', {}))

    def _on_close(self):
        """Graceful shutdown."""
        self._tc08_stop_event.set()
        self.stop_logging()

        # Signal workers to quit
        self.picoscope_queue.put(('quit', {}))
        self.tc08_queue.put(('quit', {}))

        # Close devices
        try:
            self.picoscope.close()
        except Exception:
            pass
        try:
            self.tc08.close()
        except Exception:
            pass

        self.destroy()

    # --- PicoScope Worker Thread ---
    def _picoscope_worker(self):
        while True:
            try:
                cmd, params = self.picoscope_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            if cmd == 'quit':
                break
            elif cmd == 'connect':
                try:
                    self.picoscope.open()
                    # Apply channel configuration
                    config = self.picoscope_tab.get_channel_config()
                    ch_a = config['ch_a']
                    self.picoscope.set_channel(CHANNEL_A, ch_a['enabled'], ch_a['coupling'], ch_a['range_mv'])
                    ch_b = config['ch_b']
                    self.picoscope.set_channel(CHANNEL_B, ch_b['enabled'], ch_b['coupling'], ch_b['range_mv'])
                    trig = config['trigger']
                    self.picoscope.set_trigger(trig['source'], trig['threshold'], trig['direction'], 0, trig['auto_ms'])
                    self.after(0, lambda: self.status_var.set("PicoScope connected"))
                except Exception as e:
                    self.after(0, lambda e=e: self.status_var.set(f"PicoScope error: {e}"))
            elif cmd == 'disconnect':
                try:
                    self.picoscope.close()
                    self.after(0, lambda: self.status_var.set("PicoScope disconnected"))
                except Exception as e:
                    self.after(0, lambda e=e: self.status_var.set(f"PicoScope error: {e}"))
            elif cmd == 'acquire':
                try:
                    data = self.picoscope.acquire_block(
                        num_samples=params['num_samples'],
                        timebase=params['timebase'],
                    )
                    self._last_picoscope_data = data
                    self.after(0, lambda d=data: self.picoscope_tab.update_readings(d))
                    self._log_data_if_active()
                except Exception as e:
                    self.after(0, lambda e=e: self.status_var.set(f"Acquisition error: {e}"))
                    self.after(0, lambda: self.picoscope_tab.update_readings(None))
            elif cmd == 'siggen':
                try:
                    self.picoscope.set_sig_gen(**params)
                    self.after(0, lambda: self.status_var.set("Signal generator configured"))
                except Exception as e:
                    self.after(0, lambda e=e: self.status_var.set(f"SigGen error: {e}"))

    # --- TC-08 Worker Thread ---
    def _tc08_worker(self):
        while True:
            try:
                cmd, params = self.tc08_queue.get(timeout=0.1)
            except queue.Empty:
                # If reading is active, poll for temperatures
                if self._tc08_reading and not self._tc08_stop_event.is_set():
                    try:
                        temps = self.tc08.get_single_reading(self._tc08_units)
                        self._last_tc08_data = temps
                        self.after(0, lambda t=temps: self.tc08_tab.update_temperatures(t))
                        self._log_data_if_active()
                        time.sleep(self._tc08_interval_s)
                    except Exception as e:
                        self.after(0, lambda e=e: self.tc08_tab.set_status(f"Read error: {e}"))
                        time.sleep(1)
                continue

            if cmd == 'quit':
                break
            elif cmd == 'connect':
                try:
                    self.tc08.open()
                    self.tc08.set_mains(params.get('mains_50hz', True))
                    self.after(0, lambda: self.tc08_tab.set_status("Connected"))
                    self.after(0, lambda: self.status_var.set("TC-08 connected"))
                except Exception as e:
                    self.after(0, lambda e=e: self.tc08_tab.set_status(f"Error: {e}"))
            elif cmd == 'configure_channel':
                try:
                    self.tc08.set_channel(params['channel'], params['tc_type'])
                except Exception:
                    pass  # may fail if not connected
            elif cmd == 'start_reading':
                try:
                    channels = params['channels']
                    self.tc08.configure_channels(channels)
                    self._tc08_units = params.get('units', 'CENTIGRADE')
                    self._tc08_interval_s = params.get('interval_ms', 1000) / 1000.0
                    self._tc08_stop_event.clear()
                    self._tc08_reading = True
                    self.after(0, lambda: self.tc08_tab.set_status("Reading..."))
                except Exception as e:
                    self.after(0, lambda e=e: self.tc08_tab.set_status(f"Error: {e}"))
            elif cmd == 'stop_reading':
                self._tc08_reading = False
                self._tc08_stop_event.set()
                self.after(0, lambda: self.tc08_tab.set_status("Stopped"))

    # --- Data Logging ---
    def start_logging(self, filepath, fmt, columns):
        self._data_logger = DataLogger(filepath, fmt=fmt, columns=columns)
        self._logging = True
        self._log_count = 0
        self.status_var.set(f"Logging to {filepath}")

    def stop_logging(self):
        self._logging = False
        if self._data_logger:
            self._data_logger.close()
            self._data_logger = None
        self.status_var.set("Logging stopped")

    def _log_data_if_active(self):
        if not self._logging or not self._data_logger:
            return
        try:
            import numpy as np
            ps_data = {}
            if self._last_picoscope_data:
                ps_data['picoscope_ch_a'] = float(np.mean(self._last_picoscope_data['channel_a_mv']))
                ps_data['picoscope_ch_b'] = float(np.mean(self._last_picoscope_data['channel_b_mv']))
            tc_data = {}
            if self._last_tc08_data:
                for ch in range(1, 9):
                    tc_data[f'tc08_ch{ch}'] = self._last_tc08_data[ch] if ch < len(self._last_tc08_data) else None
            self._data_logger.log_row(ps_data, tc_data)
            self._log_count += 1
            self.after(0, lambda c=self._log_count: self.logging_tab.update_count(c))
        except Exception:
            pass
