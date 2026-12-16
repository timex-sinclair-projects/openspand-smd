#!/usr/bin/env python3
"""Run MAPTEST's and BANKTEST's machine code in a Z80 model (pip install z80)
against the card's memory map, as upstream's rom_ram_set() and the card's patch
set it up, and check what they report.

ZEsarUX (test_featuretests.py) checks the programs as a whole, but it has no
OpenSpand: no bank switching, no 16-40K or 16-48K map with nothing at C000h, no
TS1500 RAM at 8000h. This model has those.

    python3 test_maps.py
"""
import sys

import z80

from make_featuretests import assemble

ROM = bytes((i * 37 + 11) & 0x7F for i in range(8192))   # no FFh in it
HALT_AT = 0x0000


class Card:
    """The Z80's view of memory through the card, in 8K blocks.

    read[b] / write[b]: ('ram', page) for 8K page `page` of the card's 256K,
    'rom', 'none' (reads FFh, writes lost) or 'own' (a TS1500's own RAM).
    """

    def __init__(self, size, low8, ts1500=False):
        self.phys = bytearray(256 * 1024)
        self.own = bytearray(16384)
        self.poke17 = 0
        self.low8 = low8
        r = [None] * 8
        r[0] = 'rom'
        r[1] = ('ram', 1) if low8 else 'rom'
        r[2], r[3] = ('ram', 2), ('ram', 3)
        if size == 16:              # 8000h..BFFFh as 0000h..3FFFh, C000h as 4000h
            r[4], r[5], r[6], r[7] = r[0], r[1], r[2], r[3]
        elif size == 24:            # card (hdmi-19): nothing at C000h..FFFFh
            r[4], r[5], r[6], r[7] = ('ram', 4), r[1], 'none', 'none'
        elif size == 32:
            r[4], r[5], r[6], r[7] = ('ram', 4), ('ram', 5), 'none', 'none'
        elif size == 48:
            r[4], r[5], r[6], r[7] = ('ram', 4), ('ram', 5), ('ram', 6), ('ram', 7)
        self.read = list(r)
        self.write = [('none' if x == 'rom' else x) for x in r]
        if ts1500:                  # the TS1500 answers reads; the card copies writes
            self.read[4] = self.read[5] = 'own'
            self.write[4], self.write[5] = ('ram', 4), ('ram', 5)

    def rd(self, a):
        how = self.read[a >> 13]
        if how == 'rom':
            return ROM[a & 0x1FFF]
        if how == 'none':
            return 0xFF
        if how == 'own':
            return self.own[a - 0x8000]
        return self.phys[(how[1] << 13) | (a & 0x1FFF)]

    def wr(self, a, v):
        if a == 17:
            self.poke17 = v
        elif a == 16 and v == 140 and self.low8 and self.poke17 < 32:
            self.read[1] = self.write[1] = ('ram', self.poke17)
        b = a >> 13
        if self.read[b] == 'own':
            self.own[a - 0x8000] = v
        how = self.write[b]
        if isinstance(how, tuple):
            self.phys[(how[1] << 13) | (a & 0x1FFF)] = v


def load(card, code):
    for i, b in enumerate(code):
        card.wr(16514 + i, b)
    card.wr(0x7FF0, HALT_AT & 0xFF)
    card.wr(0x7FF1, HALT_AT >> 8)


def call(card, code, entry, limit=200):
    """Put code at 16514 and run it from entry until it returns."""
    load(card, code)
    m = z80.Z80Machine()
    m.mark_addrs(0, 0x10000, m.READ_MARK | m.WRITE_MARK)
    m.set_read_callback(lambda a: 0x76 if a == HALT_AT else card.rd(a))
    m.set_write_callback(card.wr)
    m.sp = 0x7FF0
    m.pc = entry
    for _ in range(limit):
        m.ticks_to_stop = 1_000_000
        m.run()
        if m.pc in (HALT_AT, HALT_AT + 1):
            return m
    raise RuntimeError('did not return; PC %04Xh' % m.pc)


OK = []


def check(name, got, want):
    good = got == want
    OK.append(good)
    print('%-44s %s' % (name, 'ok' if good else 'FAIL'))
    if not good:
        print('   got  %s\n   want %s' % (got, want))


def maptest():
    code, lab = assemble('maptest')
    letters = {0x37: 'R', 0x32: 'M', 0x34: 'O', 0x16: '-', 0x0F: '?'}
    cases = [
        ('16K, 8K off', dict(size=16, low8=False), 'O' * 16 + 'R' * 16 + 'O' * 16 + 'M' * 16),
        ('16K, 8K on', dict(size=16, low8=True),
         'O' * 8 + 'R' * 8 + 'R' * 16 + 'O' * 8 + 'M' * 8 + 'M' * 16),
        ('16-40K, 8K on', dict(size=24, low8=True),
         'O' * 8 + 'R' * 8 + 'R' * 16 + 'R' * 8 + 'M' * 8 + '-' * 16),
        ('16-48K', dict(size=32, low8=False), 'O' * 16 + 'R' * 32 + '-' * 16),
        ('16-64K', dict(size=48, low8=False), 'O' * 16 + 'R' * 48),
        ('TS1500, its own RAM at 8000h, 16-48K', dict(size=32, low8=False, ts1500=True),
         'O' * 16 + 'R' * 32 + '-' * 16),
    ]
    for name, kw, want in cases:
        card = Card(**kw)
        call(card, code, lab['START'])
        got = ''.join(letters.get(card.rd(lab['MAP'] + i), '!') for i in range(64))
        check('MAPTEST ' + name, ' '.join(got[i:i + 16] for i in range(0, 64, 16)),
              ' '.join(want[i:i + 16] for i in range(0, 64, 16)))
        fresh = Card(**kw)
        load(fresh, code)
        mp = lab['MAP']
        sp = 0x7FE0                         # the stack, just below 7FF0h
        same = (card.phys[:mp] == fresh.phys[:mp] and
                card.phys[mp + 64:sp] == fresh.phys[mp + 64:sp] and
                card.phys[0x7FF0:] == fresh.phys[0x7FF0:] and card.own == fresh.own)
        check('MAPTEST %s: memory put back' % name, same, True)


def banktest():
    code, lab = assemble('banktest')
    card = Card(size=16, low8=True)
    for i in range(0x2000):                 # something in block 1 to keep
        card.phys[0x2000 + i] = (i * 5) & 0xFF
    before = bytes(card.phys[0x2000:0x4000])
    m = call(card, code, lab['START'], limit=2000)
    check('BANKTEST with banking: banks wrong', m.bc, 0)
    check('BANKTEST: block 32 ignored', card.rd(lab['KEPT31']), 0)
    check('BANKTEST: block 1 back and unchanged', (card.rd(lab['SAME1']),
          bytes(card.phys[0x2000:0x4000]) == before), (0, True))
    check('BANKTEST: blocks 8..31 hold their own fill',
          all(card.phys[(n << 13) + 0x123] == (n ^ 0x21 ^ 0x23) for n in range(8, 32)), True)

    card = Card(size=16, low8=False)        # 8K off: POKE 16,140 does nothing
    m = call(card, code, lab['START'], limit=2000)
    check('BANKTEST with the 8K off: all 24 wrong', m.bc, 24)


if __name__ == '__main__':
    maptest()
    banktest()
    print('%d of %d checks passed' % (sum(OK), len(OK)))
    sys.exit(0 if all(OK) else 1)
