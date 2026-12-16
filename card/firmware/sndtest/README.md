# SNDTEST: OpenSpand sound test

`SNDTEST.P` is a ZX81 program for checking OpenSpand's sound on the card: each
ZON X-81 chip on its own, both chips together, the Lambda beeper, stereo position,
the envelope, and the samples OpenSpand takes on register 15. Copy it to
the microSD card and `LOAD "SNDTEST"`; it runs by itself and shows a menu. Type a
number and NEWLINE:

| Key | Does | Port writes |
|---|---|---|
| 1 | 440 Hz on chip 0, chip 1 silent | chip 0: 0CFh / 0Fh |
| 2 | 660 Hz on chip 1, chip 0 silent | chip 1: 0DFh / 1Fh |
| 3 | both at once, a fifth apart | both |
| 4 | the beeper at 880 Hz for 2 seconds (screen blanks in FAST) | reads of 0F5h |
| 5 | 440 Hz on chip 0, left, centre, right, 2 seconds each | POKE 17,0/127/254 then POKE 16,50 |
| 6 | samples on register 15, 8 kHz for 3 seconds (FAST) | chip 0: 0CFh / 0Fh |
| 7 | the envelope alone on chip 0, a 453 Hz sawtooth | chip 0 |
| 0 | both chips silent | both |

Tones keep playing after the menu returns, until you pick another, so 1, 2 and 3
are easy to compare. Each tone is on channel A at full volume.

## What to expect

OpenSpand's audio mode is the `A` setting in its config screen.

- **Dual AY or dual YM:** 1 and 2 are different notes, and 3 is both. If 2 is
  silent, or the same note as 1, chip 1 isn't working. Channel A of both chips is
  centred by default, so both come out of both speakers.
- **AY / Lambda or YM / Lambda:** 4 beeps. Chip 1's ports go to chip 0 in these
  modes, so 2 plays 660 Hz on chip 0, and 3 sounds as one note (660 Hz), because
  the second tone overwrites the first.

In the dual modes, 4 should be silent: OpenSpand only listens to port 0F5h in the
Lambda modes.

- **5, stereo:** the 440 Hz note moves from the left speaker to the centre to the
  right, then goes back to the centre (where it starts after a reset) and keeps
  playing. POKE 16,50 sets the position of chip 0's channel A from POKE 17: 0 left,
  127 centre, 254 right.
- **6, samples:** silent. Upstream sends register 15's samples to the LEDs' PWM (and
  its J4 header), not into the sound; the card has PWM on the green LED only. In LED
  mode 8-BIT AUDIO or A-LAW AUDIO (menu L, or POKE 16,161 or 162) the green LED rises
  and falls once a second for three seconds. In BLINKY it doesn't.
- **7, envelope:** a buzz at about 453 Hz in every audio mode, from the envelope with
  the tone and noise off. If it is silent, the envelope isn't running.

## Building

`SNDTEST.P` is committed, so this is only needed after changing the code:

```bash
python3 make_sndtest.py
```

It needs `z80asm` (`brew install z80asm`). `../featuretests/test_featuretests.py
SNDTEST` runs choices 7, 5, 6 and 0 in ZEsarUX and checks the menu comes back. `sndtest.asm` is the machine code; it
sits in line 10's REM after one byte, which the BASIC menu POKEs (16514) before
`RAND USR 16515`.

## Checked so far

In ZEsarUX as a TS1500, the program loads and runs from line 20 by itself. Choices
1, 2, 3 and 0 each make 8 register writes, in the order above, and 4 reads port
0F5h exactly 3520 times and returns to the menu.

On a v0.2 card in a TS1500 (2026-12-11, firmware hdmi-10, dual AY mode, sound over
HDMI): loaded from the microSD, and choices 1 and 2 are two different notes, so both
chips sound. Not reported yet: choice 3, and choice 4 in a Lambda mode.
