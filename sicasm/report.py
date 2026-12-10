"""Plain-text renderings of assembler and simulator output.

Used by the command-line tool (written to files) and by the GUI's export.
"""

from __future__ import annotations

import os

from .assembler import AssemblyResult, h
from .simulator import Simulator, s24


def _table(headers: list[str], rows: list[list[str]]) -> str:
    widths = [len(x) for x in headers]
    for r in rows:
        for i, c in enumerate(r):
            widths[i] = max(widths[i], len(c))
    line = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    fmt = lambda r: "| " + " | ".join(c.ljust(widths[i]) for i, c in enumerate(r)) + " |"
    return "\n".join([line, fmt(headers), line, *[fmt(r) for r in rows], line])


def loc_text(ln) -> str:
    return h(ln.loc) if ln.loc is not None else ""


def intermediate_file(res: AssemblyResult) -> str:
    rows = []
    for ln in res.lines:
        if ln.kind == "comment":
            continue
        rows.append([loc_text(ln), ln.label, ln.mnemonic, ln.operand])
    return "INTERMEDIATE FILE (output of Pass 1)\n" + _table(["LOC", "LABEL", "OPCODE", "OPERAND"], rows)


def pass1_explained(res: AssemblyResult) -> str:
    out = ["PASS 1 - HOW EACH ADDRESS WAS ASSIGNED", ""]
    for ln in res.lines:
        if ln.kind == "comment" and not ln.note:
            continue
        out.append(f"{loc_text(ln):>5}  {ln.label:<8} {ln.mnemonic:<8} {ln.operand:<18} ; {ln.note}")
    out.append("")
    out.append(f"Program length = last LOCCTR - start = {h(res.start + res.length)} - {h(res.start)} = {h(res.length)}")
    return "\n".join(out)


def symtab_text(res: AssemblyResult) -> str:
    rows = [[s.name, h(s.value), "relative" if s.relative else "absolute", s.kind, str(s.line_no)]
            for s in res.symtab.values()]
    return "SYMBOL TABLE (SYMTAB)\n" + _table(["SYMBOL", "ADDRESS", "TYPE", "KIND", "LINE"], rows)


def optab_text(res: AssemblyResult) -> str:
    rows = [[o.mnemonic, f"{o.opcode:02X}", "3/4" if o.fmt == 3 and res.mode != "SIC" else str(o.fmt), o.effect]
            for o in res.optab_used]
    return "OPERATION CODE TABLE (OPTAB) - instructions used by this program\n" + \
        _table(["MNEMONIC", "OPCODE", "FORMAT", "EFFECT"], rows)


def littab_text(res: AssemblyResult) -> str:
    if not res.littab:
        return "LITERAL TABLE (LITTAB)\n(no literals)"
    rows = [[l.name, l.data.hex().upper(), str(l.length), h(l.address) if l.address is not None else "?"]
            for l in res.littab]
    return "LITERAL TABLE (LITTAB)\n" + _table(["LITERAL", "VALUE (HEX)", "LENGTH", "ADDRESS"], rows)


def listing_text(res: AssemblyResult) -> str:
    rows = []
    for ln in res.lines:
        if ln.kind == "comment":
            continue
        obj = ln.obj_hex
        if not obj and ln.source.mnemonic in ("RESW", "RESB"):
            obj = "No obj. code"
        rows.append([loc_text(ln), ln.label, ln.mnemonic, ln.operand, obj])
    return "PASS 2 LISTING (with object code)\n" + _table(["LOC", "LABEL", "OPCODE", "OPERAND", "OBJECT CODE"], rows)


def pass2_explained(res: AssemblyResult) -> str:
    out = ["PASS 2 - HOW EACH OBJECT CODE WAS BUILT", ""]
    for ln in res.lines:
        if not ln.explanation:
            continue
        out.append(f"{loc_text(ln):>5}  {ln.label} {ln.mnemonic} {ln.operand}".rstrip() +
                   (f"   =>  {ln.obj_hex}" if ln.obj else ""))
        out.extend(f"         - {e}" for e in ln.explanation)
        out.append("")
    return "\n".join(out)


def object_program_text(res: AssemblyResult, style: str = "lecture") -> str:
    lines = res.object_program.format(style)
    return "\n".join(lines)


def object_program_explained(res: AssemblyResult, style: str = "lecture", include_records: bool = True) -> str:
    op = res.object_program
    out = ["HOW TO READ THE RECORDS", ""]
    out.append(f"H : name = {op.name or '(none)'}, start = {op.start:06X}, length = {op.length:06X}")
    for t in op.text:
        out.append(f"T : start {t.start:06X}, {t.length} bytes ({t.length:02X}h): "
                   + " ".join(c.hex().upper() for c in t.chunks))
    for m in op.mods:
        out.append(f"M : address {m.address:06X}, {m.half_bytes:02X} half-bytes - {m.reason}")
    out.append(f"E : execution starts at {op.entry:06X}")
    if include_records:
        out.append("")
        out.extend(op.format(style))
    return "\n".join(out)


def diagnostics_text(res: AssemblyResult) -> str:
    if not res.diagnostics:
        return "No errors or warnings."
    return "\n".join(str(d) for d in res.diagnostics)


def format_register(name: str, value) -> str:
    if name == "SW":
        return f"CC='{value}'"
    if name == "F":
        from . import sicfloat
        return f"{value:012X} ({sicfloat.decode(value)})"
    return f"{h(value, 6)} ({s24(value)})"


def trace_text(sim: Simulator) -> str:
    out = ["EXECUTION TRACE", "", "Loader:"]
    out.extend(f"  {x}" for x in sim.load_log)
    out.append("")
    for st in sim.steps:
        out.append(f"Step {st.index}:  {h(st.address, 6)}  {st.raw_hex:<8}  {st.source or st.mnemonic}")
        out.extend(f"    {e}" for e in st.explanation)
        for name, (old, new) in st.reg_changes.items():
            out.append(f"    [REG] {name}: {format_register(name, old)} -> {format_register(name, new)}")
        for addr, old, new in st.mem_writes:
            out.append(f"    [MEM] {h(addr, 6)}..{h(addr + len(new) - 1, 6)}: {old.hex().upper()} -> {new.hex().upper()}")
        out.extend(f"    [I/O] {x}" for x in st.io)
        out.extend(f"    [WARNING] {x}" for x in st.warnings)
        if st.halt:
            out.append(f"    [HALT] {st.halt}")
        out.append("")
    out.append(f"Result: {sim.halt_reason or 'not finished'}")
    out.append("Final registers: " + ", ".join(f"{r}={format_register(r, v)}" for r, v in sim.snapshot().items()))
    for dev, data in sim.device_output.items():
        out.append(f"Output device {dev:02X}: {data.hex().upper()}  text: {data.decode('latin-1')!r}")
    return "\n".join(out)


def write_all(res: AssemblyResult, out_dir: str, sim: Simulator | None = None, style: str = "lecture") -> list[str]:
    """Write every output file; returns the list of paths written."""
    os.makedirs(out_dir, exist_ok=True)
    files = {
        "intermediate.txt": intermediate_file(res) + "\n\n" + pass1_explained(res),
        "symtab.txt": symtab_text(res),
        "optab.txt": optab_text(res),
        "littab.txt": littab_text(res),
        "listing.txt": listing_text(res) + "\n\n" + pass2_explained(res),
        "object_program.txt": object_program_text(res, style) + "\n\n" + object_program_explained(res, style, False),
        "errors.txt": diagnostics_text(res),
    }
    if sim is not None:
        files["trace.txt"] = trace_text(sim)
    paths = []
    for name, content in files.items():
        p = os.path.join(out_dir, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(content + "\n")
        paths.append(p)
    return paths
