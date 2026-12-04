// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

// Starts 640x480 at 60 Hz on GPIO12..19 and returns at once: DMA and one interrupt
// keep the picture going. hdmi = true sends HDMI (InfoFrames and a 1 kHz tone);
// false sends plain DVI (picture only).
void video_start(bool hdmi);

// Measures for about two seconds. All values are filled in.
typedef struct {
    uint32_t sys_khz;       // expect 252000
    uint32_t hstx_khz;      // expect 126000 (5 x the 25.2 MHz pixel clock)
    uint32_t centihz;       // frame rate x 100, expect 6000
    uint32_t worst_fill_us; // HDMI only: worst time to build a line (31.7 us available)
    uint32_t misses;        // HDMI only: lines the interrupt fell behind on
} video_stats_t;
void video_measure(video_stats_t *s);

#ifdef __cplusplus
}
#endif
