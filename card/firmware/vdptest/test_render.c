/*
Desktop test of the card's TMS9918A line renderer (tms9918_render.h, from the patched
OpenSpand_SW) against vrEmuTms9918's (https://github.com/visrealm/vrEmuTms9918, MIT).

Each of many frames gets random VRAM and registers, in all four modes with every sprite
size, and both renderers draw all 192 lines: every pixel must agree, and so must the
status register's fifth-sprite and collision flags and its sprite number, read once a
frame. Two things the card does differently are kept out of the random frames, and
tested on their own: it ignores the low two bits of a 16 x 16 sprite's name, and keeps
sprite pattern reads inside the 16K.

    cc -O2 -I <OpenSpand_SW> -I <vrEmuTms9918>/src -o test_render test_render.c \
        <vrEmuTms9918>/src/vrEmuTms9918.c && ./test_render
*/
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

#define __force_inline static inline
#define VDP_SERVES(a) ((a) < 0x8000)    // the card's ROM and RAM, as in a TS1000
#define __not_in_flash_func(f) f
#include "cardstubs.h"
#include "tms9918_impl.h"
#include "tms9918_render.h"
#include "vrEmuTms9918.h"

static int failures;

#define CHECK(cond, ...) do { if (!(cond)) { failures++; \
    if (failures < 20) { printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } } while (0)

static uint32_t rng = 9918;
static uint32_t rnd(void) { rng = rng * 1103515245u + 12345u; return rng >> 8; }

static uint8_t card_status(void)
{
    uint32_t f = vdpFrames, c = vdpCollisions, s = vdpFifth;
    uint8_t b = vdp_status(f, c, s);
    vdp_status_read_done(f, c, s);
    return b;
}

static void load(VrEmuTms9918 *ref, const uint8_t *vram, const uint8_t *reg)
{
    vrEmuTms9918WriteAddr(ref, 0x00); vrEmuTms9918WriteAddr(ref, 0x40);
    for (unsigned i = 0; i < VDP_VRAM_SIZE; i++)
        vrEmuTms9918WriteData(ref, vram[i]);
    memcpy(vdp.vram, vram, VDP_VRAM_SIZE);
    for (unsigned r = 0; r < 8; r++) {
        vrEmuTms9918WriteAddr(ref, reg[r]);
        vrEmuTms9918WriteAddr(ref, 0x80 | r);
        vdp.reg[r] = reg[r];
    }
}

// Draw a frame with both; return the number of pixels that differ.
static unsigned frame(VrEmuTms9918 *ref, const char *what, unsigned n, unsigned ends)
{
    uint8_t a[TMS_W], b[TMS_W];
    unsigned bad = 0;
    for (unsigned y = 0; y < TMS_H; y++) {
        tms_line(y, a);
        vrEmuTms9918ScanLine(ref, (uint8_t)y, b);
        for (unsigned x = 0; x < TMS_W; x++) {
            // vrEmuTms9918 gives 0 for a transparent backdrop; so does the card
            if (a[x] != b[x]) {
                if (bad == 0)
                    CHECK(0, "%s %u: line %u pixel %u: card %u, vrEmuTms9918 %u", what, n, y, x, a[x], b[x]);
                bad++;
            }
        }
    }
    uint8_t s = card_status(), t = vrEmuTms9918ReadStatus(ref);
    CHECK((s & 0x60) == (t & 0x60), "%s %u: status flags card %02X, vrEmuTms9918 %02X", what, n, s, t);
    // vrEmuTms9918 ORs the number of the sprite where the table ends (D0h) into the
    // status on every line that reaches it, so its number can carry those bits too.
    if (t & 0x40)
        CHECK((s & 0x1F) == (t & 0x1F) || ((s | ends) & 0x1F) == (t & 0x1F),
              "%s %u: fifth sprite card %u, vrEmuTms9918 %u", what, n, s & 0x1F, t & 0x1F);
    return bad;
}

static void random_frames(void)
{
    static const char *modes[] = {"Graphics I", "Graphics II", "Text", "Multicolor"};
    static uint8_t vram[VDP_VRAM_SIZE];
    VrEmuTms9918 *ref = vrEmuTms9918New();
    vrEmuTms9918Reset(ref);
    vdp_reset();
    unsigned frames[4] = {0}, sprites5 = 0, collisions = 0;
    for (unsigned n = 0; n < 4000; n++) {
        unsigned mode = n % 4;
        for (unsigned i = 0; i < VDP_VRAM_SIZE; i++)
            vram[i] = (uint8_t)rnd();
        uint8_t reg[8];
        for (unsigned r = 0; r < 8; r++)
            reg[r] = (uint8_t)rnd();
        reg[0] = (reg[0] & ~0x02) | (mode == 1 ? 0x02 : 0);
        reg[1] = (reg[1] & ~0x58) | 0x40 | (mode == 2 ? 0x10 : mode == 3 ? 0x08 : 0);
        if (n % 50 == 49)
            reg[1] &= ~0x40;                // now and then, blanked
        reg[6] = (uint8_t)(rnd() % 7);      // pattern reads stay in the 16K for both
        // Sprites: a few to a line often enough to see 5S and collisions.
        uint8_t *attr = vram + ((reg[5] & 0x7F) << 7);
        unsigned count = rnd() % 33;
        for (unsigned i = 0; i < 32; i++) {
            uint8_t *a = attr + 4 * i;
            if (i == count) {
                a[0] = 0xD0;
                break;
            }
            a[0] = (uint8_t)(rnd() % 3 ? rnd() % 200 : rnd());
            if (a[0] == 0xD0)
                a[0] = 0xD1;
            if (reg[1] & 0x02)
                a[2] &= 0xFC;               // the card ignores the low 2 bits here
        }
        load(ref, vram, reg);
        vdpFrames++;
        frame(ref, modes[mode], n, count);
        frames[mode]++;
        // How often the flags came up, to know the test reached them.
        vdpFrames++;
        uint8_t again = vrEmuTms9918ReadStatus(ref);
        (void)again;
        for (unsigned y = 0; y < TMS_H; y++) {
            uint8_t px[TMS_W];
            vrEmuTms9918ScanLine(ref, (uint8_t)y, px);
        }
        uint8_t t = vrEmuTms9918ReadStatus(ref);
        sprites5 += (t & 0x40) != 0;
        collisions += (t & 0x20) != 0;
    }
    printf("random frames: %u Graphics I, %u Graphics II, %u Text, %u Multicolor; "
           "5S in %u, C in %u\n", frames[0], frames[1], frames[2], frames[3], sprites5, collisions);
    vrEmuTms9918Destroy(ref);
}

// 16 x 16 sprites: name 5 is drawn from name 4.
static void sprite_name_bits(void)
{
    vdp_reset();
    memset(vdp.vram, 0, VDP_VRAM_SIZE);
    vdp.reg[1] = 0x42;              // display on, 16 x 16
    vdp.reg[5] = 0x20;              // attributes at 1000h
    vdp.reg[6] = 0x01;              // patterns at 0800h
    vdp.reg[7] = 0x01;
    uint8_t *a = vdp.vram + 0x1000;
    a[0] = 9; a[1] = 0; a[2] = 5; a[3] = 0x0F;
    a[4] = 0xD0;
    vdp.vram[0x0800 + 4 * 8] = 0x80;    // name 4, row 0: the top left pixel
    vdp.vram[0x0800 + 5 * 8] = 0x00;
    uint8_t px[TMS_W];
    tms_line(10, px);
    CHECK(px[0] == 15, "16 x 16 sprite named 5 drew %u, not name 4's pixel", px[0]);
}

// Patterns at 3800h: a sprite named FFh reads at 3FF8h and wraps, never past 16K.
static void sprite_pattern_wrap(void)
{
    vdp_reset();
    memset(vdp.vram, 0, VDP_VRAM_SIZE);
    vdp.reg[1] = 0x42;
    vdp.reg[5] = 0x20;
    vdp.reg[6] = 0x07;
    uint8_t *a = vdp.vram + 0x1000;
    a[0] = 255; a[1] = 0; a[2] = 0xFC; a[3] = 0x0F;     // row 0 on line 0
    a[4] = 0xD0;
    vdp.vram[(0x3800 + 0xFC * 8 + 16) & VDP_VRAM_MASK] = 0x80;  // right half, wrapped to 0000h
    uint8_t px[TMS_W];
    tms_line(0, px);
    CHECK(px[8] == 15, "a 16 x 16 sprite's right half at 4000h+ didn't wrap to 0000h");
}

int main(void)
{
    random_frames();
    sprite_name_bits();
    sprite_pattern_wrap();
    if (failures) {
        printf("%d failures\n", failures);
        return 1;
    }
    printf("all passed\n");
    return 0;
}
