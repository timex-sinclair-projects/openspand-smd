# Firmware page

The page at <https://timex-sinclair-projects.github.io/openspand-smd/> that installs or
updates the OpenSpand Card's firmware from a browser. It is modelled on the
[TS-Pico Web Updater](https://ts-pico.com/updater/), and shares its look and its flash code.

It is simpler, because the card needs less: the firmware is one UF2, settings are in the
card's EEPROM, and programs are on the microSD. The build has no USB of its own, so the page
can't ask the card what it runs or restart it into boot mode; the user does that with BOOTSEL
and RUN. It also can't tell the card from another RP2350 board, so the page warns about it.

- **USB** (Chrome, Edge): WebUSB to the RP2350's boot ROM. Erases what the image covers,
  writes, reads it all back, restarts.
- **RP2350 drive** (Chrome, Edge, when USB fails): writes the UF2 onto the drive.
- **By hand** (any browser): download the UF2 and copy it to the drive.

The UF2's first block is a workaround for erratum RP2350-E10, addressed to the end of the
16 MB flash. `flasher.js` leaves it out over USB, where it isn't needed.

## Try it locally

```bash
card/firmware/build-release.sh
web-updater/build-payload.sh local card/firmware/dist/openspand-card.uf2
node web-updater/test/flasher.test.mjs card/firmware/dist/openspand-card.uf2
python3 -m http.server -d web-updater 8181
```

## Make a release

1. Test the build on a computer, and commit `card-pins.patch`.
2. Write `.github/release-notes/TAG.md`. Tags are upstream's version and the card's build,
   such as `v0.51.4-hdmi-22`.
3. Run `card/firmware/build-release.sh`. Check that `dist/openspand-card.uf2` is the build
   you tested (`cmp`).
4. With the change on `main`:

   ```bash
   gh release create TAG card/firmware/dist/{openspand-card.uf2,openspand-card-source.zip,SHA256SUMS} --target main --title "OpenSpand Card firmware TAG" --notes-file .github/release-notes/TAG.md
   ```

`.github/workflows/pages.yml` then publishes the page with the new firmware.
