#!/usr/bin/env python3
"""Build VDPPIC.P: the TMS9918A test card for the OpenSpand Card (see README.md).

Assembles vdppic.asm with z80asm and puts it in a REM in line 10.

    python3 make_vdppic.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'memtest'))
from make_memtest import NEWLINE, PROG, TOKENS, line, p_file  # noqa: E402

TOKENS.update({'FAST': 0xE5, 'SLOW': 0xE4})

MAXUS = 16514           # the longest line seen, microseconds
LATE = 16515            # lines drawn late
STAT = 16516            # the last frame's status
CODE = 16520            # card


def assemble():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'vdppic.bin')
        try:
            subprocess.run(['z80asm', '-o', out, os.path.join(HERE, 'vdppic.asm')],
                           check=True)
        except FileNotFoundError:
            sys.exit('z80asm not found (brew install z80asm, or apt install z80asm)')
        with open(out, 'rb') as f:
            return f.read()


def build(code):
    lines = [
        line(10, 'REM', bytes(6) + code),
        line(20, 'FAST'),
        line(30, 'LET', 'M=', 'USR', CODE),
        line(40, 'SLOW'),
        line(50, 'PRINT', ('str', 'TMS9918A TEST CARD')),
        line(60, 'PRINT', ('str', 'LONGEST LINE '), ';M;', ('str', ' US')),
        line(70, 'PRINT', ('str', 'LATE LINES '), ';', 'PEEK', LATE),
        line(80, 'PRINT', ('str', 'STATUS '), ';', 'PEEK', STAT, ';', ('str', ' (228)')),
    ]
    assert lines[0][4] == TOKENS['REM'] and PROG + 5 == MAXUS
    assert NEWLINE not in code, 'a 76h in the REM would end the line early'
    return p_file(lines)


def main():
    image = build(assemble())
    path = os.path.join(HERE, 'VDPPIC.P')
    with open(path, 'wb') as f:
        f.write(image)
    print('wrote %s: %d bytes' % (path, len(image)))


if __name__ == '__main__':
    main()
