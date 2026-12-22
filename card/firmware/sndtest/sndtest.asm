; SNDTEST machine code. It sits in line 10's REM, after one byte (MODE) that the
; BASIC menu POKEs before RAND USR 16515. Assemble with: z80asm -o sndtest.bin sndtest.asm
;
; ZON X-81 ports, as OpenSpand decodes them (low address byte only):
;   chip 0: register select 0CFh, data 0Fh
;   chip 1: register select 0DFh, data 1Fh (in the Lambda modes, these go to chip 0)
; Lambda beeper: every read of port 0F5h flips the speaker.
; Register 15 of chip 0 (port B on a real AY) is OpenSpand's 8-bit sample output:
; upstream sends it to the LEDs' PWM, not into the sound. On the card only the
; green LED has PWM, and only in the LED audio modes (POKE 16,161 or 162).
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
        cp 6
        jr z,samp
        cp 7
        jr z,env
quiet:  ld c,0CFh           ; 0 or anything else: both chips silent
        call silence
        ld c,0DFh
        jp silence

chip0:  ld c,0DFh
        call silence
        ld c,0CFh
        ld hl,231           ; 440 Hz
        jp tone

chip1:  ld c,0CFh
        call silence
        ld c,0DFh
        ld hl,154           ; 660 Hz
        jp tone

both:   ld c,0CFh
        ld hl,231
        call tone
        ld c,0DFh
        ld hl,154
        jp tone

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

; Samples to register 15 of chip 0, about 8 kHz for 3 seconds: a triangle wave
; that rises and falls once a second, so a green LED in an audio mode breathes.
; Run it in FAST mode. 406 T-states a sample.
samp:   call quiet
        ld bc,0FCFh             ; select register 15 on chip 0
        out (c),b
        ld hl,0                 ; phase, 8.8: H is the position in the wave
        ld de,24000
sloop:  push de                 ; 11
        ld de,8                 ; 10: 8192 samples a cycle
        add hl,de               ; 11
        pop de                  ; 10
        ld a,h                  ; 4
        add a,a                 ; 4: carry in the falling half
        jr nc,rise              ; 12/7
        cpl                     ; 4
rise:   out (0Fh),a             ; 11
        ld b,23                 ; 7
swait:  djnz swait              ; 13 * 22 + 8
        dec de                  ; 6
        ld a,d                  ; 4
        or e                    ; 4
        jr nz,sloop             ; 12
        ret

; Chip 0's envelope alone on channel A: a repeating sawtooth with period 14,
; 1625000 / (256 * 14) = about 453 Hz, with the tone and noise off.
env:    ld c,0DFh
        call silence
        ld c,0CFh
        ld d,0                  ; tone A period 0FFFh: emu2149 mutes a channel whose
        ld e,0FFh               ; period is near 0 when its noise is off, even with
        call wr                 ; its tone off (a real AY doesn't)
        ld d,1
        ld e,0Fh
        call wr
        ld d,7
        ld e,3Fh                ; mixer: tone and noise off, so A is the envelope
        call wr
        ld d,11
        ld e,14                 ; envelope period, low
        call wr
        ld d,12
        ld e,0
        call wr
        ld d,13
        ld e,8                  ; shape: falling sawtooth, repeating
        call wr
        ld d,8
        ld e,10h                ; channel A: volume from the envelope
        jp wr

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
