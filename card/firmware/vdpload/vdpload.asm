; VDPLOAD: keeps the card's watched fetch path busy while a listening card times the
; answers from outside (README.md). Runs about six minutes (96 x 65536 passes): it
; reads no keys, since in FAST mode a keyboard read also starts the card's VSYNC.
; MODE (POKE 16514): 0 IE on, with the card's NMIs; 1 IE off, the baseline.
MODE:   equ 16514
        org 16515
        push ix
        ex af,af'
        push af
        exx                     ; the alternate set too: USR is called from the ROM's
        push hl                 ; calculator, which keeps its own pointer in HL'
        push de
        push bc
        exx
        ld a,(MODE)
        ld e,0A0h               ; R1 with IE
        or a
        jr z,go
        ld e,80h                ; R1 without
go:     ld b,96
        ld c,0                  ; outer count in B, inner in HL'
outer:  exx
        ld hl,0
        exx
lp:     ld a,80h                ; the ROM's NMI routine (FAST) steps A': keep it from 0.
        ex af,af'               ; One EX, so that an NMI between never steps an A of FFh
        ld a,e
        out (7Fh),a
        ld a,81h
        out (7Fh),a             ; R1 again: an OUT, then a watched fetch
        in a,(7Fh)              ; status: clears F, so the next frame end brings an NMI
        ld hl,MODE              ; prefixed instructions: CB, DD, FD, ED
        bit 0,(hl)
        ld ix,MODE
        ld a,(ix+0)
        ld d,(iy+0)
        push hl
        or a
        sbc hl,de
        pop hl
        exx
        dec hl
        ld a,h
        or l
        exx
        jr nz,lp
        djnz outer
        ld a,80h
        out (7Fh),a
        ld a,81h
        out (7Fh),a             ; IE off
        exx
        pop bc
        pop de
        pop hl
        exx
        pop af
        ex af,af'
        pop ix
        ret
