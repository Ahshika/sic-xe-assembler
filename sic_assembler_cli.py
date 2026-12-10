"""Launcher for the command-line tool (used by PyInstaller)."""

import sys

from sicasm.__main__ import main

if __name__ == "__main__":
    if len(sys.argv) == 1:
        print("usage: sicasm-cli <source.asm> [-o OUT] [--mode auto|sic|xe] [--style lecture|beck] "
              "[--run] [--input F1=TEXT]\n       sicasm-cli --help")
        sys.exit(2)
    sys.exit(main())
