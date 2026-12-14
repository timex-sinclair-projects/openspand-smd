/*
What tms9918_impl.h uses from the rest of the card's firmware, for the desktop builds
(vdpshim.c, test_ports.c, test_render.c): the read map and ROM buffers behind the TMS
ROM's latch (globals_impl.h, roms_impl.h), with the custom ROM chosen.
*/
#ifndef CARDSTUBS_H
#define CARDSTUBS_H
#include <stdint.h>
#define ROM_CUSTOM 3
uint8_t *memRead[8];
uint8_t overlayRom[16384];
uint8_t zx81Rom[8192];
uint8_t romUsed = ROM_CUSTOM;
#endif
