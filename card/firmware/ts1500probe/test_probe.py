#!/usr/bin/env python3
"""Run the probe in a Z80 model (pip install z80) against the computers it has to
tell apart. The card serves the probe at 0000h, keeps off the bus at 8000h..BFFFh
and has RAM of its own at 4000h. A read nobody answers gives the last byte that was
on the bus.

    python3 test_probe.py
"""
import os
import re
import sys

import z80

HERE = os.path.dirname(os.path.abspath(__file__))


def probe_bytes():
    text = open(os.path.join(HERE, 'ts1500_probe.h')).read()
    body = text[text.index('ts1500Probe[128]'):]
    return bytes(int(x, 16) for x in re.findall(r'0x[0-9a-fA-F]{2}', body))


def run(name, ram_blocks, expect, float_value=None, nmi_at=None, fill=0x00):
    """ram_blocks: the 8K blocks (4, 5) where the computer has RAM of its own."""
    code = probe_bytes()
    card = bytearray(65536)              # the card's RAM, 4000h..7FFFh used
    own = bytearray([fill]) * 65536      # the computer's RAM
    before = bytes(own)
    bus = [0xFF]
    m = z80.Z80Machine()
    m.mark_addrs(0, 0x10000, m.READ_MARK | m.WRITE_MARK)

    def rd(a):
        if a < 0x2000:
            v = code[a & 127]
        elif 0x4000 <= a < 0x8000:
            v = card[a]
        elif 0x8000 <= a < 0xC000 and (a >> 13) in ram_blocks:
            v = own[a]
        else:                            # nobody answers
            v = bus[0] if float_value is None else float_value
        bus[0] = v
        return v

    def wr(a, v):
        bus[0] = v
        if 0x4000 <= a < 0x8000:
            card[a] = v
        elif 0x8000 <= a < 0xC000 and (a >> 13) in ram_blocks:
            own[a] = v

    m.set_read_callback(rd)
    m.set_write_callback(wr)
    m.set_output_callback(lambda port, v: None)
    m.pc = 0
    m.sp = 0xFFFF
    steps = 0
    while card[0x4001] != 0xA5:
        if steps == nmi_at:              # an NMI before the OUT took effect
            sp = (m.sp - 2) & 0xFFFF
            wr(sp, m.pc & 0xFF)
            wr((sp + 1) & 0xFFFF, m.pc >> 8)
            m.sp = sp
            m.pc = 0x66
        m.ticks_to_stop = 1
        m.run()
        steps += 1
        assert steps < 1000, name + ': the probe did not finish'
    for _ in range(4):                   # it should now sit in its last jump
        m.ticks_to_stop = 1
        m.run()
    assert m.pc < 0x66, name + ': not waiting at the end'
    got = card[0x4000]
    ok = got == expect and bytes(own) == before
    print('%-46s result %d, wanted %d, RAM put back: %s  %s'
          % (name, got, expect, bytes(own) == before, 'ok' if ok else 'FAIL'))
    return ok


def main():
    ok = True
    ok &= run('TS1500: RAM at 8000h..BFFFh', {4, 5}, 3)
    ok &= run('TS1500, RAM full of other bytes', {4, 5}, 3, fill=0x3C)
    ok &= run('ZX81 or TS1000: nothing there', set(), 0)
    for v in (0x00, 0xFF, 0x55, 0xAA, 0x7E):
        ok &= run('nothing there, bus always reads %02Xh' % v, set(), 0, float_value=v)
    ok &= run('RAM at 8000h..9FFFh only', {4}, 1)
    ok &= run('RAM at A000h..BFFFh only', {5}, 2)
    for n in (0, 1):                     # after that the OUT has turned NMIs off
        ok &= run('TS1500, NMI after %d instructions' % n, {4, 5}, 3, nmi_at=n)
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
