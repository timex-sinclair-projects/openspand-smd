; VDPPIC: a test card for the OpenSpand Card's TMS9918A picture (phase 2).
; Assembles with z80asm; make_vdppic.py puts it in a REM and writes VDPPIC.P.
;
; card (CODE): sets up Graphics I and fills VRAM, then once a frame moves a sprite and
;              shows, on the TMS picture, how long the card took to draw its longest
;              line (port 5Fh) and how many lines it drew late (port 5Dh). SPACE turns
;              the TMS picture off and returns the longest line seen, in microseconds,
;              in BC. Run it in FAST mode: it reads the keyboard itself.
;
; The card:
;   row 0        title
;   rows 2..7    16 colour bars, 0 to 15 (0 is transparent: the backdrop shows)
;   row 8        their numbers
;   rows 10, 11  checkerboard, 2-line stripes, 1-pixel columns, boxes
;   rows 13, 14  the ZX81 character set (a copy here: with OpenSpand, ZXpand's code
;                fills 1E00h..1FFFh, and the characters come from another ROM)
;   rows 16, 17  five 16 x 16 sprites on the same lines: only four show (5S, sprite 4)
;   rows 18..21  measurements and status
;   rows 22, 23  two sprites overlapping (C) and one moving across
; The border is the backdrop colour, dark blue.

MAXUS:  equ 16514               ; the longest line seen, microseconds
LATE:   equ 16515               ; lines drawn late while the card was up
STAT:   equ 16516               ; the last frame's status: every flag seen, F's number
VDATA:  equ 3Fh
VCTRL:  equ 7Fh
RENDUS: equ 5Fh                 ; card only: longest line in the last frame, us
RENDLT: equ 5Dh                 ; card only: lines drawn late, a count

NAME:   equ 1800h               ; name table (R2 = 06h)
COLR:   equ 2000h               ; colour table (R3 = 80h)
SATTR:  equ 1B00h               ; sprite attributes (R5 = 36h)
SPATT:  equ 3800h               ; sprite patterns (R6 = 07h)

        org 16520               ; 16514 + 6

card:   ld a,82h                ; 16K, picture off while VRAM is filled
        out (VCTRL),a
        ld a,81h
        out (VCTRL),a
        ld hl,0000h             ; clear all 16K
        call setw
        ld bc,4000h
clr:    xor a
        out (VDATA),a
        dec bc
        ld a,b
        or c
        jr nz,clr

        ld hl,0000h             ; patterns 0..63: the ZX81 character set
        call setw
        ld hl,font
        ld bc,512
        call copy
        ld hl,test              ; 64..67: the test patterns
        ld bc,32
        call copy
        ld hl,8*128             ; 128..255: solid
        call setw
        ld bc,1024
fill:   ld a,0FFh
        out (VDATA),a
        dec bc
        ld a,b
        or c
        jr nz,fill

        ld hl,COLR              ; colours: characters white on the backdrop,
        call setw
        ld b,8
        ld a,0F0h
c1:     out (VDATA),a
        djnz c1
        ld b,8                  ; test patterns white on black,
        ld a,0F1h
c2:     out (VDATA),a
        djnz c2
        ld a,01h                ; bars 0..15 in their own colour
c3:     out (VDATA),a
        add a,10h
        jr nc,c3

        ld de,NAME+2*32         ; bars: rows 2..7, two columns each
        ld b,6
bars:   push bc
        ex de,hl
        call setw
        ex de,hl
        ld a,128
bar:    out (VDATA),a
        out (VDATA),a
        add a,8
        jr nz,bar
        ld hl,32
        add hl,de
        ex de,hl
        pop bc
        djnz bars
        ld hl,NAME+8*32         ; their numbers
        call setw
        ld a,1Ch                ; "0"
num:    out (VDATA),a
        push af
        xor a
        out (VDATA),a
        pop af
        inc a
        cp 2Ch                  ; past "F"
        jr nz,num
        ld hl,NAME+10*32        ; test patterns: rows 10 and 11, 8 columns each
        call setw
        ld c,2
tp:     ld a,64
tp1:    ld b,8
tp2:    out (VDATA),a
        djnz tp2
        inc a
        cp 68
        jr nz,tp1
        dec c
        jr nz,tp
        ld hl,NAME+13*32        ; the character set, rows 13 and 14
        call setw
        xor a
cs:     out (VDATA),a
        inc a
        cp 64
        jr nz,cs

        ld hl,text              ; words
words:  ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or e
        jr z,sprites
        ex de,hl
        call setw
        ex de,hl
        ld b,(hl)
        inc hl
wd:     ld a,(hl)
        out (VDATA),a
        inc hl
        djnz wd
        jr words

sprites:
        ld hl,SPATT             ; sprite 0's pattern: a ball
        call setw
        ld hl,ball
        ld bc,32
        call copy
        ld hl,SATTR
        call setw
        ld hl,attrs
        ld bc,attrend-attrs
        call copy

        ld hl,regs              ; registers 0..7, the picture on last
        ld c,80h
regs1:  ld a,(hl)
        out (VCTRL),a
        ld a,c
        out (VCTRL),a
        inc hl
        inc c
        ld a,c
        cp 88h
        jr nz,regs1

        xor a
        ld (MAXUS),a
        in a,(RENDLT)
        ld (LATE),a             ; the count at the start, for now
        in a,(VCTRL)            ; clear F

; Wait for the frame flag. Each status read clears 5S and C, and they go up part way
; down the picture, so a read during the wait may be the one that sees them: keep the
; flags from every read, and the sprite number from the read with F.
frame:  ld b,0
poll:   in a,(VCTRL)
        ld c,a
        and 0E0h
        or b
        ld b,a
        bit 7,c
        jr z,poll
        ld a,c
        and 1Fh
        or b
        ld (STAT),a
        ld hl,SATTR+4*7+1       ; sprite 7 moves a pixel right a frame
        call setw
        ld a,(xpos)
        inc a
        ld (xpos),a
        out (VDATA),a

        ld hl,NAME+18*32+8      ; this frame's longest line
        call setw
        in a,(RENDUS)
        ld b,a
        call dec3
        ld a,(MAXUS)
        cp b
        jr nc,nomax
        ld a,b
        ld (MAXUS),a
nomax:  ld hl,NAME+18*32+22     ; the longest so far
        call setw
        ld a,(MAXUS)
        call dec3
        ld hl,NAME+19*32+11     ; lines drawn late since the start
        call setw
        in a,(RENDLT)
        ld hl,LATE
        sub (hl)
        call dec3
        ld hl,NAME+20*32+7      ; the status byte
        call setw
        ld a,(STAT)
        call hex2

        ld a,7Fh                ; SPACE?
        in a,(0FEh)
        rra
        jr c,frame

        ld a,82h                ; picture off: the ZX81's comes back
        out (VCTRL),a
        ld a,81h
        out (VCTRL),a
        in a,(RENDLT)           ; leave the late count in LATE
        ld hl,LATE
        sub (hl)
        ld (hl),a
        ld a,(MAXUS)
        ld c,a
        ld b,0
        ret

; HL: VRAM address to write from
setw:   ld a,l
        out (VCTRL),a
        ld a,h
        or 40h
        out (VCTRL),a
        ret

; BC bytes from HL to VRAM
copy:   ld a,(hl)
        out (VDATA),a
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,copy
        ret

; A as three decimal digits (ZX81 codes)
dec3:   ld c,100
        call digit
        ld c,10
        call digit
        ld c,1
digit:  ld d,1Bh                ; "0" - 1
dg:     inc d
        sub c
        jr nc,dg
        add a,c
        ld e,a
        ld a,d
        out (VDATA),a
        ld a,e
        ret

; A as two hex digits (ZX81 codes: "0".."9" then "A".."F" follow on)
hex2:   ld e,a
        rrca
        rrca
        rrca
        rrca
        call nib
        ld a,e
nib:    and 0Fh
        add a,1Ch
        out (VDATA),a
        ret

xpos:   db 0

regs:   db 00h                  ; R0: Graphics I
        db 0C2h                 ; R1: 16K, picture on, no interrupt, 16 x 16 sprites
        db 06h                  ; R2: names at 1800h
        db 80h                  ; R3: colours at 2000h
        db 00h                  ; R4: patterns at 0000h
        db 36h                  ; R5: sprite attributes at 1B00h
        db 07h                  ; R6: sprite patterns at 3800h
        db 0F4h                 ; R7: backdrop dark blue

test:   db 0AAh,55h,0AAh,55h,0AAh,55h,0AAh,55h     ; 64: checkerboard
        db 0FFh,0FFh,00h,00h,0FFh,0FFh,00h,00h      ; 65: 2-line stripes
        db 0AAh,0AAh,0AAh,0AAh,0AAh,0AAh,0AAh,0AAh  ; 66: 1-pixel columns
        db 0FFh,81h,81h,81h,81h,81h,81h,0FFh        ; 67: box

ball:   db 07h,1Fh,3Fh,7Fh,7Fh,0FFh,0FFh,0FFh       ; left half, rows 0..15
        db 0FFh,0FFh,0FFh,7Fh,7Fh,3Fh,1Fh,07h
        db 0E0h,0F8h,0FCh,0FEh,0FEh,0FFh,0FFh,0FFh  ; right half
        db 0FFh,0FFh,0FFh,0FEh,0FEh,0FCh,0F8h,0E0h

font:                           ; the ZX81 ROM's characters 0..63, from 1E00h
        db 000h,000h,000h,000h,000h,000h,000h,000h
        db 0F0h,0F0h,0F0h,0F0h,000h,000h,000h,000h
        db 00Fh,00Fh,00Fh,00Fh,000h,000h,000h,000h
        db 0FFh,0FFh,0FFh,0FFh,000h,000h,000h,000h
        db 000h,000h,000h,000h,0F0h,0F0h,0F0h,0F0h
        db 0F0h,0F0h,0F0h,0F0h,0F0h,0F0h,0F0h,0F0h
        db 00Fh,00Fh,00Fh,00Fh,0F0h,0F0h,0F0h,0F0h
        db 0FFh,0FFh,0FFh,0FFh,0F0h,0F0h,0F0h,0F0h
        db 0AAh,055h,0AAh,055h,0AAh,055h,0AAh,055h
        db 000h,000h,000h,000h,0AAh,055h,0AAh,055h
        db 0AAh,055h,0AAh,055h,000h,000h,000h,000h
        db 000h,024h,024h,000h,000h,000h,000h,000h
        db 000h,01Ch,022h,078h,020h,020h,07Eh,000h
        db 000h,008h,03Eh,028h,03Eh,00Ah,03Eh,008h
        db 000h,000h,000h,010h,000h,000h,010h,000h
        db 000h,03Ch,042h,004h,008h,000h,008h,000h
        db 000h,004h,008h,008h,008h,008h,004h,000h
        db 000h,020h,010h,010h,010h,010h,020h,000h
        db 000h,000h,010h,008h,004h,008h,010h,000h
        db 000h,000h,004h,008h,010h,008h,004h,000h
        db 000h,000h,000h,03Eh,000h,03Eh,000h,000h
        db 000h,000h,008h,008h,03Eh,008h,008h,000h
        db 000h,000h,000h,000h,03Eh,000h,000h,000h
        db 000h,000h,014h,008h,03Eh,008h,014h,000h
        db 000h,000h,002h,004h,008h,010h,020h,000h
        db 000h,000h,010h,000h,000h,010h,010h,020h
        db 000h,000h,000h,000h,000h,008h,008h,010h
        db 000h,000h,000h,000h,000h,018h,018h,000h
        db 000h,03Ch,046h,04Ah,052h,062h,03Ch,000h
        db 000h,018h,028h,008h,008h,008h,03Eh,000h
        db 000h,03Ch,042h,002h,03Ch,040h,07Eh,000h
        db 000h,03Ch,042h,00Ch,002h,042h,03Ch,000h
        db 000h,008h,018h,028h,048h,07Eh,008h,000h
        db 000h,07Eh,040h,07Ch,002h,042h,03Ch,000h
        db 000h,03Ch,040h,07Ch,042h,042h,03Ch,000h
        db 000h,07Eh,002h,004h,008h,010h,010h,000h
        db 000h,03Ch,042h,03Ch,042h,042h,03Ch,000h
        db 000h,03Ch,042h,042h,03Eh,002h,03Ch,000h
        db 000h,03Ch,042h,042h,07Eh,042h,042h,000h
        db 000h,07Ch,042h,07Ch,042h,042h,07Ch,000h
        db 000h,03Ch,042h,040h,040h,042h,03Ch,000h
        db 000h,078h,044h,042h,042h,044h,078h,000h
        db 000h,07Eh,040h,07Ch,040h,040h,07Eh,000h
        db 000h,07Eh,040h,07Ch,040h,040h,040h,000h
        db 000h,03Ch,042h,040h,04Eh,042h,03Ch,000h
        db 000h,042h,042h,07Eh,042h,042h,042h,000h
        db 000h,03Eh,008h,008h,008h,008h,03Eh,000h
        db 000h,002h,002h,002h,042h,042h,03Ch,000h
        db 000h,044h,048h,070h,048h,044h,042h,000h
        db 000h,040h,040h,040h,040h,040h,07Eh,000h
        db 000h,042h,066h,05Ah,042h,042h,042h,000h
        db 000h,042h,062h,052h,04Ah,046h,042h,000h
        db 000h,03Ch,042h,042h,042h,042h,03Ch,000h
        db 000h,07Ch,042h,042h,07Ch,040h,040h,000h
        db 000h,03Ch,042h,042h,052h,04Ah,03Ch,000h
        db 000h,07Ch,042h,042h,07Ch,044h,042h,000h
        db 000h,03Ch,040h,03Ch,002h,042h,03Ch,000h
        db 000h,0FEh,010h,010h,010h,010h,010h,000h
        db 000h,042h,042h,042h,042h,042h,03Ch,000h
        db 000h,042h,042h,042h,042h,024h,018h,000h
        db 000h,042h,042h,042h,042h,05Ah,024h,000h
        db 000h,042h,024h,018h,018h,024h,042h,000h
        db 000h,082h,044h,028h,010h,010h,010h,000h
        db 000h,07Eh,004h,008h,010h,020h,07Eh,000h

attrs:  db 127,16,0,2           ; 0..4: five on rows 16, 17; the fifth (white) never shows
        db 127,64,0,11
        db 127,112,0,6
        db 127,160,0,5
        db 127,208,0,15
        db 175,40,0,13          ; 5, 6: overlapping
        db 175,48,0,15
        db 175,0,0,7            ; 7: moves
        db 0D0h                 ; end of the table
attrend:

text:   dw 1807h
        db 18,39h,32h,38h,25h,25h,1Dh,24h,26h,00h,39h,2Ah,38h,39h,00h,28h,26h,37h,29h   ; TMS9918A TEST CARD
        dw 1A40h
        db 7,31h,2Eh,33h,2Ah,00h,3Ah,38h            ; LINE US
        dw 1A4Eh
        db 7,31h,34h,33h,2Ch,2Ah,38h,39h            ; LONGEST
        dw 1A60h
        db 10,31h,26h,39h,2Ah,00h,31h,2Eh,33h,2Ah,38h   ; LATE LINES
        dw 1A80h
        db 6,38h,39h,26h,39h,3Ah,38h                ; STATUS
        dw 1A8Ch
        db 13,10h,2Ah,20h,00h,2Ah,3Dh,35h,2Ah,28h,39h,2Ah,29h,11h   ; (E4 EXPECTED)
        dw 1AA0h
        db 13,38h,35h,26h,28h,2Ah,00h,39h,34h,00h,38h,39h,34h,35h   ; SPACE TO STOP
        dw 0
