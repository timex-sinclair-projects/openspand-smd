# HDMI test card for the OpenSpand Card (Arduino)

A minimal, known-good HDMI output for the RP2350 on the OpenSpand Card v0.2, as an
Arduino sketch. Use it to tell apart the three suspects when a display shows nothing:
the code, the Arduino tools, or the board.

The video code is ported from the card's bring-up firmware.

**Status: tested on a v0.2 card (2026-12-04).** The HDMI-with-tone UF2, flashed with
picotool, showed the test card and played the tone on an HDMI monitor. The serial line
read PASS: 252 MHz system clock, 126 MHz HSTX, 60.00 frames/s, worst line fill 25 us,
never behind. The DVI-only UF2 has not been run yet. It uses the same clocks and timing,
without the HDMI interrupt.

## Quick test: no Arduino IDE needed

1. Unplug the card from everything except USB. Hold **BOOTSEL**, tap **RUN**, let go
   of BOOTSEL. A drive called `RP2350` appears.
2. Copy `uf2/hdmi_test_hdmi_with_tone.uf2` to it. The card reboots by itself.
3. Plug in HDMI and pick that input on the TV.

You should see a 640 x 480 test card: white border, eight colour bars, four grey
steps, then a fine black-and-white checker at the bottom. The green LED comes on and
the TV plays a steady 1 kHz tone (turn the volume down first).

If the TV still says "not supported", flash `uf2/hdmi_test_dvi_picture_only.uf2` the
same way. It sends plain DVI: the same picture with no sound and no HDMI extras.

### What the result tells you

| What you see | Meaning |
| --- | --- |
| Picture from the UF2 | The board, cable and TV are fine. The trouble was the other code or how it was built. Then build the sketch yourself (below) to check your Arduino setup. |
| Picture from your own build of this sketch | Your Arduino setup is fine too. The Gemini code is at fault (see below). |
| No picture, but the serial monitor says PASS | The chip makes correct timing, so suspect the HDMI socket, its solder joints or the cable. Try another cable and another display. |
| No picture and FAIL, or no serial port | Suspect the board: power, crystal or flash. |

## Status over USB

The sketch keeps USB working. Open a serial monitor on the card's port (any baud
rate) and every two seconds it prints a line like:

    PASS  HDMI  sys 252000 kHz, HSTX 126000 kHz, 60.00 frames/s (expect 252000, 126000, 60.00), worst line fill 25 us of 31.7, behind 0 times

On a Mac: `screen /dev/cu.usbmodem* 115200` (quit with Ctrl-A then K).

The frame rate may read 59.99 now and then; that's measurement rounding. "Behind"
should stay at 0. The worst line fill was 25 us on the test card; a single slow line
is fine, as the interrupt works 8 lines ahead. If "behind" climbs, the HDMI interrupt
can't keep up and the picture may drop out; the DVI build has no interrupt and can't
fall behind.

## Building it in the Arduino IDE

1. **File > Preferences > Additional boards manager URLs**, add:
   `https://github.com/earlephilhower/arduino-pico/releases/download/global/package_rp2040_index.json`
2. **Tools > Board > Boards Manager**, install **Raspberry Pi Pico/RP2040/RP2350** by
   Earle F. Philhower III. This was built with version 6.3.2.
3. Open `openspand_hdmi_test/openspand_hdmi_test.ino`. Keep all five files together
   in that folder.
4. In the **Tools** menu set:
   - Board: **Generic RP2350**
   - Chip Variant: **RP2350B**
   - Flash Size: **16MB (no FS)**
   - CPU Speed: anything; the sketch sets 252 MHz itself
5. Upload. The first time, put the card in BOOTSEL mode first (step 1 above) and
   pick the `UF2_Board` port; after that the IDE can reset it itself over USB.

For the DVI-only version, change `#define SEND_HDMI 1` to `0` near the top of the
`.ino`.

From the command line, `./build.sh` builds both UF2s with `arduino-cli` and zips this
package.

## Why AI-written HDMI code usually fails on a TV

Most TVs check the timing tightly and reject anything that isn't a standard mode.
The usual faults, in order of how often they bite:

1. **Wrong pixel clock.** 640 x 480 at 60 Hz needs a 25.2 MHz pixel clock (25.175 is
   the old VGA figure; both are fine). The RP2350's HSTX sends 10 bits a pixel, two a
   clock, so `clk_hstx` must be 5 x 25.2 = 126 MHz with `CLKDIV` 5. Code that leaves
   `clk_hstx` at the default 150 MHz sends 30 MHz pixels: 71 Hz frames, which a TV
   calls "not supported".
2. **Wrong pin map.** HSTX only exists on GPIO12 to 19, and every board wires the
   four TMDS pairs differently. On this card it's GPIO12/13 clock, 14/15 lane 0,
   16/17 lane 1, 18/19 lane 2, with the minus leg on the even pin. Code written for a
   Pico 2 with a Pico DVI Sock (the layout in Raspberry Pi's `pico-examples`) gets
   lanes and polarity wrong here and shows nothing. The map is one table at the top
   of `video.c`, with the DVI Sock version in a comment.
3. **Wrong line timing.** 800 pixels by 525 lines: front porch 16, sync 96, back
   porch 48, active 640; vertical 10, 2, 33, 480. Syncs are active low.
4. **Gaps in the stream.** The FIFO has to be fed without a break. This code uses a
   self-restarting DMA chain, so the CPU isn't involved for the picture.

## Files

| File | What it is |
| --- | --- |
| `openspand_hdmi_test.ino` | `setup()` starts the video; `loop()` prints the measurements |
| `video.c`, `video.h` | Clocks, HSTX setup, DMA list, HDMI line interrupt, pin map |
| `dvi_frame.h` | 640 x 480 timing and the DMA block list (unchanged from the bring-up firmware) |
| `hdmi_packet.h` | HDMI data islands: InfoFrames, audio clock and audio packets (unchanged) |

## Don't use it on

- **Card v0.1 or the SMD2 board.** GPIO12 to 19 are Z80 address lines there, and this
  sketch drives them.
- **Other RP2350 boards**, unless you change the pin map in `video.c` to match.

## License

GPL-3.0-or-later, like the rest of the OpenSpand Card firmware.
