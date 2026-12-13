#!/usr/bin/env python3
"""Build custom.rom for the TMS9918A board's ROM on the card, with LOAD from the microSD.

    python3 make_tmsrom.py <Ea.bin> [<Eb.bin>] [-o custom.rom]

Ea is Nachbaur's EPROM, Eb the printer EPROM (or none: then 2000h..3FFFh is empty).
The result is 16K: Ea with LOAD sent at 0343h to tmsload.asm, and Eb with the loader in
its empty space at 3800h. The ROMs themselves are not in this repository.
"""
import argparse
import os
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LOADER = 0x3800
HOOK = 0x0343           # in LOAD, just after CALL NAME
HOOK_WAS = bytes([0xCB, 0x12, 0xCB])    # RL D, RRC D: Sinclair's, untouched by Ea


def build(ea, eb=None):
    assert len(ea) == 8192, 'Ea must be 8K'
    eb = bytearray(eb if eb is not None else b'\xFF' * 8192)
    assert len(eb) == 8192, 'Eb must be 8K'
    assert ea[HOOK:HOOK + 3] == HOOK_WAS, 'not the expected Ea: %s at %04Xh' % (ea[HOOK:HOOK + 3].hex(), HOOK)
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'tmsload.bin')
        subprocess.run(['z80asm', '-o', out, os.path.join(HERE, 'tmsload.asm')], check=True)
        code = open(out, 'rb').read()
    at = LOADER - 0x2000
    assert all(b == 0xFF for b in eb[at:at + len(code)]), 'Eb is not empty at %04Xh' % LOADER
    eb[at:at + len(code)] = code
    ea = bytearray(ea)
    ea[HOOK:HOOK + 3] = bytes([0xC3, LOADER & 0xFF, LOADER >> 8])
    return bytes(ea) + bytes(eb), len(code)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('ea')
    ap.add_argument('eb', nargs='?')
    ap.add_argument('-o', default='custom.rom')
    a = ap.parse_args()
    rom, n = build(open(a.ea, 'rb').read(), open(a.eb, 'rb').read() if a.eb else None)
    open(a.o, 'wb').write(rom)
    print('%s: 16K, loader %d bytes at %04Xh, LOAD hooked at %04Xh' % (a.o, n, LOADER, HOOK))


if __name__ == '__main__':
    main()
