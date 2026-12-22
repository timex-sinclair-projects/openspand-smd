; BANKTEST machine code: OpenSpand's bank switching of 2000h..3FFFh.
; It sits in line 10's REM. Assemble with: z80asm -o banktest.bin banktest.asm
;
; Needs the 8K of RAM at 2000h turned on (menu 8, or POKE 16,8). POKE 17,n then
; POKE 16,140 puts block n of the card's 256K at 2000h; block 1 is the usual one.
; Blocks 2..7 are the RAM at 4000h..FFFFh, so only 8..31 are tested:
;   1. sum block 1, so it can be checked afterwards;
;   2. fill each of blocks 8..31 with (n XOR address high XOR address low);
;   3. ask for block 32, which should be ignored, leaving block 31 in place;
;   4. read every block back;
;   5. put block 1 back and sum it again.
; Results, for BASIC to PEEK: BAD banks that read back wrong, FIRST bad bank and
; the address of its first bad byte, KEPT31 (0 if block 32 was ignored) and
; SAME1 (0 if block 1 came back unchanged). USR returns BAD.

        org 16514

BAD:    db 0
FIRST:  db 0
FADDR:  dw 0
KEPT31: db 0
SAME1:  db 0
SUM1:   dw 0

start:  xor a
        ld (BAD),a
        ld (FIRST),a
        ld (KEPT31),a
        ld (SAME1),a
        ld a,1
        call select
        call sum
        ld (SUM1),hl

        ld a,8
fill:   call select
        ld e,a
        ld hl,2000h
fl:     ld a,h
        xor l
        xor e
        ld (hl),a
        inc hl
        bit 6,h                 ; set at 4000h
        jr z,fl
        ld a,e
        inc a
        cp 32
        jr nz,fill

        ld a,32                 ; should do nothing
        call select
        ld e,31
        call check
        ld (KEPT31),a

        ld a,8
ver:    call select
        ld e,a
        call check
        or a
        jr z,good
        ld a,(BAD)
        or a
        jr nz,notfst
        ld a,e
        ld (FIRST),a
        ld (FADDR),hl
notfst: ld a,(BAD)
        inc a
        ld (BAD),a
good:   ld a,e
        inc a
        cp 32
        jr nz,ver

        ld a,1
        call select
        call sum
        ld de,(SUM1)
        or a
        sbc hl,de
        ld a,h
        or l
        ld (SAME1),a
        ld a,(BAD)
        ld c,a
        ld b,0
        ret

; Block A to 2000h. Keeps A.
select: ld (17),a
        push af
        ld a,140
        ld (16),a
        pop af
        ret

; Is 2000h..3FFFh filled for block E? A = 0 if so, else 1 with HL at the
; first bad byte.
check:  ld hl,2000h
ck:     ld a,h
        xor l
        xor e
        cp (hl)
        jr nz,bad1
        inc hl
        bit 6,h
        jr z,ck
        xor a
        ret
bad1:   ld a,1
        ret

; 16-bit sum of 2000h..3FFFh in HL.
sum:    ld hl,0
        ld de,2000h
        ld b,0
sm:     ld a,(de)
        ld c,a
        add hl,bc
        inc de
        bit 6,d
        jr z,sm
        ret
