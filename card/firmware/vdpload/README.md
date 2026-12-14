# VDPLOAD: timing the card's watched fetches from outside

A load for the listening card (`../bustest`, "Listening to another card") to time the
serving card's answers while the TMS9918A frame interrupt is in use (`../vdpnmi`). The
measurement is made from outside on purpose: builds that timed themselves on the serving
card crashed the computer, because any instruction added before the card drives the bus,
or after M1 rises when the refresh is due, moves the timing being measured.

VDPLOAD runs in FAST mode for about six and a half minutes (96 x 65,536 passes), then
prints DONE. Each pass rewrites register 1 (an `OUT`, then a fetch the card watches),
reads status so the next frame end brings an NMI, and runs CB-, DD-, FD- and ED-prefixed
instructions. It reads no keys: in FAST mode a keyboard read also starts the card's
VSYNC handling, and an earlier version that did so, with an `OUT` every pass, saw the
computer restart a few seconds in (the likely cause; not proved).

- `RUN`: mode 0, IE on, the card's NMIs about 60 a second.
- `POKE 16514,1` then `RUN`: mode 1, IE off, the same loop as a baseline.

While it runs: `tools/bustest.py sweep rd 0 --from 20 --to 96 --step 2 --ref 94`.

## Result, 2026-12-13 (TS1000, hdmi-17)

Opcode fetches below 8000h, by delay after RD falls (about 9,830 samples at each):

| Mode | 250 ns | 269 ns | 288 ns | 298 ns | 308 ns | Last change seen |
|---|---|---|---|---|---|---|
| IE on, NMIs | 9.3% | 44.3% | 88.0% | 99.3% | 100% | about 350 ns |
| IE off | 8.4% | 43.8% | 87.3% | 99.3% | 100% | about 375 ns |

The two match: the watched path costs nothing the listener can see. The Z80 takes the
byte as RD rises, about 450 ns after it fell, so the worst fetch seen has some 75 ns in
hand and the usual one about 150 ns. These RAM fetches settle later than the ROM fetches
at the K cursor (202 ns): the bus reads all high until about 240 ns. Not looked into.

In mode 0 the loop ran to the end, some 23,000 NMIs, with no fetch broken.

## Building

```bash
python3 make_vdpload.py
```

USR is called from the ROM's calculator, which keeps a pointer in HL': VDPLOAD counts in
the alternate set, so it saves BC', DE' and HL' and gives them back, as well as IX and A'.
