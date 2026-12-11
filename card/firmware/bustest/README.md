# Bus timing test

Test firmware for the OpenSpand Card **v0.2** in a TS1000 or TS1500. It isn't OpenSpand:
it serves the ZX81 ROM and 16K of RAM with the smallest bus loop that works, and
measures how the bus behaves, so that OpenSpand's bus loop can be rebuilt on numbers. It
needs only the Pico SDK.

**Status: run on a v0.2 card in a TS1500 (2026-12-11). Results are in `../CONFIG-DEBUG-NOTES.md`.**

It makes a picture on HDMI only during a `soak`, which runs OpenSpand's HDMI driver
(`dvi.c`) to load the bus as OpenSpand does. A filled screen's top row names the run. Otherwise the computer's own video output
shows the picture, and the console reports whether the display is steady. It keeps USB, so it can be driven and reflashed
from the Mac while the card is in the computer: send `boot`, then `picotool load -v -x`.
(`picotool load -f` left the card unreachable for some minutes.)

Wait 4 s after `run` before judging the display: the ZX81 takes 3.5 s to build its screen.

## What it measures

Core 1 answers memory cycles (`server.c`), with either of two servers: one starts an
opcode fetch when MREQ falls, as OpenSpand does, and one when M1 falls. Two PIO state machines watch every bus cycle
and cost core 1 nothing. One waits for an edge on a control line and samples GPIO16-47 at
once and again after a delay. It tells the other, which samples GPIO0-31 at once, after
the same delay, and at a fixed reference time when the card's answer is certainly out.
Thousands of cycles at each delay give, for each class of cycle, how often each line was
high at that moment: an equivalent-time picture of the bus at 4.8 ns a step.

| Class | Cycle |
|---|---|
| `opcode` | opcode fetch below 8000h |
| `df_space`, `df_char` | display byte: opcode fetch from 8000h up, bit 6 clear (0, or not 0) |
| `df_ctrl` | the HALT that ends a display row: bit 6 set |
| `halted` | opcode fetch while HALT is low |
| `mem`, `io` | memory read or write; I/O or interrupt acknowledge |

The sweep gives the card's response time, worst case included. The bus's deadlines come
from making the card late on purpose: `run a b` adds `a` loops before each opcode byte
below 8000h and `b` before each display byte, and `stat` shows when the display breaks.
A sweep of the same build turns loops into nanoseconds.

## Console

`screen /dev/cu.usbmodem* 115200`, or `tools/bustest.py cmd <command>`.

| Command | Does |
|---|---|
| `run [a] [b]` | reset the ZX81 and serve it; `a` and `b` as above |
| `zero` | clear `stat`'s counts |
| `stop` | hold the ZX81 in reset and stop driving the bus |
| `stat` | frames; interrupts in the last frame and how many frames differed from the one before; display lines more than 40 cycles off the usual length (207 T-states, about 13100 cycles at 208 MHz), with the usual, shortest and longest; restarts; opcode fetches from RAM. `DISPLAY`: display bytes, row ends and address jumps in the last frame (6144, 193 and 193 at the K cursor), and how many frames changed any of them |
| `sweep line level from to step ref blocks` | sample at each delay after `line` goes to `level` |
| `mon d ref s` | for `s` seconds, count reads whose data still changed after delay `d` |
| `soak s h p f d r t` | restart without USB and run for `s` seconds with the HDMI output on (`h` 1), bus priority register `p` (hex: 10 core 1, 1110 core 1 and DMA) and a filled screen (`f` 1), counting opcode fetches still changing at 8 delays from `d` in steps of `t`; then restart to the console |
| `last` | the last soak's result, with the HDMI driver's counts (`DVI`: frames shown, repeated and replaced, picture moves, FIFO underruns) |
| `fill [hex]` | fill the screen with one character, or a mix of all 64: the busiest display |
| `mode m1`, `mode mreq` | for the next `run`: start opcode fetches when M1 falls, or when MREQ does as OpenSpand does (the default) |
| `tick 0/1` | for the next `run`: core 1 takes the SysTick exception every 80 ms, as arduino-pico's core 1 does unless `core1_disable_systick` is set |
| `drive mA`, `slew 0/1` | data pin drive and slew for the next `run` (upstream: 2 mA, slow) |
| `prio 0/1` | core 1 bus priority |
| `peek hex n` | show served memory, e.g. `peek 400c 2` for `D_FILE` |
| `arm [mask] [y] [osr]` | start the trace (below) afresh; freeze it at the first trigger in `mask` (hex: 1 a frame's counts changed, 2 an odd line length, 4 restart, 8 opcode fetch from RAM, 20 no frames for 250 ms; default 27) |
| `trig` | freeze the trace now |
| `dump` | send the frozen trace |
| `boot` | restart in BOOTSEL |

`tools/bustest.py sweep rd 0` runs a sweep and prints a table for each class; `--save`
keeps the raw lines and `table <file>` prints them again. `tools/bustest.py soak 30
--prio 10` starts a soak, waits for the card to come back, and prints `last`.

A sweep's delays must end before the next edge of the trigger line, or the two samplers
lose step: the firmware counts such cycles and reports them as `unpaired`.

## Listening to another card

`build/openspand_bustest_listen.uf2` is the same program built so that it can never drive
a bus pin: every bus pad has its output disabled, and `run`, `stop`, `soak` and `fill`
are refused. It goes on a second card, on the expansion bus beside the card that serves
the Z80 (OpenSpand, say). **Run beside OpenSpand in a TS1500 (2026-12-11):** the
TS1500 boots with both cards in, and a trace taken this way found the config ROM fault
(`../CONFIG-DEBUG-NOTES.md`).

- Core 1 follows the Z80 as the servers do, taking each opcode from the bus, so `stat`
  gives the same counts for the other card's display.
- `sweep` and `mon` only ever listened, so here they time the other card's answers.
- The trace keeps the last 24,576 read cycles (about two frames): for each, the control
  lines, the address, the data bus at two times after RD fell (about 260 and 395 ns),
  and the time since the cycle before. It freezes 2,048 cycles after a trigger.

```
tools/bustest.py watch good.txt --now     # a trace of a screen that is working
tools/bustest.py watch bad.txt            # arm, wait for the first odd frame, save
tools/trace.py bad.txt                    # a summary, and the cycles round the trigger
tools/trace.py --selftest
```

The trace also runs in the ordinary image, beside its own server, with `trig` as the
only trigger worth using there.

`watch` without `--now` waits for a frame whose counts differ from the one before. A
fault that keeps changing a count (a restart every frame, say) is caught at its first
frame only if the trace is armed before the fault: arm, then cause it.

`tools/cfgsim.py` is not part of the bus test: it runs OpenSpand's config ROM on a small
ZX81 model (`pip install z80`), to check what a trace of config mode showed.

## Build

```
export PICO_SDK_PATH=~/pico/pico-sdk
cmake -S . -B build -G Ninja && cmake --build build   # both images
cc -I.. -o /tmp/test_decode test/test_decode.c && /tmp/test_decode
```

The ROM comes from `upstream/OpenSpand/OpenSpand_SW/src/rom/zx81rom_ed3.h`.
