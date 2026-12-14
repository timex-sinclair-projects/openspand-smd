#!/usr/bin/env python3
"""Build SNDTEST.P, a ZX81 program that tests OpenSpand's sound: each ZON X-81
chip on its own, both together, the Lambda beeper, stereo position, the
envelope generator, and the samples OpenSpand takes on register 15.

The machine code is sndtest.asm, assembled with z80asm (brew install z80asm),
and sits in line 10's REM after a one-byte MODE that the BASIC menu POKEs.
A .P file is the ZX81's memory from 16393 (VERSN) up to E_LINE: the system
variables, the program, the display file and the variables.

    python3 make_sndtest.py          # writes SNDTEST.P next to this script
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

TOKENS = {'USR': 0xD4, 'THEN': 0xDE, 'SLOW': 0xE4, 'FAST': 0xE5, 'REM': 0xEA,
          'GOTO': 0xEC, 'INPUT': 0xEE, 'POKE': 0xF4, 'PRINT': 0xF5,
          'RAND': 0xF9, 'IF': 0xFA, 'CLS': 0xFB, 'PAUSE': 0xF2}

NEWLINE, NUMBER = 0x76, 0x7E
PROG = 0x407D          # first program line, just after the system variables
MODE = 16514           # first byte of line 10's REM
CODE = 16515           # the machine code, right after it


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
        out = os.path.join(d, 'sndtest.bin')
        try:
            subprocess.run(['z80asm', '-o', out, os.path.join(HERE, 'sndtest.asm')],
                           check=True)
        except FileNotFoundError:
            sys.exit('z80asm not found (brew install z80asm, or apt install z80asm)')
        with open(out, 'rb') as f:
            return f.read()


def build(code):
    lines = [
        line(10, 'REM', bytes([0]) + code),
        line(20, 'CLS'),
        line(30, 'PRINT', ('str', 'OPENSPAND SOUND TEST')),
        line(40, 'PRINT'),
        line(50, 'PRINT', ('str', '1  CHIP 0, 440 HZ')),
        line(60, 'PRINT', ('str', '2  CHIP 1, 660 HZ')),
        line(70, 'PRINT', ('str', '3  BOTH CHIPS')),
        line(80, 'PRINT', ('str', '4  BEEPER, 880 HZ FOR 2 SEC')),
        line(82, 'PRINT', ('str', '5  CHIP 0 LEFT, CENTRE, RIGHT')),
        line(84, 'PRINT', ('str', '6  SAMPLES ON REGISTER 15')),
        line(86, 'PRINT', ('str', '7  ENVELOPE, 453 HZ SAWTOOTH')),
        line(90, 'PRINT', ('str', '0  QUIET')),
        line(100, 'INPUT', 'A'),
        line(105, 'IF', 'A=', 5, 'THEN', 'GOTO', 200),
        line(110, 'IF', 'A=', 4, 'THEN', 'FAST'),
        line(115, 'IF', 'A=', 6, 'THEN', 'FAST'),
        line(120, 'POKE', MODE, ',A'),
        line(130, 'RAND', 'USR', CODE),
        line(140, 'SLOW'),
        line(150, 'GOTO', 100),
        # 5: chip 0's tone, channel A moved with POKE 17,position: POKE 16,50
        line(200, 'POKE', MODE, ',', 1),
        line(210, 'RAND', 'USR', CODE),
        line(220, 'POKE', 17, ',', 0),
        line(230, 'POKE', 16, ',', 50),
        line(240, 'PAUSE', 120),
        line(250, 'POKE', 17, ',', 127),
        line(260, 'POKE', 16, ',', 50),
        line(270, 'PAUSE', 120),
        line(280, 'POKE', 17, ',', 254),
        line(290, 'POKE', 16, ',', 50),
        line(300, 'PAUSE', 120),
        line(310, 'POKE', 17, ',', 127),
        line(320, 'POKE', 16, ',', 50),
        line(330, 'GOTO', 100),
    ]
    assert lines[0][4] == TOKENS['REM'] and PROG + 5 == MODE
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
    path = os.path.join(HERE, 'SNDTEST.P')
    with open(path, 'wb') as f:
        f.write(image)
    print(f'wrote {path}: {len(image)} bytes')


if __name__ == '__main__':
    main()
