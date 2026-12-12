// SPDX-License-Identifier: GPL-3.0-or-later
// Host test for chroma.h, run from firmware/chromatest:
//   mkdir -p build && cc -std=c11 -Wall -o build/test_chroma test/test_chroma.c && build/test_chroma
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../chroma.h"

static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); \
    printf(__VA_ARGS__); printf("\n"); } } while (0)

// The values the Chroma 81 BASIC examples write to port 7FEFh.
static void test_port(void)
{
    uint8_t charMode = 39, attrMode = 53; // 32 + 7; 32 + 16 + 5
    CHECK((charMode & CHROMA_PORT_ON) && !(charMode & CHROMA_PORT_ATTR), "39: on, char code");
    CHECK((attrMode & CHROMA_PORT_ON) && (attrMode & CHROMA_PORT_ATTR), "53: on, attribute");
    CHECK(chroma_border(charMode) == 0x77, "39: dull white border, %02x", chroma_border(charMode));
    CHECK(chroma_border(attrMode) == 0x55, "53: dull cyan border, %02x", chroma_border(attrMode));
    CHECK((CHROMA_PORT_READ & CHROMA_PORT_ON) == 0, "a read says colour is there");
    CHECK((0xFF & CHROMA_PORT_BITS) == 0x3F, "bits 6 and 7 are not kept");
}

// Character code mode: 8 bytes a character, normal 0..63 then inverse 128..191.
static void test_char_table(void)
{
    static const struct { uint8_t code; uint32_t row; uint16_t addr; } t[] = {
        {0, 0, 0xC000}, {1, 0, 0xC008}, {1, 7, 0xC00F}, {63, 7, 0xC1FF},
        {128, 0, 0xC200}, {129, 3, 0xC20B}, {191, 7, 0xC3FF},
        {0x26, 9, 0xC131}, // 'A' on row 1: the row counter only counts to 7
    };
    for (unsigned i = 0; i < sizeof t / sizeof t[0]; i++) {
        uint16_t a = chroma_attr_addr(CHROMA_PORT_ON, 0xC000, t[i].code, t[i].row);
        CHECK(a == t[i].addr, "code %u row %u: %04x, want %04x", t[i].code, t[i].row, a,
              t[i].addr);
    }
    // All 128 characters and their rows fill C000h..C3FFh exactly once.
    static uint8_t seen[0x400];
    memset(seen, 0, sizeof seen);
    for (unsigned code = 0; code < 256; code++) {
        if ((code & 0x40) != 0)
            continue; // not a character the ZX81 shows
        for (unsigned row = 0; row < 8; row++) {
            uint16_t a = chroma_attr_addr(CHROMA_PORT_ON, 0xC000, code, row);
            CHECK(a >= 0xC000 && a < 0xC400, "code %u row %u outside the table", code, row);
            if (a >= 0xC000 && a < 0xC400)
                seen[a - 0xC000]++;
        }
    }
    for (unsigned i = 0; i < sizeof seen; i++)
        CHECK(seen[i] == 1, "table byte %u used %u times", i, seen[i]);
}

// Attribute mode: C000h | DFILE + n. The ZX81 runs the display file 8000h higher.
static void test_attr_file(void)
{
    const uint16_t dfiles[] = {0x4000, 0x4404, 0x7C00};
    for (unsigned d = 0; d < sizeof dfiles / sizeof dfiles[0]; d++) {
        for (uint16_t n = 1; n < 793; n += 33) {
            uint16_t m1 = (uint16_t)(dfiles[d] + n + 0x8000);
            uint16_t want = (uint16_t)(CHROMA_RAM | (dfiles[d] + n));
            uint16_t a = chroma_attr_addr(CHROMA_PORT_ON | CHROMA_PORT_ATTR, m1, 0x26, 3);
            CHECK(a == want, "DFILE %04x + %u: %04x, want %04x", dfiles[d], n, a, want);
        }
    }
}

// G R B, then bright. Dull is 69%: 5 of 7 for red and green, 2 of 3 for blue.
static void test_palette(void)
{
    static const struct { unsigned c; uint8_t rgb; const char *name; } t[] = {
        {0, 0x00, "black"}, {8, 0x00, "bright black"},
        {1, 0x02, "blue"}, {2, 0xA0, "red"}, {4, 0x14, "green"}, {7, 0xB6, "white"},
        {9, 0x03, "bright blue"}, {10, 0xE0, "bright red"}, {12, 0x1C, "bright green"},
        {5, 0x16, "cyan"}, {6, 0xB4, "yellow"}, {3, 0xA2, "magenta"},
        {15, 0xFF, "bright white"},
    };
    for (unsigned i = 0; i < sizeof t / sizeof t[0]; i++)
        CHECK(chroma_rgb332(t[i].c) == t[i].rgb, "%s: %02x, want %02x", t[i].name,
              chroma_rgb332(t[i].c), t[i].rgb);
}

// One cell as the line renderer draws it: a frame byte expanded to 16 doubled pixels,
// 1 bits (paper) white and 0 bits (ink) black, then coloured.
static void test_mix(void)
{
    uint8_t frame = 0xC3;              // two paper pixels, four ink, two paper
    uint8_t attr = 0x7A;               // ink bright red, paper dull white
    uint32_t ink = chroma_rgb332(attr & 0x0F) * 0x01010101u;
    uint32_t paper = chroma_rgb332(attr >> 4) * 0x01010101u;
    uint8_t px[16];
    for (unsigned w = 0; w < 4; w++) {
        uint8_t mask[4];
        for (unsigned j = 0; j < 4; j++)
            mask[j] = (frame & (0x80 >> ((w * 4 + j) / 2))) ? 0xFF : 0x00;
        uint32_t m;
        memcpy(&m, mask, 4);
        uint32_t out = chroma_mix(m, ink, paper);
        memcpy(&px[w * 4], &out, 4);
    }
    for (unsigned i = 0; i < 16; i++) {
        uint8_t want = (i / 2 < 2 || i / 2 >= 6) ? 0xB6 : 0xE0;
        CHECK(px[i] == want, "pixel %u: %02x, want %02x", i, px[i], want);
    }
}

// This copy of chroma.h must be the one card-pins.patch adds.
static void test_matches_patch(void)
{
    FILE *p = fopen("../card-pins.patch", "r"), *h = fopen("chroma.h", "r");
    if (!p || !h) {
        CHECK(0, "run from firmware/chromatest: can't open the patch or chroma.h");
        if (p) fclose(p);
        if (h) fclose(h);
        return;
    }
    static char fromPatch[16384], fromFile[16384], line[512];
    size_t np = 0;
    int in = 0;
    while (fgets(line, sizeof line, p)) {
        if (!strncmp(line, "diff ", 5)) {
            in = strstr(line, " b/chroma.h") != NULL;
            continue;
        }
        if (in && line[0] == '+' && strncmp(line, "+++ ", 4)) {
            size_t n = strlen(line + 1);
            if (np + n < sizeof fromPatch) {
                memcpy(fromPatch + np, line + 1, n);
                np += n;
            }
        }
    }
    size_t nf = fread(fromFile, 1, sizeof fromFile - 1, h);
    fclose(p);
    fclose(h);
    CHECK(np > 0, "the patch adds no chroma.h");
    CHECK(np == nf && !memcmp(fromPatch, fromFile, nf), "chroma.h differs from the patch's");
}

int main(void)
{
    test_port();
    test_char_table();
    test_attr_file();
    test_palette();
    test_mix();
    test_matches_patch();
    if (fails) {
        printf("%d failed\n", fails);
        return 1;
    }
    printf("chroma: all passed\n");
    return 0;
}
