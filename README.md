# SIC / SIC-XE Two-Pass Assembler & Execution Tracer

CPE 217 – System Programming project (Pharos University, Fall 2026-2027).

A Windows desktop program (GUI + command line) that reads a SIC or SIC/XE assembly program and produces:

| Output | Contents |
|---|---|
| **Pass 1** | Intermediate file (LOC, label, opcode, operand) and an explanation of how LOCCTR moved on every line |
| **SYMTAB** | Every label/EQU symbol with its address, relative/absolute type and defining line |
| **OPTAB** | The instructions the program uses: opcode, format and effect |
| **LITTAB** | Literals (`=C'EOF'`, `=X'05'`, `=3`) and the address each one received |
| **Pass 2** | Listing with object code, plus a step-by-step explanation of each object code (opcode bits, `n i x b p e`, TA, displacement) |
| **Object program** | H / T / M / E records |
| **Trace** | Loads the object program into a simulated machine and executes it instruction by instruction, showing registers, memory reads and writes, condition code, and device I/O |

All **59 SIC/XE instructions** (Beck, Appendix A) are supported by both the assembler and the simulator.

> This repository is a showcase. The source code is kept private; the program itself is available as a download.

## Download

Get the latest version from the [**Releases**](../../releases) page:

* `SIC-Assembler-Setup-1.0.0.exe` – installer (per user, no admin rights). Adds Start-menu and desktop shortcuts plus the examples, and can optionally open `.asm` files with the program.
* `SIC.Assembler.exe` – portable GUI, no installation.
* `sicasm-cli.exe` – command-line version.

Windows 10/11, 64-bit.

## Command line

```
sicasm-cli examples\beck_copy_sic.asm --run --input "F1=HELLO"
```

Options: `-o DIR` output folder (default `<source>_output`), `--mode auto|sic|xe`,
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

## Examples

The [`examples/`](examples) folder contains ready-to-run programs from the course lectures and Beck's textbook
(Figures 2.2/2.3 SIC COPY and 2.6/2.8 SIC/XE COPY). `examples/all_instructions_xe.asm` executes every one of the 59 instructions.

## How it works

### Pass 1
1. `START` sets the program name and start address (hex). Without `START` the program starts at 0, with a warning.
2. Each label is entered into **SYMTAB** with the current LOCCTR. Duplicate labels are errors.
3. LOCCTR advances by the statement length: SIC instruction = 3; SIC/XE format 1 = 1, format 2 = 2, format 3 = 3, `+` format 4 = 4;
   `WORD` = 3, `RESW n` = 3n, `RESB n` = n, `BYTE` = length of the constant.
4. Literals go into **LITTAB** and get addresses at `LTORG`, or at `END` if there is no `LTORG`.
5. `EQU` defines a symbol from an expression. `ORG` moves LOCCTR, and `ORG` with no operand restores it.

### Pass 2
* **SIC:** `opcode(8) | x(1) | address(15)`.
* **SIC/XE format 3:** `opcode(6) | n i x b p e | disp(12)` – PC-relative first (−2048…2047), then base-relative (0…4095, needs `BASE`); otherwise an error suggests format 4.
* **Format 4:** `opcode(6) | n i x b p e | address(20)`. A relocatable address adds an **M record**.
* **Formats 1 and 2:** opcode plus register numbers `A=0 X=1 L=2 B=3 S=4 T=5 F=6 PC=8 SW=9`.
* **T records** hold at most 30 (1Eh) bytes; a new one starts after `RESW`, `RESB` or `ORG`.

### Simulator
* Loads the T records into memory (32 KB for SIC, 1 MB for SIC/XE) and starts at the E-record address.
* Fetches and decodes every instruction from memory (self-modifying code works), with signed 24-bit arithmetic,
  condition code, `JSUB`/`RSUB`, immediate/indirect addressing, floating point and `TD`/`RD`/`WD` devices.
* Stops when the program returns to the loader, jumps to itself, runs into data, executes `SVC`,
  hits a runtime error, or reaches the step limit.

## Documentation

[`docs/SIC-Assembler-Explanation-AR.pdf`](docs/SIC-Assembler-Explanation-AR.pdf) – full explanation of the theory and the program (Arabic).
