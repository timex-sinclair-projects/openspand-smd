#!/usr/bin/env python3
"""Build VDPTEST.P, a ZX81 program that tests the card's TMS9918A ports: all 16K of
VRAM through port 3Fh, and the frame flag in the status register (port 7Fh).

The machine code is vdptest.asm, assembled with z80asm (brew install z80asm), and
sits in line 10's REM after eight bytes of results that the BASIC PEEKs. The .P
layout comes from ../memtest/make_memtest.py.

    python3 make_vdptest.py          # writes VDPTEST.P next to this script
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'memtest'))
from make_memtest import NEWLINE, PROG, TOKENS, line, p_file  # noqa: E402

TOKENS.update({'INT': 0xCF, 'SLOW': 0xE4, 'FAST': 0xE5})

FIRST = 16514           # the first bad VRAM address (2), the byte written, the byte read
WROTE = 16516
READ = 16517
NOTCLR = 16518          # reads where F was still set straight after a read
OTHER = 16519           # status bits 0..6 seen
CODE = 16522            # JP vram; JP frames
VRAM = CODE
FRAMES = CODE + 3
RATE = CODE + 6
MARGIN = 16424          # 31 for 60 Hz, 55 for 50 Hz


def assemble():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'vdptest.bin')
        try:
            subprocess.run(['z80asm', '-o', out, os.path.join(HERE, 'vdptest.asm')],
                           check=True)
        except FileNotFoundError:
            sys.exit('z80asm not found (brew install z80asm, or apt install z80asm)')
        with open(out, 'rb') as f:
            return f.read()


def build(code):
    lines = [
        line(10, 'REM', bytes(8) + code),
        line(20, 'PRINT', ('str', 'TMS9918A PORT TEST')),
        line(30, 'LET', 'P=', 0),
        line(40, 'LET', 'T=', 0),
        line(50, 'LET', 'E=', 'USR', VRAM),
        line(60, 'LET', 'P=P+', 1),
        line(70, 'LET', 'T=T+E'),
        line(80, 'PRINT', 'AT', 2, ',', 0, ';', ('str', 'VRAM PASSES '), ';P;',
             ('str', '  BAD BYTES '), ';T'),
        line(90, 'IF', 'E>', 0, 'THEN', 'PRINT', 'AT', 3, ',', 0, ';',
             ('str', 'LAST BAD PASS: FIRST AT '), ';', 'PEEK', FIRST, '+', 256, '*',
             'PEEK', FIRST + 1, ';', ('str', '  ')),
        line(100, 'IF', 'E>', 0, 'THEN', 'PRINT', 'AT', 4, ',', 0, ';',
             ('str', 'WROTE '), ';', 'PEEK', WROTE, ';', ('str', ' READ '), ';',
             'PEEK', READ, ';', ('str', '  ')),
        line(110, 'LET', 'F=', 'USR', FRAMES),
        # The card's flag comes at 60 Hz whatever the ZX81 does, so what 120 ZX81
        # frames hold depends on its MARGIN: 31 at 60 Hz, 55 at 50 Hz.
        line(120, 'PRINT', 'AT', 6, ',', 0, ';', ('str', 'F IN 120 FRAMES '), ';F;',
             ('str', '  ')),
        line(122, 'IF', 'PEEK', MARGIN, '<', 40, 'THEN', 'PRINT', 'AT', 6, ',', 22, ';',
             ('str', '(120-122)')),
        line(124, 'IF', 'PEEK', MARGIN, '>', 40, 'THEN', 'PRINT', 'AT', 6, ',', 22, ';',
             ('str', '(142-145)')),
        line(130, 'PRINT', 'AT', 7, ',', 0, ';', ('str', 'F NOT CLEARED '), ';',
             'PEEK', NOTCLR, ';', ('str', '  OTHER BITS '), ';', 'PEEK', OTHER,
             ';', ('str', '  ')),
        line(140, 'FAST'),
        line(150, 'LET', 'N=', 'USR', RATE),
        line(160, 'SLOW'),
        line(170, 'PRINT', 'AT', 9, ',', 0, ';', ('str', 'F PER SECOND '), ';', 'INT',
             '(', 975000000, '/(', 33, '*N+', 240, ')+', 1, '/', 2, ')/', 10, ';',
             ('str', ' (60)  ')),
        line(180, 'GOTO', 50),
    ]
    assert lines[0][4] == TOKENS['REM'] and PROG + 5 == FIRST
    assert NEWLINE not in code, 'a 76h in the REM would end the line early'
    return p_file(lines)


def main():
    image = build(assemble())
    path = os.path.join(HERE, 'VDPTEST.P')
    with open(path, 'wb') as f:
        f.write(image)
    print(f'wrote {path}: {len(image)} bytes')


if __name__ == '__main__':
    main()
