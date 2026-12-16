"""Build ZX81 .P files from BASIC written as text, with machine code in a REM.

A .P file is the ZX81's memory from 16393 (VERSN) up to E_LINE: the system
variables, the program, the display file and the variables. The programs here
are typed as plain text, one statement per line, and tokenized:

    prog = Program()
    prog.rem(10, code)                       # machine code at 16514 (line 10 first)
    prog.add('20 PRINT "HELLO";A$')
    prog.add('30 IF A<>0 THEN GOTO 20')
    data = prog.image(autorun=20)

Outside strings, spaces are dropped and keywords become tokens. OpenSpand's
ZXpand ROM shows three tokens under new names, and they can be written either
way: ZXPAND is LPRINT, CONFIG is LLIST and CAT is COPY.

Inside strings, %X is X in inverse video, {7F} is the raw character code 7Fh
and {STOP} (or any other keyword in braces) is that keyword's token, which is
how LOAD "NAME STOP" is written.
"""
import math
import re

# ZX81 character set: the printable codes in order, from 00h.
CHARSET = ' ??????????"£$:?()><=+-*/;,.0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
CHARS = {c: i for i, c in enumerate(CHARSET) if c != '?' or i == 0x0F}
CHARS['#'] = 0x0C       # the pound sign, typed as #

TOKENS = {
    'RND': 0x40, 'INKEY$': 0x41, 'PI': 0x42,
    'AT': 0xC1, 'TAB': 0xC2, 'CODE': 0xC4, 'VAL': 0xC5, 'LEN': 0xC6,
    'SIN': 0xC7, 'COS': 0xC8, 'TAN': 0xC9, 'ASN': 0xCA, 'ACS': 0xCB, 'ATN': 0xCC,
    'LN': 0xCD, 'EXP': 0xCE, 'INT': 0xCF, 'SQR': 0xD0, 'SGN': 0xD1, 'ABS': 0xD2,
    'PEEK': 0xD3, 'USR': 0xD4, 'STR$': 0xD5, 'CHR$': 0xD6, 'NOT': 0xD7,
    '**': 0xD8, 'OR': 0xD9, 'AND': 0xDA, '<=': 0xDB, '>=': 0xDC, '<>': 0xDD,
    'THEN': 0xDE, 'TO': 0xDF, 'STEP': 0xE0, 'LPRINT': 0xE1, 'LLIST': 0xE2,
    'STOP': 0xE3, 'SLOW': 0xE4, 'FAST': 0xE5, 'NEW': 0xE6, 'SCROLL': 0xE7,
    'CONT': 0xE8, 'DIM': 0xE9, 'REM': 0xEA, 'FOR': 0xEB, 'GOTO': 0xEC,
    'GOSUB': 0xED, 'INPUT': 0xEE, 'LOAD': 0xEF, 'LIST': 0xF0, 'LET': 0xF1,
    'PAUSE': 0xF2, 'NEXT': 0xF3, 'POKE': 0xF4, 'PRINT': 0xF5, 'PLOT': 0xF6,
    'RUN': 0xF7, 'SAVE': 0xF8, 'RAND': 0xF9, 'IF': 0xFA, 'CLS': 0xFB,
    'UNPLOT': 0xFC, 'CLEAR': 0xFD, 'RETURN': 0xFE, 'COPY': 0xFF,
    # OpenSpand's (ZXpand's) names for three of them
    'ZXPAND': 0xE1, 'CONFIG': 0xE2, 'CAT': 0xFF,
}
WORDS = sorted((k for k in TOKENS if k[0].isalpha()), key=len, reverse=True)
SYMBOLS = ['**', '<=', '>=', '<>']

NEWLINE, NUMBER = 0x76, 0x7E
VERSN = 0x4009
PROG = 0x407D           # first program line, just after the system variables
REM_AT = PROG + 5       # 16514: the first byte of the first line's REM


def zx_text(s):
    """Plain text in ZX81 codes (no escapes)."""
    return bytes(CHARS[c] for c in s.upper())


def number(x):
    """The 5-byte floating-point form the ZX81 keeps after a number's digits."""
    if x == 0:
        return bytes(5)
    m, e = math.frexp(abs(x))            # abs(x) = m * 2**e, 0.5 <= m < 1
    mant = round(m * 2 ** 32)
    if mant == 2 ** 32:
        mant >>= 1
        e += 1
    assert -127 <= e <= 127, x
    mant &= 0x7FFFFFFF                    # the top bit (always 1) holds the sign
    if x < 0:
        mant |= 0x80000000
    return bytes([e + 128]) + mant.to_bytes(4, 'big')


def _string(body):
    """The inside of a quoted string, with %X, {hh} and {KEYWORD} escapes."""
    out = bytearray()
    i = 0
    while i < len(body):
        c = body[i]
        if c == '%':
            out.append(CHARS[body[i + 1].upper()] | 0x80)
            i += 2
        elif c == '{':
            j = body.index('}', i)
            name = body[i + 1:j]
            if re.fullmatch(r'[0-9A-Fa-f]{2}', name):
                out.append(int(name, 16))
            else:
                out.append(TOKENS[name.upper()])
            i = j + 1
        else:
            out.append(CHARS[c.upper()])
            i += 1
    return bytes(out)


def tokenize(src):
    """One statement of BASIC, without its line number, as the ZX81 stores it."""
    out = bytearray()
    i = 0
    in_name = False          # inside a variable name, where digits are part of it
    while i < len(src):
        c = src[i]
        if c == '"':
            j = src.index('"', i + 1)
            out += bytes([0x0B]) + _string(src[i + 1:j]) + bytes([0x0B])
            i = j + 1
            in_name = False
            continue
        if c == ' ':
            i += 1
            in_name = False
            continue
        if not in_name and (c.isdigit() or (c == '.' and src[i + 1:i + 2].isdigit())):
            m = re.match(r'\d*\.?\d+', src[i:])
            lit = m.group(0)
            out += zx_text(lit) + bytes([NUMBER]) + number(float(lit) if '.' in lit
                                                           else int(lit))
            i += len(lit)
            continue
        sym = next((s for s in SYMBOLS if src.startswith(s, i)), None)
        if sym:
            out.append(TOKENS[sym])
            i += len(sym)
            in_name = False
            continue
        if c.isalpha() and not in_name:
            up = src[i:].upper()
            word = None
            for w in WORDS:
                if up.startswith(w):
                    after = up[len(w):len(w) + 1]
                    if w.endswith('$') or not (after.isalnum()):
                        word = w
                        break
            if word:
                out.append(TOKENS[word])
                i += len(word)
                if word == 'REM':           # the rest of the line is text
                    out += zx_text(src[i:].lstrip(' '))
                    break
                continue
        if c.isalpha():
            in_name = True
            out.append(CHARS[c.upper()])
            i += 1
            continue
        if c == '$':
            out.append(CHARS['$'])
            i += 1
            in_name = False
            continue
        in_name = in_name and c.isdigit()
        out.append(CHARS[c])
        i += 1
    return bytes(out)


def line_bytes(num, body):
    body = body + bytes([NEWLINE])
    return num.to_bytes(2, 'big') + len(body).to_bytes(2, 'little') + body


class Program:
    def __init__(self):
        self.lines = []          # (number, stored line)

    def rem(self, num, data):
        """A REM line holding raw bytes (machine code or a data buffer)."""
        self.lines.append((num, line_bytes(num, bytes([TOKENS['REM']]) + bytes(data))))

    def add(self, *texts):
        for t in texts:
            m = re.match(r'\s*(\d+)\s+(.*)$', t)
            assert m, t
            num = int(m.group(1))
            self.lines.append((num, line_bytes(num, tokenize(m.group(2)))))

    def address_of_line(self, num):
        """Where line num starts once loaded."""
        a = PROG
        for n, b in self.lines:
            if n == num:
                return a
            a += len(b)
        raise KeyError(num)

    def rem_address(self, num):
        """The first byte after REM in line num."""
        return self.address_of_line(num) + 5

    def image(self, autorun=None):
        nums = [n for n, _ in self.lines]
        assert nums == sorted(nums) and len(set(nums)) == len(nums), nums
        program = b''.join(b for _, b in self.lines)
        d_file = PROG + len(program)
        display = bytes([NEWLINE]) + (bytes(32) + bytes([NEWLINE])) * 24
        vars_ = d_file + len(display)
        variables = bytes([0x80])
        e_line = vars_ + len(variables)
        assert e_line < 0x7F00, 'program too big for 16K'
        nxtlin = self.address_of_line(autorun) if autorun is not None else d_file

        def w(v):
            return v.to_bytes(2, 'little')

        sysvars = (
            bytes([0])               # 4009 VERSN
            + w(autorun or 0)        # 400A E_PPC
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
            + w(nxtlin)              # 4029 NXTLIN: the line to run once loaded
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
        assert VERSN + len(sysvars) == PROG
        image = sysvars + program + display + variables
        assert VERSN + len(image) == e_line
        return image


def listing(image):
    """The program in a .P image as text, for checking what was built."""
    names = {v: k for k, v in TOKENS.items() if k not in ('ZXPAND', 'CONFIG', 'CAT')}
    names.update({0xE1: 'ZXPAND', 0xE2: 'CONFIG', 0xFF: 'CAT'})
    d_file = int.from_bytes(image[0x400C - VERSN:0x400E - VERSN], 'little')
    a = PROG - VERSN
    out = []
    while a < d_file - VERSN:
        num = int.from_bytes(image[a:a + 2], 'big')
        n = int.from_bytes(image[a + 2:a + 4], 'little')
        body = image[a + 4:a + 4 + n - 1]
        s, i = '', 0
        while i < len(body):
            b = body[i]
            if b == NUMBER:
                i += 6
                continue
            if b in names:
                s += ' ' + names[b] + ' '
                if b == 0xEA:
                    s += '<%d bytes>' % (len(body) - i - 1)
                    break
            elif b & 0x80 and (b & 0x7F) < len(CHARSET):
                s += '%' + CHARSET[b & 0x7F]
            elif b < len(CHARSET):
                s += CHARSET[b]
            else:
                s += '{%02X}' % b
            i += 1
        out.append('%4d %s' % (num, re.sub(' +', ' ', s).strip()))
        a += 4 + n
    return '\n'.join(out)
