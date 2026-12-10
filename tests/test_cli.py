import os

from sicasm.__main__ import main, parse_devices

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")


def test_cli_writes_all_output_files(tmp_path, capsys):
    rc = main([os.path.join(EXAMPLES, "beck_copy_sic.asm"), "-o", str(tmp_path), "--run", "--input", "F1=HI"])
    assert rc == 0
    names = sorted(os.listdir(tmp_path))
    assert names == ["errors.txt", "intermediate.txt", "listing.txt", "littab.txt",
                     "object_program.txt", "optab.txt", "symtab.txt", "trace.txt"]
    assert (tmp_path / "object_program.txt").read_text().startswith("H.COPYXX.001000.00107A")
    trace = (tmp_path / "trace.txt").read_text()
    assert "Step 1:" in trace and "Output device 05" in trace
    assert "'HIEOF'" in capsys.readouterr().out


def test_cli_returns_1_on_errors(tmp_path):
    src = tmp_path / "bad.asm"
    src.write_text("P START 0\n LDA MISSING\n END P\n")
    assert main([str(src), "-o", str(tmp_path / "out")]) == 1
    assert "Undefined symbol" in (tmp_path / "out" / "errors.txt").read_text()


def test_parse_devices():
    assert parse_devices("F1=HELLO; 05=hex:4142") == {0xF1: b"HELLO", 0x05: b"AB"}
