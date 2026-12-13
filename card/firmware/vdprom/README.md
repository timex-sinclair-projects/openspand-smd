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

The ROMs are not in this repository.

## On the computer

1. Put the EPROM on the microSD as `custom.rom`: Ea alone (8K), or Ea then Eb, the
   printer EPROM, as one 16K file. The card reads it when it starts.
2. In the config menu choose `R: ROM CUSTOM` and turn option 9 on; save with S.
3. Reset. The K cursor comes up on the HDMI picture, white on black.

The ROM's own commands, from BASIC:

- `POKE 16424,ink*16+paper` then `RAND USR 7881`: colours (and border).
- `RAND USR 7804`: lower-case patterns; then graphics mode (SHIFT+9) types lower case.
- `RAND USR 7868`: back to the Sinclair characters.

There is no ZXpand ROM in this setup, so `LOAD` from the microSD doesn't work: that is
phase 5.

## Result, 2026-12-13 (TS1000, hdmi-18)

It boots to the K cursor on HDMI. `PRINT "HI"` prints HI with report 0/0, and the three
commands above all work. That TS1000's keys 1 to 5 were broken, so the numbers were typed
as sums (`POKE 8*806+9976,79`, `RAND USR (7887-6)`, `RAND USR (6+7798)`).

## In a Z80 model

```bash
cc -O2 -shared -fPIC -I <OpenSpand_SW> -o ../vdptest/vdpshim.so ../vdptest/vdpshim.c
python3 test_tmsrom.py <OpenSpand_SW> <Ea.bin> [<Eb.bin>]
```

This boots the ROM in a Z80 model (pip `z80`) against the card's own code. Memory reads
below 4000h go through the card's read map and latch, opcode fetches through its NMI
injection, and frames through its renderer. It then types on a modelled keyboard.

- **Boot:** it reaches the K cursor, with 1,024 latched reads and 120 NMIs in 120 frames.
- **BASIC:** `PRINT "HI"` prints HI.
- **Commands:** USR 7881 sets R7 and the colour table to 4Fh, USR 7804 changes 287
  pattern bytes, and USR 7868 puts them back.

It writes the pictures as `tmsrom-*.png`.
