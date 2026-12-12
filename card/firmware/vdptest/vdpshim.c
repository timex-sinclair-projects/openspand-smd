/*
The card's TMS9918A port code (tms9918_impl.h, from the patched OpenSpand_SW) as a
shared library, so test_vdptest.py can drive it from a Z80 model the way core 1 does.

    cc -O2 -shared -fPIC -I <OpenSpand_SW> -o vdpshim.so vdpshim.c
*/
#define __force_inline static inline
#include "tms9918_impl.h"

void shim_reset(void) { vdp_reset(); }
void shim_frame_end(void) { vdp_frame_end(); }

// IN: as iorq_rd, the byte first and the side effects after.
int shim_in(int port)
{
    switch (port & 0xFF) {
    case VDP_DATA: {
        uint8_t b = vdp_data_read();
        vdp_data_read_done();
        return b;
    }
    case VDP_CTRL: {
        uint32_t f = vdpFrames, c = vdpCollisions, s = vdpFifth;
        uint8_t b = vdp_status(f, c, s);
        vdp_status_read_done(f, c, s);
        return b;
    }
    }
    return -1;      // not the VDP's
}

void shim_out(int port, int value)
{
    switch (port & 0xFF) {
    case VDP_DATA: vdp_data_write((uint8_t)value); break;
    case VDP_CTRL: vdp_ctrl_write((uint8_t)value); break;
    }
}

uint8_t *shim_vram(void) { return vdp.vram; }
