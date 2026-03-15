"""Data logging utility for CSV and XLSX export."""

import csv
import datetime


class DataLogger:
    """Logs measurement data to CSV or XLSX files."""

    def __init__(self, filepath, fmt='csv', columns=None):
        """Initialize the data logger.

        Args:
            filepath: Output file path
            fmt: 'csv' or 'xlsx'
            columns: List of column names to include, e.g.
                     ['timestamp', 'picoscope_ch_a', 'picoscope_ch_b', 'tc08_ch1', ...]
        """
        self.filepath = filepath
        self.fmt = fmt.lower()
        self.columns = columns or ['timestamp']
        self._row_count = 0

        if self.fmt == 'xlsx':
            try:
                from openpyxl import Workbook
                self._wb = Workbook()
                self._ws = self._wb.active
                self._ws.title = "Measurements"
                self._ws.append(self._header_row())
                self._file = None
                self._writer = None
            except ImportError:
                raise RuntimeError("openpyxl is required for XLSX export. Install with: pip install openpyxl")
        else:
            self._file = open(filepath, 'w', newline='')
            self._writer = csv.writer(self._file)
            self._writer.writerow(self._header_row())
            self._wb = None
            self._ws = None

    def _header_row(self):
        """Generate header row from column names."""
        headers = []
        for col in self.columns:
            if col == 'timestamp':
                headers.append('Timestamp')
            elif col == 'picoscope_ch_a':
                headers.append('PicoScope Ch A (mV)')
            elif col == 'picoscope_ch_b':
                headers.append('PicoScope Ch B (mV)')
            elif col.startswith('tc08_ch'):
                ch_num = col.replace('tc08_ch', '')
                headers.append(f'TC-08 Ch {ch_num} (deg)')
            else:
                headers.append(col)
        return headers

    def log_row(self, picoscope_data=None, tc08_data=None):
        """Log a single row of data.

        Args:
            picoscope_data: dict with keys like 'picoscope_ch_a', 'picoscope_ch_b'
            tc08_data: dict with keys like 'tc08_ch1', 'tc08_ch2', etc.
        """
        if picoscope_data is None:
            picoscope_data = {}
        if tc08_data is None:
            tc08_data = {}

        row = []
        for col in self.columns:
            if col == 'timestamp':
                row.append(datetime.datetime.now().isoformat(timespec='milliseconds'))
            elif col in picoscope_data:
                val = picoscope_data[col]
                row.append(f"{val:.4f}" if val is not None else "")
            elif col in tc08_data:
                val = tc08_data[col]
                row.append(f"{val:.2f}" if val is not None else "")
            else:
                row.append("")

        if self.fmt == 'xlsx':
            self._ws.append(row)
        else:
            self._writer.writerow(row)
            self._file.flush()

        self._row_count += 1

    @property
    def row_count(self):
        return self._row_count

    def close(self):
        """Flush and close the output file."""
        if self.fmt == 'xlsx' and self._wb:
            try:
                self._wb.save(self.filepath)
            except Exception:
                pass
            self._wb = None
            self._ws = None
        elif self._file:
            try:
                self._file.close()
            except Exception:
                pass
            self._file = None
            self._writer = None

    def __del__(self):
        self.close()
