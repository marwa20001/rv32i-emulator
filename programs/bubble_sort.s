# Sort an array of signed words in place with bubble sort, then print it.
        .data
array:  .word 29, -4, 17, 0, 88, 3, -21, 42, 7, 15
n:      .word 10
        .text
main:
        la   s0, array
        la   t0, n
        lw   s1, 0(t0)          # s1 = n
outer:
        li   s2, 0              # swapped = false
        li   s3, 1              # i = 1
inner:
        bge  s3, s1, inner_done
        slli t1, s3, 2
        add  t1, s0, t1         # &a[i]
        lw   t2, -4(t1)         # a[i-1]
        lw   t3, 0(t1)          # a[i]
        ble  t2, t3, no_swap
        sw   t3, -4(t1)
        sw   t2, 0(t1)
        li   s2, 1
no_swap:
        addi s3, s3, 1
        j    inner
inner_done:
        addi s1, s1, -1         # largest element is now in place
        bnez s2, outer
        # print the sorted array
        la   t0, n
        lw   s1, 0(t0)
        li   s3, 0
print_loop:
        bge  s3, s1, done
        slli t1, s3, 2
        add  t1, s0, t1
        lw   a0, 0(t1)
        call print_int
        addi s3, s3, 1
        j    print_loop
done:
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

