; IFACE machine code: one of OpenSpand's short interface commands, and its answer.
; It sits in line 10's REM. Assemble with: z80asm -o iface.bin iface.asm
;
; POKE 16514 with the command, then USR 16515 gives the byte the card answers on
; port 07h. The commands used here (upstream's HRT_impl.h, PRT7):
;   1Dh  interface id: 0Fh OpenSpand (extended mode), 03h ZXpand+ (compatible)
;   A0h  the joystick port, raw: bits 7..3 up, down, left, right, fire, 0 = pressed
;   A1h  the key the joystick stands for, as INKEY$ sees it
;   ACh  the config byte (CONFIG "C")
;   B6h, B7h  green LED on, off;  B8h, B9h  red LED on, off (in blinky mode)

CMD:    equ 16514
        org 16515

start:  ld a,(CMD)
        ld bc,0E007h
        out (c),a
        ld b,20                 ; give the card a moment
wait:   djnz wait
        in a,(07h)
        ld c,a
        ld b,0
        ret
