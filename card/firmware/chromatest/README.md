# CHROMATEST: Chroma 81 colour on HDMI

`CHROMATEST.P` is a ZX81 program that checks the card's Chroma 81 colour (see
**Chroma 81** in `card/README.md`). Turn `K` on in the config screen and save, copy
the program to the microSD card and `LOAD "CHROMATEST"`. It runs by itself.

First it reads port 7FEFh. If bit 5 isn't low, colour isn't there, and it says:

```
NO CHROMA 81 COLOUR.
SET K TO ON IN THE CONFIG MENU.
```

Otherwise it shows two screens, one after the other, each time ENTER is pressed (not
SPACE, which is BREAK):

1. **Attribute file mode.** The top 16 rows are grey checker characters, half ink
   and half paper. The paper is the row (0 at the top to 15) and the ink is half the
   column (0 at the left to 15), so all 256 pairs show. Colour numbers are Chroma's:
   G R B in bits 2, 1, 0, then bright. Row 0 and row 8 have black paper (bright black
   is black). The text below is black on bright white. The border is dull cyan.
2. **Character code mode.** The alphabet, the same in inverse, digits and signs. Each
   pixel row of a character has its own ink, on bright white paper: bright blue, red,
   magenta, green, cyan, yellow, then blue and red again. Inverse letters are bright
   white on stripes of the same colours, three steps on. The border is bright blue.

The picture on the ZX81's own video output stays black and white: the colour is on
HDMI only.

## Checked

- **Host test** (`test/test_chroma.c`): the port bits, where each character's row
  and each attribute cell's colours are, the palette, how a cell is coloured, and
  that `chroma.h` here is the one the patch adds.
- **In ZEsarUX 13.0** (TS1000, 16K, `--chroma81`): both screens look as described,
  apart from the border, which ZEsarUX doesn't draw in colour. ZEsarUX also turns
  Chroma on by itself when a program reads port 7FEFh, so there it never shows the
  "no colour" message.
- **On the card** (TS1000, hdmi-20, 2026-12-14): both screens as described, on HDMI,
  border colours included. The same build still runs the TMS9918A mode: JB-DEMO under
  the TMS ROM at 16-48K.

## Building

```
python3 make_chromatest.py
```

It assembles `chromatest.asm` with z80asm and writes `CHROMATEST.P`. The host test:

```
mkdir -p build && cc -std=c11 -Wall -o build/test_chroma test/test_chroma.c && build/test_chroma
```

`chroma.h` is a copy of the file `card-pins.patch` adds to OpenSpand_SW; the test
fails if the two differ.
