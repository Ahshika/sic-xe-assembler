import os

import pytest

from sicasm import SICXE, Simulator, assemble
from sicasm import sicfloat
from sicasm.simulator import RETURN_SENTINEL

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")


def run(src, mode=None, devices=None, max_steps=10000):
    res = assemble(src, mode)
    assert res.ok, [str(d) for d in res.errors]
    sim = Simulator(res, devices, max_steps)
    sim.run()
    return res, sim


def word(sim, res, name):
    a = res.symtab[name].value
    return int.from_bytes(sim.memory[a:a + 3], "big")


def test_string_copy_project_example():
    with open(os.path.join(EXAMPLES, "strcpy_project.asm")) as f:
        res, sim = run(f.read())
    assert bytes(sim.memory[0x101A:0x1025]) == b"TEST STRING"
    assert sim.regs["X"] == 11
    assert "not an instruction" in sim.halt_reason
    assert len(sim.steps) == 1 + 11 * 4


@pytest.mark.parametrize("name", ["beck_copy_sic.asm", "beck_copy_xe.asm"])
def test_beck_copy_reads_and_writes_record(name):
    with open(os.path.join(EXAMPLES, name)) as f:
        res, sim = run(f.read(), devices={0xF1: b"HELLO WORLD"})
    assert bytes(sim.device_output[0x05]) == b"HELLO WORLDEOF"
    assert "returned to the loader" in sim.halt_reason


def test_signed_arithmetic_and_compare():
    res, sim = run("""
P       START   0
        LDA     M5
        MUL     THREE
        STA     R1
        DIV     TWO
        STA     R2
        SUB     M5
        COMP    ZERO
        JLT     NEG
        STA     R3
NEG     RSUB
M5      WORD    -5
THREE   WORD    3
TWO     WORD    2
ZERO    WORD    0
R1      RESW    1
R2      RESW    1
R3      RESW    1
        END     P
""")
    assert word(sim, res, "R1") == (-15) & 0xFFFFFF
    assert word(sim, res, "R2") == (-7) & 0xFFFFFF      # truncates toward zero
    # A = -7 - (-5) = -2 < 0, so JLT skips the store to R3
    assert sim.regs["A"] == (-2) & 0xFFFFFF
    assert sim.cc == "<"
    assert word(sim, res, "R3") == 0


def test_jsub_rsub_and_indirect():
    res, sim = run("""
P       START   0
        LDA     #7
        +JSUB   SUB1
        STA     OUT
        J       @RET
SUB1    ADD     #1
        RSUB
RET     WORD    16777215
OUT     RESW    1
        END     P
""", SICXE)
    assert word(sim, res, "OUT") == 8
    assert "returned to the loader" in sim.halt_reason


def test_register_instructions():
    res, sim = run("""
P       START   0
        LDS     #5
        LDT     #3
        RMO     S,A
        ADDR    T,A
        MULR    T,A
        SUBR    S,A
        DIVR    T,A
        SHIFTL  A,4
        CLEAR   X
        TIXR    T
        COMPR   A,S
END1    J       END1
        END     P
""", SICXE)
    assert sim.regs["A"] == ((5 + 3) * 3 - 5) // 3 << 4
    assert sim.regs["X"] == 1
    assert "itself" in sim.halt_reason


def test_shiftr_sign_fill():
    res, sim = run("P START 0\n LDA MINUS\n SHIFTR A,4\nEND1 J END1\nMINUS WORD -64\n END P\n", SICXE)
    assert sim.regs["A"] == (-4) & 0xFFFFFF


def test_floating_point_round_trip():
    for v in (0.0, 1.0, -2.5, 3.14159, 1e10, -1e-5):
        assert sicfloat.decode(sicfloat.encode(v)) == pytest.approx(v, rel=1e-10)
    res, sim = run("""
P       START   0
        LDA     #7
        FLOAT
        MULF    HALF
        STF     RESULT
        FIX
END1    J       END1
HALF    BYTE    X'400800000000'
RESULT  RESB    6
        END     P
""", SICXE)
    assert sicfloat.decode(sim.F) == 3.5
    assert sim.regs["A"] == 3


def test_div_by_zero_stops_with_error():
    res, sim = run("P START 0\n LDA #1\n DIV ZERO\n RSUB\nZERO WORD 0\n END P\n", SICXE)
    assert "Runtime error" in sim.halt_reason


def test_step_limit():
    res, sim = run("P START 0\nL1 LDA ZERO\n J L1\nZERO WORD 0\n END P\n", max_steps=50)
    assert len(sim.steps) == 50 and "step limit" in sim.halt_reason


def test_trace_records_changes_and_uninitialised_reads():
    res, sim = run("P START 0\n LDA X1\n STA Y1\n RSUB\nX1 RESW 1\nY1 RESW 1\n END P\n")
    s1, s2 = sim.steps[0], sim.steps[1]
    assert s1.warnings and "uninitialised" in s1.warnings[0]
    assert s2.mem_writes == [(res.symtab["Y1"].value, b"\0\0\0", b"\0\0\0")]
    assert s1.registers["PC"] == 3
    assert sim.regs["L"] == RETURN_SENTINEL


def test_self_modifying_code_executes_from_memory():
    # STA overwrites the following J instruction with the bytes of NEWI (RSUB).
    res, sim = run("""
P       START   0
        LDA     NEWI
        STA     SLOT
SLOT    J       SLOT
NEWI    RSUB
        END     P
""")
    assert "returned to the loader" in sim.halt_reason
    assert sim.steps[-1].mnemonic == "RSUB"


def test_every_instruction_executes():
    from sicasm.optab import OPTAB
    with open(os.path.join(EXAMPLES, "all_instructions_xe.asm")) as f:
        res, sim = run(f.read(), devices={0xF1: b"Q"})
    assert {s.mnemonic for s in sim.steps} == set(OPTAB)
    assert "SVC 0" in sim.halt_reason
    assert bytes(sim.device_output[0x05]) == b"Q"
    assert word(sim, res, "WA") == 11 and word(sim, res, "WB") == res.symtab["WA"].value
    assert sim.memory[res.symtab["CHOUT"].value] == ord("A")


def test_literals_demo_runs():
    with open(os.path.join(EXAMPLES, "literals_demo.asm")) as f:
        res, sim = run(f.read())
    assert "returned to the loader" in sim.halt_reason
    assert word(sim, res, "COPY1") == int.from_bytes(b"ABC", "big")
    assert sim.memory[res.symtab["LAST"].value] == ord("Z")
