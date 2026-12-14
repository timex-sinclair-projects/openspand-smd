#!/usr/bin/env python3
"""Builds VDPLOAD.P, a load for timing the card's watched fetches (see README.md)."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'memtest'))
from make_memtest import TOKENS, line, p_file   # noqa: E402

TOKENS.update({'FAST': 0xE5, 'SLOW': 0xE4})
CODE = 16515


def main():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'vdpload.bin')
        subprocess.run(['z80asm', '-o', out, os.path.join(HERE, 'vdpload.asm')], check=True)
        code = open(out, 'rb').read()
    assert 0x76 not in code, 'a 76h byte would end the REM line'
    lines = [line(10, 'REM', bytes([0]) + code),          # mode 0: IE on
             line(20, 'FAST'), line(30, 'LET', 'X=', 'USR', CODE), line(40, 'SLOW'),
             line(50, 'PRINT', ('str', 'DONE')),]
    with open(os.path.join(HERE, 'VDPLOAD.P'), 'wb') as f:
        f.write(p_file(lines))
    print('VDPLOAD.P: code %d bytes at %d' % (len(code), CODE))


if __name__ == '__main__':
    main()
