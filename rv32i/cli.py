"""Assemble and run a RISC-V program.

    python -m rv32i programs/fibonacci.s
    python -m rv32i programs/bubble_sort.s --stats --dump a0,a1
"""

from __future__ import annotations

import argparse
import sys

from .assembler import AsmError, assemble
from .cpu import CPU, Trap


def run_source(source: str, max_steps: int = 10_000_000, trace: bool = False) -> CPU:
    prog = assemble(source)
    cpu = CPU()
    cpu.load_program(prog.words, prog.data, data_base=prog.data_base)
    if trace:
        cpu.trace = []
    return cpu.run(max_steps)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="rv32i")
    ap.add_argument("file")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--dump", help="comma-separated registers to print, e.g. a0,s1")
    ap.add_argument("--max-steps", type=int, default=10_000_000)
    args = ap.parse_args(argv)
    try:
        cpu = run_source(open(args.file).read(), args.max_steps)
    except (AsmError, Trap, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    sys.stdout.write(cpu.stdout.decode(errors="replace"))
    if args.dump:
        for r in args.dump.split(","):
            print(f"{r} = {cpu.reg(r.strip())}")
    if args.stats:
        s = cpu.stats
        print(f"instructions: {s.instructions}")
        for k, v in s.by_class.items():
            print(f"  {k:15} {v}")
    return cpu.exit_code or 0


if __name__ == "__main__":
    sys.exit(main())
