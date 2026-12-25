"""Instruction formats and encodings for the RV32I base integer ISA (spec v2.1)."""

from __future__ import annotations

ABI = ["zero", "ra", "sp", "gp", "tp", "t0", "t1", "t2", "s0", "s1", "a0", "a1", "a2", "a3", "a4", "a5",
       "a6", "a7", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9", "s10", "s11", "t3", "t4", "t5", "t6"]
REG = {f"x{i}": i for i in range(32)} | {n: i for i, n in enumerate(ABI)} | {"fp": 8}

# name: (format, opcode, funct3, funct7)
OPS = {
    "lui": ("U", 0b0110111, None, None), "auipc": ("U", 0b0010111, None, None),
    "jal": ("J", 0b1101111, None, None), "jalr": ("I", 0b1100111, 0, None),
    "beq": ("B", 0b1100011, 0, None), "bne": ("B", 0b1100011, 1, None), "blt": ("B", 0b1100011, 4, None),
    "bge": ("B", 0b1100011, 5, None), "bltu": ("B", 0b1100011, 6, None), "bgeu": ("B", 0b1100011, 7, None),
    "lb": ("I", 0b0000011, 0, None), "lh": ("I", 0b0000011, 1, None), "lw": ("I", 0b0000011, 2, None),
    "lbu": ("I", 0b0000011, 4, None), "lhu": ("I", 0b0000011, 5, None),
    "sb": ("S", 0b0100011, 0, None), "sh": ("S", 0b0100011, 1, None), "sw": ("S", 0b0100011, 2, None),
    "addi": ("I", 0b0010011, 0, None), "slti": ("I", 0b0010011, 2, None), "sltiu": ("I", 0b0010011, 3, None),
    "xori": ("I", 0b0010011, 4, None), "ori": ("I", 0b0010011, 6, None), "andi": ("I", 0b0010011, 7, None),
    "slli": ("I", 0b0010011, 1, 0), "srli": ("I", 0b0010011, 5, 0), "srai": ("I", 0b0010011, 5, 0b0100000),
    "add": ("R", 0b0110011, 0, 0), "sub": ("R", 0b0110011, 0, 0b0100000), "sll": ("R", 0b0110011, 1, 0),
    "slt": ("R", 0b0110011, 2, 0), "sltu": ("R", 0b0110011, 3, 0), "xor": ("R", 0b0110011, 4, 0),
    "srl": ("R", 0b0110011, 5, 0), "sra": ("R", 0b0110011, 5, 0b0100000), "or": ("R", 0b0110011, 6, 0),
    "and": ("R", 0b0110011, 7, 0),
    "ecall": ("SYS", 0b1110011, 0, None), "ebreak": ("SYS", 0b1110011, 0, None),
}


class EncodingError(ValueError):
    pass


def _check(value: int, bits: int, signed: bool = True, align: int = 1):
    lo, hi = (-(1 << (bits - 1)), (1 << (bits - 1)) - 1) if signed else (0, (1 << bits) - 1)
    if not lo <= value <= hi:
        raise EncodingError(f"immediate {value} does not fit in {bits} bits")
    if value % align:
        raise EncodingError(f"offset {value} is not a multiple of {align}")


def encode(op: str, rd=0, rs1=0, rs2=0, imm=0) -> int:
    fmt, opc, f3, f7 = OPS[op]
    if fmt == "R":
        return (f7 << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | opc
    if fmt == "I":
        if op in ("slli", "srli", "srai"):
            _check(imm, 5, signed=False)
            imm = (f7 << 5) | imm
        else:
            _check(imm, 12)
        return ((imm & 0xFFF) << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | opc
    if fmt == "S":
        _check(imm, 12)
        i = imm & 0xFFF
        return ((i >> 5) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | ((i & 0x1F) << 7) | opc
    if fmt == "B":
        _check(imm, 13, align=2)
        i = imm & 0x1FFF
        return (((i >> 12) & 1) << 31) | (((i >> 5) & 0x3F) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) \
            | (((i >> 1) & 0xF) << 8) | (((i >> 11) & 1) << 7) | opc
    if fmt == "U":
        _check(imm, 20, signed=False)
        return (imm << 12) | (rd << 7) | opc
    if fmt == "J":
        _check(imm, 21, align=2)
        i = imm & 0x1FFFFF
        return (((i >> 20) & 1) << 31) | (((i >> 1) & 0x3FF) << 21) | (((i >> 11) & 1) << 20) \
            | (((i >> 12) & 0xFF) << 12) | (rd << 7) | opc
    if fmt == "SYS":
        return (1 << 20 if op == "ebreak" else 0) | opc
    raise EncodingError(op)


def sext(value: int, bits: int) -> int:
    sign = 1 << (bits - 1)
    return (value & (sign - 1)) - (value & sign)
