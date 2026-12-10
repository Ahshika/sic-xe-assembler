# SIC / SIC-XE Two-Pass Assembler & Execution Tracer

CPE 217 – System Programming project (Pharos University, Fall 2026-2027).

The program reads a SIC or SIC/XE assembly program and produces:

| Output | Contents |
|---|---|
| **Pass 1** | Intermediate file (LOC, label, opcode, operand) and an explanation of how LOCCTR moved on every line |
| **SYMTAB** | Every label/EQU symbol with its address, relative/absolute type and defining line |
| **OPTAB** | The instructions the program uses: opcode, format and effect |
| **LITTAB** | Literals (`=C'EOF'`, `=X'05'`, `=3`) and the address each one received |
| **Pass 2** | Listing with object code, plus a step-by-step explanation of each object code (opcode bits, `n i x b p e`, TA, displacement) |
| **Object program** | H / T / M / E records |
| **Trace** | Loads the object program into a simulated machine and executes it instruction by instruction, showing registers, memory reads and writes, condition code, and device I/O |

## Running

* **Installed / exe:** start **SIC Assembler** (GUI). `sicasm-cli.exe` is the command-line version.
* **From source** (Python 3.10+, standard library only):

```bash
python -m sicasm                        # GUI
python -m sicasm examples/beck_copy_sic.asm --run --input "F1=HELLO"
```

CLI options: `-o DIR` output folder (default `<source>_output`), `--mode auto|sic|xe`,
`--style lecture|beck` (`H.COPYXX.001000…` as on the slides, or `H^COPY  ^001000…` as in Beck),
`--run` to also write `trace.txt`, `--input` for device data, `--max-steps N`.

Files written: `intermediate.txt`, `symtab.txt`, `optab.txt`, `littab.txt`, `listing.txt`,
`object_program.txt`, `errors.txt`, `trace.txt`.

## Source format

```
LABEL   OPCODE  OPERAND   comment
        OPCODE  OPERAND   . comment
. full-line comment
```

* A line that starts with a space or tab has no label.
* Upper/lower case are both accepted, and `C'...'` constants may contain spaces.
* **Directives:** `START END BYTE WORD RESB RESW EQU ORG LTORG BASE NOBASE`.
* **SIC/XE syntax:** `+op` (format 4), `#value` (immediate), `@m` (indirect), `m,X` (indexed), and
  register operands such as `ADDR S,A`.
* **Expressions:** `+ - * /`, `*` (current LOCCTR), decimal, or hex with an `H` suffix.
* **Machine:** chosen automatically. The program is treated as SIC/XE if it uses any XE feature;
  you can also force SIC or SIC/XE.

All **59 SIC/XE instructions** (Beck, Appendix A) are supported by both the assembler and the simulator.
`examples/all_instructions_xe.asm` executes every one of them.

## Design

```
sicasm/
  optab.py        OPTAB: mnemonic -> opcode, format, XE-only flag, effect text; register numbers
  parser.py       splits a source line into label / opcode / operand / comment
  expressions.py  operand expressions with relative/absolute tracking (Beck 2.3.3)
  assembler.py    Pass 1, Pass 2, object program (H/T/M/E)
  simulator.py    loader + CPU (fetch/decode/execute) producing TraceStep records
  sicfloat.py     48-bit SIC/XE floating-point format
  report.py       text tables / files
  gui.py          Tkinter interface
  __main__.py     command-line interface
```

### Pass 1
1. `START` sets the program name and start address (hex). Without `START` the program starts at 0, with a warning.
2. For each statement, a label is entered into **SYMTAB** with the current LOCCTR. Duplicate labels are errors.
3. LOCCTR advances by the statement length:
   * SIC instruction: 3 bytes.
   * SIC/XE: format 1 = 1, format 2 = 2, format 3 = 3, `+` format 4 = 4.
   * `WORD` = 3, `RESW n` = 3n, `RESB n` = n, `BYTE` = length of the constant.
4. Literals go into **LITTAB**. They get addresses at `LTORG`, or at `END` if there is no `LTORG`.
5. `EQU` defines a symbol from an expression. `ORG` moves LOCCTR, and `ORG` with no operand restores it.
6. Program length = highest LOCCTR − start address.

The **intermediate file** holds every statement with its LOC; the literal pools appear as `*` lines.

### Pass 2
* **SIC:** `opcode(8) | x(1) | address(15)`.
* **SIC/XE format 3:** `opcode(6) | n i x b p e | disp(12)`.
  * An absolute operand that fits in 12 bits is used directly (b=p=0).
  * Otherwise the assembler tries **PC-relative** first (−2048…2047), then **base-relative** (0…4095, needs `BASE`).
  * If neither fits, it reports an error that suggests format 4.
* **Format 4:** `opcode(6) | n i x b p e | address(20)`. A relocatable address adds an **M record**.
* **Formats 1 and 2:** the opcode, plus the register numbers `A=0 X=1 L=2 B=3 S=4 T=5 F=6 PC=8 SW=9`.
* **BYTE / WORD / literals:** the constant bytes.
* **T records** hold at most 30 (1Eh) bytes. A new T record starts after `RESW`, `RESB` or `ORG`.

### Simulator
* The loader copies the T records into memory (32 KB for SIC, 1 MB for SIC/XE) and starts at the E-record address.
  L starts at `FFFFFF`, meaning "return to loader".
* Each instruction is fetched and decoded **from memory**, so self-modifying code behaves correctly.
* Supported behaviour:
  * signed 24-bit arithmetic
  * condition code `< = >`
  * `JSUB`/`RSUB`
  * immediate and indirect addressing
  * floating point
  * `TD`/`RD`/`WD` devices: TD always reports *ready*, RD returns 00 once its input runs out
  * privileged instructions run as no-ops
* There is no HALT instruction in SIC, so the run stops when the program:
  * returns to the loader with `RSUB`,
  * jumps to itself,
  * runs into data,
  * executes `SVC`,
  * hits a runtime error such as division by zero,
  * or reaches the step limit.
* Reading memory that was only reserved (`RESW`/`RESB`) gives a warning.

## Tests

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

The expected outputs come from the course slides (Lecture 3 examples, the project description example)
and from Beck's textbook (Figures 2.2/2.3 SIC COPY and 2.6/2.8 SIC/XE COPY, including M records).

## Building the exe and the installer

```bash
build_exe.bat
"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" installer.iss
```

`build_exe.bat` runs the tests first and then builds `dist\SIC Assembler.exe` and `dist\sicasm-cli.exe`.
The Inno Setup step builds `installer\SIC-Assembler-Setup-1.0.0.exe`, which installs per user (no admin rights)
and adds Start-menu and desktop shortcuts plus the examples. It can optionally associate `.asm` files with the program.
