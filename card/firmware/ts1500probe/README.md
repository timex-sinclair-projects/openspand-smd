# TS1500 probe

How the card port finds out, at power-on, whether the computer has RAM of its own
at 8000h..BFFFh. A TS1500 does (see **TS1500 RAM** in `card/README.md`); a ZX81 or
TS1000 does not.

- `probe.asm`: the Z80 code. The card serves it at 0000h for a moment in place of
  the ROM and keeps off the data bus at 8000h..BFFFh while it runs. Its comments say
  what it does and where it leaves the answer.
- `make_probe.py`: assembles it with z80asm and writes `ts1500_probe.h`.
- `ts1500_probe.h`: the bytes as a C array. The same file is in the port
  (`card-pins.patch`); `ts1500_detect()` in `reset_impl.h` uses it. The array is not
  `const`, so that it sits in RAM: core 1 cannot read flash fast enough to answer the
  Z80 from it.
- `test_probe.py`: runs the probe in a Z80 model (`pip install z80`) of a TS1500, of
  a computer with nothing at 8000h, and of ones with RAM in half the range.

After changing `probe.asm`: run `make_probe.py` and `test_probe.py`, copy the header
into the OpenSpand source tree, and regenerate `card-pins.patch`.
