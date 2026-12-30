# OpenSpand Card

The circuit of the retired [SMD2](https://github.com/timex-sinclair-projects/openspand-smd/tree/46fc425/smd2) board on a card that stands upright in an edge socket on a
ZX81 expansion bus. The card is 155 mm wide, close to the ZX81's 167 mm, so it can go in a
3D-printed case. It is 57 mm tall: a 49 mm body, plus the fingers.

**Status: working prototype (rev 0.2).** Rev 0.2 cards have been built and tested in
TS1000s and a TS1500. The bring-up tests pass, and the OpenSpand port (the firmware
patch, for v0.2 only) boots both machines and loads from the microSD. Rev 0.2 swaps
rev 0.1's VGA socket for DVI on an HDMI socket
([issue 7](https://github.com/timex-sinclair-projects/openspand-smd/issues/7)), and the
port sends the ZX81 picture and HDMI sound out of it. Not yet tried: an American ZX81,
the Lambda beeper, sound while loading from the microSD, and a DVI-only monitor
([issue 12](https://github.com/timex-sinclair-projects/openspand-smd/issues/12)). See
[Firmware](#firmware) for what each part does and [Result](#result) for the routing and
check state.

![The card, component side](docs/card-top.png)

## Form factor

```
 ┌──────────────────────────────────────────────────────────────────────┐
 │ SPI        ▲R   ▲G     ▲RESET ▲CONFIG ▲BOOT ▲RUN  ▲SD         ┌──────┤
 ├─────┐ U4                                                      │USB-C►│
 │◄DE-9│                                                         ├──────┤
 ├─────┘                                         RP2350B         │HDMI ►│
 │                                                               └──────┤
 └──────────────────────────────┐▌▌ ▌▌▌▌▌▌▌▌▌▌▌▌▌▌▌▌▌▌▌▌┌─────┘
                                └─────────────────────────┘
   seen from the front (the component side, which faces the ZX81)
```

- **Fingers**: the ZX81's own edge, 23 positions at 0.1 in, key slot at position 3
  (2 fingers left of the slot, 20 right of it). Fingers are 1.65 x 7 mm on an 8 mm tongue.
- **Which side is which**: the components face the ZX81. Seen from that side the card
  matches the ZX81's edge seen from above: the front fingers carry the ZX81's top-side
  signals (D7, ~RAMCS, key, D0 ... ~RFSH), and the back fingers carry its underside
  signals (+5V, +9V, key, 0V ... ~ROMCS). Position 1 is on the left. A backplane that
  wires each socket straight through to the ZX81 connector, ZX81 top row to the socket's
  front row, works as-is.
- **Alignment**: the fingers sit 6.38 mm in from the card's right edge. That figure
  assumes the ZX81 board sits centred in its 167 mm case: the board is 142.24 mm wide
  (from the [ZX81+38](https://github.com/mahjongg2/ZX81plus38) drop-in replacement), and
  its edge connector runs to the board's right end. **Measure a real ZX81 before ordering**:
  take the distance from the case's right side (seen from the front) to the end of the
  edge connector, and subtract 6 mm. Set `RIGHT_OVERHANG` in `tools/gen_pcb.py` to the
  result and rerun the pipeline.
- **Connectors**: on the left edge, the SPI header (J6) at the top and the DE-9 joystick port
  below it, with the joystick's I/O expander (U4) just inboard. On the right edge, USB-C above
  the HDMI socket. Along the top edge: the two status LEDs, four buttons and the microSD (the
  card goes in from the top). There's no SWD header; flash over USB with BOOTSEL.
  The buttons are named on the silkscreen: RESET and CONFIG, as on OpenSpand, plus BOOTSEL
  and RUN for the RP2350B (upstream has BOOTSEL on its Pico module and RUN only as a pin).
  The DE-9 stands about 12.5 mm off the board (the HDMI socket about 6.5 mm), so sockets on
  the backplane need roughly 15 mm or more between them.
- **Buttons through the top of the case**: SW1–SW4 are C&K PTS645VL83-2 LFS right-angle
  through-hole tactile switches, hand-fitted (DNP for JLC). Each has a 3.5 mm plunger pointing
  up out of the top edge. For the case: the body's front is flush with the board edge, the
  plunger tip is about 5.8 mm past it, and the plunger's axis is 3.5 mm above the component
  side. The four sit at 49.5, 62.7, 75.9 and 89.1 mm from the card's left edge (RESET, CONFIG,
  BOOTSEL, RUN). The body is 7.5 mm wide.
- **Status LEDs through the top of the case**: D3 (red) and D4 (green) are Lite-On
  LTST-S270KRKT and LTST-S270KGKT side-looking SMD LEDs, fitted by JLC. Their lenses sit
  0.2 mm inside the top edge and look out through it, 26 and 36 mm from the card's left
  edge, 10 mm apart. Each runs from 3.3 V through 2.2 kΩ (R22, R23), about 0.6 mA red and
  0.5 mA green, so they glow rather than glare. For brighter, drop the resistors (not below
  330 Ω); for dimmer, raise them.
- **1.2 V core LDO instead of the RP2350's switcher**: an ME6211C12 (U9) feeds DVDD, so there's
  no inductor and none of the switcher's layout rules. The RP2350 datasheet allows this
  (section 6.3.7): VREG_LX is left open, VREG_FB is grounded, and VREG_VIN and VREG_AVDD stay
  powered for the reset and brownout circuits. It's 1.2 V rather than 1.1 V because the
  firmware runs the core at 1.20 V for its 208 MHz overclock. The on-chip regulator still
  starts at power-up but can't drive anything without its inductor; firmware can turn it off
  (VREG.HIZ) to save about 400 µA. The LDO wastes about 0.1 W.
- **DVI on an HDMI socket instead of composite video**: the RP2350's HSTX block, which can
  only drive GPIO12..19, sends DVI (TMDS) to an HDMI type A socket (J8, Molex 208658-1001) on
  the right edge. Each of the eight lines goes through 220 Ω (R24–R31), as on Adafruit's DVI
  Sock and HSTX adapter, and then through a flow-through ESD array (U10, U11, TPD4E05U06) at
  the socket. Pin 18 gets +5V through a Schottky (D5), which some displays need before they'll
  take a picture. DDC, CEC and hot-plug detect are left open: DDC pulls up to 5 V and the free
  GPIOs aren't 5 V tolerant. HSTX can put any lane or the clock, of either polarity, on any of
  its pins, so the pairs are wired in the order the socket's pins come.
- **Sound over HDMI, no line-out or serial port**: HSTX needs eight GPIOs, and the Z80 bus
  needs every other 5 V-tolerant one, so the I2S DAC (and its line-out jack) and the UART
  header are gone; the firmware is to send sound as HDMI audio. The DE-9's I/O expander,
  the real-time clock and the settings EEPROM stay on I2C exactly as in rev 0.1.
- **Bus pins round HSTX**: only GPIO0..39 are 5 V tolerant, and with HSTX on GPIO12..19 the 32
  bus lines take every one of the rest. D0..D7 stay on GPIO0..7 and A0..A3 on GPIO8..11.
  A15..A4 are on GPIO20..31, in reverse, so their tracks fan out to the fingers without
  crossing, and the control lines are on GPIO32..39. Z80_CLK goes to GPIO40 (an ADC pin)
  through one gate of a 74LVC3G34 (U8), whose inputs take 5 V. The red LED (D3) is on the
  I/O expander's GP2 as in rev 0.1, and the green LED (D4) is on GPIO41.
- **Real-time clock**: a DS3231MZ (U5) at 0x68 in place of SMD2's DS1307. It has a
  built-in MEMS resonator, so there's no 32.768 kHz crystal, and it keeps time to about
  ±5 ppm (a few minutes a year). It uses the DS1307's address and time registers, so the
  firmware's `GET TIM` / `GET DAT` and time and date screens work unchanged. Backup is a
  plain CR2032 (BT1) that slides in from the bottom edge; there's no charger.
- **Five M3 holes** (3.2 mm, unplated) for screw posts in a case: top left, between the SPI
  header and the LEDs (H1); lower left corner (H3); top right corner, above the USB-C socket (H4); bottom right, in
  the corner below the HDMI socket (H5); and one near the bottom middle (H2).

## What changed from SMD2

| | SMD2 | Card |
| --- | --- | --- |
| Board | 100 x 70 mm, socket on the bottom edge | 155 x 57 mm card with gold fingers |
| ZX81 connection | edge socket (plugs onto the ZX81) | fingers (stand in a socket on a bus) |
| Video | composite, 2-pin header J8 | DVI on an HDMI socket J8 (HSTX) |
| Audio | I2S DAC, line-out jack | over HDMI (firmware); no DAC or jack |
| DE-9 | bottom side | top side, left edge |
| Serial port (UART) | GPIO40-41, header J10 | none |
| Red LED | GPIO38 (PWM, also sampled audio) | I/O expander GP2 (on/off only) |
| Green LED | GPIO39 | GPIO41 |
| Headers | SWD, UART, SPI, digitized audio | SPI only |
| Real-time clock | DS1307 + 32.768 kHz crystal + CR2032 | DS3231MZ (no crystal) + CR2032 |
| RP2350 core supply | on-chip switcher + 3.3 µH inductor | ME6211C12 LDO at 1.2 V |
| Buttons | top-push SMD, inboard | right-angle THT on the top edge, hand-fitted |
| GPIO0..7 | control lines | D0..D7 |
| GPIO8..11 | A0..A3 | same |
| GPIO12..19 | A4..A11 | HSTX (DVI) |
| GPIO20..31 | A12..A15, D0..D7 | A15..A4 |
| GPIO32..39 | Z80 clock, I2S, video, LEDs | control lines |
| GPIO40..47 | UART, I2C, microSD | Z80 clock (buffered), green LED, I2C, microSD |

**Why the bus moves.** On SMD2 the edge socket is on the bottom of the board. Here the
fingers are on the same side as the RP2350B, which mirrors the left-to-right order. With
U2 turned 90° its GPIO0..31 sweep round its lower-left corner, along its bottom edge toward
the fingers and up its right side. HSTX sits in the middle of that bottom edge (GPIO12..19),
so the bus goes round it: data and A0..A3 to its left, the rest of the address bus up U2's
right side, and the control lines along its top edge. The DVI pairs leave U2's bottom edge
and run right to the HDMI socket, under the address lines, which reach the fingers on
B.Cu.

## Result

Fully routed on four layers (signal, GND, power, signal). DRC with schematic parity and a
zone refill reports no copper, clearance, edge or unconnected errors; what remains is
a few silkscreen warnings (text near the edge or over copper), which the fab clips. ERC is
clean.

| | Card rev 0.2 | Card rev 0.1 | SMD2 |
| --- | --- | --- | --- |
| Vias | 251 | 301 | 268 |
| Signal vias | 118 | 150 | 126 |
| Track length | 3393 mm | 3545 mm | 3520 mm |
| Z80 bus track | 1152 mm | 1095 mm | 1319 mm |

The Z80 bus is shorter than on SMD2 because the fingers run right under U2. Rev 0.2 has less
track and fewer vias than rev 0.1 because the audio DAC, line out and UART header at the
left end are gone. The eight TMDS lines are 23 to 26 mm long with no vias; the two halves of
each pair are within 0.5 mm of each other. Freerouting closed every connection with 200
passes, and no signal runs on the inner planes. The only inner-layer copper is the +1V2
core rail, a short spur on In2 as on SMD2. Only the connectors (J) and solder jumpers (JP) keep their references on the
silkscreen, with the button names and the text on the back; the other references are on
F.Fab, where the assembly drawing shows them. The fab clips silkscreen off exposed copper.

![Copper layers](docs/copper-card.png)

## Firmware

To install it, use the
[firmware page](https://timex-sinclair-projects.github.io/openspand-smd/). To build it, run
`firmware/build-release.sh`, which does the steps below.

`firmware/card-pins.patch` applies to upstream OpenSpand_SW 0.51.4 (commit c50be4b):

```bash
cd OpenSpand/OpenSpand_SW
patch -p1 < /path/to/card/firmware/card-pins.patch
```

It puts OpenSpand on the card's pins and sends the ZX81's picture out of the HDMI socket
as 640 x 480 DVI at 60 Hz. The ZX81's own video output should still work too, as the ULA
makes that picture from the bytes the card puts on the bus. It builds with arduino-pico.
On a TS1000 it boots to the K cursor: from a cold start, after the TS1000 is power-cycled
with USB connected, and from the reset button (2026-11-23). The DVI picture shows the
boot screen centred, in full white (2026-11-23). On a TS1500 and a second card
(2026-12-10) it loads from the microSD, plays a ZON X-81 program's sound over HDMI, and
shows WRX hi-res (Dungeon of Ymir, once OpenSpand's own settings are right for it).

- **Bus**: pins as in `firmware/pins.h`. Data is still the low byte of the GPIO registers.
  The control lines, on GPIO32..39, are read from the high input register. The address is
  `((lo >> 8) & 0x000F) | ((rbit(lo) << 4) & 0xFFF0)` on one read of the low register:
  A0..A3 sit on GPIO8..11 and A4..A15 on GPIO31..20, reversed.
- **Bus timing**: core 1 starts an op-code fetch when M1 falls, not when MREQ does. On a
  TS1500 M1 falls about 155 ns before MREQ, and the ULA needs bit 6 of a display byte
  about 275 ns after RD falls; a late byte makes the Z80 run a character as an op-code.
  `m1_cycle()` looks the byte up early and only turns the data pins round when MREQ
  falls. Core 1 has bus priority over the HDMI DMA and core 0. The timing was measured
  with `firmware/bustest` (see `firmware/CONFIG-DEBUG-NOTES.md`). On a card in a TS1500
  (2026-12-11) this did not cure config mode: that fault was not timing.
- **Config ROM**: upstream's config ROM calls `DISPLAY_1` from its main loop in SLOW
  mode, which pops four registers nobody pushed and returns into whatever lies above the
  stack. Whether the menu appeared depended on what memory held; on a TS1500, whose own
  RAM answers at 8000h, it restarted once a frame with a black screen. The patch makes
  the main loop wait while SLOW mode runs (seven bytes). Found with a second card
  listening on the bus. With the fix (2026-12-11) the same listener shows the config
  screen running with the K screen's counts and a level stack, and the menu shows on HDMI
  and takes keys. See
  `firmware/CONFIG-DEBUG-NOTES.md`.
- **TS1500 RAM**: a TS1500 moves its own 16K of RAM up to 8000h..BFFFh when RAMCS is
  held high, and the card holds it high. Both then drive the bus on reads there. Where
  they differ the TS1500's RAM wins, but late: D6 is still wrong 395 ns into the read
  on a listening card. So for a TS1500 the card leaves reads of 8000h..BFFFh alone,
  whatever RAM size is set, and only copies writes there for its own picture. The
  config menu line `O: 32-48K RAM` chooses: `FROM CARD` (as upstream, for a ZX81 or
  TS1000), `FROM TS1500`, or `AUTO`, which shows what it found. For AUTO the card runs
  a short probe on the Z80 at power-on, in place of the ROM, that writes and reads
  back a byte in each 8K half while the card keeps off the bus (`firmware/ts1500probe`).
  A card never set up starts on AUTO. A ZX81 ROM only finds the first 16K by itself
  (RAMTOP has to be POKEd for more). On a TS1500 (2026-12-11) with `FROM TS1500`,
  `firmware/memtest` finds no bad byte in that RAM, the machine runs with its stack
  there, and a listening card shows the card off the bus. With hdmi-13 the same
  TS1500 shows `AUTO (TS1500)`, and on AUTO the card is off the bus in both halves.
  Moved to a TS1000, the same card shows `AUTO (CARD)`. Not yet done: a program
  loaded into that RAM.
- **Chroma 81 colour** (hdmi-20): the card can colour its HDMI picture the way
  Paul Farrow's [Chroma 81](http://www.fruitcake.plus.com/Sinclair/ZX81/Chroma/ChromaInterface.htm)
  interface does, so programs written for it, and existing games given its colour
  tables, show in colour. The config menu line `K: CHROMA 81 COLOUR` turns it on; it
  starts off. With it on, C000h..FFFFh is 16K of colour RAM, in place of what the RAM
  size puts there: the mirror of 4000h..7FFFh at 16K, nothing at 16-40K and 16-48K
  (from hdmi-19), the top of 48K at 16-64K. Port 7FEFh takes the
  mode and border colour, and reads back with bit 5 low. Character code mode colours
  each pixel row of each character from a table at C000h; attribute file mode colours
  each cell from C000h | D_FILE + n. Core 1 looks up the colours of each display byte
  just after putting it on the bus and stores them in a second ring beside the pixel
  ring; core 0 keeps them in a colour plane beside each frame buffer and the line
  interrupt mixes ink and paper into RGB332 (15 colours, dull at 69%). The ZX81's own
  video output stays black and white. The setting sits after the settings checksum, so
  saved settings from earlier builds still load. The colour arithmetic is in
  `chroma.h`, tested on the host; `firmware/chromatest` has the test and a ZX81 test
  program, which looks right in ZEsarUX and on a TS1000 (hdmi-20, 2026-12-14: both
  screens as described, borders included; the config menu shows K beside 9). Not yet
  tried: WRX hi-res with colour, and colour files for
  existing games loaded from the microSD.
  With the TMS9918A's VRAM and ROM images as well, hdmi-20 leaves about 12K of RAM free
  (hdmi-19 left 45K); nothing in the firmware allocates at run time. On that TS1000
  hdmi-20 also ran JB-DEMO under the TMS ROM at 16-48K, as hdmi-19 did.
- **Video PIO**: GPIO base 16, with `.define Z80_CLK 40`. Pioasm stores that as 8 and
  `pio_add_program()` turns it into index 24 of the window. Don't write 24 in the source:
  the loader would turn it into GPIO24, which is A11. After editing the `.pio` file,
  regenerate the header with pioasm.
- **Raster and line counter** still run, without output pins, because they pick the row of
  each character that goes to the ULA. Pixel output goes to DVI instead (below).
- **Core voltage**: the `vreg_set_voltage()` call is gone, as an LDO supplies 1.2 V.
- **ZX81 power watch**: with USB connected, the card keeps running while the ZX81 is off.
  As upstream does, the firmware drives RESET high after boot, so the ZX81's power-on reset
  can't work when it's switched back on. Resetting just the Z80 isn't enough either: on a
  TS1000 that left a blank or garbled screen. So `loop()` watches the buffered Z80 clock.
  After 20 ms without it, the card holds RESET low, and when the clock returns it restarts
  itself, as the RUN button does. The watch doesn't read RESET, because holding RESET low
  for 1.5 s or 5 s is a button command (remount the SD card, factory reset).
- **Red LED**: bit 2 of the I/O expander, on/off only, updated within about 5 ms. Raw
  joystick reads hide that bit. Sampled audio on the LEDs keeps the right channel only.
- **Serial**: UART1 has no pins, so serial output is discarded and a read can return a
  stray zero byte. The DVI build has no USB either, so `Serial` is a stub that discards
  everything. The `$` serial file server is off, as it would wait until the watchdog
  reset the card.
- **Sound**: goes out as HDMI audio (see Sound, below).
- **TMS9918A** (from hdmi-14): an emulation of John Oliger's TMS9918A video board, with
  the picture over HDMI. See TMS9918A, below.

Upstream's 0.51.4 release was built with arduino-pico 6.3.2 for "Olimex Pico2XL" at -O3.
Unpatched upstream built that way gives a UF2 the same size as the release (410,112
bytes). To build the card's version:

```bash
U=https://github.com/earlephilhower/arduino-pico/releases/download/global/package_rp2040_index.json
arduino-cli core install rp2040:rp2040@6.3.2 --additional-urls $U
arduino-cli compile -b rp2040:rp2040:olimex_pico2xl:opt=Optimize3,usbstack=nousb --output-dir out OpenSpand_SW
```

`usbstack=nousb` is required: DVI takes PLL_USB, so the USB stack must not start. With no
USB, the 1200-baud touch can't reach the boot loader. To reflash, hold BOOTSEL and tap
RUN, or hold CONFIG at power-up, then run `picotool load -v -x out/OpenSpand_SW.ino.uf2`
or copy the UF2 to the drive that appears.

The Olimex board's default pins are no problem here. Its UART, SPI, I2C and LED defaults
land on bus and HSTX lines, but the sketch never uses them:

- I2C goes to Wire1 on GPIO42/43 through `setSDA()` and `setSCL()`.
- The microSD gets SPI1 on GPIO44..47 through `pico_fatfs_set_config()`, which
  `reset_soft()` calls before `reset_hard()` mounts the card.
- UART1 has no pins.
- Nothing uses `LED_BUILTIN`.

The patch stops the build for an RP2350A board or one that defines a PSRAM chip select.

Earlier versions of the patch could not work: the bus loop read the control lines from
the low register, the PIO watched A11 instead of the clock, and `__rbit()` didn't compile.

### DVI

The DVI code is in `dvi_impl.h` ([issue 12](https://github.com/timex-sinclair-projects/openspand-smd/issues/12)).

- **Capture, on core 1.** Upstream hands each ZX81 pixel byte to the video PIO, and the
  time it arrives sets its place on the screen. Here a fourth PIO state machine counts Z80
  clocks since the raster's last restart, and the line counter gives lines since VSYNC
  ended. Wherever the bus loop would have sent a pixel byte, `dvi_capture()` writes the byte,
  its T-state and its line into a 4,096-entry ring. Ending VSYNC adds a frame marker.
- **Frame buffers, on core 0.** Three 320 x 240 1-bit buffers (28,800 bytes) avoid tearing:
  one shown, one ready, one being drawn. The first byte of a line, captured at T-state t,
  is snapped to its 4 T-state character slot, (t + 2) / 4; the rest of the line follows 8
  pixels apart. Where lines start depends on the machine and on the program's display
  routine (with a fixed start, Zoust sat a character left of centre on a TS1500), so each frame counts
  its line starts, and the most common slot is drawn 32 pixels in, which centres a
  32-byte line. Like the vertical position, it only moves once three frames agree. Core 1 reads t a little after the byte goes out, and that delay
  varies by a T-state or two, which once shifted single pixel rows by half a character.
  t counts from the raster's restart at INTACK and wraps every 207 T-states with the
  raster, since hi-res drivers don't take an interrupt on every line. Vertically, a
  frame's first line with pixel bytes goes to row 24, which centres 192 lines: that
  first line comes 56 lines after VSYNC ends on a TS1000 but about 16 sooner on a
  TS1500. It only moves once three frames agree. A frame marker makes the drawn buffer
  ready and clears the next one to the border colour. Chroma 81 adds a colour plane
  beside each buffer (28,800 bytes in all) and a 4,096-byte colour ring; with them the
  build reports about 42 KB of RAM left for local variables, against 76 KB without.
- **Output.** HSTX, fed by DMA with its TMDS encoder on, sends 640 x 480 at 60 Hz. A DMA
  interrupt at the start of every line (DMA_IRQ_1, on core 0, since core 1 is servicing
  the Z80 bus) fills the HDMI packets ahead (see Sound). On picture lines it also renders
  a line two rows ahead from 1 bit to RGB332, doubling each pixel, into one of four line
  buffers. About six lines before the first picture line it swaps to the newest ready
  frame. It then raises a spare IRQ at the lowest priority, which drains up to 64 ring
  entries into the frame being drawn, so that work (and clearing a finished frame) can't
  make the line interrupt late. Nothing on this path may run from flash: a cache miss
  there can stall for microseconds while core 0 runs the PSGs, and a late line interrupt
  loses the picture. So `dvi_impl.h` has its own RAM `memset` and raises the spare IRQ
  with a register write rather than `irq_set_pending`. A frame only
  counts if it held at least 256 pixel bytes: in
  FAST mode the ROM still starts and ends VSYNC for each keyboard scan, and the empty
  frames between would otherwise flash. (A test on frame length failed on a TS1500.)
  Such a frame only clears the buffer if something was drawn in it since its last
  clear. A program that reads the keyboard and OUTs in a tight loop, as sound routines
  do, ends tens of thousands of them a second, and clearing 9,600 bytes for each kept
  core 0 busy until the watchdog reset the card and with it the computer (TS1000,
  2026-12-13; `firmware/vsynctest`). After six output frames (100 ms) with
  no new ZX81 frame, as in FAST mode, the output goes black, as a TV does with no
  picture. Shorter gaps, such as the ROM's pause when a line is entered in SLOW mode,
  hold the last frame. HSTX's own 1-bit mode was tried first in
  [firmware/bringup](firmware/bringup/README.md) and gave grey
  instead of white, since a 1-bit lane only reaches 0x80.
- **Timing.** A frame buffer is needed because the ZX81 doesn't keep DVI's time. An
  American ZX81 or TS1000 runs at about 15.70 kHz and 59.92 Hz (262 lines), so its doubled
  lines come at 31.40 kHz against DVI's 31.50 kHz, and a line buffer would gain about 100
  lines a second. With a frame buffer the output repeats a frame about every 13 seconds
  instead. UK 50 Hz machines are out of scope.
- **Clocks.** HSTX needs 126 MHz (25.2 MHz pixels, ten bits each, two per HSTX clock),
  and the 208 MHz system clock doesn't divide down to that. A 252 MHz system clock won't
  do: the video code needs a whole number of clocks per ZX81 pixel (32 at 208 MHz, 38.77 at
  252 MHz). So `dvi_clocks_init()` retunes PLL_USB to 126 MHz for clk_hstx and moves
  clk_peri to clk_sys, which costs USB while the firmware runs. OpenSpand used USB only
  for diagnostic messages; updates go through the boot ROM's own USB loader.
- **Pins.** HSTX bit n is GPIO12+n; `HSTX_PIN_n` in `pins.h` says which TMDS line each one
  is. The lanes go D0 on bits 3/2, D1 on 5/4, D2 on 7/6 and the clock on 1/0, positive on
  the odd bit.

### Sound

The card has no I2S DAC, so the sound OpenSpand made for it (two emulated AY-3-8910 or
YM2149 chips, as on a ZON X-81, and the Lambda 8300 beeper) goes out as HDMI audio, which
the monitor plays. Strictly the card now sends HDMI rather than DVI. Every HDMI display
takes that; a DVI-only monitor would show the picture and stay silent.

- **Samples.** With no I2S pins defined, `audio_impl.h` runs the PSGs at 48 kHz instead of
  47,794 Hz and a 1 ms timer keeps a 512-sample ring about 4 ms full. The timer interrupt
  sits below the DVI one. A PSG with all three volumes at 0 isn't run at all: at high
  quality, emu2149 steps the chip about four times a sample, a real load on core 0.
- **Packets.** Each line's hsync pulse carries one HDMI data island: the AVI and audio
  InfoFrames once a frame, audio clock regeneration (N 6144, CTS 25200) seven times, and
  otherwise one or two stereo samples, 800 a frame. A line's blanking is a command list in
  one of 15 slots, which the line interrupt fills 7 or 8 lines ahead. The packet code,
  `hdmi_packet.h`, is a copy of the one in [firmware/bringup](firmware/bringup/README.md),
  whose `hdmi` test and host test check it. The line interrupt uses its table-driven ECC and
  byte-wise encoder.
- **No NOP padding.** Every slot's DMA block sends exactly that line's words. With nothing
  else to send, HSTX spends a clock on each NOP, which stretched lines and lost the picture
  in bring-up.

Tested: a ZON X-81 program (Zoust) on a TS1500 sounds right, and each sound chip plays
its own note in `firmware/sndtest` (2026-12-11, dual AY mode). Not yet tried: the Lambda
beeper modes, and long sound with SD loading at once.

### TMS9918A

From hdmi-14 the card emulates John Oliger's TMS9918A video board (SyncWare News, 1986),
and from hdmi-18 it also serves Fred Nachbaur's ROM for it. Software for the board then
runs on a ZX81 or TS1000 with no hardware added, and the TMS picture goes out over HDMI.
The design and the reasoning are in `firmware/TMS9918-PLAN.md`.

To run Nachbaur's software:

1. Build `custom.rom` from the EPROM dumps with `firmware/vdprom/make_tmsrom.py` and copy
   it to the microSD, with the programs' .P files. The ROMs are not in this repository.
2. In the config menu, turn option **9** on (`9: TMS9918A ON (PORTS 3F 7F)`), choose
   `R: ROM CUSTOM`, and set the RAM to 16-48K (JB-DEMO is 22K, and BOOT sets RAMTOP to
   A5BEh). Save with S.
3. Reset. The K cursor comes up on HDMI, white on black. `LOAD "NAME"` loads `NAME.P`
   from the microSD. A program too big for the RAM gives report 4/0. JB-DEMO needs
   16-48K to load, and PX-DEMO to run (its picture string is 12K).

How to use the ROM, program the VDP and run each of Nachbaur's programs is in
`firmware/vdprom/GUIDE.md`.

What each build added:

| Build | Added | Notes |
|---|---|---|
| hdmi-14 | Ports 3Fh (VRAM data) and 7Fh (control, status), 16K of VRAM, a 60 Hz frame flag | `firmware/vdptest` |
| hdmi-15 | The frame flag counted at most once per HDMI frame | a guard; it changed nothing |
| hdmi-16 | The picture: Graphics I and II, Text, Multicolor, sprites, 5S and C; config option 9 | `firmware/vdppic` |
| hdmi-17 | The frame interrupt as an NMI, made by answering an opcode fetch with `CALL 0066h` | `firmware/vdpnmi`, `firmware/vdpload` |
| hdmi-18 | The board's ROM as ROM CUSTOM, and its FDh latch; the VSYNC watchdog fix from `claude/card-vsync-watchdog` | `firmware/vdprom` |
| hdmi-19 | Past 16K of RAM, C000h..FFFFh answers only opcode fetches | `firmware/vdprom` |

The card answers only ports 3Fh, 7Fh and FDh exactly. The board answered every port with
A7 low, and IN from any port with A1 low, which would take OpenSpand's own 07h, 0Fh and
1Fh.

The ROM latch works as on the board: after IN from FDh, 1E00h..1FFFh is the
Sinclair ROM's character set, and after OUT to FDh (and at reset) it is the EPROM's own
code. The ROM reads the characters through it to load the VDP's patterns.

hdmi-19 changed the memory map for all software, not just the TMS9918A. With 16-40K or
16-48K of RAM, opcode fetches at C000h..FFFFh still go to 4000h..7FFFh, so the display
file runs at D_FILE+8000h. Reads there now give FFh and writes go nowhere. Before, the
card mirrored 4000h..7FFFh for every access there, which only a 16K pack does. JoBasic
keeps its sprite table above RAMTOP, so the mirror put it on the system variables.

Tried:

| Date | Machine | Build | Test | Result |
|---|---|---|---|---|
| 2026-12-12 | ZX81 (50 Hz) | hdmi-14, 15 | VDPTEST: all 16K of VRAM, the frame flag | 0 bad bytes in 9 passes; the flag at 60 Hz |
| 2026-12-12 | ZX81 (50 Hz) | hdmi-16 | VDPPIC: the test card | as expected; longest line 34 µs, none late; status E4h |
| 2026-12-13 | TS1000 | hdmi-17 | VDPNMI: NMIs, HALT, IE on and off | all pass; 120 NMIs in 120 frames |
| 2026-12-13 | TS1000 | hdmi-17 | VDPLOAD, timed by a listening card | the NMI path adds nothing seen; about 23,000 NMIs, no fetch broken |
| 2026-12-13 | TS1000 | hdmi-18 | The TMS ROM | boots to the K cursor; BASIC and `RAND USR 7881`, `7804`, `7868` work |
| 2026-12-13 | TS1000 | hdmi-18 | `LOAD "PX-DEMO"` | loads and runs |
| 2026-12-13 | TS1000 | hdmi-18 | `LOAD "JB-DEMO"` at 16-48K | froze after JoBasic's title |
| 2026-12-14 | TS1000 | hdmi-18 | The TMS ROM at 16-64K | brief RESET pulses now and then, even left alone at the K cursor |
| 2026-12-14 | TS1000 | hdmi-19 | `LOAD "JB-DEMO"` at 16-64K | runs, with sprites drawn from ROM bytes: a pink smudge |
| 2026-12-14 | TS1000 | hdmi-19 | `LOAD "JB-DEMO"` at 16-48K | runs, with no stray sprites |
| 2026-12-14 | TS1000 | hdmi-19 | `LOAD "JB-DEMO"` at 16K | black screen: 22K doesn't fit. The loader now gives report 4/0 (model only) |

The ZX81 on the bench turned out to be set for 50 Hz (MARGIN 55, 50.2 frames a second on
a listening card). In a Z80 model against the card's own code (`firmware/vdprom`), all of
Nachbaur's programs load, and PX-DEMO, JB-DEMO and JB-CORE start.

Not yet tried, or not working:

- A TS1500. Its own RAM at 8000h..BFFFh isn't the card's, so code run there gets its
  NMIs late.
- Code above 8000h. The NMI only goes in at fetches below 8000h, so it waits while code
  runs up there (`firmware/TMS9918-PLAN.md`, Risks).
- 16-64K with the TMS ROM: the TS1000 gave brief RESET pulses, not yet explained. At
  16-64K the ROM sets RAMTOP to FFFFh, and JoBasic's sprite table wraps to 0003h, in the
  ROM. A real 64K machine would show the same sprites.
- No SAVE, `LOAD ""` or catalogue under the TMS ROM.
- Eb's printer code, with a printer: not tried. The `-A` builds of MEMOTEXT read a
  printer at 3Fh, which is the VDP on the card, as it was on the board without its A7
  mod.
- PX-CORE, JB-CORE, YEAR and BOOT on the computer.
- Bus timing of IN 3Fh and 7Fh, not swept with a listening card.

### ZXPAND and CONFIG commands

The ZXPAND ROM renames two keywords: LPRINT becomes **ZXPAND** and LLIST becomes
**CONFIG**. They go to different parsers in the firmware (`long_commands_impl.h`), so a
command typed after the wrong one gives report A:

- `CONFIG "..."` sends command 00h: one letter, then `=` and a value. Without a value it
  prints the current setting.
- `ZXPAND "..."` sends command 01h: a verb and a noun, each matched on its first three
  letters (`OPE`, `GET`, `SER`, ...). A reply is left in the I/O buffer at 16449, with
  its length at 16446, and not printed; `*address` at the end (`GET TIM *30000`) copies
  it there instead.

Some commands need OpenSpand extended mode, which is on unless changed: menu option `X`
toggles it, POKE 16,251 sets it and POKE 16,250 sets ZXpand+ compatible mode.

CONFIG settings last until power-off. Save them with the config menu's `S`.

| Command | What it does on the card |
|---|---|
| `CONFIG "V"` | Prints `OPENSPAND` and the version |
| `CONFIG "M"`, `"M=H"`, `"M=L"` | Memory map: prints it; 16-48K; 8-40K |
| `CONFIG "M=a-b"` | Memory map from 8 or 16 to 17, 18, 32, 40, 48 or 64K. Extended mode |
| `CONFIG "O"`, `"O=0/1/2"` | When SAVE finds the file there: error 8 (`ERR`), keep the old one as .BAK (`BAK`), or overwrite (`OVR`) |
| `CONFIG "D=path"` | Change folder; `CONFIG "D"` goes back to the root |
| `CONFIG "J=udlrf"` | Joystick keys: up, down, left, right, fire |
| `CONFIG "C"`, `"C=hh"` | The ZXpand config byte, two hex digits. Bit 7 set (the default, FF): SHIFT held at power-up loads and runs MENU.P. Bit 7 clear (7F): MENU.P loads at power-up unless SHIFT is held. A missing MENU.P gives error 9 |
| `CONFIG "R=n"` | Sets RAMTOP to n and does NEW, clearing the program |
| `CONFIG "X"` | Switches the ZXPAND overlay off until reset, as `LOAD "name;X"` does |
| `CONFIG "F"` | Does nothing (upstream's CPLD flash) |
| `ZXPAND "OPE FIL name"`, `"GET FIL"`, `"CLO FIL"` | Read a file 256 bytes at a time |
| `ZXPAND "OPE CAT"`, `"GET CAT"` | Read the catalogue an entry at a time |
| `ZXPAND "GET PAR"` | The argument from `LOAD "name:argument"` |
| `ZXPAND "GET TIM"`, `"GET DAT"` | Time and date from the DS3231. Extended mode |
| `ZXPAND "GET I2C ..."`, `"PUT I2C ..."` | Raw I2C to the DS3231 (68h) and EEPROM (50h). Extended mode |
| `ZXPAND "DEL name"`, `"REN old new"` | Delete, rename. In compatible mode a noun comes first (`DEL FIL name`) |
| `ZXPAND "OPE SER"`, `"PUT/GET SER"`, `"OPE MID"`, `"PLA MID"` | Serial and MIDI: the card has no serial port (UART1 has no pins), so nothing goes out and a read can give a stray 0 |

To have a program run after it loads (MENU.P included), save it from a program line, such
as `9998 SAVE "+MENU"` then `9999 RUN`, and start it with `GOTO 9998`. The `+` replaces an
existing file and keeps the old one as .BAK.

## Regenerating

From `tools/`:

```bash
python3 gen_lib.py      # project library: edge fingers, Z80_CLK buffer, ESD arrays (and the other parts)
python3 gen_sch.py
KPY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
$KPY gen_pcb.py
FREEROUTING_JAR=~/freerouting.jar JAVA=/opt/homebrew/opt/openjdk/bin/java $KPY route.py 150
$KPY finish.py
python3 export_fab.py
```

The schematic and PCB are generated: to change the circuit, edit `design.py` and
regenerate. `route.py` starts from the unrouted board, so run `gen_pcb.py` before it every
time. Routing takes 5 to 10 minutes. The result varies a little from run to run, so a fresh
run can still end with an open connection; `finish.py` reports any it couldn't close.
`route.py reuse` re-imports the last run's `.ses` file without routing again, which is
useful after a rule-only change in `gen_pcb.py`.

### How the board is routed

- **Planes.** In1 is solid GND and In2 is +3V3, over the body only. Every SMD GND and +3V3
  pad gets a short track and a via to its plane. The RP2350B's supply pins put their vias
  inward, in the ring between the pins and the exposed pad, so the outside is free for
  signals.
- **1.2 V core.** The RP2350B's core supply (+1V2) is fanned out the same way and joined by
  a 0.3 mm track tree on In2, cut into the +3V3 plane.
- **Fingers.** A rule area over the tongue bans vias and pours. The GND fingers (on the
  back) are tied to the plane by a short stub and a via just above the tongue.
- **HDMI shield pins.** A rule area on F.Cu behind the HDMI socket's pins, under its body,
  bans tracks and vias but not the pour, so the GND pour always reaches the TMDS shield pins
  (2, 5, 8, 11) from behind. Without it a route wrapped round the end of the pins (+5V, on
  its way down from the USB-C socket) can leave them on stranded slivers of pour.
- **Pre-routes.** VREG_AVDD, the QSPI flash bus and the USB
  pair are maze-routed before the autorouter runs, because they're boxed in around the
  RP2350B. So are the eight TMDS lines, from U2's HSTX pins through R24..R31 and the ESD
  arrays to the HDMI socket, innermost first, so they run side by side on F.Cu with no
  vias and each pair matched to within about 0.5 mm. Left to Freerouting, they wandered
  round U2 with up to 27 mm between the two halves of a pair.
- **Autoroute.** Freerouting routes everything else on F.Cu and B.Cu.
- **Finishing.** `finish.py` reads the open connections from KiCad's DRC and maze-routes
  each one. When a connection is blocked it rips up nearby nets, routes the blocked one, and
  reroutes the ripped ones, keeping a change only if the count of open connections drops.
  It may run a short track on an inner plane (In1 first, In2 only as a last resort) and
  rejects any route that splits a plane. It then nudges tracks off the board edge, trims
  dangling ends and moves vias a few µm clear where DRC asks.
- **Ground pours.** GND is poured solid on both outer layers.
- **Rules.** Signals use 0.127 mm tracks and gaps (JLC's 4-layer minimum is 0.09 mm), and
  vias are 0.45/0.25 mm.

## Ordering

Fab files go to `hardware/fab/`: `OpenSpand-Card-gerbers.zip`, `BOM-JLCPCB.csv`,
`CPL-JLCPCB.csv` and `hand-solder.csv`. Ordering is as in the
[main README](../README.md#ordering-from-jlcpcb), plus:

- **Gold fingers**: choose "Gold fingers: Yes" and a 45° bevel. JLCPCB's gold-finger option
  plates the fingers with hard gold, which wears far better than ENIG in a socket.
- The tongue has no vias and no copper pour, and the inner planes stop at the body, so the
  bevel cuts nothing but the fingers' ends.
- Hand-fit: DE-9 (J4), the four buttons (SW1–SW4, C&K PTS645VL83-2 LFS), and the optional pin header. The HDMI socket (J8, Molex 208658-1001, LCSC C916313) is SMD with through-hole
  shell tabs, so JLC fits it; it uses KiCad's own footprint for that part.

## License

Hardware: CC BY-SA 4.0, as a derivative of OpenSpand HW 1.3.1 by Adam Klotblixt & ZX-Team.
The firmware patch modifies GPL-3.0 code from OpenSpand_SW and is GPL-3.0.
