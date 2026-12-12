/*
The card's TMS9918A port code (tms9918_impl.h) and line renderer (tms9918_render.h),
from the patched OpenSpand_SW, as a shared library, so test_vdptest.py and
../vdppic/test_vdppic.py can drive them from a Z80 model the way the two cores do.

    cc -O2 -shared -fPIC -I <OpenSpand_SW> -o vdpshim.so vdpshim.c
*/
#define __force_inline static inline
#define __not_in_flash_func(f) f
#include "tms9918_impl.h"
#include "tms9918_render.h"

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
    case VDP_RENDER_US:
        return vdpRenderUs;
    case VDP_RENDER_LATE:
        return vdpRenderLate;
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

// Core 0's part of one frame: draw all 192 lines into pix (256 x 192 colour numbers),
// then end the frame.
void shim_render_frame(uint8_t *pix)
{
    for (unsigned y = 0; y < TMS_H; y++)
        tms_line(y, pix + y * TMS_W);
    vdp_frame_end();
}
