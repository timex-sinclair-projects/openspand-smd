; VSYNCTEST: in FAST mode, a keyboard read and an OUT on every pass of a tight loop,
; as ZX81 sound routines do (README.md). On the card each keyboard read with the NMI
; generator off starts VSYNC and the OUT ends it, so every pass ends a "frame".
; MODE (POKE 16514): 0 IN from port FEh (the keyboard), 1 IN from port FFh (not the
; keyboard: the same loop, with no VSYNC). DELAY (16515): extra loops per pass, 0 none.
; OUTER (16516): how many times 65,536 passes.
MODE:   equ 16514
DELAY:  equ 16515
OUTER:  equ 16516
        org 16517
        push ix                 ; USR is called from the ROM's calculator: keep IX,
        ex af,af'               ; A' and the alternate set (HL' is its pointer)
        push af
        exx
        push hl
        push de
        push bc
        exx
        ld bc,7FFEh             ; row 7Fh of the keyboard, port FEh
        ld a,(MODE)
        or a
        jr z,go
        inc c                   ; port FFh: no device answers, nothing starts VSYNC
go:     ld a,(DELAY)
        ld d,a
        ld a,(OUTER)
        ld (count),a
outer:  ld hl,0
lp:     in a,(c)                ; mode 0: VSYNC on, on the ULA and on the card
        out (0FFh),a            ; any OUT ends it
        ld a,d
        or a
        jr z,nd
        ld e,d
dl:     dec e
        jr nz,dl
nd:     dec hl
        ld a,h
        or l
        jr nz,lp
        ld a,(count)
        dec a
        ld (count),a
        jr nz,outer
        exx
        pop bc
        pop de
        pop hl
        exx
        pop af
        ex af,af'
        pop ix
        ld bc,0
        ret
count:  defb 0
