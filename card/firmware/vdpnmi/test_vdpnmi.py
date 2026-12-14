#!/usr/bin/env python3
"""Run VDPNMI's machine code in a Z80 model (pip install z80) against the card's own
TMS9918A code (../vdptest/vdpshim.so), with every memory read going through the
card's NMI injection as core 1 would answer it, and the card's ROM (ZXpand+ tomte,
from OpenSpand_SW) for the NMI handler at 0066h.

    cc -O2 -shared -fPIC -I <OpenSpand_SW> -o ../vdptest/vdpshim.so ../vdptest/vdpshim.c
    python3 test_vdpnmi.py <OpenSpand_SW>

The model steps one instruction at a time and tells opcode fetches from other reads
itself: the first read of an instruction is a fetch, and so is the second after a CBh
or EDh (but not after DDh/FDh CBh, whose next two reads are the displacement and the
operation). DDh and FDh are steps of their own in this model.
"""
import ctypes
import os
import re
import sys

import z80

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_vdpnmi as mk  # noqa: E402

DONE = 0x7FF0               # USR returns here, to a JR $ that holds it
T_VDP = 3250000 / 60        # Z80 T-states in one of the card's frames


def card_rom(sw):
    text = open(os.path.join(sw, 'src', 'rom', 'zx81rom_zxpand_plus_tomte.h')).read()
    body = text[text.index('{') + 1:text.rindex('}')]
    rom = bytes(int(x, 16) for x in re.findall(r'0x([0-9A-Fa-f]{2})', body))
    assert len(rom) == 8192, len(rom)
    return rom


def run(rom, vdp, code, limit_frames=400, twice=0.0, seed=1):
    import random
    rng = random.Random(seed)
    vdp.shim_reset()
    m = z80.Z80Machine()
    m.set_memory_block(0x0000, rom)
    m.set_memory_block(0x4000, bytes(0x4000))
    m.set_memory_block(mk.BUSYF, bytes(12) + code)
    m.memory[DONE] = 0x18
    m.memory[DONE + 1] = 0xFE
    m.alt_af = 0x1234                     # the ROM's A', to be given back

    step = {'fetches': 1, 'first': True, 'kind': 'hl'}

    def on_read(a):
        real = m.memory[a]
        if step['fetches']:
            served = vdp.shim_m1(a, real)
            if rng.random() < twice:        # core 1 answering the same fetch again
                served = vdp.shim_m1(a, real)
            step['fetches'] -= 1
            if step['first'] and served in (0xCB, 0xED) and not (served == 0xCB and step['kind'] != 'hl'):
                step['fetches'] = 1
            step['first'] = False
            return served
        return vdp.shim_read(a, real)

    for a in range(0x10000):
        m.mark_addr(a, m.READ_MARK)
    m.set_read_callback(on_read)
    m.set_input_callback(lambda port: (lambda v: 0xFF if v < 0 else v)(vdp.shim_in(port)))
    m.set_output_callback(lambda port, v: vdp.shim_out(port, v))
    m.sp = 0x7F00
    m.memory[0x7F00] = DONE & 0xFF
    m.memory[0x7F01] = DONE >> 8
    m.pc = mk.CODE

    # frame_tick wraps now and then: count T-states step by step (a wrap loses the
    # part of a step before it, a few T-states)
    t = 0.0
    last = m.frame_tick
    next_frame = T_VDP
    frames = 0
    while m.pc != DONE:
        step.update(fetches=1, first=True, kind=m.index_rp_kind)
        m.ticks_to_stop = 1
        m.run()
        now = m.frame_tick
        t += now - last if now >= last else now
        last = now
        if m.halted:
            return m, 'halted at %04Xh' % m.pc
        if t >= next_frame:
            next_frame += T_VDP
            frames += 1
            vdp.shim_frame_end()
            if frames > limit_frames:
                return m, 'did not return'
    return m, None


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    rom = card_rom(sys.argv[1])
    vdp = ctypes.CDLL(os.environ.get('VDPSHIM') or os.path.join(HERE, '..', 'vdptest', 'vdpshim.so'))
    ok = True
    for twice in (0.0, 0.3, 1.0):
        print('fetches answered twice: %d%%' % (twice * 100))
        ok &= check(rom, vdp, twice)
    sys.exit(0 if ok else 1)


def check(rom, vdp, twice):
    m, err = run(rom, vdp, mk.assemble(), twice=twice)
    ok = err is None

    def report(name, good):
        nonlocal ok
        ok &= bool(good)
        print('%-56s %s' % (name, 'ok' if good else 'FAIL'))

    report('ran to the end%s' % ('' if err is None else ': ' + err), err is None)
    if err is None:
        mem = m.memory
        f = mem[mk.BUSYF] | mem[mk.BUSYF + 1] << 8
        n = mem[mk.BUSYN]
        report('busy: %d frames, %d NMIs' % (f, n), n in (f, f - 1) and f == 120)
        report('busy: memory and register counts agree', mem[mk.BUSYOK] == 1)
        report('halt: %d NMIs (60)' % mem[mk.HALTN], mem[mk.HALTN] == 60)
        report('IE on with F set: %d NMIs (1)' % mem[mk.EDGEN], mem[mk.EDGEN] == 1)
        report('IE off: %d NMIs (0)' % mem[mk.OFFN], mem[mk.OFFN] == 0)
        report("A' given back (%04Xh)" % m.alt_af, m.alt_af == 0x1234)
        report('stack back where it was', m.sp == 0x7F02)
    return ok


if __name__ == '__main__':
    main()
