# VDPROM: the TMS9918A board's ROM on the card

Phase 4 of the TMS9918A emulation (`../TMS9918-PLAN.md`). From hdmi-18 the card serves
Fred Nachbaur's EPROM for John Oliger's board, with the board's ROM latch:

| Cycle | 0000h..1DFFh | 1E00h..1FFFh |
|---|---|---|
| after OUT to FDh (and at reset) | EPROM | EPROM (its own code: the USR hooks) |
| after IN from FDh | EPROM | Sinclair ROM (the character set) |

The ROM reads the character set through the latch to load the VDP's patterns, and the
printer code does the same. The latch only works with config option 9 on and ROM CUSTOM
chosen. The card leaves the data bus alone in both cycles, as the board did, and the
swap happens in the IN and OUT cycles, not on the fetch path.

The ROMs are not in this repository. For using the ROM and Nachbaur's software, see
`GUIDE.md`.

## On the computer

1. Build `custom.rom` from the EPROM dumps and put it on the microSD. The card reads it
   when it starts.

   ```bash
   python3 make_tmsrom.py <Ea.bin> [<Eb.bin>] -o custom.rom
   ```

   This gives 16K: Ea, then Eb (the printer EPROM, or nothing), with `LOAD` from the
   microSD added (see Loading). Ea or Ea+Eb on their own also boot, without `LOAD`.
2. In the config menu choose `R: ROM CUSTOM` and turn option 9 on; save with S.
3. Reset. The K cursor comes up on the HDMI picture, white on black.

The ROM's own commands, from BASIC:

- `POKE 16424,ink*16+paper` then `RAND USR 7881`: colours (and border).
- `RAND USR 7804`: lower-case patterns; then graphics mode (SHIFT+9) types lower case.
- `RAND USR 7868`: back to the Sinclair characters.

## Loading

There is no ZXpand ROM in this setup, so `make_tmsrom.py` adds a loader of its own.
`tmsload.asm` (131 bytes) goes into Eb's empty space at 3800h, and Ea's LOAD jumps there
at 0343h, just after the ROM has read the name. The loader asks the card for the file
through OpenSpand's ZXpand file API on port 07h, as the ZXpand ROM does, reads it into
4009h onwards, and ends as a tape LOAD does. The firmware is unchanged.

So `LOAD "NAME"` loads `NAME.P` from the microSD. A missing file gives a report (4/0)
as with the ZXpand ROM. A file that wouldn't fit below RAMTOP also gives report 4/0,
before anything is read, and the program in memory stays (from 2026-12-14). Before,
JB-DEMO's 22K in 16K of RAM ran on past 7FFFh into nothing, and the half-loaded program
gave a black screen. There is no SAVE, no `LOAD ""`, and no catalogue.

Nachbaur's TI Video Software, from the .P files:

- PX-DEMO and JB-DEMO start by themselves. JB-DEMO is 22K, up to 9736h, so set the card
  to 32K RAM (16-48K), and use hdmi-19 or later. JoBasic keeps its sprite table at
  RAMTOP+4 and reads it back into VRAM. At 16-48K that is C004h. Up to hdmi-18 the card
  mirrored all of C000h..FFFFh onto 4000h..7FFFh there, so the table landed on the system
  variables and JB-DEMO froze. From hdmi-19, past 16K of RAM, C000h..FFFFh answers only
  opcode fetches, sending them to 4000h..7FFFh so the display file runs at D_FILE+8000h.
  Reads there give FFh, which hides every sprite, and writes go nowhere. At 16-64K the TMS
  ROM sets RAMTOP to FFFFh, the table wraps to 0003h, and the sprites are drawn from ROM
  bytes: a pink smudge under "for JLO TI Video" (the model draws it too). The TS1000 also
  gave stray resets at 16-64K, not yet explained.
- PX-CORE and JB-CORE ask for a border colour and where to keep their code. YEAR is
  written in JoBasic and expects it moved to 8192 (`LET M2=9168`): on its own it stops
  with 2/630. RAM at 2000h is where the card keeps Eb and the loader.
- BOOT is for the original disk system: it loads `"A:MT64C,P"` and the like, which the
  card's file API reads as the name `A` with a parameter.

Code kept above 8000h gets its NMIs late while it runs (`../TMS9918-PLAN.md`, Risks).

## Result, 2026-12-13 (TS1000, hdmi-18)

`LOAD "PX-DEMO"` loads from the microSD and runs. It boots to the K cursor on HDMI. `PRINT "HI"` prints HI with report 0/0, and the three
commands above all work. That TS1000's keys 1 to 5 were broken, so the numbers were typed
as sums (`POKE 8*806+9976,79`, `RAND USR (7887-6)`, `RAND USR (6+7798)`).

## Result, 2026-12-14 (TS1000, hdmi-19)

`LOAD "JB-DEMO"` at 16-48K loads, shows JoBasic's title, then the 64-column welcome
screen, with no stray sprites. With hdmi-18 it froze after the title.

## In a Z80 model

```bash
cc -O2 -shared -fPIC -I <OpenSpand_SW> -o ../vdptest/vdpshim.so ../vdptest/vdpshim.c
python3 test_tmsrom.py <OpenSpand_SW> <Ea.bin> [<Eb.bin>] [--load <dir> NAME...] [--run FRAMES] [--16k]
```

This boots the ROM in a Z80 model (pip `z80`) against the card's own code. Memory reads
below 4000h go through the card's read map and latch, opcode fetches through its NMI
injection, and frames through its renderer. It then types on a modelled keyboard.

- **Boot:** it reaches the K cursor, with 1,024 latched reads and 120 NMIs in 120 frames.
- **BASIC:** `PRINT "HI"` prints HI.
- **Commands:** USR 7881 sets R7 and the colour table to 4Fh, USR 7804 changes 287
  pattern bytes, and USR 7868 puts them back.

- **Loading:** with `--load`, a model of the card's file API serves the .P files in a
  folder, and each NAME is LOADed from BASIC after a fresh boot. All of Nachbaur's
  programs load byte for byte, JB-DEMO's 22K included. PX-DEMO and JB-CORE start and
  show their first questions, and a missing name gives report 4/0. The model stands in
  for the card's side of the file API, which is upstream's ZXpand code, unchanged.
  With `--16k` there is RAM only to 7FFFh, and a program too big for it (JB-DEMO) must
  give report 4/0; the others still load byte for byte.

It writes the pictures as `tmsrom-*.png`.
