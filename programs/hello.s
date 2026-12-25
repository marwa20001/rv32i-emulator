# Print a greeting with the write system call, then exit(0).
        .data
msg:    .asciz "Hello, RISC-V!\n"
        .text
main:
        li   a0, 1          # fd = stdout
        la   a1, msg        # buffer
        li   a2, 15         # length
        li   a7, 64         # write
        ecall
        li   a0, 0
        li   a7, 93         # exit
        ecall
