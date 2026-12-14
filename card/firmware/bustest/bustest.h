// SPDX-License-Identifier: GPL-3.0-or-later
// Bus timing test for the OpenSpand Card v0.2: shared definitions, and the decoding of
// sampler words, which test/test_decode.c also builds on the host.
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "pins.h" // card/firmware/pins.h

// ---- Sampler words ----
// "Low" words come from PIO0 (GPIO base 0): bit n is GPIO n, so D0..D7 are bits 0..7,
// A0..A3 bits 8..11 and A15..A4 bits 20..31.
// "High" words come from PIO1 (GPIO base 16): bit n is GPIO 16 + n, so A15..A4 are bits
// 4..15, the control lines bits 16..23 and the Z80 clock bit 24.
#define HW_BIT(pin) (1u << ((pin) - 16))

static inline uint32_t bt_rbit(uint32_t v)
{
    v = (v >> 1 & 0x55555555u) | (v & 0x55555555u) << 1;
    v = (v >> 2 & 0x33333333u) | (v & 0x33333333u) << 2;
    v = (v >> 4 & 0x0F0F0F0Fu) | (v & 0x0F0F0F0Fu) << 4;
    v = (v >> 8 & 0x00FF00FFu) | (v & 0x00FF00FFu) << 8;
    return v >> 16 | v << 16;
}

static inline uint32_t bt_low_addr(uint32_t low)
{
    return (low >> Z80_ADDR_LO_SHIFT & 0x000F) | (bt_rbit(low) << 4 & 0xFFF0);
}

// A4..A15 only (bits 0..3 are 0)
static inline uint32_t bt_high_addr(uint32_t high)
{
    return bt_rbit(high) >> 12 & 0xFFF0;
}

// ---- Classes of bus cycle, decided from the high word taken at the trigger ----
enum {
    BT_OPCODE,   // opcode fetch below 8000h
    BT_DF_SPACE, // opcode fetch at 8000h or above: a display byte of 0
    BT_DF_CHAR,  // ... a display byte with bit 6 clear that isn't 0
    BT_DF_CTRL,  // ... a byte with bit 6 set (the HALT at a row's end)
    BT_HALTED,   // opcode fetch while HALT is low
    BT_MEM,      // memory read or write
    BT_IO,       // I/O read, write or interrupt acknowledge
    BT_OTHER,
    BT_CLASSES
};

static const char *const bt_class_names[BT_CLASSES] = {
    "opcode", "df_space", "df_char", "df_ctrl", "halted", "mem", "io", "other",
};

// byte is what the memory holds at addr
static inline unsigned bt_classify(uint32_t high, uint32_t addr, uint8_t byte)
{
    if (!(high & HW_BIT(Z80_IORQ)))
        return BT_IO;
    if (!(high & HW_BIT(Z80_M1))) {
        if (!(high & HW_BIT(Z80_HALT)))
            return BT_HALTED;
        if (addr < 0x8000)
            return BT_OPCODE;
        return byte & 0x40 ? BT_DF_CTRL : byte ? BT_DF_CHAR : BT_DF_SPACE;
    }
    if (!(high & HW_BIT(Z80_MREQ)))
        return BT_MEM;
    return BT_OTHER;
}

#define BT_CONTROL_LINES 9 // GPIO32..40: HALT MREQ IORQ RD WR RST M1 RFSH CLK

typedef struct {
    uint32_t n;                         // cycles
    uint32_t equal;                     // data at the delay == data at the reference
    uint32_t data_ones[8];              // D0..D7 at the delay
    uint32_t ref_ones[8];               // ... at the reference
    uint32_t early_ones[8];             // ... just after the trigger
    uint32_t ctrl_ones[BT_CONTROL_LINES]; // control lines at the delay
} bt_stat_t;

// One bus cycle's five words. Returns its class, or -1 if the two samplers were not
// looking at the same cycle (their A4..A15 differ). mem is the 32K this card serves
// (address & 7FFFh), or NULL when another card serves the Z80: the byte is then taken
// from the reference sample.
static inline int bt_accumulate(bt_stat_t stats[BT_CLASSES], uint32_t high_trigger,
                                uint32_t high_delay, uint32_t low_early, uint32_t low_delay,
                                uint32_t low_ref, const uint8_t *mem)
{
    uint32_t addr = bt_low_addr(low_early);
    if ((addr & 0xFFF0) != bt_high_addr(high_trigger))
        return -1;
    unsigned cls = bt_classify(high_trigger, addr,
                               mem ? mem[addr & 0x7FFF] : (uint8_t)low_ref);
    bt_stat_t *s = &stats[cls];
    s->n++;
    s->equal += ((low_delay ^ low_ref) & 0xFF) == 0;
    for (unsigned b = 0; b < 8; b++) {
        s->data_ones[b] += low_delay >> b & 1;
        s->ref_ones[b] += low_ref >> b & 1;
        s->early_ones[b] += low_early >> b & 1;
    }
    for (unsigned b = 0; b < BT_CONTROL_LINES; b++)
        s->ctrl_ones[b] += high_delay >> (16 + b) & 1;
    return (int)cls;
}

// ---- Sample times, in PIO cycles after the cycle that saw the trigger ----
#define BT_MIN_DELAY 6 // the earliest the low sampler can take its delayed sample
#define BT_MIN_GAP   3 // between the low sampler's two delayed samples

typedef struct {
    uint32_t low_y, low_osr; // PIO0's two loop counts
    uint32_t high_y;         // PIO1's loop count
    uint32_t ref;            // the reference actually used
    bool delay_first;        // PIO0's first delayed sample is the delay, not the reference
} bt_plan_t;

static inline bool bt_plan(uint32_t delay, uint32_t ref, bt_plan_t *p)
{
    if (delay < BT_MIN_DELAY || ref < BT_MIN_DELAY)
        return false;
    uint32_t apart = delay > ref ? delay - ref : ref - delay;
    if (apart < BT_MIN_GAP) // move the reference just clear of the delay
        ref = delay >= BT_MIN_DELAY + BT_MIN_GAP ? delay - BT_MIN_GAP : delay + BT_MIN_GAP;
    uint32_t first = delay < ref ? delay : ref;
    uint32_t second = delay < ref ? ref : delay;
    p->delay_first = delay < ref;
    p->ref = ref;
    p->low_y = first - BT_MIN_DELAY;         // sample at 6 + y
    p->low_osr = second - first - BT_MIN_GAP; // then 3 + osr later
    p->high_y = delay - 5;                   // sample at 5 + y
    return true;
}

// ---- Core 1: the memory server (server.c) ----
#define BT_ODD_LINES 8
typedef struct {
    volatile uint32_t frames;       // display frames (ends of VSYNC)
    volatile uint32_t ints_last;    // interrupt acknowledges in the last frame
    volatile uint32_t ints_changed; // frames whose count differed from the frame before
    volatile uint32_t line_bad;     // lines more than LINE_SLACK cycles off the usual
    volatile uint32_t line_ref;     // the usual line, in system clock cycles: 207 T-states
    volatile uint32_t line_min;     // the shortest and longest line
    volatile uint32_t line_max;
    volatile uint32_t nmis_last;    // NMI entries in the last frame
    // Opcode fetches from 8000h up in the last frame, HALT high: display bytes (bit 6
    // clear), row ends (bit 6 set), and fetches that didn't follow the one before. A
    // character run as an opcode, or a row end turned into a NOP, changes them.
    volatile uint32_t df_chars, df_ends, df_jumps;
    volatile uint32_t df_changed;   // frames where any of the three changed
    // the last such frames: frame, display bytes, row ends, jumps, interrupts
    volatile uint32_t df_log[BT_ODD_LINES][5];
    volatile uint32_t restarts;     // opcode fetches at 0000h
    volatile uint32_t restart_frame; // the frame the last one came in
    // the last odd lines: frame, interrupt number within it, length in cycles
    volatile uint32_t odd[BT_ODD_LINES][3];
    volatile uint32_t ram_fetches;  // opcode fetches at 4000h..BFFFh
    volatile uint32_t addr_late;    // bt_server_m1: fetches looked up before the address settled
} bt_server_stats_t;

extern uint8_t bt_mem[32768]; // 0000h..3FFFh the ROM twice, 4000h..7FFFh RAM
extern bt_server_stats_t bt_server_stats;
// Extra loops before an opcode fetch's byte is driven, below 8000h and from 8000h up.
// The server reads them when it starts.
extern uint32_t bt_lag_opcode, bt_lag_display;
// Take the SysTick exception on core 1 every 2^24 cycles (80 ms at 208 MHz), as
// arduino-pico's core 1 does unless core1_disable_systick is set. Read at the start.
extern bool bt_tick;
extern volatile uint32_t bt_ticks;
void bt_server(void);
void bt_server_m1(void);

// ---- Core 1, listening only (sniff.c) ----
// The first of these to happen while its bit is in mask sets fired.
enum {
    BT_TRIG_FRAME = 1,   // a frame's counts differ from the frame before
    BT_TRIG_LINE = 2,    // a display line of the wrong length
    BT_TRIG_RESTART = 4, // an opcode fetch at 0000h
    BT_TRIG_RAM = 8,     // an opcode fetch at 4000h..BFFFh
    BT_TRIG_MANUAL = 16, // the console's 'trig'
    BT_TRIG_STALL = 32,  // no frame for a while (main.c)
    BT_TRIG_ADDR = 64,   // an opcode fetch at addr (the console's 'at')
    BT_TRIG_WRITE = 128, // a write to addr: of data, if data is below 100h
    BT_TRIG_READ = 256,  // a memory read (not a fetch) at addr: of data, likewise
};
typedef struct {
    volatile uint32_t mask;
    volatile uint32_t fired;
    volatile uint32_t detail[4]; // frame, interrupt number in it, and two more
    volatile uint32_t addr;      // BT_TRIG_ADDR's and BT_TRIG_WRITE's address; above FFFFh, none
    volatile uint32_t data;      // BT_TRIG_WRITE's byte; above FFh, any
} bt_trigger_t;
extern bt_trigger_t bt_trigger;
void bt_sniffer(void);

// ---- Trace records (main.c's trace, tools/trace.py) ----
// One record a read cycle (RD falling), three words:
//   time:  bits 31..24 GPIO39..32 (RFSH M1 RST WR RD IORQ MREQ HALT) just after RD fell,
//          bits 23..16 GPIO31..24 (A4..A11), bits 15..0 a counter that goes down by one
//          every 3 system clock cycles (and loses 2 cycles a record);
//   first: GPIO0..31 at the first sample time;
//   last:  GPIO0..31 at the second.
static inline uint32_t bt_trace_mid_addr(uint32_t time_word) // A4..A11 in place
{
    return bt_rbit(time_word >> 16 & 0xFF) >> 20 & 0x0FF0;
}
