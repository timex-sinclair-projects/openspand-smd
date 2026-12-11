; MEMTEST machine code. It sits in line 10's REM, after four bytes the BASIC reads
; back with PEEK. Assemble with: z80asm -o memtest.bin memtest.asm
;
; Tests 8000h..BFFFh, the 16K a TS1500 puts there itself, or 16K of the card's RAM.
; Two rounds: fill every byte with (address high byte XOR address low byte), read all
; of it back, then the same with every bit flipped. Two addresses that differ in one
; address line hold different bytes, so a stuck or shorted address line shows up as
; well as a bad data bit. Every bit of every byte is written and read as 0 and as 1.
;
; Returns the number of bytes that read back wrong in BC, which is what USR gives
; to BASIC. For the first bad byte of a call it leaves the address, the byte written
; and the byte read at FIRST, WROTE and READ.
;
; Destroys 8000h..BFFFh: RAMTOP must be 32768 or lower, so the stack is not in there.
; Leaves IX, IY and the alternate registers alone: the ROM's display routine needs
; them, so this runs in SLOW mode with the picture on.

FIRST:  equ 16514               ; two bytes: address of the first bad byte
WROTE:  equ 16516               ; the byte written there
READ:   equ 16517               ; the byte read back
        org 16518

start:  ld bc,0                 ; bad bytes so far
        xor a
        call round              ; address pattern
        ld a,0FFh               ; and its inverse
round:  ld d,a                  ; D: 00h or FFh, XORed into every byte
        ld hl,8000h
fill:   ld a,h
        xor l
        xor d
        ld (hl),a
        inc hl
        bit 6,h                 ; set when HL reaches C000h
        jr z,fill
        ld hl,8000h
check:  ld a,h
        xor l
        xor d
        cp (hl)
        jr z,next
        ld e,a                  ; the byte written
        ld a,b
        or c
        jr nz,count             ; only the first bad byte is described
        ld (FIRST),hl
        ld a,e
        ld (WROTE),a
        ld a,(hl)
        ld (READ),a
count:  inc bc
next:   inc hl
        bit 6,h
        jr z,check
        ret                     ; from round 1 to the second LD; from round 2 to BASIC
