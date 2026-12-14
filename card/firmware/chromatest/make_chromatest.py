#!/usr/bin/env python3
"""Build CHROMATEST.P, a ZX81 program that checks the card's Chroma 81 colour.

It asks port 7FEFh whether colour is there, then shows two screens in turn, a key
press apart: an attribute file test card with every ink and paper pair, and text in
character code mode with a colour for each pixel row. See README.md.

The machine code is chromatest.asm, assembled with z80asm (brew install z80asm),
and sits in line 10's REM. A .P file is the ZX81's memory from 16393 (VERSN) up to
E_LINE: the system variables, the program, the display file and the variables.

    python3 make_chromatest.py       # writes CHROMATEST.P next to this script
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

TOKENS = {'AT': 0xC1, 'USR': 0xD4, '<>': 0xDD, 'THEN': 0xDE, 'REM': 0xEA,
          'GOTO': 0xEC, 'PRINT': 0xF5, 'RAND': 0xF9, 'IF': 0xFA, 'CLS': 0xFB}
INKEY = bytes([0x41])  # INKEY$, a function code below the keyword tokens

NEWLINE, NUMBER = 0x76, 0x7E
PROG = 0x407D          # first program line, just after the system variables
DETECT = 16514         # entry points: the jumps at the start of line 10's REM
ATTR = 16517
CHARS_MODE = 16520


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


def inverse(s):
    """A string of inverse characters, as a quoted string."""
    return bytes([0x0B]) + bytes(c | 0x80 for c in text(s)) + bytes([0x0B])


def assemble():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'chromatest.bin')
        try:
            subprocess.run(['z80asm', '-o', out, os.path.join(HERE, 'chromatest.asm')],
                           check=True)
        except FileNotFoundError:
            sys.exit('z80asm not found (brew install z80asm, or apt install z80asm)')
        with open(out, 'rb') as f:
            return f.read()


def build(code):
    wait_key = lambda n: [
        line(n, 'IF', INKEY, '=', ('str', ''), 'THEN', 'GOTO', n),          # until pressed
        line(n + 10, 'IF', INKEY, '<>', ('str', ''), 'THEN', 'GOTO', n + 10),  # released
    ]
    lines = [
        line(10, 'REM', code),
        line(20, 'IF', 'USR', DETECT, 'THEN', 'GOTO', 300),
        line(30, 'CLS'),
        line(40, 'PRINT', 'AT', 17, ',', 0, ';', ('str', 'CHROMA 81: ATTRIBUTE FILE MODE')),
        line(50, 'PRINT', 'AT', 18, ',', 0, ';', ('str', 'PAPER 0-15 DOWN, INK 0-15 ACROSS')),
        line(60, 'PRINT', 'AT', 20, ',', 0, ';', ('str', 'PRESS ENTER')),
        line(70, 'RAND', 'USR', ATTR),
        *wait_key(80),
        line(100, 'CLS'),
        line(110, 'PRINT', 'AT', 0, ',', 0, ';', ('str', 'CHROMA 81: CHARACTER CODE MODE')),
        line(120, 'PRINT', 'AT', 3, ',', 0, ';', ('str', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')),
        line(130, 'PRINT', 'AT', 5, ',', 0, ';', inverse('ABCDEFGHIJKLMNOPQRSTUVWXYZ')),
        line(140, 'PRINT', 'AT', 7, ',', 0, ';', ('str', '0123456789 +-*/=<>().,;:$?')),
        line(150, 'PRINT', 'AT', 9, ',', 0, ';', ('str', 'A COLOUR FOR EACH PIXEL ROW')),
        line(160, 'PRINT', 'AT', 20, ',', 0, ';', ('str', 'PRESS ENTER')),
        line(170, 'RAND', 'USR', CHARS_MODE),
        *wait_key(180),
        line(200, 'GOTO', 30),
        line(300, 'PRINT', ('str', 'NO CHROMA 81 COLOUR.')),
        line(310, 'PRINT', ('str', 'SET K TO ON IN THE CONFIG MENU.')),
    ]
    assert lines[0][4] == TOKENS['REM'] and PROG + 5 == DETECT
    assert NEWLINE not in code, 'a 76h in the REM would end the line early'
    assert code[0] == code[3] == code[6] == 0xC3, 'the REM starts with three JPs'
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
        + w(20)                  # 400A E_PPC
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
    path = os.path.join(HERE, 'CHROMATEST.P')
    with open(path, 'wb') as f:
        f.write(image)
    print(f'wrote {path}: {len(image)} bytes')


if __name__ == '__main__':
    main()
