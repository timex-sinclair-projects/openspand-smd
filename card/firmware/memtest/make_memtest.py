#!/usr/bin/env python3
"""Build MEMTEST.P, a ZX81 program that tests the 16K of RAM at 8000h..BFFFh:
the RAM a TS1500 puts there itself, or 16K of the card's.

The machine code is memtest.asm, assembled with z80asm (brew install z80asm),
and sits in line 10's REM after four bytes of results that the BASIC PEEKs.
A .P file is the ZX81's memory from 16393 (VERSN) up to E_LINE: the system
variables, the program, the display file and the variables.

    python3 make_memtest.py          # writes MEMTEST.P next to this script
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

# ZX81 character set: the codes that differ from ASCII order.
CHARS = {' ': 0x00, '"': 0x0B, '$': 0x0D, ':': 0x0E, '?': 0x0F, '(': 0x10,
         ')': 0x11, '>': 0x12, '<': 0x13, '=': 0x14, '+': 0x15, '-': 0x16,
         '*': 0x17, '/': 0x18, ';': 0x19, ',': 0x1A, '.': 0x1B}
CHARS.update({chr(ord('0') + i): 0x1C + i for i in range(10)})
CHARS.update({chr(ord('A') + i): 0x26 + i for i in range(26)})

TOKENS = {'AT': 0xC1, 'PEEK': 0xD3, 'USR': 0xD4, 'THEN': 0xDE, 'REM': 0xEA,
          'GOTO': 0xEC, 'LET': 0xF1, 'PRINT': 0xF5, 'IF': 0xFA}

NEWLINE, NUMBER = 0x76, 0x7E
PROG = 0x407D          # first program line, just after the system variables
FIRST = 16514          # line 10's REM starts with four bytes of results:
WROTE = 16516          # the first bad address (2), the byte written, the byte read
READ = 16517
CODE = 16518           # the machine code, right after them


def text(s):
    return bytes(CHARS[c] for c in s)


def number(n):
    """A BASIC number literal: its digits, then 7Eh and the 5-byte float."""
    assert isinstance(n, int) and n >= 0
    if n == 0:
        fp = bytes(5)
    else:
        e = n.bit_length()
        m = (n << (32 - e)) & 0x7FFFFFFF   # top bit is the sign, 0 for positive
        fp = bytes([0x80 + e]) + m.to_bytes(4, 'big')
    return text(str(n)) + bytes([NUMBER]) + fp


def line(num, *parts):
    """parts: token names (upper case words in TOKENS), ints (number literals),
    ('str', s) for a quoted string, or raw bytes."""
    body = b''
    for p in parts:
        if isinstance(p, bytes):
            body += p
        elif isinstance(p, int):
            body += number(p)
        elif isinstance(p, tuple):
            body += bytes([0x0B]) + text(p[1]) + bytes([0x0B])
        elif p in TOKENS:
            body += bytes([TOKENS[p]])
        else:
            body += text(p)
    body += bytes([NEWLINE])
    return num.to_bytes(2, 'big') + len(body).to_bytes(2, 'little') + body


def assemble():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'memtest.bin')
        try:
            subprocess.run(['z80asm', '-o', out, os.path.join(HERE, 'memtest.asm')],
                           check=True)
        except FileNotFoundError:
            sys.exit('z80asm not found (brew install z80asm, or apt install z80asm)')
        with open(out, 'rb') as f:
            return f.read()


def build(code):
    lines = [
        line(10, 'REM', bytes(4) + code),
        line(20, 'IF', 'PEEK', 16389, '>', 128, 'THEN', 'GOTO', 200),
        line(30, 'LET', 'P=', 0),
        line(40, 'LET', 'T=', 0),
        line(50, 'PRINT', ('str', '8000H-BFFFH MEMORY TEST')),
        line(60, 'LET', 'E=', 'USR', CODE),
        line(70, 'LET', 'P=P+', 1),
        line(80, 'LET', 'T=T+E'),
        line(90, 'PRINT', 'AT', 2, ',', 0, ';', ('str', 'PASSES '), ';P;',
             ('str', '  BAD BYTES '), ';T'),
        line(100, 'IF', 'E>', 0, 'THEN', 'PRINT', 'AT', 4, ',', 0, ';',
             ('str', 'LAST BAD PASS: FIRST AT '), ';', 'PEEK', FIRST, '+', 256, '*',
             'PEEK', FIRST + 1),
        line(110, 'IF', 'E>', 0, 'THEN', 'PRINT', 'AT', 5, ',', 0, ';',
             ('str', 'WROTE '), ';', 'PEEK', WROTE, ';', ('str', ' READ '), ';',
             'PEEK', READ, ';', ('str', '  ')),
        line(120, 'GOTO', 60),
        line(200, 'PRINT', ('str', 'RAMTOP IS ABOVE 32768.')),
        line(210, 'PRINT', ('str', 'RESET THE COMPUTER, THEN LOAD.')),
    ]
    assert lines[0][4] == TOKENS['REM'] and PROG + 5 == FIRST
    assert NEWLINE not in code, 'a 76h in the REM would end the line early'
    return p_file(lines)


def p_file(lines):
    """A .P image of a program in SLOW mode that runs from its second line once
    loaded (the first is the REM holding the machine code)."""
    program = b''.join(lines)
    line20 = PROG + len(lines[0])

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
        + w(line20)              # 4029 NXTLIN: run from line 20 once loaded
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
    assert 0x4009 + len(sysvars) == PROG, hex(0x4009 + len(sysvars))
    image = sysvars + program + display + variables
    assert 0x4009 + len(image) == e_line
    return image


def main():
    image = build(assemble())
    path = os.path.join(HERE, 'MEMTEST.P')
    with open(path, 'wb') as f:
        f.write(image)
    print(f'wrote {path}: {len(image)} bytes')


if __name__ == '__main__':
    main()
