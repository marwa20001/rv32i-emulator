"""Two-pass assembler for RV32I with common pseudo-instructions and data directives.

Pass 1 expands pseudo-instructions to a fixed number of real instructions and
assigns addresses to labels. Pass 2 resolves labels and encodes each
instruction. Text starts at address 0; data follows, word aligned.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .isa import OPS, REG, EncodingError, encode


class AsmError(ValueError):
    def __init__(self, line_no: int, msg: str):
        super().__init__(f"line {line_no}: {msg}")


@dataclass
class Program:
    words: list[int]
    data: bytes
    data_base: int
    labels: dict[str, int]
    source_map: dict[int, int]  # address -> source line


MEM = re.compile(r"^(-?\w+)?\((\w+)\)$")


def _int(tok: str) -> int:
    tok = tok.strip()
    if len(tok) == 3 and tok[0] == tok[2] == "'":
        return ord(tok[1])
    return int(tok, 0)


def _reg(tok: str, ln: int) -> int:
    t = tok.strip().lower()
    if t not in REG:
        raise AsmError(ln, f"unknown register {tok!r}")
    return REG[t]


def _split(args: str) -> list[str]:
    return [a.strip() for a in args.split(",")] if args.strip() else []


def _hi_lo(value: int):
    value &= 0xFFFFFFFF
    lo = value & 0xFFF
    if lo >= 0x800:
        lo -= 0x1000
    hi = ((value - lo) >> 12) & 0xFFFFF
    return hi, lo


def expand(op: str, args: list[str], ln: int) -> list[tuple[str, list[str]]]:
    """Return the real instructions for one source instruction (labels unresolved)."""
    if op == "nop":
        return [("addi", ["zero", "zero", "0"])]
    if op == "mv":
        return [("addi", [args[0], args[1], "0"])]
    if op == "not":
        return [("xori", [args[0], args[1], "-1"])]
    if op == "neg":
        return [("sub", [args[0], "zero", args[1]])]
    if op == "seqz":
        return [("sltiu", [args[0], args[1], "1"])]
    if op == "snez":
        return [("sltu", [args[0], "zero", args[1]])]
    if op == "li":
        v = _int(args[1])
        if -2048 <= v <= 2047:
            return [("addi", [args[0], "zero", str(v)])]
        hi, lo = _hi_lo(v)
        out = [("lui", [args[0], str(hi)])]
        return out + ([("addi", [args[0], args[0], str(lo)])] if lo else [("addi", [args[0], args[0], "0"])])
    if op == "la":
        return [("auipc", [args[0], f"%pcrel_hi({args[1]})"]), ("addi", [args[0], args[0], f"%pcrel_lo({args[1]})"])]
    if op == "j":
        return [("jal", ["zero", args[0]])]
    if op == "jr":
        return [("jalr", ["zero", args[0], "0"])]
    if op == "ret":
        return [("jalr", ["zero", "ra", "0"])]
    if op == "call":
        return [("jal", ["ra", args[0]])]
    if op == "jal" and len(args) == 1:
        return [("jal", ["ra", args[0]])]
    branch_z = {"beqz": "beq", "bnez": "bne", "bltz": "blt", "bgez": "bge"}
    if op in branch_z:
        return [(branch_z[op], [args[0], "zero", args[1]])]
    if op in ("blez", "bgtz"):
        return [({"blez": "bge", "bgtz": "blt"}[op], ["zero", args[0], args[1]])]
    if op in ("bgt", "ble", "bgtu", "bleu"):
        real = {"bgt": "blt", "ble": "bge", "bgtu": "bltu", "bleu": "bgeu"}[op]
        return [(real, [args[1], args[0], args[2]])]
    if op not in OPS:
        raise AsmError(ln, f"unknown instruction {op!r}")
    return [(op, args)]


def assemble(source: str) -> Program:
    text: list[tuple[int, str, list[str], int]] = []  # (addr, op, args, line)
    data = bytearray()
    data_labels: dict[str, int] = {}
    labels: dict[str, int] = {}
    section = "text"
    pc = 0
    for ln, raw in enumerate(source.splitlines(), start=1):
        line = raw.split("#")[0].strip()
        while True:
            m = re.match(r"^([A-Za-z_.][\w.]*):\s*(.*)$", line)
            if not m:
                break
            name, line = m.group(1), m.group(2)
            if name in labels or name in data_labels:
                raise AsmError(ln, f"duplicate label {name!r}")
            if section == "text":
                labels[name] = pc
            else:
                data_labels[name] = len(data)
        if not line:
            continue
        op, _, rest = line.partition(" ")
        op = op.lower()
        if op in (".text", ".data"):
            section = op[1:]
            continue
        if op in (".globl", ".global", ".section", ".align", ".p2align"):
            continue
        if section == "data":
            if op == ".word":
                for v in _split(rest):
                    data += (_int(v) & 0xFFFFFFFF).to_bytes(4, "little")
            elif op == ".half":
                for v in _split(rest):
                    data += (_int(v) & 0xFFFF).to_bytes(2, "little")
            elif op == ".byte":
                for v in _split(rest):
                    data += (_int(v) & 0xFF).to_bytes(1, "little")
            elif op in (".asciz", ".string", ".ascii"):
                s = rest.strip()
                if not (s.startswith('"') and s.endswith('"')):
                    raise AsmError(ln, "string must be in double quotes")
                data += s[1:-1].encode().decode("unicode_escape").encode("latin-1")
                if op != ".ascii":
                    data += b"\x00"
            elif op == ".space":
                data += bytes(_int(rest))
            else:
                raise AsmError(ln, f"unsupported data directive {op}")
            continue
        for real_op, real_args in expand(op, _split(rest), ln):
            text.append((pc, real_op, real_args, ln))
            pc += 4

    data_base = (pc + 3) // 4 * 4
    labels.update({k: data_base + v for k, v in data_labels.items()})

    words, smap = [], {}
    pending_hi: dict[str, int] = {}
    for addr, op, args, ln in text:
        try:
            words.append(_encode_one(addr, op, args, labels, pending_hi, ln))
        except (EncodingError, KeyError, ValueError, IndexError) as e:
            if isinstance(e, AsmError):
                raise
            raise AsmError(ln, f"{op} {', '.join(args)}: {e}") from None
        smap[addr] = ln
    return Program(words, bytes(data), data_base, labels, smap)


def _target(tok: str, labels, ln) -> int:
    if tok in labels:
        return labels[tok]
    try:
        return _int(tok)
    except ValueError:
        raise AsmError(ln, f"unknown label {tok!r}") from None


def _encode_one(addr, op, args, labels, pending_hi, ln) -> int:
    fmt = OPS[op][0]
    if fmt == "SYS":
        return encode(op)
    if fmt == "R":
        return encode(op, _reg(args[0], ln), _reg(args[1], ln), _reg(args[2], ln))
    if fmt == "U":
        if args[1].startswith("%pcrel_hi("):
            sym = args[1][10:-1]
            offset = (_target(sym, labels, ln) - addr) & 0xFFFFFFFF
            hi, lo = _hi_lo(offset)
            pending_hi[sym] = lo
            return encode(op, _reg(args[0], ln), imm=hi)
        return encode(op, _reg(args[0], ln), imm=_int(args[1]) & 0xFFFFF)
    if fmt == "J":
        return encode(op, _reg(args[0], ln), imm=_target(args[1], labels, ln) - addr)
    if fmt == "B":
        return encode(op, rs1=_reg(args[0], ln), rs2=_reg(args[1], ln), imm=_target(args[2], labels, ln) - addr)
    if fmt == "S":
        m = MEM.match(args[1].replace(" ", ""))
        if not m:
            raise AsmError(ln, f"expected offset(register), got {args[1]!r}")
        return encode(op, rs1=_reg(m.group(2), ln), rs2=_reg(args[0], ln), imm=_int(m.group(1) or "0"))
    # I-type
    if op.startswith("l") or (op == "jalr" and len(args) == 2):
        m = MEM.match(args[1].replace(" ", ""))
        if not m:
            raise AsmError(ln, f"expected offset(register), got {args[1]!r}")
        return encode(op, _reg(args[0], ln), _reg(m.group(2), ln), imm=_int(m.group(1) or "0"))
    if args[2].startswith("%pcrel_lo("):
        sym = args[2][10:-1]
        return encode(op, _reg(args[0], ln), _reg(args[1], ln), imm=pending_hi.pop(sym))
    return encode(op, _reg(args[0], ln), _reg(args[1], ln), imm=_int(args[2]))
