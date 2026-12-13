# VDPNMI: the card's TMS9918A frame interrupt

Phase 3 of the TMS9918A emulation (`../TMS9918-PLAN.md`). On the Oliger board the
VDP's INT pin drives the Z80's /NMI: with IE set (register 1, bit 5), each frame end
pulls it low until the status register is read, and the Z80 takes an NMI on the
falling edge. The card has no wire to /NMI, so from hdmi-17 it makes the Z80 run
`CALL 0066h` by answering an opcode fetch with bytes of its own:

- at a fetch at X it answers `JR -5` (18h FBh at X, X+1), then at X-3 `CALL 0066h`,
  which pushes X as an NMI at X would; `RETN` (or `RET`) comes back to X;
- only where the card serves X-3..X+1, below 8000h, and where X starts an instruction
  (the fetch before wasn't CBh, DDh, EDh or FDh);
- while IE is set, a `HALT` fetched from the card is answered with `JR $`, so the Z80
  spins instead of halting; at the frame end it gets `JR -4` and `CALL 0066h` at X-2,
  which pushes X+1, as an NMI would wake it.

An NMI comes when a frame ends with F clear (status read since the last frame end)
and IE set, or when IE goes on while F is set. Turning IE off drops one not yet given.
The code is `tms9918_impl.h`; the fetch and read handlers in `HRT_impl.h` call it.

## On the computer

With config option 9 on (see `../vdppic`), `LOAD "VDPNMI"`. It runs in FAST mode
(the ULA's own NMIs would count too) for about four seconds, using the ROM's NMI
routine as the handler: in FAST mode it only steps A', so A' counts the NMIs.

```
TMS9918A FRAME INTERRUPT
BUSY: FRAMES 120 NMIS 120
  (THE SAME, OR ONE LESS NMI)
  COUNTS AGREE 1 (1)
HALT: NMIS 60 (60)
IE ON WITH F SET: NMIS 1 (1)
IE OFF: NMIS 0 (0)
```

- **Busy**: 120 frames of a loop reading status through DD-, CB- and ED-prefixed
  instructions. NMIs must match the frames, and the loop's count in memory must match
  its count in HL: an NMI in the middle of an instruction breaks one or the other.
- **Halt**: 60 times `HALT`, then read status. If the HALT handling is broken, the
  computer hangs here.
- **IE on with F set**: one NMI as IE goes on, none after while F stays set.
- **IE off**: none.

On a TS1000 (2K, 60 Hz) on 2026-12-13, with the card serving its RAM, all four pass:
the screen above, exactly.

## Timing: the fetch has no time to think

The first build to reach the computer, the same logic as now, blanked the screen and
never came back. Logs kept on the card (debug builds, read back with a small program
after a reset) showed it serving 18h at the right fetch, on time by its own reckoning,
yet the Z80 never ran the JR. A cycle counter on core 1 then showed why: on a watched
fetch, working out the answer took about 270 ns, and on the fetch just after the
`OUT` that turned IE on, over 290 ns, so the byte went on the bus about 500 ns after
the fetch began, when M1 had already risen and the Z80 had read an undriven bus (FFh,
RST 38h). The watched path was about 50 instructions before the drive, against about
20 for a plain fetch, and the fetch after an `OUT` starts late anyway.

So the fetch no longer decides anything. After each fetch, with the bus free, the
card works out whether the next one may become the JR (an NMI is waiting, IE is set,
nothing is under way, and the fetch before wasn't a prefix) and keeps that as a flag;
the same again when register 1 is written and when an injection's operand reads end.
On the fetch it compares the address with one stored address (an injection's next
byte, the CALL), checks for a HALT, and tests the flag: about 35 instructions before
the drive. "Where the card serves X-3..X+1" became "within one 8K block the card
serves, below 8000h", decided by a bit mask, which loses an injection only at the
three bytes either side of a block edge (the next fetch takes it).

Measured from outside with a listening card (`../vdpload`), opcode fetches settle the
same with IE on and NMIs coming as with IE off: all by about 308 ns after RD falls but
for rare ones near 350 ns, against the Z80 taking the byte about 450 ns after.

Two things this taught. A Z80 model can't find a timing fault: the model passed every
test with the slow path. And the serving card can't time itself: every build that
counted its own fetches crashed the computer, even with the fixed path, which runs
cleanly without the counting. Time it from a listening card instead.

## On the desktop

`test_vdpnmi.py` runs VDPNMI in a Z80 model (`pip install z80`) with every memory
read answered through the card's own NMI code (`../vdptest/vdpshim.so`) and the
card's ROM (ZXpand+ tomte) for the handler. The model tells opcode fetches from other
reads itself, stepping one instruction at a time. All four tests pass, also with each
fetch answered twice (as core 1 might), and it found
five bugs put in by hand: no prefix check (the counts disagree), no HALT spin (the
model halts), the CALL placed at X-3 after a HALT (it halts), no NMI when IE goes on
with F set, and an NMI at every frame end whether F was read or not.

```bash
cc -O2 -shared -fPIC -I <OpenSpand_SW> -o ../vdptest/vdpshim.so ../vdptest/vdpshim.c && python3 test_vdpnmi.py <OpenSpand_SW>
```

## Building

```bash
python3 make_vdpnmi.py
```

`HALT` is 76h, which would end the REM line, so the program writes it into place when
it starts and puts the NOP back when it ends.
