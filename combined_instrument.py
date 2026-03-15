#!/usr/bin/env python3
"""Combined PicoScope 2000 + TC-08 Instrument Application.

Entry point for the combined measurement instrument GUI that integrates
PicoScope 2000 oscilloscope and USB TC-08 thermocouple data logger
functionality into a single application.

Usage:
    python combined_instrument.py
"""

import sys

from gui_app import CombinedInstrumentGUI


def main():
    app = CombinedInstrumentGUI()
    app.mainloop()
    return 0


if __name__ == '__main__':
    sys.exit(main())
