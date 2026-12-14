; CHROMATEST machine code. It sits in line 10's REM. Assemble with:
;   z80asm -o chromatest.bin chromatest.asm
;
; Three entry points, called from BASIC with USR:
;   16514  detect: BC = 0 if Chroma 81 colour is there (bit 5 of port 7FEFh low)
;   16517  attr:   attribute file mode, a test card of all 16 x 16 colours
;   16520  chars:  character code mode, colours by character and pixel row
;
; The colour data is Chroma's 16K at C000h..FFFFh. A colour byte has the ink in bits
; 0-3 and the paper in bits 4-7, each G R B (bits 2, 1, 0) and then bright (bit 3).
; Leaves IX, IY and the alternate registers alone: the ROM's display routine needs
; them, so this runs in SLOW mode with the picture on. No byte of the code may be 76h,
; which would end the REM line early (make_chromatest.py checks).

D_FILE: equ 400Ch               ; system variable: address of the display file
PORT:   equ 7FEFh               ; Chroma 81 colour port
        org 16514

        jp detect
        jp attr
        jp chars

detect: ld bc,PORT
        in a,(c)
        and 20h                 ; 0: colour is there
        ld c,a
        ld b,0
        ret

; Attribute file mode. Rows 0-15 of the screen get character 08h (the grey checker,
; half ink and half paper), with paper = the row and ink = the column / 2, so every
; ink and paper pair shows. Rows 16-23 keep the BASIC's text in black on bright white.
; The attribute of the display file byte at D_FILE + n is at C000h | (D_FILE + n).
attr:   ld hl,(D_FILE)
        inc hl                  ; past the NEWLINE that starts the display file
        ld b,0                  ; row
arow:   ld c,0                  ; column
acol:   ld a,b
        cp 16
        jr nc,atext
        ld (hl),08h             ; the grey checker
        rlca                    ; paper = row
        rlca
        rlca
        rlca
        ld e,a
        ld a,c
        srl a                   ; ink = column / 2
        or e
        jr aput
atext:  ld a,0F0h               ; ink black, paper bright white
aput:   ld e,a
        ld a,h
        or 0C0h
        ld d,a                  ; DE: the attribute address
        ld a,e
        ld e,l
        ld (de),a
        inc hl
        inc c
        ld a,c
        cp 32
        jr nz,acol
        inc hl                  ; past this row's NEWLINE
        inc b
        ld a,b
        cp 24
        jr nz,arow
        ld a,35h                ; colour on, attribute file mode, border dull cyan
        jr setport

; Character code mode. The table at C000h has 8 bytes (one per pixel row) for each of
; the 64 characters, then 8 for each of the 64 inverse ones. Normal characters: ink
; changes with the pixel row (bright blue, red, magenta, green, cyan, yellow, then
; again), on bright white paper. Inverse characters: bright white letters (paper) on
; the same colours as ink, three steps on. Space (code 0) is all paper: bright white.
chars:  ld hl,0C000h
        ld b,0                  ; table byte, 0..1023, low byte here
        ld c,0                  ; and C: 0..3 for the high byte
cnext:  ld a,l
        and 07h                 ; pixel row
        ld e,a
        ld a,c
        cp 2                    ; C000h..C1FFh normal, C200h..C3FFh inverse
        ld a,e
        jr c,cnorm
        add a,3
cnorm:  call rowink             ; A = 1..6, then bright
        or 0F8h                 ; paper bright white, ink bright
        ld (hl),a
        inc hl
        inc b
        jr nz,cnext
        inc c
        ld a,c
        cp 4
        jr nz,cnext
        ld a,29h                ; colour on, character code mode, border bright blue
setport:
        ld bc,PORT
        out (c),a
        ld bc,0
        ret

; A = A mod 6, plus 1: a colour from blue (1) to yellow (6).
rowink: cp 6
        jr c,rdone
        sub 6
        jr rowink
rdone:  inc a
        ret
