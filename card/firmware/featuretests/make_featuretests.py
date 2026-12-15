#!/usr/bin/env python3
"""Build the card's feature test programs (ZX81 .P files) for card/TEST-PLAN.md.

    python3 make_featuretests.py          # writes the .P files next to this script
    python3 make_featuretests.py --list   # and prints each program's listing

Machine code is assembled with z80asm (brew install z80asm) and sits in line
10's REM at 16514. The BASIC is in this file as text; zx81basic.py tokenizes it.
"""
import os
import re
import subprocess
import sys
import tempfile

from zx81basic import Program, REM_AT, listing

HERE = os.path.dirname(os.path.abspath(__file__))


def assemble(name):
    """The machine code from name.asm, and its labels."""
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, name + '.bin')
        lab = os.path.join(d, name + '.lab')
        try:
            with open(lab, 'w') as f:
                subprocess.run(['z80asm', '-L', '-o', out, os.path.join(HERE, name + '.asm')],
                               check=True, stderr=f)
        except FileNotFoundError:
            sys.exit('z80asm not found (brew install z80asm, or apt install z80asm)')
        code = open(out, 'rb').read()
        labels = {}
        for m in re.finditer(r'^(\w+):\s+equ \$([0-9a-fA-F]+)', open(lab).read(), re.M):
            labels[m.group(1).upper()] = int(m.group(2), 16)
    return code, labels


def basic(prog, text, **values):
    """Add lines of BASIC, with {NAME} replaced by values[NAME] (addresses)."""
    for ln in text.strip('\n').split('\n'):
        ln = ln.strip()
        if ln:
            prog.add(re.sub(r'\{([A-Z][A-Z0-9_]*)\}',
                            lambda m: str(values.get(m.group(1), m.group(0))), ln))


# --- MAPTEST: what answers in each 1K (plan 4.1-4.3, 4.6, 4.8) --------------------

def maptest():
    code, lab = assemble('maptest')
    assert lab['START'] == REM_AT
    p = Program()
    p.rem(10, code)
    basic(p, '''
        20 CLS
        30 PRINT "MAPTEST: WHAT ANSWERS IN EACH 1K"
        40 PRINT
        50 PRINT "R RAM     M MIRROR OF -8000H"
        60 PRINT "O ROM     - NOTHING (FFH)"
        70 PRINT "? FAULT"
        80 PRINT
        90 PRINT "FIRST POKE 16 WITH:"
        100 PRINT "16 24 32 48  RAM SIZE"
        110 PRINT "7 8          8K AT 2000H OFF, ON"
        120 PRINT "0            LEAVE IT AS IT IS"
        130 INPUT N
        140 IF N>0 THEN POKE 16,N
        150 FAST
        160 RAND USR {START}
        170 SLOW
        180 CLS
        190 PRINT "MAPTEST AFTER POKE 16,";N
        200 PRINT
        210 PRINT "     +0K      +8K"
        220 LET L$="000040008000C000"
        230 FOR R=0 TO 3
        240 PRINT L$(4*R+1 TO 4*R+4);" ";
        250 FOR C=0 TO 15
        260 PRINT CHR$ PEEK ({MAP}+16*R+C);
        270 IF C=7 THEN PRINT " ";
        280 NEXT C
        290 PRINT
        300 NEXT R
        310 PRINT
        320 PRINT "RAMTOP ";PEEK 16388+256*PEEK 16389
        330 PRINT
        340 PRINT "NEWLINE TO TEST AGAIN"
        350 INPUT A$
        360 GOTO 20
    ''', **lab)
    return p, 20


# --- BANKTEST: blocks 8..31 at 2000h (plan 4.4) -----------------------------------

def banktest():
    code, lab = assemble('banktest')
    p = Program()
    p.rem(10, code)
    basic(p, '''
        20 CLS
        30 PRINT "BANKTEST: 2000H-3FFFH BANKS"
        40 PRINT
        50 PRINT "8K AT 2000H ON (POKE 16,8), THEN"
        60 PRINT "BANKS 8 TO 31 FILLED AND CHECKED"
        70 POKE 16,8
        80 FAST
        90 LET B=USR {START}
        100 SLOW
        110 PRINT
        120 PRINT "BANKS WRONG (OF 24):  ";B
        130 IF B>0 THEN PRINT "FIRST BAD: BANK ";PEEK {FIRST};" AT ";PEEK {FADDR}+256*PEEK {FADDR_1}
        140 PRINT "BANK 32 IGNORED:      ";("YES" AND PEEK {KEPT31}=0)+("NO" AND PEEK {KEPT31}<>0)
        150 PRINT "BANK 1 BACK, SAME:    ";("YES" AND PEEK {SAME1}=0)+("NO" AND PEEK {SAME1}<>0)
        160 LET P=(B=0 AND PEEK {KEPT31}=0 AND PEEK {SAME1}=0)
        170 PRINT
        180 PRINT ("PASS" AND P)+("FAIL" AND NOT P)
    ''', FADDR_1=lab['FADDR'] + 1, **lab)
    return p, 20


# --- CHRTEST: CHR$64 and CHR$128 (plan 7.2, 7.3) ----------------------------------

def chrtest():
    code, lab = assemble('chrtest')
    p = Program()
    p.rem(10, code)
    basic(p, '''
        20 CLS
        30 PRINT "CHRTEST: CHR$64 AND CHR$128"
        40 PRINT
        50 PRINT "GFX MODE: 1 CHR$64/128"
        60 PRINT "          2 CHR$/WRX SPLIT"
        70 INPUT G
        80 IF G<1 OR G>2 THEN GOTO 70
        90 POKE 16,8
        100 POKE 16,100+G
        110 CLS
        120 PRINT "CHRTEST, GFX MODE ";G
        130 PRINT
        140 PRINT "NORMAL TEXT ABC 123"
        150 PRINT "%I%N%V%E%R%S%E% %T%E%X%T% %A%B%C% %1%2%3"
        160 PRINT
        170 PRINT "1 ROM CHARACTERS"
        180 PRINT "2 CHR$64: ALL TEXT MIRRORED"
        190 PRINT "3 CHR$128: NORMAL TEXT MIRRORED,"
        200 PRINT "  INVERSE TEXT UPSIDE DOWN"
        210 INPUT K
        220 IF K<1 OR K>3 THEN GOTO 210
        230 POKE {MODE},K-1
        240 RAND USR {START}
        250 PRINT AT 12,0;"SHOWING ";K;"  "
        260 IF K>1 THEN PRINT AT 13,0;"TABLES AT 2000H ";("RIGHT" AND PEEK {RAMOK}=0)+("WRONG" AND PEEK {RAMOK}<>0)
        270 IF K=1 THEN PRINT AT 13,0;"                       "
        280 GOTO 210
    ''', **lab)
    return p, 20


# --- VIDTEST: video modes, SLOW and FAST (plan 3.3, 3.4, 3.6) ---------------------

def vidtest():
    p = Program()
    basic(p, '''
        10 CLS
        20 PRINT "% % % % % % % % % % % % % % % % % % % % % % % % % % % % % % % % "
        30 PRINT "VIDTEST: THE PICTURE"
        40 PRINT "ABCDEFGHIJKLMNOPQRSTUVWXYZ012345"
        50 PRINT "%A%B%C%D%E%F%G%H%I%J%K%L%M%N%O%P%Q%R%S%T%U%V%W%X%Y%Z%0%1%2%3%4%5"
        60 PRINT "{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}{08}"
        70 PRINT "{01}{02}{03}{04}{05}{06}{07}{80}{81}{82}{83}{84}{85}{86}{87}{88}{89}{8A}{09}{0A}"
        80 FOR V=90 TO 93
        90 POKE 16,V
        100 PRINT AT 8,0;"POKE 16,";V;":                 "
        110 IF V=90 THEN PRINT AT 9,0;"NORMAL,  BORDER WHITE "
        120 IF V=91 THEN PRINT AT 9,0;"INVERSE, BORDER BLACK "
        130 IF V=92 THEN PRINT AT 9,0;"INVERSE, BORDER WHITE "
        140 IF V=93 THEN PRINT AT 9,0;"NORMAL,  BORDER BLACK "
        150 PRINT AT 11,0;"NEWLINE FOR THE NEXT"
        160 INPUT A$
        170 NEXT V
        180 POKE 16,90
        190 PRINT AT 8,0;"BACK TO POKE 16,90 (MENU V SETS"
        200 PRINT "YOURS AGAIN AT RESET)          "
        210 PRINT AT 13,0;"SLOW: A BLOCK RUNS ACROSS"
        220 FOR R=1 TO 3
        230 FOR X=0 TO 29
        240 PRINT AT 14,X;" % "
        250 NEXT X
        260 PRINT AT 14,29;"   "
        270 NEXT R
        280 PRINT AT 16,0;"FAST FOR ABOUT 5 SECONDS: HDMI"
        290 PRINT "GOES BLACK, THEN THIS COMES BACK"
        300 PAUSE 120
        310 FAST
        320 FOR I=1 TO 800
        330 NEXT I
        340 SLOW
        350 PRINT AT 19,0;"BACK IN SLOW MODE"
        360 PRINT AT 21,0;"NEWLINE TO RUN AGAIN"
        370 INPUT A$
        380 GOTO 10
    ''')
    return p, 10


# --- JOYTEST: the DE-9 port (plan 9.1-9.3, 9.5) -----------------------------------

def iface_program():
    code, lab = assemble('iface')
    lab['CMD'] = REM_AT
    p = Program()
    p.rem(10, bytes([0]) + code)
    return p, lab


def joytest():
    p, lab = iface_program()
    basic(p, '''
        20 CLS
        30 PRINT "JOYTEST: THE DE-9 JOYSTICK"
        40 PRINT
        50 PRINT "MOVE THE STICK, PRESS FIRE."
        60 PRINT "THE RED LED BLINKS: RAW MUST NOT."
        70 PRINT "BREAK TO STOP."
        80 LET L$="UPDNLTRTFI"
        90 LET Z=0
        100 POKE {CMD},184+Z
        110 RAND USR {START}
        120 LET Z=1-Z
        130 POKE {CMD},160
        140 LET J=USR {START}
        150 PRINT AT 7,0;"RAW ";J;"   "
        160 PRINT AT 9,0;
        170 FOR B=7 TO 3 STEP -1
        180 LET P=INT (J/2**B)-2*INT (J/2**(B+1))
        190 IF P=0 THEN PRINT L$(15-2*B TO 16-2*B);" ";
        200 IF P=1 THEN PRINT "-- ";
        210 NEXT B
        220 PRINT AT 11,0;"INKEY$  ";INKEY$;"   "
        230 POKE {CMD},161
        240 PRINT AT 12,0;"KEY CODE ";USR {START};"   "
        250 GOTO 100
    ''', **lab)
    return p, 20


# --- LEDTEST: LEDs, interface id, extended and compatible (plan 11.1, 11.3, 5.7) ---

def ledtest():
    p, lab = iface_program()
    basic(p, '''
        20 CLS
        30 PRINT "LEDTEST: LEDS AND INTERFACE ID"
        40 PRINT
        50 POKE 16,160
        60 PRINT "LED MODE BLINKY (POKE 16,160)"
        70 PRINT
        80 FOR S=1 TO 4
        90 IF S=1 THEN PRINT AT 4,0;"GREEN ON,  RED OFF"
        100 IF S=2 THEN PRINT AT 4,0;"GREEN OFF, RED ON "
        110 IF S=3 THEN PRINT AT 4,0;"BOTH ON           "
        120 IF S=4 THEN PRINT AT 4,0;"BOTH OFF          "
        130 POKE {CMD},182+(S=2 OR S=4)
        140 RAND USR {START}
        150 POKE {CMD},184+(S=1 OR S=4)
        160 RAND USR {START}
        170 PAUSE 120
        180 NEXT S
        190 POKE {CMD},182
        200 RAND USR {START}
        210 FOR S=0 TO 2
        220 POKE 16,170+S
        230 PRINT AT 6,0;"GREEN AT POWER ";S;" (POKE 16,";170+S;")"
        240 PAUSE 120
        250 NEXT S
        260 PRINT AT 6,0;"POWER LEFT AT 2 (HIGH)          "
        270 PRINT
        280 POKE {CMD},29
        290 LET I=USR {START}
        300 PRINT AT 8,0;"INTERFACE ID NOW:   ";I
        310 POKE 16,250
        320 POKE {CMD},29
        330 LET C=USR {START}
        340 POKE 16,251
        350 POKE {CMD},29
        360 LET E=USR {START}
        370 IF I=3 THEN POKE 16,250
        380 PRINT "AFTER POKE 16,250:  ";C;" (3)"
        390 PRINT "AFTER POKE 16,251:  ";E;" (15)"
        400 PRINT "MODE PUT BACK AS IT WAS"
        410 POKE {CMD},172
        420 PRINT "CONFIG BYTE:        ";USR {START}
        430 PRINT
        440 PRINT ("PASS" AND C=3 AND E=15)+("FAIL" AND NOT (C=3 AND E=15))
    ''', **lab)
    return p, 20


# --- CLKTEST: the clock and the EEPROM over I2C (plan 10.1-10.4) -------------------

EEPROM_AT = 4000         # 0FA0h: well above the settings, the start of a 32-byte page


def clktest():
    p = Program()
    p.rem(10, bytes(64))                    # the I2C buffer
    b = REM_AT
    basic(p, '''
        20 CLS
        30 PRINT "CLKTEST: CLOCK AND EEPROM"
        40 POKE 16,251
        50 PRINT "(EXTENDED MODE: POKE 16,251)"
        60 PRINT
        70 PRINT "TIME AND DATE, FOR 10 SECONDS:"
        80 FOR I=1 TO 10
        90 PRINT AT 4,0;
        100 ZXPAND "GET TIM"
        105 GOSUB 900
        110 PRINT AT 5,0;
        120 ZXPAND "GET DAT"
        125 GOSUB 900
        130 PAUSE 60
        140 NEXT I
        150 PRINT AT 7,0;"DS3231 REGISTERS 0EH-12H (READ)"
        160 POKE {B},104
        170 POKE {B1},1
        180 POKE {B2},5
        190 POKE {B3},14
        200 ZXPAND "GET I2C *{B}"
        210 PRINT "CONTROL ";PEEK {B4};"  STATUS ";PEEK {B5}
        220 LET T=PEEK {B7}+INT (PEEK {B8}/64)/4
        230 IF T>=128 THEN LET T=T-256
        240 PRINT "TEMPERATURE ";T;" C"
        250 IF PEEK {B5}>=128 THEN PRINT "OSCILLATOR HAS STOPPED (OSF SET)"
        260 PRINT
        270 PRINT "EEPROM AT {EE}: WRITE, READ, RESTORE"
        280 POKE {B},80
        290 POKE {B1},2
        300 POKE {B2},8
        310 POKE {B3},{EEHI}
        320 POKE {B4},{EELO}
        330 ZXPAND "GET I2C *{B}"
        340 FOR I=0 TO 7
        350 POKE {SAVE}+I,PEEK ({B5}+I)
        360 NEXT I
        370 POKE {B1},10
        380 POKE {B2},{EEHI}
        390 POKE {B3},{EELO}
        400 FOR I=0 TO 7
        410 POKE {B4}+I,85+I*20
        420 NEXT I
        430 ZXPAND "PUT I2C *{B}"
        440 PAUSE 2
        450 POKE {B1},2
        460 POKE {B2},8
        470 POKE {B3},{EEHI}
        480 POKE {B4},{EELO}
        490 ZXPAND "GET I2C *{B}"
        500 LET E=0
        510 FOR I=0 TO 7
        520 IF PEEK ({B5}+I)<>85+I*20 THEN LET E=E+1
        530 NEXT I
        540 POKE {B1},10
        550 POKE {B2},{EEHI}
        560 POKE {B3},{EELO}
        570 FOR I=0 TO 7
        580 POKE {B4}+I,PEEK ({SAVE}+I)
        590 NEXT I
        600 ZXPAND "PUT I2C *{B}"
        610 PRINT "BYTES WRONG: ";E;" OF 8"
        620 PRINT
        630 PRINT ("PASS" AND E=0)+("FAIL" AND E>0)
        640 STOP
        900 REM PRINT THE I/O BUFFER: TEXT AT 16449, LENGTH AT 16446
        910 FOR J=0 TO PEEK 16446-1
        920 PRINT CHR$ PEEK (16449+J);
        930 NEXT J
        940 RETURN
    ''', B=b, B1=b + 1, B2=b + 2, B3=b + 3, B4=b + 4, B5=b + 5, B7=b + 7, B8=b + 8,
          SAVE=b + 40, EE=EEPROM_AT, EEHI=EEPROM_AT >> 8, EELO=EEPROM_AT & 0xFF)
    return p, 20


# --- SERTEST: the serial commands, with no serial port (plan: not on this card) ----

def sertest():
    p = Program()
    basic(p, '''
        10 CLS
        20 PRINT "SERTEST: THE CARD HAS NO SERIAL"
        30 PRINT "PORT. EACH COMMAND MUST RETURN."
        40 PRINT
        50 PRINT "OPEN"
        60 ZXPAND "OPE SER 9600"
        70 PRINT "PUT"
        80 ZXPAND "PUT SER HELLO"
        90 PRINT "GET"
        100 ZXPAND "GET SER"
        110 PRINT
        120 PRINT "CLOSE"
        130 ZXPAND "CLO SER"
        140 PRINT
        150 PRINT "ALL RETURNED"
    ''')
    return p, 10


# --- FILETEST and FTARG: the microSD file commands (plan 6.1-6.4, 6.9) ------------

def filetest():
    p = Program()
    data = bytes((i * 7 + (i >> 8) * 13 + 1) & 0xFF for i in range(1024))
    p.rem(10, data)                         # what is saved
    p.rem(20, bytes(1024))                  # where it is loaded back
    a, a2 = p.rem_address(10), p.rem_address(20)
    basic(p, '''
        30 CLS
        40 PRINT "FILETEST: MICROSD FILE COMMANDS"
        50 PRINT "A STOP WITH A REPORT IS A FAIL"
        60 PRINT "AT THE STEP SHOWN LAST."
        70 PRINT
        80 PRINT "1 VERSION"
        90 CONFIG "V"
        100 PRINT "2 MAKE FOLDER FTDIR"
        110 CAT "+FTDIR"
        130 PRINT "3 SAVE 1K OF CODE IN FTDIR"
        140 SAVE "FTDIR/FTDATA;{A},1024"
        150 PRINT "4 LOAD IT ELSEWHERE, COMPARE"
        160 GOSUB 900
        170 LOAD "FTDIR/FTDATA;{A2}"
        180 GOSUB 800
        190 PRINT "5 SAVE +: OLD ONE TO .BAK"
        200 SAVE "+FTDIR/FTDATA;{A},1024"
        210 PRINT "6 SAVE >: OVERWRITE WITH 512"
        220 SAVE ">FTDIR/FTDATA;{A},512"
        230 GOSUB 900
        240 LOAD "FTDIR/FTDATA;{A2}"
        250 GOSUB 850
        260 PRINT "7 RENAME .BAK"
        270 ZXPAND "REN FTDIR/FTDATA.BAK FTDIR/FTOLD.P"
        280 GOSUB 900
        290 LOAD "FTDIR/FTOLD;{A2}"
        300 GOSUB 800
        310 PRINT "8 GO INTO FTDIR, CATALOGUE"
        320 CAT ">FTDIR"
        330 CAT
        340 CAT "FT*"
        350 CAT ">.."
        360 PRINT "9 DELETE THE FILES AND FTDIR"
        370 ZXPAND "DEL FTDIR/FTOLD.P"
        380 ZXPAND "DEL FTDIR/FTDATA.P"
        390 ZXPAND "DEL FTDIR"
        400 PRINT
        410 PRINT "ALL STEPS DONE. NOW TRY"
        420 PRINT "FTARG WITH :HELLO AND WITH STOP"
        430 STOP
        800 REM ALL 1024 BYTES THE SAME?
        810 FAST
        820 LET E=0
        830 FOR I=0 TO 1023
        840 IF PEEK ({A}+I)<>PEEK ({A2}+I) THEN LET E=E+1
        845 NEXT I
        846 GOTO 880
        850 REM FIRST 512 THE SAME, REST STILL 0?
        855 FAST
        860 LET E=0
        865 FOR I=0 TO 1023
        870 IF PEEK ({A2}+I)<>(PEEK ({A}+I) AND I<512) THEN LET E=E+1
        875 NEXT I
        880 SLOW
        885 PRINT "  BYTES WRONG: ";E
        890 IF E>0 THEN STOP
        895 RETURN
        900 REM CLEAR THE LOAD BUFFER
        910 FAST
        920 FOR I=0 TO 1023
        930 POKE {A2}+I,0
        940 NEXT I
        950 SLOW
        960 RETURN
    ''', A=a, A2=a2)
    return p, 30


def ftarg():
    p = Program()
    basic(p, '''
        10 CLS
        20 PRINT "FTARG: LOADED WITH THE ARGUMENT"
        30 ZXPAND "GET PAR"
        32 REM THE ARGUMENT IS AT 16449, ITS LENGTH AT 16446
        34 FOR J=0 TO PEEK 16446-1
        36 PRINT CHR$ PEEK (16449+J);
        38 NEXT J
        40 PRINT
        50 PRINT "(FTARG:HELLO SHOULD SHOW HELLO)"
    ''')
    return p, 10


PROGRAMS = {
    'MAPTEST': maptest, 'BANKTEST': banktest, 'CHRTEST': chrtest, 'VIDTEST': vidtest,
    'JOYTEST': joytest, 'LEDTEST': ledtest, 'CLKTEST': clktest, 'SERTEST': sertest,
    'FILETEST': filetest, 'FTARG': ftarg,
}


def main():
    show = '--list' in sys.argv
    for name, make in PROGRAMS.items():
        prog, run = make()
        image = prog.image(autorun=run)
        path = os.path.join(HERE, name + '.P')
        with open(path, 'wb') as f:
            f.write(image)
        print('wrote %s: %d bytes' % (name + '.P', len(image)))
        if show:
            print(listing(image))
            print()


if __name__ == '__main__':
    main()
