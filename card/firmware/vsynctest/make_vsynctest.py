#!/usr/bin/env python3
"""Builds VSYNCTST.P (mode 0) and VSYNCCTL.P (mode 1, the control; see README.md). Needs z80asm (brew install z80asm).

    python3 make_vsynctest.py        # writes both next to this script
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'memtest'))
from make_memtest import TOKENS, NEWLINE, PROG, line   # noqa: E402

TOKENS.update({'FAST': 0xE5, 'SLOW': 0xE4})
MODE, DELAY, OUTER, CODE = 16514, 16515, 16516, 16517


def p_file(lines):
    """A .P image in SLOW mode that runs from its second line once loaded."""
    program = b''.join(lines)
    line2 = PROG + len(lines[0])
    d_file = PROG + len(program)
    display = bytes([NEWLINE]) + (bytes(32) + bytes([NEWLINE])) * 24
    vars_ = d_file + len(display)
    variables = bytes([0x80])
    e_line = vars_ + len(variables)

    def w(v):
        return v.to_bytes(2, 'little')

    sysvars = (
        bytes([0])               # 4009 VERSN
        + w(int.from_bytes(lines[1][:2], 'big'))  # 400A E_PPC
        + w(d_file)              # 400C D_FILE
        + w(d_file + 1)          # 400E DF_CC
        + w(vars_)               # 4010 VARS
        + w(0)                   # 4012 DEST
        + w(e_line)              # 4014 E_LINE
        + w(e_line + 4)          # 4016 CH_ADD
        + w(0)                   # 4018 X_PTR
        + w(e_line + 5)          # 401A STKBOT
        + w(e_line + 5)          # 401C STKEND
        + bytes([0])             # 401E BERG
        + w(0x405D)              # 401F MEM (MEMBOT)
        + bytes([0])             # 4021 spare
        + bytes([2])             # 4022 DF_SZ
        + w(0)                   # 4023 S_TOP
        + w(0xFFFF)              # 4025 LAST_K
        + bytes([0xFF])          # 4027 DB_ST
        + bytes([31])            # 4028 MARGIN, 60 Hz
        + w(line2)               # 4029 NXTLIN: run from line 2 once loaded
        + w(0)                   # 402B OLDPPC
        + bytes([0])             # 402D FLAGX
        + w(0)                   # 402E STRLEN
        + w(0x0C8D)              # 4030 T_ADDR
        + w(0)                   # 4032 SEED
        + w(0xFFFF)              # 4034 FRAMES
        + w(0)                   # 4036 COORDS
        + bytes([0x3C])          # 4038 PR_CC
        + w(0x1821)              # 4039 S_POSN
        + bytes([0x40])          # 403B CDFLAG: SLOW
        + bytes(32) + bytes([NEWLINE])  # 403C PRBUFF
        + bytes(30)              # 405D MEMBOT
        + bytes(2)               # 407B spare
    )
    assert 0x4009 + len(sysvars) == PROG
    image = sysvars + program + display + variables
    assert 0x4009 + len(image) == e_line
    return image


def main():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'vsynctest.bin')
        subprocess.run(['z80asm', '-o', out, os.path.join(HERE, 'vsynctest.asm')], check=True)
        code = open(out, 'rb').read()
    assert NEWLINE not in code, 'a 76h byte would end the REM line'
    for name, mode in (('VSYNCTST', 0), ('VSYNCCTL', 1)):
        write(name, mode, code)


def write(name, mode, code):
    lines = [line(10, 'REM', bytes([mode, 0, 16]) + code),   # MODE, DELAY 0, OUTER 16
             line(20, 'PRINT', ('str', 'MODE '), ';', 'PEEK', MODE, ';',
                  ('str', ' DELAY '), ';', 'PEEK', DELAY, ';',
                  ('str', ' OUTER '), ';', 'PEEK', OUTER),
             line(30, 'FAST'), line(40, 'LET', 'X=', 'USR', CODE), line(50, 'SLOW'),
             line(60, 'PRINT', ('str', 'DONE')),]
    assert PROG + 5 == MODE and lines[0][4] == TOKENS['REM']
    with open(os.path.join(HERE, name + '.P'), 'wb') as f:
        f.write(p_file(lines))
    print('%s.P: mode %d, code %d bytes at %d' % (name, mode, len(code), CODE))


if __name__ == '__main__':
    main()
