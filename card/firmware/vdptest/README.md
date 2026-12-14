# VDPTEST: the card's TMS9918A ports

Phase 1 of the TMS9918A emulation (`../TMS9918-PLAN.md`): the VDP's ports, VRAM and
status register on the bus, with no picture yet. From hdmi-14 the card answers:

| Port | IN | OUT |
|---|---|---|
| 3Fh | VRAM data (read-ahead) | VRAM data |
| 7Fh | status | control: a value then 80h + register, or an address pair |

Only these two exact ports: the original board answered every port with A7 low, which
would take OpenSpand's own 07h, 0Fh and 1Fh. In hdmi-14 and hdmi-15 the VDP is always
on; a config line comes with the picture (phase 2). From hdmi-16 the VDP is config option 9, off until
set: turn it on (and save with S) before running VDPTEST.

The status register's frame flag F is set as each HDMI frame's 192nd TMS line ends,
about 60 times a second. Sprite flags (5S, C) stay clear until the TMS picture is on
and draws sprites (`../vdppic`).

## On the computer

Copy `VDPTEST.P` to the microSD card and `LOAD "VDPTEST"`. It runs by itself in SLOW
mode with the ULA picture, and keeps going until BREAK:

```
TMS9918A PORT TEST

VRAM PASSES 3  BAD BYTES 0

F IN 120 FRAMES 121   (120-122)
F NOT CLEARED 0  OTHER BITS 0

F PER SECOND 60 (60)
```

- **VRAM**: each pass writes all 16K through 3Fh and reads it back, twice: each byte
  (address high XOR address low), then every bit flipped. Bad bytes are counted, and
  for a pass with any, the first is shown (address, byte written, byte read).
- **Frame flag**: reads status as fast as it can for 120 ZX81 frames (FRAMES), and
  counts the reads with F set. The card's flag comes at 60 Hz whatever the ZX81 does,
  so the count depends on the ZX81's own frame rate: 120 to 122 at 60 Hz (MARGIN 31),
  142 to 145 at 50 Hz (MARGIN 55). The range shown follows MARGIN. Straight after
  each read with F set it reads again: F must be clear by then, or `F NOT CLEARED`
  counts it. `OTHER BITS` ORs status bits 0..6 over every read, 0 for now.
- **Flag rate**: in FAST mode, where the Z80 runs at its full 3.25 MHz with no
  picture, times 30 flags with a loop of known length (33 T-states) and shows flags a
  second: 60 for the card's 60 Hz HDMI. The screen goes blank for about half a second
  while it runs.

On a ZX81 (2026-12-12), hdmi-14 and hdmi-15: 9 passes, 0 bad bytes; F NOT CLEARED 0,
OTHER BITS 0; 142 to 144 F in 120 frames. The HDMI picture held steady throughout.
The count is right: that ZX81 is set for 50 Hz. A listening card counted 1544 of its
frames in 30.8 s (50.2 Hz) with 110 NMIs a frame, and its ROM reads MARGIN as 37h (55).
120 frames at 50.2 Hz hold 143.5 of the card's 60 Hz flags. (hdmi-15 added a guard so
that the flag is counted at most once per HDMI frame, in case the line interrupt works
out the same line twice; it changed nothing, and stays.) The flag-rate test then
showed 60.6 a second: that ZX81's clock runs about 1% slow (3.22 MHz, not 3.25), as
its frame rate also says (50.2 Hz against 50.65 for 310 lines of 207 T-states). Every
ZX81 and TS1000 is clocked by a ceramic resonator, not a crystal, so expect a reading
a little off 60 on any of them; the card's 60 Hz comes from its own crystal. The
listening card saw the ZX81 picture stop for about half a second each pass, while the
rate test runs in FAST mode, and run at 50 Hz the rest of the time.

## On the desktop

Three checks, none needing the card:

- `test_ports.c` gives the card's port code (`tms9918_impl.h` from the patched
  OpenSpand_SW) and vrEmuTms9918 the same 5 million random port operations, and
  checks that every read, register, the address and all of VRAM agree. Then the
  status flags and the TMS ROM's own sequences (its register setup, EINT, DINT, the
  display copy to 0400h).

  ```bash
  cc -O2 -I <OpenSpand_SW> -I <vrEmuTms9918>/src -o test_ports test_ports.c <vrEmuTms9918>/src/vrEmuTms9918.c && ./test_ports
  ```

- `test_vdptest.py` runs VDPTEST's machine code in a Z80 model (`pip install z80`)
  against the same port code, built as `vdpshim.so`: 0 bad bytes and 121 frames on
  the real code, and found faults for a data bit stuck low or high, one bad VRAM
  byte, a read-ahead one byte late and (tried by hand) a status read that doesn't
  clear F.

  ```bash
  cc -O2 -shared -fPIC -I <OpenSpand_SW> -o vdpshim.so vdpshim.c && python3 test_vdptest.py
  ```

- `test_render.c` gives the card's line renderer (`tms9918_render.h`) and
  vrEmuTms9918's 4,000 frames of random VRAM and registers, 1,000 in each mode, with
  sprites: every pixel must agree, and so must the fifth-sprite and collision flags
  and the sprite number. The card differs on purpose in two places, tested on their
  own: a 16 x 16 sprite ignores its name's low two bits, and sprite pattern reads stay
  inside the 16K. Six bugs put in by hand (magnified sprites, sprite priority, the
  Multicolor row, the Graphics II colour thirds, the early clock, the four-sprite
  limit) were all found.

  ```bash
  cc -O2 -I <OpenSpand_SW> -I <vrEmuTms9918>/src -o test_render test_render.c <vrEmuTms9918>/src/vrEmuTms9918.c && ./test_render
  ```

`<OpenSpand_SW>` is upstream OpenSpand_SW with `../card-pins.patch` applied.

## Building

```bash
python3 make_vdptest.py
```

It assembles `vdptest.asm` with z80asm and writes `VDPTEST.P`, laid out by
`../memtest/make_memtest.py`.
