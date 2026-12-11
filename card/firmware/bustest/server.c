// SPDX-License-Identifier: GPL-3.0-or-later
// Core 1: the ZX81's ROM and 16K of RAM. Nothing here may call into flash or take an
// interrupt. Two servers, whose timing main.c measures:
//   bt_server     answers the way OpenSpand's core 1 does, starting when MREQ falls;
//   bt_server_m1  starts an opcode fetch when M1 falls, about 155 ns before MREQ, so the
//                 byte is waiting and only the output enable is left for MREQ.
#include "bustest.h"
#include "dvi.h"

#include "hardware/structs/sio.h"
#include "hardware/structs/systick.h"
#include "pico/platform.h"

uint8_t bt_mem[32768];
bt_server_stats_t bt_server_stats;
uint32_t bt_lag_opcode, bt_lag_display;
bool bt_tick;
volatile uint32_t bt_ticks;

// As short as an exception can be: arduino-pico's also only counts.
void __not_in_flash_func(isr_systick)(void)
{
    bt_ticks++;
}

#define CB(pin) (1u << ((pin) - 32)) // a control line in gpio_hi_in
#define HI()    (sio_hw->gpio_hi_in)
#define DATA    0xFFu
#define ADDRESS 0xFFF00F00u // A0..A15 in gpio_in
#define FONT    0x1E00u // the ROM's character patterns: where I points

// The interrupt at the end of each display line comes every 207 T-states: about 13200
// cycles of a 208 MHz clock. The Z80's clock is a ceramic resonator's, a percent or so
// off and drifting, so the usual length is a running average. The loop below sees the
// interrupt up to a dozen cycles late, so allow 40: a T-state is 64.
#define LINE_SLACK    40
#define SETTLE_FRAMES 60 // the ROM's memory check and first frames

static inline __attribute__((always_inline)) uint32_t addr_of(uint32_t low)
{
    uint32_t rev;
    __asm__("rbit %0, %1" : "=r"(rev) : "r"(low));
    return (low >> Z80_ADDR_LO_SHIFT & 0x000F) | (rev << 4 & 0xFFF0);
}

static inline __attribute__((always_inline)) void drive(uint32_t byte)
{
    sio_hw->gpio_out = byte; // D0..D7 are the only outputs below GPIO32
    sio_hw->gpio_oe_set = DATA;
}

static inline __attribute__((always_inline)) void serve(const bool early)
{
    bt_server_stats_t *st = &bt_server_stats;
    uint32_t line = 0;      // 0..7: the row of the character pattern, as the ULA counts it
    bool first_char = true; // the frame's first display byte hasn't come yet
    bool vsync = false, nmi_on = false;
    uint32_t ints = 0, nmis = 0, last_int = 0, last_ints = 0;
    int32_t usual = 0; // the usual line length, times 16
    uint32_t chars = 0, ends = 0, jumps = 0, df_next = 0;
    uint32_t last_chars = 0, last_ends = 0, last_jumps = 0;
    st->line_min = ~0u;
    systick_hw->rvr = 0x00FFFFFF; // this core's SysTick as a free-running cycle counter
    systick_hw->cvr = 0;
    systick_hw->csr = M33_SYST_CSR_CLKSOURCE_BITS | M33_SYST_CSR_ENABLE_BITS |
                      (bt_tick ? M33_SYST_CSR_TICKINT_BITS : 0);
    // Deliberate lateness, to find how late a byte may be: read once, so the loop below
    // keeps them in registers.
    const uint32_t lag_opcode = bt_lag_opcode, lag_display = bt_lag_display;

    for (;;) {
        uint32_t c = HI();
        bool int_ack = false;
        if (!(c & CB(Z80_M1)) && (early || !(c & CB(Z80_MREQ)))) {
            // An opcode fetch or, with M1 low and no MREQ yet, perhaps an interrupt
            // acknowledge.
            uint32_t addr, op;
            if (early) {
                // Look the byte up until two readings of the address agree, and put it
                // in the output register: the pins are still inputs.
                uint32_t low = sio_hw->gpio_in, again;
                for (;;) {
                    addr = addr_of(low);
                    op = bt_mem[addr & 0x7FFF];
                    sio_hw->gpio_out = op;
                    again = sio_hw->gpio_in;
                    if (!((again ^ low) & ADDRESS))
                        break;
                    low = again;
                }
                // Everything is ready before MREQ: after it, only the output enable.
                uint32_t lag = addr & 0x8000 ? lag_display : lag_opcode;
                do
                    c = HI();
                while ((c & (CB(Z80_MREQ) | CB(Z80_IORQ))) == (CB(Z80_MREQ) | CB(Z80_IORQ)));
                if (__builtin_expect(c & CB(Z80_MREQ), 0)) {
                    int_ack = true; // IORQ fell, not MREQ
                } else {
                    for (; __builtin_expect(lag != 0, 0); lag--)
                        __asm__ volatile("nop");
                    sio_hw->gpio_oe_set = DATA;
                    // The address is certainly right by now. If it wasn't before,
                    // answer again: no later than the other server would.
                    again = sio_hw->gpio_in;
                    if ((again ^ low) & ADDRESS) {
                        addr = addr_of(again);
                        op = bt_mem[addr & 0x7FFF];
                        sio_hw->gpio_out = op;
                        st->addr_late++;
                    }
                }
            } else {
                addr = addr_of(sio_hw->gpio_in);
                op = bt_mem[addr & 0x7FFF];
                for (uint32_t lag = addr & 0x8000 ? lag_display : lag_opcode; lag; lag--)
                    __asm__ volatile("nop");
                drive(op);
            }
            if (!int_ack) {
                if ((addr & 0x8000) && !(op & 0x40) && (HI() & CB(Z80_HALT))) {
                    // A display byte: the ULA turns it into a NOP for the Z80, then
                    // reads the pattern from "the ROM" during refresh.
                    while (HI() & CB(Z80_RFSH)) {}
                    while (HI() & CB(Z80_MREQ)) {}
                    if (first_char) {
                        first_char = false;
                        line = 0;
                    }
                    uint32_t pattern = bt_mem[FONT | (op & 0x3F) << 3 | line];
                    sio_hw->gpio_out = pattern;
                    // For the HDMI picture: 1 is white there, and bit 7 of the
                    // character inverts. Display lines 56 on, as on a TS1000.
                    dvi_capture(op & 0x80 ? pattern : ~pattern, 70, ints + 55);
                    chars++;
                    jumps += addr != df_next;
                    df_next = addr + 1;
                } else {
                    uint32_t running = HI() & CB(Z80_HALT);
                    while (HI() & CB(Z80_RFSH)) {}
                    while (HI() & CB(Z80_MREQ)) {}
                    sio_hw->gpio_out = 0;
                    if ((addr & 0x8000) && running) {
                        ends++;
                        jumps += addr != df_next;
                        df_next = addr + 1;
                    }
                    if (addr == 0x0066)
                        nmis++;
                    else if (addr == 0x0000) {
                        st->restarts++;
                        st->restart_frame = st->frames;
                    }
                    else if (addr - 0x4000u < 0x8000u)
                        st->ram_fetches++;
                }
                while (!(HI() & CB(Z80_MREQ))) {}
                while (!(HI() & CB(Z80_RFSH))) {}
                sio_hw->gpio_oe_clr = DATA;
            }
        } else if (!(c & CB(Z80_MREQ))) {
            if (!(c & CB(Z80_RD))) { // memory read
                uint32_t addr = addr_of(sio_hw->gpio_in);
                drive(bt_mem[addr & 0x7FFF]);
                while (!(HI() & CB(Z80_MREQ))) {}
                while (!(HI() & CB(Z80_RD))) {}
                sio_hw->gpio_oe_clr = DATA;
            } else if (!(c & CB(Z80_WR))) { // memory write
                uint32_t low = sio_hw->gpio_in;
                uint32_t addr = addr_of(low);
                if (addr & 0x4000)
                    bt_mem[addr & 0x7FFF] = (uint8_t)low;
                while (!(HI() & CB(Z80_WR))) {}
            }
        } else if (!(c & CB(Z80_IORQ))) {
            // The TS1500 answers its own keyboard port; the card only follows along.
            if (!(c & CB(Z80_RD))) {
                if (!(sio_hw->gpio_in & 1u << Z80_A0) && !nmi_on)
                    vsync = true;
                while (!(HI() & CB(Z80_IORQ))) {}
            } else if (!(c & CB(Z80_WR))) {
                uint32_t port = addr_of(sio_hw->gpio_in) & 0xFF;
                if (vsync) { // any write ends VSYNC: a frame boundary
                    vsync = false;
                    first_char = true;
                    st->ints_last = ints;
                    st->nmis_last = nmis;
                    if (++st->frames > SETTLE_FRAMES && ints != last_ints)
                        st->ints_changed++;
                    last_ints = ints;
                    ints = nmis = 0;
                    st->df_chars = chars;
                    st->df_ends = ends;
                    st->df_jumps = jumps;
                    if (st->frames > SETTLE_FRAMES &&
                        (chars != last_chars || ends != last_ends || jumps != last_jumps)) {
                        volatile uint32_t *log = st->df_log[st->df_changed++ % BT_ODD_LINES];
                        log[0] = st->frames;
                        log[1] = chars;
                        log[2] = ends;
                        log[3] = jumps;
                        log[4] = last_ints;
                    }
                    last_chars = chars;
                    last_ends = ends;
                    last_jumps = jumps;
                    chars = ends = jumps = 0;
                    dvi_capture_frame_end();
                }
                if (port == 0xFD)
                    nmi_on = false;
                else if (port == 0xFE)
                    nmi_on = true;
                while (!(HI() & CB(Z80_IORQ))) {}
            } else if (!(c & CB(Z80_M1))) {
                int_ack = true;
            }
        }
        if (int_ack) { // the end of a display line
            uint32_t now = systick_hw->cvr; // counts down, 24 bits
            uint32_t gap = (last_int - now) & 0x00FFFFFF;
            last_int = now;
            // a frame's first interrupt follows the blank lines: not a line's length
            if (ints && st->frames >= SETTLE_FRAMES) {
                if (!usual)
                    usual = (int32_t)gap << 4;
                int32_t off = (int32_t)gap - (usual >> 4);
                if (off > LINE_SLACK || off < -LINE_SLACK) {
                    volatile uint32_t *odd = st->odd[st->line_bad++ % BT_ODD_LINES];
                    odd[0] = st->frames;
                    odd[1] = ints;
                    odd[2] = gap;
                } else
                    usual += off;
                st->line_ref = (uint32_t)usual >> 4;
                if (gap < st->line_min)
                    st->line_min = gap;
                if (gap > st->line_max)
                    st->line_max = gap;
            }
            ints++;
            line = (line + 1) & 7;
            while (!(HI() & CB(Z80_IORQ))) {}
            while (!(HI() & CB(Z80_M1))) {}
        }
    }
}

void __not_in_flash_func(bt_server)(void)
{
    serve(false);
}

void __not_in_flash_func(bt_server_m1)(void)
{
    serve(true);
}
