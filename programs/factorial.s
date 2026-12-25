# Recursive factorial with a real call stack: exit code = 10! mod 256, a0 holds 10!.
        .text
main:
        li   a0, 10
        call fact
        mv   s0, a0             # keep the full result for --dump
        andi a0, a0, 255
        li   a7, 93
        ecall

# fact(n) = n * fact(n - 1); multiplication by shift-and-add (RV32I has no MUL)
fact:
        addi sp, sp, -16
        sw   ra, 12(sp)
        sw   a0, 8(sp)
        li   t0, 1
        bgt  a0, t0, recurse
        li   a0, 1
        j    fact_ret
recurse:
        addi a0, a0, -1
        call fact               # a0 = fact(n - 1)
        lw   t1, 8(sp)          # t1 = n
        li   t2, 0              # product
mul:    beqz t1, mul_done
        andi t3, t1, 1
        beqz t3, mul_skip
        add  t2, t2, a0
mul_skip:
        slli a0, a0, 1
        srli t1, t1, 1
        j    mul
mul_done:
        mv   a0, t2
fact_ret:
        lw   ra, 12(sp)
        addi sp, sp, 16
        ret
