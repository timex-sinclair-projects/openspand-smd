# VDPPIC: the card's TMS9918A picture

Phase 2 of the TMS9918A emulation (`../TMS9918-PLAN.md`). From hdmi-16, with config
option **9** on, the card draws the TMS9918A's picture over HDMI whenever register 1
turns it on: 256 x 192 in the middle of the 320 x 240 output, with a border in the
backdrop colour, doubled to 640 x 480. When register 1 turns it off, or after a reset,
the ZX81's own picture comes back.

Core 0 draws each TMS line in the HDMI line interrupt, a line ahead of when it goes
out, with a port of vrEmuTms9918's renderer (`tms9918_render.h`): Graphics I and II,
Text, Multicolor and sprites, with the fifth-sprite and collision flags. There is no
frame interrupt to the Z80 yet (phase 3), so programs that wait for the VDP's NMI
don't run.

Two ports, on the card only, measure the drawing while it is new:

| Port | IN |
|---|---|
| 5Fh | the longest TMS line in the last frame, in microseconds |
| 5Dh | lines finished after the HDMI output had started sending them, a count that wraps |

A TMS line spans two HDMI lines, 63.5 µs, and must be finished about a line before it
goes out.

## On the computer

1. In OpenSpand's config screen, press **9** until it reads `9: TMS9918A ON (PORTS 3F
   7F)`, then **S** to save and **Q** to leave. (A card that kept its settings from
   before hdmi-16 may load them as faulty once: check the other lines too.)
2. Copy `VDPPIC.P` to the microSD card and `LOAD "VDPPIC"`.

It sets up Graphics I in FAST mode and the HDMI output switches to the test card:

![Expected picture](vdppic-expected.png)

- **Title**, and the **colour bars** 0 to 15 with their numbers. Bar 0 is transparent
  and bar 4 is the backdrop colour, so both look like gaps.
- **Test patterns**: a checkerboard, 2-line stripes, 1-pixel columns and boxes. Every
  pixel should be sharp and square: each TMS pixel is 2 x 2 HDMI pixels.
- The **ZX81 character set**, carried in the program: with OpenSpand, ZXpand's code
  fills the ROM at 1E00h..1FFFh, and the characters the ULA draws come from another
  ROM image, so a program can't copy them from there.
- **Five sprites on one line**: only four show, as on the real chip; the fifth, white,
  doesn't.
- **Measurements**: `LINE US` is this frame's longest line in microseconds, `LONGEST`
  the longest so far, `LATE LINES` how many came late. `STATUS` should read `E4`: F,
  5S and C, and sprite 4 as the fifth.
- Two **overlapping sprites** (the collision) and one **moving** across the bottom, a
  pixel a frame.

SPACE turns the TMS picture off and returns to BASIC, which prints the longest line,
the late lines and the status (228 is E4h).

On a ZX81 (2026-12-12), hdmi-16: colour bars, test patterns and sprites as expected,
four of five sprites shown, `STATUS` E4h, the longest line 34 µs, no late lines, and
the ZX81's picture back after SPACE. Every character cell was noise: that first
VDPPIC copied its font from 1E00h and got ZXpand's code. With the font in the program,
the HDMI picture matched `vdppic-expected.png`: text, character set, bars, patterns and
sprites, the moving one smooth; `STATUS` E4, 34 µs, no late lines. Colours are the
nearest RGB332 ones, so some are a little off (light red looks orange).

## On the desktop

`test_vdppic.py` runs VDPPIC's machine code in a Z80 model (`pip install z80`) against
the card's port code and renderer, built as `../vdptest/vdpshim.so`, with the ZX81 ROM
from OpenSpand_SW. Its ROM has other bytes at 1E00h..1FFFh, as OpenSpand's
does. It checks the status (E4h), the colour bars, the character set, the 1-pixel columns, that only four of the five sprites show, and that
the moving sprite moves, and writes `vdppic-expected.png`.

```bash
cc -O2 -shared -fPIC -I <OpenSpand_SW> -o ../vdptest/vdpshim.so ../vdptest/vdpshim.c && python3 test_vdppic.py <OpenSpand_SW>
```

`<OpenSpand_SW>` is upstream OpenSpand_SW with `../card-pins.patch` applied. The
renderer itself is checked against vrEmuTms9918 by `../vdptest/test_render.c`.

## Building

```bash
python3 make_vdppic.py
```

It assembles `vdppic.asm` with z80asm and writes `VDPPIC.P`, laid out by
`../memtest/make_memtest.py`.
