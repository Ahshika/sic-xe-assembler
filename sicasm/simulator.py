"""SIC / SIC/XE machine simulator with an explained execution trace.

The loader copies the H/T/E object program produced by the assembler into
memory, then the CPU fetches, decodes and executes instructions straight
from memory (exactly like real hardware, so self-modifying code works).
Every step is recorded as a :class:`TraceStep` that says how the target
address was formed, what was read, what changed in registers / memory, and
which device I/O happened.

Halting rules (a SIC program has no HALT instruction):
  * RSUB back to the loader (L starts with a sentinel return address),
  * execution reaches an address that the assembler did not emit as an
    instruction (e.g. falls through into RESW/BYTE data or past the end),
  * a jump to itself ("J *"-style idle loop),
  * SVC, a runtime error, or the step limit.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import sicfloat
from .assembler import SIC, SICXE, MEMORY_SIZE, AssemblyResult, h
from .optab import OPCODE_TO_MNEMONIC, OPTAB, REGISTER_NAMES

MASK24 = 0xFFFFFF
RETURN_SENTINEL = 0xFFFFFF          # initial L: "return to the loader / OS"
INT_REGISTERS = ("A", "X", "L", "B", "S", "T")
ALL_REGISTERS = ("A", "X", "L", "B", "S", "T", "F", "PC", "SW")

_WORD_LOADS = {"ADD", "AND", "COMP", "DIV", "LDA", "LDB", "LDL", "LDS", "LDT", "LDX",
               "MUL", "OR", "SUB", "TIX", "LPS", "STI"}
_FLOAT_LOADS = {"ADDF", "SUBF", "MULF", "DIVF", "COMPF", "LDF"}
_WORD_STORES = {"STA": "A", "STB": "B", "STL": "L", "STS": "S", "STT": "T", "STX": "X", "STSW": "SW"}
_LOAD_REG = {"LDA": "A", "LDB": "B", "LDL": "L", "LDS": "S", "LDT": "T", "LDX": "X"}
_JUMPS = {"J", "JEQ", "JGT", "JLT", "JSUB"}


class SimulationError(Exception):
    pass


def s24(v: int) -> int:
    v &= MASK24
    return v - (1 << 24) if v & 0x800000 else v


@dataclass
class TraceStep:
    index: int
    address: int
    raw: bytes
    mnemonic: str
    fmt: int
    source: str
    flags: dict[str, int] | None
    target: int | None
    explanation: list[str] = field(default_factory=list)
    reg_changes: dict[str, tuple] = field(default_factory=dict)
    mem_writes: list[tuple[int, bytes, bytes]] = field(default_factory=list)   # (addr, old, new)
    mem_reads: list[tuple[int, int]] = field(default_factory=list)              # (addr, length)
    io: list[str] = field(default_factory=list)
    output: list[tuple[int, int]] = field(default_factory=list)                 # (device, byte) written by WD
    warnings: list[str] = field(default_factory=list)
    registers: dict[str, object] = field(default_factory=dict)                  # after the step
    halt: str | None = None

    @property
    def raw_hex(self) -> str:
        return self.raw.hex().upper()


class Simulator:
    def __init__(self, result: AssemblyResult, device_input: dict[int, bytes] | None = None,
                 max_steps: int = 10000):
        if result.object_program is None:
            raise SimulationError("Nothing to run: no object program")
        self.result = result
        self.mode = result.mode
        self.mem_size = MEMORY_SIZE[self.mode]
        self.addr_mask = 0x7FFF if self.mode == SIC else 0xFFFFF
        self.memory = bytearray(self.mem_size)
        self.initialized = bytearray(self.mem_size)
        self.regs: dict[str, int] = {r: 0 for r in INT_REGISTERS}
        self.regs["PC"] = 0
        self.F = 0                     # raw 48-bit floating-point register
        self.cc: str = "="
        self.device_input = {k: bytearray(v) for k, v in (device_input or {}).items()}
        self.device_output: dict[int, bytearray] = {}
        self.max_steps = max_steps
        self.steps: list[TraceStep] = []
        self.halted = False
        self.halt_reason = ""
        self.instruction_addresses = result.instruction_addresses()
        self._load()
        self.initial_memory = bytes(self.memory)
        self.initial_initialized = bytes(self.initialized)
        self.initial_registers = self.snapshot()

    # ------------------------------------------------------------------ loader
    def _load(self) -> None:
        op = self.result.object_program
        self.load_log: list[str] = [
            f"H record: program '{op.name}', start {h(op.start, 6)}, length {h(op.length, 6)}"]
        for t in op.text:
            addr = t.start
            data = b"".join(t.chunks)
            if addr + len(data) > self.mem_size:
                raise SimulationError(f"T record at {h(addr, 6)} does not fit in memory")
            self.memory[addr:addr + len(data)] = data
            self.initialized[addr:addr + len(data)] = b"\x01" * len(data)
            self.load_log.append(f"T record: {len(data)} bytes loaded at {h(addr, 6)}..{h(addr + len(data) - 1, 6)}")
        for m in op.mods:
            self.load_log.append(f"M record at {h(m.address, 6)}: no relocation needed "
                                 f"(loaded at the assembled address {h(op.start, 6)})")
        self.regs["PC"] = op.entry
        self.regs["L"] = RETURN_SENTINEL
        self.load_log.append(f"E record: execution begins at {h(op.entry, 6)}; L = {h(RETURN_SENTINEL, 6)} (return to loader)")

    def snapshot(self) -> dict[str, object]:
        snap: dict[str, object] = {r: self.regs[r] for r in INT_REGISTERS}
        snap["PC"] = self.regs["PC"]
        snap["F"] = self.F
        snap["SW"] = self.cc
        return snap

    # ------------------------------------------------------------------ memory
    def _check(self, addr: int, n: int) -> None:
        if addr < 0 or addr + n > self.mem_size:
            raise SimulationError(f"Memory access {h(addr, 6)}..{h(addr + n - 1, 6)} is outside memory "
                                  f"(0..{h(self.mem_size - 1, 6)})")

    def read(self, addr: int, n: int, step: TraceStep) -> int:
        self._check(addr, n)
        step.mem_reads.append((addr, n))
        if not all(self.initialized[addr:addr + n]):
            step.warnings.append(f"Read of uninitialised memory {h(addr, 6)}..{h(addr + n - 1, 6)} "
                                 f"(RESW/RESB area) - value is 0 in this simulator")
        return int.from_bytes(self.memory[addr:addr + n], "big")

    def write(self, addr: int, value: int, n: int, step: TraceStep) -> None:
        self._check(addr, n)
        new = (value & ((1 << (8 * n)) - 1)).to_bytes(n, "big")
        old = bytes(self.memory[addr:addr + n])
        self.memory[addr:addr + n] = new
        self.initialized[addr:addr + n] = b"\x01" * n
        step.mem_writes.append((addr, old, new))

    # --------------------------------------------------------------- registers
    def get_reg(self, num: int) -> int:
        name = REGISTER_NAMES.get(num)
        if name in INT_REGISTERS or name == "PC":
            return self.regs[name]
        raise SimulationError(f"Register {name or num} cannot be used as an integer register here")

    def set_reg(self, name: str, value: int, step: TraceStep) -> None:
        old = self.regs[name]
        self.regs[name] = value & MASK24
        if old != self.regs[name] or name not in step.reg_changes:
            first_old = step.reg_changes.get(name, (old,))[0]
            step.reg_changes[name] = (first_old, self.regs[name])

    def set_cc(self, cc: str, step: TraceStep) -> None:
        old = self.cc
        self.cc = cc
        first_old = step.reg_changes.get("SW", (old,))[0]
        step.reg_changes["SW"] = (first_old, cc)

    def set_f(self, raw: int, step: TraceStep) -> None:
        old = self.F
        self.F = raw & ((1 << 48) - 1)
        step.reg_changes["F"] = (step.reg_changes.get("F", (old,))[0], self.F)

    # -------------------------------------------------------------------- run
    def run(self, max_steps: int | None = None) -> list[TraceStep]:
        limit = max_steps if max_steps is not None else self.max_steps
        while not self.halted:
            if len(self.steps) >= limit:
                self.halted = True
                self.halt_reason = f"Stopped after {limit} steps (step limit - possible infinite loop)"
                if self.steps:
                    self.steps[-1].halt = self.halt_reason
                break
            self.step()
        return self.steps

    def step(self) -> TraceStep | None:
        if self.halted:
            return None
        pc = self.regs["PC"]
        idx = len(self.steps) + 1
        if pc in (RETURN_SENTINEL, RETURN_SENTINEL & self.addr_mask):
            return self._halt_without_step("Program returned to the loader (RSUB with original L)")
        if pc not in self.instruction_addresses:
            where = self._describe_address(pc)
            return self._halt_without_step(f"Execution reached {h(pc, 6)} which is not an instruction "
                                           f"({where}) - program finished")
        step = TraceStep(idx, pc, b"", "?", 0, self._source_at(pc), None, None)
        try:
            self._execute(step)
        except (SimulationError, sicfloat.FloatRangeError, ZeroDivisionError) as exc:
            step.halt = f"Runtime error: {exc}"
            step.explanation.append(f"ERROR: {exc}")
            self.halted = True
            self.halt_reason = step.halt
        step.registers = self.snapshot()
        self.steps.append(step)
        if not self.halted and step.mnemonic in _JUMPS | {"RSUB"} and self.regs["PC"] == pc:
            self.halted = True
            self.halt_reason = f"Jump to itself at {h(pc, 6)} (idle loop) - program finished"
            step.halt = self.halt_reason
        return step

    def _halt_without_step(self, reason: str) -> None:
        self.halted = True
        self.halt_reason = reason
        if self.steps:
            self.steps[-1].halt = reason
        return None

    def _source_at(self, addr: int) -> str:
        ln = self.result.line_at(addr)
        return ln.source.text() if ln else ""

    def _describe_address(self, addr: int) -> str:
        for ln in self.result.lines:
            if ln.loc is not None and ln.length and ln.loc <= addr < ln.loc + ln.length:
                return f"inside '{ln.source.text() or ln.mnemonic}'"
        op = self.result.object_program
        if addr >= op.start + op.length or addr < op.start:
            return "outside the program"
        return "not code"

    # ----------------------------------------------------------------- decode
    def _execute(self, st: TraceStep) -> None:
        pc = st.address
        b0 = self.read(pc, 1, st)
        st.mem_reads.clear()        # instruction fetches are not shown as data reads
        opcode = b0 & 0xFC
        mn = OPCODE_TO_MNEMONIC.get(opcode)
        if mn is None:
            raise SimulationError(f"Invalid opcode {b0:02X} at {h(pc, 6)}")
        info = OPTAB[mn]
        st.mnemonic = mn
        if self.mode == SIC and (info.xe_only or b0 & 3):
            raise SimulationError(f"Byte {b0:02X} at {h(pc, 6)} is not a standard SIC instruction")

        fmt = 3 if self.mode == SIC else info.fmt
        n = i = 1
        x = b = p = e = 0
        sic_style = self.mode == SIC
        if fmt == 3 and self.mode == SICXE:
            ni = b0 & 3
            if ni == 0:
                sic_style = True
            else:
                n, i = ni >> 1, ni & 1
                b1 = self.memory[(pc + 1) % self.mem_size]
                e = (b1 >> 4) & 1
                fmt = 4 if e else 3
        size = {1: 1, 2: 2, 3: 3, 4: 4}[fmt]
        self._check(pc, size)
        raw = bytes(self.memory[pc:pc + size])
        st.raw = raw
        st.fmt = fmt
        word = int.from_bytes(raw, "big")
        next_pc = (pc + size) & MASK24
        old_pc = pc
        self.regs["PC"] = next_pc
        st.explanation.append(f"Fetch {size} byte(s) at {h(pc, 6)}: {st.raw_hex}  ->  {mn} (opcode {opcode:02X}, "
                              f"{'SIC 3-byte' if sic_style and fmt == 3 else f'format {fmt}'})")

        if fmt == 1:
            self._exec_format1(mn, st)
        elif fmt == 2:
            r1, r2 = raw[1] >> 4, raw[1] & 0xF
            self._exec_format2(mn, r1, r2, st)
        else:
            if sic_style:
                x = (word >> 15) & 1
                addr = word & 0x7FFF
                ta = addr + (self.regs["X"] if x else 0)
                st.flags = {"x": x}
                calc = f"TA = address {h(addr)}" + (f" + X({h(self.regs['X'], 6)})" if x else "")
                n = i = 1
            else:
                x, b, p = (word >> (15 if fmt == 3 else 23)) & 1, (word >> (14 if fmt == 3 else 22)) & 1, \
                          (word >> (13 if fmt == 3 else 21)) & 1
                st.flags = {"n": n, "i": i, "x": x, "b": b, "p": p, "e": e}
                if fmt == 4:
                    disp = word & 0xFFFFF
                    ta, calc = disp, f"TA = 20-bit address {h(disp, 5)}"
                else:
                    disp = word & 0xFFF
                    if b and p:
                        raise SimulationError("Invalid flags: b=1 and p=1 together")
                    if p:
                        sd = disp - 0x1000 if disp & 0x800 else disp
                        ta = next_pc + sd
                        calc = f"TA = PC({h(next_pc, 6)}) + disp({sd}) = {h(ta, 6)}"
                    elif b:
                        ta = self.regs["B"] + disp
                        calc = f"TA = B({h(self.regs['B'], 6)}) + disp({h(disp, 3)}) = {h(ta, 6)}"
                    else:
                        ta, calc = disp, f"TA = disp = {h(disp, 3)}"
                if x:
                    calc += f" + X({h(self.regs['X'], 6)})"
                    ta += self.regs["X"]
            ta &= self.addr_mask if not (n == 0 and i == 1) else MASK24
            st.target = ta
            flag_txt = " ".join(f"{k}={v}" for k, v in st.flags.items())
            st.explanation.append(f"Flags: {flag_txt}")
            st.explanation.append(f"{calc}  ->  TA = {h(ta, 6)}")
            self._exec_memory(mn, n, i, ta, st)

        if self.regs["PC"] != old_pc:
            st.reg_changes.setdefault("PC", (old_pc, self.regs["PC"]))
            st.reg_changes["PC"] = (old_pc, self.regs["PC"])

    # ----------------------------------------------------------- operand access
    def _addressing_name(self, n: int, i: int) -> str:
        return {(1, 1): "simple", (0, 1): "immediate", (1, 0): "indirect"}.get((n, i), "simple")

    def _ea(self, n: int, i: int, ta: int, st: TraceStep) -> int:
        """Effective address of the operand (resolves indirection)."""
        if (n, i) == (1, 0):
            ea = self.read(ta, 3, st) & self.addr_mask
            st.explanation.append(f"Indirect: address of operand = M[{h(ta, 6)}] = {h(ea, 6)}")
            return ea
        return ta

    def _load_value(self, n: int, i: int, ta: int, nbytes: int, st: TraceStep) -> int:
        if (n, i) == (0, 1):
            st.explanation.append(f"Immediate: operand = TA = {h(ta, 6)}")
            return ta & ((1 << (8 * nbytes)) - 1)
        ea = self._ea(n, i, ta, st)
        val = self.read(ea, nbytes, st)
        st.explanation.append(f"Operand = M[{h(ea, 6)}..{h(ea + nbytes - 1, 6)}] = {val:0{2 * nbytes}X}")
        return val

    def _store_address(self, n: int, i: int, ta: int, st: TraceStep) -> int:
        if (n, i) == (0, 1):
            raise SimulationError("Store with immediate addressing is meaningless")
        return self._ea(n, i, ta, st)

    # ----------------------------------------------------------- formats 3/4
    def _exec_memory(self, mn: str, n: int, i: int, ta: int, st: TraceStep) -> None:
        R = self.regs
        if mn in _WORD_LOADS:
            v = self._load_value(n, i, ta, 3, st)
            if mn in _LOAD_REG:
                reg = _LOAD_REG[mn]
                self.set_reg(reg, v, st)
                st.explanation.append(f"{reg} <- {h(v, 6)}")
            elif mn in ("ADD", "SUB", "MUL", "DIV", "AND", "OR"):
                a = R["A"]
                if mn == "ADD":
                    res, sym = s24(a) + s24(v), "+"
                elif mn == "SUB":
                    res, sym = s24(a) - s24(v), "-"
                elif mn == "MUL":
                    res, sym = s24(a) * s24(v), "*"
                elif mn == "DIV":
                    if s24(v) == 0:
                        raise ZeroDivisionError("DIV by zero")
                    q = abs(s24(a)) // abs(s24(v))
                    res, sym = (q if (s24(a) >= 0) == (s24(v) >= 0) else -q), "/"
                elif mn == "AND":
                    res, sym = a & v, "&"
                else:
                    res, sym = a | v, "|"
                self.set_reg("A", res, st)
                st.explanation.append(f"A <- A {sym} operand = {s24(a)} {sym} {s24(v)} = {s24(res & MASK24)} "
                                      f"({h(res, 6)})" + ("  [overflow: result truncated to 24 bits]"
                                                          if mn in ("ADD", "SUB", "MUL") and not -(1 << 23) <= res < (1 << 23) else ""))
            elif mn == "COMP":
                self._compare(R["A"], v, "A", st)
            elif mn == "TIX":
                self.set_reg("X", R["X"] + 1, st)
                st.explanation.append(f"X <- X + 1 = {s24(R['X'])}")
                self._compare(R["X"], v, "X", st)
            else:   # LPS, STI: privileged
                st.explanation.append(f"{mn} is privileged (operating-system only); simulated as no operation")
        elif mn in _FLOAT_LOADS:
            v = self._load_value(n, i, ta, 6, st)
            fv, cur = sicfloat.decode(v), sicfloat.decode(self.F)
            if mn == "LDF":
                self.set_f(v, st)
                st.explanation.append(f"F <- {fv}")
            elif mn == "COMPF":
                self.set_cc("<" if cur < fv else "=" if cur == fv else ">", st)
                st.explanation.append(f"Compare F ({cur}) with {fv} -> CC = '{self.cc}'")
            else:
                if mn == "DIVF" and fv == 0:
                    raise ZeroDivisionError("DIVF by zero")
                res = {"ADDF": cur + fv, "SUBF": cur - fv, "MULF": cur * fv, "DIVF": cur / fv if fv else 0}[mn]
                self.set_f(sicfloat.encode(res), st)
                st.explanation.append(f"F <- {cur} {dict(ADDF='+', SUBF='-', MULF='*', DIVF='/')[mn]} {fv} = {res}")
        elif mn in _WORD_STORES:
            ea = self._store_address(n, i, ta, st)
            reg = _WORD_STORES[mn]
            v = self._sw_value() if reg == "SW" else R[reg]
            self.write(ea, v, 3, st)
            st.explanation.append(f"M[{h(ea, 6)}..{h(ea + 2, 6)}] <- {reg} = {h(v, 6)}")
        elif mn == "STCH":
            ea = self._store_address(n, i, ta, st)
            v = R["A"] & 0xFF
            self.write(ea, v, 1, st)
            st.explanation.append(f"M[{h(ea, 6)}] <- rightmost byte of A = {v:02X}{self._char(v)}")
        elif mn == "STF":
            ea = self._store_address(n, i, ta, st)
            self.write(ea, self.F, 6, st)
            st.explanation.append(f"M[{h(ea, 6)}..{h(ea + 5, 6)}] <- F = {self.F:012X}")
        elif mn == "LDCH":
            v = self._load_value(n, i, ta, 1, st)
            self.set_reg("A", (R["A"] & 0xFFFF00) | v, st)
            st.explanation.append(f"Rightmost byte of A <- {v:02X}{self._char(v)}  ->  A = {h(R['A'], 6)}")
        elif mn in _JUMPS:
            dest = self._ea(n, i, ta, st) if (n, i) != (0, 1) else ta
            cond = {"J": True, "JSUB": True, "JEQ": self.cc == "=", "JGT": self.cc == ">", "JLT": self.cc == "<"}[mn]
            if mn == "JSUB":
                self.set_reg("L", R["PC"], st)
                st.explanation.append(f"L <- return address (PC) = {h(R['L'], 6)}")
            if cond:
                R["PC"] = dest
                why = "" if mn in ("J", "JSUB") else f" (CC = '{self.cc}', condition true)"
                st.explanation.append(f"PC <- {h(dest, 6)}{why}  ->  jump")
            else:
                st.explanation.append(f"CC = '{self.cc}' -> condition false, continue at {h(R['PC'], 6)}")
        elif mn == "RSUB":
            R["PC"] = R["L"]
            st.explanation.append(f"PC <- L = {h(R['L'], 6)}" + ("  (return to loader)" if R["L"] == RETURN_SENTINEL else "  (return from subroutine)"))
        elif mn in ("TD", "RD", "WD"):
            dev = self._load_value(n, i, ta, 1, st)
            if mn == "TD":
                self.set_cc("<", st)
                st.explanation.append(f"Test device {dev:02X}: ready -> CC = '<' (simulated devices are always ready)")
            elif mn == "RD":
                buf = self.device_input.get(dev)
                if buf:
                    v = buf.pop(0)
                    st.io.append(f"RD device {dev:02X} -> {v:02X}{self._char(v)}")
                else:
                    v = 0
                    st.io.append(f"RD device {dev:02X}: no more input -> 00 (end of data)")
                self.set_reg("A", (R["A"] & 0xFFFF00) | v, st)
                st.explanation.append(f"Rightmost byte of A <- byte read from device {dev:02X} = {v:02X}{self._char(v)}")
            else:
                v = R["A"] & 0xFF
                self.device_output.setdefault(dev, bytearray()).append(v)
                st.output.append((dev, v))
                st.io.append(f"WD device {dev:02X} <- {v:02X}{self._char(v)}")
                st.explanation.append(f"Write rightmost byte of A ({v:02X}{self._char(v)}) to device {dev:02X}")
        elif mn == "SSK":
            st.explanation.append("SSK is privileged (memory protection); simulated as no operation")
        else:
            raise SimulationError(f"{mn} not implemented")

    def _sw_value(self) -> int:
        # Beck leaves the SW bit layout open; CC is encoded in bits 6-7 here.
        return {"<": 0x40, "=": 0x00, ">": 0x80}[self.cc]

    def _compare(self, left: int, right: int, name: str, st: TraceStep) -> None:
        l, r = s24(left), s24(right)
        cc = "<" if l < r else "=" if l == r else ">"
        self.set_cc(cc, st)
        st.explanation.append(f"Compare {name} ({l}) with {r} -> CC = '{cc}'")

    @staticmethod
    def _char(v: int) -> str:
        return f" ('{chr(v)}')" if 32 <= v < 127 else ""

    # -------------------------------------------------------------- formats 1/2
    def _exec_format1(self, mn: str, st: TraceStep) -> None:
        if mn == "FLOAT":
            v = float(s24(self.regs["A"]))
            self.set_f(sicfloat.encode(v), st)
            st.explanation.append(f"F <- float(A) = {v}")
        elif mn == "FIX":
            v = int(sicfloat.decode(self.F))
            if not -(1 << 23) <= v < (1 << 23):
                raise SimulationError(f"FIX: {v} does not fit in 24 bits")
            self.set_reg("A", v, st)
            st.explanation.append(f"A <- integer part of F = {v}")
        elif mn == "NORM":
            self.set_f(sicfloat.encode(sicfloat.decode(self.F)), st)
            st.explanation.append("F normalised (fraction shifted so its leftmost bit is 1)")
        else:  # HIO, SIO, TIO
            st.explanation.append(f"{mn} is a privileged I/O-channel instruction; simulated as no operation")

    def _exec_format2(self, mn: str, r1: int, r2: int, st: TraceStep) -> None:
        R = self.regs
        n1 = REGISTER_NAMES.get(r1, str(r1))
        n2 = REGISTER_NAMES.get(r2, str(r2))
        st.flags = None
        if mn == "SVC":
            st.explanation.append(f"n = {r1}")
        elif mn in ("CLEAR", "TIXR"):
            st.explanation.append(f"r1 = {r1} ({n1})")
        elif mn in ("SHIFTL", "SHIFTR"):
            st.explanation.append(f"r1 = {r1} ({n1}), n = {r2} + 1 = {r2 + 1}")
        else:
            st.explanation.append(f"r1 = {r1} ({n1}), r2 = {r2} ({n2})")

        def put(num: int, value: int) -> None:
            name = REGISTER_NAMES.get(num)
            if name not in INT_REGISTERS and name != "PC":
                raise SimulationError(f"Register {name or num} cannot be written by {mn}")
            self.set_reg(name, value, st)

        if mn in ("ADDR", "SUBR", "MULR", "DIVR"):
            a, bb = s24(self.get_reg(r2)), s24(self.get_reg(r1))
            if mn == "DIVR" and bb == 0:
                raise ZeroDivisionError("DIVR by zero")
            if mn == "ADDR":
                res, sym = a + bb, "+"
            elif mn == "SUBR":
                res, sym = a - bb, "-"
            elif mn == "MULR":
                res, sym = a * bb, "*"
            else:
                q = abs(a) // abs(bb)
                res, sym = (q if (a >= 0) == (bb >= 0) else -q), "/"
            put(r2, res)
            st.explanation.append(f"{n2} <- {n2} {sym} {n1} = {a} {sym} {bb} = {s24(res & MASK24)}")
        elif mn == "COMPR":
            self._compare(self.get_reg(r1), self.get_reg(r2), f"{n1} with {n2}:", st)
            st.explanation[-1] = f"Compare {n1} ({s24(self.get_reg(r1))}) with {n2} ({s24(self.get_reg(r2))}) -> CC = '{self.cc}'"
        elif mn == "CLEAR":
            put(r1, 0)
            st.explanation.append(f"{n1} <- 0")
        elif mn == "RMO":
            v = self.get_reg(r1)
            put(r2, v)
            st.explanation.append(f"{n2} <- {n1} = {h(v, 6)}")
        elif mn == "TIXR":
            self.set_reg("X", R["X"] + 1, st)
            st.explanation.append(f"X <- X + 1 = {s24(R['X'])}")
            self._compare(R["X"], self.get_reg(r1), "X", st)
        elif mn == "SHIFTL":
            cnt = r2 + 1
            v = self.get_reg(r1)
            res = ((v << cnt) | (v >> (24 - cnt))) & MASK24
            put(r1, res)
            st.explanation.append(f"{n1} <- {n1} circular-shifted left {cnt} bit(s): {h(v, 6)} -> {h(res, 6)}")
        elif mn == "SHIFTR":
            cnt = r2 + 1
            v = self.get_reg(r1)
            res = (s24(v) >> cnt) & MASK24
            put(r1, res)
            st.explanation.append(f"{n1} <- {n1} shifted right {cnt} bit(s), sign bit copied: {h(v, 6)} -> {h(res, 6)}")
        elif mn == "SVC":
            self.halted = True
            self.halt_reason = f"SVC {r1}: supervisor call to the operating system - simulation stops"
            st.halt = self.halt_reason
            st.explanation.append(self.halt_reason)
        else:
            raise SimulationError(f"{mn} not implemented")
