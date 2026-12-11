#!/usr/bin/env python3
"""Run OpenSpand's config ROM on a small ZX81 model (needs: pip install z80).

Written to check what a two-card bus trace showed (CONFIG-DEBUG-NOTES.md): the
ROM's main loop called DISPLAY_1 in SLOW mode, which pops four registers nobody
pushed, so where the Z80 went next depended on what memory held above 8000h.

  cfgsim.py path/to/zx81rom_config.h --high and --fill zero

Models what decides the flow of control: the NMI generator (one pulse every
207 T-states while on), the INT line (address bit 6 at the end of each
instruction), the forced NOP for display bytes above 8000h, and the memory
map. Fine video timing (WAIT, sync) is not modelled.

  --high rom     8000h-BFFFh reads the ROM mirror (ZX81/TS1000, 16K in the card)
  --high and     8000h-BFFFh reads ROM mirror AND a RAM that also takes writes
  --high ram     8000h-BFFFh is plain RAM
"""
import argparse
import random
import sys

import z80

LINE = 207


class ZX81:
    def __init__(self, rom, high, fill, seed=1, screen_at=650000, verbose=False):
        # screen_at: the firmware draws the menu 200 ms after it lets go of reset
        self.rom = rom
        self.high = high
        rnd = random.Random(seed)
        def block(n):
            if fill == 'zero':
                return bytearray(n)
            if fill == 'ff':
                return bytearray(b'\xff' * n)
            return bytearray(rnd.randrange(256) for _ in range(n))
        self.ram = block(0x4000)        # 4000h-7FFFh, echoed at C000h
        self.iram = block(0x4000)       # whatever else answers at 8000h
        self.m = m = z80.Z80Machine()
        m.mark_addrs(0, 0x10000, m.READ_MARK | m.WRITE_MARK)
        m.set_read_callback(self.rd)
        m.set_write_callback(self.wr)
        m.set_input_callback(self.inp)
        m.set_output_callback(self.out)
        m.pc = 0
        m.sp = 0xFFFF
        m.af = 0xFFFF
        m.alt_af = 0xFFFF
        m.iff1 = m.iff2 = False
        self.t = 0
        self.nmi_on = True              # as left by the K screen
        self.hs_next = 100
        self.nmi_pending = False
        self.last_addr = None
        self.n_access = 0
        self.screen_at = screen_at
        self.verbose = verbose
        self.log = []
        self.counts = dict(restart=0, nmi=0, intack=0, scan=0, nop=0, odd=0)
        self.frames = []
        self._frame = dict(nmi=0, intack=0, nop=0)
        self.pcs = {}

    # memory -------------------------------------------------------------
    def peek(self, a):
        if a < 0x4000:
            return self.rom[a & 0x1FFF]
        if a < 0x8000 or a >= 0xC000:
            return self.ram[a & 0x3FFF]
        if self.high == 'rom':
            return self.rom[a & 0x1FFF]
        if self.high == 'and':
            return self.rom[a & 0x1FFF] & self.iram[a & 0x3FFF]
        return self.iram[a & 0x3FFF]

    def rd(self, a):
        self.last_addr = a
        self.n_access += 1
        return self.peek(a)

    def wr(self, a, v):
        self.last_addr = a
        self.n_access += 1
        if a < 0x4000:
            return
        if a < 0x8000 or a >= 0xC000:
            self.ram[a & 0x3FFF] = v
        elif self.high != 'rom':
            self.iram[a & 0x3FFF] = v

    def inp(self, port):
        self.last_addr = port
        self.n_access += 1
        if not port & 1:
            if (port >> 8) == 0xFE:
                self.counts['scan'] += 1
                self.frames.append(self._frame)
                self._frame = dict(nmi=0, intack=0, nop=0)
            return 0x1F
        return 0xFF

    def out(self, port, v):
        self.last_addr = port
        self.n_access += 1
        if not port & 2:
            self.nmi_on = False
        elif not port & 1:
            self.nmi_on = True

    # one instruction ------------------------------------------------------
    def step(self):
        m = self.m
        pc = m.pc
        if self.t >= self.screen_at:
            self.screen_at = 1 << 62
            a = (self.ram[0x0C] | self.ram[0x0D] << 8) & 0x3FFF
            self.ram[a] = 0x76
            a += 1
            for _ in range(24):
                for _ in range(32):
                    self.ram[a & 0x3FFF] = 0
                    a += 1
                self.ram[a & 0x3FFF] = 0x76
                a += 1
        prefix = m.int_disabled and not m.halted and self.peek((pc - 1) & 0xFFFF) in (0xDD, 0xFD)
        m1_only = False
        if m.halted:
            m.r = (m.r & 0x80) | ((m.r + 1) & 0x7F)
            dt = 4
            m1_only = True
            bus_r = (m.r - 1) & 0x7F
        elif pc >= 0x8000 and not prefix and not (self.peek(pc) & 0x40):
            # the ULA turns a display byte into a NOP
            m.pc = (pc + 1) & 0xFFFF
            m.r = (m.r & 0x80) | ((m.r + 1) & 0x7F)
            dt = 4
            m1_only = True
            bus_r = (m.r - 1) & 0x7F
            self._frame['nop'] += 1
            self.counts['nop'] += 1
        else:
            if pc == 0:
                self.counts['restart'] += 1
                if self.verbose:
                    self.log.append((self.t, 'RESTART sp=%04X' % m.sp))
            if 0x1E00 <= pc < 0x8000:           # running the character set or RAM as code
                self.counts['odd'] += 1
                if self.verbose and len(self.log) < 400:
                    self.log.append((self.t, 'odd pc %04X sp=%04X' % (pc, m.sp)))
            self.pcs[pc] = self.pcs.get(pc, 0) + 1
            self.n_access = 0
            self.last_addr = None
            t0 = m.frame_tick
            m.ticks_to_stop = 1
            m.run()
            dt = (m.frame_tick - t0) % 100000
            op = self.peek(pc)
            n_m1 = 2 if op in (0xCB, 0xED) else 1
            m1_only = self.n_access <= n_m1
            bus_r = (m.r - 1) & 0x7F
        self.t += dt
        # NMI generator
        while self.hs_next <= self.t:
            if self.nmi_on:
                self.nmi_pending = True
            self.hs_next += LINE
        if m.int_disabled and not m.halted:
            return                      # after EI or a prefix: no interrupt yet
        if self.nmi_pending:
            self.nmi_pending = False
            m.halted = False
            sp = (m.sp - 2) & 0xFFFF
            self.wr(sp, m.pc & 0xFF)
            self.wr((sp + 1) & 0xFFFF, m.pc >> 8)
            m.sp = sp
            m.pc = 0x66
            m.iff1 = False
            m.r = (m.r & 0x80) | ((m.r + 1) & 0x7F)
            self.t += 11
            self.counts['nmi'] += 1
            self._frame['nmi'] += 1
            return
        if m.iff1:
            if m1_only:
                low = not (bus_r & 0x40)
            else:
                low = not (self.last_addr & 0x40)
            if low:
                t0 = m.frame_tick
                m.on_handle_active_int()
                self.t += (m.frame_tick - t0) % 100000
                self.counts['intack'] += 1
                self._frame['intack'] += 1
                self.hs_next = self.t + 16      # the ULA lines its counter up on the acknowledge

    def run(self, ticks):
        end = self.t + ticks
        while self.t < end:
            self.step()


def load_rom(path):
    data = open(path, 'rb').read()
    if path.endswith('.h'):
        import re
        body = data.decode().split('{', 1)[1]
        data = bytes(int(x, 16) for x in re.findall(r'0x[0-9a-fA-F]{2}', body))
    if len(data) != 8192:
        sys.exit('%s: %d bytes, expected an 8K ROM' % (path, len(data)))
    return data


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rom', help='zx81rom_config.h or an 8K binary')
    ap.add_argument('--high', choices=('rom', 'and', 'ram'), default='rom')
    ap.add_argument('--fill', choices=('zero', 'ff', 'random'), default='zero',
                    help='what RAM holds to begin with')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--seconds', type=float, default=2.0)
    a = ap.parse_args()
    z = ZX81(load_rom(a.rom), a.high, a.fill, a.seed)
    z.run(int(a.seconds * 3250000))
    c = z.counts
    print('high=%s fill=%s seed=%d, %.1f s of Z80 time' % (a.high, a.fill, a.seed, a.seconds))
    print('  fetches at 0000h: %d   instructions run from the character set or RAM: %d'
          % (c['restart'], c['odd']))
    print('  interrupts %d, NMIs %d, display bytes %d, keyboard scans %d'
          % (c['intack'], c['nmi'], c['nop'], c['scan'] // 2))
    fr = z.frames
    pairs = [(fr[i]['intack'] + fr[i + 1]['intack'], fr[i]['nmi'] + fr[i + 1]['nmi'],
              fr[i]['nop'] + fr[i + 1]['nop']) for i in range(0, len(fr) - 1, 2)]
    tally = {}
    for p in pairs[len(pairs) // 2:]:
        tally[p] = tally.get(p, 0) + 1
    print('  per keyboard scan, second half of the run (a good SLOW screen is 193, 62, 6144):')
    for p, n in sorted(tally.items(), key=lambda kv: -kv[1])[:4]:
        print('    %5d times: interrupts %d, NMIs %d, display bytes %d' % ((n,) + p))


if __name__ == '__main__':
    main()
