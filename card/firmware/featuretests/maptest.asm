; MAPTEST machine code: what answers in each 1K block of 0000h..FFFFh.
; It sits in line 10's REM. Assemble with: z80asm -o maptest.bin maptest.asm
;
; For each block it tries one byte, at offset 300h:
;   - read it, write its complement, read it back, and put the first value back;
;   - from 8000h up, also watch the byte 8000h lower, to see a mirror.
; and writes one character per block to MAP (ZX81 codes):
;   R  RAM: the complement read back
;   M  RAM that is a mirror of the block 8000h lower (writes show up there too)
;   O  read-only, not all FFh: ROM, or a ROM echo
;   -  read-only, every byte of the 1K reads FFh: nothing there
;   ?  read back as neither value: a fault, or two things driving the bus
;
; Run it in FAST mode. Nothing else runs between the write and the restore, so
; the test byte can land anywhere, the program and the display file included,
; except in this code, which is below 4300h. No stack use in that window.
; Leaves IX, IY and the alternate registers alone.

CH_R:   equ 37h
CH_M:   equ 32h
CH_O:   equ 34h
CH_NONE: equ 16h                ; '-'
CH_BAD: equ 0Fh                 ; '?'
OFF:    equ 300h

        org 16514

start:  ld hl,OFF               ; block 0
        ld de,MAP
blk:    push de
        ld d,h                  ; DE: the byte 8000h lower, or HL itself below 8000h
        ld e,l
        res 7,d
        ld a,(de)
        ld c,a                  ; C: that byte before
        ld a,(hl)
        ld b,a                  ; B: the test byte before
        cpl
        ld (hl),a               ; -- write the complement
        ld a,(de)
        xor c
        ld c,a                  ; C: nonzero if the lower byte changed
        ld a,(hl)
        ld (hl),b               ; -- put it back
        pop de
        xor b                   ; FFh: wrote; 0: read-only; else neither
        jr z,ronly
        inc a
        ld a,CH_BAD
        jr nz,store
        ld a,CH_R
        bit 7,h
        jr z,store              ; below 8000h: no mirror test
        inc c
        dec c
        jr z,store
        ld a,CH_M
        jr store

ronly:  push hl                 ; every byte of the 1K FFh?
        ld a,h
        and 0FCh
        ld h,a
        ld l,0
        ld bc,400h
ffchk:  ld a,(hl)
        inc a
        jr nz,isrom
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,ffchk
        pop hl
        ld a,CH_NONE
        jr store
isrom:  pop hl
        ld a,CH_O

store:  ld (de),a
        inc de
        ld bc,400h
        add hl,bc
        jr nc,blk               ; carry once past FFFFh: 64 blocks done
        ret

MAP:    ds 64,0
