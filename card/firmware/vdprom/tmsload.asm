; LOAD "NAME" from the card's microSD for the TMS9918A board's ROM (Ea), through the
; OpenSpand/ZXpand file API on port 07h, as the ZXpand ROM does it. Assembled into the
; printer EPROM's empty space (Eb, 2000h..3FFFh); make_tmsrom.py puts a JP here at
; 0343h, just after LOAD has called NAME. So on entry the ROM is in FAST mode, DE points
; at the name, C is its length less one (FFh if empty), and the return address on the
; stack is LOAD's caller's. A load ends in 0207h (SLOW/FAST) as a tape LOAD does.

        org 3800h

load:   inc c
        jr z,noname
        ex de,hl
        ld d,c                  ; D: characters left
        ld bc,0007h             ; PRT0: start writing the name buffer
        ld a,0FFh
        out (c),a
        ld b,40h                ; PRT2: the next byte of the name (ZX81 codes; the card
name:   ld a,(hl)               ; ignores bit 7, which NAME set on the last)
        out (c),a
        inc hl
        dec d
        jr nz,name
        xor a
        out (c),a               ; and a 0 to end it
        ld b,80h                ; PRT4 0: open the file to read, .P by default
        call cmd
        ld b,6                  ; the file's details: its size is bytes 6 and 7
skip:   in a,(c)
        djnz skip
        in e,(c)
        in d,(c)
        ld hl,4009h             ; a .P file starts at VERSN
        add hl,de               ; where it would end
        jr c,big
        push de
        ex de,hl
        ld hl,(4004h)           ; RAMTOP: in 16K, JB-DEMO's 22K would run on past 7FFFh
        and a                   ; into nothing, then start half loaded
        sbc hl,de
        pop de
        jr c,big
        ld hl,4009h
blocks: ld a,d
        or a
        jr z,rest
        xor a                   ; PRT5 0: read 256 bytes
        ld b,0A0h
        call cmd
        ld b,0
        inir
        dec d
        jr blocks
rest:   ld a,e
        or a
        jr z,close
        ld b,0A0h               ; PRT5 n: read the last n bytes
        call cmd
        ld b,e
        inir
close:  ld a,80h                ; PRT4 80h: close
        ld b,a
        call cmd
        jp 0207h

; A long command: A to port BC, wait while the card is busy, then read its status.
; 40h is OK; anything else becomes a report, as the ZXpand ROM makes it.
cmd:    out (c),a
wait:   in a,(17h)
        rla
        jr c,wait
        in a,(c)
        cp 40h
        ret z
        add a,3Fh
        ld hl,(4016h)
        ld (4018h),hl
        ld l,a
        jp 0058h

big:    ld a,80h                ; too big: close it, then report 4 (out of memory)
        ld b,a
        call cmd
        rst 08h
        defb 03h

noname: rst 08h                 ; report F: no name
        defb 0Eh
