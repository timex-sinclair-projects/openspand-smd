#!/usr/bin/env python3
"""Assemble probe.asm (z80asm) and write ts1500_probe.h, the C header the card
port includes. Run it after changing probe.asm, then copy the header into the
OpenSpand_SW source tree and regenerate card-pins.patch.

    python3 make_probe.py            # writes ts1500_probe.h next to this script
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def assemble():
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'probe.bin')
        try:
            subprocess.run(['z80asm', '-o', out, os.path.join(HERE, 'probe.asm')],
                           check=True)
        except FileNotFoundError:
            sys.exit('z80asm not found (brew install z80asm, or apt install z80asm)')
        with open(out, 'rb') as f:
            return f.read()


def header(code):
    assert len(code) == 128, len(code)
    rows = [', '.join('0x%02x' % b for b in code[i:i + 12]) for i in range(0, len(code), 12)]
    return ('''// OpenSpand Card: the TS1500 probe, assembled from card/firmware/ts1500probe/probe.asm
// by make_probe.py. Z80 code the card serves at 0000h for a moment at power-on to see
// whether the computer has RAM of its own at 8000h..BFFFh. See ts1500_detect().

#ifndef _TS1500_PROBE_H_
#define _TS1500_PROBE_H_

#define TS1500_PROBE_RESULT 0x4000  // bit 0: RAM at 8000h..9FFFh, bit 1: at A000h..BFFFh
#define TS1500_PROBE_DONE   0x4001  // 0xA5 once the probe has run to its end

// Not const: it has to be in RAM. Core 1 reads it while answering the Z80, and a first
// read from flash is too slow there (the Z80 got the byte of the cycle before).
uint8_t ts1500Probe[128] = {
    ''' + ',\n    '.join(rows) + '''
};

#endif // _TS1500_PROBE_H_
''')


def main():
    text = header(assemble())
    path = os.path.join(HERE, 'ts1500_probe.h')
    with open(path, 'w') as f:
        f.write(text)
    print(f'wrote {path}')


if __name__ == '__main__':
    main()
