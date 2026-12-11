# Draft issue for codeberg.org/NollKollTroll/OpenSpand (not posted)

**Title:** Config ROM: `MAIN` calls `DISPLAY_1` in SLOW mode and unbalances the stack

---

In `OpenSpand_SW/src/rom/zx81rom_config.asm` (0.51.4, commit c50be4b) the main loop is

```
	ld	ix, VIDEO_1
	call	SLOW_FAST
MAIN:
	call	DISPLAY_1
	jp	MAIN
```

On a ZX81 or TS1000/TS1500 this pops more off the stack than was pushed, on the second
pass through `DISPLAY_1`. Where the Z80 goes next depends on what memory holds above the
stack, so config mode works or fails depending on what was in RAM beforehand.

## What happens

1. `ROM_START` sets SP to 7FFFh and calls `SLOW_FAST`. The NMI test succeeds (it always
   does where there is an NMI generator), so `SLOW_FAST` sets bit 7 of CDFLAG, pushes
   AF, BC, DE and HL and jumps to `DISPLAY_1`.
2. `DISPLAY_1` ends in `DISPLAY_3`, which starts the NMI generator, pops those four
   registers and returns to `MAIN`. So far this is what Sinclair's ROM does, and the
   stack is level.
3. `MAIN` now calls `DISPLAY_1` again, in SLOW mode. `DISPLAY_3` again pops four
   registers and returns, but this time nothing pushed them. HL gets the call's own
   return address (0034h), DE, BC and AF are read from 7FFFh..8004h, and `RET` takes
   its address from 8005h and 8006h.
4. Each of these calls also reloads the blank-line counter in A' and takes about ten
   lines, so the count of 31 (or 55) never reaches zero while the loop keeps running.

Sinclair's ROM calls `DISPLAY-1` from the main program only in FAST mode (PAUSE, INPUT),
where `DISPLAY-3` takes its other branch and pops nothing.

## Why it can look fine

With 16K in config mode, 8000h reads as the ROM again, so the stray `RET` reads 3Eh 1Eh
and goes to 1E3Eh in the character set. In a small ZX81 model (a Z80 emulator with the
NMI generator, INT on A6 and the forced NOP above 8000h), with RAM all zeros, it comes
out of the character set by another `RET`, to 47EDh, and runs the empty RAM as a main
program of NOPs. From there SLOW mode draws a normal screen: 193 interrupts, 62 NMIs and
6144 display bytes a frame. With other RAM contents the same model restarts at 0000h
hundreds of times a second, or draws frames with the wrong number of interrupts.

I can't say how it behaves on your own hardware. That depends on what RAM holds.

## Where I saw it

On a card of my own (RP2350B, OpenSpand_SW 0.51.4 with pin and video changes; your
config ROM unchanged) in a TS1500. A second card on the bus, only listening, recorded the
Z80's cycles:

- every byte the Z80 fetched from the config ROM was the right one;
- each pass was as in steps 1 to 3 above, with the pops reading 7FFDh..8004h and the
  `RET` reading 8005h and 8006h;
- the TS1500 moves its own 16K up to 8000h when RAMCS is held high (so that a Timex
  16K pack makes 32K), and that RAM answers reads there alongside the card. It held
  zeros, so the `RET` went to 0000h. The ROM restarted once a frame and never drew a picture: a
  black screen, no display interrupts, 11 or 12 NMIs a frame.

Earlier failures on the same machine looked different (a white or broken screen after a
while), which fits a result that depends on memory contents.

## A fix that fits in the same seven bytes

```
MAIN:
	jr	c,MAIN		// SLOW mode (SLOW_FAST comes back with carry set): the
				// NMI routine draws the screen and reads the keys
	call	DISPLAY_1	// FAST mode (no NMI generator): draw from here
	jr	MAIN
```

Bytes at 0031h: `38 FE CD A0 00 18 F9` in place of `CD A0 00 C3 31 00 FF`. Nothing
else moves.

The carry is the one `SLOW_FAST` leaves. On the SLOW path it is set by the `RLA` before
`PUSH AF`, and `DISPLAY_3` pops that AF before returning to `MAIN`. On the `NO_SLOW`
path it is clear. The NMI routine preserves AF, so the flag stays as it was while `MAIN`
waits. A test of bit 7 of CDFLAG would be plainer, but needs more room than there is
before the vector at 0038h.

## How far this is tested

- In the model, the fixed ROM gives 193 interrupts, 62 NMIs and 6144 display bytes a
  frame for every memory arrangement tried (ROM again, RAM, or both at 8000h; RAM
  zeros, FFh or random), with the stack level at 7FF3h..7FFFh.
- On the card in the TS1500: the config menu shows and takes keys, the listening card
  counts the same 193, 62 and 6144 a frame as at the K cursor, the Z80 waits at 0031h
  and never reads above 7FFFh, and nothing changed over 16,000 frames (4.5 minutes).
  Save (S) and quit (Q) both came back as they should.
- Not tested: the FAST path (a machine with no NMI generator), and 50 Hz. I have only a
  60 Hz TS1500 here.
- I changed the seven bytes in `zx81rom_config.h` by hand, and the `.asm` to match. I
  have not reassembled it with FASMW.
