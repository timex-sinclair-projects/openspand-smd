# Config mode on the HDMI builds: debugging notes (2026-12-11)

Working notes, not committed. A handoff for a fresh look at core 1 timing.

## Symptom
- On every hdmi-* build, CONFIG shows the menu, then fails within about 30–60 s.
- The failures seen:
  - one-frame glitches (a menu row repeated down the screen);
  - the picture going white or black;
  - composite losing sync;
  - sometimes a solid red LED.
- Only a power cycle recovers it. Warm restart (RUN) from the failed state hangs.
- dvi-11 (before sound) mostly worked in config, but showed "periodic glitching".
- The normal K screen mostly survives. Overlay 3 (extra counters in the opcode-fetch path) also broke it: garbage at the lower right, and one jump to 0x0000 via `RET Z` at 0x003E in the display interrupt routine.

## Measured with the on-screen overlay (rows of 16 bits, MSB left)
| | K cursor | Config working | Config broken |
|---|---|---|---|
| `CDFLAG` | 0xC0 | 0xC0 | 0xC0 |
| `MARGIN` | 31 | 31 | 31 (flickered 31/55 once, on overlay 2) |
| Interrupts (M1 at 0038h) per second | ~11,700 | ~11,700 | ~18,700 (overlay 4) |
| NMIs per second | ~3,800 | | 7,400 (overlay 2) |
| Frame marks per second | 61 | | 580–650 |
| OUT FE per second | 122 | | 1,940 |
| Restarts (M1 at 0000h) per second | 0 | 0 | 0 |
| `D_FILE` | 0x407D | 0x4100 | 0x4100 |

When config breaks, the Z80 ends frames early (only a few rows), but sysvars and D_FILE look intact. One bad byte read seems to knock the ROM display loop into a state it never leaves.

## Ruled out
- **Core 1 code changes:** `HRT_impl.h` and the capture functions are identical between dvi-11 (`7739b01`) and hdmi-6.
- **Flash on core 1's hot path:** `loop1` is in RAM, and the ROMs are copied to RAM. The only flash calls are PIO setup, `PSG_readIO`, `PSG_setVolumeMode` and the POKE 17 tables, all rare.
- **Clock:** 208 MHz, the same as upstream.
- **RTC reads:** `hdmi-7-noclock` still failed.
- **Sound timer:** `hdmi-4-nosound` failed the same way.
- **The `delay(10)` throttle** in the config loop: no effect. Revert it before committing.

## Tried
- **hdmi-7, core 1 bus priority** (`BUSCTRL_BUS_PRIORITY_PROC1_BITS`): the K screen became clean, and config lasted longer (~44 s), but still failed.
- **hdmi-8, plus `core1_disable_systick = true`**: arduino-pico otherwise takes a SysTick exception on core 1 every 2^24 cycles. Config now goes black.

## Still unexamined
- Core 1's actual response time to MREQ/RD/M1 against the Z80's window. Nothing has been measured yet.
- Core 1 still has SIO_IRQ_BELL enabled, from arduino-pico's FIFO doorbell (needed for idleOtherCore).
- The doorbell OpenSpand claims for core 0: on RP2350 all doorbells share one IRQ per core.
- Whether the card's pin mapping (rbit address trick, control lines on GPIO32–39) is slower than upstream's.
- Vertical placement on HDMI: entering config shifts the picture down one text row, which pushes the clock row (row 23) off screen. Gone since the picture became steady (the user, 2026-12-11): closed.

## Images (`card/firmware/bringup/build/port/`, not committed)
- hdmi-6-overlay, overlay2, overlay3, overlay4: debug overlays.
- hdmi-7: bus priority.
- hdmi-7-noclock.
- hdmi-8: no SysTick on core 1.
- Sources are in the scratchpad (`dbo`, `h7`, `h7n`).

## Review, 2026-12-11 (second pass)

### What the bus needs (Z80A at 3.25 MHz, T = 307.7 ns; datasheet maximums)
| Cycle | Card must | Deadline |
|---|---|---|
| Opcode fetch (M1) | drive the byte | 35 ns before T3 rises: 341–400 ns after MREQ falls |
| Display fetch (M1, A15 high) | drive the byte for the ULA | earlier than the Z80's: the ULA latches the character and decides on the NOP during T2. Sources disagree on the edge (Rigter: latch on T2 rising, zero the bus on T2 falling). T2 falling is 220–260 ns after MREQ falls |
| Refresh half of a display fetch | drive the pattern byte (composite only) | about T4 falling |
| Memory read | drive the byte | 50 ns before T3 falls: about 480 ns after MREQ falls |
| Memory write | sample address and data | while WR is low (about 1 T) |
| IN | drive the byte | about 640 ns after IORQ falls |
| All reads | release the bus | before the next cycle's driver starts |

### What core 1 does now (hdmi-8 build, from the disassembly)
- Opcode fetch: about 22 instructions (roughly 30 cycles, 145 ns) from sampling the control lines to enabling the data outputs.
- Add 2 cycles of input synchroniser and 0–45 ns of polling jitter: 155–200 ns after MREQ falls, before the pins' rise time (2 mA, slow slew, set by upstream).
- Upstream's manual: "runs with graphical glitches and hangs often @150MHz", fine at 208 MHz. Scaled to 150 MHz the same path is 215–277 ns. That fits a real deadline of roughly 220–260 ns, the ULA's and not the Z80's (inference, not measured).
- So the margin at 208 MHz is some tens of ns: 5–20 CPU cycles. One interrupt on core 1 or a few bus stalls use it up.

### Hardware facts
- D0–D7 go straight to RP2350 pins: no series resistors, no buffer.
- ~ROMCS and ~RAMCS are tied to 5 V on the card, so the TS1500's own ROM and RAM are always off and the card answers every memory cycle.
- The port's address read costs a few cycles more than upstream's (RBIT and merge against one register read).

### Not known, needs measuring on the TS1500
- When the ULA really samples the data bus and bit 6, and when it forces the NOP.
- Which side of the TS1500's data-bus resistors the edge connector is on.
- The pins' real rise time on this bus.
- The card's real latency distribution and its worst cases, per cycle type.

## Bus timing test, 2026-12-11

`card/firmware/bustest/` is the measuring tool for the unknowns above: a minimal memory
server on core 1, two PIO samplers that record every bus cycle, and USB serial. Its
README has the commands. Built, not yet run on a card.

Plan, in order:
1. `run`, then `stat`: does the TS1500 start, and is every display line 207 T-states?
2. `sweep rd 0` and `sweep m1 0`: the card's response time for each class of cycle.
3. `run 0 b` with growing `b`: how late a display byte may be before lines change length.
   `run a 0`: the same for ordinary opcode fetches.
4. `fill`: the same again on a screen full of characters.
5. Then add what OpenSpand adds, one at a time (DVI output first), and repeat.

Reasoning to test, not yet measured: with ~ROMCS high the card supplies the pattern byte
itself, so the ULA needs only bit 6 of a display byte, to decide between forcing a NOP and
letting a HALT through. A late bit 6 makes a row one character too long or too short,
which changes the line's length: the test's `line_bad` counts exactly that.

## Measured on the TS1500, 2026-12-11

Card v0.2 in the TS1500, bus test firmware (no HDMI output), 208 MHz, data pins 2 mA slow
slew. Times are from RD falling at the card, in steps of 4.8 ns. MREQ falls about 10 ns
before RD.

### The bus
- The clock on the edge connector is inverted: the Z80's rising edges are falling edges
  there. The TS1500's clock runs 0.9% fast: a display line (207 T-states) is 13125 cycles
  of 208 MHz, not 13248, steady to 7 cycles.
- An opcode fetch, in the Z80's own terms: T2 rises at about 100 ns, T2 falls at about
  250 ns, T3 rises at about 406 ns, and MREQ and RD rise at about 447 ns.
- M1 falls about 155 ns before MREQ.
- The card never sees the ULA's forced NOP: its pins hold the character code all through a
  display fetch. So the edge connector is on the memory side of the data-bus resistors.
- Before the card drives, the bus holds the last byte driven (the pattern byte from the
  refresh before: 00 on a blank screen).
- After reset the ZX81 takes 207 frames (3.5 s) to build its screen, 4 characters a frame.

### The card (minimal server, about 12 instructions from poll to drive)
- A byte starts to appear at about 115 ns and is complete by 173 ns in every one of about
  7 million read cycles sampled; display bytes by 159 ns.
- Two minutes on a screen full of characters: 46 million reads sampled, none still
  changing at 192 ns; 7200 frames with the same counts of display bytes, row ends and
  jumps; every line the same length.

### The deadlines (found by making the card late on purpose)
| Byte | Still works arriving at | Marginal | Fails |
|---|---|---|---|
| Row-end HALT, blank screen (bit 6 must rise) | 250-274 ns | 260-298 ns | 279-317 ns |
| Characters, full screen (bit 6 must fall) | lag 7: as above | lag 8 | lag 10: characters run as code |
| Ordinary opcode fetch | about 340-370 ns (lag 12) | | about 370-400 ns (lag 14) |

The first row was measured by a sweep at each lag. The others are scaled from the lag
(about 3.6 steps a loop) and are approximate.

- **The display deadline is about 275 ns after RD falls**: some 25 ns after the middle of
  T2, and about 100 ns before the Z80's own. It is the ULA deciding on bit 6. Rigter's
  "latch on T2 rising" can't be right for this machine: at T2 rising (100 ns) the card has
  never yet driven the bus, and the display is perfect.
- A late bit 6 on a character makes the Z80 run the character as an opcode. At lag 10 the
  test counted 1.8 million opcode fetches from RAM in 4 s. This is config mode's failure,
  made on demand.
- A blank screen forgives lateness, because the bus already holds 00 from the refresh
  before. Only the row-end HALT is at risk there. A text screen puts every character at
  risk. That is why the K cursor survives and config mode doesn't.
- The minimal server has about 100 ns to spare (21 cycles). OpenSpand's loop is about 10
  instructions longer, and its margin hasn't been measured yet.

### Seen in passing, not explained
- Each `run` shows 4 to 9 opcode fetches at 0000h before the first frame, and once 387
  fetches from RAM. The card has 1 uF on Z80_RST, so driving the line high to end reset
  gives the Z80 a slow edge, which it is known to handle badly. Unproven. It may bear on
  the warm-restart hang.

### Starting on M1 (`mode m1`), same day
The second server looks the byte up when M1 falls and puts it in the output register
while the pins are still inputs. It repeats the lookup until two readings of the address
agree, then waits for MREQ and only turns the outputs on: 6 instructions. After that it
reads the address once more and answers again if it had changed.

| Opcode and display fetches | From MREQ | From M1 |
|---|---|---|
| Byte starts to appear | about 115 ns | about 62 ns |
| Complete in every cycle sampled | 159-173 ns | 106-115 ns |
| To spare before 275 ns | about 100 ns | about 165 ns |

- Three minutes on a screen full of characters: 60 million fetches sampled, all complete
  by 125 ns (all but one in 2.8 million by 106 ns); 10,000 frames with unchanged counts.
- The address was never found unsettled (`addr_late=0` in about 100 million fetches).
- The deadline measured the same with this server: fine with bytes complete by 274 ns,
  broken at 298 ns.
- Of the 106 ns, some 40 ns is the spread between the first and last cycle, part of it
  the 2 mA slow-slew pins. `drive` and `slew` can test that; not tried.
- Memory reads that aren't opcode fetches still start on MREQ and RD: complete by 188 ns
  against a deadline near 480 ns.

### With the HDMI output running (`soak`), same day
The bus test now carries the port's HDMI driver (`dvi.c`: `dvi_impl.h` with the fewest
changes), fed with pattern bytes by core 1 as in OpenSpand, at the same clocks. USB can't
run with it, so a soak restarts without USB, runs by itself and restarts to the console.
Each run: 30 s on a screen full of characters, about 14 million opcode fetches sampled,
1.15 million HDMI lines sent. "Late" is the share of fetches whose byte was still
changing at that time after RD fell.

| Server | Bus priority | Late at 115 ns | 144 ns | 173 ns | 202 ns | 231 ns and later |
|---|---|---|---|---|---|---|
| From M1 | none | 0.4% | 0 | 0 | 0 | 0 |
| From M1 | core 1 | 0 | 0 | 0 | 0 | 0 |
| From M1 | core 1 and DMA (as hdmi-7) | 0.002% | 0 | 0 | 0 | 0 |
| From MREQ | none | | all | 22% | 0.26% | 0 |
| From MREQ | core 1 | | all | 26% | 0 | 0 |
| From MREQ | core 1 and DMA | | all | 25% | 0.001% | 0 |

- The display counts and line lengths never changed in any of the six runs.
- HDMI adds at most about 30 ns to the worst case, and only when core 1 doesn't have bus
  priority. Giving the DMA priority as well (hdmi-7) is slightly worse than core 1 alone.
- This build's MREQ server is about 30 ns slower than the one measured first (complete by
  202 ns, not 173 ns): the restructured loop keeps more in registers. It shows how
  little code it takes to move the answer by tens of ns.
- With HDMI and no priority the MREQ server has about 45 ns to spare. OpenSpand's loop is
  some 10 instructions longer, about 50 ns. That would put its worst case at the deadline,
  which fits what config mode does. OpenSpand itself still hasn't been measured.
- **Correction:** an earlier version of this table called "none" the setting on main.
  Main gives priority to the DMA alone (`DMA_R | DMA_W`, 0x1100), which is worse for
  core 1 than none. Measured later the same day, on a later build of the test (so compare
  these three rows with each other, not with the table above):

  | Server | Bus priority | Late at 115 ns | 144 ns | 173 ns | 202 ns | 231 ns | 260 ns and later |
  |---|---|---|---|---|---|---|---|
  | From MREQ | none | 98% | 65% | 20% | 0.16% | 0 | 0 |
  | From MREQ | DMA alone (as on main) | 98% | 65% | 21% | 0.42% | 0.0002% (4 fetches) | 0 |
  | From MREQ | core 1 | 98% | 54% | 19% | 0 | 0 | 0 |
  | From M1 | DMA alone (as on main) | 0.54% | 1 fetch | 0 | 0 | 0 | 0 |

  So main's setting pushes the MREQ server's worst case one step later, to 231 ns, with
  the deadline near 275 ns and OpenSpand's loop longer than the test's.
- Core 1 taking the SysTick exception every 80 ms, as arduino-pico's core 1 does (`tick
  1`, handler as short as can be, no HDMI): 30 s with each server, display counts
  unchanged. Not a cause by itself; the port turns it off all the same.
- Ten minutes, M1 server, core 1 priority, HDMI on: 284 million fetches sampled, none
  late even at 115 ns; 36,649 frames with unchanged counts.

### A blink in the HDMI picture
The user saw the picture blink periodically during the soaks. The bus side was clean, and
so were the driver's counts (added for this: no FIFO underruns, no picture moves, no
blanking, longest line interrupt 15 us, ring never above 32 of 4096). The cause found is
in the frame-buffer handover, and it is in the port's `dvi_impl.h` as well:

- `dvi_drain()` runs in a low-priority interrupt. As compiled, it reads `dviShow`,
  `dviReady` and `dviDraw` once on entry and writes them back on exit.
- The line interrupt's `dvi_new_frame()` can run in between and put the ready frame on
  screen. `dvi_drain()` then chooses its next drawing buffer from the old values, can
  pick the buffer now on screen, and clears it to white.
- It needs two ZX81 frames to finish inside one HDMI frame. This TS1500 makes 60.4 frames
  a second against HDMI's 60, so that comes round every 2.4 s; in a 36 s run 26 finished
  frames were replaced before being shown.
- Fixed in `bustest/dvi.c`: the three are volatile, and the handover is done with
  interrupts off. The user confirmed the blink is gone with the fix (2026-12-11).
  A 5-minute soak with the fix: no late fetches, 18,504 frames unchanged, no underruns.
- The driver's comment says ZX81 frames come at about 59.4 Hz. On this TS1500 they come
  faster than HDMI's, so frames are dropped, not repeated.

### Ported into OpenSpand (hdmi-9), same day. Built, not yet run
`card-pins.patch` is main's patch plus four changes; the `delay(10)` in the config loop
(a guess from the trial builds) is not in it.

1. `loop1()` tests M1 first and calls `m1_cycle()` (was `mreq_m1()` and `iorq_m1()`).
   It looks the op-code up while M1 is low, puts it in the output register with the pins
   still inputs, repeats until two address readings agree, then waits for MREQ (fetch)
   or IORQ (interrupt acknowledge). On MREQ it only turns the pins to outputs, then
   reads the address once more and answers again if it moved. The rest of the fetch,
   and the display path, are as before.
2. Bus priority for core 1 alone (was the DMA alone).
3. The frame-buffer handover fix from `bustest/dvi.c`.
4. `core1_disable_systick = true`.

As compiled (arduino-pico 6.3.2, -O3): `loop1` makes no calls into flash on this path.
From the sample that sees MREQ low to the pins turning round is 7 instructions, against
6 in the test. The lookup before it is about 24 instructions (two-level memory map),
against about 12 in the test, and `loop1`'s idle pass is about 8, so M1 can be seen up
to about 65 ns late. In the worst case the lookup ends some 50 ns after MREQ falls
instead of before it. Estimated from instruction counts, not measured: byte complete by
about 135 ns after RD falls, against the 275 ns deadline.

Image: `bringup/build/port/openspand-card-hdmi-9.uf2`.

Flashed to the card in the TS1500 at the user's request (2026-12-11). The card left the
boot loader and, as expected of a DVI build, shows no USB port. **Result: config still
fails** (user, 2026-12-11): the screen goes black, as on hdmi-8. So the op-code lookup
starting late was not the whole cause, or not the cause.

What that leaves:
- The bus test never reproduced the failure, with either server, at any bus priority,
  on a full text screen with HDMI running. Its slow server was never late enough to
  matter. So "a late op-code byte breaks config" was an inference that the hdmi-9
  result does not support.
- The user reports config has stayed up on this TS1500 and this card on an older build.
  So it is not the machine or the card.
- The failure is something OpenSpand does in config mode that the bus test doesn't.
  Reading the code has not shown what. Core 0 writes the menu and clock straight into
  display memory while the Z80 shows it, and the Z80 runs the config ROM.

Next measurement: both cards on the expansion bus (the user confirmed two slots). One
runs hdmi-9. The other runs the bus test's listening image
(`bustest/build/openspand_bustest_listen.uf2`), follows the Z80 without driving anything,
and keeps a trace of the read cycles up to the first frame that goes wrong. Its `sweep`
and `mon` also time OpenSpand's own answers, which nothing has measured yet.

Built the same day; checked only off the card: both images build without warnings, the
follower runs from RAM and stores only to its own counters, the decoder passes its
self-test and reads a synthetic trace. **The trace's state machines and DMA ring have
not run on hardware.** The first step with two cards is therefore a trace of the K
screen, checked against the ROM, before trusting a trace of the failure.

Flashed to the second card, off the bus, at the user's request (2026-12-11):
- The first build hung at the first freeze. Cause: RP2350-E5. Aborting a DMA channel can
  trigger the channel it chains to, which restarted the first, and the SDK's abort then
  waits for ever. Fixed by clearing all four channels' enable bits before one abort.
- With the fix, off the bus: `run` is refused; `arm`, `trig`, `dump` and the stall
  trigger work; the two streams end in step (`end=1 data_end=2`); `mon` reports no read
  cycles, as it should with nothing on the pins.
- Still unproven until it is on the bus: the samples' timing and the ring wrapping.

### Two cards on the bus, 2026-12-11: hdmi-9 at the K cursor
The TS1500 boots with both cards in. The listener's follower gives the counts the bus
test's own servers gave: 193 interrupts, 6144 display bytes, 193 row ends and 169 jumps
a frame, lines of 13125 cycles (13120 to 13131).

The trace works: the ring wraps, the two streams stay in step, no record's two address
readings disagree, and the cycles read as the ROM's interrupt routine at 0038h byte for
byte with the right T-states (207 from one interrupt to the next, 388 times running).

**OpenSpand's own answers, measured at last** (hdmi-9, K screen, `sweep rd 0`, about
390,000 read cycles; the byte is steady from):

| Cycle | Steady from | Deadline |
|---|---|---|
| Opcode fetch below 8000h | 135 ns after RD falls | about 370 ns |
| Display byte | 154 ns | about 275 ns |
| Memory read | 250 ns | about 480 ns |
| I/O read (keyboard) | 365 ns | about 640 ns after IORQ |

So hdmi-9 has about 120 ns in hand on display bytes, close to the estimate (135 ns).
In the K trace no opcode fetch was still changing at 260 ns (19,925 fetches).
Seen in passing: 26,201 opcode fetches from 4000h..BFFFh and 2 restarts, all before the
first frame, while the cards started.

Things to watch with two cards on the bus: each card ties ROMCS and RAMCS to 5 V (fine)
and each has 1 uF on RESET, so the reset edge is slower than with one card.

### Config mode fails with the listener watching: the cause, same day

hdmi-9 in the TS1500, listening card beside it. The K screen ran 25,719 frames with no
frame's counts changing. On entering config the listener logged two changed frames and
then a steady state that lasted until power off:

- frame 25720: 617 display bytes, 20 interrupts (the K screen cut short by the reset);
- frame 25721 and every one after: no interrupts, no display bytes, 11 or 12 NMIs, and
  one op-code fetch at 0000h a frame (14,441 of them in 14,440 frames).

So this time config never drew a frame. The screen is black because the Z80 never gets
to the picture. (The watcher script missed the moment itself: it waited for the counts to
settle, and the count of fetches at 0000h never stops rising. The trace below is of the
state afterwards, taken by hand; that state repeats exactly, so nothing was lost.)

**The trace** (24,576 cycles, 23 trips through 0000h, all the same). Every one of the
15,390 op-code fetches and 6,929 operand reads below 2000h is the config ROM's own byte,
steady at the first sample. The card serves the ROM correctly. The program is the fault:

1. `ROM_START` sets SP to 7FFFh and calls `SLOW_FAST`, which turns the NMI generator on,
   sees an NMI arrive (it always does on a ZX81 or TS1500), sets SLOW mode, pushes AF, BC,
   DE and HL and jumps to `DISPLAY_1`.
2. `DISPLAY_3` turns the NMI generator on, pops those four and returns to `MAIN`. The
   stack is level and SLOW mode is running, as in Sinclair's ROM.
3. `MAIN` was `call DISPLAY_1 / jp MAIN`. In SLOW mode that is wrong: `DISPLAY_1` ends
   in `DISPLAY_3`, which pops four registers and returns, and nothing pushed them. It
   pops the call's own return address into HL, then reads 7FFFh to 8004h as DE, BC and AF
   and returns to whatever 8005h and 8006h hold.
4. Each call also reloads the blank-line counter, and takes about ten lines, so the count
   of 31 never runs out and the NMI routine never starts the picture.

Sinclair's ROM only calls `DISPLAY-1` from the main program in FAST mode (PAUSE, INPUT),
where `DISPLAY-3` takes its other branch and pops nothing.

**Where it lands depends on memory above the stack.** In config mode the card has 16K of
RAM and answers 8000h..BFFFh with the ROM again (D3 FD 31 FF 7F 3E 1E at 8000h..8006h).
In the trace those seven reads show the ROM's bytes at 260 ns and 01 00 00 1E 01 00 00
at 395 ns: something else is on the bus there, pulling bits low, and what it holds is a
stack frame the NMI routine pushed with SP at 8007h (return address 0000h, AF, BC, DE
011Ch). The card ignores writes there, and the listening card cannot drive, so it is the
TS1500: it stores writes to 8000h and answers reads. This is by design: with RAMCS held
high the TS1500 moves its own 16K up to 8000h, so that a Timex 16K pack makes 32K. It
was a known nuisance with other packs, the Memotech 32K above all (documented on
timexsinclair.com). With 00 00 at 8005h the return goes to 0000h, the ROM
starts again, and round it goes, once a frame.

**A model agrees** (`bustest/tools/cfgsim.py`: a Z80 emulator with the NMI generator,
the INT line on address bit 6 and the forced NOP above 8000h; 2 s of Z80 time each):

| Above 8000h | RAM at the start | Unfixed ROM | Fixed ROM |
|---|---|---|---|
| ROM again (ZX81, TS1000) | zeros | 193 interrupts, 62 NMIs, 6144 bytes a frame, with the Z80 running RAM as its main program | 193, 62, 6144 |
| ROM again | random, 3 tries | restarts 491 a second; 320 a second; a wrong picture (251 or 255 interrupts a frame) | 193, 62, 6144 |
| ROM AND a RAM (this TS1500) | zeros | restarts 669 a second, no interrupts, 5 or 6 NMIs a scan | 193, 62, 6144 |
| ROM AND a RAM | FFh; random, 3 tries | 255 interrupts and no NMIs; one try stops scanning | 193, 62, 6144 |
| RAM | zeros; FFh; random | restarts; restarts; assorted wrong pictures | 193, 62, 6144 |

The third row is what the trace shows (no interrupts, 11 or 12 NMIs a frame, two keyboard
scans to a restart). The first row is how the ROM can work at all: on a ZX81 map with
empty RAM the stray return goes by way of the character set (1E3Eh, `RET P`) into empty
RAM, which then serves as a main program of NOPs. The other rows look like the earlier
failures (thousands of extra interrupts a second, no restarts). So config mode has depended on
what memory happened to hold, which is why it worked on some builds and days and not
others, and why no timing change cured it.

**The fix** is seven bytes at 0031h, the room `MAIN` already had:

```
MAIN:   jr   c,MAIN        ; 38 FE     SLOW mode: SLOW_FAST comes back with carry set;
                           ;           the NMI routine draws the screen, so wait here
        call DISPLAY_1     ; CD A0 00  FAST mode (no NMI generator): draw from here
        jr   MAIN          ; 18 F9
```

The carry is the one `SLOW_FAST` leaves: set on the SLOW path (it is in the AF that
`DISPLAY_3` pops), clear on the FAST path. The NMI routine keeps AF, so it stays set.
With this the config screen is an ordinary SLOW-mode screen with an idle main program:
the same 193 interrupts, 62 NMIs and 6144 display bytes a frame as the K screen, stack
level at 7FF3h..7FFFh, in every row of the table.

`card-pins.patch` now carries it (both `zx81rom_config.h` and the `.asm`; 20 files).
Built as `openspand-card-hdmi-10.uf2`, which differs from hdmi-9 in exactly those seven
bytes. (Run on the card: see below.) The `.h` was edited by hand, not reassembled: FASMW
is not on this Mac. The header's 8192 bytes are the ones the model ran.

Upstream has the same `MAIN` (0.51.4, and before its "config more stable" commit
374a4b4 too), so this is worth reporting there.

### hdmi-10 flashed, same day. No clean run yet

Loaded and verified with the TS1500 left powered and the listener running. What the
listener saw afterwards, with nobody having said what was done at the keyboard:

- while the card was in BOOTSEL, the Z80 ran on an undriven bus (millions of fetches);
- then 97 frames of 193 interrupts and no display bytes;
- then 566 frames (9.4 s) of 255 interrupts, no NMIs and 2390 display bytes, one line a
  frame about 4 T short;
- then no frames: the Z80 is halted at 0001h (24,576 halted fetches in a row), the card
  still answering with the ROM's byte.

No op-code fetch at 0000h was counted after the flash, so the Z80 does not seem to have
had a clean reset when the new firmware started: this run says nothing about the fix.
It needs a power cycle to the K cursor first.

### hdmi-10 in config mode, same day: the fix holds on the bus

After a power cycle to the K cursor (193 interrupts, 62 NMIs, 6144 display bytes a
frame), trace armed, then config entered. The listener logged exactly three changes:

- one frame cut short at 133 interrupts (the reset);
- 15 frames of 193 interrupts and no display bytes (the ROM's 25 empty lines, while the
  firmware waits its 200 ms);
- then 193 interrupts, 62 NMIs, 6144 display bytes, 193 row ends and 169 jumps, the
  K screen's counts, with no further change for the 1,700 frames (28 s) watched before a
  second trace was taken.

The second trace (24,576 cycles of the running config screen): all 9,607 fetches and
reads below 2000h are the fixed ROM's bytes, none still changing at 260 ns; the Z80
waits at 0031h (`jr c,MAIN`, 1,576 fetches), never reaches the `call`, never reads
8000h..BFFFh, and the stack stays within 7FF1h..7FFEh; 402 lines of 207 T-states.
That is what the model gave for the fixed ROM.

Seen in passing: at entry the Z80 fetched 0000h three times running, each cut off after
one instruction. The reset line leaves low slowly with a 1 uF capacitor on each of two
cards. Harmless here.

By eye, same session: the menu shows on HDMI and takes keys.

Soak: the config screen then ran 16,219 frames (4.5 minutes) with no frame's counts
changing, until a reset from the keyboard (S, save), which came back to the same counts
after one cut frame and 15 empty ones.

Quit (Q), with the trace armed: one frame cut short at 49 interrupts, a pause with no
frames (the stall trigger fired; the trace is the ZX81 ROM's RAM fill at 03D0h..03D5h,
so BASIC was starting), then 193 interrupts, 62 NMIs and 6144 display bytes again. The
warm restart that used to hang with the red LED on came back by itself this time. One
try only. The listener counted no fetch at 0000h for this reset, though one must have
happened: its restart count can miss a reset.

### A config option for the TS1500's own RAM, same day

The firmware drove the bus on every memory read, with no way to leave a region alone.
hdmi-11 adds `memDrive[8]`, the data pins to drive for each 8K block, and a saved
setting `ts1500Ram` in the one spare byte of the persistent variables (so the saved
layout is unchanged, and anything but 1 reads as off). With it on, `rom_ram_set` points
blocks 4 and 5 at `zx81Mem` for every RAM size, so writes are still copied, and sets
their drive mask to 0. Menu line `O:`.

In the op-code path the mask is looked up with the op-code, before MREQ falls: from the
MREQ sample to the output enable is still 7 instructions, as in hdmi-9. A memory read
gains one table load.

To check on the TS1500, with the listener: with RAM size 16K and the option on, a byte
POKEd at 8000h should PEEK back unchanged; reads of 8000h..BFFFh should be steady at
the first sample. (I also wrote here that with the option off the card's ROM would be
ANDed in, so 170 would read as 130. That was wrong: see the memory test below.)

RAMTOP is no test, though I first asked for it: no ZX81, TS1000 or TS1500 ROM looks
for RAM above 7FFFh (the user), so it reported 32768 with the option on, as it would
with any RAM size. To use more, POKE the new RAMTOP (16388 and 16389) and NEW. That is
a test in itself: the Z80's stack then sits just under RAMTOP, in the TS1500's RAM.

Fetch sweep on hdmi-11 at the K cursor, option off (hdmi-9 in brackets): op-code fetch
steady from 154 ns (135), display byte 154 (154), memory read 250 (250), keyboard read
365 (365). The sweep steps in 19 ns.

On the TS1500 with hdmi-11, RAM size 16K and the option on: `POKE 32768,170` then
`PRINT PEEK 32768` gives 170 (the user), and with 85 POKEd and a BASIC loop PEEKing the
address, the listener's traces show the read of 8000h as 00 at 260 ns after RD and 55h
at 395 ns. So the card is off the bus there and the byte is the TS1500's own, arriving
some time after 260 ns (the Z80 takes it at about 480 ns). With the card driving, the
first sample showed the card's byte and the second something else (the TS1500's
byte, as the memory test below shows; I first took it for the AND of the two).

The upper 8K is a separate block: `POKE 49151,170` then `PRINT PEEK 49151` also gives
170 (the user; no trace). With 16K set and the card driving, that address is the ROM
mirror's last byte, 00, and would read 0. Two addresses and two values in all; no
memory test over the 16K, and the option-off case on hdmi-11 has only the K-screen
counts and the fetch sweep.

Then RAMTOP at 49152 (`POKE 16388,0`, `POKE 16389,192`, `NEW`): the K cursor comes back
(the user) and the listener counts 193 INT / 62 NMI / 6144 as before. Three traces at
the K cursor: about 1,080 memory reads each at BFF0h..BFFEh, the Z80's stack, and none
anywhere else in 8000h..BFFFh. In most the first sample (260 ns) is whatever the bus
held before and the second (395 ns) is the byte, as at 8000h. All 390 returns in the
traces (366 of them the NMI routine's RET at 006Eh) went to the address read from the
stack. So the machine runs with its stack in the TS1500's RAM and the card off the bus
for it.

### Memory test over 8000h..BFFFh, same day

`firmware/memtest/MEMTEST.P` fills all 16,384 bytes with (address high byte XOR low
byte), reads them back, and repeats with every bit flipped; it runs pass after pass in
SLOW mode. On the TS1500 with hdmi-11, RAM size 16K and the option on, loaded from
the card's SD after a power cycle: 0 bad bytes after a few passes (the user). Six
listener traces taken while it ran caught 619 of its reads, at A00Dh..A28Eh, half of
them in each round. Every one shows the test's byte at the second sample (395 ns), and
in 571 the first sample (260 ns) is something else: the TS1500's RAM alone, as before.

**The same test with the option off (16K): also 0 bad bytes, and not an AND.** I
expected thousands of bad bytes, taking the bus for the AND of the card's ROM mirror
and the TS1500's RAM. The user ran it: no bad bytes. 26 traces while it ran:

- A000h..BFFFh, 2,497 reads: the test's byte at both samples, every time. The card
  drives it. With 16K set, block 5 mirrors block 1, and the 8K RAM at 2000h is on
  (the menu's `8` line, the user), so that is card RAM and the card's copy and the
  TS1500's agree. The test was writing the card's 2000h..3FFFh as it went.
- 8000h..9FFFh, 928 reads: the card drives its ROM byte (the ZXpand+ ROM) against the
  TS1500's RAM. At 260 ns the bus mostly shows the ROM byte. At 395 ns it shows the
  RAM's byte in 661 reads, ones and zeros alike (ROM 00h against C3h written reads
  83h, ROM FBh against 3Ch reads 3Ch). In the other 267 only D6 (twice D5) is still
  low where the ROM has 0 and the RAM 1. The Z80 samples about 85 ns later and the
  test counts no bad byte, so D6 gets there too, by a margin not measured.

So the TS1500's RAM overpowers the card on this bus; it is a fight the RAM wins late,
not an AND. The failed config trace does not say otherwise: none of its 207 reads at
8000h..8006h has a 1 where the ROM has 0, but the RAM held 00h or 01h in most of them,
which fits either reading. That is also why 16K worked on a TS1500 before hdmi-11. The
option still earns its place: with it on there is no fight, and the byte is on the bus
without the card's ROM byte first.

MEMTEST cannot tell the option on from off on this machine. The listener can: first
sample equal to the last means the card is driving.

Not yet run: the option off at 32K, which should pass with the card driving all of it.

### The card finds a TS1500 by itself: hdmi-12, then hdmi-13

The `O` setting was manual and a wrong one is silent, so the card now finds out at
power-on. It cannot start a bus cycle, but it serves the ROM, so for a moment it
serves a probe instead (`firmware/ts1500probe/probe.asm`, 57 bytes of Z80 code): with
the card silent at 8000h..BFFFh, write 55h and AAh to one byte in each 8K block and
read them back, put the old byte back, and leave the answer at 4000h and A5h at 4001h,
which are the card's RAM. `ts1500_detect()` runs it from `setup()` between two resets
of the Z80 and keeps the answer in `ts1500Found` (bit 0: 8000h..9FFFh, bit 1:
A000h..BFFFh). No answer in 100 ms counts as no RAM. It adds about 0.1 s to power-on,
the RESET debounce.

The saved byte now means 0 CARD, 1 TS1500, anything else AUTO, so a card never set up
is on AUTO; card 2 has 0 saved from the control run and needs `O` pressed. The menu
shows `AUTO (TS1500)`, `AUTO (CARD)` or `AUTO (PART)`. The setting and the answer are
applied per block at the end of `rom_ram_set`.

Checked before flashing: the probe in a Z80 model (`test_probe.py`): RAM in both
blocks, in one, in neither, a bus that always reads 00h, FFh, 55h, AAh or 7Eh, and an
NMI before the probe's first OUT. The bus loop's 3,903 instructions are the same as
hdmi-11's, so fetch timing is unchanged.

To check on the machines: a TS1500 should show `AUTO (TS1500)` and MEMTEST's reads
should have the card off the bus; a TS1000 should show `AUTO (CARD)` and still have
its RAM at 32K when `M` is 32K.

**hdmi-12 on the TS1500: wrong answer, my bug.** The menu showed `AUTO (PART)`.
The probe's bytes were a `const` array, which the linker put in flash (10026FDCh).
Core 1 reads it while answering the Z80, and a first read from flash misses the XIP
cache (8-byte lines) and takes too long: the Z80 got the byte of the cycle before. A
capture of the probe shows it: wrong bytes at 0004h, 000Ch, 0018h, 001Ch, 0024h, 002Dh
and 0034h, each the first touch of a cache line (the array starts 4 bytes into one), so
the Z80 ran other code than the probe (it never loaded HL for the first test). Upstream
copies its ROMs to RAM for this reason. hdmi-13 keeps the probe in RAM (200059B8h); the
bus loop is still instruction for instruction hdmi-11's.

In that same capture the Z80 was reset again part way through and ran the probe a
second time, now from a warm cache, with every byte right: 8000h read back 55h then
AAh, A000h the same, each 00h at the first sample and the byte at the second (the
TS1500's RAM alone), then `SET 0,C`, `SET 1,C` and the two writes to 4000h. So the
probe itself does on the real machine what it did in the model.

Catching the probe took three tries. A capture set off by the first fetch at 0000h
fires early whenever the Z80 runs before the card is ready: at power-on, and after RUN
(the Z80 walks an undriven bus, all 00h, round to 0000h; NMIs do not stop it). Holding
the card's RESET while switching on keeps the Z80 stopped until the card waits in
`ts1500_detect()`, and the first fetch after letting go is the probe.

Also seen: on USB power alone, with the TS1500 off, the card goes back to BOOTSEL
about 2 s after starting. The only way there is the CONFIG-held check at start-up, so
CONFIG reads as pressed then. Not looked into; the card runs normally on the TS1500's
power.

**hdmi-13 on the TS1500: `AUTO (TS1500)`.** Power-on with RESET held, then the menu's
`O` line pressed round to AUTO reads `AUTO (TS1500)` (the user). With AUTO in effect
and MEMTEST running (RAM size 16K), six traces caught 618 of its reads at
8000h..9FFFh and 619 at A000h..BFFFh: all the test's byte at the second sample, and the
first sample different in 573 and 567 of them. That is the card off the bus in both
halves; with `FROM CARD` the upper half was the same at both samples every time.

There is no byte-for-byte capture of hdmi-13's probe. The capture shows it in its end
loop for the whole buffer (11,264 turns), then eleven fetches at 0000h a cycle or two
apart (the slow RESET edge) and the ROM. The listener's software missed the probe's
first fetch after the power-up, fired on the second reset instead, and by then the
probe had scrolled out of the 24,576-cycle buffer.

**hdmi-13 on the TS1000: `AUTO (CARD)`** (the user, 2026-12-12). The same card moved
to the TS1000, `O` pressed round to AUTO. So the probe says no where there is no RAM
at 32-48K and yes where there is, on the two machines in hand. No bus capture was
taken on the TS1000.

### Next
1. Tell upstream about `MAIN`.
2. The warm restart out of config came back cleanly once; try it a few more times.
   (The HDMI picture one text row off in config is closed: it went away once the
   picture was steady, the user says.)
3. SNDTEST on the card (2026-12-11, dual AY): choices 1 and 2 are two different notes,
   so sound chip 1 works. Still to hear: choice 3, and the beeper in a Lambda mode.
4. The TS1500 option (above): measure when D6 settles at 8000h..9FFFh with the option
   off, run MEMTEST with the option off at 32K, and load a program that uses RAM
   above 8000h.
