# Card v0.2 feature test results

Results of [TEST-PLAN.md](TEST-PLAN.md), newest last. Machine: TS1000 unless
stated. Build: hdmi-19. HDMI was checked on a monitor and, through a USB capture
box, on a Mac; the ZX81's own video on a TV.

## 2026-12-14

| # | Result | Notes |
|---|---|---|
| 2.3 | pass | off a minute on USB, K cursor on both |
| 2.5 | pass | green out at ~1.5 s, CAT shows the new microSD |
| 2.6 | pass | red out at ~5 s, defaults back, O on AUTO |
| 2.7 | pass | |
| 2.8 | pass | microSD pulled during a 16K+ LOAD: error or reset, no lock-up |
| 2.10 | pass | boot drive appears |
| 3.1 | pass | centred: 32 columns at x 190–1727 of 1920, top border 108 of 1080 |
| 3.2 | pass | TV matched all four video modes |
| 3.3 | pass | VIDTEST's block smooth on the monitor |
| 3.4 | pass | black during FAST, picture back intact. One later dropout on the capture box only, probably the box re-locking; check in the 3.10 soak |
| 3.6 | pass | POKE 16,90–93 all right on HDMI and TV |
| 3.7 | not run | no pseudo hi-res program to hand |
| 3.8 | part | monitor fine. The capture box freezes on the last frame when the config menu opens, until its HDMI is re-plugged |
| 3.9 | pass | HDMI out for ~3.5 s: picture back, a BASIC counter kept counting |
| 12.1 | pass | from BASIC, a running program and FAST |
| 12.2 | pass | every key changes its line; S keeps them through Q and a power-cycle |
| 12.3 | pass | 20 of 20 |

## 2026-12-15

| # | Result | Notes |
|---|---|---|
| 6.1–6.4 | pass | FILETEST: ALL STEPS DONE (SAVE, ;addr,len, +, >, folders, REN, CAT, DEL) |
| 6.1 `:argument` | **fail** | `LOAD "FTARG:HELLO"` loads and runs, but `ZXPAND "GET PAR"` prints nothing |
| 6.1 STOP | **fail** | `LOAD "FTARG"` + STOP gives 4/0 |
| 10.1 | **fail** | CLKTEST: GET TIM and GET DAT print nothing; GET I2C reads all 0 (control, status, temperature). The menu shows the clock set and ticking |
| 10.4 | **fail** | CLKTEST: EEPROM 8 of 8 wrong. Bytes 4000–4007 may now be 0 (unused) |
| 4.1 | pass | MAPTEST maps right at 16K, 16-40K, 16-48K, 16-64K. MEMTEST 8000h–BFFFh: 28 passes, 0 bad |
| 4.1 16K→24K | **fail** | MAPTEST at 24 straight after a MAPTEST at 16 restarts the ZX81, 3 of 3 (the card keeps its map). POKE 16,16 then 24 by hand, in SLOW or FAST, does not; 48→24 does not |
| 4.2 | **fail** | POKE 16,1 from 16-48K: black until reset (the manual warns of this). Menu M at 1K then Q: RAMTOP 32768, not 17408. Menu 2K then Q: black or wrong |
| 4.3 | **fail** | POKE 16,7 and 16,8 have no effect: with menu 8 off, `POKE 16,8: POKE 8192,123` then PEEK gives the ROM's 211. Upstream bug: `rom_ram_set()` ignores its `lowWanted`; only the saved setting (`overlay_rom_set()`) counts. Menu 8 on: 2000h holds 123 and 45. (MAPTEST did show R after 8 and O after 7: not yet explained) |
| 4.4 | pass | BANKTEST PASS with menu 8 on. (Its first run failed only because its POKE 16,8 did nothing: see 4.3) |
| 4.5 | pass | POKE 16 map kept through RESET, lost on power-off without S |
| 4.6 | pass | C000h–FFFFh `-` at 16-40K and 16-48K |
| 5.2 | **fail** | ZX80 ROM: black on HDMI and TV |
| 5.3 | pass | Big Bang X2 boots, BASIC faster |
| 5.4, 5.5 | not run | no CUSTOM.ROM / CUSTOM.OVL to hand |
| 5.7 | pass | LEDTEST: id 15, 3 after POKE 16,250, 15 after 251 |
| 11.1 | pass | LEDTEST: each LED on and off by command |
| 11.3 | pass | LEDTEST: green brighter at 170, 171, 172 |
| 7.2 | **fail** | CHRTEST with menu 8 on: the Z80 reads its tables at 2000h back right (RAMOK 0), but the HDMI picture in CHR$64 is garbage, not mirrored text. Upstream points refresh reads at 2000h at the same RAM, so the card's HDMI character fetch is suspect. No TV to compare |
| 7.3 | not run | CHR$128 and the split use the same path as 7.2 |
| 8.1 | pass | SNDTEST 1–3: each chip its own note |
| 8.2 | pass | dual YM 1–3; envelope (SNDTEST 7) buzz in AY and YM after fixing SNDTEST (emu2149 mutes a channel with tone period near 0 and noise off) |
| 8.3 | part | beeper (SNDTEST 4) works with menu A on AY+Lambda; POKE 16,112 did not switch it, though upstream's code switches at once |
| 8.4 | pass | SNDTEST 4 silent in dual AY |
| 8.5 | not judged | monitor speakers not stereo enough |
| 8.6, 11.2 | pass | SNDTEST 6 silent; green LED breathes in 8-BIT AUDIO, not in BLINKY |
| 9.1 | pass | JOYTEST: each direction and fire shown |
| 9.2 | pass | cursor + 0: INKEY$ 5 6 7 8 and 0 |
| 9.5 | pass | RAW steady while the red LED blinks |

## Stage five: starred tests on the TS1500 (2026-12-15, hdmi-21)

| Test | Result | Notes |
|---|---|---|
| 2.1 | pass | cold start from the TS1500's power only: K cursor on HDMI |
| 3.1 | pass | VIDTEST card centred as on the TS1000 (columns 190–1727, top 108 on the capture), white, no sparkles |
| 5.1 | pass | ZX81 ROM, boots to K |
| 12.1 | pass | menu at the K cursor, in a running program and after FAST; takes keys |
| 4.8 | pass | option O shows AUTO (TS1500) |
| 4.1 | pass | MAPTEST, 8K off: 16K 8000h R (the TS1500's RAM), C000h M; 24 and 32 C000h `-`; 48 C000h R; RAMTOP 32768. 16 then 24 did not restart it (it did on the TS1000) |
| 4.1 | **one-off** | once in about six MAPTEST runs the header read `POKE 16,16.125` after typing 16: one bit (bit 0 of the first mantissa byte) set. Not seen again in five more runs or in 200 `VAL "16"`. Watch for it in the soaks |
| 6.1 | pass | FILETEST ALL STEPS DONE; FTARG `:HELLO` and STOP |
| 7.1, 8.1 | pass | done on the TS1500 before (Dungeon of Ymir; SNDTEST dual AY) |
| 9.1 | pass | JOYTEST: directions, fire, cursor + 0 keys |
| 10.1 | pass | CLKTEST: time, date, temperature, EEPROM, PASS |

## Retests on hdmi-21 (2026-12-15, TS1000)

| Test | Result | Notes |
|---|---|---|
| 6.1 `:argument` | pass | `LOAD "FTARG:HELLO"` prints HELLO |
| 6.1 STOP | pass | `LOAD "FTARG<STOP>"` loads and does not run |
| 10.1, 10.4 | pass | CLKTEST: time and date, temperature, EEPROM 0 of 8 wrong, PASS |
| 4.3 | pass | menu 8 off: MAPTEST shows R at 2000h after POKE 16,8, O after 7 |
| 4.4 | pass | BANKTEST PASS with menu 8 off (its own POKE 16,8) |
| 8.3 | part | POKE 16,112: the menu's A line shows Lambda |
| 7.2 | pass | CHRTEST (fixed): CHR$64 all text mirrored; CHR$128 normal mirrored, inverse upside down; tables right |
| 7.3 | pass | split mode (POKE 16,102): CHR$64 mirrored, tables right |

## Findings (2026-12-15, from upstream 0.51.4 plus card-pins.patch)

| Fault | Cause | Fix |
|---|---|---|
| GET PAR, TIM, DAT "print nothing" (6.1, 10.1) | Test programs. The verb commands answer with a reply header and leave the text in the I/O buffer at 16449 (length at 16446), which the ROM does not print (manual: "Get and print the time" PEEKs it). The ZXPAND ROM prints only single-letter command replies (type 1, from 403Dh up to FFh) | Fixed: FTARG and CLKTEST print the buffer |
| GET I2C reads all 0; EEPROM 8 of 8 wrong (10.1, 10.4) | Upstream bug: `zx81MemWrite(i2cAddr + 3 + i2cSendLen + i, ...)` uses the device address (68h, 50h) where the buffer address `addr` belongs, so the reply lands in ROM space | Fixed in hdmi-21 |
| `LOAD "FTARG<STOP>"` gives 4/0 (6.1) | Upstream: the ROM sends `F T A R G STOP 00`; `file_open_read()` finds STOP at index-2 but zeroes index-3, the G, so it opens FTAR. The manual's `"MAZOGS STOP "` works only with a space typed before STOP | Fixed in hdmi-21 (zero index-2) |
| POKE 16,7 and 16,8 do nothing (4.3) | Upstream: `rom_ram_set()` never uses `lowWanted`; `overlay_rom_set()` follows the saved `ramLowSize` | Fixed in hdmi-21; also fixes `CONFIG "M=L"`, `"M=H"`, `"M=8-40"` |
| BANKTEST and CHRTEST first runs (4.4, 7.2) | Their POKE 16,8 did nothing (above); POKE 16,140 also needs `ramLowSize == 8` | Above; meanwhile menu 8 on |
| 1K: RAMTOP 32768; 2K black (4.2) | Expected with the ZXPAND ROM: its start-up sets RAMTOP to 8000h with no RAM check, so the stack sits in a mirror of the 1K or 2K. On a ZXpand RAM is always 32K | Plan 4.2 corrected |
| CHR$64 garbage on HDMI with tables right (7.2) | CHRTEST. With the ZXPAND overlay in, a Z80 read of 1E00h gets overlay code, while the picture uses the base ROM's characters. A space on HDMI was the overlay's bytes at 1E00h, mirrored: the card drew the table exactly | Fixed: CHRTEST copies with the base ROM in (POKE 16,0, then 255) |
| POKE 16,112 no beeper (8.3) | Not reproduced on hdmi-21: after POKE 16,112 the menu's A line shows Lambda | Recheck the beep itself later |
| MAPTEST R at 2000h after POKE 16,8 | Not explained for hdmi-19; moot from hdmi-21, where the POKE works | None |
| MAPTEST 16K then 24K restarts | Not found | Listening card |
| ZX80 ROM black on HDMI and TV (5.2) | Not found; the TV too, so the Z80 is not running | Listening card |
| HDMI black after LOADing a 1K program, until a key (13) | Port: a frame under 256 pixel bytes was taken for FAST mode. LOAD restores a 1K machine's collapsed display file, so "0/0" alone sends 24 bytes. Not MARGIN (55 in the file; setting 31 changed nothing) nor the missing auto-run (FTNOAUTO fine) | Fixed in hdmi-22: core 1 marks the HALT ending each display line, and a frame with 96+ line ends is a picture; sparse frames don't move the picture |

hdmi-21 (`card/firmware/bringup/build/port/hdmi-21.uf2`, not committed) is hdmi-20 plus
the three fixes above. VIDTEST's FAST time, MAPTEST's column labels and the README's
note on POKE 16 and RESET are fixed too.

## Stage six: section 13 (2026-12-15)

| Title | Kind | TS1000 | TS1500 | Notes |
|---|---|---|---|---|
| Asteroids (SYNTAX, March 1984) | SLOW-mode BASIC with machine code, 1K | pass on hdmi-22 | | hdmi-21: HDMI black after LOAD until a key (see Findings). hdmi-22: 0/0 shown by itself, plays correctly |
| Zoust | ZON X-81 game | pass on hdmi-22 | | graphics and sound right; five minutes with no dropouts or drift, so 8.7 passes (TS1000) |
| JB-DEMO | WRX hi-res demo | pass on hdmi-22 | | |
| MENU.P | auto-boot | pass on hdmi-22 | | config byte FF (default, bit 7 set): SHIFT held at power-up loads and runs MENU.P. 7F (bit 7 clear): boots MENU.P without SHIFT |

hdmi-22 (`card/firmware/bringup/build/port/hdmi-22.uf2`, not committed) is hdmi-21 plus
the collapsed display file fix. VIDTEST on hdmi-22: centred, black in FAST, returns.
Auto-boot, from the ZXPAND ROM at 02F6h: MENU.P loads when (SHIFT up) XOR (config bit 7)
is 1. So bit 7 set (the default FF) means SHIFT at power-up boots MENU.P; bit 7 clear
boots it unless SHIFT is held. Set with `CONFIG "C=hh"` (CONFIG, not ZXPAND: ZXPAND goes
to the verb parser and gives report A), then save with the menu's S. MENU.P must be saved
from a program line (`9998 SAVE "+MENU"`, `9999 RUN`) to run after loading.
Diagnostic files in `card/firmware/featuretests/diag/`: ASTNTSC.P (Asteroids, MARGIN 31)
and FTNOAUTO.P (FTARG without auto-run).
