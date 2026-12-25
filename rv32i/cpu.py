"""Single-cycle functional model of an RV32I hart with a flat little-endian memory."""

from __future__ import annotations

from dataclasses import dataclass, field

from .isa import ABI, sext

MASK = 0xFFFFFFFF


class Trap(Exception):
    pass


@dataclass
class Stats:
    instructions: int = 0
    by_class: dict = field(default_factory=lambda: {"alu": 0, "load": 0, "store": 0, "branch": 0,
                                                    "jump": 0, "system": 0, "taken_branches": 0})


class CPU:
    def __init__(self, memory_size: int = 1 << 20):
        self.x = [0] * 32
        self.pc = 0
        self.mem = bytearray(memory_size)
        self.halted = False
        self.exit_code = None
        self.stdout = bytearray()
        self.stats = Stats()
        self.trace: list[str] | None = None

    # ---- memory -------------------------------------------------------------
    def _addr(self, a: int, size: int) -> int:
        a &= MASK
        if a + size > len(self.mem):
            raise Trap(f"memory access out of range at 0x{a:08x}")
        return a

    def load(self, a: int, size: int, signed: bool) -> int:
        a = self._addr(a, size)
        v = int.from_bytes(self.mem[a : a + size], "little")
        return sext(v, 8 * size) & MASK if signed else v

    def store(self, a: int, size: int, value: int) -> None:
        a = self._addr(a, size)
        self.mem[a : a + size] = (value & ((1 << (8 * size)) - 1)).to_bytes(size, "little")

    def load_program(self, words: list[int], data: bytes = b"", base: int = 0, data_base: int | None = None):
        for i, w in enumerate(words):
            self.store(base + 4 * i, 4, w)
        if data:
            db = data_base if data_base is not None else base + 4 * len(words)
            self.mem[db : db + len(data)] = data
        self.pc = base
        self.x[2] = len(self.mem) - 16  # stack pointer near top of memory

    # ---- execution ------------------------------------------------------------
    def _set(self, rd: int, v: int):
        if rd:
            self.x[rd] = v & MASK

    def step(self):
        inst = self.load(self.pc, 4, False)
        opc = inst & 0x7F
        rd = (inst >> 7) & 0x1F
        f3 = (inst >> 12) & 7
        rs1 = (inst >> 15) & 0x1F
        rs2 = (inst >> 20) & 0x1F
        f7 = inst >> 25
        a, b = self.x[rs1], self.x[rs2]
        sa, sb = sext(a, 32), sext(b, 32)
        imm_i = sext(inst >> 20, 12)
        next_pc = (self.pc + 4) & MASK
        st = self.stats.by_class
        if self.trace is not None:
            self.trace.append(f"{self.pc:08x}: {inst:08x}")

        if opc == 0b0110111:  # LUI
            self._set(rd, inst & 0xFFFFF000); st["alu"] += 1
        elif opc == 0b0010111:  # AUIPC
            self._set(rd, self.pc + (inst & 0xFFFFF000)); st["alu"] += 1
        elif opc == 0b1101111:  # JAL
            imm = sext(((inst >> 31) << 20) | (((inst >> 12) & 0xFF) << 12) | (((inst >> 20) & 1) << 11)
                       | (((inst >> 21) & 0x3FF) << 1), 21)
            self._set(rd, next_pc); next_pc = (self.pc + imm) & MASK; st["jump"] += 1
        elif opc == 0b1100111:  # JALR
            target = (a + imm_i) & ~1 & MASK
            self._set(rd, next_pc); next_pc = target; st["jump"] += 1
        elif opc == 0b1100011:  # branches
            imm = sext(((inst >> 31) << 12) | (((inst >> 7) & 1) << 11) | (((inst >> 25) & 0x3F) << 5)
                       | (((inst >> 8) & 0xF) << 1), 13)
            take = {0: a == b, 1: a != b, 4: sa < sb, 5: sa >= sb, 6: a < b, 7: a >= b}.get(f3)
            if take is None:
                raise Trap(f"illegal branch funct3 {f3}")
            st["branch"] += 1
            if take:
                next_pc = (self.pc + imm) & MASK; st["taken_branches"] += 1
        elif opc == 0b0000011:  # loads
            size, signed = {0: (1, True), 1: (2, True), 2: (4, False), 4: (1, False), 5: (2, False)}[f3]
            self._set(rd, self.load(a + imm_i, size, signed)); st["load"] += 1
        elif opc == 0b0100011:  # stores
            imm = sext(((inst >> 25) << 5) | ((inst >> 7) & 0x1F), 12)
            self.store(a + imm, {0: 1, 1: 2, 2: 4}[f3], b); st["store"] += 1
        elif opc == 0b0010011:  # ALU immediate
            sh = rs2
            r = {0: a + imm_i, 2: int(sa < imm_i), 3: int(a < (imm_i & MASK)), 4: a ^ (imm_i & MASK),
                 6: a | (imm_i & MASK), 7: a & (imm_i & MASK), 1: a << sh,
                 5: (sa >> sh) if f7 & 0x20 else (a >> sh)}[f3]
            self._set(rd, r); st["alu"] += 1
        elif opc == 0b0110011:  # ALU register
            sh = b & 0x1F
            if f3 == 0:
                r = a - b if f7 & 0x20 else a + b
            elif f3 == 5:
                r = (sa >> sh) if f7 & 0x20 else (a >> sh)
            else:
                r = {1: a << sh, 2: int(sa < sb), 3: int(a < b), 4: a ^ b, 6: a | b, 7: a & b}[f3]
            self._set(rd, r); st["alu"] += 1
        elif opc == 0b1110011:  # ECALL / EBREAK
            st["system"] += 1
            if inst >> 20 == 1:
                self.halted = True
            else:
                self._syscall()
        elif opc == 0b0001111:  # FENCE: no-op in a single-hart model
            pass
        else:
            raise Trap(f"illegal instruction 0x{inst:08x} at pc 0x{self.pc:08x}")
        self.pc = next_pc
        self.stats.instructions += 1

    def _syscall(self):
        """Linux-style calls: a7=64 write(fd, buf, len), a7=93 exit(code)."""
        num = self.x[17]
        if num == 93:
            self.exit_code = sext(self.x[10], 32)
            self.halted = True
        elif num == 64:
            buf, n = self.x[11], self.x[12]
            self.stdout += bytes(self.mem[self._addr(buf, n) : buf + n])
            self.x[10] = n
        else:
            raise Trap(f"unsupported syscall {num}")

    def run(self, max_steps: int = 10_000_000):
        for _ in range(max_steps):
            if self.halted:
                return self
            self.step()
        raise Trap(f"did not halt within {max_steps} instructions")

    def reg(self, name: str) -> int:
        return self.x[ABI.index(name)] if name in ABI else self.x[int(name[1:])]
