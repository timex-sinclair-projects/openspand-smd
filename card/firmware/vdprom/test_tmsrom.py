#!/usr/bin/env python3
"""Boot the TMS9918A ROM (Ea, and Eb if given) in a Z80 model (pip install z80) against
the card's own code (../vdptest/vdpshim.so): the ROM served through the card's read map
and FDh latch, every opcode fetch through the card's NMI injection, and the VDP's ports,
frames and renderer. Then type a line of BASIC on the keyboard and look at the picture.

    cc -O2 -shared -fPIC -I <OpenSpand_SW> -o ../vdptest/vdpshim.so ../vdptest/vdpshim.c
    python3 test_tmsrom.py <OpenSpand_SW> <Ea.bin> [<Eb.bin>] [--load <dir> <NAME>...]

The ROM is built as make_tmsrom.py builds custom.rom, with LOAD from the microSD. With
--load, the card's file API on ports 07h and 17h is stood in for by a model serving the
.P files in <dir> (the card's side is the ZXpand code from upstream, unchanged), and
each NAME is LOADed from BASIC and run for a while.

Writes tmsrom-*.png (the 256 x 192 TMS picture, unbordered). The ROMs are not in this
repository: they come from the user's own EPROM dumps.
"""
import argparse
import ctypes
import os
import re
import struct
import sys
import zlib

import z80

import make_tmsrom

HERE = os.path.dirname(os.path.abspath(__file__))
T_VDP = 3250000 / 60        # Z80 T-states in one of the card's frames
W, H = 256, 192
PALETTE = [0x000000, 0x000000, 0x21C942, 0x5EDC78, 0x5455ED, 0x7D75FC, 0xD3524D,
           0x43EBF6, 0xFD5554, 0xFF7978, 0xD3C153, 0xE5CE80, 0x21B03C, 0xC95BBA,
           0xCCCCCC, 0xFFFFFF]

# ZX81 keyboard: (row address bit A8..A15, data bit)
KEYS = {}
for row, names in enumerate([['SHIFT', 'Z', 'X', 'C', 'V'], ['A', 'S', 'D', 'F', 'G'],
                             ['Q', 'W', 'E', 'R', 'T'], ['1', '2', '3', '4', '5'],
                             ['0', '9', '8', '7', '6'], ['P', 'O', 'I', 'U', 'Y'],
                             ['NEWLINE', 'L', 'K', 'J', 'H'], ['SPACE', '.', 'M', 'N', 'B']]):
    for bit, name in enumerate(names):
        KEYS[name] = (row, bit)


def sinclair_rom(sw):
    text = open(os.path.join(sw, 'src', 'rom', 'zx81rom_ed3.h')).read()
    body = text[text.index('{') + 1:text.rindex('}')]
    rom = bytes(int(x, 16) for x in re.findall(r'0x([0-9A-Fa-f]{2})', body))
    assert len(rom) == 8192, len(rom)
    return rom


def png(path, pix, vdp):
    rows = [[PALETTE[c] for c in pix[y * W:(y + 1) * W]] for y in range(H)]
    raw = b''.join(b'\0' + b''.join(struct.pack('>I', c)[1:] for c in r) for r in rows)

    def chunk(kind, data):
        return (struct.pack('>I', len(data)) + kind + data +
                struct.pack('>I', zlib.crc32(kind + data) & 0xFFFFFFFF))
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n')
        f.write(chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)))
        f.write(chunk(b'IDAT', zlib.compress(raw, 9)))
        f.write(chunk(b'IEND', b''))


class Computer:
    """A TS1000 with the card: ROM from the card, RAM 4000h..7FFFh, the card's VDP."""

    def __init__(self, vdp, rom, sinclair):
        self.vdp = vdp
        vdp.shim_reset()
        buf = ctypes.create_string_buffer(rom, len(rom))
        sbuf = ctypes.create_string_buffer(sinclair, 8192)
        vdp.shim_rom_load(buf, len(rom), sbuf)
        m = self.m = z80.Z80Machine()
        m.set_memory_block(0x4000, bytes(0x8000))      # the card's RAM, 16-48K
        self.pressed = set()
        self.step = {'fetches': 1, 'first': True, 'kind': 'hl'}
        self.fd_in = self.fd_out = 0
        self.nmis = 0
        for a in range(0x10000):
            m.mark_addr(a, m.READ_MARK)
        m.set_read_callback(self.on_read)
        m.set_input_callback(self.on_in)
        m.set_output_callback(self.on_out)
        m.pc = 0
        self.t = 0.0
        self.last = m.frame_tick
        self.next_frame = T_VDP
        self.frames = 0
        self.pix = (ctypes.c_uint8 * (W * H))()

    def real(self, a):
        if a < 0x4000:
            return self.vdp.shim_rom_byte(a)
        if a >= 0xC000:
            return 0xFF                     # nothing there in this model
        if a >= 0x8000 and self.ram16:
            return self.vdp.shim_rom_byte(a & 0x1FFF)   # 16K: ROM copies, writes lost
        return self.m.memory[a]

    def on_read(self, a):
        real = self.real(a)
        s = self.step
        if s['fetches']:
            served = self.vdp.shim_m1(a, real)
            s['fetches'] -= 1
            if s['first'] and served in (0xCB, 0xED) and not (served == 0xCB and s['kind'] != 'hl'):
                s['fetches'] = 1
            s['first'] = False
            if a == 0x0066 and served == real:
                self.nmis += 1
            return served
        return self.vdp.shim_read(a, real)

    files = None            # a folder of .P files: the card's file API, modelled
    ram16 = False           # 16K of RAM (4000h..7FFFh), not 16-48K

    def on_in(self, port):
        if self.files is not None and port & 0xFF == 0x17:
            return 0x00                     # never busy
        if self.files is not None and port & 0xFF == 0x07:
            v = self.zx_out[0] if self.zx_out else 0xFF
            self.zx_out = self.zx_out[1:]
            return v
        if port & 0xFF == 0xFE:
            v = 0x1F
            for name in self.pressed:
                row, bit = KEYS[name]
                if not (port >> (8 + row)) & 1:
                    v &= ~(1 << bit)
            return v | 0x80                 # bit 6 clear: 60 Hz
        if port & 0xFF == 0xFD:
            self.fd_in += 1
        v = self.vdp.shim_in(port)
        return 0xFF if v < 0 else v

    def on_out(self, port, v):
        if self.files is not None and port & 0xFF == 0x07:
            self.zx_cmd(port >> 8, v)
            return
        if port & 0xFF == 0xFD:
            self.fd_out += 1
        self.vdp.shim_out(port, v)

    def zx_cmd(self, hi, v):
        if hi == 0x00:                      # PRT0: FFh starts writing the buffer
            self.zx_buf = []
        elif hi == 0x40:                    # PRT2: a byte into it
            self.zx_buf.append(v)
        elif hi == 0x80 and v == 0x00:      # PRT4 0: open to read
            name = ''.join(zx81_char(c & 0x3F) for c in self.zx_buf[:self.zx_buf.index(0)])
            path = os.path.join(self.files, name + '.p')
            if not os.path.exists(path):
                self.zx_out = [0x44]        # FatFs "no file", as the card reports it
                return
            self.zx_file = open(path, 'rb').read()
            self.zx_pos = 0
            n = len(self.zx_file)
            info = bytes(6) + bytes([n & 0xFF, n >> 8 & 0xFF, n >> 16 & 0xFF, 0])
            self.zx_out = [0x40] + list(info)
            self.loaded.append(name)
        elif hi == 0x80 and v == 0x80:      # PRT4 80h: close; what the loader wrote
            self.zx_out = [0x40]
            self.at_close = bytes(self.m.memory[0x4009:0x4009 + len(self.zx_file)])
        elif hi == 0xA0:                    # PRT5 n: read n bytes (0: 256)
            n = v or 256
            d = self.zx_file[self.zx_pos:self.zx_pos + n]
            self.zx_pos += n
            self.zx_out = [0x40] + list(d) + [0] * (n - len(d))
        else:
            raise RuntimeError('file API: %02X07h <- %02Xh not modelled' % (hi, v))

    def run_frames(self, n):
        m = self.m
        end = self.frames + n
        while self.frames < end:
            self.step.update(fetches=1, first=True, kind=m.index_rp_kind)
            m.ticks_to_stop = 1
            m.run()
            now = m.frame_tick
            self.t += now - self.last if now >= self.last else now
            self.last = now
            if m.halted:
                raise RuntimeError('halted at %04Xh' % m.pc)
            if self.t >= self.next_frame:
                self.next_frame += T_VDP
                self.frames += 1
                self.vdp.shim_render_frame(self.pix)   # core 0: draw, then end the frame

    def type(self, keys, hold=6, gap=6):
        for k in keys:
            names = k if isinstance(k, tuple) else (k,)
            self.pressed = set(names)
            self.run_frames(hold)
            self.pressed = set()
            self.run_frames(gap)

    def name_table_text(self, vram):
        base = (self.vdp_reg(2) & 0x0F) << 10
        lines = []
        for row in range(24):
            codes = vram[base + row * 32: base + row * 32 + 32]
            lines.append(''.join(zx81_char(c) for c in codes))
        return lines

    def vdp_reg(self, n):
        return self.vdp.shim_reg(n)


def zx81_char(c):
    table = ' ??????????"#$:?()><=+-*/;,.0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    inv = c & 0x80
    c &= 0x7F
    ch = table[c] if c < len(table) else '?'
    return ch.lower() if inv and ch.isalpha() else ('#' if inv and ch == ' ' else ch)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('sw')
    ap.add_argument('ea')
    ap.add_argument('eb', nargs='?')
    ap.add_argument('--load', nargs='+', metavar=('DIR', 'NAME'))
    ap.add_argument('--16k', dest='ram16', action='store_true',
                    help='16K of RAM: a file that won\'t fit below RAMTOP must give report 4')
    ap.add_argument('--run', type=int, default=0, metavar='FRAMES',
                    help='then GOTO 1 (keeping the variables) for this many frames')
    a = ap.parse_args()
    Computer.ram16 = a.ram16
    sw = a.sw
    rom, _ = make_tmsrom.build(open(a.ea, 'rb').read(), open(a.eb, 'rb').read() if a.eb else None)
    vdp = ctypes.CDLL(os.environ.get('VDPSHIM') or os.path.join(HERE, '..', 'vdptest', 'vdpshim.so'))
    vdp.shim_vram.restype = ctypes.POINTER(ctypes.c_uint8)
    c = Computer(vdp, rom, sinclair_rom(sw))
    ok = True

    def report(name, good):
        nonlocal ok
        ok &= bool(good)
        print('%-60s %s' % (name, 'ok' if good else 'FAIL'))

    try:
        c.run_frames(300)
        err = None
    except RuntimeError as e:
        err = str(e)
    report('boots for 5 seconds' + ('' if err is None else ': ' + err), err is None)
    vram = c.vdp.shim_vram()
    v = bytes(vram[i] for i in range(0x4000))
    text = c.name_table_text(v)
    print('  regs:', ' '.join('%02X' % c.vdp_reg(i) for i in range(8)),
          ' IN FD %d, OUT FD %d, NMIs %d, PC %04Xh' % (c.fd_in, c.fd_out, c.nmis, c.m.pc))
    for line in text:
        print('  |' + line + '|')
    png(os.path.join(HERE, 'tmsrom-boot.png'), c.pix, vdp)
    report('K cursor in the picture', any('k' in l for l in text))
    if err is None:
        n0, f0 = c.nmis, c.frames
        c.run_frames(120)
        n, f = c.nmis - n0, c.frames - f0
        report('NMIs at the K cursor: %d in %d frames' % (n, f), n in (f - 1, f, f + 1))
        # PRINT "HI" NEWLINE: P in K mode is PRINT, SHIFT+P is "
        c.type(['P', ('SHIFT', 'P'), 'H', 'I', ('SHIFT', 'P'), 'NEWLINE'])
        c.run_frames(30)
        v = bytes(vram[i] for i in range(0x4000))
        text = c.name_table_text(v)
        for line in text:
            print('  |' + line + '|')
        png(os.path.join(HERE, 'tmsrom-typed.png'), c.pix, vdp)
        report('PRINT "HI" prints HI', text[0].startswith('HI'))

        def usr(addr):          # RAND USR addr: T in K mode, then FUNCTION L
            c.type(['T', ('SHIFT', 'NEWLINE'), 'L'] + list(str(addr)) + ['NEWLINE'])
            c.run_frames(30)

        # SET_COLR: POKE 16424,79 (ink 4, paper 15) then RAND USR 7881
        c.type(['O'] + list('16424') + [('SHIFT', '.')] + list('79') + ['NEWLINE'])
        c.run_frames(20)
        usr(7881)
        v = bytes(vram[i] for i in range(0x4000))
        colour = (c.vdp_reg(3) << 6) & 0x3FC0
        report('USR 7881: R7 %02Xh, colour table %02Xh' % (c.vdp_reg(7), v[colour]),
               c.vdp_reg(7) == 0x4F and v[colour:colour + 32] == bytes([0x4F]) * 32)
        pat = (c.vdp_reg(4) & 7) << 11
        before = v[pat:pat + 2048]
        usr(7804)
        v = bytes(vram[i] for i in range(0x4000))
        lower = v[pat:pat + 2048]
        report('USR 7804: %d pattern bytes change' % sum(a != b for a, b in zip(before, lower)),
               lower != before)
        usr(7868)
        v = bytes(vram[i] for i in range(0x4000))
        report('USR 7868: the Sinclair patterns back', v[pat:pat + 2048] == before)
        text = c.name_table_text(v)
        for line in text:
            print('  |' + line + '|')
        png(os.path.join(HERE, 'tmsrom-hooks.png'), c.pix, vdp)
        report('report 0/0 after the hooks', text[23].startswith('0/0'))

    if err is None and a.load:
        for name in a.load[1:]:
            c = Computer(vdp, rom, sinclair_rom(sw))     # a fresh boot for each
            vram = c.vdp.shim_vram()
            c.run_frames(240)
            c.files = a.load[0]
            c.loaded = []
            c.type(['J', ('SHIFT', 'P')] + [('SHIFT', 'J') if ch == '-' else ch for ch in name]
                   + [('SHIFT', 'P'), 'NEWLINE'])
            try:
                c.run_frames(600)
                err = None
            except RuntimeError as e:
                err = str(e)
            v = bytes(vram[i] for i in range(0x4000))
            text = c.name_table_text(v)
            for line in text:
                print('  |' + line + '|')
            path = os.path.join(c.files, name + '.p')
            if a.ram16 and os.path.exists(path) and 0x4009 + os.path.getsize(path) > 0x8000:
                report('LOAD "%s", too big for 16K: report %s' % (name, text[23].strip()),
                       err is None and text[23].strip().startswith('4/'))
                continue
            if not os.path.exists(path):
                report('LOAD "%s", no such file: report %s' % (name, text[23].strip()),
                       err is None and '/' in text[23] and not text[23].startswith('0/'))
                continue
            data = open(path, 'rb').read()
            same = getattr(c, 'at_close', None) == data
            c.at_close = None
            png(os.path.join(HERE, 'tmsrom-%s.png' % name.lower()), c.pix, vdp)
            report('LOAD "%s": %d bytes, the program as in the file%s'
                   % (name, len(data), '' if err is None else ': ' + err),
                   err is None and name in c.loaded and same)
            if err is None and a.run:
                c.type(['G', '1', 'NEWLINE'])
                try:
                    c.run_frames(a.run)
                    err = None
                except RuntimeError as e:
                    err = str(e)
                v = bytes(vram[i] for i in range(0x4000))
                for line in c.name_table_text(v):
                    print('  |' + line + '|')
                print('  regs:', ' '.join('%02X' % c.vdp_reg(i) for i in range(8)), ' PC %04Xh' % c.m.pc)
                png(os.path.join(HERE, 'tmsrom-%s-run.png' % name.lower()), c.pix, vdp)
                report('GOTO 1 in "%s" for %d frames%s' % (name, a.run, '' if err is None else ': ' + err),
                       err is None)
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
