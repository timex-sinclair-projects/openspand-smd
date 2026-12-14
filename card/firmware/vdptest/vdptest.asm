; VDPTEST machine code: the card's TMS9918A ports, tested from the Z80. It sits in
; line 10's REM after eight bytes the BASIC reads back with PEEK.
; Assemble with: z80asm -o vdptest.bin vdptest.asm
;
; Two entry points, through the jumps at the start:
;
; vram (CODE):   writes all 16K of VRAM through port 3Fh, then reads it back. Twice:
;                each byte is (address high XOR address low), then the same with every
;                bit flipped, so every bit is written and read as 0 and 1 and two
;                addresses that differ in one line hold different bytes. Returns the
;                bad bytes in BC; for the first of a call, FIRST, WROTE and READ.
;                The read side checks the read-ahead too: a read address fetches the
;                first byte at once, and each IN returns it and fetches the next.
;
; frames (CODE + 3): reads status (port 7Fh) as fast as it can for 120 ZX81 frames,
;                counted by FRAMES, and returns how many reads had the frame flag F
;                in BC. The card sets F 60 times a second, as each of its HDMI frames
;                ends, so 120 ZX81 frames give 120 to 122 at 60 Hz (MARGIN 31) and 142
;                to 145 at 50 Hz (MARGIN 55). Each read
;                with F set is followed at once by another, which must have F clear:
;                any that don't are counted in NOTCLR. Bits other than F, ORed over
;                all reads, go to OTHER: 0 for now, as nothing draws sprites yet.
;
; rate (CODE + 6), in FAST mode: times 30 frame flags against the Z80's own clock and
;                returns the loop count N in BC. The loop takes 33 T-states, 41 when it
;                finds F, so 30 flags took 33N + 240 T-states, and at 3.25 MHz the flag
;                rate is 30 x 3250000 / (33N + 240) per second: 60.0 for 60 Hz HDMI.
;
; Runs in SLOW mode with the ULA's picture on, so it leaves IX, IY and the
; alternate registers alone: the ROM's display routine needs them.

FIRST:  equ 16514               ; two bytes: VRAM address of the first bad byte
WROTE:  equ 16516               ; the byte written there
READ:   equ 16517               ; the byte read back
NOTCLR: equ 16518               ; F still set on the read straight after (to 255)
OTHER:  equ 16519               ; status bits 0..6 ORed over every read
FRAMES: equ 16436               ; the ROM counts this down once a frame in SLOW mode
VDATA:  equ 3Fh
VCTRL:  equ 7Fh
        org 16522               ; 16514 + 8

        jp vram
        jp frames
        jp rate

vram:   ld bc,0                 ; bad bytes so far
        xor a
        call round              ; address pattern
        ld a,0FFh               ; and its inverse
round:  ld d,a                  ; D: 00h or FFh, XORed into every byte
        xor a
        out (VCTRL),a           ; address low 00h
        ld a,40h
        out (VCTRL),a           ; high 00h, bit 6 set: write from 0000h
        ld hl,0
fill:   ld a,h
        xor l
        xor d
        out (VDATA),a
        inc hl
        bit 6,h                 ; set when HL reaches 4000h
        jr z,fill
        xor a
        out (VCTRL),a
        out (VCTRL),a           ; read from 0000h
        ld hl,0
check:  in a,(VDATA)
        ld e,a                  ; the byte read
        ld a,h
        xor l
        xor d                   ; the byte written
        cp e
        jr z,next
        push af
        ld a,b
        or c
        jr nz,count             ; only the first bad byte is described
        ld (FIRST),hl
        pop af
        push af
        ld (WROTE),a
        ld a,e
        ld (READ),a
count:  pop af
        inc bc
next:   inc hl
        bit 6,h
        jr z,check
        ret                     ; from round 1 to the second LD; from round 2 to BASIC

frames: xor a
        ld (NOTCLR),a
        ld (OTHER),a
        ld bc,0                 ; reads with F set
        in a,(VCTRL)            ; start with F clear
        ld a,(FRAMES)
        sub 120
        ld d,a                  ; FRAMES' low byte when 120 frames have gone
poll:   in a,(VCTRL)
        ld e,a
        and 7Fh
        ld hl,OTHER
        or (hl)
        ld (hl),a
        bit 7,e
        jr z,nof
        inc bc
        in a,(VCTRL)            ; straight away: F must be clear now
        bit 7,a
        jr z,nof
        ld hl,NOTCLR
        inc (hl)
        jr nz,nof
        dec (hl)                ; stop at 255
nof:    ld a,(FRAMES)
        cp d
        jr nz,poll
        ret

rate:   ld hl,0                 ; loops
        ld b,30                 ; flags to time
        in a,(VCTRL)            ; clear F
sync:   in a,(VCTRL)            ; start just after a flag
        rla
        jr nc,sync
poll2:  in a,(VCTRL)            ; 11
        inc hl                  ; 6
        rla                     ; 4
        jr nc,poll2             ; 12; 7 with F
        djnz poll2              ; 13 (8 on the last)
        ld b,h
        ld c,l
        ret
