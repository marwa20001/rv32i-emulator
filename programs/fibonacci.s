# Print the first 20 Fibonacci numbers, one per line.
        .text
main:
        li   s0, 0              # F(n)
        li   s1, 1              # F(n+1)
        li   s2, 20             # count
loop:
        mv   a0, s0
        call print_int
        add  t0, s0, s1
        mv   s0, s1
        mv   s1, t0
        addi s2, s2, -1
        bnez s2, loop
        li   a0, 0
        li   a7, 93
        ecall

# print_int: write the signed integer in a0 followed by a newline.
# Uses a 16-byte buffer on the stack; clobbers t0-t3, a0-a2, a7.
print_int:
        addi sp, sp, -32
        sw   ra, 28(sp)
        addi t0, sp, 15         # t0 = end of digit buffer
        li   t1, 10
        sb   t1, 0(t0)          # trailing newline
        mv   t2, a0             # t2 = value
        li   t3, 0              # t3 = negative flag
        bgez t2, pi_digits
        li   t3, 1
        neg  t2, t2
pi_digits:
        addi t0, t0, -1
        # divide by 10 using repeated subtraction of 10 (RV32I has no divide)
        li   a1, 0              # quotient
pi_div: blt  t2, t1, pi_divdone
        sub  t2, t2, t1
        addi a1, a1, 1
        j    pi_div
pi_divdone:
        addi t2, t2, 48         # remainder -> ASCII
        sb   t2, 0(t0)
        mv   t2, a1
        bnez t2, pi_digits
        beqz t3, pi_write
        addi t0, t0, -1
        li   t2, 45             # minus sign
        sb   t2, 0(t0)
pi_write:
        addi a2, sp, 16
        sub  a2, a2, t0         # length = buffer end + 1 - start
        mv   a1, t0
        li   a0, 1
        li   a7, 64
        ecall
        lw   ra, 28(sp)
        addi sp, sp, 32
        ret

