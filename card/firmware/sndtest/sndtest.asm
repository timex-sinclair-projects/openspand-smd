; SNDTEST machine code. It sits in line 10's REM, after one byte (MODE) that the
; BASIC menu POKEs before RAND USR 16515. Assemble with: z80asm -o sndtest.bin sndtest.asm
;
; ZON X-81 ports, as OpenSpand decodes them (low address byte only):
;   chip 0: register select 0CFh, data 0Fh
;   chip 1: register select 0DFh, data 1Fh (in the Lambda modes, these go to chip 0)
; Lambda beeper: every read of port 0F5h flips the speaker.
; The PSGs run at 3.25 MHz / 2, so tone period = 1625000 / (16 * f).
;
; Leaves IX, IY and the alternate registers alone: the ROM's display routine needs them.

MODE:   equ 16514
        org 16515

start:  ld a,(MODE)
        cp 1
        jr z,chip0
        cp 2
        jr z,chip1
        cp 3
        jr z,both
        cp 4
        jr z,beep
quiet:  ld c,0CFh           ; 0 or anything else: both chips silent
        call silence
        ld c,0DFh
        jr silence

chip0:  ld c,0DFh
        call silence
        ld c,0CFh
        ld hl,231           ; 440 Hz
        jr tone

chip1:  ld c,0CFh
        call silence
        ld c,0DFh
        ld hl,154           ; 660 Hz
        jr tone

both:   ld c,0CFh
        ld hl,231
        call tone
        ld c,0DFh
        ld hl,154
        jr tone

; Read the beeper port 3520 times, 1846 T-states apart: 880 Hz for 2 seconds at
; 3.25 MHz. Run it in FAST mode, or the display steals most of the time.
beep:   call quiet
        ld hl,3520
bloop:  in a,(0F5h)         ; 11
        ld b,139            ; 7
bwait:  djnz bwait          ; 13 * 138 + 8
        dec hl              ; 6
        ld a,h              ; 4
        or l                ; 4
        jr nz,bloop         ; 12
        ret

; Tone on channel A of the chip at select port C, period HL, full volume.
tone:   ld d,0
        ld e,l
        call wr
        ld d,1
        ld e,h
        call wr
        ld d,7
        ld e,3Eh            ; mixer: tone A only
        call wr
        ld d,8
        ld e,15
        jr wr

; All channels off on the chip at select port C.
silence:
        ld d,7
        ld e,3Fh            ; mixer: everything off
        call wr
        ld d,8
        ld e,0
        call wr
        ld d,9
        call wr
        ld d,10
        ; fall through

; Register D = E on the chip at select port C (data port is C - 0C0h). Keeps C.
wr:     out (c),d
        ld a,c
        sub 0C0h
        ld c,a
        out (c),e
        add a,0C0h
        ld c,a
        ret
