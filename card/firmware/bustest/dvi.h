// SPDX-License-Identifier: GPL-3.0-or-later
// DVI and HDMI sound for the bus test: see dvi.c.
#pragma once

#include <stdint.h>

void dvi_clocks_init(void); // right after set_sys_clock_khz(); stops USB
void dvi_init(void);        // on core 0: its interrupts stay there
void dvi_sound_feed(void);  // now and then, from the main loop
extern volatile uint32_t dvi_lines;

// What the driver did, for the bus test's report. Not in OpenSpand's copy.
typedef struct {
    uint32_t out_frames;   // output frames
    uint32_t shown;        // ... that began with a new ZX81 frame
    uint32_t repeated;     // ... that showed the one before again
    uint32_t blanked;      // times the output went black for want of frames
    uint32_t zx_frames;    // ZX81 frames finished
    uint32_t replaced;     // ... that replaced a finished frame never shown
    uint32_t small;        // ... dropped for holding no picture
    uint32_t anchor_moves; // times the picture moved vertically
    uint32_t slot_moves;   // ... and horizontally
    uint32_t ring_max;     // most bytes waiting in the ring, of DVI_RING_SIZE
    uint32_t fifo_empty;   // line interrupts that found the HSTX FIFO empty
    uint32_t irq_us_max;   // the longest line interrupt, in microseconds
} dvi_counts_t;
extern volatile dvi_counts_t dvi_counts;

// ---- Core 1 ----
#define DVI_RING_SIZE  4096 // power of 2
#define DVI_FRAME_MARK 0x80000000u
extern volatile uint32_t dviRing[DVI_RING_SIZE];
extern volatile uint32_t dviRingHead; // only core 1 writes this

// A pattern byte (1 is white), the T-state since the interrupt acknowledge at which it
// went out, and the line since VSYNC. Only a line's first byte is placed by its T-state.
static inline __attribute__((always_inline)) void dvi_capture(uint32_t pixels, uint32_t t,
                                                              uint32_t line)
{
    uint32_t h = dviRingHead;
    dviRing[h & (DVI_RING_SIZE - 1)] = (pixels & 0xFF) | (t & 0x1FF) << 8 | (line & 0x1FF) << 17;
    dviRingHead = h + 1;
}

// At the end of VSYNC: the frame just captured is complete.
static inline __attribute__((always_inline)) void dvi_capture_frame_end(void)
{
    uint32_t h = dviRingHead;
    dviRing[h & (DVI_RING_SIZE - 1)] = DVI_FRAME_MARK;
    dviRingHead = h + 1;
}
