// SPDX-License-Identifier: GPL-3.0-or-later
// Core 1, listening only: follows a Z80 that another card is serving and never drives a
// pin. It keeps the same counts as the servers in server.c, taking each opcode from the
// data bus where they take it from their own memory, and raises a trigger at the first
// thing out of the ordinary. main.c freezes its trace of the bus on that trigger.
#include "bustest.h"

#include "hardware/structs/sio.h"
#include "hardware/structs/systick.h"
#include "pico/platform.h"

bt_trigger_t bt_trigger = {.addr = 0x10000, .data = 0x100};

#define CB(pin) (1u << ((pin) - 32)) // a control line in gpio_hi_in
#define HI()    (sio_hw->gpio_hi_in)
// as server.c
#define LINE_SLACK    40
#define SETTLE_FRAMES 60

static inline __attribute__((always_inline)) uint32_t addr_of(uint32_t low)
{
    uint32_t rev;
    __asm__("rbit %0, %1" : "=r"(rev) : "r"(low));
    return (low >> Z80_ADDR_LO_SHIFT & 0x000F) | (rev << 4 & 0xFFF0);
}

// The first trigger wins. Only core 1 writes these while a trace runs.
static inline __attribute__((always_inline)) void fire(uint32_t reason, uint32_t a, uint32_t b,
                                                       uint32_t c, uint32_t d)
{
    bt_trigger_t *t = &bt_trigger;
    if (!(t->mask & reason) || t->fired)
        return;
    t->detail[0] = a;
    t->detail[1] = b;
    t->detail[2] = c;
    t->detail[3] = d;
    t->fired = reason;
}

void __not_in_flash_func(bt_sniffer)(void)
{
    bt_server_stats_t *st = &bt_server_stats;
    bool vsync = false, nmi_on = false;
    uint32_t ints = 0, nmis = 0, last_int = 0, last_ints = 0;
    int32_t usual = 0; // the usual line length, times 16
    uint32_t chars = 0, ends = 0, jumps = 0, df_next = 0;
    uint32_t last_chars = 0, last_ends = 0, last_jumps = 0;
    st->line_min = ~0u;
    systick_hw->rvr = 0x00FFFFFF; // this core's SysTick as a free-running cycle counter
    systick_hw->cvr = 0;
    systick_hw->csr = M33_SYST_CSR_CLKSOURCE_BITS | M33_SYST_CSR_ENABLE_BITS;
    const uint32_t either = CB(Z80_MREQ) | CB(Z80_IORQ);

    for (;;) {
        uint32_t c = HI();
        bool int_ack = false;
        if (!(c & CB(Z80_M1))) {
            // M1 falls first. MREQ follows for an opcode fetch, IORQ for an interrupt
            // acknowledge.
            while ((c & either) == either && !(c & CB(Z80_M1)))
                c = HI();
            if ((c & either) == either)
                continue; // M1 rose again with neither
            if (!(c & CB(Z80_IORQ))) {
                int_ack = true;
            } else {
                uint32_t addr = addr_of(sio_hw->gpio_in);
                uint32_t running = c & CB(Z80_HALT);
                // The byte the other card answers with: the last reading before MREQ
                // rises. It holds its byte until the refresh that follows.
                uint32_t op;
                do {
                    op = sio_hw->gpio_in;
                    c = HI();
                } while (!(c & CB(Z80_MREQ)));
                if ((addr & 0x8000) && !(op & 0x40) && running) {
                    chars++; // a display byte
                    jumps += addr != df_next;
                    df_next = addr + 1;
                } else {
                    if ((addr & 0x8000) && running) {
                        ends++; // the end of a display row
                        jumps += addr != df_next;
                        df_next = addr + 1;
                    }
                    if (addr == bt_trigger.addr)
                        fire(BT_TRIG_ADDR, st->frames, ints, addr, op & 0xFF);
                    if (addr == 0x0066)
                        nmis++;
                    else if (addr == 0x0000) {
                        st->restarts++;
                        st->restart_frame = st->frames;
                        fire(BT_TRIG_RESTART, st->frames, ints, 0, 0);
                    } else if (addr - 0x4000u < 0x8000u) {
                        st->ram_fetches++;
                        fire(BT_TRIG_RAM, st->frames, ints, addr, op & 0xFF);
                    }
                }
                // the refresh half of the cycle
                while (HI() & CB(Z80_RFSH)) {}
                while (!(HI() & CB(Z80_RFSH))) {}
            }
        } else if (!(c & (CB(Z80_MREQ) | CB(Z80_WR)))) {
            // a memory write: the byte is on the bus from before WR falls
            uint32_t in = sio_hw->gpio_in;
            if (addr_of(in) == bt_trigger.addr &&
                (bt_trigger.data > 0xFF || (in & 0xFF) == bt_trigger.data))
                fire(BT_TRIG_WRITE, st->frames, ints, addr_of(in), in & 0xFF);
            while (!(HI() & CB(Z80_MREQ))) {}
        } else if (!(c & (CB(Z80_MREQ) | CB(Z80_RD)))) {
            // a memory read: the byte is the last reading before MREQ rises
            uint32_t in = sio_hw->gpio_in, last;
            do {
                last = sio_hw->gpio_in;
                c = HI();
            } while (!(c & CB(Z80_MREQ)));
            if (addr_of(in) == bt_trigger.addr &&
                (bt_trigger.data > 0xFF || (last & 0xFF) == bt_trigger.data))
                fire(BT_TRIG_READ, st->frames, ints, addr_of(in), last & 0xFF);
        } else if (!(c & CB(Z80_IORQ))) {
            if (!(c & CB(Z80_RD))) {
                if (!(sio_hw->gpio_in & 1u << Z80_A0) && !nmi_on)
                    vsync = true;
                while (!(HI() & CB(Z80_IORQ))) {}
            } else if (!(c & CB(Z80_WR))) {
                uint32_t port = addr_of(sio_hw->gpio_in) & 0xFF;
                if (vsync) { // any write ends VSYNC: a frame boundary
                    vsync = false;
                    st->ints_last = ints;
                    st->nmis_last = nmis;
                    st->df_chars = chars;
                    st->df_ends = ends;
                    st->df_jumps = jumps;
                    if (++st->frames > SETTLE_FRAMES) {
                        if (ints != last_ints)
                            st->ints_changed++;
                        if (chars != last_chars || ends != last_ends || jumps != last_jumps) {
                            volatile uint32_t *log =
                                st->df_log[st->df_changed++ % BT_ODD_LINES];
                            log[0] = st->frames;
                            log[1] = chars;
                            log[2] = ends;
                            log[3] = jumps;
                            log[4] = ints;
                        }
                        if (ints != last_ints || chars != last_chars || ends != last_ends ||
                            jumps != last_jumps)
                            fire(BT_TRIG_FRAME, st->frames, ints, chars, ends << 16 | jumps);
                    }
                    last_ints = ints;
                    last_chars = chars;
                    last_ends = ends;
                    last_jumps = jumps;
                    ints = nmis = 0;
                    chars = ends = jumps = 0;
                }
                if (port == 0xFD)
                    nmi_on = false;
                else if (port == 0xFE)
                    nmi_on = true;
                while (!(HI() & CB(Z80_IORQ))) {}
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
                    fire(BT_TRIG_LINE, st->frames, ints, gap, (uint32_t)usual >> 4);
                } else
                    usual += off;
                st->line_ref = (uint32_t)usual >> 4;
                if (gap < st->line_min)
                    st->line_min = gap;
                if (gap > st->line_max)
                    st->line_max = gap;
            }
            ints++;
            while (!(HI() & CB(Z80_IORQ))) {}
            while (!(HI() & CB(Z80_M1))) {}
        }
    }
}
