# MEMTEST: the 16K at 8000h..BFFFh

`MEMTEST.P` is a ZX81 program that tests the 16K of RAM at 8000h..BFFFh. On a
TS1500 that is the computer's own RAM (see **TS1500 RAM** in `card/README.md`); on a
ZX81 or TS1000 it is the card's. Copy it to the microSD card and `LOAD "MEMTEST"`. It
runs by itself, in SLOW mode, and keeps going until BREAK:

```
8000H-BFFFH MEMORY TEST

PASSES 12  BAD BYTES 0
```

Each pass fills all 16,384 bytes with a value made from the address (high byte XOR
low byte), reads them all back, then does the same with every bit flipped. So every
bit of every byte is written and read as 0 and as 1, and two addresses that differ in
one address line hold different values. A pass takes several seconds.

When a pass finds bad bytes it adds them to the count and shows the first one of
that pass, in decimal:

```
LAST BAD PASS: FIRST AT 32770
WROTE 130 READ 0
```

## Before running

The test overwrites 8000h..BFFFh, so RAMTOP must be 32768 or lower: the Z80's stack
sits just under RAMTOP. That is how a ZX81, TS1000 or TS1500 starts, whatever RAM it
has. If RAMTOP has been POKEd higher, the program says so and stops; reset the
computer and load it again.

## What to expect on a TS1500

OpenSpand's RAM size is the `M` setting in its config screen, and `O` says who
answers reads of 8000h..BFFFh.

| `M` | `O` | Result |
|---|---|---|
| any | FROM TS1500 | 0 bad bytes: the TS1500's RAM answers alone |
| 32K or 48K | FROM CARD | 0 bad bytes: the card's copy and the TS1500's agree |
| 16K | FROM CARD | 0 bad bytes on the TS1500 tried, though the card drives its ROM against the RAM at 8000h..9FFFh |

With `M` 16K and `O` FROM CARD the card maps A000h..BFFFh onto its own 2000h..3FFFh,
so with the `8` line set to 8K RAM the test also overwrites that RAM.

The last row was a surprise: the TS1500's RAM overpowers the card's output in time
for the Z80. So this test does not show whether `O` is set right. A listening card
does (`firmware/bustest`): with the card driving, a read is steady from its first
sample.

On a ZX81 or TS1000 with `O` FROM CARD, 32K or 48K gives 0 bad bytes and 16K fails
at 8000h..9FFFh, as it should: there is no RAM there, only the ROM again. (Not run.)

## Checked

- **In a Z80 model** (the machine code alone): 0 bad bytes on good RAM; a data bit
  stuck low or high, one bad byte, an address line stuck in the RAM and a ROM
  ANDed into every read are all reported.
- **In ZEsarUX** (ZX81 with 16K at 8000h): the program loads and runs itself, counts
  passes with 0 bad bytes, refuses to run with RAMTOP above 32768, and shows the bad
  byte lines when the compare is patched to fail.
- **On a TS1500** (v0.2 card, hdmi-11, `M` 16K, `O` FROM TS1500, 2026-12-11): 0 bad
  bytes. A listening card caught 619 of the test's reads on the bus, all with the
  right byte and the card not driving. With `O` FROM CARD, still 16K: 0 bad bytes
  again; the listener shows the card driving its ROM at 8000h..9FFFh and losing to
  the RAM, with D6 the last line to settle. FROM CARD at 32K has not been run.

## Building

```
python3 make_memtest.py
```

It assembles `memtest.asm` with z80asm and writes `MEMTEST.P`.
