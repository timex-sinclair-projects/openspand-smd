# Plan: the Oliger TMS9918A video upgrade in the card's firmware (2026-12-12)

Octarine task-90. Written as a plan before any of it was built; phases 0 to 6 were
done by 2026-12-14 (hdmi-14 to hdmi-19). What was tried, on which machines and when, is
in `../README.md`, TMS9918A. This file stays as the design and its reasoning.

The goal is to run software written for John Oliger's TMS9918A board (ROM revision and
software by Fred Nachbaur, 1986) on a ZX81, TS1000 or TS1500 with the OpenSpand Card,
the TMS picture going out of the card's HDMI socket. No hardware changes: not to the
card, not to the computer.

## What the original board does

From the schematics in SyncWare News v2 n1
([Part 1](https://www.timexsinclair.com/article/tms9918a-video-upgrade-part-1/),
[Part 2](https://www.timexsinclair.com/article/tms9918a-video-upgrade-part-2/),
[1986 follow-up](https://www.timexsinclair.com/article/tms9918a-video-upgrade-for-the-ts1000/)):

| | Original | Card |
| --- | --- | --- |
| VDP select | IORQ and A7 low, with RD or WR: any port with A7 = 0 | ports 3Fh and 7Fh only |
| MODE | A6: 3Fh data, 7Fh control/status | same |
| ROM latch | IN from any port with A1 = 0 sets it, OUT clears it | port FDh only |
| ROM | 2764 "Ea" at 0000h..1FFFh over the internal ROM; optional "Eb" at 2000h..3FFFh | ROM images served by the card |
| Frame tick | VDP INT, through a gate, to /NMI; ULA isolated by a diode mod | opcode injection (below) |
| VRAM | 16K of 4116 | 16K of SRAM |
| Video | composite from the VDP | DVI from the card, 640 x 480 at 60 Hz |

The card decodes exactly, not as loosely as the original: ports 07h (OpenSpand), 0Fh
and 1Fh (PSG) all have A7 = 0, and 07h has A1 = 0.

The ROM latch: after IN (FD) the EPROM answers 0000h..1FFFh except 1E00h..1FFFh, which
stays with the Sinclair ROM and its character set. After OUT (FD) the whole 8K comes
from the EPROM, including its patches at 1E00h..1FFFh. The ZX81 ROM's own OUT (FD) also
stops the ULA's NMI generator, which the TMS ROM wants anyway.

The NMI handler at 0066h reads 7Fh first, which clears the VDP's interrupt flag. It
copies the display file to VRAM every 4th frame (byte 006Dh: FCh, FEh or FFh), scans the
keyboard and keeps FRAMES. /NMI is edge-triggered, so an unread status means no more
NMIs.

## The hard part: an NMI with no NMI wire

The card has no GPIO on /NMI (edge 12A), and on a stock ZX81 the ULA holds NMI high, so
a wire alone would not be enough. But every opcode the Z80 fetches from memory the card
serves is a byte the card chooses. So at a frame end the card makes the Z80 execute a
`CALL 0066h` placed so that it pushes exactly the address an NMI would have pushed.

### The jump back

The Z80 is about to fetch the opcode at X. The card answers with bytes of its own:

| Cycle | Address | Card returns | Effect |
| --- | --- | --- | --- |
| M1 | X | 18h | `JR` |
| read | X+1 | FBh | offset -5: jump to X-3 |
| M1 | X-3 | CDh | `CALL` |
| read | X-2 | 66h | |
| read | X-1 | 00h | pushes X-3+3 = X, jumps to 0066h |

The handler's `RETN` comes back to X, and the card serves the real bytes from then on.
No stub, no ROM space, no registers or flags touched, and 2 bytes of stack, as for a
real NMI. It costs 22 T-states more than an NMI.

`RETN` copies IFF2 to IFF1, as after a real NMI. The TMS ROM never executes `EI` (phase
0), and RST 38h is its VDP routine, so maskable interrupts are always off in TMS mode.

### Where it may inject

At an M1 fetch at address X, only if all of these hold:

- the card serves X-3 to X+1, and all are below 8000h. That keeps out the TS1500's own
  RAM at 8000h..BFFFh, and fetches with A15 = 1, which the ULA turns into NOPs when
  D6 = 0 (18h has D6 = 0);
- the previous M1 byte was seen by the card and was not a prefix (CBh, DDh, EDh, FDh),
  so X is the start of an instruction. After `DD CB d op` this skips one safe chance,
  which costs nothing;
- no injection is already running.

All the TMS ROM's code is in 0000h..1FFFh and user code normally runs in 4000h..7FFFh,
so a chance comes within a few instructions.

### HALT

A halted Z80 fetches but ignores the data, so the card cannot inject into it. A real
NMI wakes it and returns to the byte after the HALT. In TMS mode the card answers a
HALT (76h) fetched from its own memory with `JR $` (18h FEh), so the Z80 spins on X.
At the frame end it answers X with `JR` -4 (18h FCh) and serves `CALL 0066h` at X-2,
which pushes X+1. The HALT pin then never goes low, which matters only to the ULA's
display, which isn't in use.

This is not optional: DINT (003Fh) uses `HALT` to wait for the next NMI before it
turns the VDP's interrupt off, so every SLOW-to-FAST switch goes through it.

### What it can't copy exactly

- It runs at the next safe fetch, not at the instruction boundary an NMI would use: a
  few microseconds later at most, unless the Z80 is running from the TS1500's RAM or
  above 8000h.
- If the Z80 stays in memory the card doesn't serve for a whole frame, that frame's
  tick waits. A real VDP's INT would also wait (it stays low until status is read), so
  the handler still runs, just late.

## Phase 0 results (2026-12-12)

Read from the ROM dump (`9918A_VDP.bin`, Ea, the same bytes as in the JLO-9918 project's
`reference/original-eprom/`), the printer EPROM (`Printer.bin`, Eb) and the TI Video
Software listings (`.b81`, machine code in REMs and in line 0), disassembled with
z80dasm at their real addresses.

**Your earlier JLO-9918 project** (`~/Documents/github/JLO 9918 Video`) has already
taken this ROM apart: `firmware/rom` rebuilds Ea from the Sinclair ROM plus 11 patch
regions and a source file for 1E00h..1FFFh, checked byte for byte against the dump
(`make verify`). It also moves the new code to 2000h and the ports to CDh/CFh, which
the card doesn't need, but the patch list and source are what a merged ROM (phase 5)
would start from.

**Ea against the Sinclair ROM:** 623 bytes in 13 runs: 0003h, 0038h..0048h,
0068h..007Dh, 0204h, 020Fh..0228h, 0253h..02BAh, 02DBh..02E6h, 02ECh, 0411h, 0877h,
08B0h, 0F3Dh and 1E01h..1FFEh.

**The NMI handler (0066h):**

```
0066 EX AF,AF'      ; A' counts frames, as the Sinclair ROM's handler counts lines
0067 INC A
0068 JR NZ,006F
006A CALL 0277      ; every 4th frame: copy the display file to the name table (OUTI to 3Fh)
006D LD A,FC
006F CALL 0217      ; keyboard scan and FRAMES
0072 EX AF,AF'
0073 PUSH AF
0074 IN A,(7F)      ; read status: clears F and releases INT
0076 POP AF
0077 RETN
0079 NOP x5         ; the only free bytes in Ea
```

Plain `RETN`, 2 bytes of stack: the jump-back injection fits it as it stands.

**RST 38h (0038h)** writes DE to the control port: `LD A,E / OUT (7F),A / LD A,D /
OUT (7F),A / RET`. **DINT (003Fh)** waits with `HALT` for the next NMI, then writes
R1 = C0h (interrupt off). **EINT (020Fh)** writes R1 = E0h (interrupt on). FAST mode
is DINT, SLOW is EINT, so in FAST mode there are no ticks at all.

**HALT, EI, IM:** the only `HALT` in live code is DINT's. The other 76h bytes the
disassembler shows (0566h, 0D1Ch, Eb's 20BBh and 2203h) are tables. There is no `EI`
anywhere in Ea, so maskable interrupts stay off; the Sinclair `IM 1` at 03F6h is
still there. Nachbaur's programs show no `EI` or `HALT` in code either (the hits were
text and tables).

**Ports.** Ea uses 3Fh (data, `OUT`, `OUTI` and `IN`), 7Fh (control and status), FDh
(`OUT` at reset; `IN A,(FD) / LD A,(HL) / OUT (FD),A` at 02DDh, which reads a character
pattern from the Sinclair ROM for the printer), plus the ZX81's own FEh, FFh and FBh
(printer). Eb has no I/O at all: it is about 500 bytes of printer driver and tables,
the rest FFh.

Nachbaur's programs write and read VRAM directly on 3Fh and set addresses through RST
38h, so they never use 7Fh themselves. No mirror ports (other A7 = 0 addresses) for the
VDP turned up. The `-A` builds of MEMOTEXT have printer code on 2Fh/3Fh (an `IN 3Fh`
busy loop, then `IN 2Fh`) and the `-C` builds use FBh ("COMPUSA/TI"): on the card those
printer reads at 3Fh would hit the VDP, as they did on the original board without its
A7 mod.

**Memory.** The TI Video Software's BOOT sets RAMTOP to A5BEh, so it wants RAM above
8000h: on a TS1500 that is the TS1500's own RAM, where the card cannot inject.

**Merging with the ZXpand ROM.** OpenSpand's `zxpand_plus_tomte` overlay claims five
of the same places as Ea: 0003h, 0204h, 0411h, the printer routines at 0877h and 08B0h,
and 1E00h..1FFFh. The `zxpand_plus_v72x2c` overlay also rewrites the NMI handler
(0068h..007Bh) and 0F3Dh, so tomte is the one to merge with. So a merge has to move one of them; the JLO-9918 build already moves Ea's
1E00h block to 2000h, which works on the card whenever 2000h..3FFFh holds no RAM and no
Eb. The other four clashes are a few bytes each, and each needs a decision.

## Card side

### Core 1 (bus)

All in RAM (see the bus-path memory note: core 1 can't answer from flash).

- `iorq_wr`, port 3Fh: `vram[addr] = d; readAhead = d; addr = (addr + 1) & 3FFFh;`
  clear the control latch.
- `iorq_wr`, port 7Fh: the two-byte latch. Second byte with bit 7 set writes register
  (d & 7); otherwise it sets the address, and with bit 6 clear prefetches
  `readAhead = vram[addr++]`. A register 1 write with IE going 0 to 1 while the frame
  flag is set raises a pending NMI.
- `iorq_rd`, port 3Fh: return `readAhead`, then `readAhead = vram[addr++]`; clear the
  latch.
- `iorq_rd`, port 7Fh: return status, clear F, 5S and C, clear the latch and any
  pending NMI.
- Port FDh: IN sets the ROM latch (the card leaves the data bus alone), OUT clears it
  (and still stops the NMI generator, as now). The latch swaps `memRead[0]` between two
  8K images: EPROM, and EPROM with Sinclair 1E00h..1FFFh.
- `m1_cycle()`: the injection and HALT checks. One test of a flag on the hot path when
  nothing is pending; measure it with `bustest` against the TS1500's 275 ns.

The answers to IN 3Fh and IN 7Fh are bytes ready before the cycle starts, as the
keyboard's are, so they meet the same timing.

Status bits come from core 0 and are cleared by core 1, so neither writes the other's
words. Core 0 counts frames, collisions and 5th-sprite events; core 1 keeps the count
it last acknowledged. F is "frame count differs from acknowledged count"; reading status
copies the counts. No locks on the bus path.

### Core 0 (video)

- Rendering: vrEmuTms9918 (MIT, by Troy Schrapel), only its scanline renderer:
  `vrEmuTms9918ScanLine()` gives 256 palette indexes a line. Its VRAM and registers are
  the ones core 1 writes. Put it in RAM as well: the flash-stall lesson in
  `dvi_impl.h` applies.
- Placement: 256 x 192 sits in the existing 320 x 240 picture with a 32 / 24 pixel
  border in the backdrop colour (register 7), and is doubled to 640 x 480 as now.
- Output: the DVI line buffers are already 8 bpp RGB332 through the HSTX TMDS encoder,
  so colour needs no new output path. In TMS mode the per-line expand step reads a
  rendered TMS line through a 16-entry palette table instead of a 1-bit frame line.
- Timing: core 0 renders TMS lines a few ahead into a small ring. The line interrupt
  only expands. A real VDP also shows VRAM changes from the next line drawn, so
  rendering line by line matches it. At the end of TMS line 191 (DVI line 432) core 0
  counts a frame, and if IE is set raises a pending NMI.
- Budget: a TMS line spans two DVI lines, 63.5 µs, about 13,000 cycles at 208 MHz.
  vrEmuTms9918's cost per line is unknown: measure it first (phase 2).
- Memory: VRAM 16K, ring of 256-byte lines, 8K for the second ROM image. The
  2026-12-11 build left about 75K of heap.

### Config and ROMs

- A config line for video: ZX81 or TMS9918. Possibly AUTO later: TMS once register 1
  turns the display on.
- The TMS ROM image (Ea, and Eb if wanted) from the microSD, like the custom ROM.
- Loading programs: the TMS ROM replaces the ZXpand ROM, so LOAD from the microSD goes.
  Either merge the two ROMs (tomte clashes in five places; see phase 0), or have the card
  copy a .P file into RAM itself and start it, which needs no ROM work.

## Phases

0. **Read the software.** Done, 2026-12-12: see Phase 0 results.
1. **VDP on the bus, no picture.** Core 1 port handlers, VRAM and status. Test with a
   .P (like `memtest`) that writes VRAM through 3Fh and 7Fh and reads it back, then
   check bus timing with `bustest` and a listening card. Done, 2026-12-12 (hdmi-14,
   hdmi-15, `vdptest/`): checked on the desktop against vrEmuTms9918 and in a Z80
   model, and on a 50 Hz ZX81 with a steady HDMI picture: 0 bad bytes in 9 passes of
   all 16K, and the frame flag at the right rate. Bus timing not yet swept.
2. **The picture.** Rendering on core 0, the TMS path in the DVI code, and the config
   line. Measure render time per line. Test with a .P that sets Graphics I and writes
   the name, pattern and colour tables in FAST mode, with no NMI needed. Written,
   2026-12-12 (hdmi-16, `vdppic/`): config option 9; the picture shows while register
   1 turns it on; the renderer matches vrEmuTms9918 on 4,000 random frames
   (`vdptest/test_render.c`) and VDPPIC runs in a Z80 model. On a ZX81 the test card
   matched the expected picture: the longest line 34 µs of about 60, none late,
   status E4h (F, 5S, C and the fifth sprite's number) through the bus.
3. **Frame tick.** Status counts, pending NMI, injection and HALT. Done, 2026-12-13
   (hdmi-17, `vdpnmi/`): on a TS1000 all of VDPNMI's tests pass (120 NMIs in 120 frames
   with the counts agreeing, HALT, IE on with F set, IE off). Tested under the stock
   ROM, whose NMI routine in FAST mode only steps A' while A' isn't 0, so A' counts the
   NMIs and the CALL needs no other target. The first build passed the Z80 model and
   crashed the computer: deciding the answer on the fetch itself made the card drive
   it too late. Now it is decided after the fetch before, and the fetch only compares
   (`vdpnmi/README.md`, "Timing"). Lesson for phase 4 on: anything added to the fetch
   path is a timing change, and the model can't see it.
4. **TMS ROM.** Serve Ea (and Eb) and the FDh latch. Boot it and run the
   BASIC hooks (RAND USR 7804, 7868, 7881) and Nachbaur's software. Done but for
   Nachbaur's software, 2026-12-13 (hdmi-18, `vdprom/`): the ROM is ROM CUSTOM from
   the microSD (`custom.rom`), and the latch swaps the card's read map for 0000h..1FFFh
   in the IN and OUT cycles, off the fetch path. In a Z80 model against the card's code
   the ROM boots, takes one NMI a frame, runs BASIC and the three hooks; on a TS1000 the
   same, with lower case through graphics mode as the ROM intends. Nachbaur's software
   needs loading, which without the ZXpand ROM is phase 5.
5. **Loading.** Merged ROM or card-side .P loading, whichever phase 0 picks. Done,
   2026-12-13, by neither: a 106-byte loader in Eb's empty space (`vdprom/tmsload.asm`)
   that Ea's LOAD jumps to, using OpenSpand's ZXpand file API as the ZXpand ROM does.
   `vdprom/make_tmsrom.py` builds `custom.rom` from the EPROM dumps; no firmware change.
   A merge would have meant moving seven of the ZXpand ROM's 21 patches that collide
   with Ea's. In the model all of Nachbaur's programs load; on a TS1000 PX-DEMO loads
   and runs. Only LOAD: no SAVE or catalogue. JB-DEMO needed a firmware fix (hdmi-19,
   2026-12-14): at 16-48K the card had mirrored C000h..FFFFh onto 4000h..7FFFh for every
   access, and JoBasic's sprite table at RAMTOP+4 landed on the system variables. Now
   only opcode fetches go there; reads give FFh, writes are dropped. JB-DEMO then runs.
6. **README and notes.** As for earlier features: what was tried, on which machines,
   and when. Done, 2026-12-14: `../README.md`, TMS9918A, has the setup, what each build
   added, every test with its machine, build and date, and what is not yet tried.

A desktop build can help with phases 1 and 3: the port handlers and the injection state
machine are plain C, and can be driven with recorded bus cycles from `bustest`.

## Risks

- **Render time.** If vrEmuTms9918 can't render a line in about 60 µs while core 0
  also runs sound and HDMI audio, fall back to rendering whole frames into a 4 bpp
  buffer (24.5K), or move sprites to a cheaper pass. Measured on a ZX81 (VDPPIC,
  2026-12-12): the longest line took 34 µs, with none late.
- **Code above 8000h.** The injection only works below 8000h. The TI Video Software
  sets RAMTOP to A5BEh; if any of its machine code runs up there, its ticks are late
  (on a TS1500 that RAM isn't the card's at all). Check where it relocates to. Still
  open. JoBasic's code in JB-DEMO runs from 4478h, below 8000h, and PX-DEMO and JB-DEMO
  run normally on a TS1000; late ticks there were not measured.
- **Memory above RAMTOP.** Not foreseen. JoBasic keeps its sprite table at RAMTOP+4, so
  what the card puts above RAMTOP matters. At 16-48K the card had mirrored 4000h..7FFFh
  at C000h, which froze JB-DEMO until hdmi-19. At 16-64K the table wraps to 0003h, and
  the TS1000 gave stray resets there, not yet explained.
- **Loose decoding.** None of the software checked uses a mirror port, but other
  programs for the board might.
- **Core 1's hot path.** The M1 path was the hardest timing on the card. Every new
  branch there is measured, not assumed. It bit once: hdmi-17's first build passed the
  Z80 model and crashed the computer (phase 3). VDPLOAD then timed the fixed build from
  a listening card: the NMI path costs nothing it can see.

## Sources

- Schematics: Board A, Board B and the NMI mod, on the Part 1 page.
- ROM: [TMS9918A Interface (1986)](https://www.timexsinclair.com/computer_media/tms-9918a-video-upgrade-rom/index.html).
- Software: [TI Video Software (1986)](https://www.timexsinclair.com/computer_media/ti-video-software/index.html).
- Renderer: [vrEmuTms9918](https://github.com/visrealm/vrEmuTms9918) (MIT). The bus
  read-ahead idea comes from [pico9918](https://github.com/visrealm/pico9918) (MIT),
  which has no HSTX output.
