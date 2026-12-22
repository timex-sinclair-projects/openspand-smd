# Card v0.2 feature test plan

Every feature of the OpenSpand Card rev 0.2 and its port of OpenSpand 0.51.4, except the
TMS9918A emulation (config option 9) and Chroma 81 colour (option K), which have their own
test records in [README.md](README.md#tms9918a) and `firmware/chromatest`.

The feature list comes from upstream's manual for 0.51.4
(`OpenSpand_manual.md` on [codeberg](https://codeberg.org/NollKollTroll/OpenSpand)) and
from what the card changes. Where the card has no hardware for an upstream feature, the
plan says so in [Not on this card](#not-on-this-card) instead of testing it.

**Test programs.** Where a step can be run by a ZX81 program, the program is named in the
step (in capitals, such as MAPTEST). They are in
[firmware/featuretests](firmware/featuretests/README.md), plus SNDTEST and MEMTEST in
their own folders. Copy the `.P` files to the microSD and `LOAD "NAME"`; each runs by
itself and says what it expects.

## How to run it

- **Machines.** A TS1000 is the reference. Repeat the starred (★) tests on the TS1500 and,
  when one is available, an American ZX81. The ZX81 on the bench is set for 50 Hz
  (MARGIN 55): use it only for tests that don't depend on frame timing, and say so in
  the record.
- **Build.** Note the build (hdmi-NN) with every result. Run with options 9 and K off,
  so neither feature can mask or cause a fault, except where a test says otherwise.
- **Timing.** Don't time the card from its own firmware. Use a second card with the
  `firmware/bustest` listening image on the bus.
- **Record.** Add each result to a table like the TMS9918A one: date, machine, build,
  test, result. A test passes only as seen on the machine, not in ZEsarUX or a model.
- **Status column below.** *done* = passed on hardware already (re-run as a regression
  check after a build that touches it); *part* = partly covered; blank = not yet tried.

## 1. Hardware (bring-up firmware)

Run `firmware/bringup` on every newly built card, before OpenSpand. Its table in
`firmware/bringup/README.md` gives the pass conditions.

| # | Test | Status |
|---|---|---|
| 1.1 | Supplies: no shorts unpowered; 3.3 V at U1 pin 5, 1.2 V at U9 pin 5 on USB | done |
| 1.2 | `i2c` (0x27, 0x50, 0x68), `rtc`, `eeprom`, `sd` at three speeds | done |
| 1.3 | `shorts`, `leds`, `inputs` (four buttons less BOOTSEL/RUN, DE-9 five lines) | done |
| 1.4 | `dvi 30`, `dvi1 30`, `hdmi 60` on at least two displays | done |
| 1.5 | In a TS1000: `clock` (≈3.25 MHz), `bus`, `opens` | done |
| 1.6 | Current draw from the ZX81's +5 V with the port running, HDMI connected and not | |
| 1.7 | Hand-fitted parts: LED polarity, each button's plunger reaches through the case | |
| 1.8 | Card on the expansion bus beside another card, both directions of seating | |

## 2. Boot, reset and power

| # | Test | Pass | Status |
|---|---|---|---|
| 2.1 ★ | Cold start, card powered only from the ZX81 | K cursor on HDMI and the ZX81's own video | done (TS1000) |
| 2.2 | ZX81 power-cycled with USB connected (power watch) | card restarts itself; K cursor | done (TS1000) |
| 2.3 | ZX81 left off on USB for a minute, then on | as 2.2; RESET held low while off | |
| 2.4 | RESET tap (< 1.5 s) | both LEDs on while held; soft reset to K | done (TS1000) |
| 2.5 | RESET held 1.5–5 s | green off at 1.5 s; SD remounted (CAT works after swapping cards) | |
| 2.6 | RESET held > 5 s | red off at 5 s; settings back to defaults after reset; `O` shows AUTO | |
| 2.7 | RUN button | card and ZX81 restart, K cursor | |
| 2.8 | Watchdog: a command that runs over 5 s (e.g. LOAD from a very slow/removed SD) | card and ZX81 reset; no lock-up | |
| 2.9 | Firmware update: BOOTSEL + tap RUN, `picotool load` | flashes, boots new build | done |
| 2.10 | Firmware update: hold CONFIG at power-up | boot ROM drive appears | |
| 2.11 | 20 power cycles in a row (cold and USB) | K cursor every time | |

## 3. Picture

| # | Test | Pass | Status |
|---|---|---|---|
| 3.1 ★ | K screen and a full screen of text | centred, white, no sparkles | done (TS1000) |
| 3.2 | ZX81's own video out alongside HDMI | same picture on a TV | |
| 3.3 | SLOW mode program with movement (VIDTEST) | no tearing; held through line entry | |
| 3.4 | FAST mode (VIDTEST's last part) | goes black after ≈100 ms, comes back after | |
| 3.5 | `firmware/vsynctest` (tight keyboard/OUT loop) | no watchdog reset | done (TS1000) |
| 3.6 | Video mode, menu V / POKE 16,90–93: normal, inverted, white and black border (VIDTEST) | HDMI follows each | |
| 3.7 | Pseudo hi-res program (e.g. a "hi-res" game using the ROM's character rows) | correct | |
| 3.8 | Displays: two HDMI TVs, a monitor via HDMI-to-DVI cable, an HDMI capture box | picture on each; record which | part (issue 12) |
| 3.9 | Hot-plug HDMI cable while running | picture returns; ZX81 unaffected | |
| 3.10 | 30-minute soak at a busy screen | no dropped frame bigger than the 13 s repeat, no reset | |

## 4. Memory

| # | Test | Pass | Status |
|---|---|---|---|
| 4.1 ★ | `M` / `CONFIG "M=..."`: 16K (default), 16-32, 16-48 (`M=H`), 8-40 (`M=L`), 8-64, 16-64 | MAPTEST shows the map for each size; `firmware/memtest` over 8000h–BFFFh | part |
| 4.2 | 1K and 2K (`M=16-17`, `M=8-18`, POKE 16,1/2) | The ZXPAND ROM sets RAMTOP to 32768 with no RAM check, so its stack lands in a mirror of the 1K/2K and BASIC may crash: expected. With the base ROM (POKE 16,0, then NEW) RAMTOP should read 17408 or 18432. Going there from 16-48 resets | |
| 4.3 | 8K at 2000h on/off (menu 8, POKE 16,7/8; MAPTEST) | R at 2000h only when on | |
| 4.4 | Bank switching 8–16K (POKE 17,n then POKE 16,140; BANKTEST, blocks 8–31) | each block keeps its own data; 32 ignored; block 1 comes back | |
| 4.5 | Mapping survives reset; survives power only after S | | |
| 4.6 | C000h–FFFFh at 16-40/16-48 (hdmi-19): display echo only (MAPTEST) | `-` there: reads FFh, writes lost; programs at 32K+ run | part (TMS only) |
| 4.7 | M1NOT: menu B "CODE BELOW 48K" / POKE 16,121 with a program running code at 8000h+ | runs (needs a machine with the M1NOT mod) | |
| 4.8 ★ | TS1500 option O: FROM CARD, FROM TS1500, AUTO | AUTO shows (TS1500) / (CARD) correctly; MAPTEST at 16-48K shows R at 8000h either way | done |
| 4.9 | TS1500, FROM TS1500: load a program into 8000h–BFFFh and run it | runs | |
| 4.10 | TS1500 option off at 32K: `memtest` with the card driving all of it | 0 bad bytes | |

## 5. ROMs

| # | Test | Pass | Status |
|---|---|---|---|
| 5.1 ★ | ZX81 ROM | K cursor | done |
| 5.2 | ZX80 ROM | ZX80 K cursor; a ZX80 program loads | |
| 5.3 | Big Bang X2 | boots; its speed-up visible | |
| 5.4 | `CUSTOM.ROM` 8K and 16K in SD root | loads at power-on and hard reset | part (TMS ROM) |
| 5.5 | `CUSTOM.OVL` overlay; `CONFIG "X"` and `LOAD "name;X"` disable it until reset | | |
| 5.6 | CHAR RFSH FROM: chosen ROM vs v649 | characters from the selected source | |
| 5.7 | Compatible vs Extended (menu X, POKE 16,250/251; LEDTEST) | interface id 3 and 15; GET TIM works only in Extended | |

## 6. microSD and file commands

Use FAT12, FAT16 and FAT32 cards, and at least one card ≥ 16 GB.

| # | Test | Pass | Status |
|---|---|---|---|
| 6.1 ★ | `LOAD "NAME"`, from a subdirectory, with `;address` (FILETEST), with `:argument` and with STOP (FTARG) | | part (plain LOAD) |
| 6.2 | `SAVE "NAME"`, `SAVE "NAME;start,len"`, `SAVE "+NAME"` (.BAK), `SAVE ">NAME"` (FILETEST), and `CONFIG "O=1/2"` | file on a PC matches; error 8 where documented | |
| 6.3 | `CAT`, `CAT "DIR"`, `CAT ">DIR"`, `CAT "+NEW"`, wildcards `*` `?` (FILETEST), `CONFIG "D=..."` | | |
| 6.4 | `ZXPAND` file verbs: DEL, REN (FILETEST), OPE/GET FIL, OPE/GET CAT, `*nnnnn` buffer addresses | | |
| 6.5 | Errors: no card (3), missing file (4), bad path (5), bad name (6), locked card (7), exists (8), no MENU.P with auto-boot (9), unformatted (D) | each code shown inverse | |
| 6.6 | Auto-boot MENU.P with config byte bit 7 set (SHIFT at power-up boots it) and clear (boots unless SHIFT); bit 6 break behaviour. `CONFIG "C=hh"`, then S | | part (TS1000: bit 7 set and clear; bit 6 not tried) |
| 6.7 | Card swap then RESET 1.5 s or POKE 16,150 (remount) | new card's CAT | |
| 6.8 | Tape: `LOAD ""` from a cassette/WAV; SAVE to tape with the overlay disabled | loads / saves | |
| 6.9 | Large file: a 16K+ program, save and reload, compare | identical | |
| 6.10 | `CONFIG` verbs: `V`, `R=nnnnn`, `M`, `C`, `J`, `O`, `D` | | |

## 7. Graphics modes

| # | Test | Pass | Status |
|---|---|---|---|
| 7.1 ★ | WRX hi-res (menu G / POKE 16,100), a known WRX program | correct on HDMI and TV | done (Dungeon of Ymir, TS1500) |
| 7.2 | CHR$64 and CHR$128 (menu G, POKE 16,101, I register bit 0; CHRTEST) | text mirrored in CHR$64; inverse text upside down in CHR$128 | |
| 7.3 | CHR$/WRX split (POKE 16,102, 8K enabled; CHRTEST for the CHR$ part) | both parts correct | |
| 7.4 | A hi-res program that doesn't interrupt every line | no half-character shifts | |

## 8. Sound (over HDMI)

| # | Test | Pass | Status |
|---|---|---|---|
| 8.1 ★ | `firmware/sndtest`, dual AY | each chip its own note | done (TS1500) |
| 8.2 | Dual YM (A / POKE 16,111): SNDTEST 1–3, and 7 for the envelope | as 8.1; a 453 Hz buzz from the envelope in both AY and YM modes | |
| 8.3 | Single AY + Lambda beeper (POKE 16,112) and single YM + beeper (113): SNDTEST 4 | beeper heard, mixed with AY | |
| 8.4 | Beeper silent in dual mode (SNDTEST 4) | | |
| 8.5 | Stereo position POKE 16,50–55 with POKE 17 0/127/254 (SNDTEST 5) | left, centre, right on a stereo TV | |
| 8.6 | Samples written to AY register 15 (SNDTEST 6) | not heard: upstream sends them to the LEDs only (see 11.2) | |
| 8.7 | A ZON X-81 game for 5 minutes | no dropouts, no drift | done (TS1000, Zoust) |
| 8.8 | Sound while LOADing from the microSD | sound continues; load succeeds | |
| 8.9 | DVI-only monitor | picture, no sound, no loss of sync | |

## 9. Joystick (DE-9)

| # | Test | Pass | Status |
|---|---|---|---|
| 9.1 ★ | Each preset in menu J (cursor + 0, etc.), with JOYTEST and a game | directions and fire act as keys | |
| 9.2 | `CONFIG "J=udlrf"` and POKE 16,130–134 custom keys, incl. `:` `;` `?` (JOYTEST shows INKEY$) | | |
| 9.3 | `USR 8190` returns bits 7–3 for up/down/left/right/fire (JOYTEST reads the same byte) | | |
| 9.4 | JP1/JP2 open (default) and closed: 5 V on pins 5/7 for a powered pad | | |
| 9.5 | Red LED (expander GP2) changes don't show in joystick reads (JOYTEST) | | |

## 10. Clock, EEPROM, I2C, settings

| # | Test | Pass | Status |
|---|---|---|---|
| 10.1 ★ | `ZXPAND "GET TIM"`, `"GET DAT"` (Extended; CLKTEST) | correct time and date; CLKTEST reads a sane temperature, so it's a DS3231 | |
| 10.2 | Set the clock (menu T and D); leave the card unpowered 24 h on the CR2032 | time kept within a second or two; CLKTEST shows no OSF | |
| 10.3 | Drift over a week | within ±5 ppm (≈3 s) | |
| 10.4 | EEPROM `PUT I2C` 512–4095, read back; 0–511 left alone (CLKTEST, at 4000) | | |
| 10.5 | Settings: change every option, S, power off, on | all restored; Chroma byte outside checksum doesn't spoil older saves | |
| 10.6 | Blank EEPROM (new card) | defaults; O on AUTO | done |

**DS3231 caution.** Upstream documents 56 bytes of RAM in the DS1307 at 0x68 (registers
08h–3Fh). The DS3231 has no such RAM: 07h–12h are its alarms, control, status and aging
registers. Before 10.1–10.2, check that nothing (programs, upstream's own code) writes
there, and treat "RTC RAM" as not available on the card. A write to 0Eh/10h could stop
the oscillator or change its trim.

## 11. LEDs

| # | Test | Pass | Status |
|---|---|---|---|
| 11.1 | Green in normal running, red in config, both during soft reset; each on and off by command (LEDTEST) | | part |
| 11.2 | LED modes: blinky (160), linear audio (161), A-law (162); SNDTEST 6 | green breathes once a second in 161 and 162, not in 160; red can't | |
| 11.3 | LED power low/medium/high (menu P, 170–172; LEDTEST) | green changes; red can't (on/off) | |

## 12. Config menu

| # | Test | Pass | Status |
|---|---|---|---|
| 12.1 ★ | CONFIG button from BASIC, from a running program, from FAST mode | menu on HDMI, takes keys | done (hdmi-10+) |
| 12.2 | Each key toggles its line; S saves; Q leaves and restarts | | |
| 12.3 | 20 entries in a row | menu every time (upstream says it sometimes fails) | |

The menu's keys (upstream's `config_impl.h`, plus the card's O, 9 and K): 8 the 8K at
2000h, M RAM size, B code below 32K or 48K (M1NOT), A audio mode, G graphics mode, V video
and border, J joystick, R ROM, C character refresh, P LED power, L LED mode, X extended or
compatible, O 32-48K RAM (TS1500), 9 TMS9918A, K Chroma 81, D and T set the clock's date
and time, S save, Q quit and reset.

## 13. Compatibility

Run a short list of known software end to end on the TS1000, the TS1500 and an American
ZX81: a SLOW-mode BASIC game, a FAST-mode machine-code game, a WRX title, a ZON X-81
title, a CHR$128 title, a ZXpand-aware program (file I/O from BASIC), and MENU.P. Record
which pass on which machine.

## Not on this card

These upstream features need hardware the card doesn't have. Check that they fail
cleanly (an error code, not a hang or watchdog reset), and nothing more:

- **Serial port**: `ZXPAND "OPE SER"`, `PUT/GET SER` (SERTEST), ports E3h/EBh,
  `LOAD "$"`. UART1 has no pins; the `$` server is off.
- **MIDI** (`ZXPAND "OPE MID"`): rides on the serial port.
- **I2S DAC and J4 PWM audio**: sound goes to HDMI instead. Upstream's register-15
  samples went only to J4 and the LEDs; on the card they reach the green LED alone.
- **J5 I2C header and the Bluetooth satellite (0x42)**: no I2C header.
- **USB diagnostics**: the DVI build has no USB stack.
- **SPI header J6**: upstream has no software for it. Check it's not driven (meter).

## Order

1. Sections 2, 3 and 12 on the TS1000 (they gate everything else).
2. 6 and 10 (filesystem and settings), then 4 and 5.
3. 7, 8, 9, 11.
4. Starred tests on the TS1500, then an American ZX81.
5. Section 13 and the soak tests (2.11, 3.10, 8.7) last.
