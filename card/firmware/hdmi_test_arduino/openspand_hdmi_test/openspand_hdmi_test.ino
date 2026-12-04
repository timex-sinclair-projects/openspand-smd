// SPDX-License-Identifier: GPL-3.0-or-later
// OpenSpand Card v0.2: HDMI test card for the Arduino IDE.
//
// Board setup (Tools menu), with Earle Philhower's "Raspberry Pi Pico/RP2040/RP2350"
// core installed from the Boards Manager:
//   Board:        Generic RP2350
//   Chip Variant: RP2350B
//   Flash Size:   16MB (no FS)
//   CPU Speed:    150 MHz   (any: the sketch sets 252 MHz itself; see video.c)
//
// What you should get: a 640x480 test card (white border, colour bars, grey steps,
// fine checker), the green LED on, and with SEND_HDMI 1 a steady 1 kHz tone from the
// TV. Open the Serial Monitor (any baud) for the measured clocks and frame rate.

#include "video.h"

// 1: real HDMI (AVI InfoFrame plus 48 kHz audio). 0: plain DVI, picture only.
// Try the other one if a display refuses the first.
#ifndef SEND_HDMI
#define SEND_HDMI 1
#endif

#define LED_GREEN 41 // on the card; active high. Ignored on boards without GPIO41.

void setup()
{
    Serial.begin(115200);
    video_start(SEND_HDMI);
#if NUM_BANK0_GPIOS > 41
    pinMode(LED_GREEN, OUTPUT);
    digitalWrite(LED_GREEN, HIGH);
#endif
}

void loop()
{
    video_stats_t s;
    video_measure(&s); // takes 2 s
    bool ok = s.hstx_khz > 125800 && s.hstx_khz < 126200 &&
              s.centihz > 5980 && s.centihz < 6020;
    Serial.printf("%s  %s  sys %lu kHz, HSTX %lu kHz, %lu.%02lu frames/s (expect 252000, 126000, 60.00)",
                  ok ? "PASS" : "FAIL", SEND_HDMI ? "HDMI" : "DVI",
                  (unsigned long)s.sys_khz, (unsigned long)s.hstx_khz,
                  (unsigned long)(s.centihz / 100), (unsigned long)(s.centihz % 100));
    if (SEND_HDMI)
        Serial.printf(", worst line fill %lu us of 31.7, behind %lu times",
                      (unsigned long)s.worst_fill_us, (unsigned long)s.misses);
    Serial.println();
}
