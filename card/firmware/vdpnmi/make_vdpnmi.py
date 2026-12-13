#!/usr/bin/env python3
"""Build VDPNMI.P: the TMS9918A frame-interrupt test for the OpenSpand Card (see
README.md). Assembles vdpnmi.asm with z80asm and puts it in a REM in line 10.

    python3 make_vdpnmi.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'memtest'))
from make_memtest import NEWLINE, PROG, TOKENS, line, p_file  # noqa: E402

TOKENS.update({'FAST': 0xE5, 'SLOW': 0xE4})

BUSYF = 16514           # frames seen in the busy loop (2 bytes)
BUSYN = 16516           # NMIs in the busy loop
BUSYOK = 16517          # 1 if its memory and register counts agree
HALTN = 16518           # NMIs over 60 HALTs
EDGEN = 16519           # NMIs from IE going on with F set
OFFN = 16520            # NMIs with IE off
CODE = 16526


def assemble():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'vdpnmi.bin')
        try:
            subprocess.run(['z80asm', '-o', out, os.path.join(HERE, 'vdpnmi.asm')],
                           check=True)
        except FileNotFoundError:
            sys.exit('z80asm not found (brew install z80asm, or apt install z80asm)')
        with open(out, 'rb') as f:
            return f.read()


def build(code):
    lines = [
        line(10, 'REM', bytes(12) + code),
        line(20, 'FAST'),
        line(30, 'LET', 'X=', 'USR', CODE),
        line(40, 'SLOW'),
        line(50, 'PRINT', ('str', 'TMS9918A FRAME INTERRUPT')),
        line(60, 'PRINT', ('str', 'BUSY: FRAMES '), ';', 'PEEK', BUSYF, '+', 256, '*',
             'PEEK', BUSYF + 1, ';', ('str', ' NMIS '), ';', 'PEEK', BUSYN),
        line(70, 'PRINT', ('str', '  (THE SAME, OR ONE LESS NMI)')),
        line(80, 'PRINT', ('str', '  COUNTS AGREE '), ';', 'PEEK', BUSYOK, ';', ('str', ' (1)')),
        line(90, 'PRINT', ('str', 'HALT: NMIS '), ';', 'PEEK', HALTN, ';', ('str', ' (60)')),
        line(100, 'PRINT', ('str', 'IE ON WITH F SET: NMIS '), ';', 'PEEK', EDGEN, ';',
             ('str', ' (1)')),
        line(110, 'PRINT', ('str', 'IE OFF: NMIS '), ';', 'PEEK', OFFN, ';', ('str', ' (0)')),
    ]
    assert lines[0][4] == TOKENS['REM'] and PROG + 5 == BUSYF
    assert NEWLINE not in code, 'a 76h in the REM would end the line early'
    return p_file(lines)


def main():
    image = build(assemble())
    path = os.path.join(HERE, 'VDPNMI.P')
    with open(path, 'wb') as f:
        f.write(image)
    print('wrote %s: %d bytes' % (path, len(image)))
    # VDPNMIS.P: the same, but it stops once loaded (NXTLIN at D_FILE), to RUN by hand
    held = bytearray(image)
    held[0x4029 - 0x4009:0x402B - 0x4009] = image[0x400C - 0x4009:0x400E - 0x4009]
    path = os.path.join(HERE, 'VDPNMIS.P')
    with open(path, 'wb') as f:
        f.write(held)
    print('wrote %s: %d bytes' % (path, len(held)))


if __name__ == '__main__':
    main()
