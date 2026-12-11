// SPDX-License-Identifier: GPL-3.0-or-later
// Host test for bustest.h: cc -I.. -o /tmp/test_decode test/test_decode.c && /tmp/test_decode
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "../bustest.h"

// what each sampler would see for a bus state
static uint32_t low_word(uint32_t addr, uint32_t data)
{
    uint32_t w = (data & 0xFF) | (addr & 0xF) << Z80_ADDR_LO_SHIFT;
    for (unsigned a = 4; a <= 15; a++) // A4 on GPIO31 down to A15 on GPIO20
        w |= (addr >> a & 1) << (35 - a);
    return w;
}

static uint32_t high_word(uint32_t addr, uint32_t low_lines)
{
    uint32_t w = 0x1FFu << 16; // all control lines and the clock high
    for (unsigned a = 4; a <= 15; a++)
        w |= (addr >> a & 1) << (35 - a - 16);
    return w & ~low_lines;
}

int main(void)
{
    static uint8_t mem[32768];
    mem[0x407D] = 0x76;
    mem[0x407E] = 0x00;
    mem[0x407F] = 0x2D;

    for (uint32_t addr = 0; addr < 0x10000; addr += 0x0123) {
        assert(bt_low_addr(low_word(addr, 0xA5)) == addr);
        assert(bt_high_addr(high_word(addr, 0)) == (addr & 0xFFF0));
    }
    assert(bt_low_addr(low_word(0xFFFF, 0)) == 0xFFFF);

    uint32_t fetch = HW_BIT(Z80_M1) | HW_BIT(Z80_MREQ) | HW_BIT(Z80_RD);
#define bt_classify(high, addr, mem) bt_classify(high, addr, (mem)[(addr) & 0x7FFF])
    assert(bt_classify(high_word(0x0038, fetch), 0x0038, mem) == BT_OPCODE);
    assert(bt_classify(high_word(0xC07D, fetch), 0xC07D, mem) == BT_DF_CTRL);
    assert(bt_classify(high_word(0xC07E, fetch), 0xC07E, mem) == BT_DF_SPACE);
    assert(bt_classify(high_word(0xC07F, fetch), 0xC07F, mem) == BT_DF_CHAR);
    assert(bt_classify(high_word(0xC07F, fetch | HW_BIT(Z80_HALT)), 0xC07F, mem) == BT_HALTED);
    assert(bt_classify(high_word(0x4000, HW_BIT(Z80_MREQ) | HW_BIT(Z80_RD)), 0x4000, mem) == BT_MEM);
    assert(bt_classify(high_word(0xFEFE, HW_BIT(Z80_IORQ) | HW_BIT(Z80_RD)), 0xFEFE, mem) == BT_IO);
    assert(bt_classify(high_word(0x0038, HW_BIT(Z80_IORQ) | HW_BIT(Z80_M1)), 0x0038, mem) == BT_IO);
    assert(bt_classify(high_word(0x1234, 0), 0x1234, mem) == BT_OTHER);

    // one display character: data 2Dh at the delay, 00h (a forced NOP) at the reference
    bt_stat_t stats[BT_CLASSES];
    memset(stats, 0, sizeof stats);
    uint32_t trigger = high_word(0xC07F, fetch);
    int cls = bt_accumulate(stats, trigger, trigger, low_word(0xC07F, 0xFF), low_word(0xC07F, 0x2D),
                            low_word(0xC07F, 0x00), mem);
    assert(cls == BT_DF_CHAR && stats[BT_DF_CHAR].n == 1 && stats[BT_DF_CHAR].equal == 0);
    assert(stats[BT_DF_CHAR].data_ones[0] == 1 && stats[BT_DF_CHAR].data_ones[1] == 0);
    assert(stats[BT_DF_CHAR].early_ones[7] == 1 && stats[BT_DF_CHAR].ref_ones[0] == 0);
    assert(stats[BT_DF_CHAR].ctrl_ones[0] == 1);  // HALT high
    assert(stats[BT_DF_CHAR].ctrl_ones[1] == 0);  // MREQ low
    assert(stats[BT_DF_CHAR].ctrl_ones[8] == 1);  // clock high
    // samplers on different cycles
    assert(bt_accumulate(stats, high_word(0x0100, fetch), 0, low_word(0x0200, 0), 0, 0, mem) == -1);

    bt_plan_t p;
    assert(!bt_plan(5, 60, &p));
    assert(bt_plan(6, 60, &p) && p.delay_first && p.low_y == 0 && p.low_osr == 51 && p.high_y == 1);
    assert(bt_plan(100, 60, &p) && !p.delay_first && p.low_y == 54 && p.low_osr == 37 && p.ref == 60);
    assert(bt_plan(60, 60, &p) && !p.delay_first && p.ref == 57 && p.low_osr == 0);
    assert(bt_plan(7, 8, &p) && p.delay_first && p.ref == 10);
    for (uint32_t d = 6; d < 200; d++) {
        assert(bt_plan(d, 60, &p));
        uint32_t first = BT_MIN_DELAY + p.low_y, second = first + BT_MIN_GAP + p.low_osr;
        assert((p.delay_first ? first : second) == d && (p.delay_first ? second : first) == p.ref);
        assert(5 + p.high_y == d);
    }
    printf("test_decode: ok\n");
    return 0;
}
