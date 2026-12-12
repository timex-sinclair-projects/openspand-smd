; TS1500 probe. The card serves this at 0000h for a moment at power-on, in place of
; the ROM, to find out whether the computer has RAM of its own at 8000h..BFFFh. A
; TS1500 does, once RAMCS is held high, and the card holds it high. The card keeps
; off the data bus for reads of 8000h..BFFFh while this runs, so only RAM in the
; computer can give back what was written.
;
; One byte is tried in each 8K block, with 55h and with AAh. With nothing there the
; Z80 reads whatever the bus last held, which cannot be both. The byte found there
; is put back afterwards. (If the Z80 is reset part way through and starts again, the
; byte under test can be left as 55h or AAh. At power-on that RAM holds nothing yet.)
;
; The result goes to 4000h, which is the card's RAM: bit 0 for 8000h..9FFFh, bit 1
; for A000h..BFFFh. A5h at 4001h says the probe ran to its end. The card reads both
; from its own memory, then resets the Z80 and puts the ROM back.
;
; No stack is used: there is none yet. Assemble with: z80asm -o probe.bin probe.asm
; make_probe.py does that and writes the C header the port includes.

RESULT: equ 4000h
DONE:   equ 4001h

        org 0
start:  out (0FDh),a            ; NMI generator off, as the ROM does first
        ld c,0                  ; the result

        ld hl,8000h
        ld b,(hl)               ; what is there now
        ld (hl),55h
        ld a,(hl)
        cp 55h
        jr nz,no4
        ld (hl),0AAh
        ld a,(hl)
        cp 0AAh
        jr nz,no4
        set 0,c
no4:    ld (hl),b

        ld hl,0A000h
        ld b,(hl)
        ld (hl),55h
        ld a,(hl)
        cp 55h
        jr nz,no5
        ld (hl),0AAh
        ld a,(hl)
        cp 0AAh
        jr nz,no5
        set 1,c
no5:    ld (hl),b

        ld a,c
        ld (RESULT),a
        ld a,0A5h
        ld (DONE),a
stop:   jr stop

        ds 66h-$                ; an NMI that beat the OUT lands here
        jp start
        ds 80h-$                ; 128 bytes: the card repeats them through the block
