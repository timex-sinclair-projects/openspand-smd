// SPDX-License-Identifier: GPL-3.0-or-later
// Bus timing test for the OpenSpand Card v0.2. Core 1 serves the ZX81's memory
// (server.c). Core 0 runs a USB console and two PIO samplers that look at every bus
// cycle without costing core 1 anything:
//   PIO1 (GPIO16..47) waits for an edge on a control line, tells PIO0, and samples the
//   control lines at once and again after a delay;
//   PIO0 (GPIO0..31) samples the data and address lines at once, after the same delay,
//   and at a fixed reference time.
// Sweeping the delay gives, for each class of cycle, what the bus looked like at each
// moment after the edge: an equivalent-time picture built from thousands of cycles.
#include "bustest.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "hardware/clocks.h"
#include "hardware/dma.h"
#include "hardware/gpio.h"
#include "hardware/pio.h"
#include "hardware/structs/pads_bank0.h"
#include "hardware/structs/busctrl.h"
#include "hardware/watchdog.h"
#include "pico/bootrom.h"
#include "pico/multicore.h"
#include "pico/stdlib.h"

#include "dvi.h"
#include "zx81rom_ed3.h" // upstream/OpenSpand/OpenSpand_SW/src/rom: zx81Rom[8192]

// 1 builds the listening image: it never drives a bus pin, so the card can sit beside
// another card that serves the Z80.
#ifndef BT_PASSIVE
#define BT_PASSIVE 0
#endif
// the memory to classify display bytes by: this card's, or what the bus showed
#define SERVED_MEM (BT_PASSIVE ? NULL : bt_mem)

#define SYS_KHZ 208000 // as OpenSpand: 64 x 3.25 MHz
#define BLOCK   2048   // bus cycles a capture
#define SM      0

static uint32_t high_words[BLOCK * 2]; // PIO1: at the trigger, at the delay
static uint32_t low_words[BLOCK * 3];  // PIO0: at the trigger, then two delayed
static uint high_offset, low_offset;
static int high_dma, low_dma;
static bool running;

// ---- Samplers ----
static uint16_t high_code[7], low_code[8];
static const struct pio_program high_program = {high_code, count_of(high_code), -1, 1, 0};
static const struct pio_program low_program = {low_code, count_of(low_code), -1, 1, 0};

static void samplers_init(void)
{
    // PIO1: GPIO16..47
    high_code[0] = (uint16_t)pio_encode_wait_gpio(true, Z80_RD - 16);  // patched per capture
    high_code[1] = (uint16_t)pio_encode_wait_gpio(false, Z80_RD - 16); // patched per capture
    high_code[2] = 0xC00C;                                   // irq prev 4: PIO0's flag 4
    high_code[3] = (uint16_t)pio_encode_in(pio_pins, 32);    // at the trigger
    high_code[4] = (uint16_t)pio_encode_mov(pio_x, pio_y);
    high_code[5] = (uint16_t)pio_encode_jmp_x_dec(5);
    high_code[6] = (uint16_t)pio_encode_in(pio_pins, 32);    // at the delay
    // PIO0: GPIO0..31
    low_code[0] = (uint16_t)pio_encode_wait_irq(true, false, 4);
    low_code[1] = (uint16_t)pio_encode_in(pio_pins, 32);     // at the trigger
    low_code[2] = (uint16_t)pio_encode_mov(pio_x, pio_y);
    low_code[3] = (uint16_t)pio_encode_jmp_x_dec(3);
    low_code[4] = (uint16_t)pio_encode_in(pio_pins, 32);     // first delayed sample
    low_code[5] = (uint16_t)pio_encode_mov(pio_x, pio_osr);
    low_code[6] = (uint16_t)pio_encode_jmp_x_dec(6);
    low_code[7] = (uint16_t)pio_encode_in(pio_pins, 32);     // second delayed sample

    pio_set_gpio_base(pio1, 16);
    high_offset = (uint)pio_add_program(pio1, &high_program);
    low_offset = (uint)pio_add_program(pio0, &low_program);

    pio_sm_config c = pio_get_default_sm_config();
    sm_config_set_wrap(&c, high_offset, high_offset + count_of(high_code) - 1);
    sm_config_set_in_pins(&c, 16);
    sm_config_set_in_shift(&c, false, true, 32);
    pio_sm_init(pio1, SM, high_offset, &c);

    c = pio_get_default_sm_config();
    sm_config_set_wrap(&c, low_offset, low_offset + count_of(low_code) - 1);
    sm_config_set_in_pins(&c, 0);
    sm_config_set_in_shift(&c, false, true, 32);
    pio_sm_init(pio0, SM, low_offset, &c);

    high_dma = dma_claim_unused_channel(true);
    low_dma = dma_claim_unused_channel(true);
}

static void sm_load(PIO pio, uint32_t y, uint32_t osr)
{
    pio_sm_put(pio, SM, y);
    pio_sm_exec_wait_blocking(pio, SM, pio_encode_pull(false, false));
    pio_sm_exec_wait_blocking(pio, SM, pio_encode_mov(pio_y, pio_osr));
    pio_sm_put(pio, SM, osr);
    pio_sm_exec_wait_blocking(pio, SM, pio_encode_pull(false, false));
}

static void dma_start(int channel, PIO pio, uint32_t *to, uint32_t words)
{
    dma_channel_config c = dma_channel_get_default_config((uint)channel);
    channel_config_set_transfer_data_size(&c, DMA_SIZE_32);
    channel_config_set_read_increment(&c, false);
    channel_config_set_write_increment(&c, true);
    channel_config_set_dreq(&c, pio_get_dreq(pio, SM, false));
    dma_channel_configure((uint)channel, &c, to, &pio->rxf[SM], words, true);
}

// Capture BLOCK cycles that begin with trigger_pin going to `level`. False on a timeout:
// the line isn't moving.
static bool capture(uint trigger_pin, bool level, const bt_plan_t *plan)
{
    pio_set_sm_mask_enabled(pio0, 1u << SM, false);
    pio_set_sm_mask_enabled(pio1, 1u << SM, false);
    dma_channel_abort((uint)high_dma);
    dma_channel_abort((uint)low_dma);
    pio1->instr_mem[high_offset + 0] = pio_encode_wait_gpio(!level, trigger_pin - 16);
    pio1->instr_mem[high_offset + 1] = pio_encode_wait_gpio(level, trigger_pin - 16);
    for (int i = 0; i < 2; i++) {
        PIO pio = i ? pio1 : pio0;
        pio_sm_restart(pio, SM);
        pio_sm_clear_fifos(pio, SM);
        sm_load(pio, i ? plan->high_y : plan->low_y, i ? 0 : plan->low_osr);
        pio_sm_exec_wait_blocking(pio, SM, pio_encode_jmp(i ? high_offset : low_offset));
    }
    pio0->irq = 1u << 4;
    dma_start(high_dma, pio1, high_words, count_of(high_words));
    dma_start(low_dma, pio0, low_words, count_of(low_words));
    pio_enable_sm_multi_mask_in_sync(pio0, 0, 1u << SM, 1u << SM);

    absolute_time_t limit = make_timeout_time_ms(2000);
    while (dma_channel_is_busy((uint)high_dma) || dma_channel_is_busy((uint)low_dma)) {
        if (time_reached(limit)) {
            pio_set_sm_mask_enabled(pio0, 1u << SM, false);
            pio_set_sm_mask_enabled(pio1, 1u << SM, false);
            dma_channel_abort((uint)high_dma);
            dma_channel_abort((uint)low_dma);
            return false;
        }
    }
    pio_set_sm_mask_enabled(pio0, 1u << SM, false);
    pio_set_sm_mask_enabled(pio1, 1u << SM, false);
    return true;
}

// Add a captured block to stats. Returns how many cycles the two samplers disagreed on.
static unsigned block_accumulate(bt_stat_t stats[BT_CLASSES], const bt_plan_t *plan)
{
    unsigned unpaired = 0;
    for (unsigned i = 0; i < BLOCK; i++) {
        uint32_t first = low_words[i * 3 + 1], second = low_words[i * 3 + 2];
        unpaired += bt_accumulate(stats, high_words[i * 2], high_words[i * 2 + 1],
                                  low_words[i * 3], plan->delay_first ? first : second,
                                  plan->delay_first ? second : first, SERVED_MEM) < 0;
    }
    return unpaired;
}

static void print_ones(const char *tag, const uint32_t *ones, unsigned count)
{
    printf(" %s=", tag);
    for (unsigned b = 0; b < count; b++)
        printf("%s%lu", b ? "," : "", (unsigned long)ones[b]);
}

static uint trigger_pin_of(const char *name, bool *known)
{
    static const struct {
        const char *name;
        uint pin;
    } pins[] = {{"rd", Z80_RD}, {"wr", Z80_WR}, {"mreq", Z80_MREQ}, {"iorq", Z80_IORQ},
                {"m1", Z80_M1}, {"rfsh", Z80_RFSH}, {"halt", Z80_HALT}, {"clk", Z80_CLK}};
    for (unsigned i = 0; i < count_of(pins); i++) {
        if (!strcmp(name, pins[i].name)) {
            *known = true;
            return pins[i].pin;
        }
    }
    *known = false;
    return 0;
}

// sweep <line> <0|1> <from> <to> <step> <ref> <blocks>
static void cmd_sweep(char *args)
{
    char name[8] = "rd";
    unsigned level = 0, from = 6, to = 110, step = 2, ref = 60, blocks = 4;
    if (args)
        sscanf(args, "%7s %u %u %u %u %u %u", name, &level, &from, &to, &step, &ref, &blocks);
    bool known;
    uint pin = trigger_pin_of(name, &known);
    if (!known || !step || to > 400 || blocks < 1 || blocks > 64) {
        printf("sweep <rd|wr|mreq|iorq|m1|rfsh|halt|clk> <0|1> <from> <to> <step> <ref> <blocks>\n");
        return;
    }
    printf("SWEEP line=%s level=%u khz=%u block=%u blocks=%u\n", name, level, SYS_KHZ, BLOCK,
           blocks);
    for (unsigned delay = from; delay <= to; delay += step) {
        static bt_stat_t stats[BT_CLASSES];
        bt_plan_t plan;
        memset(stats, 0, sizeof stats);
        if (!bt_plan(delay, ref, &plan)) {
            printf("X d=%u too early: the first sample is at %d\n", delay, BT_MIN_DELAY);
            continue;
        }
        unsigned unpaired = 0;
        bool timed_out = false;
        for (unsigned b = 0; b < blocks && !timed_out; b++) {
            timed_out = !capture(pin, level, &plan);
            if (!timed_out)
                unpaired += block_accumulate(stats, &plan);
        }
        if (timed_out) {
            printf("X d=%u timeout: no edges on %s\n", delay, name);
            break;
        }
        for (unsigned cls = 0; cls < BT_CLASSES; cls++) {
            const bt_stat_t *s = &stats[cls];
            if (!s->n)
                continue;
            printf("S d=%u ref=%lu cls=%s n=%lu eq=%lu", delay, (unsigned long)plan.ref,
                   bt_class_names[cls], (unsigned long)s->n, (unsigned long)s->equal);
            print_ones("D", s->data_ones, 8);
            print_ones("R", s->ref_ones, 8);
            print_ones("E", s->early_ones, 8);
            print_ones("C", s->ctrl_ones, BT_CONTROL_LINES);
            printf("\n");
        }
        if (unpaired)
            printf("X d=%u unpaired=%u\n", delay, unpaired);
    }
    printf("END\n");
}

static void print_server_stats(const bt_server_stats_t *s)
{
    printf("STAT frames=%lu ints_last=%lu ints_changed=%lu line_bad=%lu line_ref=%lu "
           "line_min=%lu line_max=%lu nmis_last=%lu restarts=%lu ram_fetches=%lu\n",
           (unsigned long)s->frames, (unsigned long)s->ints_last,
           (unsigned long)s->ints_changed, (unsigned long)s->line_bad,
           (unsigned long)s->line_ref, (unsigned long)s->line_min, (unsigned long)s->line_max,
           (unsigned long)s->nmis_last, (unsigned long)s->restarts,
           (unsigned long)s->ram_fetches);
    printf("DISPLAY chars=%lu ends=%lu jumps=%lu changed=%lu addr_late=%lu ticks=%lu\n",
           (unsigned long)s->df_chars, (unsigned long)s->df_ends, (unsigned long)s->df_jumps,
           (unsigned long)s->df_changed, (unsigned long)s->addr_late, (unsigned long)bt_ticks);
    for (unsigned i = 0; i < BT_ODD_LINES && i < s->df_changed; i++)
        printf("CHG frame=%lu chars=%lu ends=%lu jumps=%lu ints=%lu\n",
               (unsigned long)s->df_log[i][0], (unsigned long)s->df_log[i][1],
               (unsigned long)s->df_log[i][2], (unsigned long)s->df_log[i][3],
               (unsigned long)s->df_log[i][4]);
    if (s->restarts)
        printf("RESTART last in frame %lu\n", (unsigned long)s->restart_frame);
    for (unsigned i = 0; i < BT_ODD_LINES && i < s->line_bad; i++)
        printf("ODD frame=%lu line=%lu cycles=%lu\n", (unsigned long)s->odd[i][0],
               (unsigned long)s->odd[i][1], (unsigned long)s->odd[i][2]);
}

// mon <deadline> <ref> <seconds>: count read cycles whose data still changed after the
// deadline, and show the first few.
static void cmd_mon(char *args)
{
    unsigned deadline = 40, ref = 60, seconds = 10;
    if (args)
        sscanf(args, "%u %u %u", &deadline, &ref, &seconds);
    bt_plan_t plan;
    if (!bt_plan(deadline, ref, &plan) || seconds < 1 || seconds > 36000) {
        printf("mon <deadline> <ref> <seconds>\n");
        return;
    }
    printf("MON deadline=%u ref=%lu seconds=%u (any key stops)\n", deadline,
           (unsigned long)plan.ref, seconds);
    static bt_stat_t stats[BT_CLASSES];
    memset(stats, 0, sizeof stats);
    unsigned shown = 0, unpaired = 0;
    absolute_time_t end = make_timeout_time_ms(seconds * 1000u);
    absolute_time_t report = make_timeout_time_ms(1000);
    while (!time_reached(end) && getchar_timeout_us(0) == PICO_ERROR_TIMEOUT) {
        if (!capture(Z80_RD, false, &plan)) {
            printf("X timeout: no read cycles\n");
            break;
        }
        unpaired += block_accumulate(stats, &plan);
        for (unsigned i = 0; i < BLOCK && shown < 24; i++) {
            uint32_t first = low_words[i * 3 + 1], second = low_words[i * 3 + 2];
            uint32_t at_deadline = plan.delay_first ? first : second;
            uint32_t at_ref = plan.delay_first ? second : first;
            if (!((at_deadline ^ at_ref) & 0xFF))
                continue;
            uint32_t addr = bt_low_addr(low_words[i * 3]);
            printf("L addr=%04lX cls=%s early=%02lX deadline=%02lX ref=%02lX mem=%02X\n",
                   (unsigned long)addr,
                   bt_class_names[bt_classify(
                       high_words[i * 2], addr,
                       BT_PASSIVE ? (uint8_t)at_ref : bt_mem[addr & 0x7FFF])],
                   (unsigned long)(low_words[i * 3] & 0xFF), (unsigned long)(at_deadline & 0xFF),
                   (unsigned long)(at_ref & 0xFF), bt_mem[addr & 0x7FFF]);
            shown++;
        }
        if (time_reached(report)) {
            report = make_timeout_time_ms(1000);
            printf("M");
            for (unsigned cls = 0; cls < BT_CLASSES; cls++) {
                if (stats[cls].n)
                    printf(" %s=%lu/%lu", bt_class_names[cls],
                           (unsigned long)(stats[cls].n - stats[cls].equal),
                           (unsigned long)stats[cls].n);
            }
            printf(" unpaired=%u\n", unpaired);
            print_server_stats(&bt_server_stats);
        }
    }
    printf("END\n");
}


// ---- The trace: every read cycle, kept in a ring until a trigger freezes it ----
// A second pair of state machines, so that the samplers above stay as they are:
//   PIO1 counts time in a loop that also watches RD. When RD falls it tells PIO0 and
//   pushes the control lines, A4..A11 and its count;
//   PIO0 then samples GPIO0..31 twice, at two delays.
// Two DMA channels a stream: one fills the ring, the other points it back at the start.
#define TRACE_SM   1
#define TRACE_N    24576 // records: about two frames of a ZX81 showing a full screen
#define TRACE_POST 2048  // records kept after the trigger

static uint32_t trace_time[TRACE_N];      // PIO1: see bustest.h
static uint32_t trace_data[TRACE_N * 2];  // PIO0: the two samples
static uint32_t trace_reload[2];
static uint trace_time_offset, trace_data_offset;
static int trace_time_dma, trace_time_ctrl, trace_data_dma, trace_data_ctrl;
static enum { TRACE_IDLE, TRACE_RUNNING, TRACE_FROZEN } trace_state;
static uint32_t trace_y = 45, trace_osr = 25; // samples about 260 and 395 ns after RD falls
static uint32_t trace_end;      // frozen: the ring index after the newest record
static uint32_t trace_trigger;  // frozen: the ring index where the trigger was seen
static bool trace_seen;         // running: the trigger has been seen
static uint32_t trace_stall_frames;
static absolute_time_t trace_stall_since;

static uint16_t trace_time_code[9], trace_data_code[7];
static const struct pio_program trace_time_program = {trace_time_code,
                                                      count_of(trace_time_code), -1, 1, 0};
static const struct pio_program trace_data_program = {trace_data_code,
                                                      count_of(trace_data_code), -1, 1, 0};

static void trace_init(void)
{
    // PIO1. Both loops take 3 cycles a count, so the count is time.
    trace_time_code[0] = (uint16_t)pio_encode_jmp_x_dec(1);   // RD high: count,
    trace_time_code[1] = (uint16_t)pio_encode_nop();
    trace_time_code[2] = (uint16_t)pio_encode_jmp_pin(0);     // until it falls
    trace_time_code[3] = 0xC00D;                              // irq prev 5: PIO0's flag 5
    trace_time_code[4] = (uint16_t)pio_encode_in(pio_pins, 16); // GPIO24..39
    trace_time_code[5] = (uint16_t)pio_encode_in(pio_x, 16);  // the count: pushes
    trace_time_code[6] = (uint16_t)pio_encode_jmp_x_dec(7);   // RD low: count,
    trace_time_code[7] = (uint16_t)pio_encode_jmp_pin(0);     // until it rises
    trace_time_code[8] = (uint16_t)pio_encode_jmp(6);
    // PIO0
    trace_data_code[0] = (uint16_t)pio_encode_wait_irq(true, false, 5);
    trace_data_code[1] = (uint16_t)pio_encode_mov(pio_x, pio_y);
    trace_data_code[2] = (uint16_t)pio_encode_jmp_x_dec(2);
    trace_data_code[3] = (uint16_t)pio_encode_in(pio_pins, 32); // first sample
    trace_data_code[4] = (uint16_t)pio_encode_mov(pio_x, pio_osr);
    trace_data_code[5] = (uint16_t)pio_encode_jmp_x_dec(5);
    trace_data_code[6] = (uint16_t)pio_encode_in(pio_pins, 32); // second sample

    trace_time_offset = (uint)pio_add_program(pio1, &trace_time_program);
    trace_data_offset = (uint)pio_add_program(pio0, &trace_data_program);

    pio_sm_config c = pio_get_default_sm_config();
    sm_config_set_wrap(&c, trace_time_offset, trace_time_offset + count_of(trace_time_code) - 1);
    sm_config_set_in_pins(&c, 24);
    sm_config_set_jmp_pin(&c, Z80_RD);
    sm_config_set_in_shift(&c, false, true, 32);
    pio_sm_init(pio1, TRACE_SM, trace_time_offset, &c);

    c = pio_get_default_sm_config();
    sm_config_set_wrap(&c, trace_data_offset, trace_data_offset + count_of(trace_data_code) - 1);
    sm_config_set_in_pins(&c, 0);
    sm_config_set_in_shift(&c, false, true, 32);
    pio_sm_init(pio0, TRACE_SM, trace_data_offset, &c);

    trace_time_dma = dma_claim_unused_channel(true);
    trace_time_ctrl = dma_claim_unused_channel(true);
    trace_data_dma = dma_claim_unused_channel(true);
    trace_data_ctrl = dma_claim_unused_channel(true);
}

// The ring: `data` copies words from the state machine's FIFO, then chains to `ctrl`,
// which writes the start address back and so starts `data` again.
static void trace_ring(int data, int ctrl, PIO pio, uint32_t *to, uint32_t words,
                       uint32_t *reload)
{
    *reload = (uint32_t)to;
    dma_channel_config c = dma_channel_get_default_config((uint)data);
    channel_config_set_transfer_data_size(&c, DMA_SIZE_32);
    channel_config_set_read_increment(&c, false);
    channel_config_set_write_increment(&c, true);
    channel_config_set_dreq(&c, pio_get_dreq(pio, TRACE_SM, false));
    channel_config_set_chain_to(&c, (uint)ctrl);
    dma_channel_configure((uint)data, &c, to, &pio->rxf[TRACE_SM], words, false);
    c = dma_channel_get_default_config((uint)ctrl);
    channel_config_set_transfer_data_size(&c, DMA_SIZE_32);
    channel_config_set_read_increment(&c, false);
    channel_config_set_write_increment(&c, false);
    dma_channel_configure((uint)ctrl, &c, &dma_hw->ch[data].al2_write_addr_trig, reload, 1,
                          true);
}

static void trace_halt(void)
{
    // PIO1 first: it starts each record. PIO0 then finishes its two samples and the
    // DMA empties the FIFOs: well under a microsecond.
    pio_set_sm_mask_enabled(pio1, 1u << TRACE_SM, false);
    busy_wait_us(20);
    pio_set_sm_mask_enabled(pio0, 1u << TRACE_SM, false);
    busy_wait_us(20);
}

// The ring index the next record would go to.
static uint32_t trace_position(void)
{
    uint32_t at = (dma_hw->ch[trace_time_dma].write_addr - (uint32_t)trace_time) / 4;
    return at >= TRACE_N ? 0 : at;
}

static void trace_stop(void)
{
    if (trace_state == TRACE_RUNNING)
        trace_halt();
    // RP2350-E5: aborting a channel can trigger the one it chains to, which here would
    // start the first again, and dma_channel_abort() would wait for ever. So take the
    // enable bit off all four first, then abort them together.
    const int channels[4] = {trace_time_ctrl, trace_data_ctrl, trace_time_dma, trace_data_dma};
    uint32_t mask = 0;
    for (int i = 0; i < 4; i++) {
        hw_clear_bits(&dma_hw->ch[channels[i]].al1_ctrl, DMA_CH0_CTRL_TRIG_EN_BITS);
        mask |= 1u << channels[i];
    }
    dma_hw->abort = mask;
    while (dma_hw->abort & mask)
        tight_loop_contents();
    trace_state = TRACE_IDLE;
}

static void trace_start(uint32_t mask)
{
    trace_stop();
    bt_trigger.mask = 0;
    bt_trigger.fired = 0;
    memset(trace_time, 0, sizeof trace_time); // a record's time word is never 0
    memset(trace_data, 0, sizeof trace_data);
    for (int i = 0; i < 2; i++) {
        PIO pio = i ? pio1 : pio0;
        pio_sm_restart(pio, TRACE_SM);
        pio_sm_clear_fifos(pio, TRACE_SM);
    }
    pio_sm_put(pio0, TRACE_SM, trace_y);
    pio_sm_exec_wait_blocking(pio0, TRACE_SM, pio_encode_pull(false, false));
    pio_sm_exec_wait_blocking(pio0, TRACE_SM, pio_encode_mov(pio_y, pio_osr));
    pio_sm_put(pio0, TRACE_SM, trace_osr);
    pio_sm_exec_wait_blocking(pio0, TRACE_SM, pio_encode_pull(false, false));
    pio_sm_exec_wait_blocking(pio0, TRACE_SM, pio_encode_jmp(trace_data_offset));
    pio_sm_exec_wait_blocking(pio1, TRACE_SM, pio_encode_mov(pio_x, pio_null));
    pio_sm_exec_wait_blocking(pio1, TRACE_SM, pio_encode_jmp(trace_time_offset));
    pio0->irq = 1u << 5;
    trace_ring(trace_time_dma, trace_time_ctrl, pio1, trace_time, TRACE_N, &trace_reload[0]);
    trace_ring(trace_data_dma, trace_data_ctrl, pio0, trace_data, TRACE_N * 2,
               &trace_reload[1]);
    pio_set_sm_mask_enabled(pio0, 1u << TRACE_SM, true);
    pio_set_sm_mask_enabled(pio1, 1u << TRACE_SM, true);
    trace_seen = false;
    trace_stall_frames = bt_server_stats.frames;
    trace_stall_since = get_absolute_time();
    trace_state = TRACE_RUNNING;
    bt_trigger.mask = mask;
}

static const char *trigger_name(uint32_t reason)
{
    return reason == BT_TRIG_FRAME     ? "frame"
           : reason == BT_TRIG_LINE    ? "line"
           : reason == BT_TRIG_RESTART ? "restart"
           : reason == BT_TRIG_RAM     ? "ram"
           : reason == BT_TRIG_MANUAL  ? "manual"
           : reason == BT_TRIG_STALL   ? "stall"
           : reason == BT_TRIG_ADDR    ? "addr"
           : reason == BT_TRIG_WRITE   ? "write"
           : reason == BT_TRIG_READ    ? "read"
                                       : "none";
}

// Called all the time while a trace runs: freeze it TRACE_POST records after a trigger.
static void trace_poll(void)
{
    if (trace_state != TRACE_RUNNING)
        return;
    if (!bt_trigger.fired) {
        // no frame for a quarter of a second: only core 0 can see that
        uint32_t frames = bt_server_stats.frames;
        if (frames != trace_stall_frames) {
            trace_stall_frames = frames;
            trace_stall_since = get_absolute_time();
        } else if ((bt_trigger.mask & BT_TRIG_STALL) &&
                   absolute_time_diff_us(trace_stall_since, get_absolute_time()) > 250000) {
            bt_trigger.detail[0] = frames;
            bt_trigger.detail[1] = bt_trigger.detail[2] = bt_trigger.detail[3] = 0;
            bt_trigger.fired = BT_TRIG_STALL;
        }
        if (!bt_trigger.fired)
            return;
    }
    absolute_time_t now = get_absolute_time();
    if (!trace_seen) {
        trace_seen = true;
        trace_trigger = trace_position();
        trace_stall_since = now; // reused: when the trigger was seen
    }
    uint32_t since = (trace_position() + TRACE_N - trace_trigger) % TRACE_N;
    // a stalled Z80 makes no more records: don't wait for them
    if (since < TRACE_POST && absolute_time_diff_us(trace_stall_since, now) < 100000)
        return;
    trace_halt();
    trace_end = trace_position();
    uint32_t data_at = (dma_hw->ch[trace_data_dma].write_addr - (uint32_t)trace_data) / 4;
    trace_stop();
    trace_state = TRACE_FROZEN;
    printf("\nTRIGGER %s frame=%lu int=%lu a=%lu b=%lu end=%lu data_end=%lu\n",
           trigger_name(bt_trigger.fired), (unsigned long)bt_trigger.detail[0],
           (unsigned long)bt_trigger.detail[1], (unsigned long)bt_trigger.detail[2],
           (unsigned long)bt_trigger.detail[3], (unsigned long)trace_end,
           (unsigned long)data_at);
    print_server_stats(&bt_server_stats);
    printf("> ");
}

static void print_trace_state(void)
{
    printf("TRACE state=%s mask=%lx fired=%s position=%lu y=%lu osr=%lu\n",
           trace_state == TRACE_RUNNING ? "running"
           : trace_state == TRACE_FROZEN ? "frozen"
                                         : "idle",
           (unsigned long)bt_trigger.mask, trigger_name(bt_trigger.fired),
           (unsigned long)(trace_state == TRACE_RUNNING ? trace_position() : trace_end),
           (unsigned long)trace_y, (unsigned long)trace_osr);
}

// arm [mask hex] [y] [osr]: start the trace afresh with these triggers
static void cmd_arm(char *args)
{
    unsigned mask = BT_TRIG_FRAME | BT_TRIG_LINE | BT_TRIG_RESTART | BT_TRIG_STALL;
    unsigned y = trace_y, osr = trace_osr;
    if (args)
        sscanf(args, "%x %u %u", &mask, &y, &osr);
    trace_y = y;
    trace_osr = osr;
    trace_start(mask | BT_TRIG_MANUAL);
    print_trace_state();
}

// dump: the frozen trace, oldest record first
static void cmd_dump(void)
{
    if (trace_state != TRACE_FROZEN) {
        printf("No frozen trace: 'arm', then wait for a trigger or send 'trig'.\n");
        return;
    }
    uint32_t records = 0;
    for (uint32_t i = 0; i < TRACE_N; i++)
        records += trace_time[i] != 0;
    // records written after the trigger was seen are the last ones in the ring
    uint32_t after = (trace_end + TRACE_N - trace_trigger) % TRACE_N;
    uint32_t before = records > after ? records - after : 0;
    printf("DUMP records=%lu trigger_at=%lu reason=%s frame=%lu int=%lu a=%lu b=%lu khz=%u "
           "y=%lu osr=%lu\n",
           (unsigned long)records, (unsigned long)before, trigger_name(bt_trigger.fired),
           (unsigned long)bt_trigger.detail[0], (unsigned long)bt_trigger.detail[1],
           (unsigned long)bt_trigger.detail[2], (unsigned long)bt_trigger.detail[3], SYS_KHZ,
           (unsigned long)trace_y, (unsigned long)trace_osr);
    for (uint32_t i = 0; i < TRACE_N; i++) {
        uint32_t at = (trace_end + i) % TRACE_N;
        if (!trace_time[at])
            continue;
        printf("%08lx %08lx %08lx\n", (unsigned long)trace_time[at],
               (unsigned long)trace_data[at * 2], (unsigned long)trace_data[at * 2 + 1]);
    }
    printf("END\n");
}

// ---- The ZX81 ----
static void z80_reset(bool held)
{
    if (BT_PASSIVE)
        return;
    gpio_put(Z80_RST, !held);
    gpio_set_dir(Z80_RST, GPIO_OUT);
}

static void cmd_stop(void)
{
    if (BT_PASSIVE)
        return;
    z80_reset(true);
    if (running)
        multicore_reset_core1();
    running = false;
    gpio_set_dir_in_masked(0xFF);
    printf("Stopped: the Z80 is held in reset.\n");
}

static unsigned drive_ma = 2;
static bool slew_fast;
static bool on_m1; // serve opcode fetches from M1, not MREQ

static void pads_apply(void)
{
    enum gpio_drive_strength strength = drive_ma >= 12  ? GPIO_DRIVE_STRENGTH_12MA
                                        : drive_ma >= 8 ? GPIO_DRIVE_STRENGTH_8MA
                                        : drive_ma >= 4 ? GPIO_DRIVE_STRENGTH_4MA
                                                        : GPIO_DRIVE_STRENGTH_2MA;
    for (uint pin = Z80_D0; pin <= Z80_D7; pin++) {
        gpio_set_drive_strength(pin, strength);
        gpio_set_slew_rate(pin, slew_fast ? GPIO_SLEW_RATE_FAST : GPIO_SLEW_RATE_SLOW);
    }
}

static void server_start(unsigned lag_opcode, unsigned lag_display)
{
    if (BT_PASSIVE)
        return;
    bt_lag_opcode = lag_opcode;
    bt_lag_display = lag_display;
    z80_reset(true);
    memcpy(bt_mem, zx81Rom, 8192);
    memcpy(bt_mem + 8192, zx81Rom, 8192);
    memset(bt_mem + 16384, 0, 16384);
    memset(&bt_server_stats, 0, sizeof bt_server_stats);
    pads_apply();
    multicore_launch_core1(on_m1 ? bt_server_m1 : bt_server);
    running = true;
    sleep_ms(50);
    z80_reset(false);
}

// the counts, not the frame number
static void stats_zero(void)
{
    bt_server_stats.ints_changed = bt_server_stats.line_bad = 0;
    bt_server_stats.df_changed = 0;
    bt_server_stats.restarts = bt_server_stats.ram_fetches = 0;
    bt_server_stats.line_max = 0;
    bt_server_stats.line_min = ~0u;
}

// run [opcode lag] [display lag]
static void cmd_run(char *args)
{
    unsigned lag_opcode = 0, lag_display = 0;
    if (args)
        sscanf(args, "%u %u", &lag_opcode, &lag_display);
    if (running)
        cmd_stop();
    server_start(lag_opcode, lag_display);
    printf("Running: ZX81 ROM, 16K RAM, fetches from %s, data pins %u mA %s slew, lag %u/%u.\n",
           on_m1 ? "M1" : "MREQ", drive_ma, slew_fast ? "fast" : "slow", lag_opcode,
           lag_display);
}

static void cmd_peek(char *args)
{
    unsigned addr = 0x4000, length = 64;
    if (args)
        sscanf(args, "%x %u", &addr, &length);
    if (length > 1024)
        length = 1024;
    for (unsigned i = 0; i < length; i++) {
        if (!(i & 15))
            printf("%s%04X:", i ? "\n" : "", (addr + i) & 0xFFFF);
        printf(" %02X", bt_mem[(addr + i) & 0x7FFF]);
    }
    printf("\n");
}

// fill [hex]: put one character in every cell of the display file; with no argument, a
// mix of all 64 characters, inverse on alternate rows. The busiest screen there is.
// 0, or 1 + the first row that isn't 32 characters, or 100 for no display file
static unsigned screen_fill(int fixed, unsigned *d_file_out)
{
    unsigned d_file = bt_mem[0x400C] | (unsigned)bt_mem[0x400D] << 8;
    *d_file_out = d_file;
    if (d_file < 0x4000 || d_file + 24 * 33 > 0x7FFF || bt_mem[d_file] != 0x76)
        return 100;
    for (unsigned row = 0; row < 24; row++) {
        if (bt_mem[d_file + 33 + row * 33] != 0x76)
            return 1 + row;
    }
    for (unsigned row = 0; row < 24; row++) {
        for (unsigned col = 0; col < 32; col++) {
            unsigned ch = fixed >= 0 ? (unsigned)fixed
                                     : ((row * 32 + col) & 0x3F) | (row & 1 ? 0x80 : 0);
            bt_mem[d_file + 1 + row * 33 + col] = (uint8_t)ch;
        }
    }
    return 0;
}

static void cmd_fill(char *args)
{
    int fixed = args ? (int)strtoul(args, NULL, 16) & 0xBF : -1; // bit 6 marks a row's end
    unsigned d_file;
    unsigned result = screen_fill(fixed, &d_file);
    if (result == 100)
        printf("No display file at D_FILE=%04X.\n", d_file);
    else if (result)
        printf("Row %u of the display file at %04X isn't 32 characters.\n", result - 1, d_file);
    else
        printf("Filled the display file at %04X.\n", d_file);
}

// ---- A soak with the HDMI output running ----
// HSTX takes PLL_USB, so USB can't run with it. A soak restarts the firmware without
// USB, runs by itself, leaves its result in RAM that a restart doesn't clear, and
// restarts back to the console, where 'last' prints it.
#define SOAK_REQUEST 0x50A4BE61u
#define SOAK_RESULT  0x50A4D07Eu
#define SOAK_EXAMPLES 16
#define SOAK_TAIL     8 // deadlines tried in turn, a block each

typedef struct {
    uint32_t magic;
    uint32_t seconds, hdmi, prio, fill, deadline, ref, step;
    uint32_t on_m1, lag_opcode, lag_display, drive_ma, slew_fast, tick;
} soak_request_t;

typedef struct {
    uint32_t magic;
    soak_request_t request;
    uint32_t ref, fill_result, blocks, timeouts, unpaired, dvi_lines;
    uint32_t n[BT_CLASSES], late[BT_CLASSES]; // at the first deadline
    // opcode fetches of every kind, at deadline + k * step
    uint32_t tail_n[SOAK_TAIL], tail_late[SOAK_TAIL];
    uint32_t examples, example[SOAK_EXAMPLES][6]; // addr, class, early, deadline, ref, mem
    bt_server_stats_t server;
    dvi_counts_t dvi;
} soak_result_t;

static soak_request_t __uninitialized_ram(soak_request);
static soak_result_t __uninitialized_ram(soak_result);

static void soak_wait_ms(unsigned ms)
{
    for (absolute_time_t end = make_timeout_time_ms(ms); !time_reached(end); sleep_ms(2))
        dvi_sound_feed();
}

// Called from main() before USB starts. Doesn't return.
static void soak_run(void)
{
    static bt_stat_t stats[BT_CLASSES];
    soak_request_t req = soak_request;
    soak_request.magic = 0; // a crash from here on comes back to the console
    soak_result_t *res = &soak_result;
    memset(res, 0, sizeof *res);
    res->request = req;

    bt_plan_t plans[SOAK_TAIL];
    for (unsigned k = 0; k < SOAK_TAIL; k++) {
        if (!bt_plan(req.deadline + k * req.step, req.ref, &plans[k]))
            bt_plan(40 + k, 90, &plans[k]);
    }
    res->ref = plans[0].ref;
    if (req.hdmi)
        dvi_clocks_init();
    busctrl_hw->priority = req.prio;
    samplers_init();
    if (req.hdmi)
        dvi_init();
    on_m1 = req.on_m1;
    drive_ma = req.drive_ma;
    slew_fast = req.slew_fast;
    bt_tick = req.tick;
    server_start(req.lag_opcode, req.lag_display);
    soak_wait_ms(6000); // the ZX81 takes 3.5 s to build its screen
    unsigned d_file;
    res->fill_result = req.fill ? screen_fill(-1, &d_file) : 0;
    if (req.fill && !res->fill_result) { // say which run this is, on the top row
        char label[33];
        int length = snprintf(label, sizeof label, " %s PRIO %lX %s ", on_m1 ? "M1" : "MREQ",
                              req.prio, req.hdmi ? "HDMI" : "");
        for (int i = 0; i < length; i++) {
            char ch = label[i];
            bt_mem[d_file + 1 + i] = ch >= '0' && ch <= '9'   ? (uint8_t)(0x1C + ch - '0')
                                     : ch >= 'A' && ch <= 'Z' ? (uint8_t)(0x26 + ch - 'A')
                                                              : 0;
        }
    }
    soak_wait_ms(500);
    stats_zero();

    absolute_time_t end = make_timeout_time_ms(req.seconds * 1000u);
    for (unsigned k = 0; !time_reached(end); k = (k + 1) % SOAK_TAIL) {
        const bt_plan_t plan = plans[k];
        dvi_sound_feed();
        if (!capture(Z80_RD, false, &plan)) {
            res->timeouts++;
            continue;
        }
        res->blocks++;
        if (k == 0)
            res->unpaired += block_accumulate(stats, &plan);
        for (unsigned i = 0; i < BLOCK; i++) {
            uint32_t first = low_words[i * 3 + 1], second = low_words[i * 3 + 2];
            uint32_t at_deadline = plan.delay_first ? first : second;
            uint32_t at_ref = plan.delay_first ? second : first;
            uint32_t high = high_words[i * 2];
            if ((high & (HW_BIT(Z80_M1) | HW_BIT(Z80_IORQ))) != HW_BIT(Z80_IORQ))
                continue; // not an opcode fetch
            res->tail_n[k]++;
            if (!((at_deadline ^ at_ref) & 0xFF))
                continue;
            res->tail_late[k]++;
            // examples from the latest deadline that has any
            if (res->examples >= SOAK_EXAMPLES || k < SOAK_TAIL / 2)
                continue;
            uint32_t addr = bt_low_addr(low_words[i * 3]);
            unsigned cls = bt_classify(high, addr, bt_mem[addr & 0x7FFF]);
            uint32_t *e = res->example[res->examples++];
            e[0] = addr;
            e[1] = cls;
            e[2] = low_words[i * 3] & 0xFF;
            e[3] = at_deadline & 0xFF;
            e[4] = at_ref & 0xFF;
            e[5] = bt_mem[addr & 0x7FFF];
        }
    }
    for (unsigned cls = 0; cls < BT_CLASSES; cls++) {
        res->n[cls] = stats[cls].n;
        res->late[cls] = stats[cls].n - stats[cls].equal;
    }
    res->dvi_lines = dvi_lines;
    memcpy(&res->dvi, (const void *)&dvi_counts, sizeof res->dvi);
    memcpy(&res->server, (const void *)&bt_server_stats, sizeof res->server);
    z80_reset(true);
    multicore_reset_core1();
    gpio_set_dir_in_masked(0xFF);
    res->magic = SOAK_RESULT;
    watchdog_reboot(0, 0, 10);
    for (;;) {}
}

// soak <seconds> <hdmi 0|1> <priority hex> <fill 0|1> <deadline> <ref> <step> [opcode lag]
// [display lag]
static void cmd_soak(char *args)
{
    soak_request_t req = {.seconds = 30, .hdmi = 1, .prio = 0, .fill = 1, .deadline = 24,
                          .ref = 84, .step = 6};
    if (args)
        sscanf(args, "%lu %lu %lx %lu %lu %lu %lu %lu %lu", &req.seconds, &req.hdmi, &req.prio,
               &req.fill, &req.deadline, &req.ref, &req.step, &req.lag_opcode,
               &req.lag_display);
    if (req.seconds < 1 || req.seconds > 36000) {
        printf("soak <seconds> <hdmi 0|1> <priority hex> <fill 0|1> <deadline> <ref> <step> "
               "[lags]\n");
        return;
    }
    req.on_m1 = on_m1;
    req.drive_ma = drive_ma;
    req.slew_fast = slew_fast;
    req.tick = bt_tick;
    req.magic = SOAK_REQUEST;
    printf("Restarting for %lu s%s. USB comes back afterwards: then 'last'.\n", req.seconds,
           req.hdmi ? " with HDMI" : "");
    sleep_ms(50);
    if (running)
        cmd_stop();
    soak_request = req;
    soak_result.magic = 0;
    watchdog_reboot(0, 0, 10);
    for (;;) {}
}

static void cmd_last(void)
{
    const soak_result_t *r = &soak_result;
    if (r->magic != SOAK_RESULT) {
        printf("No soak result.\n");
        return;
    }
    printf("SOAK seconds=%lu hdmi=%lu prio=%lx fill=%lu deadline=%lu ref=%lu step=%lu from=%s "
           "lag=%lu/%lu drive=%lu slew=%lu tick=%lu\n",
           r->request.seconds, r->request.hdmi, r->request.prio, r->request.fill,
           r->request.deadline, r->ref, r->request.step, r->request.on_m1 ? "m1" : "mreq",
           r->request.lag_opcode, r->request.lag_display, r->request.drive_ma,
           r->request.slew_fast, r->request.tick);
    printf("TAIL");
    for (unsigned k = 0; k < SOAK_TAIL; k++)
        printf(" %lu=%lu/%lu", r->request.deadline + k * r->request.step, r->tail_late[k],
               r->tail_n[k]);
    printf("\n");
    printf("RUN blocks=%lu timeouts=%lu unpaired=%lu fill_result=%lu dvi_lines=%lu\n", r->blocks,
           r->timeouts, r->unpaired, r->fill_result, r->dvi_lines);
    printf("M");
    for (unsigned cls = 0; cls < BT_CLASSES; cls++) {
        if (r->n[cls])
            printf(" %s=%lu/%lu", bt_class_names[cls], r->late[cls], r->n[cls]);
    }
    printf("\n");
    for (unsigned i = 0; i < r->examples; i++)
        printf("L addr=%04lX cls=%s early=%02lX deadline=%02lX ref=%02lX mem=%02lX\n",
               r->example[i][0], bt_class_names[r->example[i][1] % BT_CLASSES], r->example[i][2],
               r->example[i][3], r->example[i][4], r->example[i][5]);
    print_server_stats(&r->server);
    const dvi_counts_t *d = &r->dvi;
    printf("DVI out_frames=%lu shown=%lu repeated=%lu blanked=%lu zx_frames=%lu replaced=%lu "
           "small=%lu anchor_moves=%lu slot_moves=%lu ring_max=%lu fifo_empty=%lu "
           "irq_us_max=%lu\n",
           d->out_frames, d->shown, d->repeated, d->blanked, d->zx_frames, d->replaced, d->small,
           d->anchor_moves, d->slot_moves, d->ring_max, d->fifo_empty, d->irq_us_max);
}

static void help(void)
{
    printf("\nOpenSpand Card v0.2 bus timing test (%u kHz)\n"
           "  run [a] [b]    reset the ZX81 and serve its ROM and 16K RAM; a and b make\n"
           "                 opcode bytes late on purpose, below 8000h and from 8000h up\n"
           "  stop           hold the ZX81 in reset and stop driving the bus\n"
           "  stat           what the server has seen: frames, line lengths, restarts\n"
           "  zero           clear stat's counts\n"
           "  sweep ...      line level from to step ref blocks: sample the bus at each\n"
           "                 delay after an edge (delays in %u kHz cycles)\n"
           "  mon d ref s    for s seconds, count reads still changing after delay d\n"
           "  mode <m1|mreq> start opcode fetches when M1 falls, or MREQ (then 'run')\n"
           "  tick <0|1>     core 1 takes an exception every 80 ms, as arduino-pico's does\n"
           "  drive <mA>     data pin drive: 2, 4, 8 or 12 (then 'run')\n"
           "  slew <0|1>     data pin slew: 0 slow, 1 fast (then 'run')\n"
           "  prio <0|1>     give core 1 bus priority (1 at start)\n"
           "  fill [hex]     fill the screen with one character, or with a mix of all\n"
           "  peek hex n     show served memory\n"
           "  soak s h p f d r t  restart without USB and run for s seconds: h 1 for HDMI\n"
           "                 output, p the bus priority register (hex), f 1 to fill the\n"
           "                 screen; counts opcode fetches still changing at each of 8\n"
           "                 delays from d in steps of t; then restarts to the console\n"
           "  last           the last soak's result\n"
           "  at [addr] [d]   hex: trigger 40 is an opcode fetch at addr, 80 a write\n"
           "                 there, 100 a read (of byte d, if given); no addr: off\n"
           "  arm [m] [y] [o] start a trace of every read cycle; freeze it at the first\n"
           "                 trigger in mask m (hex: 1 frame counts changed, 2 odd line,\n"
           "                 4 restart, 8 opcode from RAM, 20 no frames)\n"
           "  trig           freeze the trace now\n"
           "  dump           send the frozen trace\n"
           "  boot           restart in BOOTSEL\n"
           "%s",
           SYS_KHZ, SYS_KHZ,
           BT_PASSIVE ? "Listening image: this card never drives the bus.\n" : "");
}

static void handle(char *line)
{
    char *args = strchr(line, ' ');
    if (args)
        *args++ = 0;
    if (BT_PASSIVE && (!strcmp(line, "run") || !strcmp(line, "stop") || !strcmp(line, "soak") ||
                       !strcmp(line, "fill") || !strcmp(line, "mode") ||
                       !strcmp(line, "drive") || !strcmp(line, "slew"))) {
        printf("This is the listening image: it never drives the bus.\n");
    } else if (!strcmp(line, "arm")) {
        cmd_arm(args);
    } else if (!strcmp(line, "trig")) {
        if (trace_state == TRACE_RUNNING && !bt_trigger.fired) {
            bt_trigger.detail[0] = bt_server_stats.frames;
            bt_trigger.detail[1] = bt_trigger.detail[2] = bt_trigger.detail[3] = 0;
            bt_trigger.fired = BT_TRIG_MANUAL;
        }
    } else if (!strcmp(line, "dump")) {
        cmd_dump();
    } else if (!strcmp(line, "run")) {
        cmd_run(args);
    } else if (!strcmp(line, "stop")) {
        cmd_stop();
    } else if (!strcmp(line, "stat")) {
        print_server_stats(&bt_server_stats);
        print_trace_state();
    } else if (!strcmp(line, "zero")) {
        stats_zero();
    } else if (!strcmp(line, "soak")) {
        cmd_soak(args);
    } else if (!strcmp(line, "last")) {
        cmd_last();
    } else if (!strcmp(line, "sweep")) {
        trace_stop();
        cmd_sweep(args);
    } else if (!strcmp(line, "mon")) {
        trace_stop();
        cmd_mon(args);
    } else if (!strcmp(line, "mode") && args) {
        on_m1 = !strcmp(args, "m1");
        printf("Opcode fetches start on %s from the next 'run'.\n", on_m1 ? "M1" : "MREQ");
    } else if (!strcmp(line, "tick") && args) {
        bt_tick = atoi(args) != 0;
        printf("Core 1 %s the SysTick exception from the next 'run'.\n",
               bt_tick ? "takes" : "doesn't take");
    } else if (!strcmp(line, "drive") && args) {
        drive_ma = (unsigned)atoi(args);
        printf("Drive %u mA from the next 'run'.\n", drive_ma);
    } else if (!strcmp(line, "slew") && args) {
        slew_fast = atoi(args) != 0;
        printf("Slew %s from the next 'run'.\n", slew_fast ? "fast" : "slow");
    } else if (!strcmp(line, "prio") && args) {
        busctrl_hw->priority = atoi(args) ? BUSCTRL_BUS_PRIORITY_PROC1_BITS : 0;
        printf("Bus priority register: %08lx\n", (unsigned long)busctrl_hw->priority);
    } else if (!strcmp(line, "fill")) {
        cmd_fill(args);
    } else if (!strcmp(line, "peek")) {
        cmd_peek(args);
    } else if (!strcmp(line, "at")) {
        unsigned addr = 0x10000, data = 0x100;
        if (args)
            sscanf(args, "%x %x", &addr, &data);
        bt_trigger.data = data;
        bt_trigger.addr = addr;
        printf("AT %x %x: trigger 40 fires on an opcode fetch there, 80 on a write,"
               " 100 on a read (of that byte, if below 100)\n", addr, data);
    } else if (!strcmp(line, "boot")) {
        trace_stop();
        cmd_stop();
        reset_usb_boot(0, 0);
    } else {
        help();
    }
}

int main(void)
{
    for (uint pin = 0; pin <= Z80_CLK; pin++) {
        gpio_init(pin); // SIO, input
        gpio_disable_pulls(pin);
        // The listening image can't drive a bus pin even by mistake: the pad's output
        // is off, whatever SIO or a PIO asks for. GPIO12..19 are the HDMI socket's.
        if (BT_PASSIVE && (pin < 12 || pin > 19))
            hw_set_bits(&pads_bank0_hw->io[pin], PADS_BANK0_GPIO0_OD_BITS);
    }
    z80_reset(true);
    set_sys_clock_khz(SYS_KHZ, true);
    if (!BT_PASSIVE && soak_request.magic == SOAK_REQUEST)
        soak_run();
    busctrl_hw->priority = BUSCTRL_BUS_PRIORITY_PROC1_BITS;
    stdio_init_all();
    samplers_init();
    trace_init();
    if (BT_PASSIVE) {
        multicore_launch_core1(bt_sniffer);
        running = true;
    }

    char line[80];
    unsigned length = 0;
    bool connected = false;
    for (;;) {
        bool now = stdio_usb_connected();
        if (now && !connected) {
            sleep_ms(200);
            help();
            printf("> ");
        }
        connected = now;

        // a running trace has to be frozen within a millisecond or two of its trigger
        trace_poll();
        int ch = getchar_timeout_us(trace_state == TRACE_RUNNING ? 0 : 50000);
        if (ch == '\r' || ch == '\n') {
            if (length) {
                line[length] = 0;
                printf("\n");
                handle(line);
                length = 0;
                printf("> ");
            }
        } else if (ch == 8 || ch == 127) {
            if (length) {
                length--;
                printf("\b \b");
            }
        } else if (ch >= ' ' && ch < 127 && length < sizeof line - 1) {
            line[length++] = (char)ch;
            putchar_raw(ch);
        }
    }
}
