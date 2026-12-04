// SPDX-License-Identifier: GPL-3.0-or-later
// 640x480p60 DVI or HDMI from the RP2350's HSTX block, for the Arduino-Pico core.
// Ported from the OpenSpand Card bring-up firmware (card/firmware/bringup/dvi.c),
// which was tested on Card v0.2 with an HDMI monitor.
//
// How it works: HSTX turns 8-bit RGB332 pixels into TMDS itself. Two DMA channels
// feed it a list of command blocks, one per line (two on picture lines), and the
// list restarts itself every frame, so the CPU does nothing for plain DVI. For HDMI
// each line's blanking also carries a data island (InfoFrame, clock regeneration
// or audio samples), built by a DMA interrupt a few lines ahead.
//
// The timing has to be exact for a TV to accept it: a 25.2 MHz pixel clock (HSTX at
// 126 MHz, 5 clocks a pixel, two bits a clock) and 800 x 525 pixels a frame gives
// 60.00 Hz. The system clock is set to 252 MHz and clk_hstx is half of it. 252 MHz is
// a mild overclock (the core's own CPU Speed menu goes to 300); it gives the HDMI line
// interrupt room to spare. The card's own firmware runs at 208 MHz.
#include "video.h"
#include "dvi_frame.h"

#include "hardware/clocks.h"
#include "hardware/dma.h"
#include "hardware/gpio.h"
#include "hardware/irq.h"
#include "hardware/resets.h"
#include "hardware/structs/bus_ctrl.h"
#include "hardware/structs/hstx_ctrl.h"
#include "hardware/structs/hstx_fifo.h"
#include "pico/stdlib.h"

// ---------------------------------------------------------------- the wiring
// HSTX only exists on GPIO12..19 (HSTX bits 0..7). This says which TMDS pair each
// bit drives, and whether it is the - or + leg. Change it for a different board.
//
// OpenSpand Card v0.2:  GPIO12 CK-, 13 CK+, 14 D0-, 15 D0+, 16 D1-, 17 D1+, 18 D2-, 19 D2+
enum { CK = -1, D0 = 0, D1 = 1, D2 = 2 };
static const int8_t hstx_lane[8] = {CK, CK, D0, D0, D1, D1, D2, D2};
static const bool hstx_minus[8] = {true, false, true, false, true, false, true, false};
// For a Raspberry Pi Pico 2 with a Pico DVI Sock (the pico-examples HSTX wiring):
//   static const int8_t hstx_lane[8] = {D0, D0, CK, CK, D2, D2, D1, D1};
//   static const bool hstx_minus[8] = {false, true, false, true, false, true, false, true};

#define FIRST_HSTX_PIN 12

// ---------------------------------------------------------------- state
static dma_block_t blocks[DVI_BLOCKS];
static const dma_block_t *list_start = blocks;
static uint32_t rows[5][H_ACTIVE / 4];
static uint dvi_control_channel, dvi_data_channel;
static bool hdmi;

// HDMI: each line's blanking lives in a slot the line interrupt fills ahead of DMA.
static uint32_t hdmi_slots[HDMI_SLOTS][HDMI_SLOT_WORDS];
static unsigned hdmi_next_line;         // next line whose slot needs filling
static unsigned hdmi_credit;            // samples owed, in 21sts: 800 per 525 lines
static unsigned hdmi_iec_frame;         // IEC 60958 frame number, 0..191
static unsigned hdmi_phase;             // tone position, 0..47
static int16_t hdmi_sine[48];           // one 1 kHz cycle at 48 kHz
static volatile uint32_t hdmi_max_us, hdmi_misses;

// The command lists are read by DMA every line, so keep them out of flash.
static uint32_t ram_blank[count_of(line_blank)];
static uint32_t ram_vsync[count_of(line_vsync)];
static uint32_t ram_active[count_of(line_active)];

// ---------------------------------------------------------------- the picture
// RGB332 test card: white border, colour bars, four grey steps, one-pixel checker.
// The checker is the hardest pattern on the link: sparkles there mean signal trouble.
static void make_rows(void)
{
    static const uint8_t bars[8] = {0xff, 0xfc, 0x1f, 0x1c, 0xe3, 0xe0, 0x03, 0x00};
    static const uint8_t greys[4] = {0x00, 0x49, 0xb6, 0xff};
    for (unsigned kind = 0; kind < count_of(rows); kind++) {
        uint8_t *p = (uint8_t *)rows[kind];
        for (unsigned x = 0; x < H_ACTIVE; x++) {
            uint8_t colour = kind == 1 ? bars[x / 80]
                           : kind == 2 ? greys[x / 160]
                           : kind == 3 ? ((x & 1) ? 0xff : 0)
                           : kind == 4 ? ((x & 1) ? 0 : 0xff)
                           : 0xff;
            p[x] = kind && (x < 2 || x >= H_ACTIVE - 2) ? 0xff : colour;
        }
    }
}

static uint32_t row_addr(unsigned y)
{
    unsigned kind = y < 2 || y >= V_ACTIVE - 2 ? 0
                  : y < 240 ? 1
                  : y < 360 ? 2
                  : 3 + (y & 1);
    return (uint32_t)rows[kind];
}

// ---------------------------------------------------------------- HDMI packets
// Which packet goes on a line: InfoFrames once a frame, clock regeneration 7 times,
// audio samples everywhere else. 48 kHz over 525 lines of 800 pixels at 25.2 MHz is
// 32/21 samples a line, so a line carries 1 or 2 and the frame exactly 800.
static void __not_in_flash_func(hdmi_fill)(unsigned line)
{
    hdmi_packet_t p;
    hdmi_credit += 32;
    if (line == 0) {
        hdmi_packet_avi(&p);
    } else if (line == 1) {
        hdmi_packet_audio_info(&p);
    } else if (line % 75 == 2) {
        hdmi_packet_acr(&p, 6144, 25200);
    } else {
        unsigned n = hdmi_credit / 21;
        if (n > 4)
            n = 4;
        hdmi_credit -= n * 21;
        int16_t lr[4][2];
        for (unsigned i = 0; i < n; i++) {
            lr[i][0] = lr[i][1] = hdmi_sine[hdmi_phase];
            hdmi_phase = (hdmi_phase + 1) % 48;
        }
        if (n) {
            hdmi_packet_audio(&p, (const int16_t (*)[2])lr, n, hdmi_iec_frame);
            hdmi_iec_frame = (hdmi_iec_frame + n) % 192;
        } else {
            hdmi_packet_null(&p);
        }
    }
    hdmi_line_build(hdmi_slots[line % HDMI_SLOTS], line, &p);
}

// Raised as each line's slot finishes loading the FIFO. Keeps the slots filled up to
// 8 lines ahead of the line DMA is on.
static void __not_in_flash_func(hdmi_line_irq)(void)
{
    dma_hw->ints1 = 1u << dvi_data_channel;
    const unsigned blank = V_TOTAL - V_ACTIVE;
    unsigned next = ((uint32_t)dma_hw->ch[dvi_control_channel].read_addr - (uint32_t)blocks) /
                    sizeof(dma_block_t);
    unsigned line = next < blank ? next : next < DVI_BLOCKS - 1 ? blank + (next - blank) / 2 : 0;
    // Behind (DMA has passed the next line to fill): skip ahead, the skipped lines go out
    // with whatever their slots held.
    if ((hdmi_next_line + V_TOTAL - line) % V_TOTAL > V_TOTAL / 2) {
        hdmi_misses++;
        hdmi_next_line = (line + 1) % V_TOTAL;
    }
    // A slot is reused 15 lines later, so never fill more than 8 ahead.
    while ((hdmi_next_line + V_TOTAL - line) % V_TOTAL <= 8) {
        uint32_t t0 = time_us_32();
        hdmi_fill(hdmi_next_line);
        uint32_t dt = time_us_32() - t0;
        if (dt > hdmi_max_us)
            hdmi_max_us = dt;
        hdmi_next_line = (hdmi_next_line + 1) % V_TOTAL;
    }
}

// ---------------------------------------------------------------- hardware
static void clocks_start(void)
{
    // 252 MHz system clock (PLL_SYS VCO 1512 MHz / 6), HSTX at half that. USB keeps
    // its own PLL, so Serial still works.
    set_sys_clock_khz(252000, true);
    clock_configure(clk_hstx, 0, CLOCKS_CLK_HSTX_CTRL_AUXSRC_VALUE_CLK_SYS,
                    clock_get_hz(clk_sys), clock_get_hz(clk_sys) / 2);
}

static void hstx_start(void)
{
    reset_block_num(RESET_HSTX);
    unreset_block_num_wait_blocking(RESET_HSTX);

    // RGB332: blue on lane 0, green on 1, red on 2.
    hstx_ctrl_hw->expand_tmds =
        2u << HSTX_CTRL_EXPAND_TMDS_L2_NBITS_LSB | 0u << HSTX_CTRL_EXPAND_TMDS_L2_ROT_LSB |
        2u << HSTX_CTRL_EXPAND_TMDS_L1_NBITS_LSB | 29u << HSTX_CTRL_EXPAND_TMDS_L1_ROT_LSB |
        1u << HSTX_CTRL_EXPAND_TMDS_L0_NBITS_LSB | 26u << HSTX_CTRL_EXPAND_TMDS_L0_ROT_LSB;
    hstx_ctrl_hw->expand_shift =
        4u << HSTX_CTRL_EXPAND_SHIFT_ENC_N_SHIFTS_LSB |
        8u << HSTX_CTRL_EXPAND_SHIFT_ENC_SHIFT_LSB |
        1u << HSTX_CTRL_EXPAND_SHIFT_RAW_N_SHIFTS_LSB |
        0u << HSTX_CTRL_EXPAND_SHIFT_RAW_SHIFT_LSB;
    hstx_ctrl_hw->csr = 0;
    hstx_ctrl_hw->csr = HSTX_CTRL_CSR_EXPAND_EN_BITS | 5u << HSTX_CTRL_CSR_CLKDIV_LSB |
                        5u << HSTX_CTRL_CSR_N_SHIFTS_LSB | 2u << HSTX_CTRL_CSR_SHIFT_LSB |
                        HSTX_CTRL_CSR_EN_BITS;

    for (unsigned bit = 0; bit < 8; bit++) {
        int lane = hstx_lane[bit];
        uint32_t config = lane < 0 ? HSTX_CTRL_BIT0_CLK_BITS
                                   : (uint32_t)(lane * 10) << HSTX_CTRL_BIT0_SEL_P_LSB |
                                     (uint32_t)(lane * 10 + 1) << HSTX_CTRL_BIT0_SEL_N_LSB;
        if (hstx_minus[bit])
            config |= HSTX_CTRL_BIT0_INV_BITS;
        hstx_ctrl_hw->bit[bit] = config;
    }
}

static void dma_start(void)
{
    uint control = dma_claim_unused_channel(true);
    uint data = dma_claim_unused_channel(true);
    dvi_control_channel = control;
    dvi_data_channel = data;

    dma_channel_config d = dma_channel_get_default_config(data);
    channel_config_set_dreq(&d, DREQ_HSTX);
    channel_config_set_chain_to(&d, control);
    channel_config_set_high_priority(&d, true);
    channel_config_set_irq_quiet(&d, true);
    dma_channel_config slot = d;
    channel_config_set_irq_quiet(&slot, false);

    dma_channel_config restart = dma_channel_get_default_config(data); // chains to itself: none
    channel_config_set_read_increment(&restart, false);
    channel_config_set_high_priority(&restart, true);

    for (unsigned i = 0; i < count_of(line_blank); i++) ram_blank[i] = line_blank[i];
    for (unsigned i = 0; i < count_of(line_vsync); i++) ram_vsync[i] = line_vsync[i];
    for (unsigned i = 0; i < count_of(line_active); i++) ram_active[i] = line_active[i];

    const dvi_addrs_t addrs = {
        .data_ctrl = channel_config_get_ctrl_value(&d),
        .fifo = (uint32_t)&hstx_fifo_hw->fifo,
        .blank = (uint32_t)ram_blank,
        .vsync = (uint32_t)ram_vsync,
        .active = (uint32_t)ram_active,
        .restart_ctrl = channel_config_get_ctrl_value(&restart),
        .restart_reg = (uint32_t)&dma_hw->ch[control].al3_read_addr_trig,
        .list_ptr = (uint32_t)&list_start,
        .row_words = H_ACTIVE / 4,
        .pixel_ctrl = channel_config_get_ctrl_value(&d),
    };
    make_rows();
    if (hdmi) {
        for (unsigned i = 0; i < 48; i++) {
            // sin(2 pi i / 48), from a quarter-wave table
            static const int16_t q[13] = {0, 1045, 2079, 3090, 4067, 5000, 5878, 6691,
                                          7431, 8090, 8660, 9135, 9511};
            unsigned k = i % 24;
            int16_t v = k <= 12 ? q[k] : q[24 - k];
            hdmi_sine[i] = (int16_t)((i < 24 ? v : -v) * 8 / 10); // about -9 dBFS
        }
        hdmi_build(blocks, &addrs, (uint32_t)hdmi_slots, channel_config_get_ctrl_value(&slot),
                   row_addr, HDMI_ALL);
        for (unsigned line = 0; line < HDMI_SLOTS; line++)
            hdmi_fill(line);
        hdmi_next_line = HDMI_SLOTS;
        dma_channel_set_irq1_enabled(data, true);
        irq_set_exclusive_handler(DMA_IRQ_1, hdmi_line_irq);
        irq_set_priority(DMA_IRQ_1, 0);
        irq_set_enabled(DMA_IRQ_1, true);
    } else {
        dvi_build(blocks, &addrs, row_addr);
    }

    dma_channel_config c = dma_channel_get_default_config(control);
    channel_config_set_write_increment(&c, true);
    channel_config_set_ring(&c, true, 4); // the four alias 3 registers
    channel_config_set_high_priority(&c, true);
    bus_ctrl_hw->priority = BUSCTRL_BUS_PRIORITY_DMA_R_BITS | BUSCTRL_BUS_PRIORITY_DMA_W_BITS;
    dma_channel_configure(control, &c, &dma_hw->ch[data].al3_ctrl, blocks, 4, true);
}

void video_start(bool want_hdmi)
{
    hdmi = want_hdmi;
    clocks_start();
    hstx_start();
    dma_start();
    for (unsigned bit = 0; bit < 8; bit++)
        gpio_set_function(FIRST_HSTX_PIN + bit, GPIO_FUNC_HSTX);
}

// The control channel's read address falls back to the top once per frame.
void video_measure(video_stats_t *s)
{
    s->sys_khz = frequency_count_khz(CLOCKS_FC0_SRC_VALUE_CLK_SYS);
    s->hstx_khz = frequency_count_khz(CLOCKS_FC0_SRC_VALUE_CLK_HSTX);
    uint32_t last = dma_hw->ch[dvi_control_channel].read_addr, wraps = 0;
    uint64_t first = 0, latest = 0;
    absolute_time_t end = make_timeout_time_ms(2000);
    while (!time_reached(end)) {
        uint32_t now = dma_hw->ch[dvi_control_channel].read_addr;
        if (now < last) {
            latest = time_us_64();
            if (!wraps++)
                first = latest;
        }
        last = now;
    }
    s->centihz = wraps > 1 ? (uint32_t)((uint64_t)(wraps - 1) * 100000000 / (latest - first)) : 0;
    s->worst_fill_us = hdmi_max_us;
    s->misses = hdmi_misses;
}
