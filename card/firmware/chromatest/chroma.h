/*
OpenSpand Card: Chroma 81 colour, as Paul Farrow's interface for the ZX81 gives it
(Chroma 81 technical description, v1.14). The card shows it on HDMI only.

Port 7FEFh, written: bits 0-3 the border colour, bit 4 the mode (0 character code,
1 attribute file), bit 5 colour on; bits 6 and 7 are reserved. Read: bit 5 low when
colour is there. Colour data lives in 16K of RAM at C000h..FFFFh.

A colour byte has the ink in bits 0-3 and the paper in bits 4-7, each G R B (bits 2, 1,
0) and then bright (bit 3). Ink is where the ULA shows a pixel dark, paper where it
shows it light.

This file is plain C with no Pico headers, so that firmware/chromatest/test can test it
on the host. The copy there must match the one in card-pins.patch.

This file is part of OpenSpand (GPL-3.0-or-later).
*/
#ifndef _CHROMA_H_
#define _CHROMA_H_

#include <stdint.h>

#define CHROMA_PORT         0x7FEF
#define CHROMA_PORT_ON      0x20
#define CHROMA_PORT_ATTR    0x10
#define CHROMA_PORT_BITS    0x3F    // the bits a write keeps
#define CHROMA_PORT_READ    0xDF    // what a read gives with colour there
#define CHROMA_RAM          0xC000  // its 16K, at the same place in zx81Mem

// Where a display byte's colours are. m1Addr is where the ZX81 ran the byte, in the
// display file's copy above 32K, and code is the character it held.
// Attribute mode: at C000h | DFILE + n, the same shape as the display file. Since the
// display file is in 4000h..7FFFh and the ZX81 runs it 8000h higher, that is m1Addr |
// C000h.
// Character code mode: a table at C000h gives 8 bytes, one per pixel row, to each of
// the 64 characters and then to each of their 64 inverse forms (codes 128..191).
static inline __attribute__((always_inline))
uint16_t chroma_attr_addr(uint8_t port, uint16_t m1Addr, uint8_t code, uint32_t row)
{
    if (port & CHROMA_PORT_ATTR)
        return (uint16_t)(m1Addr | CHROMA_RAM);
    return (uint16_t)(CHROMA_RAM + ((((code & 0x80) >> 1) | (code & 0x3F)) << 3) + (row & 7));
}

// Colour c as RGB332 (red in bits 7-5, green 4-2, blue 1-0). Bright is full level and
// dull 69%: 5 of 7 for red and green, 2 of 3 for blue. Bright black is black.
static inline uint8_t chroma_rgb332(unsigned c)
{
    unsigned rg = (c & 8) ? 7 : 5, b = (c & 8) ? 3 : 2;
    return (uint8_t)(((c & 2) ? rg << 5 : 0) | ((c & 4) ? rg << 2 : 0) | ((c & 1) ? b : 0));
}

// Four RGB332 pixels from a mask (FFh where a pixel is paper, 00h where it is ink).
static inline __attribute__((always_inline))
uint32_t chroma_mix(uint32_t mask, uint32_t ink, uint32_t paper)
{
    return (mask & paper) | (~mask & ink);
}

// The colour byte of a cell whose ink and paper are both the border colour.
static inline uint8_t chroma_border(uint8_t port)
{
    return (uint8_t)((port & 0x0F) * 0x11);
}

#endif // _CHROMA_H_
