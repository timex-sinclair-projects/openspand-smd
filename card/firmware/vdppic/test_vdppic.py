#!/usr/bin/env python3
"""Run VDPPIC's machine code in a Z80 model (pip install z80) against the card's
TMS9918A port code and line renderer (../vdptest/vdpshim.so), check the picture it
makes, and save it as vdppic-expected.png: what the HDMI output should show.

    cc -O2 -shared -fPIC -I <OpenSpand_SW> -o ../vdptest/vdpshim.so ../vdptest/vdpshim.c
    python3 test_vdppic.py <OpenSpand_SW>
"""
import ctypes
import os
import re
import struct
import sys
import zlib

import z80

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_vdppic as mk  # noqa: E402

DONE = 0x0000               # USR returns here, to a JR $ that holds it
T_VDP = 3250000 // 60       # Z80 T-states in one of the card's frames
W, H = 256, 192
# vrEmuTms9918's palette; 0 (transparent) shown black
PALETTE = [0x000000, 0x000000, 0x21C942, 0x5EDC78, 0x5455ED, 0x7D75FC, 0xD3524D,
           0x43EBF6, 0xFD5554, 0xFF7978, 0xD3C153, 0xE5CE80, 0x21B03C, 0xC95BBA,
           0xCCCCCC, 0xFFFFFF]


def zx81_rom(sw):
    text = open(os.path.join(sw, 'src', 'rom', 'zx81rom_ed3.h')).read()
    body = text[text.index('{') + 1:text.rindex('}')]
    rom = bytes(int(x, 16) for x in re.findall(r'0x([0-9A-Fa-f]{2})', body))
    assert len(rom) == 8192, len(rom)
    return rom


def png(path, rows):
    """rows: lists of 0xRRGGBB."""
    raw = b''.join(b'\0' + b''.join(struct.pack('>I', c)[1:] for c in r) for r in rows)

    def chunk(kind, data):
        return (struct.pack('>I', len(data)) + kind + data +
                struct.pack('>I', zlib.crc32(kind + data) & 0xFFFFFFFF))
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n')
        f.write(chunk(b'IHDR', struct.pack('>IIBBBBB', len(rows[0]), len(rows), 8, 2, 0, 0, 0)))
        f.write(chunk(b'IDAT', zlib.compress(raw, 9)))
        f.write(chunk(b'IEND', b''))


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    rom = zx81_rom(sys.argv[1])
    vdp = ctypes.CDLL(os.path.join(HERE, '..', 'vdptest', 'vdpshim.so'))
    vdp.shim_reset()

    code = mk.assemble()
    m = z80.Z80Machine()
    # OpenSpand's ROM has ZXpand's code at 1E00h..1FFFh, not the characters: the
    # test card mustn't read them from there.
    m.set_memory_block(0x0000, rom[:0x1E00] + bytes(range(256)) * 2)
    m.set_memory_block(0x4000, bytes(0x4000))
    m.set_memory_block(mk.MAXUS, bytes(6) + code)
    m.memory[DONE] = 0x18                 # JR $
    m.memory[DONE + 1] = 0xFE
    frames = [0]
    pressed_after = 240                   # SPACE goes down after 4 s

    def port_in(port):
        if port & 0xFF == 0xFE:
            return 0xFE if port >> 8 == 0x7F and frames[0] >= pressed_after else 0xFF
        v = vdp.shim_in(port)
        return 0xFF if v < 0 else v

    m.set_input_callback(port_in)
    m.set_output_callback(lambda port, v: vdp.shim_out(port, v))
    m.sp = 0x7F00
    m.memory[0x7F00] = DONE & 0xFF
    m.memory[0x7F01] = DONE >> 8
    m.pc = mk.CODE

    pix = (ctypes.c_uint8 * (W * H))()
    keep = {}                             # frame number -> picture
    t = 0
    while m.pc != DONE:
        m.ticks_to_stop = 500
        m.run()
        t += 500
        if t >= T_VDP:
            t -= T_VDP
            vdp.shim_render_frame(pix)
            frames[0] += 1
            if frames[0] in (100, 101, 200):
                keep[frames[0]] = bytes(pix)
        assert frames[0] < 600, 'did not return'

    ok = True

    def report(name, good):
        nonlocal ok
        ok &= good
        print('%-56s %s' % (name, 'ok' if good else 'FAIL'))

    p = keep[200]
    at = lambda x, y: p[y * W + x]  # noqa: E731
    report('returned after SPACE, at frame %d' % frames[0], pressed_after <= frames[0] < pressed_after + 3)
    report('status ORed over a frame: %02Xh (E4h)' % m.memory[mk.STAT], m.memory[mk.STAT] == 0xE4)
    bars = [at(16 * c + 4, 40) for c in range(16)]
    report('colour bars: %s' % bars, bars == [4] + list(range(1, 16)))
    # The character set: rows 13, 14 must be the ROM's characters, white (15) on 4.
    font_ok = all((at(8 * (ch % 32) + bit, 104 + 8 * (ch // 32) + row) == 15) ==
                  bool(rom[0x1E00 + 8 * ch + row] & (0x80 >> bit))
                  for ch in range(64) for row in range(8) for bit in range(8))
    report('character set (the ZX81 ROM\'s)', font_ok)
    columns = [at(128 + i, 84) for i in range(8)]
    report('1-pixel columns: %s' % columns, columns == [15, 1] * 4)
    # Sprites on line 136 (ball row 8, full width): four show, the fifth doesn't.
    shown = [at(x + 8, 136) for x in (16, 64, 112, 160, 208)]
    report('five sprites on a line, four shown: %s' % shown, shown == [2, 11, 6, 5, 4])
    moved = [keep[n][184 * W:185 * W].index(7) if 7 in keep[n][184 * W:185 * W] else None
             for n in (100, 101)]
    report('moving sprite: x %s, then one more' % moved, moved[0] is not None and moved[1] == moved[0] + 1)
    title = ''.join(' ' if at(8 * c + 2, 3) == 4 else '#' for c in range(32))
    report('title row has text', '#' in title)

    # The expected HDMI picture: 320 x 240 with the border, at 2x.
    border = PALETTE[4]
    rows = []
    for y in range(240):
        r = [border] * 320
        if 24 <= y < 216:
            r[32:288] = [PALETTE[c] for c in p[(y - 24) * W:(y - 23) * W]]
        rows.append([c for c in r for _ in (0, 1)])
        rows.append(rows[-1])
    out = os.path.join(HERE, 'vdppic-expected.png')
    png(out, rows)
    print('wrote', out)
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
