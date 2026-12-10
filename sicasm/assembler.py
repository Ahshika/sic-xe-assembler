"""Two-pass assembler for SIC and SIC/XE (Beck, chapter 2).

Pass 1 assigns addresses (LOCCTR), builds SYMTAB / LITTAB, and produces the
intermediate file. Pass 2 reads the intermediate lines, generates object
code using OPTAB and SYMTAB, and builds the H/T/M/E object program.

Every generated line also carries a plain-English explanation of how its
address (pass 1) and object code (pass 2) were computed, so the output can
be used for studying, not only for checking answers.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .expressions import ExpressionError, UndefinedSymbol, Value, evaluate, parse_number
from .optab import OPTAB, REGISTERS, XE_DIRECTIVES, OpInfo, lookup
from .parser import SourceLine, parse_source

SIC = "SIC"
SICXE = "SIC/XE"

MEMORY_SIZE = {SIC: 1 << 15, SICXE: 1 << 20}   # 32 KB / 1 MB
MAX_TEXT_BYTES = 30                            # 0x1E bytes per T record


# --------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------

@dataclass
class Symbol:
    name: str
    value: int
    relative: bool
    line_no: int
    kind: str = "label"   # label | equ | program


@dataclass
class Literal:
    name: str             # as written, e.g. =C'EOF'
    data: bytes
    line_no: int          # first line that referenced it
    address: int | None = None

    @property
    def length(self) -> int:
        return len(self.data)


@dataclass
class Diagnostic:
    line_no: int
    pass_no: int
    message: str
    severity: str = "error"   # error | warning

    def __str__(self) -> str:
        where = f"line {self.line_no}" if self.line_no else "program"
        return f"[{self.severity.upper()}] Pass {self.pass_no}, {where}: {self.message}"


@dataclass
class IntermediateLine:
    source: SourceLine
    loc: int | None = None
    length: int = 0
    kind: str = "comment"        # instruction | directive | literal | comment
    fmt: int | None = None       # 1, 2, 3, 4 for instructions
    info: OpInfo | None = None
    literal: Literal | None = None
    note: str = ""               # pass-1 explanation (how LOCCTR moved)
    obj: bytes = b""             # filled by pass 2
    explanation: list[str] = field(default_factory=list)   # pass-2 explanation
    target: int | None = None    # TA computed in pass 2 (for display)

    @property
    def label(self) -> str:
        return "*" if self.kind == "literal" else self.source.label

    @property
    def mnemonic(self) -> str:
        return self.literal.name if self.kind == "literal" else self.source.mnemonic

    @property
    def operand(self) -> str:
        return "" if self.kind == "literal" else self.source.operand

    @property
    def obj_hex(self) -> str:
        return self.obj.hex().upper()


@dataclass
class TextRecord:
    start: int
    chunks: list[bytes] = field(default_factory=list)

    @property
    def length(self) -> int:
        return sum(len(c) for c in self.chunks)


@dataclass
class ModRecord:
    address: int
    half_bytes: int
    reason: str = ""


@dataclass
class ObjectProgram:
    name: str
    start: int
    length: int
    text: list[TextRecord]
    mods: list[ModRecord]
    entry: int

    def format(self, style: str = "lecture") -> list[str]:
        """Return H/T/M/E records.

        style "lecture": fields separated by '.', name padded with 'X'
                         (H.FIRSTX.001000.000012 as in the course slides).
        style "beck":    fields separated by '^', name padded with spaces.
        """
        sep, pad = (".", "X") if style == "lecture" else ("^", " ")
        name = self.name[:6].ljust(6, pad)
        lines = [f"H{sep}{name}{sep}{self.start:06X}{sep}{self.length:06X}"]
        for t in self.text:
            body = sep.join(c.hex().upper() for c in t.chunks)
            lines.append(f"T{sep}{t.start:06X}{sep}{t.length:02X}{sep}{body}")
        for m in self.mods:
            lines.append(f"M{sep}{m.address:06X}{sep}{m.half_bytes:02X}")
        lines.append(f"E{sep}{self.entry:06X}")
        return lines


@dataclass
class AssemblyResult:
    mode: str
    lines: list[IntermediateLine]
    symtab: dict[str, Symbol]
    littab: list[Literal]
    optab_used: list[OpInfo]
    program_name: str = ""
    start: int = 0
    length: int = 0
    entry: int = 0
    object_program: ObjectProgram | None = None
    diagnostics: list[Diagnostic] = field(default_factory=list)

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "error"]

    @property
    def warnings(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def instruction_addresses(self) -> set[int]:
        return {ln.loc for ln in self.lines if ln.kind == "instruction" and ln.loc is not None}

    def line_at(self, address: int) -> IntermediateLine | None:
        for ln in self.lines:
            if ln.kind == "instruction" and ln.loc == address:
                return ln
        return None


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def h(value: int, width: int = 4) -> str:
    return f"{value & ((1 << (4 * width)) - 1):0{width}X}"


def bits(value: int, width: int) -> str:
    return format(value & ((1 << width) - 1), f"0{width}b")


def parse_constant(text: str) -> bytes:
    """Bytes of a BYTE operand: C'...', X'...' or a decimal 0..255."""
    t = text.strip()
    up = t.upper()
    if up.startswith("C'") and t.endswith("'") and len(t) >= 3:
        body = t[2:-1]
        if not body:
            raise ValueError("Empty character constant")
        try:
            return body.encode("ascii")
        except UnicodeEncodeError as exc:
            raise ValueError(f"Character constant {t} contains non-ASCII characters") from exc
    if up.startswith("X'") and t.endswith("'") and len(t) >= 3:
        body = t[2:-1]
        if not body:
            raise ValueError("Empty hexadecimal constant")
        if any(c not in "0123456789ABCDEFabcdef" for c in body):
            raise ValueError(f"Invalid hexadecimal digit in {t}")
        if len(body) % 2:
            raise ValueError(f"Hex constant {t} must have an even number of digits")
        return bytes.fromhex(body)
    num = parse_number(t)
    if num is not None:
        if not -128 <= num <= 255:
            raise ValueError(f"BYTE value {num} does not fit in one byte")
        return bytes([num & 0xFF])
    raise ValueError(f"Invalid constant '{text}' (expected C'...', X'...' or a number)")


def word_bytes(value: int) -> bytes:
    if not -(1 << 23) <= value <= (1 << 24) - 1:
        raise ValueError(f"Value {value} does not fit in a 24-bit word")
    return (value & 0xFFFFFF).to_bytes(3, "big")


def parse_literal(operand: str) -> bytes:
    """Bytes of a literal operand (=C'..', =X'..' or =number as a word)."""
    body = operand[1:].strip()
    num = parse_number(body)
    if num is not None:
        return word_bytes(num)
    return parse_constant(body)


def split_index(operand: str) -> tuple[str, bool]:
    """'BUFFER,X' -> ('BUFFER', True)."""
    if "," in operand and not operand.upper().startswith(("C'", "X'", "=C'", "=X'")):
        base, _, idx = operand.rpartition(",")
        if idx.strip().upper() == "X":
            return base.strip(), True
    return operand, False


def detect_mode(lines: list[SourceLine]) -> str:
    """SIC/XE if the program uses any XE-only feature, otherwise SIC."""
    for sl in lines:
        if not sl.has_statement or not sl.mnemonic:
            continue
        m = sl.mnemonic
        if m.startswith("+") or m in XE_DIRECTIVES:
            return SICXE
        info = lookup(m)
        if info and info.xe_only:
            return SICXE
        if info and sl.operand[:1] in ("#", "@"):
            return SICXE
    return SIC


# --------------------------------------------------------------------------
# Assembler
# --------------------------------------------------------------------------

class Assembler:
    def __init__(self, source: str, mode: str | None = None):
        self.source_lines = parse_source(source)
        self.mode = mode or detect_mode(self.source_lines)
        if self.mode not in (SIC, SICXE):
            raise ValueError(f"Unknown mode {self.mode!r}")
        self.mem_size = MEMORY_SIZE[self.mode]
        self.symtab: dict[str, Symbol] = {}
        self.littab: list[Literal] = []
        self.lines: list[IntermediateLine] = []
        self.diagnostics: list[Diagnostic] = []
        self.optab_used: dict[str, OpInfo] = {}
        self.program_name = ""
        self.start = 0
        self.length = 0
        self.entry: int | None = None
        self.end_operand = ""
        self.end_line = 0

    # ---- diagnostics -----------------------------------------------------
    def error(self, line_no: int, pass_no: int, msg: str) -> None:
        self.diagnostics.append(Diagnostic(line_no, pass_no, msg))

    def warn(self, line_no: int, pass_no: int, msg: str) -> None:
        self.diagnostics.append(Diagnostic(line_no, pass_no, msg, "warning"))

    # ---- public ----------------------------------------------------------
    def assemble(self) -> AssemblyResult:
        self.pass1()
        self.pass2()
        result = AssemblyResult(
            mode=self.mode,
            lines=self.lines,
            symtab=self.symtab,
            littab=self.littab,
            optab_used=list(self.optab_used.values()),
            program_name=self.program_name,
            start=self.start,
            length=self.length,
            entry=self.entry if self.entry is not None else self.start,
            diagnostics=sorted(self.diagnostics, key=lambda d: (d.line_no, d.pass_no)),
        )
        result.object_program = self.build_object_program()
        return result

    # ======================================================================
    # PASS 1
    # ======================================================================
    def pass1(self) -> None:
        locctr = 0
        highest = 0
        started = False
        ended = False
        pending_literals: list[Literal] = []
        org_saved: int | None = None

        def define(sl: SourceLine, value: int, relative: bool, kind: str = "label") -> None:
            name = sl.label
            if not (name[0].isalpha() and all(c.isalnum() or c == "_" for c in name)):
                self.error(sl.line_no, 1, f"Invalid label '{name}' (must start with a letter and be alphanumeric)")
                return
            if name in self.symtab:
                prev = self.symtab[name]
                self.error(sl.line_no, 1, f"Duplicate symbol '{name}' (already defined on line {prev.line_no})")
                return
            if len(name) > 6:
                self.warn(sl.line_no, 1, f"Label '{name}' is longer than 6 characters")
            self.symtab[name] = Symbol(name, value, relative, sl.line_no, kind)

        def dump_literals(line_no: int, why: str) -> None:
            nonlocal locctr, highest
            for lit in pending_literals:
                lit.address = locctr
                il = IntermediateLine(source=SourceLine(line_no=line_no, raw=f"*  {lit.name}"),
                                      loc=locctr, length=lit.length, kind="literal", literal=lit,
                                      note=f"Literal pool ({why}): {lit.name} placed at {h(locctr)}, "
                                           f"{lit.length} byte(s) -> next LOCCTR = {h(locctr + lit.length)}")
                self.lines.append(il)
                locctr += lit.length
                highest = max(highest, locctr)
            pending_literals.clear()

        for sl in self.source_lines:
            for msg in sl.errors:
                self.error(sl.line_no, 1, msg)
            if not sl.has_statement:
                self.lines.append(IntermediateLine(source=sl, kind="comment"))
                continue
            if ended:
                self.warn(sl.line_no, 1, "Statement after END is ignored")
                self.lines.append(IntermediateLine(source=sl, kind="comment", note="Ignored (after END)"))
                continue
            if not sl.mnemonic:
                self.lines.append(IntermediateLine(source=sl, kind="comment"))
                continue

            mn = sl.mnemonic
            il = IntermediateLine(source=sl, loc=locctr)
            self.lines.append(il)

            # ---- START ----------------------------------------------------
            if mn == "START":
                il.kind = "directive"
                if started:
                    self.error(sl.line_no, 1, "START must be the first statement")
                    continue
                started = True
                start = parse_number(sl.operand + "H") if sl.operand else 0
                if start is None or not 0 <= start < self.mem_size:
                    self.error(sl.line_no, 1, f"Invalid START address '{sl.operand}'")
                    start = 0
                self.start = locctr = highest = start
                il.loc = start
                self.program_name = sl.label
                il.note = f"START: program '{sl.label or '(no name)'}' begins at {h(start)} (operand is hex) -> LOCCTR = {h(start)}"
                if sl.label:
                    define(sl, start, True, "program")
                continue
            if not started:
                started = True
                self.warn(sl.line_no, 1, "No START directive; program assumed to start at 0000")

            # ---- label --------------------------------------------------
            if sl.label and mn != "EQU":
                define(sl, locctr, True)

            info = lookup(mn)
            if info is not None:
                self._pass1_instruction(il, info, pending_literals)
                locctr += il.length
                highest = max(highest, locctr)
            elif mn == "END":
                il.kind = "directive"
                ended = True
                self.end_operand = sl.operand
                self.end_line = sl.line_no
                if sl.label:
                    self.warn(sl.line_no, 1, "Label on END is ignored")
                il.note = "END: end of source program"
                dump_literals(sl.line_no, "END")
                il.loc = None
                # END shows the final LOCCTR (as on the slides)
                il.loc = locctr
            elif mn == "LTORG":
                il.kind = "directive"
                il.note = f"LTORG: place {len(pending_literals)} pending literal(s) here"
                il.loc = None
                dump_literals(sl.line_no, "LTORG")
            elif mn == "EQU":
                il.kind = "directive"
                if not sl.label:
                    self.error(sl.line_no, 1, "EQU requires a label")
                    continue
                try:
                    v = evaluate(sl.operand, self.symtab, locctr)
                except ExpressionError as exc:
                    self.error(sl.line_no, 1, f"EQU: {exc} (symbols in EQU must be defined earlier)")
                    continue
                define(sl, v.value, v.relative, "equ")
                il.loc = v.value
                il.note = f"EQU: {sl.label} = {sl.operand} = {h(v.value)} ({'relative' if v.relative else 'absolute'}); LOCCTR unchanged"
            elif mn == "ORG":
                il.kind = "directive"
                if sl.label:
                    define(sl, locctr, True)
                if sl.operand:
                    try:
                        v = evaluate(sl.operand, self.symtab, locctr)
                    except ExpressionError as exc:
                        self.error(sl.line_no, 1, f"ORG: {exc} (symbols in ORG must be defined earlier)")
                        continue
                    org_saved = locctr
                    locctr = v.value
                    il.note = f"ORG: LOCCTR {h(org_saved)} -> {h(locctr)}"
                else:
                    if org_saved is None:
                        self.error(sl.line_no, 1, "ORG without operand but no previous ORG to return from")
                        continue
                    il.note = f"ORG: LOCCTR restored {h(locctr)} -> {h(org_saved)}"
                    locctr, org_saved = org_saved, None
                il.loc = locctr
            elif mn in ("BASE", "NOBASE"):
                il.kind = "directive"
                il.loc = None
                il.note = f"{mn}: assembler directive for pass 2 only; no memory used"
                if self.mode == SIC:
                    self.error(sl.line_no, 1, f"{mn} is only available on SIC/XE")
            elif mn in ("WORD", "BYTE", "RESW", "RESB"):
                il.kind = "directive"
                self._pass1_storage(il)
                locctr += il.length
                highest = max(highest, locctr)
            else:
                il.kind = "comment"
                self.error(sl.line_no, 1, f"Invalid operation code '{mn}'")

            if locctr > self.mem_size:
                self.error(sl.line_no, 1, f"Program exceeds {self.mode} memory ({h(self.mem_size, 5)} bytes)")

        if not ended:
            self.warn(0, 1, "Missing END directive")
            dump_literals(self.source_lines[-1].line_no if self.source_lines else 0, "end of file")
        self.length = max(highest, locctr) - self.start

    def _pass1_instruction(self, il: IntermediateLine, info: OpInfo, pending: list[Literal]) -> None:
        sl = il.source
        il.kind = "instruction"
        il.info = info
        self.optab_used.setdefault(info.mnemonic, info)
        extended = sl.mnemonic.startswith("+")
        if self.mode == SIC and info.xe_only:
            self.error(sl.line_no, 1, f"{info.mnemonic} is a SIC/XE instruction (not available on standard SIC)")
        if extended:
            if self.mode == SIC:
                self.error(sl.line_no, 1, "Format 4 ('+') is only available on SIC/XE")
            if info.fmt != 3:
                self.error(sl.line_no, 1, f"'+' cannot be used with format {info.fmt} instruction {info.mnemonic}")
        if self.mode == SIC:
            il.fmt = 3
            il.length = 3
        else:
            il.fmt = 4 if extended and info.fmt == 3 else info.fmt
            il.length = il.fmt
        if info.operands == "" and sl.operand:
            self.error(sl.line_no, 1, f"{info.mnemonic} takes no operand")
        why = {1: "format 1 (1 byte)", 2: "format 2 (2 bytes)", 3: "format 3 (3 bytes)",
               4: "format 4 '+' (4 bytes)"}[il.fmt]
        if self.mode == SIC:
            why = "SIC instruction (3 bytes)"
        il.note = f"{info.mnemonic}: {why} -> next LOCCTR = {h(il.loc)} + {il.length} = {h(il.loc + il.length)}"

        if sl.operand.startswith("="):
            name = split_index(sl.operand)[0]
            try:
                data = parse_literal(name)
            except ValueError as exc:
                self.error(sl.line_no, 1, f"Invalid literal {name}: {exc}")
                return
            existing = next((lit for lit in self.littab if lit.name == name), None)
            if existing is None:
                lit = Literal(name, data, sl.line_no)
                self.littab.append(lit)
                pending.append(lit)
                il.note += f"; literal {name} added to LITTAB"

    def _pass1_storage(self, il: IntermediateLine) -> None:
        sl = il.source
        mn = sl.mnemonic
        if mn == "WORD":
            il.length = 3
            il.note = f"WORD: one word (3 bytes) -> next LOCCTR = {h(il.loc)} + 3 = {h(il.loc + 3)}"
        elif mn == "BYTE":
            try:
                il.length = len(parse_constant(sl.operand))
            except ValueError as exc:
                self.error(sl.line_no, 1, str(exc))
                il.length = 0
            il.note = f"BYTE {sl.operand}: {il.length} byte(s) -> next LOCCTR = {h(il.loc)} + {il.length} = {h(il.loc + il.length)}"
        else:
            n = parse_number(sl.operand)
            if n is None:
                try:
                    v = evaluate(sl.operand, self.symtab, None)
                    n = v.value if not v.relative else None
                except ExpressionError:
                    n = None
            if n is None or n < 0:
                self.error(sl.line_no, 1, f"{mn} needs a non-negative decimal count, got '{sl.operand}'")
                n = 0
            size = n * 3 if mn == "RESW" else n
            il.length = size
            calc = f"{n} x 3 = {size}" if mn == "RESW" else f"{n}"
            il.note = (f"{mn} {n}: reserve {calc} bytes (= {size:X}h) -> next LOCCTR = "
                       f"{h(il.loc)} + {size:X} = {h(il.loc + size)}")

    # ======================================================================
    # PASS 2
    # ======================================================================
    def pass2(self) -> None:
        self.base: int | None = None
        self.mods: list[ModRecord] = []
        for il in self.lines:
            sl = il.source
            if il.kind == "literal":
                il.obj = il.literal.data
                il.explanation = [f"Literal {il.literal.name} -> bytes {il.obj_hex} at {h(il.loc)}"]
                continue
            if il.kind == "instruction":
                try:
                    if self.mode == SIC:
                        self._encode_sic(il)
                    else:
                        self._encode_xe(il)
                except (ExpressionError, ValueError) as exc:
                    self.error(sl.line_no, 2, str(exc))
                    il.obj = b""
                continue
            if il.kind != "directive":
                continue
            mn = sl.mnemonic
            try:
                if mn == "WORD":
                    v = evaluate(sl.operand, self.symtab, il.loc)
                    il.obj = word_bytes(v.value)
                    il.explanation = [f"WORD {sl.operand} = {v.value} (decimal) -> 24-bit two's complement {il.obj_hex}"]
                    if v.relative and self.mode == SICXE:
                        self.mods.append(ModRecord(il.loc, 6, f"WORD {sl.operand} holds a relocatable address"))
                elif mn == "BYTE":
                    il.obj = parse_constant(sl.operand)
                    if sl.operand.upper().startswith("C'"):
                        chars = ", ".join(f"'{chr(b)}'={b:02X}" for b in il.obj)
                        il.explanation = [f"Character constant: ASCII codes {chars} -> {il.obj_hex}"]
                    else:
                        il.explanation = [f"Hex/decimal constant -> {il.obj_hex}"]
                elif mn in ("RESW", "RESB"):
                    il.explanation = ["Reserves memory only: no object code (starts a new text record)"]
                elif mn == "BASE":
                    v = evaluate(sl.operand, self.symtab, il.loc)
                    self.base = v.value
                    il.explanation = [f"Assembler will assume register B = {sl.operand} = {h(v.value)} for base-relative addressing"]
                elif mn == "NOBASE":
                    self.base = None
                    il.explanation = ["Base-relative addressing disabled"]
                elif mn == "END":
                    if self.end_operand:
                        v = evaluate(self.end_operand, self.symtab, None)
                        self.entry = v.value
                        il.explanation = [f"Execution starts at {self.end_operand} = {h(v.value)} (E record)"]
                    else:
                        self.entry = self.start
                        il.explanation = [f"No operand: execution starts at program start {h(self.start)}"]
            except (ExpressionError, ValueError) as exc:
                self.error(sl.line_no, 2, str(exc))

    # ---- operand resolution -------------------------------------------------
    def _resolve(self, operand: str, loc: int) -> Value:
        if operand.startswith("="):
            lit = next((x for x in self.littab if x.name == operand), None)
            if lit is None or lit.address is None:
                raise ExpressionError(f"Literal {operand} has no address")
            return Value(lit.address, True)
        return evaluate(operand, self.symtab, loc)

    def _describe_operand(self, operand: str, v: Value) -> str:
        if operand.startswith("="):
            return f"literal {operand} at {h(v.value)}"
        if operand.upper() in self.symtab:
            return f"SYMTAB[{operand}] = {h(v.value)}"
        return f"{operand} = {h(v.value)}"

    # ---- SIC ----------------------------------------------------------------
    def _encode_sic(self, il: IntermediateLine) -> None:
        sl, info = il.source, il.info
        operand = sl.operand
        if operand[:1] in ("#", "@"):
            raise ValueError("Immediate (#) / indirect (@) addressing is only available on SIC/XE")
        expl = [f"OPTAB[{info.mnemonic}] = {info.opcode:02X}"]
        if info.operands == "":
            addr, x = 0, 0
            expl.append("No operand -> address field = 0000")
        else:
            target, indexed = split_index(operand)
            x = 1 if indexed else 0
            v = self._resolve(target, il.loc)
            addr = v.value
            if not 0 <= addr <= 0x7FFF:
                raise ValueError(f"Address {h(addr)} does not fit in 15 bits (SIC address field)")
            expl.append(f"Address: {self._describe_operand(target, v)}")
            if indexed:
                expl.append("Indexed (,X) -> x bit = 1 (adds 8000h to the address field)")
            il.target = addr
        code = (info.opcode << 16) | (x << 15) | addr
        il.obj = code.to_bytes(3, "big")
        expl.append(f"Binary: {bits(info.opcode, 8)} | x={x} | {bits(addr, 15)}")
        expl.append(f"Object code = {info.opcode:02X} + {'8000 + ' if x else ''}{h(addr)} = {il.obj_hex}")
        il.explanation = expl

    # ---- SIC/XE ---------------------------------------------------------------
    def _register(self, name: str) -> int:
        r = REGISTERS.get(name.strip().upper())
        if r is None:
            raise ValueError(f"Invalid register '{name}' (use A, X, L, B, S, T, F, PC, SW)")
        return r

    def _encode_xe(self, il: IntermediateLine) -> None:
        sl, info = il.source, il.info
        if il.fmt == 1:
            il.obj = bytes([info.opcode])
            il.explanation = [f"Format 1: just the opcode OPTAB[{info.mnemonic}] = {info.opcode:02X}"]
            return
        if il.fmt == 2:
            self._encode_format2(il)
            return
        self._encode_format34(il)

    def _encode_format2(self, il: IntermediateLine) -> None:
        sl, info = il.source, il.info
        parts = [p.strip() for p in sl.operand.split(",")] if sl.operand else []
        kind = info.operands
        expected = 1 if kind in ("r1", "n") else 2
        if len(parts) != expected:
            raise ValueError(f"{info.mnemonic} expects operand(s) '{kind}', got '{sl.operand}'")
        if kind == "n":
            n = parse_number(parts[0])
            if n is None or not 0 <= n <= 15:
                raise ValueError(f"SVC number must be 0..15, got '{parts[0]}'")
            r1, r2, desc = n, 0, f"n = {n}"
        elif kind == "r1":
            r1, r2 = self._register(parts[0]), 0
            desc = f"r1 = {parts[0]} = {r1}, r2 = 0"
        elif kind == "r1,n":
            r1 = self._register(parts[0])
            n = parse_number(parts[1])
            if n is None or not 1 <= n <= 16:
                raise ValueError(f"Shift count must be 1..16, got '{parts[1]}'")
            r2 = n - 1
            desc = f"r1 = {parts[0]} = {r1}, n = {n} stored as n-1 = {r2}"
        else:
            r1, r2 = self._register(parts[0]), self._register(parts[1])
            desc = f"r1 = {parts[0]} = {r1}, r2 = {parts[1]} = {r2}"
        il.obj = bytes([info.opcode, (r1 << 4) | r2])
        il.explanation = [
            f"Format 2: opcode OPTAB[{info.mnemonic}] = {info.opcode:02X}",
            f"Registers: {desc}",
            f"Object code = {info.opcode:02X} {r1:X}{r2:X} = {il.obj_hex}",
        ]

    def _encode_format34(self, il: IntermediateLine) -> None:
        sl, info = il.source, il.info
        operand = sl.operand
        extended = il.fmt == 4
        expl = [f"OPTAB[{info.mnemonic}] = {info.opcode:02X} -> first 6 bits {bits(info.opcode >> 2, 6)}"]

        if info.operands == "":     # RSUB
            n = i = 1
            x = b = p = 0
            e = 1 if extended else 0
            disp = 0
            expl.append("No operand: n=1 i=1, displacement 0")
        else:
            n, i, mode_desc = 1, 1, "simple (n=1, i=1)"
            if operand.startswith("#"):
                n, i, mode_desc = 0, 1, "immediate '#' (n=0, i=1): operand value is TA itself"
                operand = operand[1:]
            elif operand.startswith("@"):
                n, i, mode_desc = 1, 0, "indirect '@' (n=1, i=0): TA holds the address of the operand"
                operand = operand[1:]
            operand, indexed = split_index(operand)
            if indexed and (n, i) != (1, 1):
                raise ValueError("Indexing (,X) cannot be combined with immediate or indirect addressing")
            x = 1 if indexed else 0
            expl.append(f"Addressing: {mode_desc}{', indexed x=1' if x else ''}")
            v = self._resolve(operand, il.loc)
            il.target = v.value
            expl.append(f"TA = {self._describe_operand(operand, v)}" + (" (+ X at run time)" if x else ""))

            if extended:
                b = p = 0
                e = 1
                if not 0 <= v.value <= 0xFFFFF:
                    raise ValueError(f"Address {h(v.value, 5)} does not fit in 20 bits")
                disp = v.value
                expl.append(f"Format 4 (e=1): 20-bit address field = {h(disp, 5)}, b=0 p=0")
                if v.relative:
                    self.mods.append(ModRecord(il.loc + 1, 5, f"+{info.mnemonic} {sl.operand}: absolute address must be relocated"))
                    expl.append(f"Relocatable address -> M record at {h(il.loc + 1, 6)}, 05 half-bytes")
            else:
                e = 0
                b, p, disp, how = self._choose_displacement(il, v)
                expl.extend(how)

        if extended:
            code = (((info.opcode >> 2) << 26) | (n << 25) | (i << 24) | (x << 23)
                    | (b << 22) | (p << 21) | (e << 20) | (disp & 0xFFFFF))
            il.obj = code.to_bytes(4, "big")
            expl.append(f"Binary: {bits(info.opcode >> 2, 6)} n={n} i={i} x={x} b={b} p={p} e={e} | {bits(disp, 20)}")
        else:
            code = (((info.opcode >> 2) << 18) | (n << 17) | (i << 16) | (x << 15)
                    | (b << 14) | (p << 13) | (e << 12) | (disp & 0xFFF))
            il.obj = code.to_bytes(3, "big")
            expl.append(f"Binary: {bits(info.opcode >> 2, 6)} n={n} i={i} x={x} b={b} p={p} e={e} | {bits(disp, 12)}")
        first = (info.opcode & 0xFC) | (n << 1) | i
        expl.append(f"First byte = opcode {info.opcode:02X} + n,i ({n}{i}b) = {first:02X}")
        expl.append(f"Object code = {il.obj_hex}")
        il.explanation = expl

    def _choose_displacement(self, il: IntermediateLine, v: Value) -> tuple[int, int, int, list[str]]:
        """Return (b, p, disp, explanation) for a format-3 target value."""
        ta = v.value
        if not v.relative and 0 <= ta <= 0xFFF:
            return 0, 0, ta, [f"Absolute value {h(ta)} fits in 12 bits -> direct, b=0 p=0, disp = {h(ta, 3)}"]
        pc = il.loc + 3
        disp = ta - pc
        if -2048 <= disp <= 2047:
            return 0, 1, disp, [
                f"PC-relative (1st choice): PC = {h(il.loc)} + 3 = {h(pc)}",
                f"disp = TA - PC = {h(ta)} - {h(pc)} = {disp} -> 12-bit {h(disp, 3)} (range -2048..2047 OK), b=0 p=1",
            ]
        how = [f"PC-relative: disp = {h(ta)} - {h(pc)} = {disp} is outside -2048..2047"]
        if self.base is not None:
            bdisp = ta - self.base
            if 0 <= bdisp <= 4095:
                return 1, 0, bdisp, how + [
                    f"Base-relative (2nd choice): B = {h(self.base)}",
                    f"disp = TA - B = {h(ta)} - {h(self.base)} = {bdisp} -> {h(bdisp, 3)} (range 0..4095 OK), b=1 p=0",
                ]
            how.append(f"Base-relative: disp = {h(ta)} - {h(self.base)} = {bdisp} is outside 0..4095")
        else:
            how.append("Base-relative not possible: no BASE directive in effect")
        raise ValueError("; ".join(how) + " -> use format 4 (+) or a BASE directive")

    # ======================================================================
    # Object program
    # ======================================================================
    def build_object_program(self) -> ObjectProgram:
        records: list[TextRecord] = []
        cur: TextRecord | None = None
        next_addr: int | None = None
        for il in self.lines:
            if il.kind in ("comment",):
                continue
            mn = il.source.mnemonic
            if il.kind == "directive" and mn in ("RESW", "RESB", "ORG"):
                cur = None   # gap in memory -> new text record
                continue
            if not il.obj:
                continue
            if cur is None or cur.length + len(il.obj) > MAX_TEXT_BYTES or il.loc != next_addr:
                cur = TextRecord(il.loc)
                records.append(cur)
            cur.chunks.append(il.obj)
            next_addr = il.loc + len(il.obj)
        entry = self.entry if self.entry is not None else self.start
        return ObjectProgram(self.program_name, self.start, self.length, records,
                             list(getattr(self, "mods", [])), entry)


def assemble(source: str, mode: str | None = None) -> AssemblyResult:
    """Assemble SIC or SIC/XE source. ``mode`` None means auto-detect."""
    return Assembler(source, mode).assemble()
