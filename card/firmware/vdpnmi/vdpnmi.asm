; VDPNMI: tests the OpenSpand Card's TMS9918A frame interrupt (phase 3).
; Assembles with z80asm; make_vdpnmi.py puts it in a REM and writes VDPNMI.P.
;
; The card has no wire to /NMI. At a frame end, with IE set, it makes the Z80 run
; CALL 0066h by answering an opcode fetch with bytes of its own, so the handler is the
; ROM's NMI routine. In FAST mode that routine only does EX AF,AF'; INC A; ...; EX AF,
; AF'; RET while A' is not 0, so with A' started at 80h, A' counts the NMIs.
;
; Run it in FAST mode (the ULA's own NMIs would count too). Four tests, results below:
;
; busy:   120 frames of a loop that reads status as fast as it can, through DD-, CB-
;         and ED-prefixed instructions, so that the card must find a fetch that starts
;         an instruction. NMIs must equal the frames seen (F) give or take one, and the
;         loop's counter in memory must equal the one in HL: an NMI in the middle of
;         an instruction would break one or the other.
; halt:   60 times HALT, then read status. A halted Z80 can't be made to call anything,
;         so the card turns the HALT into JR $ and calls from there: 60 NMIs, and it
;         gets back. If this part is broken the computer hangs here.
; edge:   IE off, wait two frames without reading status (F stays set), then IE on:
;         INT goes low then, so exactly one NMI; then two more frames with F never read:
;         no more.
; off:    IE off, F cleared each frame for three frames: no NMIs.

BUSYF:  equ 16514               ; two bytes: frames seen in the busy loop
BUSYN:  equ 16516               ; NMIs in the busy loop
BUSYOK: equ 16517               ; 1 if memory and register counts agree
HALTN:  equ 16518               ; NMIs over 60 HALTs
EDGEN:  equ 16519               ; NMIs when IE went on with F set (1), and after (0)
OFFN:   equ 16520               ; NMIs with IE off
VCTRL:  equ 7Fh
SCRAP:  equ 16521               ; two bytes for the ED instruction to write
MCOUNT: equ 16524               ; the busy loop's count in memory

        org 16526               ; 16514 + 12

        ex af,af'               ; keep the ROM's A'
        push af
        ex af,af'
        ld a,75h                ; HALT is 76h, which would end the REM line: put it
        inc a                   ; in its place now
        ld (halts),a
        ld a,0A0h               ; R1: 16K, picture off, IE on
        call r1

; ---------------------------------------------------------------- busy
        call count0
        ld ix,MCOUNT
        ld (ix+0),0
        ld hl,0
        ld de,0
        in a,(VCTRL)            ; clear F
busy:   inc (ix+0)              ; DD: a count in memory
        inc hl                  ; and in HL
        ld (SCRAP),de           ; ED
        in a,(VCTRL)
        bit 7,a                 ; CB
        jr z,busy
        inc de
        ld a,e
        cp 120
        jr nz,busy
        ld (BUSYF),de
        call count
        ld (BUSYN),a
        ld a,(ix+0)
        cp l
        ld a,1
        jr z,same
        xor a
same:   ld (BUSYOK),a

; ---------------------------------------------------------------- halt
        call count0
        in a,(VCTRL)
        ld b,60
halts:  nop                     ; HALT, once the start has put it here
        in a,(VCTRL)            ; F clear again, so the next frame end is an edge
        djnz halts
        call count
        ld (HALTN),a

; ---------------------------------------------------------------- edge
        ld a,80h                ; IE off
        call r1
        in a,(VCTRL)
        call wait2              ; F now set, not read
        call count0
        ld a,0A0h               ; IE on: INT goes low
        call r1
        call wait2              ; F still set: no new edges
        call count
        ld (EDGEN),a

; ---------------------------------------------------------------- off
        ld a,80h
        call r1
        call count0
        ld b,3
off:    in a,(VCTRL)
        call wait1
        djnz off
        in a,(VCTRL)
        call count
        ld (OFFN),a

        xor a                   ; the NOP back, so the REM line lists properly
        ld (halts),a
        ex af,af'               ; the ROM's A' back
        pop af
        ex af,af'
        ret

; A to register 1
r1:     out (VCTRL),a
        ld a,81h
        out (VCTRL),a
        ret

; start counting NMIs: A' = 80h
count0: ld a,80h
        ex af,af'
        ret

; A = NMIs since count0 (A' - 80h)
count:  ex af,af'
        ld c,a
        ex af,af'
        ld a,c
        sub 80h
        ret

; wait about one or two frames (17 ms each at 3.25 MHz) without touching the VDP
wait2:  call wait1
wait1:  push bc
        ld bc,2200              ; 26 T-states a loop
w:      dec bc
        ld a,b
        or c
        jr nz,w
        pop bc
        ret
