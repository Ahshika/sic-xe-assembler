"""Command-line entry point.

    python -m sicasm                      -> open the GUI
    python -m sicasm prog.asm             -> assemble, write output files to prog_output/
    python -m sicasm prog.asm --run --input F1=HELLO
"""

from __future__ import annotations

import argparse
import os
import sys

from .assembler import SIC, SICXE, assemble
from .report import (diagnostics_text, listing_text, object_program_text, symtab_text,
                     write_all)
from .simulator import SimulationError, Simulator


def parse_devices(spec: str | None) -> dict[int, bytes]:
    """'F1=HELLO;F2=hex:414243' -> {0xF1: b'HELLO', 0xF2: b'ABC'}."""
    devices: dict[int, bytes] = {}
    if not spec:
        return devices
    for part in spec.split(";"):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"Device input '{part}' must look like F1=TEXT")
        dev, _, data = part.partition("=")
        try:
            dev_id = int(dev.strip(), 16)
        except ValueError as exc:
            raise ValueError(f"Device id '{dev}' must be hexadecimal (e.g. F1)") from exc
        if not 0 <= dev_id <= 0xFF:
            raise ValueError(f"Device id '{dev}' must be 00..FF")
        if data.lower().startswith("hex:"):
            devices[dev_id] = bytes.fromhex(data[4:].strip())
        else:
            devices[dev_id] = data.encode("latin-1")
    return devices


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        from .gui import run_gui
        run_gui()
        return 0

    ap = argparse.ArgumentParser(prog="sicasm", description="SIC / SIC-XE two-pass assembler and tracer")
    ap.add_argument("source", help="assembly source file")
    ap.add_argument("-o", "--out", help="output directory (default: <source>_output)")
    ap.add_argument("--mode", choices=["auto", "sic", "xe"], default="auto")
    ap.add_argument("--style", choices=["lecture", "beck"], default="lecture",
                    help="HTE record style: lecture (H.NAMEXX...) or beck (H^NAME  ^...)")
    ap.add_argument("--run", action="store_true", help="also simulate the program and write trace.txt")
    ap.add_argument("--input", help="device input, e.g. \"F1=HELLO WORLD\" or \"F1=hex:48490000\"")
    ap.add_argument("--max-steps", type=int, default=10000)
    args = ap.parse_args(argv)

    try:
        with open(args.source, encoding="utf-8-sig") as f:
            source = f.read()
    except OSError as exc:
        print(f"Cannot read {args.source}: {exc}", file=sys.stderr)
        return 2

    mode = {"auto": None, "sic": SIC, "xe": SICXE}[args.mode]
    res = assemble(source, mode)
    out_dir = args.out or os.path.splitext(args.source)[0] + "_output"

    sim = None
    if args.run:
        if not res.ok:
            print("Not running: the program has assembly errors.", file=sys.stderr)
        else:
            try:
                sim = Simulator(res, parse_devices(args.input), args.max_steps)
                sim.run()
            except (SimulationError, ValueError) as exc:
                print(f"Simulation error: {exc}", file=sys.stderr)
                sim = None

    paths = write_all(res, out_dir, sim, args.style)
    print(f"Mode: {res.mode}")
    print(symtab_text(res))
    print()
    print(listing_text(res))
    print()
    print(object_program_text(res, args.style))
    print()
    print(diagnostics_text(res))
    if sim is not None:
        print(f"\nSimulation: {len(sim.steps)} steps - {sim.halt_reason}")
        for dev, data in sim.device_output.items():
            print(f"Output device {dev:02X}: {data.decode('latin-1')!r}")
    print("\nFiles written:")
    for p in paths:
        print("  " + p)
    return 0 if res.ok else 1


if __name__ == "__main__":
    sys.exit(main())
