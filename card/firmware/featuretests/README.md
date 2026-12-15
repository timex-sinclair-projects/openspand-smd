# Feature test programs

ZX81 programs for the steps of [card/TEST-PLAN.md](../../TEST-PLAN.md) that a program
can run. Copy the `.P` files to the microSD and `LOAD "NAME"`; each one runs by itself.
SNDTEST (sound) and MEMTEST (8000h–BFFFh) are in their own folders, `../sndtest` and
`../memtest`.

| Program | Plan steps | What it does |
|---|---|---|
| MAPTEST | 4.1, 4.3, 4.6, 4.8 | a map of what answers in each 1K of 0000h–FFFFh |
| BANKTEST | 4.4 | fills and checks the 8K banks 8–31 at 2000h |
| CHRTEST | 7.2, 7.3 | CHR$64 and CHR$128 character tables you can see |
| VIDTEST | 3.3, 3.4, 3.6 | test card, the four video modes, SLOW movement, a FAST gap |
| JOYTEST | 9.1–9.3, 9.5 | the DE-9 port live, and what INKEY$ sees |
| LEDTEST | 5.7, 11.1, 11.3 | each LED on and off, LED power, the interface id |
| CLKTEST | 10.1, 10.2, 10.4 | time and date, the DS3231's registers, an EEPROM write |
| FILETEST, FTARG | 6.1–6.4 | SAVE, LOAD, folders, .BAK, rename, delete; LOAD arguments |
| SERTEST | not on this card | the serial commands, with no serial port |

Settings a program changes with POKE 16 last through RESET, until the power goes off;
none of them is saved unless you press S in the config menu afterwards.

POKE 16,7 and 16,8 (the 8K at 2000h off and on) work from hdmi-21. On older builds
they do nothing, a bug in upstream 0.51.4: turn the 8K on with menu 8 before MAPTEST,
BANKTEST or CHRTEST.

## MAPTEST

Asks for a value to POKE into address 16 first (16, 24, 32, 48 set the RAM size; 7 and 8
turn the 8K at 2000h off and on; 0 leaves things alone), then tries one byte in each 1K
and prints a map, a row per 16K:

```
     +0K      +8K
0000 OOOOOOOO RRRRRRRR
4000 RRRRRRRR RRRRRRRR
8000 OOOOOOOO MMMMMMMM
C000 MMMMMMMM MMMMMMMM
```

`R` RAM, `M` RAM that mirrors the block 8000h lower, `O` read-only (ROM, or a ROM
echo), `-` nothing (every byte FFh, writes lost), `?` a byte that read back as neither
what was there nor what was written: a fault, or two things driving the bus.

What the card should show, from upstream's `rom_ram_set()` and the card's patch
(`0000` row: `O` for the ROM, then `R` at 2000h when the 8K is on, `O` when off;
`4000` row always all `R`):

| RAM size | 8000h–9FFFh | A000h–BFFFh | C000h–FFFFh |
|---|---|---|---|
| 16K | `O` | `M` with the 8K on, else `O` | `M` |
| 16-40K | `R` | `M` with the 8K on, else `O` | `-` (hdmi-19) |
| 16-48K | `R` | `R` | `-` (hdmi-19) |
| 16-64K | `R` | `R` | `R` |

On a TS1500 with option O on FROM TS1500 (or AUTO finding its RAM), 8000h–BFFFh is
all `R` at every size: the TS1500's own RAM answers there. A `?` there means the card
and the TS1500 are both driving the bus.

The test writes each byte's complement and puts it back at once, in FAST mode, so the
program, the display and the stack come through untouched. It leaves 1K and 2K out: the
manual says those sizes may crash the computer.

## BANKTEST

Turns the 8K at 2000h on (POKE 16,8), then for each block n from 8 to 31 does POKE 17,n
and POKE 16,140, and fills 2000h–3FFFh with a pattern made from n and the address. It
asks for block 32, which should be ignored, then reads every block back and puts block 1
(the usual one) back. Blocks 2–7 are the RAM at 4000h–FFFFh, so it leaves them alone.

```
BANKS WRONG (OF 24):  0
BANK 32 IGNORED:      YES
BANK 1 BACK, SAME:    YES

PASS
```

On a machine with no bank switching every block lands in the same 8K, so 23 of the 24
read back wrong (only block 31, the last written, is right) and block 1 comes back
changed.

## CHRTEST

Asks for the graphics mode (1 CHR$64/128, POKE 16,101; 2 CHR$/WRX split, POKE 16,102),
turns the 8K at 2000h on, and shows normal and inverse text. Then type 1, 2 or 3:

- **1** the ROM's characters (I register 1Eh).
- **2** CHR$64 (I = 20h): all text is mirrored left to right, from a table at 2000h.
- **3** CHR$128 (I = 21h): normal text is mirrored; inverse text comes from a second
  table at 2200h and is upside down.

The program checks the tables read back and says `TABLES AT 2000H RIGHT`. Type 1 before
leaving, or the I register stays pointing at the tables. In WRX mode (POKE 16,100),
2 and 3 should show garbage instead: that mode reads the picture straight from RAM.

## VIDTEST

Draws a test card (a black bar, text, inverse text, a grey bar and the graphics
characters), then steps through POKE 16,90 to 93, waiting for NEWLINE after each:

| POKE 16 | Picture | Border |
|---|---|---|
| 90 | normal | white |
| 91 | inverse | black |
| 92 | inverse | white |
| 93 | normal | black |

Check both the HDMI picture and the ZX81's own video. It ends on 90; menu V sets your own
choice again at the next reset. Then a block runs across the screen three times in SLOW
mode (smooth, no tearing on HDMI), and the program goes into FAST mode for about five
seconds: the HDMI picture should go black after about 100 ms and come back when SLOW
mode returns.

## JOYTEST

Shows the joystick port as the card reads it (short command A0h on port E007h, the byte
upstream's `USR 8190` gives), with each pressed direction named, here with fire held:

```
RAW 240

-- -- -- -- FI
```

Bits 7–3 of `RAW` are up, down, left, right and fire, 0 when pressed, so with nothing
pressed it is 248 or more. The program blinks the red LED as it goes: RAW must not change with it.
`INKEY$` shows the key the joystick stands in for, with menu J or `CONFIG "J=..."` set;
`KEY CODE` is the card's own answer to INKEY$ (command A1h).

## LEDTEST

Puts the LEDs in blinky mode (POKE 16,160) and steps through green on, red on, both,
neither, two seconds each, with commands B6h–B9h. Then the green LED at each power
(POKE 16,170, 171, 172): it should get brighter. The red LED can't be dimmed on the card.

Then it reads the interface id (command 1Dh) as it is, after POKE 16,250 (compatible:
3) and after POKE 16,251 (extended: 15), and puts the mode back. It shows the config
byte and says PASS if both ids are right.

## CLKTEST

Sets extended mode (POKE 16,251), shows `ZXPAND "GET TIM"` and `"GET DAT"` for ten
seconds (GET prints nothing itself: the text is in the I/O buffer at 16449, its length
at 16446), then reads the DS3231's registers 0Eh–12h with `ZXPAND "GET I2C"`. On a
card whose clock has never been set it might show:

```
CONTROL 28  STATUS 136
TEMPERATURE 24.75 C
OSCILLATOR HAS STOPPED (OSF SET)
```

A sensible room temperature means the chip at 68h is a DS3231 (a DS1307 has RAM there).
Status bit 7 (OSF) is set when the oscillator has stopped since it was last cleared: on
a new card, or after the battery ran out. Nothing writes to the clock.

Then it reads 8 bytes of the EEPROM at 4000 (0FA0h, far above the settings), writes a
pattern there with `PUT I2C`, reads it back, and writes the old bytes back:
`BYTES WRONG: 0 OF 8` and PASS.

`GET I2C` needs hdmi-21 or later. Upstream 0.51.4 writes the reply at the device's
address (68h or 50h) instead of the buffer, so on older builds the registers read 0 and
all 8 EEPROM bytes come back wrong.

For 10.2, set the time in the config menu (T and D), power everything off for a day,
and run CLKTEST again.

## FILETEST and FTARG

Copy both to the microSD root. FILETEST runs these in order, printing each step first; a
stop with a report (or `BYTES WRONG` other than 0) fails the step printed last:

1. `CONFIG "V"`: the firmware version.
2. `CAT "+FTDIR"`: a new folder.
3. `SAVE "FTDIR/FTDATA;16514,1024"`: 1K of code (line 10's REM).
4. `LOAD "FTDIR/FTDATA;addr"` into line 20's REM, and compare.
5. `SAVE "+FTDIR/FTDATA;..."`: the old file becomes FTDATA.BAK.
6. `SAVE ">FTDIR/FTDATA;16514,512"`: overwritten, shorter; load and check that only 512
   bytes come back.
7. `ZXPAND "REN FTDIR/FTDATA.BAK FTDIR/FTOLD.P"`, then load and compare it.
8. `CAT ">FTDIR"`, `CAT`, `CAT "FT*"`, `CAT ">.."`: into the folder, two catalogues,
   back out.
9. `ZXPAND "DEL ..."` on both files and on FTDIR.

A run that stops part way leaves FTDIR behind, and the next run stops at step 2 with
report 8 (exists): delete FTDIR on a PC, or with `ZXPAND "DEL ..."`, first.

Then try FTARG by hand: `LOAD "FTARG:HELLO"` runs it and it prints HELLO (`ZXPAND "GET
PAR"` leaves it in the I/O buffer at 16449). `LOAD "FTARG` + SHIFT-A (STOP) + `"` should
load it and not run it. Before hdmi-21 that gives a report, as upstream cuts the letter
before STOP off the name; a space typed before STOP works around it.

## SERTEST

The card has no serial port (UART1 has no pins). SERTEST runs `ZXPAND "OPE SER 9600"`,
`"PUT SER HELLO"`, `"GET SER"` and `"CLO SER"`. Each should come back, with a report or
without one; `ALL RETURNED` at the end. A hang, or a reset of the card and computer, is a
fail.

## Building

The `.P` files are committed, so this is only needed after changing the programs:

```bash
python3 make_featuretests.py          # add --list to print each program's listing
```

It needs `z80asm` (`brew install z80asm`). The machine code is in the `.asm` files and
sits in line 10's REM at 16514; the BASIC is text in `make_featuretests.py`, tokenized
by `zx81basic.py`, which also builds the `.P` image. In the BASIC, ZXPAND, CONFIG and
CAT are OpenSpand's names for LPRINT, LLIST and COPY.

## Checking

Two checks of the programs themselves (not of the card):

```bash
python3 test_maps.py              # pip install z80
python3 test_featuretests.py      # ZEsarUX; ZESARUX=/path/to/zesarux if not the macOS app
```

`test_maps.py` runs MAPTEST's and BANKTEST's machine code in a Z80 model against the
card's memory map at each size, with the 8K on and off, a TS1500's own RAM at 8000h,
and bank switching. It checks each map against the table above, that every byte comes
back as it was, and that BANKTEST passes with banking and fails without it.

`test_featuretests.py` runs the programs in ZEsarUX, with no window, over its remote
protocol. ZEsarUX has no OpenSpand, so it checks that each program runs and answers
right for what ZEsarUX has: MAPTEST's map with 16K, the 8K at 2000h and 16K at 8000h;
BANKTEST's failure with no banks; CHRTEST's tables and I register (ZEsarUX does
CHR$128, and shows the mirrored text); VIDTEST, JOYTEST and LEDTEST to the end; the new
SNDTEST choices. With ZEsarUX's ZXpand emulation, FILETEST's steps 1 to 6 pass and the
files on disk are right. ZEsarUX's ZXpand doesn't rename files or take `:argument`, so
step 7 on and FTARG are only checked on the card. CLKTEST and SERTEST need the card's
own commands and aren't run there.

## Checked so far

2026-12-14: `test_maps.py` 17 of 17 and `test_featuretests.py` 14 of 14, as described
above. Not yet run on a card.
