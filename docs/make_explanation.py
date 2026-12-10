"""Builds the Arabic step-by-step explanation of the whole project.

    python docs/make_explanation.py <output.html>

The prose is written here; every table of addresses, object codes, records
and trace steps is produced by running the real assembler and simulator on
the example programs, so the numbers in the document always match the code.
"""

from __future__ import annotations

import html
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sicasm import assemble, Simulator                      # noqa: E402
from sicasm.optab import OPTAB, REGISTERS                   # noqa: E402
from sicasm.report import format_register                   # noqa: E402
from sicasm.assembler import h                              # noqa: E402

E = html.escape


# ----------------------------------------------------------------- helpers
def code(text: str, cls: str = "code") -> str:
    return f'<pre class="{cls}" dir="ltr">{E(text.strip(chr(10)))}</pre>'


def numbered(text: str) -> str:
    rows = "".join(f'<tr><td class="ln">{i}</td><td>{E(line) or "&nbsp;"}</td></tr>'
                   for i, line in enumerate(text.splitlines(), 1))
    return f'<div class="src" dir="ltr"><table>{rows}</table></div>'


def table(headers, rows, ltr=True, cls="") -> str:
    d = ' dir="ltr"' if ltr else ""
    head = "".join(f"<th>{E(str(x))}</th>" for x in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="tw"><table class="t {cls}"{d}><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def note(text: str, kind: str = "note") -> str:
    return f'<div class="{kind}">{text}</div>'


def mono(x) -> str:
    return f'<code dir="ltr">{E(str(x))}</code>'


def ltr(x) -> str:
    """A formula that must read left to right inside right-to-left text."""
    return f'<span class="ltr" dir="ltr">{E(str(x))}</span>'


def read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


TOC: list[tuple[str, str, int]] = []


def H(level: int, anchor: str, title: str) -> str:
    TOC.append((anchor, title, level))
    return f'<h{level} id="{anchor}">{title}</h{level}>'


# ----------------------------------------------------------------- example walk-through
def walkthrough(name: str, devices=None, detail_steps: int = 12) -> str:
    src = read(f"examples/{name}")
    res = assemble(src)
    out = []
    out.append("<h4>الكود (المدخل)</h4>")
    out.append(numbered(src))

    # pass 1
    rows = []
    for ln in res.lines:
        if ln.kind == "comment" and not ln.note:
            continue
        rows.append([str(ln.source.line_no) if ln.kind != "literal" else "*",
                     mono(h(ln.loc)) if ln.loc is not None else "",
                     E(ln.label), E(ln.mnemonic), E(ln.operand), E(ln.note)])
    out.append("<h4>Pass 1: الـ LOCCTR لكل سطر (ده الـ Intermediate file + سبب كل عنوان)</h4>")
    out.append(table(["Line", "LOC", "LABEL", "OPCODE", "OPERAND", "إزاي اتحسب (من البرنامج)"], rows))
    out.append(f"<p>طول البرنامج = آخر LOCCTR − عنوان البداية = {mono(h(res.start + res.length))} − "
               f"{mono(h(res.start))} = {mono(h(res.length))} (hex) = {res.length} بايت.</p>")

    # tables
    out.append("<h4>SYMTAB اللي طلعت من Pass 1</h4>")
    out.append(table(["SYMBOL", "ADDRESS", "TYPE", "LINE"],
                     [[E(s.name), mono(h(s.value)), "relative" if s.relative else "absolute", str(s.line_no)]
                      for s in res.symtab.values()]))
    out.append("<h4>OPTAB (الـ instructions اللي البرنامج استخدمها بس)</h4>")
    out.append(table(["MNEMONIC", "OPCODE", "FORMAT", "EFFECT"],
                     [[o.mnemonic, mono(f"{o.opcode:02X}"),
                       "3/4" if o.fmt == 3 and res.mode != "SIC" else str(o.fmt), E(o.effect)]
                      for o in res.optab_used]))
    if res.littab:
        out.append("<h4>LITTAB</h4>")
        out.append(table(["LITERAL", "VALUE", "LENGTH", "ADDRESS"],
                         [[E(l.name), mono(l.data.hex().upper()), str(l.length), mono(h(l.address))]
                          for l in res.littab]))

    # pass 2
    rows = []
    for ln in res.lines:
        if ln.kind == "comment":
            continue
        obj = ln.obj_hex or ("No obj. code" if ln.source.mnemonic in ("RESW", "RESB") else "")
        expl = "<br>".join(E(x) for x in ln.explanation)
        rows.append([mono(h(ln.loc)) if ln.loc is not None else "", E(f"{ln.label} {ln.mnemonic} {ln.operand}".strip()),
                     f"<b>{mono(obj)}</b>" if obj else "", expl])
    out.append("<h4>Pass 2: الـ object code لكل سطر وإزاي اتبنى (من البرنامج)</h4>")
    out.append(table(["LOC", "STATEMENT", "OBJECT CODE", "خطوات الحساب"], rows, cls="small"))

    # object program
    op = res.object_program
    out.append("<h4>الـ Object program (المخرج النهائي للـ assembler)</h4>")
    out.append(code("\n".join(op.format("lecture"))))
    rows = [["H", mono(op.name), mono(f"{op.start:06X}"), mono(f"{op.length:06X}"), "اسم البرنامج، البداية، الطول"]]
    for t in op.text:
        rows.append(["T", mono(f"{t.start:06X}"), mono(f"{t.length:02X}") + f" = {t.length} بايت",
                     mono(" ".join(c.hex().upper() for c in t.chunks)), "عنوان البداية، الطول، الـ object codes"])
    for m in op.mods:
        rows.append(["M", mono(f"{m.address:06X}"), mono(f"{m.half_bytes:02X}"), "", E(m.reason)])
    rows.append(["E", mono(f"{op.entry:06X}"), "", "", "عنوان أول instruction تتنفذ"])
    out.append(table(["Record", "Field 1", "Field 2", "Field 3", "المعنى"], rows))

    # trace
    sim = Simulator(res, devices)
    sim.run()
    out.append("<h4>الـ Trace: تنفيذ البرنامج خطوة بخطوة</h4>")
    out.append("<p>قبل أول خطوة، الـ loader عمل الآتي:</p>")
    out.append(code("\n".join(sim.load_log)))
    if devices:
        out.append(f"<p>الـ input اللي اديناه للجهاز: "
                   + ", ".join(f"{mono(f'{d:02X}')} = {mono(v.decode('latin-1'))}" for d, v in devices.items()) + "</p>")
    out.append(f"<p>أول {detail_steps} خطوة بالتفصيل الكامل (ده نفس اللي بيظهر في البرنامج لما تدوس Step):</p>")
    for st in sim.steps[:detail_steps]:
        lines = [f"Step {st.index}:  {h(st.address, 6)}  {st.raw_hex}   {st.source or st.mnemonic}"]
        lines += [f"   {i}. {e}" for i, e in enumerate(st.explanation, 1)]
        for name, (old, new) in st.reg_changes.items():
            lines.append(f"   [REG] {name}: {format_register(name, old)} -> {format_register(name, new)}")
        for addr, old, new in st.mem_writes:
            lines.append(f"   [MEM] {h(addr, 6)}: {old.hex().upper()} -> {new.hex().upper()}")
        lines += [f"   [I/O] {x}" for x in st.io]
        lines += [f"   [NOTE] {x}" for x in st.warnings]
        out.append(code("\n".join(lines), "code step"))
    rows = []
    for st in sim.steps:
        ch = [f"{k}={format_register(k, v[1]).split(' ')[0]}" for k, v in st.reg_changes.items() if k != "PC"]
        ch += [f"M[{h(a, 6)}]={n.hex().upper()}" for a, _, n in st.mem_writes]
        ch += st.io
        if st.halt:
            ch.append("HALT")
        rows.append([str(st.index), mono(h(st.address, 6)), mono(st.raw_hex), E(st.source or st.mnemonic),
                     mono(h(st.registers["PC"], 6)), E("; ".join(ch))])
    out.append(f"<p>جدول كل الخطوات ({len(sim.steps)} خطوة). عمود PC هو قيمة الـ PC <b>بعد</b> الخطوة:</p>")
    out.append(table(["#", "ADDR", "OBJ", "INSTRUCTION", "PC بعدها", "اللي اتغيّر"], rows, cls="small"))
    out.append(f"<p><b>سبب الوقوف:</b> {E(sim.halt_reason)}</p>")
    regs = sim.snapshot()
    out.append("<p><b>الـ registers في الآخر:</b></p>")
    out.append(code("\n".join(f"{r:<3}= {format_register(r, v)}" for r, v in regs.items())))
    vals = []
    for s in res.symtab.values():
        ln = next((l for l in res.lines if l.source.line_no == s.line_no and l.kind == "directive"), None)
        if ln and ln.source.mnemonic in ("WORD", "RESW") and ln.length == 3:
            v = int.from_bytes(sim.memory[s.value:s.value + 3], "big")
            vals.append([E(s.name), mono(h(s.value)), mono(f"{v:06X}"), str(v - (1 << 24) if v & 0x800000 else v)])
    if vals:
        out.append("<p><b>قيم المتغيرات (كل word) في الميموري بعد التنفيذ:</b></p>")
        out.append(table(["SYMBOL", "ADDRESS", "HEX", "DECIMAL"], vals))
    for dev, data in sim.device_output.items():
        out.append(f"<p><b>الـ output على الجهاز {mono(f'{dev:02X}')}:</b> {mono(data.decode('latin-1'))}</p>")
    return "\n".join(out)


def error_examples() -> str:
    cases = [
        ("Duplicate symbol", "P START 0\nX1 WORD 1\nX1 WORD 2\n END P"),
        ("Undefined symbol", "P START 0\n LDA NOPE\n END P"),
        ("Invalid opcode", "P START 0\n FOO 3\n END P"),
        ("Odd hex digits", "P START 0\nC1 BYTE X'F'\n END P"),
        ("Missing operand", "P START 0\n LDA\n END P"),
        ("Indexed + immediate", "P START 0\n LDA #1,X\n END P"),
        ("+ on format 2", "P START 0\n +CLEAR A\n END P"),
        ("Displacement too far", "P START 0\n LDA FAR\nFILL RESB 5000\nFAR WORD 1\n END P"),
        ("XE instruction in SIC", None),
        ("No START / END", " LDA ZERO\nZERO WORD 0"),
    ]
    rows = []
    for title, src in cases:
        if src is None:
            src = "P START 0\n CLEAR A\n END P"
            res = assemble(src, "SIC")
        else:
            res = assemble(src)
        msgs = "<br>".join(E(str(d)) for d in res.diagnostics)
        rows.append([E(title), f'<pre class="mini" dir="ltr">{E(src)}</pre>', msgs])
    return table(["الحالة", "الكود", "رسالة البرنامج"], rows, cls="small")


def instruction_table() -> str:
    rows = []
    for mn, o in sorted(OPTAB.items()):
        rows.append([mono(mn), mono(f"{o.opcode:02X}"), "3/4" if o.fmt == 3 else str(o.fmt),
                     "XE" if o.xe_only else "SIC + XE", E(o.operands or "—"), E(o.effect),
                     "privileged" if o.privileged else ("float" if o.floating else "")])
    return table(["MNEMONIC", "OPCODE", "FORMAT", "متاحة في", "OPERAND", "EFFECT", "ملاحظة"], rows, cls="small")


# ----------------------------------------------------------------- the document
def build() -> str:
    parts: list[str] = []
    A = parts.append

    A(H(1, "intro", "شرح مشروع SIC / SIC-XE Assembler بالتفصيل الكامل"))
    A("""
<p class="lead">المستند ده بيشرح <b>كل حاجة</b> في المشروع:
النظرية اللي البرنامج مبني عليها،
واللغات والأدوات اللي اتكتب بيها،
وكل ملف وكل function (بتاخد إيه، وبترجّع إيه، وبتعمل إيه جوّاها)،
وبعدين بنمشي مع برنامج SIC وبرنامج SIC/XE حقيقيين من أول سطر لحد آخر خطوة في التنفيذ.</p>
<p>كل الأرقام اللي في جداول الأمثلة (العناوين، الـ object code، الـ HTE، الـ trace) <b>طالعة من البرنامج نفسه</b> وقت ما المستند اتعمل، يعني مش مكتوبة بإيدي، فمستحيل تختلف عن اللي هتشوفه في البرنامج.</p>
<p><b>إزاي تقرا المستند:</b></p>
<ul>
<li>الجزء 1 هو النظرية. لو انت فاهم المنهج كويس، ممكن تعدّيه بسرعة.</li>
<li>الأجزاء 2 لحد 4 بتشرح اللغات وهيكل المشروع وكل سطر في الكود.</li>
<li>الجزء 5 والجزء 6 هما أهم جزأين للمناقشة: مثال SIC ومثال SIC/XE من الأول للآخر.</li>
<li>الجزء 10 فيه أسئلة المناقشة المتوقعة وإجاباتها.</li>
<li>الملحق فيه الكود الكامل لكل ملف بأرقام السطور.</li>
</ul>
""")
    A("<!--TOC-->")

    # ================================================================ PART 1
    A(H(2, "p1", "الجزء 1: النظرية اللي البرنامج مبني عليها"))
    A(H(3, "p1-what", "1.1 يعني إيه Assembler؟"))
    A("""
<p>الـ CPU مش بيفهم غير أرقام (binary). مثلًا الرقم <code dir="ltr">001009</code> معناه بالنسبة للـ SIC:
"حمّل في الـ register A الـ word اللي في العنوان 1009".
الإنسان مش هيعرف يكتب برنامج كامل أرقام، فبنكتب بدل كده:</p>
""" + code("LDA NUM1") + """
<p>والـ <b>Assembler</b> هو البرنامج اللي بيحوّل الكلام ده للأرقام:</p>
<ul>
<li>كلمة <code dir="ltr">LDA</code> بيبص عليها في جدول اسمه <b>OPTAB</b>، فيلاقي إن الـ opcode بتاعها <code dir="ltr">00</code>.</li>
<li>كلمة <code dir="ltr">NUM1</code> بيبص عليها في جدول اسمه <b>SYMTAB</b>، فيلاقي إن عنوانها <code dir="ltr">1009</code>.</li>
<li>بعدين بيركّب الاتنين مع بعض فيطلع <code dir="ltr">001009</code>.</li>
</ul>
<p>المشروع ده بيعمل الـ Assembler ده بالظبط، لنوعين من الأجهزة: <b>SIC</b> و <b>SIC/XE</b>.
وزيادة عليه عمل <b>Simulator</b>، وده برنامج بيمثّل الجهاز نفسه: بياخد الأرقام اللي طلعت، ويشغّلها instruction instruction،
ويوريك كل register وكل خانة في الميموري اتغيّرت ازاي.</p>
""")

    A(H(3, "p1-sic", "1.2 جهاز SIC (Standard)"))
    A("""
<p><b>الميموري:</b></p>
<ul>
<li>الميموري مقسومة <b>bytes</b>، كل byte فيه 8 bits.</li>
<li>كل 3 bytes ورا بعض اسمهم <b>word</b>، يعني الـ word = 24 bit.</li>
<li>العنوان في الـ SIC حجمه 15 bit، فأقصى ميموري = 2<sup>15</sup> = 32768 byte (= 32KB)، والعناوين من <code dir="ltr">0000</code> لحد <code dir="ltr">7FFF</code>.</li>
<li>الأرقام الصحيحة بتتخزن في word واحد (24 bit) بنظام <b>2's complement</b>، يعني <code dir="ltr">-5</code> بيتخزن <code dir="ltr">FFFFFB</code>.</li>
<li>الحروف بتتخزن بكود ASCII، كل حرف في byte واحد. مثلًا <code dir="ltr">'A' = 41</code> و <code dir="ltr">'a' = 61</code>.</li>
</ul>
<p><b>الـ Registers في الـ SIC:</b> (الـ register خانة تخزين صغيرة وسريعة جدًا جوّه الـ CPU)</p>
""" + table(["Register", "رقمه", "وظيفته"], [
        [mono("A"), "0", "Accumulator: أغلب الحسابات بتحصل فيه (LDA، ADD، SUB، ...)"],
        [mono("X"), "1", "Index register: بنستخدمه عشان نمشي في الـ arrays (العنوان + X)"],
        [mono("L"), "2", "Linkage: <code>JSUB</code> بيحط فيه عنوان الرجوع، و <code>RSUB</code> بيرجع للعنوان اللي فيه"],
        [mono("PC"), "8", "Program Counter: عنوان الـ instruction الجاية اللي هتتنفذ"],
        [mono("SW"), "9", "Status Word: فيه الـ Condition Code (CC)، وده نتيجة آخر مقارنة: <code>&lt;</code> أو <code>=</code> أو <code>&gt;</code>"],
    ], ltr=False) + """
<p><b>شكل الـ instruction في الـ SIC:</b> كلها 3 bytes (24 bit) وبنفس الشكل:</p>
""" + code("""
| opcode (8 bits) | x (1 bit) | address (15 bits) |
""") + """
<ul>
<li><b>opcode:</b> رقم الأمر نفسه (LDA = 00، ADD = 18، ...).</li>
<li><b>x:</b> لو 1، يبقى العنوان الحقيقي = address + محتوى الـ register X. ده بيحصل لما نكتب <code dir="ltr">ALPHA,X</code>.</li>
<li><b>address:</b> العنوان اللي في الميموري.</li>
</ul>
<p><b>مثال:</b> <code dir="ltr">ADD ARR,X</code> لما ARR = 103C:</p>
<ul>
<li>opcode بتاع ADD = <code dir="ltr">18</code> = <code dir="ltr">00011000</code></li>
<li>x = 1</li>
<li>address = <code dir="ltr">103C</code> = <code dir="ltr">001000000111100</code> (15 bit)</li>
<li>نحطهم جنب بعض: <code dir="ltr">00011000 1 001000000111100</code></li>
<li>نقسّم كل 4 bits: <code dir="ltr">0001 1000 1001 0000 0011 1100</code> = <code dir="ltr">18903C</code></li>
<li>يعني عمليًا وجود الـ x زوّد <code dir="ltr">8000</code> على الـ address: <code dir="ltr">103C + 8000 = 903C</code>.</li>
</ul>
""")

    A(H(3, "p1-xe", "1.3 جهاز SIC/XE (Extra Equipment)"))
    A("""
<p>الـ SIC/XE هو SIC متطوّر، وأي برنامج SIC بيشتغل عليه (upward compatible). اللي زاد فيه:</p>
<ul>
<li><b>ميموري أكبر:</b> 1MB = 2<sup>20</sup>، يعني العنوان 20 bit (من <code dir="ltr">00000</code> لحد <code dir="ltr">FFFFF</code>).</li>
<li><b>registers زيادة:</b> <code dir="ltr">B</code> (رقم 3، base register)، و <code dir="ltr">S</code> (4) و <code dir="ltr">T</code> (5) للاستخدام العام، و <code dir="ltr">F</code> (6) للـ floating point وحجمه 48 bit.</li>
<li><b>أرقام عشرية (floating point):</b> 48 bit = 1 bit إشارة + 11 bit exponent + 36 bit fraction. والقيمة = f × 2<sup>(e−1024)</sup>.</li>
<li><b>4 أشكال (formats) للـ instruction بدل شكل واحد.</b></li>
</ul>
""" + code("""
Format 1 (1 byte):   | opcode (8) |
Format 2 (2 bytes):  | opcode (8) | r1 (4) | r2 (4) |
Format 3 (3 bytes):  | opcode (6) | n | i | x | b | p | e=0 | disp (12)    |
Format 4 (4 bytes):  | opcode (6) | n | i | x | b | p | e=1 | address (20) |
""") + """
<ul>
<li><b>Format 1:</b> مالوش operand خالص، زي <code dir="ltr">FIX</code> و <code dir="ltr">FLOAT</code>.</li>
<li><b>Format 2:</b> بيشتغل على registers بس من غير ميموري، زي <code dir="ltr">ADDR S,A</code> و <code dir="ltr">CLEAR X</code> و <code dir="ltr">TIXR T</code>. الـ r1 والـ r2 هما رقم كل register.</li>
<li><b>Format 3:</b> الـ opcode بقى أول 6 bits بس، لأن كل الـ opcodes من مضاعفات الـ 4 فآخر 2 bits فيها دايمًا صفر. الـ 2 bits دول اتاخدوا للـ flags <b>n</b> و <b>i</b>.</li>
<li><b>Format 4:</b> بيتكتب بـ <code dir="ltr">+</code> قبل الأمر، زي <code dir="ltr">+JSUB</code>. الـ e فيه = 1 والعنوان بيبقى كامل 20 bit.</li>
</ul>
<p><b>الـ 6 flags (nixbpe):</b> دول قلب الـ SIC/XE.</p>
""" + table(["Flag", "معناه لما يبقى 1", "بيتكتب في الكود ازاي"], [
        [mono("n"), "indirect: لو n=1 و i=0، الـ TA مش هو الـ operand. الـ TA عنوان فيه عنوان الـ operand", mono("@RETADR")],
        [mono("i"), "immediate: لو n=0 و i=1، الـ operand هو الرقم نفسه، ومفيش قراية من الميموري", mono("#3")],
        [mono("x"), "indexed: زوّد قيمة X على العنوان", mono("BUFFER,X")],
        [mono("b"), "base-relative: TA = B + disp", "بيختاره الـ assembler لوحده (محتاج BASE)"],
        [mono("p"), "PC-relative: TA = PC + disp", "بيختاره الـ assembler لوحده"],
        [mono("e"), "extended: format 4", mono("+JSUB")],
    ], ltr=False) + """
<p><b>n و i مع بعض:</b></p>
""" + table(["n", "i", "النوع", "الـ operand إيه"], [
        ["1", "1", "simple (عادي)", "اللي في الميموري عند TA"],
        ["0", "1", "immediate", "الـ TA نفسه كرقم"],
        ["1", "0", "indirect", "اللي في الميموري عند (العنوان المكتوب في TA)"],
        ["0", "0", "SIC قديم", "الـ b و p و e بيتحسبوا جزء من عنوان 15 bit زي الـ SIC بالظبط"],
    ], ltr=False) + """
<p><b>الـ Target Address (TA)</b> هو العنوان النهائي اللي الـ instruction بتشاور عليه:</p>
""" + table(["الحالة", "TA بيتحسب ازاي", "مدى الـ disp"], [
        ["p=1 (PC-relative)", mono("TA = PC + disp"), "من -2048 لحد +2047 (signed 12 bit)"],
        ["b=1 (Base-relative)", mono("TA = B + disp"), "من 0 لحد 4095 (unsigned)"],
        ["b=0 و p=0", mono("TA = disp"), "من 0 لحد 4095"],
        ["e=1 (format 4)", mono("TA = address"), "20 bit كاملين"],
        ["x=1 مع أي واحدة من اللي فوق", mono("+ X"), ""],
    ], ltr=False) + note("""<b>مهم جدًا: الـ PC وقت الحساب = عنوان الـ instruction الجاية، مش الحالية.</b>
لأن الـ CPU بيقرا الـ instruction الأول، ويزوّد الـ PC بطولها، وبعدين بس يحسب الـ TA.
يعني لو الـ instruction في <code dir="ltr">0000</code> وطولها 3، يبقى PC = <code dir="ltr">0003</code>.""") + """
<p><b>الـ disp السالب:</b> بيتكتب بنظام 2's complement في 12 bit.
مثلًا disp = −6 بيتكتب 4096 − 6 = 4090 = <code dir="ltr">FFA</code>.
ده بالظبط اللي بيحصل في <code dir="ltr">JEQ RLOOP</code> اللي هنشوفها في مثال SIC/XE.</p>
<p><b>الـ assembler بيختار الـ addressing ازاي؟</b> (نفس الترتيب اللي في المحاضرة 6):</p>
<ol>
<li>لو الـ operand رقم ثابت (absolute) وأصغر من 4096، يحطه في الـ disp على طول (b=0 و p=0). ده بيحصل في <code dir="ltr">#3</code>.</li>
<li>غير كده يجرب <b>PC-relative</b>: disp = TA − PC، ولو طلع بين −2048 و 2047 يبقى خلاص و p=1.</li>
<li>لو منفعش يجرب <b>Base-relative</b>: disp = TA − B، ولو بين 0 و 4095 يبقى b=1. ده بس لو فيه <code dir="ltr">BASE</code> مكتوب قبلها.</li>
<li>لو الاتنين منفعوش يطلع <b>error</b> ويقولك استخدم format 4 (<code dir="ltr">+</code>).</li>
</ol>
""")

    A(H(3, "p1-asm", "1.4 شكل سطر الـ Assembly والـ Directives"))
    A("""
<p>كل سطر فيه لحد 4 أجزاء:</p>
""" + code("""
LABEL    OPCODE   OPERAND     comment
LOOP     ADD      TABLE,X     add the next element
""") + """
<ul>
<li><b>LABEL</b> (اختياري): اسم للعنوان ده. لو السطر بيبدأ بمسافة يبقى مالوش label.</li>
<li><b>OPCODE:</b> instruction (زي LDA) أو directive (زي WORD).</li>
<li><b>OPERAND:</b> الحاجة اللي الأمر شغال عليها.</li>
<li><b>comment:</b> أي كلام بعد الـ operand. ولو السطر كله بيبدأ بـ <code dir="ltr">.</code> يبقى السطر كله comment.</li>
</ul>
<p>الـ <b>Directives</b> أوامر للـ assembler نفسه مش للـ CPU، ومعظمها مالوش object code:</p>
""" + table(["Directive", "مثال", "بيعمل إيه", "تأثيره على LOCCTR", "object code"], [
        [mono("START"), mono("COPY START 1000"), "اسم البرنامج وعنوان بدايته (الرقم hex)", "LOCCTR = 1000", "لأ (بيطلع في H record)"],
        [mono("END"), mono("END FIRST"), "نهاية البرنامج، والـ operand هو أول instruction تتنفذ", "—", "لأ (بيطلع في E record)"],
        [mono("BYTE"), mono("C'EOF'") + " / " + mono("X'F1'"), "constant بالحروف أو بالـ hex", "+ عدد الـ bytes", "أيوه: 454F46 / F1"],
        [mono("WORD"), mono("FIVE WORD 5"), "constant رقم في word", "+3", "أيوه: 000005"],
        [mono("RESB"), mono("BUF RESB 100"), "يحجز bytes فاضية", "+ العدد", "لأ"],
        [mono("RESW"), mono("X RESW 1"), "يحجز words فاضية", "+ العدد × 3", "لأ"],
        [mono("EQU"), mono("MAXLEN EQU 4096"), "يعرّف symbol بقيمة معيّنة", "مبيتغيرش", "لأ"],
        [mono("ORG"), mono("ORG TABLE"), "يغيّر الـ LOCCTR (ومن غير operand يرجّعه)", "= القيمة", "لأ"],
        [mono("LTORG"), mono("LTORG"), "يحط الـ literals اللي اتجمعت هنا", "+ أطوالها", "الـ literals"],
        [mono("BASE"), mono("BASE LENGTH"), "يقول للـ assembler إن B هيبقى فيه القيمة دي (SIC/XE)", "مبيتغيرش", "لأ"],
        [mono("NOBASE"), mono("NOBASE"), "يلغي الـ BASE", "مبيتغيرش", "لأ"],
    ], ltr=False) + """
<p><b>الـ Literals:</b> بدل ما تعرّف constant باسم وتستخدمه، بتكتبه في مكانه على طول:
<code dir="ltr">LDA =C'EOF'</code> أو <code dir="ltr">TD =X'F1'</code>.</p>
<ul>
<li>الـ assembler بيحطه في جدول <b>LITTAB</b>.</li>
<li>عند <code dir="ltr">LTORG</code> (أو عند <code dir="ltr">END</code> لو مفيش LTORG) بيحجزله مكان ويحط قيمته هناك.</li>
<li>والـ instruction نفسها بتشاور على المكان ده.</li>
</ul>
<p><b>الـ Expressions:</b> الـ operand ممكن يكون حسبة، زي <code dir="ltr">TABLE+3</code> أو <code dir="ltr">TEND-TAB</code> أو <code dir="ltr">*</code> (ومعناها الـ LOCCTR الحالي).
كل قيمة يا إما:</p>
<ul>
<li><b>relative:</b> عنوان جوّه البرنامج. بيتغيّر لو البرنامج اتحمّل في مكان تاني.</li>
<li><b>absolute:</b> رقم ثابت.</li>
</ul>
<p>والقواعد:</p>
<ul>
<li>relative − relative = absolute (زي طول جدول).</li>
<li>relative + relative = غلط.</li>
<li>الضرب والقسمة بس بين أرقام absolute.</li>
</ul>
""")

    A(H(3, "p1-2pass", "1.5 ليه Two-Pass؟ وكل Pass بيعمل إيه"))
    A("""
<p>المشكلة اسمها <b>forward reference</b>: ممكن تستخدم label قبل ما يتعرّف، زي:</p>
""" + code("""
        LDA   NUM1      <- NUM1 used here...
        ...
NUM1    WORD  5         <- ...but defined here
""") + """
<p>لما الـ assembler يوصل لسطر <code dir="ltr">LDA NUM1</code> لسه مايعرفش عنوان NUM1، فبيلف على البرنامج مرتين:</p>
<p><b>Pass 1 (بيحدد العناوين):</b></p>
<ol>
<li>LOCCTR = عنوان الـ START.</li>
<li>لكل سطر: لو فيه label يتحط في SYMTAB بالـ LOCCTR الحالي، وبعدين الـ LOCCTR يزيد بطول السطر.</li>
<li>الـ literals تتجمّع في LITTAB وتاخد عنوان عند LTORG أو END.</li>
<li>المخرج: <b>Intermediate file</b> (كل سطر وعنوانه) + <b>SYMTAB</b> + <b>LITTAB</b> + طول البرنامج.</li>
</ol>
<p><b>Pass 2 (بيعمل الـ object code):</b></p>
<ol>
<li>يقرا الـ intermediate file.</li>
<li>لكل instruction: الـ opcode من OPTAB، والعنوان من SYMTAB، وبعدين يحسب الـ flags والـ disp ويركّب الـ object code.</li>
<li>BYTE و WORD والـ literals تتحوّل لـ bytes.</li>
<li>يكتب الـ Object program: H و T و M و E.</li>
</ol>
""")

    A(H(3, "p1-hte", "1.6 الـ Object Program (H / T / M / E)"))
    A("""
<p>ده المخرج النهائي اللي الـ loader بيقراه عشان يحمّل البرنامج في الميموري:</p>
""" + table(["Record", "الشكل", "مثال (طريقة المحاضرة)", "الشرح"], [
        ["H (Header)", mono("H.name(6).start(6).length(6)"), mono("H.FIRSTX.001000.000012"),
         "الاسم 6 حروف (لو أقل بيتكمّل بـ X زي السلايدز)، والبداية، والطول بالـ hex"],
        ["T (Text)", mono("T.start(6).len(2).codes..."), mono("T.001000.0F.001009.18100C..."),
         "عنوان أول byte، وعدد الـ bytes (أقصاه 1E = 30)، وبعدها الـ object codes"],
        ["M (Modification)", mono("M.address(6).halfbytes(2)"), mono("M.000007.05"),
         "SIC/XE بس: مكان عنوان لازم يتعدّل لو البرنامج اتحمّل في مكان تاني (format 4 بعنوان relative)"],
        ["E (End)", mono("E.first(6)"), mono("E.001000"), "عنوان أول instruction تتنفذ (الـ operand بتاع END)"],
    ], ltr=False) + """
<p><b>إمتى T record جديد يبدأ؟</b></p>
<ul>
<li>لو الـ record الحالي هيعدّي 30 byte لو زوّدنا الـ instruction الجاية.</li>
<li>لو قابلنا <code dir="ltr">RESW</code> أو <code dir="ltr">RESB</code> أو <code dir="ltr">ORG</code>، لأن ساعتها فيه فجوة في العناوين.</li>
</ul>
""")

    A(H(3, "p1-exec", "1.7 الـ Loader وتنفيذ البرنامج (اللي الـ Simulator بيعمله)"))
    A("""
<p><b>الـ Loader:</b></p>
<ul>
<li>يقرا الـ H record فيعرف الاسم والطول.</li>
<li>كل T record يحط الـ bytes بتاعته في الميموري عند العنوان اللي مكتوب فيه.</li>
<li>الـ E record يحط عنوانه في الـ PC.</li>
</ul>
<p>بعدين الـ CPU يدخل في دايرة <b>Fetch–Decode–Execute</b>:</p>
<ol>
<li><b>Fetch:</b> يقرا الـ instruction من الميموري عند الـ PC.</li>
<li><b>Decode:</b> يعرف الـ opcode، والـ format، والـ flags، ويحسب الـ TA.</li>
<li><b>Execute:</b> ينفّذ: يقرا أو يكتب في الميموري، أو يغيّر registers، أو يغيّر الـ PC (لو jump).</li>
<li>يرجع لخطوة 1.</li>
</ol>
<p>الـ SIC مالوش instruction اسمها HALT، فالـ Simulator بيقف في الحالات دي:</p>
<ul>
<li>البرنامج رجع للـ loader بـ <code dir="ltr">RSUB</code>: في الأول بنحط في L قيمة خاصة <code dir="ltr">FFFFFF</code> معناها "ارجع للنظام".</li>
<li>البرنامج نط على نفس مكانه (<code dir="ltr">J</code> لنفسه).</li>
<li>الـ PC وصل لمكان مش instruction، زي إنه دخل في الـ data.</li>
<li><code dir="ltr">SVC</code>.</li>
<li>error زي القسمة على صفر.</li>
<li>عدد الخطوات وصل للحد الأقصى.</li>
</ul>
""")

    A(H(3, "p1-instr", "1.8 جدول كل الـ Instructions (الـ 59 instruction اللي البرنامج بيدعمها)"))
    A("<p>الجدول ده طالع من ملف <code dir=\"ltr\">optab.py</code> نفسه:</p>")
    A(instruction_table())
    A("<p>أرقام الـ registers في format 2:</p>")
    A(table(["Register"] + list(REGISTERS), [["Number"] + [str(v) for v in REGISTERS.values()]]))

    # ================================================================ PART 2
    A(H(2, "p2", "الجزء 2: اللغات والأدوات اللي اتستخدمت (وليه)"))
    A(table(["اللغة / الأداة", "استخدمتها في إيه", "الملفات"], [
        ["<b>Python 3.13</b>", "كل المنطق: الـ parser، والـ Pass 1 والـ Pass 2، والـ object program، والـ simulator، والـ GUI، والـ CLI",
         mono("sicasm/*.py")],
        ["<b>Tkinter / ttk</b> (مكتبة GUI جوّه Python، مبنية على Tcl/Tk)", "الواجهة الرسومية: الأزرار والجداول والمحرر",
         mono("sicasm/gui.py")],
        ["<b>SIC / SIC-XE Assembly</b>", "دي اللغة اللي البرنامج بياخدها كـ input", mono("examples/*.asm")],
        ["<b>pytest</b>", "الـ tests الأوتوماتيك (43 test)", mono("tests/*.py")],
        ["<b>PyInstaller</b>", "يحوّل البرنامج لملف exe واحد يشتغل من غير ما Python تكون متسطبة", mono("build_exe.bat")],
        ["<b>Inno Setup</b> (لغة scripts شبه Pascal)", "يعمل ملف الـ Setup اللي بيسطّب البرنامج", mono("installer.iss")],
        ["<b>Windows Batch</b>", "script بيشغّل الـ tests وبعدين يبني الـ exe", mono("build_exe.bat")],
        ["<b>Windows API عن طريق ctypes</b>", "يخلّي الشاشة حادة على الـ high-DPI، ويخلّي الـ title bar غامق في الـ Dark mode", mono("gui.py")],
        ["<b>Windows Registry عن طريق winreg</b>", "يعرف هل الويندوز Dark ولا Light", mono("gui.py")],
        ["<b>JSON</b>", "يحفظ اختيار الـ Theme", mono("%APPDATA%/SIC Assembler/settings.json")],
        ["<b>Markdown</b>", "الـ README", mono("README.md")],
    ], ltr=False))
    A("""
<p><b>ليه Python؟</b></p>
<ul>
<li>المشروع بيقول "أي لغة تختارها".</li>
<li>Python سهلة في القراية، وده مهم في المناقشة: الـ TA هيقرا الكود.</li>
<li>فيها أرقام صحيحة من غير حد أقصى، وعمليات على الـ bits (<code dir="ltr">&lt;&lt; &gt;&gt; &amp; |</code>)، فمناسبة جدًا للـ hex والـ binary.</li>
<li>فيها GUI جاهز (Tkinter) من غير ما تحتاج تسطّب أي حاجة.</li>
<li>البرنامج كله بيستخدم <b>المكتبات الأساسية بس</b> (standard library)، فمش محتاج أي حاجة تتسطّب عشان يشتغل.</li>
</ul>
""")
    A(H(3, "p2-py", "2.1 ملخص Python اللي محتاجه عشان تقرا الكود"))
    A("""
<p>كل حاجة هنا موجودة فعلًا في كود المشروع:</p>
""" + table(["المفهوم", "مثال من المشروع", "معناه"], [
        ["import", mono("from .optab import OPTAB, lookup"), "هات حاجات من ملف تاني. الـ <code>.</code> معناها من نفس الـ package (فولدر sicasm)"],
        ["function", mono("def h(value, width=4):"), "تعريف function. ممكن يبقى ليها قيمة default (width=4)"],
        ["type hints", mono("def lookup(m: str) -> OpInfo | None"), "توضيح لنوع المدخل والمخرج (للقراية بس، مش بتتنفذ). <code>| None</code> معناها ممكن ترجّع لا شيء"],
        ["class", mono("class Assembler:"), "تجميعة بيانات + functions (methods). <code>self</code> هو الـ object نفسه"],
        ["@dataclass", mono("@dataclass class Symbol: name: str; value: int"), "class بيانات بس. Python بتكتب الـ <code>__init__</code> لوحدها"],
        ["field(default_factory=list)", mono("errors: list[str] = field(default_factory=list)"), "كل object ياخد list جديدة فاضية خاصة بيه"],
        ["@property", mono("def obj_hex(self): return self.obj.hex().upper()"), "method بتتقري كأنها متغيّر: <code>ln.obj_hex</code> من غير قوسين"],
        ["dict", mono("REGISTERS = {'A': 0, 'X': 1}"), "جدول key ← value. ده اللي عاملين بيه SYMTAB و OPTAB"],
        ["list", mono("self.lines: list[IntermediateLine] = []"), "قايمة مرتّبة"],
        ["set", mono("{ln.loc for ln in lines}"), "مجموعة من غير تكرار، والبحث فيها سريع"],
        ["f-string", mono("f\"{value:04X}\""), "يحط القيمة جوّه نص. <code>04X</code> = hex كابيتال، 4 خانات، يكمّل بأصفار"],
        ["format binary", mono("format(5, '06b')"), "يطلع <code>000101</code>: binary في 6 خانات"],
        ["int(x, 16)", mono("int('1000', 16)"), "يحوّل نص hex لرقم (= 4096)"],
        ["bit shift", mono("opcode << 16"), "يزق الـ bits شمال 16 خانة (يعني يضرب في 2<sup>16</sup>)"],
        ["OR / AND", mono("code | addr") + " , " + mono("v & 0xFFFFFF"), "<code>|</code> يحط الـ bits جنب بعض، و <code>&amp;</code> ياخد جزء منها (mask)"],
        ["bytes", mono("(0x001009).to_bytes(3, 'big')"), "يحوّل رقم لـ 3 bytes بالترتيب الطبيعي (big-endian)"],
        ["int.from_bytes", mono("int.from_bytes(mem[a:a+3], 'big')"), "العكس: يقرا 3 bytes كرقم واحد"],
        ["bytearray", mono("self.memory = bytearray(1 << 20)"), "مصفوفة bytes ينفع تتعدّل، وهي اللي عاملين بيها الميموري (1MB أصفار)"],
        ["slice", mono("mem[a:a+3]"), "خد من a لحد a+3 (من غير a+3 نفسه)"],
        ["try / except", mono("try: ... except ValueError as exc:"), "امسك الـ error بدل ما البرنامج يقع، واعرض رسالته"],
        ["raise", mono("raise ValueError('...')"), "اطلع error برسالة"],
        ["nested function + nonlocal", mono("def atom(): nonlocal i"), "function جوّه function، وبتعدّل متغيّر في اللي برّاها"],
        ["comprehension", mono("[o.mnemonic for o in res.optab_used]"), "اعمل list من list تانية في سطر واحد"],
        ["any / all", mono("all(self.initialized[a:a+n])"), "هل كل العناصر True؟ / هل فيه عنصر واحد True؟"],
        ["with open", mono("with open(path, encoding='utf-8') as f:"), "افتح ملف، وهيتقفل لوحده في الآخر"],
        ["regex", mono("re.fullmatch(r'\\d+', t)"), "اتأكد إن النص كله أرقام"],
        ['__name__ == "__main__"', mono('if __name__ == "__main__": main()'), "شغّل ده بس لو الملف اتشغّل مباشرة، مش لو اتعمله import"],
    ], ltr=False))

    # ================================================================ PART 3
    A(H(2, "p3", "الجزء 3: هيكل المشروع ومسار البيانات"))
    A(code("""
system project/
|-- sicasm/                  <- the program (Python package)
|   |-- __init__.py          package entry: exports assemble, Simulator
|   |-- __main__.py          command line (CLI):  python -m sicasm file.asm
|   |-- optab.py             OPTAB: all 59 instructions + registers + directives
|   |-- parser.py            split a source line into label / opcode / operand / comment
|   |-- expressions.py       evaluate operands like  TABLE+3 , * , TEND-TAB
|   |-- assembler.py         Pass 1 + Pass 2 + object program (H/T/M/E)
|   |-- simulator.py         loader + CPU: fetch / decode / execute + trace
|   |-- sicfloat.py          48-bit SIC/XE floating-point format
|   |-- report.py            text tables and output files
|   `-- gui.py               the window (Tkinter)
|-- examples/*.asm           ready SIC and SIC/XE programs
|-- tests/                   43 automatic tests (pytest)
|-- docs/make_explanation.py builds this document
|-- assets/icon.ico          program icon
|-- sic_assembler_gui.py     launcher used to build the GUI exe
|-- sic_assembler_cli.py     launcher used to build the CLI exe
|-- build_exe.bat            runs tests, then builds the two exe files
|-- installer.iss            Inno Setup script -> setup.exe
|-- dist/                    SIC Assembler.exe , sicasm-cli.exe
`-- installer/               SIC-Assembler-Setup-1.0.0.exe
"""))
    A("<p><b>مسار البيانات من أول ما تكتب الكود لحد آخر خطوة:</b></p>")
    A(code("""
 source text (.asm)
      |
      v
 parser.parse_source()   ->  list of SourceLine (label, mnemonic, operand, comment)
      |
      v
 Assembler.pass1()       ->  IntermediateLine list (with LOC) + SYMTAB + LITTAB + length
      |
      v
 Assembler.pass2()       ->  object code (bytes) + explanation for every line
      |
      v
 build_object_program()  ->  ObjectProgram (H, T..., M..., E)
      |
      +------------------------------> report.py  -> text files (CLI / Export)
      |                                gui.py     -> tables on screen
      v
 Simulator(result)       ->  loader puts T records into memory, PC = E address
      |
      v
 Simulator.run()         ->  list of TraceStep (what changed in each step)
      |
      v
 gui.py Trace tab        ->  Step / Back / Run, registers, memory, variables
"""))

    # ================================================================ PART 4
    A(H(2, "p4", "الجزء 4: شرح الكود ملف ملف و function function"))

    A(H(3, "f-optab", "4.1 optab.py: جدول الـ instructions"))
    A("""
<p><b>وظيفته:</b> يعرّف كل حاجة ثابتة عن الجهاز: الـ 59 instruction، وأرقام الـ registers، وأسماء الـ directives.</p>
<p><b><code dir="ltr">class OpInfo</code></b>: (dataclass وثابتة، لأنها <code dir="ltr">frozen=True</code>) فيها معلومات instruction واحدة:</p>
""" + table(["الحقل", "النوع", "المعنى"], [
        [mono("mnemonic"), "str", "الاسم، زي LDA"],
        [mono("opcode"), "int", "الرقم، زي 0x00"],
        [mono("fmt"), "int", "1 أو 2 أو 3 (و3 معناها 3 أو 4 لو اتكتب قبلها +)"],
        [mono("xe_only"), "bool", "هل هي موجودة في SIC/XE بس؟"],
        [mono("effect"), "str", "شرح تأثيرها، زي A &lt;- (A) + (m..m+2)"],
        [mono("operands"), "str", "شكل الـ operand: m = ميموري، \"\" = مفيش، r1,r2 = registers، r1,n، n"],
        [mono("privileged / floating"), "bool", "هل هي خاصة بالنظام؟ هل هي floating point؟"],
    ], ltr=False) + """
<p><b><code dir="ltr">OPTAB</code></b>: dict فيه key = اسم الـ instruction و value = <code dir="ltr">OpInfo</code>. ده هو الـ <b>Operation Code Table</b> اللي المشروع طالبه.</p>
<p><b><code dir="ltr">OPCODE_TO_MNEMONIC</code></b>: العكس (رقم ← اسم). الـ simulator بيستخدمه عشان يعرف الـ byte اللي قراه أنهي instruction.</p>
<p><b><code dir="ltr">REGISTERS</code></b> و <b><code dir="ltr">REGISTER_NAMES</code></b>: اسم الـ register ← رقمه، والعكس.</p>
<p><b><code dir="ltr">lookup(mnemonic)</code></b>: بياخد اسم (ممكن يبقى قبله +) ويرجّع الـ <code dir="ltr">OpInfo</code> أو <code dir="ltr">None</code>.
بيشيل الـ + بـ <code dir="ltr">lstrip("+")</code> وبيحوّل لكابيتال.</p>
<p><b><code dir="ltr">is_keyword(token)</code></b>: بيرجّع True لو الكلمة instruction أو directive. الـ parser بيستخدمها عشان يعرف أول كلمة في السطر label ولا opcode.</p>
""")

    A(H(3, "f-parser", "4.2 parser.py: تقسيم السطر"))
    A("""
<p><b>وظيفته:</b> ياخد سطر نص ويطلّع منه الـ label والـ opcode والـ operand والـ comment.</p>
<p><b><code dir="ltr">class SourceLine</code></b>: فيها <code dir="ltr">line_no</code>، و <code dir="ltr">raw</code> (السطر الأصلي)، و <code dir="ltr">label</code>، و <code dir="ltr">mnemonic</code>، و <code dir="ltr">operand</code>، و <code dir="ltr">comment</code>، و <code dir="ltr">is_comment</code>، و <code dir="ltr">is_blank</code>، و <code dir="ltr">errors</code>.</p>
<ul>
<li><code dir="ltr">has_statement</code>: بيرجّع True لو السطر فيه أمر فعلًا (مش comment ومش فاضي).</li>
<li><code dir="ltr">text()</code>: بيرجّع "LABEL OPCODE OPERAND" مرتّبين.</li>
</ul>
<p><b><code dir="ltr">_tokenize(text)</code></b>:</p>
<ul>
<li><b>Input:</b> نص.</li>
<li><b>Output:</b> list كلمات.</li>
<li><b>إزاي:</b> بيمشي حرف حرف. لو قابل <code dir="ltr">'</code> يقلب حالة "جوّه quote". والمسافة بتقسم الكلام بس لو احنا <b>برّه</b> الـ quote.
عشان كده <code dir="ltr">C'TEST STRING'</code> بتفضل كلمة واحدة مع إن فيها مسافة.</li>
</ul>
<p><b><code dir="ltr">_upper_outside_quotes(text)</code></b>: بيحوّل لكابيتال كل حاجة <b>إلا</b> اللي جوّه الـ quotes، عشان <code dir="ltr">C'abc'</code> تفضل حروف صغيرة.</p>
<p><b><code dir="ltr">_operand_needed(mnemonic)</code></b>: بيرجّع "yes" أو "no" أو "optional". مثلًا:</p>
<ul>
<li>RSUB و LTORG و FIX: "no".</li>
<li>END و ORG: "optional".</li>
<li>الباقي: "yes".</li>
</ul>
<p>ده مهم عشان يعرف الكلمة اللي بعد الأمر operand ولا comment.</p>
<p><b><code dir="ltr">parse_line(line_no, raw)</code></b>: أهم function في الملف. خطواتها:</p>
<ol>
<li>يصلّح الـ quotes المعووجة (<code>’</code>) اللي بتيجي من الـ Word والسلايدز ويخليها <code>'</code>.</li>
<li>لو السطر فاضي يعلّمه <code dir="ltr">is_blank</code>. لو بيبدأ بـ <code dir="ltr">.</code> يعلّمه <code dir="ltr">is_comment</code>.</li>
<li>يقسّمه كلمات بـ <code dir="ltr">_tokenize</code>. وأي كلمة بتبدأ بـ <code dir="ltr">.</code> هي وكل اللي بعدها comment.</li>
<li><b>هل أول كلمة label؟</b> لو السطر بيبدأ بمسافة يبقى لأ. لو بيبدأ من أول العمود يبقى label،
إلا لو أول كلمة instruction والتانية مش instruction. عشان كده <code dir="ltr">END FIRST</code> و <code dir="ltr">LDA ZERO</code> المكتوبين من أول العمود مالهمش label.</li>
<li>الكلمة اللي بعدها هي الـ mnemonic (كابيتال، ولو قبلها + بتفضل).</li>
<li>لو الأمر محتاج operand ياخد الكلمة اللي بعده. ولو فيه <code dir="ltr">,</code> بمسافات (<code dir="ltr">BUF , X</code>) يلزّقهم.</li>
<li>اللي فاضل كله comment. ولو الأمر محتاج operand ومفيش، يحط error.</li>
</ol>
<p><b><code dir="ltr">parse_source(source)</code></b>: بتقسّم النص سطور وتعمل <code dir="ltr">parse_line</code> لكل سطر.</p>
""" + note("مثال: السطر <code dir=\"ltr\">ADDLP LDA ALPHA,X load word from ALPHA</code> بيطلع: label = ADDLP، و mnemonic = LDA، و operand = ALPHA,X، و comment = \"load word from ALPHA\"."))

    A(H(3, "f-expr", "4.3 expressions.py: حساب الـ operand"))
    A("""
<p><b>وظيفته:</b> يحسب قيمة زي <code dir="ltr">BUFFER</code> أو <code dir="ltr">TAB+3</code> أو <code dir="ltr">TEND-TAB</code> أو <code dir="ltr">*</code> أو <code dir="ltr">4096</code> أو <code dir="ltr">1000H</code>، ويعرف هي relative ولا absolute.</p>
<ul>
<li><b><code dir="ltr">class Value(value, relative)</code></b>: النتيجة: الرقم + هل هو relative.</li>
<li><b><code dir="ltr">ExpressionError</code> و <code dir="ltr">UndefinedSymbol</code></b>: أنواع الـ errors. التانية بتطلع لو الـ symbol مش في SYMTAB.</li>
<li><b><code dir="ltr">_tokens(expr)</code></b>: بتقسّم الحسبة لقطع: أرقام، وأسماء، و <code dir="ltr">+ - * /</code>، باستخدام regex.</li>
<li><b><code dir="ltr">parse_number(text)</code></b>: بتحوّل <code dir="ltr">"4096"</code> ← 4096، و <code dir="ltr">"1000H"</code> ← 4096، و <code dir="ltr">"0x1F"</code> ← 31. ولو مش رقم ترجّع None.</li>
</ul>
<p><b><code dir="ltr">evaluate(expr, symbols, locctr)</code></b>: بتحسب بطريقة اسمها <b>recursive descent</b>:</p>
<ul>
<li><code dir="ltr">atom()</code>: بتقرا حاجة واحدة: رقم (absolute)، أو اسم (من SYMTAB بنوعه)، أو <code dir="ltr">*</code> (الـ LOCCTR وهو relative)، أو إشارة سالب.</li>
<li><code dir="ltr">term()</code>: بتعمل الضرب والقسمة الأول، وبتطلع error لو حد فيهم relative.</li>
<li>الـ loop اللي برّه: بيعمل <code dir="ltr">+ -</code> وبيعدّ الـ relative: كل + relative يزوّد 1 وكل − relative ينقّص 1.
في الآخر لو العدد 0 يبقى absolute، ولو 1 يبقى relative، ولو أي رقم تاني يبقى error.</li>
</ul>
""")

    A(H(3, "f-asm", "4.4 assembler.py: قلب المشروع (Pass 1 + Pass 2 + HTE)"))
    A("""
<h4>الـ Data classes</h4>
""" + table(["Class", "بتمثّل إيه", "أهم الحقول"], [
        [mono("Symbol"), "سطر في SYMTAB", "name، value (العنوان)، relative، line_no، kind (label / equ / program)"],
        [mono("Literal"), "سطر في LITTAB", "name (=C'EOF')، data (الـ bytes)، address، length"],
        [mono("Diagnostic"), "error أو warning", "line_no، pass_no، message، severity"],
        [mono("IntermediateLine"), "سطر في الـ intermediate file", "source، loc، length، kind، fmt، info، literal، note (شرح Pass 1)، obj (الـ object code)، explanation (شرح Pass 2)"],
        [mono("TextRecord"), "T record واحد", "start، chunks (list من الـ object codes)، length"],
        [mono("ModRecord"), "M record", "address، half_bytes، reason"],
        [mono("ObjectProgram"), "البرنامج الناتج كله", "name، start، length، text، mods، entry، والـ method اسمها format(style)"],
        [mono("AssemblyResult"), "كل المخرجات مع بعض", "mode، lines، symtab، littab، optab_used، start، length، entry، object_program، diagnostics"],
    ], ltr=False) + """
<p><b><code dir="ltr">ObjectProgram.format(style)</code></b>: بترجّع سطور H و T و M و E.</p>
<ul>
<li>style <code dir="ltr">"lecture"</code>: الفاصل <code dir="ltr">.</code> والاسم بيتكمّل بـ X (زي السلايدز).</li>
<li>style <code dir="ltr">"beck"</code>: الفاصل <code dir="ltr">^</code> والاسم بيتكمّل بمسافات.</li>
<li>كل الأرقام بتتكتب بـ <code dir="ltr">:06X</code> (6 خانات hex) والطول بـ <code dir="ltr">:02X</code>.</li>
</ul>
<p><b><code dir="ltr">AssemblyResult</code></b> فيها:</p>
<ul>
<li><code dir="ltr">errors</code> و <code dir="ltr">warnings</code> و <code dir="ltr">ok</code> (بتبقى True لو مفيش errors).</li>
<li><code dir="ltr">instruction_addresses()</code>: مجموعة عناوين كل الـ instructions. الـ simulator بيستخدمها عشان يعرف إمتى يقف.</li>
<li><code dir="ltr">line_at(addr)</code>: السطر اللي عند العنوان ده.</li>
</ul>

<h4>الـ Helper functions</h4>
<ul>
<li><b><code dir="ltr">h(value, width=4)</code></b>: رقم ← نص hex. يعني <code dir="ltr">h(4105) = "1009"</code>. ولو الرقم سالب ياخد الـ 2's complement (بالـ mask).</li>
<li><b><code dir="ltr">bits(value, width)</code></b>: رقم ← نص binary بطول معيّن.</li>
<li><b><code dir="ltr">parse_constant(text)</code></b>: operand بتاع BYTE ← bytes.
<code dir="ltr">C'EOF'</code> ← كود ASCII لكل حرف (454F46)، و <code dir="ltr">X'F1'</code> ← F1 (ولو عدد الأرقام فردي يطلع error)، والرقم من 0 لـ 255 ← byte واحد.</li>
<li><b><code dir="ltr">word_bytes(value)</code></b>: رقم ← 3 bytes بالـ 2's complement، وبتتأكد إنه داخل في 24 bit.</li>
<li><b><code dir="ltr">parse_literal(operand)</code></b>: <code dir="ltr">=C'..'</code> و <code dir="ltr">=X'..'</code> زي BYTE، و <code dir="ltr">=5</code> ← word.</li>
<li><b><code dir="ltr">split_index(operand)</code></b>: <code dir="ltr">"BUFFER,X"</code> ← <code dir="ltr">("BUFFER", True)</code>.</li>
<li><b><code dir="ltr">detect_mode(lines)</code></b>: لو أي سطر فيه <code dir="ltr">+</code> أو <code dir="ltr">#</code> أو <code dir="ltr">@</code> أو BASE أو instruction خاصة بالـ XE، يرجّع SIC/XE. غير كده SIC. ده اللي ورا اختيار "Auto".</li>
</ul>

<h4>class Assembler</h4>
<p><b><code dir="ltr">__init__(source, mode)</code></b>:</p>
<ul>
<li>يعمل parse لكل السطور.</li>
<li>يحدد الـ mode (أو يكشفه لوحده).</li>
<li>يحدد حجم الميموري: SIC = 0x8000 و XE = 0x100000.</li>
<li>يجهّز SYMTAB و LITTAB فاضيين.</li>
</ul>
<p><b><code dir="ltr">error()</code> و <code dir="ltr">warn()</code></b>: بيزوّدوا Diagnostic في القايمة. الـ assembler <b>مبيقفش</b> عند أول error، عشان يطلّعلك كل الأخطاء مرة واحدة.</p>
<p><b><code dir="ltr">assemble()</code></b>: بتنادي <code dir="ltr">pass1()</code> وبعدين <code dir="ltr">pass2()</code> وبعدين <code dir="ltr">build_object_program()</code>، وتحط كل حاجة في <code dir="ltr">AssemblyResult</code>.</p>
""")
    A("<h4>pass1(): بالتفصيل</h4>")
    A("""
<p>المتغيرات: <code dir="ltr">locctr</code> (العداد)، و <code dir="ltr">highest</code> (أكبر عنوان وصلناله، عشان الطول يطلع صح حتى مع ORG)، و <code dir="ltr">started</code>، و <code dir="ltr">ended</code>،
و <code dir="ltr">pending_literals</code> (literals لسه ما اخدتش عنوان)، و <code dir="ltr">org_saved</code>.</p>
<p><b>جوّاها فيه function صغيرة اسمها <code dir="ltr">define(sl, value, relative, kind)</code>:</b> بتحط label في SYMTAB بعد ما تتأكد إنه:</p>
<ul>
<li>بيبدأ بحرف، وكله حروف وأرقام.</li>
<li>مش متكرر، ولو متكرر تطلع error "Duplicate symbol".</li>
<li>ولو أطول من 6 حروف تطلع warning.</li>
</ul>
<p><b>وفيه function تانية اسمها <code dir="ltr">dump_literals(line_no, why)</code>:</b> بتدّي كل literal مستني عنوان = الـ LOCCTR الحالي، وتعمل سطر literal في الـ intermediate (بيبان بـ *)، وتزوّد الـ LOCCTR بطوله.</p>
<p><b>لكل سطر:</b></p>
<ol>
<li>أي error من الـ parser يتسجّل.</li>
<li>الـ comment والسطر الفاضي بيتحطوا في الـ intermediate من غير عنوان.</li>
<li>أي حاجة بعد END بتتجاهل مع warning.</li>
<li><b>START</b>: الـ operand بيتقري hex (عشان كده بنزوّد "H" قبل ما نحسبه)، و LOCCTR = البداية، واسم البرنامج = الـ label، وبيتحط في SYMTAB (عشان <code dir="ltr">END FIRST</code> تشتغل لو FIRST هو اسم الـ START).</li>
<li>لو مفيش START، البداية = 0 مع warning.</li>
<li>لو فيه label (ومش EQU) يتعمله <code dir="ltr">define</code> بالـ LOCCTR الحالي.</li>
<li>لو instruction يروح لـ <code dir="ltr">_pass1_instruction</code>، ويزوّد الـ LOCCTR بطولها.</li>
<li><b>END</b>: يحفظ الـ operand عشان الـ E record، ويحط الـ literals.</li>
<li><b>LTORG</b>: يحط الـ literals.</li>
<li><b>EQU</b>: لازم يكون ليه label. يحسب الـ expression حالًا (لازم الـ symbols اللي فيه تكون اتعرّفت قبله)، ويحطه في SYMTAB بقيمته.</li>
<li><b>ORG</b>: يحفظ الـ LOCCTR ويغيّره. ولو من غير operand يرجّعه.</li>
<li><b>BASE و NOBASE</b>: مالهمش دور في Pass 1. وفي الـ SIC بيطلعوا error.</li>
<li><b>WORD و BYTE و RESW و RESB</b>: يروحوا لـ <code dir="ltr">_pass1_storage</code>.</li>
<li>أي حاجة تانية تطلع "Invalid operation code".</li>
<li>لو الـ LOCCTR عدّى حجم الميموري يطلع error.</li>
</ol>
<p>في الآخر: لو مفيش END يحط warning ويحط الـ literals، و <b>الطول = highest − start</b>.</p>
<p><b><code dir="ltr">_pass1_instruction(il, info, pending)</code></b>:</p>
<ul>
<li>يسجّل الـ instruction في الـ OPTAB المستخدمة.</li>
<li>يطلع error لو instruction خاصة بالـ XE اتكتبت في SIC، أو + في SIC، أو + مع format 1 أو 2.</li>
<li>يحدد الطول: SIC = 3 دايمًا. XE = format (1 أو 2 أو 3)، ومع + يبقى 4.</li>
<li>يكتب الـ note، زي "LDA: format 3 (3 bytes) -> next LOCCTR = 1000 + 3 = 1003".</li>
<li>لو الـ operand بيبدأ بـ <code dir="ltr">=</code> يبقى literal، ويتحط في LITTAB لو مش موجود.</li>
</ul>
<p><b><code dir="ltr">_pass1_storage(il)</code></b>:</p>
<ul>
<li>WORD = 3.</li>
<li>BYTE = عدد bytes الـ constant.</li>
<li>RESW n = 3n.</li>
<li>RESB n = n.</li>
<li>والعدد لازم يكون رقم موجب.</li>
</ul>
""")
    A("<h4>pass2(): بالتفصيل</h4>")
    A("""
<p>بيلف على الـ intermediate lines، ومعاه <code dir="ltr">self.base</code> (قيمة B لو فيه BASE) و <code dir="ltr">self.mods</code> (الـ M records):</p>
<ul>
<li><b>literal</b>: الـ object code = bytes بتاعه.</li>
<li><b>instruction</b>: في SIC يروح لـ <code dir="ltr">_encode_sic</code>، وفي XE يروح لـ <code dir="ltr">_encode_xe</code>. ولو حصل error (symbol مش موجود أو disp بعيد) يتسجّل والسطر يفضل من غير code.</li>
<li><b>WORD</b>: يحسب الـ expression ويحوّلها لـ 3 bytes. ولو relative في XE يعمل M record بـ 6 half-bytes.</li>
<li><b>BYTE</b>: <code dir="ltr">parse_constant</code>.</li>
<li><b>RESW و RESB</b>: مالهمش code، بس عليهم شرح.</li>
<li><b>BASE</b>: يحسب القيمة ويحطها في <code dir="ltr">self.base</code>، والـ instructions اللي بعدها هتستخدمها.</li>
<li><b>NOBASE</b>: <code dir="ltr">self.base = None</code>.</li>
<li><b>END</b>: يحسب الـ operand فيطلع الـ entry (عنوان الـ E record).</li>
</ul>
<p><b><code dir="ltr">_resolve(operand, loc)</code></b>: لو literal يرجّع عنوانه من LITTAB. غير كده يستخدم <code dir="ltr">evaluate</code> مع SYMTAB.</p>
<p><b><code dir="ltr">_encode_sic(il)</code></b>: الـ SIC العادي.</p>
<ul>
<li>يرفض <code dir="ltr">#</code> و <code dir="ltr">@</code>.</li>
<li>لو مفيش operand (RSUB) يبقى العنوان = 0.</li>
<li>غير كده يفصل <code dir="ltr">,X</code> ويحسب العنوان، ولازم يكون من 0 لـ 7FFF.</li>
<li><code dir="ltr">code = (opcode &lt;&lt; 16) | (x &lt;&lt; 15) | addr</code>، وبعدين يتحوّل لـ 3 bytes.</li>
</ul>
<p><b><code dir="ltr">_encode_xe(il)</code></b>: بيوزّع حسب الـ format. Format 1 = الـ opcode بس.</p>
<p><b><code dir="ltr">_encode_format2(il)</code></b>:</p>
<ul>
<li>يقسّم الـ operand عند الـ <code dir="ltr">,</code> ويتأكد إن العدد صح.</li>
<li>كل register يتحوّل لرقمه. في SHIFTL و SHIFTR الرقم n بيتخزن n−1. في SVC بيتخزن n.</li>
<li>الـ code = <code dir="ltr">[opcode, (r1 &lt;&lt; 4) | r2]</code>.</li>
</ul>
<p><b><code dir="ltr">_encode_format34(il)</code></b>:</p>
<ol>
<li>أول حرف: <code dir="ltr">#</code> يبقى n=0 و i=1، و <code dir="ltr">@</code> يبقى n=1 و i=0، وغير كده n=1 و i=1.</li>
<li><code dir="ltr">,X</code> يبقى x=1. وده ممنوع مع # و @.</li>
<li>يحسب الـ TA بـ <code dir="ltr">_resolve</code>.</li>
<li>Format 4: b=0 و p=0 و e=1، والعنوان كامل 20 bit. ولو relative يعمل <b>M record</b> عند loc+1 بطول 05.
ليه loc+1؟ لأن العنوان بيبدأ من نص الـ byte التاني.</li>
<li>Format 3: يحسب الـ disp بـ <code dir="ltr">_choose_displacement</code>.</li>
<li>يركّب الـ code:<br>
<code dir="ltr">(opcode&gt;&gt;2)&lt;&lt;18 | n&lt;&lt;17 | i&lt;&lt;16 | x&lt;&lt;15 | b&lt;&lt;14 | p&lt;&lt;13 | e&lt;&lt;12 | (disp &amp; 0xFFF)</code><br>
الـ <code dir="ltr">disp &amp; 0xFFF</code> هو اللي بيحوّل الـ disp السالب لـ 2's complement في 12 bit.</li>
</ol>
<p><b><code dir="ltr">_choose_displacement(il, v)</code></b>: نفس ترتيب المحاضرة بالظبط.</p>
<ol>
<li>absolute و ≤ 4095: direct.</li>
<li>PC-relative: disp = TA − (loc + 3).</li>
<li>Base-relative: disp = TA − B.</li>
<li>غير كده error برسالة فيها الحسابات.</li>
</ol>
<p><b><code dir="ltr">build_object_program()</code></b>: بيلف على السطور.</p>
<ul>
<li>RESW و RESB و ORG: يقفل الـ T record الحالي.</li>
<li>أي سطر فيه object code: لو مفيش record مفتوح، أو مش هيكفي (أكتر من 30 byte)، أو العنوان مش متصل، يبدأ T record جديد. غير كده يتزوّد على الحالي.</li>
<li>في الآخر يرجّع <code dir="ltr">ObjectProgram</code>.</li>
</ul>
<p><b><code dir="ltr">assemble(source, mode=None)</code></b>: الـ function اللي برّه اللي أي حد بيناديها: <code dir="ltr">Assembler(source, mode).assemble()</code>.</p>
""")

    A(H(3, "f-sim", "4.5 simulator.py: الجهاز نفسه + الـ Trace"))
    A("""
<p><b><code dir="ltr">s24(v)</code></b>: بتحوّل 24 bit لرقم بإشارة. لو الـ bit 23 = 1 يبقى سالب. يعني <code dir="ltr">FFFFFB</code> ← −5.</p>
<p><b><code dir="ltr">class TraceStep</code></b>: خطوة تنفيذ واحدة. حقولها:</p>
""" + table(["الحقل", "المعنى"], [
        [mono("index, address, raw, mnemonic, fmt, source"), "رقم الخطوة، والعنوان، والـ bytes، والاسم، والـ format، والسطر الأصلي"],
        [mono("flags, target"), "الـ nixbpe والـ TA"],
        [mono("explanation"), "list خطوات الشرح (اللي بتظهر في \"What happened\")"],
        [mono("reg_changes"), "dict: الـ register ← (القيمة القديمة، الجديدة)"],
        [mono("mem_writes"), "list من (العنوان، الـ bytes القديمة، الجديدة)"],
        [mono("mem_reads"), "list من (العنوان، الطول)"],
        [mono("io, output"), "اللي حصل مع الأجهزة، والـ bytes اللي اتكتبت"],
        [mono("warnings"), "زي قراية ميموري ماحدش كتب فيها"],
        [mono("registers"), "كل الـ registers <b>بعد</b> الخطوة"],
        [mono("halt"), "سبب الوقوف لو وقف"],
    ], ltr=False) + """
<p><b><code dir="ltr">class Simulator</code></b>:</p>
<ul>
<li><b><code dir="ltr">__init__(result, device_input, max_steps)</code></b>: يعمل ميموري <code dir="ltr">bytearray</code> بالحجم، وكمان <code dir="ltr">initialized</code> (هل البايت ده اتحط فيه حاجة؟)، والـ registers كلها 0، و CC = '='. وبعدين ينادي <code dir="ltr">_load()</code> ويحفظ نسخة من الحالة الأولى، عشان الـ GUI يعرف يرجع لورا.</li>
<li><b><code dir="ltr">_load()</code></b>: ده الـ <b>Loader</b>. يحط كل T record في الميموري ويعلّم البايتات دي initialized، و PC = عنوان الـ E، و L = <code dir="ltr">FFFFFF</code> (عنوان رجوع وهمي معناه "ارجع للـ loader")، ويكتب <code dir="ltr">load_log</code>.</li>
<li><b><code dir="ltr">snapshot()</code></b>: نسخة من كل الـ registers.</li>
<li><b><code dir="ltr">read(addr, n, step)</code> و <code dir="ltr">write(addr, value, n, step)</code></b>: يقرا ويكتب n bytes، ويتأكد إن العنوان جوّه الميموري، ويسجّل العملية في الخطوة. القراية من مكان مش initialized بتطلع warning.</li>
<li><b><code dir="ltr">set_reg</code> و <code dir="ltr">set_cc</code> و <code dir="ltr">set_f</code></b>: بيغيّروا register ويسجّلوا القديم والجديد في <code dir="ltr">reg_changes</code>.</li>
<li><b><code dir="ltr">run()</code></b>: بتنادي <code dir="ltr">step()</code> لحد ما يقف أو يوصل لـ max_steps.</li>
<li><b><code dir="ltr">step()</code></b>: قبل ما تنفّذ بتتأكد: لو PC = FFFFFF يبقى رجع للـ loader فتقف. لو PC مش عنوان instruction تقف ("reached data"). وبعدين تنادي <code dir="ltr">_execute</code>. ولو أي jump رجّع الـ PC لنفس المكان تقف ("idle loop").</li>
</ul>
<p><b><code dir="ltr">_execute(st)</code></b>: الـ Fetch و الـ Decode.</p>
<ol>
<li>يقرا أول byte. الـ opcode = <code dir="ltr">b0 &amp; 0xFC</code> (بيشيل الـ n والـ i). ويجيب الاسم من <code dir="ltr">OPCODE_TO_MNEMONIC</code>.</li>
<li>في SIC: لو instruction خاصة بالـ XE أو n,i ≠ 0 يطلع error.</li>
<li>Format 3 في XE: <code dir="ltr">ni = b0 &amp; 3</code>. لو 0 يبقى SIC قديم. وغير كده يقرا الـ e من البايت التاني؛ لو 1 يبقى format 4.</li>
<li>يقرا كل الـ bytes، و <b>PC = PC + الطول</b> قبل ما يحسب أي حاجة.</li>
<li>Format 1 يروح لـ <code dir="ltr">_exec_format1</code>. Format 2 يروح لـ <code dir="ltr">_exec_format2</code> بـ r1 و r2.</li>
<li>Format 3/4: يطلّع x و b و p ويحسب الـ TA: p ← PC + disp (signed)، و b ← B + disp، و format 4 ← العنوان. ولو x زوّد X. وبعدين يروح لـ <code dir="ltr">_exec_memory</code>.</li>
</ol>
<p><b><code dir="ltr">_ea</code> و <code dir="ltr">_load_value</code> و <code dir="ltr">_store_address</code></b>: بيطبّقوا الـ n و i:</p>
<ul>
<li>immediate: القيمة = TA.</li>
<li>indirect: العنوان الحقيقي = الـ word اللي عند TA.</li>
<li>simple: العنوان = TA.</li>
</ul>
<p><b><code dir="ltr">_exec_memory(mn, n, i, ta, st)</code></b>: التنفيذ الفعلي لكل instruction بتستخدم الميموري:</p>
<ul>
<li>LD*: register = القيمة.</li>
<li>ADD و SUB و MUL و DIV: على A بإشارة 24 bit. القسمة بتقرّب ناحية الصفر، والقسمة على صفر error.</li>
<li>AND و OR.</li>
<li>COMP: يقارن A ويحط CC.</li>
<li>TIX: X+1 وبعدين يقارن.</li>
<li>ST*: يكتب الـ register.</li>
<li>LDCH و STCH: آخر byte في A.</li>
<li>J و JEQ و JGT و JLT: يغيّر الـ PC لو الشرط صح.</li>
<li>JSUB: L = PC، وبعدين يعمل jump.</li>
<li>RSUB: PC = L.</li>
<li>TD: الجهاز دايمًا جاهز، فـ CC = '&lt;'.</li>
<li>RD: ياخد byte من الـ input، ولو خلص يرجّع 00.</li>
<li>WD: يضيف byte للـ output.</li>
<li>Float: LDF و STF و ADDF و ...</li>
<li>Privileged: ملهاش تأثير.</li>
</ul>
<p><b><code dir="ltr">_compare</code></b>: <code dir="ltr">&lt;</code> أو <code dir="ltr">=</code> أو <code dir="ltr">&gt;</code> بالقيم اللي بإشارة.</p>
<p><b><code dir="ltr">_exec_format1</code></b>: FLOAT و FIX و NORM، والـ I/O channels.</p>
<p><b><code dir="ltr">_exec_format2</code></b>: ADDR و SUBR و MULR و DIVR (r2 = r2 op r1)، و COMPR، و CLEAR، و RMO، و TIXR، و SHIFTL (دوران)، و SHIFTR (مع الإشارة)، و SVC (يقف).</p>
""")

    A(H(3, "f-float", "4.6 sicfloat.py: الـ Floating point"))
    A("""
<ul>
<li><b><code dir="ltr">decode(raw)</code></b>: 48 bit ← رقم Python. الإشارة = bit 47، والـ exponent = الـ 11 bit اللي بعدها، والـ fraction = آخر 36 bit. والقيمة = (fraction / 2<sup>36</sup>) × 2<sup>(e−1024)</sup>.</li>
<li><b><code dir="ltr">encode(value)</code></b>: العكس. بيستخدم <code dir="ltr">math.frexp</code> اللي بتطلّع (m, e) بحيث القيمة = m × 2<sup>e</sup> و 0.5 ≤ m &lt; 1، وده نفس شكل الـ SIC/XE.</li>
</ul>
<p>مثال: 1.0 = 0.5 × 2<sup>1</sup>، يعني e = 1025 = <code dir="ltr">401</code> والـ fraction = <code dir="ltr">800000000</code>، فيطلع <code dir="ltr">401800000000</code>.</p>
""")

    A(H(3, "f-report", "4.7 report.py: ملفات المخرجات"))
    A(table(["Function", "بترجّع إيه"], [
        [mono("_table(headers, rows)"), "جدول نصي بحدود + و |"],
        [mono("intermediate_file(res)"), "جدول LOC و LABEL و OPCODE و OPERAND"],
        [mono("pass1_explained(res)"), "كل سطر مع note الـ LOCCTR والطول"],
        [mono("symtab_text / optab_text / littab_text"), "الجداول التلاتة"],
        [mono("listing_text(res)"), "الـ listing بالـ object code"],
        [mono("pass2_explained(res)"), "شرح بناء كل object code"],
        [mono("object_program_text / object_program_explained"), "سطور H و T و M و E، وشرح كل record"],
        [mono("diagnostics_text(res)"), "الـ errors والـ warnings"],
        [mono("format_register(name, value)"), "<code>000005 (5)</code>، و <code>CC='&lt;'</code> للـ SW، والـ hex والقيمة للـ F"],
        [mono("trace_text(sim)"), "الـ trace كله كنص"],
        [mono("write_all(res, out_dir, sim, style)"), "بتكتب الـ 8 ملفات في الفولدر وترجّع مساراتهم"],
    ], ltr=False))

    A(H(3, "f-cli", "4.8 __main__.py: الـ Command line"))
    A("""
<ul>
<li><b><code dir="ltr">parse_devices("F1=HELLO;05=hex:4142")</code></b> بترجّع <code dir="ltr">{0xF1: b"HELLO", 0x05: b"AB"}</code>. رقم الجهاز hex، و <code dir="ltr">hex:</code> معناها إن البيانات مكتوبة hex.</li>
<li><b><code dir="ltr">main(argv)</code></b>: لو مفيش arguments تفتح الـ GUI. غير كده تستخدم <code dir="ltr">argparse</code> عشان تقرا:</li>
</ul>
""" + table(["Argument", "المعنى", "Default"], [
        [mono("source"), "ملف الكود", "لازم يتكتب"],
        [mono("-o / --out"), "فولدر المخرجات", mono("<source>_output")],
        [mono("--mode auto|sic|xe"), "نوع الجهاز", "auto"],
        [mono("--style lecture|beck"), "شكل الـ HTE", "lecture"],
        [mono("--run"), "شغّل الـ simulator واكتب trace.txt", "مش بيشغّل"],
        [mono("--input"), "بيانات الأجهزة", "مفيش"],
        [mono("--max-steps"), "أقصى خطوات", "10000"],
    ], ltr=False) + """
<p>الـ function بترجّع 0 لو نجح، و 1 لو فيه errors في الكود، و 2 لو الملف مش موجود. ده اسمه exit code.</p>
""" + code("""
python -m sicasm examples/sum_max_sic.asm --run
sicasm-cli.exe examples/upper_xe.asm --run --input "F1=Hello" -o out
"""))

    A(H(3, "f-gui", "4.9 gui.py: الواجهة"))
    A("""
<p><b>Functions برّه الـ class:</b></p>
<ul>
<li><code dir="ltr">THEMES</code>: ألوان الـ Light والـ Dark.</li>
<li><code dir="ltr">COLORS</code>: الألوان الحالية.</li>
<li><code dir="ltr">system_theme()</code>: تقرا من الـ Registry قيمة <code dir="ltr">AppsUseLightTheme</code> (0 معناها Dark).</li>
<li><code dir="ltr">load_settings</code> و <code dir="ltr">save_settings</code>: تقرا وتحفظ ملف JSON.</li>
<li><code dir="ltr">resource_path</code>: تجيب مسار الأمثلة والأيقونة، سواء البرنامج شغّال من الكود أو من الـ exe. الـ exe بيفك ملفاته في <code dir="ltr">sys._MEIPASS</code>.</li>
<li><code dir="ltr">make_tree</code>: تعمل جدول (Treeview) بـ scrollbar، وتكبّر عرض العمدان حسب الـ DPI.</li>
<li><code dir="ltr">readonly_text</code> و <code dir="ltr">set_text</code>: مربع نص للقراية بس، وتغيير محتواه.</li>
</ul>
<p><b><code dir="ltr">LineNumbers</code></b>: Canvas بيرسم أرقام السطور جنب المحرر. بيستخدم <code dir="ltr">dlineinfo</code> عشان يعرف مكان كل سطر ظاهر.</p>
<p><b><code dir="ltr">SourceEditor</code></b>: المحرر. فيه:</p>
<ul>
<li>الـ get و set.</li>
<li><code dir="ltr">highlight_comments</code>: يلوّن السطور اللي بتبدأ بـ <code dir="ltr">.</code>.</li>
<li><code dir="ltr">mark_line(tag, line)</code>: يعلّم سطر (error، أو الـ instruction الحالية، أو السطر المختار) ويروح عليه.</li>
</ul>
<p><b><code dir="ltr">App</code></b> (الشباك كله)، وده أهم الـ methods فيه:</p>
""" + table(["Method", "بتعمل إيه"], [
        [mono("__init__"), "تقرا الإعدادات، وتختار الـ ttk theme، وتبني الواجهة، وتطبّق الألوان، وتفتح مثال المشروع"],
        [mono("apply_theme(choice)"), "تغيّر COLORS، وتعيد تلوين كل الـ widgets، وتخلّي الـ title bar غامق، وتحفظ الاختيار"],
        [mono("_style()"), "ألوان وخطوط كل نوع widget في ttk (أزرار، tabs، جداول، ...)"],
        [mono("_recolor(widget)"), "تلف على كل الـ widgets العادية (Text و Canvas و Label) وتلوّنها، وتلوّن الـ tags"],
        [mono("_dark_title_bar(dark)"), "تنادي DwmSetWindowAttribute من الويندوز (attribute 20)"],
        [mono("_build()"), "تبني الشريط اللي فوق (Open و Save و Examples و Assemble و قايمة Settings اللي فيها Machine و HTE style و Theme و Export و Help)، وشريط الأخطاء الأحمر، والمحرر، والـ 3 tabs، وتربط F5 و F9 و F10 و Ctrl+S و Ctrl+O"],
        [mono("_build_pass1_tab / _build_pass2_tab / _build_run_tab"), "الـ 3 tabs: Pass 1 (الـ intermediate و SYMTAB و OPTAB و LITTAB)، و Pass 2 (الـ object code والشرح والـ HTE)، و Run (الخطوة الحالية والـ registers والمتغيرات، والميموري وقايمة الخطوات ورا checkbox اسمه Advanced)"],
        [mono("_initial_split / _restore_splits"), "تخلّي نسبة عرض كل جزء ثابتة حتى لو المحتوى اتغيّر، وتفتكر المكان اللي انت سحبت الفاصل ليه"],
        [mono("_fill_errors"), "تعرض شريط الأخطاء (أحمر للـ errors، وأصفر للـ warnings) لما يكون فيه مشاكل، وتخفيه لما ميكونش فيه"],
        [mono("load_example / open_file / save_file / export"), "الملفات: فتح وحفظ وتصدير، وبعدها assemble لوحدها"],
        [mono("assemble()"), "تنادي <code>assemble()</code> وتملا كل الـ tabs، وتعلّم سطور الـ errors بالأحمر، وتحدّث الـ status، وتجهّز الـ simulator"],
        [mono("_fill_pass1 / _fill_tables / _fill_pass2 / _fill_errors"), "تملا الجداول من الـ AssemblyResult"],
        [mono("_on_p1_select / _on_p2_select"), "لما تدوس على سطر: تعرض الـ note أو الـ explanation وتعلّم السطر في المحرر"],
        [mono("reset_sim()"), "تعمل Simulator جديد وتشغّله كله مرة واحدة، وتملا جدول الخطوات، وتجهّز الميموري، وتروح لخطوة 0"],
        [mono("_collect_variables / _variable_value / _fill_watch"), "جدول Variables: كل label على WORD/RESW/BYTE/RESB (والسطور اللي من غير label بعده بتتحسب معاه كـ array) وقيمته دلوقتي"],
        [mono("_setup_memory_view / _mem_row / _refresh_rows"), "عرض الميموري: كل صف 16 byte، و -- للبايت اللي مش initialized"],
        [mono("goto_step(k) / step_forward / step_back"), "التنقّل: لقدام بيطبّق الكتابات بتاعة الخطوة الجاية، ولورا بيعيد كل الخطوات من الأول لحد k"],
        [mono("_show_state()"), "تعرض الـ registers (اللي اتغيّر بلون)، وألوان الميموري (الحالية والمكتوبة والمقروءة)، وشرح الخطوة، والـ Device output، والـ Variables"],
    ], ltr=False) + note("""فكرة الرجوع لورا (Back): الـ simulator بيشغّل البرنامج كله مرة واحدة ويحفظ كل الخطوات. الـ GUI معاه نسخة من الميموري الأولى،
ولما تروح لخطوة k بيطبّق الكتابات اللي حصلت في الخطوات من 1 لحد k. فالرجوع لورا = إعادة تطبيق لحد k−1."""))

    A(H(3, "f-build", "4.10 ملفات البناء والتسطيب والـ tests"))
    A("""
<ul>
<li><b><code dir="ltr">sic_assembler_gui.py</code></b>: 3 سطور بتشغّل <code dir="ltr">run_gui</code>، ولو اتبعتلها ملف .asm تفتحه.</li>
<li><b><code dir="ltr">sic_assembler_cli.py</code></b>: بتشغّل <code dir="ltr">main()</code> بتاعة الـ CLI.</li>
<li><b><code dir="ltr">build_exe.bat</code></b>:
<ol>
<li>تشغّل الـ tests، ولو فشلت تقف.</li>
<li>PyInstaller <code dir="ltr">--onefile --windowed</code> مع الأيقونة والأمثلة، فيطلع <code dir="ltr">SIC Assembler.exe</code>.</li>
<li>ونفس الحاجة <code dir="ltr">--console</code>، فيطلع <code dir="ltr">sicasm-cli.exe</code>.</li>
</ol></li>
<li><b><code dir="ltr">installer.iss</code></b>: سكشنات Inno Setup:
<ul>
<li><code dir="ltr">[Setup]</code>: الاسم والإصدار، و <code dir="ltr">PrivilegesRequired=lowest</code> يعني مش محتاج admin.</li>
<li><code dir="ltr">[Files]</code>: الملفات اللي بتتنسخ.</li>
<li><code dir="ltr">[Icons]</code>: اختصارات Start menu والـ Desktop.</li>
<li><code dir="ltr">[Registry]</code>: ربط ملفات .asm بالبرنامج لو اخترت.</li>
<li><code dir="ltr">[Run]</code>: تشغيل البرنامج بعد التسطيب.</li>
</ul></li>
<li><b>الـ tests</b> (pytest): كل test عبارة عن function اسمها بيبدأ بـ <code dir="ltr">test_</code> وجوّاها <code dir="ltr">assert</code>.
<ul>
<li><code dir="ltr">test_assembler.py</code>: بيقارن المخرجات بالسلايدز وبكتاب Beck، وبيجرّب كل أنواع الـ addressing والـ errors.</li>
<li><code dir="ltr">test_simulator.py</code>: بيشغّل برامج ويتأكد من النتايج، ومن إن كل الـ 59 instruction اتنفذت.</li>
<li><code dir="ltr">test_cli.py</code>: بيتأكد إن الـ 8 ملفات بتتكتب.</li>
</ul></li>
</ul>
""")

    # ================================================================ PART 5/6 examples
    A(H(2, "p5", "الجزء 5: مثال SIC كامل من الأول للآخر (sum_max_sic.asm)"))
    A("""
<p><b>البرنامج بيعمل إيه:</b> عنده array من 5 أرقام (12، 45، 7، 30، 21)، وبيحسب مجموعهم في SUM وأكبر رقم فيهم في MAX.
بيستخدم INDEX كـ offset في الـ array، والـ offset بيزيد 3 كل لفة لأن كل رقم بياخد word = 3 bytes. واللفة بتقف لما INDEX يوصل 15 = 5 × 3.</p>
<p><b>شرح الأفكار المهمة قبل الجداول:</b></p>
<ul>
<li><code dir="ltr">MAXSUM START 1000</code>: الـ 1000 دي <b>hex</b>، فأول instruction عنوانها 1000.</li>
<li>كل instruction في SIC طولها 3، فالعناوين: 1000، 1003، 1006، ...</li>
<li><code dir="ltr">ARR WORD 12</code> والـ 4 سطور <code dir="ltr">WORD</code> اللي بعدها من غير label: 5 words ورا بعض بيبدأوا عند ARR.</li>
<li><code dir="ltr">ADD ARR,X</code>: بتجمع <code dir="ltr">ARR[X]</code>. الـ x bit = 1، فـ <code dir="ltr">8000</code> بيتزوّد على العنوان في الـ object code.</li>
<li><code dir="ltr">JGT NEWMAX</code>: لو اللي في A أكبر من MAX (CC = '&gt;')، روح خزّنه.</li>
</ul>
<p><b>مثال حساب Pass 2 بالإيد:</b> <code dir="ltr">LDA ZERO</code> (و ZERO عنوانها 1054):</p>
<ul>
<li>opcode LDA = <code dir="ltr">00</code> = <code dir="ltr">00000000</code></li>
<li>x = 0</li>
<li>العنوان 1054 = <code dir="ltr">001 0000 0101 0100</code> (15 bit)</li>
<li>الـ 24 bit كلها: <code dir="ltr">0000 0000 0001 0000 0101 0100</code> = <b><code dir="ltr">001054</code></b></li>
</ul>
<p>كل الجداول الجاية طالعة من البرنامج نفسه:</p>
""")
    A(walkthrough("sum_max_sic.asm", None, detail_steps=14))
    A(note("""<b>اقرا الـ trace كده:</b>
<ul>
<li>في أول 5 خطوات اتعمل SUM = 0 و INDEX = 0 و MAX = ARR[0] = 12.</li>
<li>كل لفة فيها 10 أو 11 instruction: الـ STA MAX بتتنفذ بس لو الرقم أكبر.</li>
<li>بعد 5 لفات INDEX بقى 15، فـ COMP K15 بيدّي '='، و JLT مش بينط.</li>
<li>بعدها RSUB بترجع لـ L = FFFFFF، فالبرنامج بيقف.</li>
</ul>"""))

    A(H(2, "p6", "الجزء 6: مثال SIC/XE كامل من الأول للآخر (upper_xe.asm)"))
    A("""
<p><b>البرنامج بيعمل إيه:</b> بيقرا حروف من الجهاز F1 لحد ما يلاقي byte = 00، ويحوّل الحروف الصغيرة (a لحد z) لكبيرة بإنه يطرح 32،
ويكتب النتيجة على الجهاز 05. ومتقسّم 3 subroutines: READ و CONV و WRITE.</p>
<p><b>الحاجات الجديدة في الـ XE اللي البرنامج ده بيوريها:</b></p>
""" + table(["السطر", "الـ addressing", "الـ object code", "الحساب بالإيد"], [
        [mono("STL RETADR"), "simple + PC-relative", mono("172078"),
         ltr("opcode 14 + n,i(11) = 17 | xbpe = 0010 = 2 | disp = 07B - 003 = 078")],
        [mono("+JSUB READ"), "format 4", mono("4B100012"),
         ltr("opcode 48 + n,i(11) = 4B | xbpe = 0001 = 1 | address = 00012 (20 bit) | M record: 000004, 05")],
        [mono("J @RETADR"), "indirect + PC-relative", mono("3E2069"),
         ltr("opcode 3C + n,i(10) = 3E | xbpe = 0010 = 2 | disp = 07B - 012 = 069 | run: PC = M[RETADR]")],
        [mono("CLEAR X"), "format 2", mono("B410"), ltr("B4 | r1 = X = 1 | r2 = 0")],
        [mono("LDS #100"), "immediate + direct", mono("6D0064"),
         ltr("opcode 6C + n,i(01) = 6D | xbpe = 0000 | disp = 100 dec = 064 hex (< 4096, so b=p=0)")],
        [mono("TD =X'F1'"), "literal + PC-relative", mono("E320CB"),
         ltr("literal at 00E5 (after END) | disp = 0E5 - 01A = 0CB")],
        [mono("JEQ RLOOP"), "disp سالب", mono("332FFA"),
         ltr("disp = 017 - 01D = -6 -> 2's complement 12 bit: 1000h - 6 = FFA")],
        [mono("STCH BUFFER,X"), "indexed + PC-relative", mono("57A058"),
         ltr("opcode 54 + n,i(11) = 57 | xbpe = 1010 = A | disp = 081 - 029 = 058")],
        [mono("TIXR S"), "format 2", mono("B840"), ltr("B8 | r1 = S = 4 | r2 = 0   (run: X = X + 1, compare X with S)")],
    ], ltr=False) + """
<p><b>ليه الـ literals عند آخر البرنامج؟</b> مفيش <code dir="ltr">LTORG</code> في البرنامج، فالـ assembler بيحطهم عند <code dir="ltr">END</code>:
بعد BUFFER اللي بيبدأ عند 0081 وطوله 100 decimal = 64 hex. يعني <code dir="ltr">=X'F1'</code> عند 00E5 و <code dir="ltr">=X'05'</code> عند 00E6، وطول البرنامج = 00E7.</p>
<p><b>ليه 3 M records؟</b> عشان الـ 3 <code dir="ltr">+JSUB</code> عناوينهم مطلقة (absolute) وrelative في نفس الوقت.
لو الـ loader حمّل البرنامج في 5000 بدل 0، لازم يزوّد 5000 على العناوين دي. أما الـ PC-relative فمش محتاجة تعديل.</p>
<p>شغّلنا البرنامج بـ input = <code dir="ltr">Hi</code> عشان الـ trace يبقى قصير:</p>
""")
    A(walkthrough("upper_xe.asm", {0xF1: b"Hi"}, detail_steps=16))

    # ================================================================ PART 7..
    A(H(2, "p7", "الجزء 7: كل الـ Inputs والـ Outputs"))
    A(table(["الـ Input", "منين", "شكله"], [
        ["كود SIC أو SIC/XE", "المحرر، أو Open، أو Example، أو ملف في الـ CLI", "نص .asm"],
        ["نوع الجهاز", "Machine، أو <code>--mode</code>", "Auto أو SIC أو SIC/XE"],
        ["شكل الـ HTE", "HTE style، أو <code>--style</code>", "Lecture أو Beck"],
        ["بيانات الأجهزة (RD)", "Device input، أو <code>--input</code>", "<code dir=\"ltr\">F1=TEXT;05=hex:4142</code>"],
        ["أقصى خطوات", "Max steps، أو <code>--max-steps</code>", "رقم"],
    ], ltr=False))
    A(table(["الـ Output", "فين", "فيه إيه"], [
        [mono("intermediate.txt"), "Export أو CLI", "Pass 1: LOC و LABEL و OPCODE و OPERAND + شرح الـ LOCCTR + الطول"],
        [mono("symtab.txt"), "Export أو CLI", "SYMTAB"],
        [mono("optab.txt"), "Export أو CLI", "الـ instructions المستخدمة: opcode و format و effect"],
        [mono("littab.txt"), "Export أو CLI", "LITTAB"],
        [mono("listing.txt"), "Export أو CLI", "Pass 2: كل سطر بالـ object code + شرح كل واحد"],
        [mono("object_program.txt"), "Export أو CLI", "H و T و M و E + شرحهم"],
        [mono("errors.txt"), "Export أو CLI", "الـ errors والـ warnings"],
        [mono("trace.txt"), "Export أو CLI (مع --run)", "كل خطوة تنفيذ وكل تغيير"],
        ["الشاشة", "الـ GUI", "كل اللي فوق في tabs + الـ registers والميموري والـ Variables"],
    ], ltr=False))

    A(H(2, "p8", "الجزء 8: الـ Errors اللي البرنامج بيمسكها (أمثلة حقيقية)"))
    A("<p>كل رسالة هنا طلعت من البرنامج فعلًا:</p>")
    A(error_examples())

    A(H(2, "p9", "الجزء 9: إزاي اتأكدنا إن النتايج صح"))
    A("""
<ul>
<li>مثال المشروع (STRCPY): الـ object codes نفس اللي في الـ PDF بالظبط: 041025، و 50900F، و 54901A، و 2C1028، و 381003، و 544553...، و 000000، و 00000B.
<br><b>ملحوظة:</b> الـ PDF كاتب FIRST = 1001، ودي غلطة مطبعية. الصح 1000، لأنه أول instruction بعد <code dir="ltr">START 1000</code>.</li>
<li>أمثلة المحاضرة 3: <code dir="ltr">H.FIRSTX.001000.000012</code> و <code dir="ltr">H.SUMXXX.004000.00178B</code> بالـ T records بتوعهم بالظبط.</li>
<li>كتاب Beck: برنامج COPY في SIC (Figure 2.3) وفي SIC/XE (Figure 2.8) بالـ M records، مطابقين حرف بحرف.</li>
<li>43 test أوتوماتيك، كلهم ناجحين.</li>
<li>الـ simulator اتجرّب على كل الـ 59 instruction (examples/all_instructions_xe.asm).</li>
</ul>
""")

    A(H(2, "p10", "الجزء 10: أسئلة المناقشة المتوقعة وإجاباتها"))
    qa = [
        ("ليه الـ assembler two-pass؟", "عشان الـ forward references: ممكن تستخدم label قبل تعريفه، فلازم تعرف كل العناوين الأول (Pass 1) وبعدين تكتب الـ code (Pass 2)."),
        ("الـ intermediate file فيه إيه؟", "كل سطر من الكود ومعاه الـ LOC بتاعه، والـ literal pools. ودي البيانات اللي Pass 2 بيقراها. (الـ function: <code dir=\"ltr\">intermediate_file</code>، والملف: intermediate.txt)"),
        ("الـ SYMTAB بتتبني إمتى وفين؟", "في Pass 1، في <code dir=\"ltr\">define()</code> جوّه <code dir=\"ltr\">pass1()</code>. وهي dict اسمه <code dir=\"ltr\">self.symtab</code>: الاسم ← Symbol (العنوان + relative)."),
        ("الـ OPTAB فيها إيه؟", "الـ 59 instruction من Appendix A، وهي dict في <code dir=\"ltr\">optab.py</code>. والجدول اللي بيطلع في المخرجات فيه الـ instructions اللي البرنامج استخدمها بس، زي مثال المشروع."),
        ("ليه الـ RESW مالهاش object code؟", "لأنها بتحجز مكان بس من غير قيمة. وعشان كده كمان بتقطع الـ T record، لأن فيه فجوة في العناوين."),
        ("الـ T record طوله أقصاه كام؟", "30 byte = 1E hex. ولو الـ instruction الجاية مش هتكفي يبدأ record جديد."),
        ("الفرق بين PC-relative و Base-relative؟", "PC-relative: TA = PC + disp و disp بإشارة (−2048 لحد 2047). Base: TA = B + disp و disp موجب (0 لحد 4095) ومحتاج BASE. والـ assembler بيجرب الـ PC الأول."),
        ("الـ PC وقت حساب الـ disp قيمته إيه؟", "عنوان الـ instruction الجاية = loc + طول الـ instruction الحالية (3 في format 3)."),
        ("إزاي الـ disp السالب بيتكتب؟", "2's complement في 12 bit: 4096 + disp. مثلًا −6 = FFA."),
        ("إمتى بنحتاج M record؟", "في SIC/XE لما format 4 يكون فيه عنوان relative (زي +JSUB RDREC)، لأن العنوان مكتوب مطلق ولازم يتعدّل لو البرنامج اتنقل. أما الـ immediate بالرقم (+LDT #4096) فمش محتاج."),
        ("ليه opcode بتاع STL = 14 والـ object code بيبدأ بـ 17؟", "لأن في format 3 آخر 2 bits في أول byte هما n و i. بـ n=1 و i=1 بيتزوّد 3، فـ 14 + 3 = 17."),
        ("الـ literal بيتحط فين؟", "عند LTORG، ولو مفيش يبقى عند END. والـ assembler بيحطه في LITTAB في Pass 1، وفي Pass 2 الـ instruction بتشاور على عنوانه."),
        ("الـ Simulator بيعرف البرنامج خلص ازاي؟", "RSUB بترجع لعنوان وهمي FFFFFF (حطّيناه في L في الأول)، أو jump لنفس المكان، أو الـ PC وصل لـ data، أو SVC، أو error، أو الحد الأقصى للخطوات."),
        ("الـ TD بيرجّع إيه في الـ simulator؟", "CC = '&lt;' يعني الجهاز جاهز (زي اصطلاح Beck). عشان كده الـ JEQ اللي بعدها مش بتنط."),
        ("البرنامج اتكتب بلغة إيه وليه؟", "Python 3، والواجهة بـ Tkinter. لأنها سهلة القراية، وفيها عمليات على الـ bits، ومش محتاجة مكتبات خارجية."),
    ]
    A("".join(f'<div class="qa"><p class="q">س: {q}</p><p class="a">ج: {a}</p></div>' for q, a in qa))

    # ================================================================ appendix
    A(H(2, "app", "ملحق: الكود الكامل لكل ملف (بأرقام السطور)"))
    A("<p>ده الكود بالظبط زي ما هو في المشروع. ارجع للجزء 4 عشان تفهم كل function.</p>")
    for rel in ["sicasm/optab.py", "sicasm/parser.py", "sicasm/expressions.py", "sicasm/assembler.py",
                "sicasm/simulator.py", "sicasm/sicfloat.py", "sicasm/report.py", "sicasm/__main__.py",
                "sicasm/__init__.py", "sicasm/gui.py", "sic_assembler_gui.py", "sic_assembler_cli.py",
                "build_exe.bat", "installer.iss", "tests/test_assembler.py", "tests/test_simulator.py",
                "tests/test_cli.py"]:
        anchor = "src-" + rel.replace("/", "-").replace(".", "-")
        A(H(3, anchor, rel))
        A(numbered(read(rel)))

    return "\n".join(parts)


CSS = """
:root{--bg:#ffffff;--fg:#1f2328;--muted:#5b6472;--accent:#3b5bdb;--line:#d5d9e2;--soft:#f4f6fb;--code:#f6f8fa;--note:#fff8db;--noteb:#f0c000}
@media (prefers-color-scheme: dark){:root{--bg:#24262c;--fg:#eceef2;--muted:#b4bac4;--accent:#8ea2ff;--line:#454a55;--soft:#2d3038;--code:#2b2e35;--note:#3d3820;--noteb:#c9a227}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font-family:"Segoe UI",Tahoma,"Noto Naskh Arabic",Arial,sans-serif;font-size:16px;line-height:1.85}
main{max-width:1100px;margin:0 auto;padding:24px 16px 80px}
h1{font-size:30px;color:var(--accent);border-bottom:3px solid var(--accent);padding-bottom:8px}
h2{font-size:24px;margin-top:48px;border-bottom:2px solid var(--line);padding-bottom:6px;color:var(--accent)}
h3{font-size:20px;margin-top:32px}
h4{font-size:17px;margin:22px 0 8px;color:var(--muted)}
.lead{font-size:18px}
code{font-family:Consolas,"Courier New",monospace;font-size:14px;background:var(--code);padding:1px 5px;border-radius:4px;unicode-bidi:isolate}
pre{font-family:Consolas,"Courier New",monospace;font-size:13.5px;background:var(--code);border:1px solid var(--line);border-radius:8px;padding:12px 14px;overflow-x:auto;line-height:1.5;text-align:left;white-space:pre}
pre.step{border-right:4px solid var(--accent)}
pre.mini{margin:0;padding:6px 8px;font-size:12.5px}
.src{border:1px solid var(--line);border-radius:8px;overflow-x:auto;background:var(--code);margin:8px 0 16px;text-align:left}
.src table{border-collapse:collapse;font-family:Consolas,monospace;font-size:13px;line-height:1.45;width:100%}
.src td{padding:0 10px;white-space:pre;vertical-align:top}
.src td.ln{color:var(--muted);text-align:right;user-select:none;border-right:1px solid var(--line);width:1%}
.tw{overflow-x:auto;margin:10px 0 18px}
table.t{border-collapse:collapse;width:100%;font-size:14.5px}
table.t th,table.t td{border:1px solid var(--line);padding:6px 9px;vertical-align:top}
table.t th{background:var(--soft);font-weight:700}
table.t[dir=ltr] td,table.t[dir=ltr] th{text-align:left}
table.t:not([dir=ltr]) td,table.t:not([dir=ltr]) th{text-align:right}
table.small{font-size:13px}
.ltr{display:block;text-align:left;font-family:Consolas,"Courier New",monospace;font-size:13.5px}
table.t tbody tr:nth-child(even){background:var(--soft)}
.note{background:var(--note);border-right:5px solid var(--noteb);padding:10px 14px;border-radius:6px;margin:14px 0}
.qa{border:1px solid var(--line);border-radius:8px;padding:10px 14px;margin:10px 0}
.qa .q{font-weight:700;margin:0 0 4px;color:var(--accent)}.qa .a{margin:0}
nav.toc{background:var(--soft);border:1px solid var(--line);border-radius:10px;padding:12px 20px;margin:20px 0}
nav.toc a{color:var(--fg);text-decoration:none}nav.toc a:hover{color:var(--accent)}
nav.toc .l3{padding-right:22px;font-size:14.5px}nav.toc .l2{font-weight:700;margin-top:6px}
@media print{body{font-size:12.5px}pre,.src{white-space:pre-wrap;word-break:break-all}.src td{white-space:pre-wrap}h2{page-break-before:always}a{color:inherit}}
"""


def main() -> None:
    out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "explanation.html")
    body = build()
    toc_items = "".join(f'<div class="l{lvl}"><a href="#{a}">{t}</a></div>'
                        for a, t, lvl in TOC if lvl in (2, 3) and not a.startswith("src-"))
    body = body.replace("<!--TOC-->", f'<nav class="toc"><h3 style="margin-top:0">الفهرس</h3>{toc_items}</nav>', 1)
    doc = f"""<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>شرح مشروع SIC Assembler</title><style>{CSS}</style></head>
<body><main>{body}</main></body></html>"""
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(doc)
    print(out_path, len(doc) // 1024, "KB")


if __name__ == "__main__":
    main()
