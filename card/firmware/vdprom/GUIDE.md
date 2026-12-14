# Using the card's TMS9918A mode

A guide to the card's emulation of John Oliger's TMS9918A video board, with Fred
Nachbaur's ROM, on a ZX81 or TS1000. It covers setting up, BASIC under the TMS ROM,
programming the VDP from machine code, and Nachbaur's TI Video Software.

Sources:

- the ROM itself (`9918A_VDP.bin`, read byte by byte);
- John Oliger's articles in SyncWare News:
  - [Part 1](https://www.timexsinclair.com/article/tms9918a-video-upgrade-part-1/), v2 n1, 1984;
  - [Part 2](https://www.timexsinclair.com/article/tms9918a-video-upgrade-part-2/), v2 n2, 1984;
  - [the 1986 follow-up](https://www.timexsinclair.com/article/tms9918a-video-upgrade-for-the-ts1000/), v3 n6;
- the programs' own BASIC: JB-DEMO lists all of JoBasic's commands on screen.

Where the card differs from the board, this guide says so. For what has been tested on
which machine, see `../../README.md`, TMS9918A.

## What you get

The TMS9918A draws a 256 x 192 picture in 16 colours, with 32 sprites. The card draws it
on its HDMI output, inside a border in the backdrop colour. The ZX81's own picture
comes back whenever the program turns the VDP's display off, and after a reset.

| Mode | Picture | Used by |
|---|---|---|
| Graphics I | 32 x 24 characters, 256 patterns, colour per group of 8 characters | the TMS ROM's BASIC screen |
| Graphics II | every 8 x 8 cell its own pattern and colours: a full 256 x 192 bitmap | JoBasic, PIXL-ATR |
| Text | 40 x 24 characters, two colours | |
| Multicolor | 64 x 48 blocks, each its own colour | |

Sprites work in every mode but Text. They are 8 x 8 or 16 x 16, optionally doubled,
and each has one colour. Only four can share a line: the fifth on a line isn't drawn.

The colours:

| | | | |
|---|---|---|---|
| 0 transparent | 4 dark blue | 8 medium red | 12 dark green |
| 1 black | 5 light blue | 9 light red | 13 magenta |
| 2 medium green | 6 dark red | 10 dark yellow | 14 grey |
| 3 light green | 7 cyan | 11 light yellow | 15 white |

The card's output uses the nearest RGB332 colour, so some look a little off. Light red
looks orange, and dark red pink.

## Setting up

1. Build `custom.rom` from the EPROM dumps and copy it to the microSD with the programs'
   .P files:

   ```bash
   python3 make_tmsrom.py 9918A_VDP.bin Printer.bin -o custom.rom
   ```

   This gives 16K: Nachbaur's Ea, then the printer EPROM Eb, with a loader for
   `LOAD "NAME"` from the microSD added to Eb's empty space. The ROMs are not in this
   repository. They are on the
   [ROM's page](https://www.timexsinclair.com/computer_media/tms-9918a-video-upgrade-rom/index.html).
2. In the card's config menu:
   - press **9** until it reads `9: TMS9918A ON (PORTS 3F 7F)`;
   - press **R** until it reads `R: ROM CUSTOM`;
   - set the RAM (see The TI Video Software for what each program needs; 16-48K suits
     most);
   - press **S** to save and **Q** to leave.
3. Reset. The K cursor comes up on HDMI, white on black.

To go back to the ZX81 as it was, turn option 9 off and choose your usual ROM. Software
that draws its own picture through the ULA (hi-res games, for one) needs that: the board
had a switch to turn the video off for it.

## BASIC under the TMS ROM

The ROM is the Sinclair ROM with about 620 bytes changed. BASIC works as usual. The
screen is the display file at D_FILE, as always, but the ROM copies it to the VDP's
name table instead of the ULA drawing it.

### FAST and SLOW

- **SLOW:** the VDP's frame interrupt runs the NMI routine 60 times a second. It scans
  the keyboard and keeps FRAMES, and on every fourth one, 15 times a second, it copies
  the display file to the VDP. The Z80 no longer spends its time drawing the screen, so
  SLOW runs almost as fast as FAST.
- **FAST:** no interrupts. The screen is copied while BASIC waits for a key or during
  PAUSE, so it doesn't blank or flicker when you type.

The 1986 article gives a patch for a faster screen. At 006Dh and 1E76h, LD A,FCh copies
every fourth frame; FEh copies every other frame, and FFh every frame, at some cost in
speed. On the card that means editing `custom.rom` before copying it.

### Colours

```basic
POKE 16424,ink*16+paper
RAND USR 7881
```

This sets the whole screen's ink and paper, and the border to the paper colour. Some
examples:

- `POKE 16424,241`: white on black, the default and the recommended setting.
- `POKE 16424,31`: black on white.
- `POKE 16424,180`: light yellow on dark blue.

16424 is the system variable MARGIN, which the TMS ROM doesn't need. In Graphics I one
colour byte covers eight characters, and this routine sets all 32 the same.

### Lower case

- `RAND USR 7804` loads lower-case patterns in place of the inverse characters. The
  report code shows; press NEWLINE. Then graphics mode (SHIFT+9, with the cursor `g`
  in lower case) types lower case, and some inverse symbols become new ones:

  | Inverse | Becomes |
  |---|---|
  | , | ' |
  | ; | \` |
  | ? | % |
  | " | @ |
  | £ | # |
  | - | _ |
  | : | ~ |
  | = | & |
  | ( | { |
  | ) | } |

- `RAND USR 7868` brings the Sinclair inverse characters back.

The two sets can't share a screen: the inverse characters and lower case use the same
patterns. The patterns for lower case are at 1EE0h..1FFFh in the ROM, 8 bytes each, if
you want to change them.

### LOAD and SAVE

`LOAD "NAME"` loads `NAME.P` from the microSD, through the card's file API as the ZXpand
ROM does. A missing file gives report 4/0. So does a file too big for the RAM, before
anything is read, leaving the program in memory where it was. `LOAD ""`, SAVE to the
microSD and a catalogue are not there.

SAVE and LOAD to tape are the ROM's own. On the board the border flashed with each byte
instead of the stripes. Untried on the card.

### Reports

JoBasic catches its own errors (see JoBasic, below). An error outside it can leave the
VDP in Graphics II, with the BASIC screen invisible: type `IF USR M2 THEN RETURN`
blind, then NEWLINE.

## Programming the VDP

From machine code only: ZX81 BASIC has no IN or OUT.

### Ports

| Port | Read | Write |
|---|---|---|
| 3Fh | the next VRAM byte | a VRAM byte; the address then goes up by one |
| 7Fh | the status register | two bytes: a register write, or a VRAM address |

The two bytes to 7Fh:

- **Register:** the value, then 80h + the register number.
- **Address to write:** the low byte, then 40h + the high 6 bits.
- **Address to read:** the low byte, then the high 6 bits (bit 6 clear).

Reading status clears the frame flag (bit 7), the fifth-sprite flag (bit 6) and the
collision flag (bit 5). Bits 0..4 hold the fifth sprite's number.

The board needed two NOPs between setting a read address and reading 3Fh, three at
4 MHz. The card has the byte ready at once.

The card answers only ports 3Fh, 7Fh and FDh. The board answered any port with A7 low
(and FDh's job on any IN with A1 low), so other hardware sharing those ports needed the
board modified. On the card OpenSpand's own ports (07h, 0Fh, 1Fh) work alongside.

### The ROM's routines

| Address | Name | What it does |
|---|---|---|
| 0038h | RST 38h | sends DE to port 7Fh, E first, then D |
| 003Fh | DINT | waits for an interrupt, then turns them off (R1 = C0h); FAST mode |
| 020Fh | EINT | turns interrupts on (R1 = E0h); SLOW mode |
| 0066h | NMI | the frame interrupt: keys, FRAMES, the screen copy |
| 0277h | CPDF | copies the display file to the name table |
| 1E08h | LDRG | loads the registers from the table at 1E00h |
| 1E16h | SNGN | loads the Sinclair characters into the pattern table |
| 1E41h | COLR | sets the colour table to F1h |
| 1E4Ch | CLSP | clears the sprite table |
| 1E69h | INIT | all of the above, at start-up |

So `LD DE,8700h+colour` then `RST 38h` sets register 7, and `LD DE,4000h+address` then
`RST 38h` sets a VRAM address to write.

### The ROM's VRAM layout

The registers at start-up (the table at 1E00h): 00 C0 01 40 05 04 00 F1.

| VRAM | Table | Register |
|---|---|---|
| 0000h | sprite patterns | R6 = 00h |
| 0200h | sprite attributes | R5 = 04h |
| 0400h..06FFh | names: the screen, 32 x 24 | R2 = 01h |
| 1000h..101Fh | colours, one byte per 8 characters | R3 = 40h |
| 2800h..2FFFh | character patterns | R4 = 05h |

Character codes are Sinclair codes. Patterns 00h..3Fh are the Sinclair set, and
80h..BFh the same inverted; USR 7804 puts lower case and symbols over most of the
inverted ones, from 2C58h. Sprite patterns 0..63 are free;
64 on would run into the sprite table at 0200h.

### Use FAST

In SLOW mode the NMI routine reads status and, every fourth frame, sets a VRAM address of
its own to copy the screen. Either breaks a routine in the middle of setting an address
or writing VRAM. So do as the ROM's own routines do: `CALL 02E7h` (FAST) first, and end
with `JP 0207h`, which goes back to SLOW if BASIC was in SLOW.

### An example: a sprite

This puts sprite 0, an 8 x 8 medium red block, near the middle of the screen. Enter it
and RUN it; it was checked in a Z80 model against the card's code.

```basic
1 REM 12345678901234567890123456789012345
10 LET A$="CDE702110040FF3EFF0608D33F10FC110042FF21A040013F05EDB3C307025F7C0008D0"
20 FOR I=0 TO 34
30 POKE 16514+I,16*CODE A$(2*I+1)+CODE A$(2*I+2)-476
40 NEXT I
50 RAND USR 16514
```

Line 1 holds the 35 bytes, so it needs at least 35 characters after REM. Line 30 turns
two hex digits into a byte: the codes of 0..9 and A..F run on from 28. The routine:

```
4082 CD E7 02    CALL 02E7h      ; FAST: no NMI while we use the ports
4085 11 00 40    LD DE,4000h     ; write at VRAM 0000h: sprite pattern 0
4088 FF          RST 38h
4089 3E FF       LD A,FFh
408B 06 08       LD B,8
408D D3 3F loop: OUT (3Fh),A     ; eight rows of FFh
408F 10 FC       DJNZ loop
4091 11 00 42    LD DE,4200h     ; write at VRAM 0200h: the sprite table
4094 FF          RST 38h
4095 21 A0 40    LD HL,40A0h
4098 01 3F 05    LD BC,053Fh     ; 5 bytes to port 3Fh
409B ED B3       OTIR
409D C3 07 02    JP 0207h        ; back to SLOW, if it was
40A0 5F 7C 00 08 D0              ; Y, X, pattern 0, colour 8; D0h: no more sprites
```

Y counts from -1, so Y = 5Fh puts the top line on line 96. A Y of D0h ends the table.

## The TI Video Software

Nachbaur's programs for the board, from the
[TI Video Software](https://www.timexsinclair.com/computer_media/ti-video-software/index.html)
page.

| Program | What it is | RAM on the card |
|---|---|---|
| JB-DEMO | JoBasic and a tour of it, which starts by itself | 16-48K: it is 22K |
| JB-CORE | JoBasic alone, to build your own programs on | 16-48K: its tables go above RAMTOP |
| PX-DEMO | PIXL-ATR and a demo of it, which starts by itself | 16-48K: its picture string is 12K |
| PX-CORE | PIXL-ATR alone | 16-48K |
| YEAR | Year-at-a-glance, a calendar for 1800-2099, in JoBasic | needs RAM at 2000h; see below |
| MT64C-A, MT64C-C | MEMOTEXT, a 64-column word processor | -A: 16-64K; -C is the disk version |
| HELP1T-A, HELP1T-C | MEMOTEXT's help file | as MEMOTEXT |
| BOOT | starts MEMOTEXT from disk | the original disk system only |

In a Z80 model against the card's code every program loads byte for byte, and JB-DEMO,
PX-DEMO and JB-CORE start. On a TS1000, JB-DEMO and PX-DEMO run; the others are untried
there.

### JoBasic

JoBasic (by Nachbaur, 1986) adds a Graphics II screen to BASIC: 64 or 32 columns of text,
lines, circles, user-defined characters and sprites. JB-DEMO shows all of it, with a
command summary on screen. That summary is the source for what follows.

Every JoBasic command goes after `IF USR M2 THEN`. M2 is JoBasic's entry point and RET
its exit. JB-CORE asks where to put JoBasic and then tells you the two lines your
program starts with:

```basic
LET M2=17616
LET RET=19669
```

(those are for JoBasic kept in line 0's REM). It also asks for the border colour, and
whether to keep its character and sprite tables just above RAMTOP (they need about 1.5K
there) or somewhere else.

Commands:

| Command | What it does |
|---|---|
| `CLEAR` | starts JoBasic: clears the sprite and UDG tables |
| `PRINT ...` | prints as BASIC's PRINT does: AT, TAB, expressions, tokens. AT and TAB count in 64 columns. A comma moves on 16 columns. `;;` (or `,;`) switches between 64 and 32 columns; each PRINT starts in 64 |
| `PAUSE n` | as BASIC's PAUSE |
| `CLS` | clears the screen, and puts the print position at 0,0 |
| `REM` | clears the text off the screen, but leaves the print position |
| `SCROLL` | scrolls up a line, and puts the print position at 23,0 |
| `FAST` | as SCROLL, but leaves the colours where they are |
| `PLOT x,y` | sets a pixel in the colour in use (x 0..255, y 0..191) |
| `UNPLOT x,y` | clears a pixel |
| `COPY` | copies the screen to an Alphacom printer |
| `SAVE "x"` | saves the screen to tape at four times the normal rate; x is one letter |
| `LOAD "x"` | loads a screen saved so |
| `SAVE v$`, `LOAD v$` | saves the screen and sprites in a string, `DIM v$(15490)`, or shows one |
| `INPUT v` | INPUT on the JoBasic screen, 64 characters at most. Numbers as usual. In a string, unshifted letters are lower case and shifted capitals; FUNCTION gives symbols |
| `RETURN` | back to the TMS ROM's own screen (Graphics I) |
| `LPRINT x;...` | the commands below |

The `LPRINT` commands:

| Command | What it does |
|---|---|
| `S;i,p,b` | sets ink, paper and border for what follows; 1, 2 or 3 numbers |
| `D;x1,y1;x2,y2` | draws a line. `D;x2,y2` draws from the last point |
| `E;x1,y1;x2,y2` | erases a line, leaving the colours. `E;x2,y2` as for D |
| `C;x,y,r` | draws a circle |
| `B;x,y,r` | blanks a circle |
| `R;` | reverses ink and paper over the screen; `R;r1,r2` from row r1 to r2 |
| `L;r1,r2` | prints rows r1 to r2 on the printer |
| `V;"c";"hh,hh,..."` | defines user-defined characters in hex, from character c on |
| `U;...` | prints user-defined characters, as PRINT does, 32 columns only |
| `N;m,s` | sprite magnification and size: 0 small, other values large |
| `O;n,c;"hh,hh,..."` | defines sprite n (0..31) in colour c, its pattern in hex |
| `P;n,x,y` | puts sprite n at x,y. x down to -31 hides it at the left |
| `M;n,r,x1,y1;x2,y2` | moves sprite n from x1,y1 to x2,y2 at rate r (0..255, each unit a little over 2 ms) |

In the hex lists anything can go between the pairs: commas, spaces, colons or dots.
Clearing the screen leaves the sprites: move them off with `P`.

JoBasic's own error reports, after which it goes back to Graphics I by itself:

| Report | Meaning |
|---|---|
| B | a number or print position out of range |
| D | BREAK during printing, a sprite move or another JoBasic command |
| H | not a hex number in a pattern |
| I | not a command, or the wrong syntax |
| L | an INPUT error, or a name too long |
| V | the screen string has the wrong DIM |
| 2 | the screen string has no DIM |

Errors in lines without `IF USR M2 THEN` aren't caught: if the screen goes dark, type
`IF USR M2 THEN RETURN` blind.

**On the card:** JoBasic keeps its sprite table at RAMTOP+4. At 16-48K it runs as on
the board. At 16-64K the TMS ROM sets RAMTOP to FFFFh, the table wraps round to 0003h,
in the ROM, and the sprites are drawn from ROM bytes: a pink smudge. A real 64K machine
does the same.

### PIXL-ATR

PIXL-ATR (by Nachbaur, 1986) draws in Graphics II into a 12K string, `DIM M$(12288)`,
which keeps the picture. PX-CORE asks for the border colour and where to put the code,
and gives the first lines for your program:

```basic
LET PX=17974
DIM M$(12288)
IF USR PX THEN REM M$,C
```

(PX = 17974 is for the code kept in line 0's REM; PX-CORE prints the right value if you
move it). `REM M$,C` sets up the string for a colour monitor, `REM M$,M` for monochrome.
In PX-DEMO the colour numbers in the commands run from 0 to 3.

There is no command summary in the programs, so this list comes from how PX-DEMO uses
them:

| Command | What it does in PX-DEMO |
|---|---|
| `LPRINT D;c;x1,y1;x2,y2` | a line in colour c |
| `LPRINT S;c;x1,y1;x2,y2;x3,y3` | a solid triangle |
| `LPRINT B;c;x,y;r` | a filled circle (a "ball") |
| `LPRINT C;c;x,y;r` | a circle |
| `LPRINT F;c;y1,y2` | fills from row y1 to y2 (the demo's sky and grass); with four numbers, a box (`F;2;140,160;185,235`) |
| `COPY` | shows the picture so far |
| `RETURN` | back to the TMS ROM's own screen |

`POKE 16537,colour` sets the border.

### YEAR

YEAR is written in JoBasic (`LET M2=9168`, `LET RET=11221`), so it expects JoBasic
moved to 8192 by JB-CORE first. That needs RAM at 2000h..3FFFh, which on the card holds
Eb and the LOAD loader. Untried: moving JoBasic somewhere else below 8000h with JB-CORE,
then changing YEAR's lines 310 and 320 to the M2 and RET it gives.

### MEMOTEXT

MT64C-A is MEMOTEXT with its printer driver configurator. It checks for RAM at 8000h and
FFFDh, and stops with "ENABLE 32 - 64K RAM" without it, so set the card to 16-64K (see
On the card, below, for the resets seen there). It then gives the USR addresses that
start it. The `-A` builds' printer code reads ports 2Fh and 3Fh, and 3Fh is the VDP on
the card, as it was on the board unless the printer's decoding was changed. The `-C`
builds and BOOT are for the original disk system. Untried on the card.

## On the card, not on the board

- **No NMI wire.** The card makes the Z80 run the NMI routine by answering an opcode
  fetch with `CALL 0066h`, at the first fetch it may change. It may only do so below
  8000h, so while code runs above 8000h the interrupt waits. The TMS ROM and the
  programs above run below 8000h.
- **HALT** is answered as a loop, so the Z80 doesn't stop, and the HALT line stays high.
- **No composite video**: the picture is on HDMI only, at 640 x 480, 60 Hz.
- **Exact ports**: see Ports, above.
- **Memory**: at 16-40K and 16-48K, C000h..FFFFh answers only opcode fetches (the
  display file at D_FILE+8000h); reads give FFh and writes go nowhere, as with a 32K
  pack. At 16-64K the TS1000 has given brief stray resets with the TMS ROM, not yet
  explained.
- **Not tried**: a TS1500 (its own RAM at 8000h..BFFFh isn't the card's), a printer,
  tape SAVE and LOAD, YEAR, MEMOTEXT.
