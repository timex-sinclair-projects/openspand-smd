#!/usr/bin/env python3
"""Run VDPTEST's machine code in a Z80 model (pip install z80) against the card's own
TMS9918A port code, built from the patched OpenSpand_SW as vdpshim.so, and against
faults that the test has to find.

    cc -O2 -shared -fPIC -I <OpenSpand_SW> -o vdpshim.so vdpshim.c
    python3 test_vdptest.py
"""
import ctypes
import os
import sys

import z80

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_vdptest as mk  # noqa: E402

T_FRAME = 3250000 // 59.4   # Z80 T-states in one ZX81 frame
DONE = 0x0000               # USR returns here, to a JR $ that holds it


def machine(code, vdp, in_fault=None):
    m = z80.Z80Machine()
    m.set_memory_block(0x4000, bytes(0x4000))
    m.set_memory_block(mk.FIRST, bytes(8) + code)
    m.memory[DONE] = 0x18                 # JR $
    m.memory[DONE + 1] = 0xFE
    m.memory[0x4034] = 0xFF               # FRAMES
    m.memory[0x4035] = 0xFF

    def port_in(port):
        v = vdp.shim_in(port)
        if v < 0:
            return 0xFF
        return in_fault(port, v) if in_fault else v

    m.set_input_callback(port_in)
    m.set_output_callback(lambda port, v: vdp.shim_out(port, v))
    return m


def call(m, vdp, entry, vdp_hz=60.0):
    """USR entry: run until it returns, ticking FRAMES at 59.4 Hz and the card's frame
    flag at vdp_hz. Returns BC."""
    m.sp = 0x7F00
    m.memory[0x7F00] = DONE & 0xFF
    m.memory[0x7F01] = DONE >> 8
    m.pc = entry
    t = 0.0
    next_zx = T_FRAME
    next_vdp = 3250000 / vdp_hz if vdp_hz else None
    while m.pc != DONE:
        m.ticks_to_stop = 200
        m.run()
        t += 200
        if t >= next_zx:
            next_zx += T_FRAME
            m.memory[0x4034] = (m.memory[0x4034] - 1) & 0xFF
        if next_vdp and t >= next_vdp:
            next_vdp += 3250000 / vdp_hz
            vdp.shim_frame_end()
        assert t < 3250000 * 60, 'did not return'
    return m.bc


def main():
    lib = os.path.join(HERE, 'vdpshim.so')
    if not os.path.exists(lib):
        sys.exit('build vdpshim.so first (see the top of this file)')
    vdp = ctypes.CDLL(lib)
    vdp.shim_vram.restype = ctypes.POINTER(ctypes.c_uint8)
    code = mk.assemble()
    ok = True

    def report(name, good):
        nonlocal ok
        ok &= good
        print('%-52s %s' % (name, 'ok' if good else 'FAIL'))

    # The card's port code as it is.
    vdp.shim_reset()
    m = machine(code, vdp)
    bad = call(m, vdp, mk.VRAM)
    report('VRAM test on the card: 0 bad bytes (got %d)' % bad, bad == 0)
    f = call(m, vdp, mk.FRAMES)
    notclr, other = m.memory[mk.NOTCLR], m.memory[mk.OTHER]
    report('frame flag: %d in 120 frames, %d not cleared, other bits %02Xh'
           % (f, notclr, other), 120 <= f <= 122 and notclr == 0 and other == 0)

    # No frames at all: F never set.
    vdp.shim_reset()
    m = machine(code, vdp)
    f = call(m, vdp, mk.FRAMES, vdp_hz=0)
    report('no frame flag from the card: F count 0 (got %d)' % f, f == 0)

    # Faults the VRAM test must find.
    faults = {
        'data bit 3 reads stuck low': lambda p, v: v & ~0x08 if p & 0xFF == 0x3F else v,
        'data bit 7 reads stuck high': lambda p, v: v | 0x80 if p & 0xFF == 0x3F else v,
    }
    for name, fault in faults.items():
        vdp.shim_reset()
        m = machine(code, vdp, in_fault=fault)
        bad = call(m, vdp, mk.VRAM)
        first = m.memory[mk.FIRST] | m.memory[mk.FIRST + 1] << 8
        report('%s: found (%d bad, first at %04Xh)' % (name, bad, first), bad > 0)

    # One bad VRAM cell, changed behind the port code's back after the fill.
    vdp.shim_reset()
    vram = vdp.shim_vram()
    calls = [0]

    def corrupt(p, v):
        if p & 0xFF == 0x3F and calls[0] == 0:
            vram[0x1234] ^= 0x10
            calls[0] = 1
        return v
    m = machine(code, vdp, in_fault=corrupt)
    bad = call(m, vdp, mk.VRAM)
    first = m.memory[mk.FIRST] | m.memory[mk.FIRST + 1] << 8
    report('one bad byte at 1234h: found at %04Xh (%d bad)' % (first, bad),
           bad == 1 and first == 0x1234)

    # A read-ahead that is one byte late: every read off by one address.
    vdp.shim_reset()
    last = [None]

    def late(p, v):
        if p & 0xFF != 0x3F:
            return v
        out, last[0] = last[0], v
        return v if out is None else out
    m = machine(code, vdp, in_fault=late)
    bad = call(m, vdp, mk.VRAM)
    report('read-ahead one byte late: found (%d bad)' % bad, bad > 0)

    # The FAST-mode rate: the poll loop is 33 T-states and one IN (7Fh) each, so a
    # flag every n INs is a flag every 33n T-states. The formula must give the rate back.
    for hz in (60.0, 50.0, 71.0):
        vdp.shim_reset()
        m = machine(code, vdp)
        every = round(3250000 / hz / 33)
        ins = [0]

        def port_in(port, every=every, ins=ins):
            if port & 0xFF == 0x7F:
                ins[0] += 1
                if ins[0] % every == 0:
                    vdp.shim_frame_end()
            v = vdp.shim_in(port)
            return 0xFF if v < 0 else v
        m.set_input_callback(port_in)
        n = call(m, vdp, mk.RATE, vdp_hz=0)
        got = int(975000000 / (33 * n + 240) + 0.5) / 10
        report('F per second at %.0f Hz: %.1f (N %d)' % (hz, got, n), abs(got - hz) < 0.3)

    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
