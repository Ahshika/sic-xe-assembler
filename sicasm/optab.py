"""Operation code table (OPTAB) for SIC and SIC/XE.

Source: Beck, "System Software", Appendix A (instruction set).
Each entry records the opcode, the instruction format(s), whether the
instruction exists only on SIC/XE, and a short description that the
tracer reuses when it explains what an instruction did.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class OpInfo:
    mnemonic: str
    opcode: int
    fmt: int              # 1, 2 or 3 (3 means "3 or 4" when prefixed by '+')
    xe_only: bool
    effect: str           # human readable effect (Beck notation)
    operands: str = "m"   # m = memory, "" = none, "r1,r2", "r1", "r1,n", "n"
    privileged: bool = False
    floating: bool = False


def _op(mn, code, fmt, xe, effect, operands="m", privileged=False, floating=False):
    return mn, OpInfo(mn, code, fmt, xe, effect, operands, privileged, floating)


OPTAB: dict[str, OpInfo] = dict([
    _op("ADD", 0x18, 3, False, "A <- (A) + (m..m+2)"),
    _op("ADDF", 0x58, 3, True, "F <- (F) + (m..m+5)", floating=True),
    _op("ADDR", 0x90, 2, True, "r2 <- (r2) + (r1)", "r1,r2"),
    _op("AND", 0x40, 3, False, "A <- (A) & (m..m+2)"),
    _op("CLEAR", 0xB4, 2, True, "r1 <- 0", "r1"),
    _op("COMP", 0x28, 3, False, "(A) : (m..m+2)  -> CC"),
    _op("COMPF", 0x88, 3, True, "(F) : (m..m+5)  -> CC", floating=True),
    _op("COMPR", 0xA0, 2, True, "(r1) : (r2)  -> CC", "r1,r2"),
    _op("DIV", 0x24, 3, False, "A <- (A) / (m..m+2)"),
    _op("DIVF", 0x64, 3, True, "F <- (F) / (m..m+5)", floating=True),
    _op("DIVR", 0x9C, 2, True, "r2 <- (r2) / (r1)", "r1,r2"),
    _op("FIX", 0xC4, 1, True, "A <- (F) [convert to integer]", "", floating=True),
    _op("FLOAT", 0xC0, 1, True, "F <- (A) [convert to floating]", "", floating=True),
    _op("HIO", 0xF4, 1, True, "Halt I/O channel number (A)", "", privileged=True),
    _op("J", 0x3C, 3, False, "PC <- m"),
    _op("JEQ", 0x30, 3, False, "PC <- m if CC set to ="),
    _op("JGT", 0x34, 3, False, "PC <- m if CC set to >"),
    _op("JLT", 0x38, 3, False, "PC <- m if CC set to <"),
    _op("JSUB", 0x48, 3, False, "L <- (PC); PC <- m"),
    _op("LDA", 0x00, 3, False, "A <- (m..m+2)"),
    _op("LDB", 0x68, 3, True, "B <- (m..m+2)"),
    _op("LDCH", 0x50, 3, False, "A[rightmost byte] <- (m)"),
    _op("LDF", 0x70, 3, True, "F <- (m..m+5)", floating=True),
    _op("LDL", 0x08, 3, False, "L <- (m..m+2)"),
    _op("LDS", 0x6C, 3, True, "S <- (m..m+2)"),
    _op("LDT", 0x74, 3, True, "T <- (m..m+2)"),
    _op("LDX", 0x04, 3, False, "X <- (m..m+2)"),
    _op("LPS", 0xD0, 3, True, "Load processor status from m", privileged=True),
    _op("MUL", 0x20, 3, False, "A <- (A) * (m..m+2)"),
    _op("MULF", 0x60, 3, True, "F <- (F) * (m..m+5)", floating=True),
    _op("MULR", 0x98, 2, True, "r2 <- (r2) * (r1)", "r1,r2"),
    _op("NORM", 0xC8, 1, True, "F <- (F) [normalized]", "", floating=True),
    _op("OR", 0x44, 3, False, "A <- (A) | (m..m+2)"),
    _op("RD", 0xD8, 3, False, "A[rightmost byte] <- data from device (m)"),
    _op("RMO", 0xAC, 2, True, "r2 <- (r1)", "r1,r2"),
    _op("RSUB", 0x4C, 3, False, "PC <- (L)", ""),
    _op("SHIFTL", 0xA4, 2, True, "r1 <- (r1) circular left shift n bits", "r1,n"),
    _op("SHIFTR", 0xA8, 2, True, "r1 <- (r1) right shift n bits (sign fill)", "r1,n"),
    _op("SIO", 0xF0, 1, True, "Start I/O channel number (A)", "", privileged=True),
    _op("SSK", 0xEC, 3, True, "Protection key for address m <- (A)", privileged=True),
    _op("STA", 0x0C, 3, False, "m..m+2 <- (A)"),
    _op("STB", 0x78, 3, True, "m..m+2 <- (B)"),
    _op("STCH", 0x54, 3, False, "m <- (A)[rightmost byte]"),
    _op("STF", 0x80, 3, True, "m..m+5 <- (F)", floating=True),
    _op("STI", 0xD4, 3, True, "Interval timer value <- (m..m+2)", privileged=True),
    _op("STL", 0x14, 3, False, "m..m+2 <- (L)"),
    _op("STS", 0x7C, 3, True, "m..m+2 <- (S)"),
    _op("STSW", 0xE8, 3, False, "m..m+2 <- (SW)", privileged=True),
    _op("STT", 0x84, 3, True, "m..m+2 <- (T)"),
    _op("STX", 0x10, 3, False, "m..m+2 <- (X)"),
    _op("SUB", 0x1C, 3, False, "A <- (A) - (m..m+2)"),
    _op("SUBF", 0x5C, 3, True, "F <- (F) - (m..m+5)", floating=True),
    _op("SUBR", 0x94, 2, True, "r2 <- (r2) - (r1)", "r1,r2"),
    _op("SVC", 0xB0, 2, True, "Generate SVC interrupt n", "n"),
    _op("TD", 0xE0, 3, False, "Test device specified by (m)"),
    _op("TIO", 0xF8, 1, True, "Test I/O channel number (A)", "", privileged=True),
    _op("TIX", 0x2C, 3, False, "X <- (X) + 1; (X) : (m..m+2) -> CC"),
    _op("TIXR", 0xB8, 2, True, "X <- (X) + 1; (X) : (r1) -> CC", "r1"),
    _op("WD", 0xDC, 3, False, "Device specified by (m) <- (A)[rightmost byte]"),
])

# Opcode (high 6 bits significant) -> mnemonic, used by the simulator decoder.
# Every SIC/XE opcode is a multiple of 4, so masking the low two bits (n, i)
# recovers the table key.
OPCODE_TO_MNEMONIC: dict[int, str] = {info.opcode: mn for mn, info in OPTAB.items()}

# Register numbers used in format 2 instructions (Beck, section 1.3.2).
REGISTERS: dict[str, int] = {
    "A": 0, "X": 1, "L": 2, "B": 3, "S": 4, "T": 5, "F": 6, "PC": 8, "SW": 9,
}
REGISTER_NAMES: dict[int, str] = {v: k for k, v in REGISTERS.items()}

# Assembler directives (not translated into machine instructions).
DIRECTIVES = frozenset({
    "START", "END", "BYTE", "WORD", "RESB", "RESW",
    "BASE", "NOBASE", "LTORG", "EQU", "ORG",
})

# Directives that only make sense on SIC/XE.
XE_DIRECTIVES = frozenset({"BASE", "NOBASE"})


def lookup(mnemonic: str) -> OpInfo | None:
    """Return OPTAB info for a mnemonic, ignoring a leading '+'."""
    return OPTAB.get(mnemonic.lstrip("+").upper())


def is_keyword(token: str) -> bool:
    """True if token is an instruction mnemonic (optionally '+') or a directive."""
    t = token.upper()
    return t in DIRECTIVES or lookup(t) is not None
