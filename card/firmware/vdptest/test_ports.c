/*
Desktop test of the card's TMS9918A port handling (tms9918_impl.h, from the patched
OpenSpand_SW) against vrEmuTms9918 (https://github.com/visrealm/vrEmuTms9918, MIT).

Both get the same long random run of OUT (3Fh), OUT (7Fh) and IN (3Fh), and every
read, register, the address and all of VRAM must agree. The status register is tested
on its own, as the card's status comes from frame and sprite counts, not a renderer.

    cc -O2 -I <OpenSpand_SW> -I <vrEmuTms9918>/src -o test_ports test_ports.c \
        <vrEmuTms9918>/src/vrEmuTms9918.c && ./test_ports
*/
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>

#define __force_inline static inline
#define VDP_SERVES(a) ((a) < 0x8000)    // the card's ROM and RAM, as in a TS1000
#include "cardstubs.h"
#include "tms9918_impl.h"
#include "vrEmuTms9918.h"

static int failures;

#define CHECK(cond, ...) do { if (!(cond)) { failures++; \
    if (failures < 20) { printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } } while (0)

static uint32_t rng = 12345;
static uint32_t rnd(void) { rng = rng * 1103515245u + 12345u; return rng >> 8; }

// One IN (3Fh) as the bus handler does it: the byte, then the side effects.
static uint8_t card_in_data(void)
{
    uint8_t b = vdp_data_read();
    vdp_data_read_done();
    return b;
}

static uint8_t card_in_status(void)
{
    uint32_t f = vdpFrames, c = vdpCollisions, s = vdpFifth;
    uint8_t b = vdp_status(f, c, s);
    vdp_status_read_done(f, c, s);
    return b;
}

static void test_against_vremu(void)
{
    VrEmuTms9918 *ref = vrEmuTms9918New();
    vdp_reset();
    // The same VRAM in both to start with: address 0 for writing, then all 16K.
    vrEmuTms9918WriteAddr(ref, 0x00); vrEmuTms9918WriteAddr(ref, 0x40);
    vdp_ctrl_write(0x00); vdp_ctrl_write(0x40);
    for (unsigned i = 0; i < VDP_VRAM_SIZE; i++) {
        uint8_t b = (uint8_t)rnd();
        vrEmuTms9918WriteData(ref, b);
        vdp_data_write(b);
    }

    for (unsigned step = 0; step < 5000000; step++) {
        uint32_t r = rnd();
        uint8_t b = (uint8_t)(r >> 8);
        switch (r % 10) {
        case 0: case 1: case 2:                 // OUT (3Fh)
            vrEmuTms9918WriteData(ref, b);
            vdp_data_write(b);
            break;
        case 3: case 4: case 5: {               // IN (3Fh)
            uint8_t want = vrEmuTms9918ReadData(ref), got = card_in_data();
            CHECK(want == got, "step %u: IN 3Fh gave %02X, want %02X", step, got, want);
            break;
        }
        case 6: case 7:                          // a lone OUT (7Fh): latch or second byte
            vrEmuTms9918WriteAddr(ref, b);
            vdp_ctrl_write(b);
            break;
        case 8: {                                // a whole control pair
            uint8_t hi = (uint8_t)(r >> 16);
            if ((r >> 24) & 1)
                hi = 0x80 | (hi & 0x07);         // a register write
            vrEmuTms9918WriteAddr(ref, b); vrEmuTms9918WriteAddr(ref, hi);
            vdp_ctrl_write(b); vdp_ctrl_write(hi);
            break;
        }
        case 9:                                  // IN (7Fh): only its effect on the latch
            vrEmuTms9918ReadStatus(ref);
            card_in_status();
            break;
        }
        if ((step & 0xFFFF) == 0) {
            for (int i = 0; i < 8; i++)
                CHECK(vrEmuTms9918RegValue(ref, i) == vdp.reg[i], "step %u: R%d %02X, want %02X",
                      step, i, vdp.reg[i], vrEmuTms9918RegValue(ref, i));
        }
    }
    for (unsigned a = 0; a < VDP_VRAM_SIZE; a++)
        CHECK(vrEmuTms9918VramValue(ref, a) == vdp.vram[a], "VRAM %04X: %02X, want %02X",
              a, vdp.vram[a], vrEmuTms9918VramValue(ref, a));
    for (int i = 0; i < 8; i++)
        CHECK(vrEmuTms9918RegValue(ref, i) == vdp.reg[i], "R%d at the end", i);
    // The next read must agree too, which also checks the address and read-ahead byte.
    CHECK(vrEmuTms9918ReadData(ref) == card_in_data(), "final read");
    vrEmuTms9918Destroy(ref);
}

static void test_status(void)
{
    vdpFrames = vdpCollisions = vdpFifth = 0;
    vdp_reset();
    CHECK(card_in_status() == 0x00, "status after reset");

    vdp_frame_end();
    CHECK((card_in_status() & 0xE0) == VDP_STATUS_F, "F after a frame");
    CHECK((card_in_status() & 0xE0) == 0, "F cleared by reading");

    vdp_frame_end(); vdp_frame_end();
    CHECK((card_in_status() & 0xE0) == VDP_STATUS_F, "F after two frames");
    CHECK((card_in_status() & 0xE0) == 0, "two frames: one read clears");

    vdpCollisions++;
    vdpFifth = (1u << 8) | 7;
    uint8_t s = card_in_status();
    CHECK(s == (VDP_STATUS_5S | VDP_STATUS_C | 7), "5S + C + sprite 7: %02X", s);
    s = card_in_status();
    CHECK(s == 7, "5S and C cleared, number kept: %02X", s);

    // A frame that ends between the byte and the end of the cycle is not lost.
    uint32_t f = vdpFrames, c = vdpCollisions, x = vdpFifth;
    uint8_t b = vdp_status(f, c, x);
    vdp_frame_end();
    vdp_status_read_done(f, c, x);
    CHECK(!(b & VDP_STATUS_F), "no F before the frame");
    CHECK(card_in_status() & VDP_STATUS_F, "F from the frame during the read");

    // Status read clears the control latch: a lone first byte then a pair.
    vdp_ctrl_write(0x12);
    card_in_status();
    vdp_ctrl_write(0x34); vdp_ctrl_write(0x81);
    CHECK(vdp.reg[1] == 0x34, "latch cleared by status read: R1 %02X", vdp.reg[1]);
}

static void test_rom_sequences(void)
{
    // What the TMS ROM does: RST 38h writes DE (E first) to 7Fh.
    vdp_reset();
    const uint16_t init[8] = {0x8000, 0x81C0, 0x8201, 0x8340, 0x8405, 0x8504, 0x8600, 0x87F1};
    for (int i = 0; i < 8; i++) {
        vdp_ctrl_write(init[i] & 0xFF);
        vdp_ctrl_write(init[i] >> 8);
    }
    const uint8_t want[8] = {0x00, 0xC0, 0x01, 0x40, 0x05, 0x04, 0x00, 0xF1};
    for (int i = 0; i < 8; i++)
        CHECK(vdp.reg[i] == want[i], "init R%d %02X", i, vdp.reg[i]);
    // EINT then DINT.
    vdp_ctrl_write(0xE0); vdp_ctrl_write(0x81);
    CHECK(vdp.reg[1] & VDP_R1_IE, "EINT sets IE");
    vdp_ctrl_write(0xC0); vdp_ctrl_write(0x81);
    CHECK(!(vdp.reg[1] & VDP_R1_IE), "DINT clears IE");
    // The display copy: DE = 4400h, then OUTI to 3Fh from 0400h on.
    vdp_ctrl_write(0x00); vdp_ctrl_write(0x44);
    for (int i = 0; i < 32; i++)
        vdp_data_write((uint8_t)(0x26 + i));
    CHECK(vdp.vram[0x0400] == 0x26 && vdp.vram[0x041F] == 0x45 && vdp.addr == 0x0420,
          "display copy lands at 0400h");
    // Reading it back: address 0400h for reading, then IN (3Fh).
    vdp_ctrl_write(0x00); vdp_ctrl_write(0x04);
    CHECK(card_in_data() == 0x26 && card_in_data() == 0x27, "read back from 0400h");
    // The address wraps at 16K.
    vdp_ctrl_write(0xFF); vdp_ctrl_write(0x7F);
    vdp_data_write(0xAA); vdp_data_write(0xBB);
    CHECK(vdp.vram[0x3FFF] == 0xAA && vdp.vram[0x0000] == 0xBB, "wrap at 3FFFh");
}

int main(void)
{
    test_rom_sequences();
    test_status();
    test_against_vremu();
    if (failures) {
        printf("%d failures\n", failures);
        return 1;
    }
    printf("all passed\n");
    return 0;
}
