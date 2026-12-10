"""Launcher for the desktop application (used by PyInstaller)."""

import sys

from sicasm.gui import run_gui

if __name__ == "__main__":
    run_gui(sys.argv[1] if len(sys.argv) > 1 else None)
