# VSYNCTEST: keyboard reads and OUTs in a tight loop

Does a ZX81 program that reads the keyboard port and then OUTs on every pass of a tight
FAST-mode loop upset the card? ZX81 sound routines do this: an `IN` from port FEh starts
VSYNC (the ULA's sync pulse, and the speaker's click) and any `OUT` ends it.

It did. On the card, each keyboard read with the NMI generator off starts VSYNC
(`iorq_rd`) and the next `OUT` ends it (`iorq_wr`), putting a frame mark in the DVI ring.
Core 0's `dvi_drain()` drops a mark with no picture before it, but it cleared the
9,600-byte frame buffer for each one. At tens of thousands of marks a second that kept
core 0 in the drain IRQ. `loop()` never ran to feed the 5-second watchdog, the card
rebooted, and its boot reset the computer. The fix in `../card-pins.patch` skips the
clear when nothing has been drawn since the buffer was last cleared to the same border.

## The programs

Copy both to the microSD. Each runs by itself once loaded, prints its settings, runs
in FAST mode for about 22 s on a TS1000, then goes back to SLOW and prints DONE.

- `LOAD "VSYNCTST"`: mode 0. Each pass is `IN A,(C)` with BC = 7FFEh (the keyboard),
  then `OUT (FFh),A`. That is about 47,000 passes a second (69 T-states each).
- `LOAD "VSYNCCTL"`: mode 1, the control. The same loop, but the `IN` reads port FFh,
  which isn't the keyboard, so nothing starts VSYNC.

The bytes at the start of line 10's REM can be POKEd before `RUN`:

| Address | Default | Meaning |
|---|---|---|
| 16514 | 0 or 1 | mode, as above |
| 16515 | 0 | extra delay loops per pass (13 T-states each), to slow the loop down |
| 16516 | 16 | how many times 65,536 passes |

USR is called from the ROM's calculator, so the code keeps IX, A' and the alternate
set (HL' is the calculator's pointer). It was checked in the Z80 model: 65,536 `IN`s
and `OUT`s a round, those registers given back.

## Result, 2026-12-13 (TS1000, a listening card on the bus)

| Firmware | Program | Result |
|---|---|---|
| hdmi-17 | VSYNCTST | restarted. The listener counted 234,378 VSYNCs in FAST mode, about 4.98 s at 47,100 a second: the watchdog's 5 s. The trace ends with the Z80 taking RST 38h every 11 T-states on a floating bus (the card had stopped answering), then RESET and a fetch from 0000h |
| hdmi-17 | VSYNCCTL | DONE, no restart |
| hdmi-17 with the fix | VSYNCTST | DONE, no restart. 1,048,578 VSYNCs in FAST mode (every pass, plus the ROM's two), then the display at 6,144 bytes a frame again |

The fix was flashed on hdmi-17 (the TMS9918A work) so that it was the only change. The
patch on `main` has the same change on hdmi-13.

## Building

```bash
python3 make_vsynctest.py      # VSYNCTST.P and VSYNCCTL.P; needs z80asm
```
