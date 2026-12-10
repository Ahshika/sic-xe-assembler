"""Assembler tests: expected outputs come from the course slides, the project
description, and Beck's textbook figures (2.2/2.3 for SIC, 2.6/2.8 for SIC/XE)."""

import os

import pytest

from sicasm import SIC, SICXE, assemble
from sicasm.assembler import parse_constant
from sicasm.parser import parse_line

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")


def load(name):
    with open(os.path.join(EXAMPLES, name), encoding="utf-8") as f:
        return f.read()


def objcodes(res):
    return [(ln.loc, ln.obj_hex) for ln in res.lines if ln.obj]


# ---------------------------------------------------------------- lecture / project
def test_project_description_example():
    res = assemble(load("strcpy_project.asm"))
    assert res.ok and res.mode == SIC
    assert {k: v.value for k, v in res.symtab.items()} == {
        "STRCPY": 0x1000, "FIRST": 0x1000, "MOVECH": 0x1003, "STR1": 0x100F,
        "STR2": 0x101A, "ZERO": 0x1025, "ELEVEN": 0x1028}
    assert [o.mnemonic for o in res.optab_used] == ["LDX", "LDCH", "STCH", "TIX", "JLT"]
    assert [(f"{l:04X}", c) for l, c in objcodes(res)] == [
        ("1000", "041025"), ("1003", "50900F"), ("1006", "54901A"), ("1009", "2C1028"),
        ("100C", "381003"), ("100F", "5445535420535452494E47"), ("1025", "000000"), ("1028", "00000B")]
    end = [ln for ln in res.lines if ln.source.mnemonic == "END"][0]
    assert end.loc == 0x102B


def test_lecture3_example1_hte():
    res = assemble(load("lecture_add.asm"))
    assert res.object_program.format("lecture") == [
        "H.FIRSTX.001000.000012",
        "T.001000.0F.001009.18100C.0C100F.000005.00000A",
        "E.001000"]


def test_lecture3_example3_hte():
    res = assemble(load("lecture_sum.asm"))
    assert res.symtab["COUNT"].value == 0x5782
    assert res.object_program.format("lecture") == [
        "H.SUMXXX.004000.00178B",
        "T.004000.12.045785.005785.18C012.2C5782.384006.0C5788",
        "T.005785.03.000000",
        "E.004000"]


def test_beck_sic_copy_program():
    res = assemble(load("beck_copy_sic.asm"))
    assert res.ok and res.mode == SIC
    assert res.object_program.format("beck") == [
        "H^COPY  ^001000^00107A",
        "T^001000^1E^141033^482039^001036^281030^301015^482061^3C1003^00102A^0C1039^00102D",
        "T^00101E^15^0C1036^482061^081033^4C0000^454F46^000003^000000",
        "T^002039^1E^041030^001030^E0205D^30203F^D8205D^281030^302057^549039^2C205E^38203F",
        "T^002057^1C^101036^4C0000^F1^001000^041030^E02079^302064^509039^DC2079^2C1036",
        "T^002073^07^382064^4C0000^05",
        "E^001000"]


def test_beck_sicxe_copy_program():
    res = assemble(load("beck_copy_xe.asm"))
    assert res.ok and res.mode == SICXE
    assert res.object_program.format("beck") == [
        "H^COPY  ^000000^001077",
        "T^000000^1D^17202D^69202D^4B101036^032026^290000^332007^4B10105D^3F2FEC^032010",
        "T^00001D^13^0F2016^010003^0F200D^4B10105D^3E2003^454F46",
        "T^001036^1D^B410^B400^B440^75101000^E32019^332FFA^DB2013^A004^332008^57C003^B850",
        "T^001053^1D^3B2FEA^134000^4F0000^F1^B410^774000^E32011^332FFA^53C003^DF2008^B850",
        "T^001070^07^3B2FEF^4F0000^05",
        "M^000007^05", "M^000014^05", "M^000027^05",
        "E^000000"]


def test_every_example_assembles_cleanly():
    for name in os.listdir(EXAMPLES):
        if name.endswith(".asm"):
            res = assemble(load(name))
            assert res.ok, (name, [str(d) for d in res.errors])


# ---------------------------------------------------------------- SIC/XE encoding
def xe(src):
    res = assemble(src, SICXE)
    assert res.ok, [str(d) for d in res.errors]
    return {ln.source.text(): ln.obj_hex for ln in res.lines if ln.obj}


def test_addressing_modes():
    codes = xe("""
P       START   1000
        LDA     #3
        LDA     @PTR
        LDA     VAL,X
        +LDA    VAL
        +LDA    #VAL
        LDA     #VAL
PTR     WORD    VAL
VAL     WORD    7
        END     P
""")
    assert codes["LDA #3"] == "010003"            # immediate constant, direct
    assert codes["LDA @PTR"] == "02200E"          # indirect, PC-relative: 1014-1006
    assert codes["LDA VAL,X"] == "03A00E"         # simple + x + p: 1017-1009
    assert codes["+LDA VAL"] == "03101017"
    assert codes["+LDA #VAL"] == "01101017"
    assert codes["LDA #VAL"] == "012003"          # immediate symbol -> PC-relative 1017-1014
    assert codes["PTR WORD VAL"] == "001017"


def test_base_relative_and_negative_pc_disp():
    codes = xe("""
P       START   0
        +LDB    #BUF
        BASE    BUF
BACK    LDA     BUF
        J       BACK
FILL    RESB    3000
BUF     RESB    10
        END     P
""")
    assert codes["BACK LDA BUF"] == "034000"     # base-relative, disp 0
    assert codes["J BACK"] == "3F2FFA"            # PC-relative, disp 4 - 0A = -6


def test_displacement_out_of_range_is_reported():
    res = assemble("P START 0\n LDA FAR\nFILL RESB 5000\nFAR WORD 1\n END P\n", SICXE)
    assert not res.ok
    assert "use format 4" in res.errors[0].message


def test_format2_and_format1():
    codes = xe("""
P       START   0
        ADDR    S,A
        RMO     A,X
        SHIFTL  T,4
        SVC     2
        CLEAR   L
        FIX
        FLOAT
        END     P
""")
    assert codes["ADDR S,A"] == "9040"
    assert codes["RMO A,X"] == "AC01"
    assert codes["SHIFTL T,4"] == "A453"
    assert codes["SVC 2"] == "B020"
    assert codes["CLEAR L"] == "B420"
    assert codes["FIX"] == "C4"
    assert codes["FLOAT"] == "C0"


def test_literals_with_ltorg_and_end():
    res = assemble("""
LIT     START   0
FIRST   LDA     =3
        STA     RES
        LTORG
RES     RESW    1
        LDCH    =X'41'
        LDA     =3
        END     FIRST
""")
    assert res.ok and res.mode == SIC
    assert [(l.name, l.address) for l in res.littab] == [("=3", 6), ("=X'41'", 0x12)]
    assert [(ln.loc, ln.obj_hex) for ln in res.lines if ln.obj] == [
        (0, "000006"), (3, "0C0009"), (6, "000003"), (0xC, "500012"), (0xF, "000006"), (0x12, "41")]
    assert res.length == 0x13


def test_equ_org_and_expressions():
    res = assemble("""
P       START   100
MAXLEN  EQU     4096
BUFEND  EQU     *
        LDA     TAB+3
TAB     RESW    10
TEND    EQU     *
TLEN    EQU     TEND-TAB
        ORG     TAB
FIRSTW  RESW    1
        ORG
        WORD    TLEN
        END     P
""")
    assert res.ok, [str(d) for d in res.errors]
    s = res.symtab
    assert (s["MAXLEN"].value, s["MAXLEN"].relative) == (4096, False)
    assert (s["BUFEND"].value, s["BUFEND"].relative) == (0x100, True)
    assert s["TLEN"].value == 30 and not s["TLEN"].relative
    assert s["FIRSTW"].value == s["TAB"].value
    codes = [(ln.loc, ln.obj_hex) for ln in res.lines if ln.obj]
    assert codes == [(0x100, "000106"), (0x121, "00001E")]


def test_relative_expression_rules():
    res = assemble("P START 0\nA RESW 1\nB RESW 1\nBAD EQU A+B\n END P\n")
    assert any("relative" in d.message for d in res.errors)


# ---------------------------------------------------------------- errors
@pytest.mark.parametrize("src, needle", [
    ("P START 0\nX1 WORD 1\nX1 WORD 2\n END P\n", "Duplicate symbol"),
    ("P START 0\n LDA NOPE\n END P\n", "Undefined symbol"),
    ("P START 0\n FOO 3\n END P\n", "Invalid operation"),
    ("P START 0\nC BYTE X'F'\n END P\n", "even number"),
    ("P START 0\n LDA\n END P\n", "requires an operand"),
    ("P START 0\n LDA #1,X\n END P\n", "Indexing"),
    ("P START 0\n +CLEAR A\n END P\n", "'+' cannot be used"),
])
def test_errors(src, needle):
    res = assemble(src)
    assert not res.ok
    assert any(needle in d.message for d in res.errors), [str(d) for d in res.errors]


def test_xe_instruction_rejected_in_forced_sic_mode():
    res = assemble("P START 0\n CLEAR A\n END P\n", SIC)
    assert any("SIC/XE instruction" in d.message for d in res.errors)


def test_sic_address_must_fit_15_bits():
    res = assemble("P START 7FF0\n LDA X1\nFILL RESB 100\nX1 WORD 1\n END P\n", SIC)
    assert not res.ok


def test_missing_start_and_end_are_warnings():
    res = assemble(" LDA ZERO\nZERO WORD 0\n")
    assert res.ok and len(res.warnings) == 2


def test_text_record_breaks_at_30_bytes():
    src = "P START 0\n" + "".join(f"W{i} WORD {i}\n" for i in range(12)) + " END P\n"
    op = assemble(src).object_program
    assert [t.length for t in op.text] == [30, 6]


# ---------------------------------------------------------------- parser
def test_parser_handles_course_formatting():
    sl = parse_line(1, "STR1    BYTE    C’TEST STRING’")
    assert (sl.label, sl.mnemonic, sl.operand) == ("STR1", "BYTE", "C'TEST STRING'")
    sl = parse_line(1, "ADDLP LDA ALPHA,X load word from ALPHA into reg. A")
    assert (sl.label, sl.mnemonic, sl.operand) == ("ADDLP", "LDA", "ALPHA,X")
    assert sl.comment.startswith("load word")
    sl = parse_line(1, "LDA ZERO initialize index value to 0")
    assert (sl.label, sl.mnemonic, sl.operand) == ("", "LDA", "ZERO")
    sl = parse_line(1, "        STCH    buffer , x   . store")
    assert (sl.mnemonic, sl.operand, sl.comment) == ("STCH", "BUFFER,X", "store")
    sl = parse_line(1, "END FIRST")
    assert (sl.label, sl.mnemonic, sl.operand) == ("", "END", "FIRST")
    assert parse_line(1, "   . just a comment").is_comment
    sl = parse_line(1, "\tRSUB\treturn to caller")
    assert (sl.mnemonic, sl.operand) == ("RSUB", "")


def test_parse_constant():
    assert parse_constant("C'EOF'") == b"EOF"
    assert parse_constant("X'F1'") == b"\xf1"
    assert parse_constant("255") == b"\xff"
    with pytest.raises(ValueError):
        parse_constant("X'G1'")
