; CHRTEST machine code: OpenSpand's CHR$64 and CHR$128 graphics.
; It sits in line 10's REM. Assemble with: z80asm -o chrtest.bin chrtest.asm
;
; With the gfx mode on CHR$64/128 (menu G, or POKE 16,101) and 8K of RAM at 2000h
; (menu 8, or POKE 16,8), the ULA's character rows come from the page the Z80's
; I register points at. Bit 0 of I picks CHR$128: inverse characters then have a
; table of their own, 200h higher.
;
; MODE (POKEd by BASIC): 0 the ROM's characters (I = 1Eh); 1 CHR$64 (I = 20h);
; 2 CHR$128 (I = 21h). For 1 and 2 it first writes two tables:
;   2000h  the ROM's 64 characters mirrored left to right
;   2200h  the ROM's 64 characters upside down
; So in CHR$64 all text is mirrored; in CHR$128 normal text is mirrored and
; inverse text is upside down. RAMOK is 0 if the tables read back right.
; Leaves IX, IY and the alternate registers alone.

        org 16514

MODE:   db 0
RAMOK:  db 0

start:  ld a,(MODE)
        or a
        ld a,1Eh
        jr z,seti

        xor a                   ; POKE 16,0: the base ROM, whose characters are at
        ld (16),a               ; 1E00h. With the ZXPAND overlay in, a read there
                                ; gets overlay code (the picture still uses the base
                                ; ROM's characters, so the tables were garbage)
        ld hl,1E00h             ; mirrored, at 2000h
        ld de,2000h
        ld bc,200h
mir:    ld a,(hl)
        push bc
        ld c,a
        ld b,8
rv:     rr c
        rla
        djnz rv
        pop bc
        ld (de),a
        inc hl
        inc de
        dec bc
        ld a,b
        or c
        jr nz,mir

        ld hl,1E00h             ; upside down, at 2200h
        ld de,2207h             ; row 7 of character 0
        ld b,64
chr:    push bc
        ld b,8
row:    ld a,(hl)
        ld (de),a
        inc hl
        dec de
        djnz row
        ex de,hl
        ld bc,16
        add hl,bc               ; row 7 of the next character
        ex de,hl
        pop bc
        djnz chr

        ld hl,1E00h             ; check: 2000h mirrored, 2200h flipped
        ld de,2000h
        ld bc,200h
        ld a,0
        ld (RAMOK),a
chk:    ld a,(hl)
        push bc
        ld c,a
        ld b,8
rv2:    rr c
        rla
        djnz rv2
        pop bc
        ex de,hl
        cp (hl)
        ex de,hl
        jr nz,bad
        inc hl
        inc de
        dec bc
        ld a,b
        or c
        jr nz,chk
        ld a,(2336h)            ; spot check the flipped table: row 1 of A (26h)
        ld hl,1F31h             ; goes to row 6
        cp (hl)
        jr z,ok
bad:    ld a,1
        ld (RAMOK),a
ok:     ld a,255                ; POKE 16,255: the overlay ROM back
        ld (16),a
        ld a,(MODE)
        dec a
        ld a,20h
        jr z,seti
        inc a                   ; 21h: CHR$128
seti:   ld i,a
        ret
