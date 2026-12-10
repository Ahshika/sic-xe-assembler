"""SIC / SIC/XE two-pass assembler and execution tracer."""

from .assembler import SIC, SICXE, AssemblyResult, assemble
from .simulator import Simulator, TraceStep

__all__ = ["SIC", "SICXE", "AssemblyResult", "assemble", "Simulator", "TraceStep"]
__version__ = "1.0.0"
