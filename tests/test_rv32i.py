from pathlib import Path

import pytest

from rv32i.assembler import AsmError, assemble
from rv32i.cli import main, run_source
from rv32i.cpu import CPU, Trap
from rv32i.isa import EncodingError, encode

PROGRAMS = Path(__file__).resolve().parents[1] / "programs"


@pytest.mark.parametrize("src,word", [
    ("addi x1, x0, 1", 0x00100093),
    ("addi x1, x1, -1", 0xFFF08093),
    ("add x3, x1, x2", 0x002081B3),
    ("sub x3, x1, x2", 0x402081B3),
    ("lw x5, 8(x2)", 0x00812283),
    ("sw x5, 8(x2)", 0x00512423),
    ("lui x5, 0x12345", 0x123452B7),
    ("srai x5, x6, 3", 0x40335293),
    ("ecall", 0x00000073),
    ("ebreak", 0x00100073),
])
def test_encodings_match_spec_field_layout(src, word):
    assert assemble(src).words == [word]


def test_branch_and_jump_offsets():
    prog = assemble("start: nop\nnop\nbeq x1, x2, start\njal x1, start")
    assert prog.words[2] == encode("beq", rs1=1, rs2=2, imm=-8)
    assert prog.words[3] == encode("jal", 1, imm=-12)


def run(src: str) -> CPU:
    return run_source(src + "\nebreak")


def test_alu_semantics():
    c = run("""
        li t0, -8
        srai t1, t0, 1        # arithmetic shift keeps sign
        srli t2, t0, 28       # logical shift
        li t3, 1
        sltu t4, t0, t3       # 0xfffffff8 < 1 unsigned? no
        slt t5, t0, t3        # -8 < 1 signed? yes
        li a0, 0x7fffffff
        addi a0, a0, 1        # wraps to 0x80000000
        addi zero, zero, 5    # x0 stays 0
    """)
    assert c.reg("t1") == (-4) & 0xFFFFFFFF
    assert c.reg("t2") == 0xF
    assert c.reg("t4") == 0 and c.reg("t5") == 1
    assert c.reg("a0") == 0x80000000 and c.reg("zero") == 0


def test_loads_sign_extend():
    c = run("""
        .data
    v:  .byte 0xF0, 0x7F
        .text
        la t0, v
        lb a0, 0(t0)
        lbu a1, 0(t0)
        lb a2, 1(t0)
    """)
    assert c.reg("a0") == 0xFFFFFFF0 and c.reg("a1") == 0xF0 and c.reg("a2") == 0x7F


def test_li_large_values():
    c = run("li a0, 0x12345678\nli a1, -2049\nli a2, 0x7ff")
    assert c.reg("a0") == 0x12345678
    assert c.reg("a1") == (-2049) & 0xFFFFFFFF
    assert c.reg("a2") == 0x7FF


def test_all_branches():
    c = run("""
        li a0, 0
        li t0, -1
        li t1, 1
        blt t0, t1, l1      # taken (signed)
        addi a0, a0, 100
    l1: bltu t0, t1, l2     # not taken (unsigned 0xffffffff > 1)
        addi a0, a0, 1
    l2: bgeu t0, t1, l3     # taken
        addi a0, a0, 100
    l3: bne t0, t1, l4      # taken
        addi a0, a0, 100
    l4: beq t0, t0, l5      # taken
        addi a0, a0, 100
    l5: bge t1, t0, end     # taken
        addi a0, a0, 100
    end:
    """)
    assert c.reg("a0") == 1


@pytest.mark.parametrize("name,expected", [
    ("hello.s", "Hello, RISC-V!\n"),
    ("fibonacci.s", "\n".join(str(x) for x in [0, 1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 610,
                                                987, 1597, 2584, 4181]) + "\n"),
    ("bubble_sort.s", "\n".join(map(str, sorted([29, -4, 17, 0, 88, 3, -21, 42, 7, 15]))) + "\n"),
])
def test_example_programs(name, expected):
    cpu = run_source((PROGRAMS / name).read_text())
    assert cpu.stdout.decode() == expected and cpu.exit_code == 0


def test_recursive_factorial():
    cpu = run_source((PROGRAMS / "factorial.s").read_text())
    assert cpu.reg("s0") == 3628800
    assert cpu.stats.by_class["store"] > 0  # used the stack


def test_errors():
    with pytest.raises(AsmError):
        assemble("j nowhere")
    with pytest.raises(AsmError):
        assemble("addi a0, a0, 5000")
    with pytest.raises(AsmError):
        assemble("frobnicate a0")
    with pytest.raises(EncodingError):
        encode("beq", rs1=1, rs2=2, imm=3)
    with pytest.raises(Trap):
        run_source("loop: j loop", max_steps=1000)
    with pytest.raises(Trap):
        run_source("li t0, -4\nlw a0, 0(t0)")


def test_cli(capsys, tmp_path):
    assert main([str(PROGRAMS / "hello.s"), "--stats"]) == 0
    out = capsys.readouterr().out
    assert "Hello" in out and "instructions:" in out
    bad = tmp_path / "bad.s"
    bad.write_text("j missing")
    assert main([str(bad)]) == 2
