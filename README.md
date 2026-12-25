# RV32I Emulator and Assembler

A RISC-V **RV32I** instruction set simulator and a **two-pass assembler**, written in plain Python with no dependencies. It runs real assembly programs (string output, loops, arrays in memory, recursion with a stack) and reports instruction-mix statistics.

I built it to connect the computer architecture and digital design courses of my engineering degree to working code: every instruction format, immediate encoding and sign extension is implemented by hand.

## What is implemented

**CPU** (`rv32i/cpu.py`)

* All 37 RV32I user-level instructions used by programs: `LUI AUIPC JAL JALR`, six branches, five loads, three stores, nine ALU-immediate and ten ALU-register operations, plus `ECALL`, `EBREAK` and `FENCE` (no-op).
* 32 registers with `x0` hard-wired to zero, 32-bit wrap-around arithmetic, signed and unsigned comparisons, sign-extending loads.
* Flat little-endian memory (1 MiB by default) with bounds checking; stack pointer initialised near the top.
* Linux-style system calls: `write` (a7 = 64) and `exit` (a7 = 93).
* Statistics: instruction count by class (ALU, load, store, branch, jump, system) and taken branches; optional per-instruction trace.

**Assembler** (`rv32i/assembler.py`)

* Two passes: expand pseudo-instructions and place labels, then resolve labels and encode.
* ABI register names (`a0`, `sp`, `s1`, ...), `offset(reg)` addressing, decimal, hex and character literals.
* Pseudo-instructions: `li` (one or two instructions, with the `lui`/`addi` rounding fix for negative low parts), `la` (`auipc` + `addi`, PC-relative), `mv not neg seqz snez j jr call ret nop beqz bnez bltz bgez blez bgtz bgt ble bgtu bleu`.
* Directives: `.text .data .word .half .byte .ascii .asciz .string .space`.
* Errors name the source line: unknown labels, registers or instructions, immediates that do not fit, misaligned branch targets.

## Example programs

```bash
$ python -m rv32i programs/hello.s
Hello, RISC-V!

$ python -m rv32i programs/bubble_sort.s
-21
-4
0
3
...
88

$ python -m rv32i programs/factorial.s --dump s0 --stats
s0 = 3628800
instructions: 326
  alu             162
  load            19
  store           20
  branch          75
  jump            49
  system          1
  taken_branches  30
```

| Program | What it exercises |
|---|---|
| `hello.s` | data section, `la`, `write` system call |
| `fibonacci.s` | loops, function calls, decimal printing without a divide instruction |
| `bubble_sort.s` | arrays in memory, signed comparisons, nested loops |
| `factorial.s` | recursion with stack frames, multiplication by shift-and-add (RV32I has no `MUL`) |

## Tests

```bash
pip install pytest && pytest -q     # 21 tests
```

* Encodings checked against words computed by hand from the field layouts in the RISC-V specification (for example `addi x1, x0, 1` = `0x00100093`, `srai x5, x6, 3` = `0x40335293`).
* Branch and jump offsets in both directions.
* Semantics edge cases: arithmetic vs logical shift, signed vs unsigned compare, overflow wrap, `x0` writes ignored, byte loads with and without sign extension, all six branch conditions, large `li` constants.
* Every example program's exact output; error paths (bad labels, out-of-range immediates, runaway loops, out-of-bounds memory).

## Layout

```
rv32i/isa.py        formats, opcodes, encoder, sign extension
rv32i/cpu.py        fetch-decode-execute loop, memory, system calls, statistics
rv32i/assembler.py  two-pass assembler with pseudo-instructions and directives
rv32i/cli.py        command line
programs/           example assembly programs
```

## Next steps

* The M extension (`MUL`, `DIV`) and a disassembler for readable traces.
* A five-stage pipeline model with hazard detection to compare cycle counts with this single-cycle model.

## License

MIT
