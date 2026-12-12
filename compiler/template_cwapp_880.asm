; cwapp_cwii: Wiz app patched INTO fx-880BTG (ML620909, 1MB) firmware ROM.
; Experimental port of template_cwapp.asm (580) to 880.
; Hook and RAM map TBD - this template mirrors 580 flow for initial compile.
; Free flash at 5:0E40 analogue (880 free window ~0x5C830 per 880pgr.asm).

type(ML620909)
model large

_ROMSEG EQU 5

    ORG 5C830h

_TRAMP:
    mov r0, #0
    st r0, 0E7F4H
    cmp r8, #0E0h
    bne _t_old
    b _APP
_t_old:
    cmp r8, #3
    bne _t_back
    b 25E88h
_t_back:
    b 25E22h

_BOOT_DISPATCH:
    cmp r0, #0E0h
    beq _BOOT_APP
    b 2E234h
_BOOT_APP:
    mov r0, #1
    st r0, 0E7F4H
    b _APP

_APP:
    push lr
    push psw
    push er0
    push er2
    push er4
    push er6
    push er8
    push er10
    push er12
    push er14
    mov er0, sp
    st r0, 0E5D3h
    st r1, 0E5D4h
    mov r4, #0E5h
    mov r5, #0EDh
    cmp er0, er4
    blts _save_fail
    mov r2, #0D5h
    mov r3, #0E5h
    mov r4, #0
    mov r5, #0F0h
_save_loop:
    cmp er0, er4
    beq _save_done
    l r6, [er0]
    st r6, [er2]
    add er0, #1
    add er2, #1
    b _save_loop
_save_fail:
    mov r0, #0
    st r0, 0E5D3h
    st r0, 0E5D4h
_save_done:
    di
    mov r0, #0CEh
    mov r1, #0DBh
    mov sp, er0
    mov r0, #0
    st r0, 0F041H
    mov er0, #0
    st er0, 0F044H
    st r0, 0F042H
    st er0, 0F046H
    bl __cwapp_preserve_init
    b _main

__exit:
    b __cwapp_return

__cwapp_reset:
    mov r0, #0
    st r0, 0E7F4H
    di
    mov r0, #0CEh
    mov r1, #0DBh
    mov sp, er0
    mov r0, #17h
    st r0, 0F028H
    mov r0, #0
    st r0, 0F042H
    st er0, 0F046H
    b 0A1CEh
