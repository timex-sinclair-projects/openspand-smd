/*
 * OpenSpand Card firmware page: writing to the card in BOOTSEL mode.
 * From the TS-Pico Web Updater's flasher.js, for one chip: the RP2350B.
 *
 *   UsbBootsel    WebUSB + PICOBOOT (vendor/picoflash): erase, write, read
 *                 back, reboot. Windows binds WinUSB to an RP2350 by itself;
 *                 Linux needs picotool's udev rule.
 *   DriveBootsel  File System Access API: writes the UF2 onto the RP2350
 *                 drive, as a drag would. No read-back.
 */

import { Picoboot } from './vendor/picoflash/picoboot.js'
import { uf2ToFlashBuffer } from './vendor/picoflash/uf2.js'

const FLASH_BASE = 0x10000000
const FLASH_SIZE = 16 * 1024 * 1024      // W25Q128JV
const SECTOR = 4096
const ERASE_CHUNK = 64 * 1024            // well inside one PICOBOOT erase's timeout
const WRITE_CHUNK = 16 * 1024
const UF2_FLAG_FAMILY = 0x00002000
const FAMILY_RP2350_ARM_S = 0xE48BFF59
const FAMILY_ABSOLUTE = 0xE48BFF57
// Picoboot's device filter wants objects with these two methods.
const RP2350 = { getVid: () => 0x2E8A, getPid: () => 0x000F }

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

/** The firmware's own blocks of a UF2, as a UF2. Throws if it isn't RP2350
 *  firmware. The build puts one more block first, family "absolute", at the
 *  end of the flash: a workaround for erratum RP2350-E10, which only matters
 *  to the drive. Written over USB it would make the image 16 MB long. */
export function firmwareBlocks(bytes) {
    if (!bytes.length || bytes.length % 512) throw new Error(`not a UF2 (size ${bytes.length})`)
    const keep = []
    for (let off = 0; off < bytes.length; off += 512) {
        const v = new DataView(bytes.buffer, bytes.byteOffset + off, 512)
        if (v.getUint32(0, true) !== 0x0A324655 || v.getUint32(4, true) !== 0x9E5D5157 ||
            v.getUint32(508, true) !== 0x0AB16F30) {
            throw new Error('not a UF2 (bad magic)')
        }
        const family = v.getUint32(8, true) & UF2_FLAG_FAMILY ? v.getUint32(28, true) : 0
        if (family === FAMILY_ABSOLUTE) continue
        if (family !== FAMILY_RP2350_ARM_S) throw new Error('not firmware for the RP2350')
        keep.push(bytes.subarray(off, off + 512))
    }
    if (!keep.length) throw new Error('no RP2350 firmware in the file')
    const out = new Uint8Array(keep.length * 512)
    keep.forEach((b, i) => out.set(b, i * 512))
    return out
}

export class UsbBootsel {
    static supported() { return typeof navigator !== 'undefined' && !!navigator.usb }

    /** Ask for the card (needs a click). Throws NotFoundError on cancel. */
    static async request() {
        return UsbBootsel.open(await Picoboot.requestDevice([RP2350]))
    }

    static async open(pb) {
        const conn = await pb.connect()
        try {
            await conn.setExclusiveAccess(1)     // keep the OS off the drive while we write
            await conn.exitXip()
        } catch (e) {
            try { await pb.disconnect() } catch (_e) { /* gone already */ }
            throw e
        }
        return new UsbBootsel(pb, conn)
    }

    constructor(pb, conn) {
        this.pb = pb
        this.conn = conn
        this.verifies = true
    }

    /** Erase what the image covers, write it, read it back. */
    async writeUf2(bytes, progress = () => {}) {
        const { address, data } = uf2ToFlashBuffer(firmwareBlocks(bytes))
        if (address !== FLASH_BASE || data.length > FLASH_SIZE) {
            throw new Error(`the image doesn't fit the card's flash (0x${address.toString(16)}, ${data.length} bytes)`)
        }
        const len = Math.ceil(data.length / SECTOR) * SECTOR
        const img = new Uint8Array(len).fill(0xFF)      // padding reads back as erased flash
        img.set(data)
        let done = 0
        const tick = (n, what) => progress((done += n) / (3 * len), what)
        for (let off = 0; off < len; off += ERASE_CHUNK) {
            const n = Math.min(ERASE_CHUNK, len - off)
            await this.conn.flashErase(address + off, n)
            tick(n, 'Erasing')
        }
        for (let off = 0; off < len; off += WRITE_CHUNK) {
            const chunk = img.subarray(off, off + WRITE_CHUNK)
            await this.conn.flashWrite(address + off, chunk)
            tick(chunk.length, 'Writing')
        }
        for (let off = 0; off < len; off += WRITE_CHUNK) {
            const want = img.subarray(off, off + WRITE_CHUNK)
            const back = await this.conn.flashRead(address + off, want.length)
            for (let i = 0; i < want.length; i++) {
                if (back[i] !== want[i]) {
                    throw new Error(`the card's flash doesn't match at 0x${(address + off + i).toString(16)}`)
                }
            }
            tick(want.length, 'Checking')
        }
    }

    /** Boot what's in flash. The device drops off USB. */
    async reboot() {
        try { await this.conn.reboot(100) } catch (_e) { /* it may go before it answers */ }
        await this.close()
    }

    async close() {
        try { await this.pb.disconnect() } catch (_e) { /* gone already */ }
    }
}

export class DriveBootsel {
    static supported() { return typeof window !== 'undefined' && typeof window.showDirectoryPicker === 'function' }

    /** Ask the user to pick the RP2350 drive (needs a click). */
    static async request() {
        const dir = await window.showDirectoryPicker({ id: 'rp2350', mode: 'readwrite' })
        const d = new DriveBootsel(dir)
        if (!(await d.present())) throw new Error(`“${dir.name}” isn't the RP2350 drive`)
        return d
    }

    constructor(dir) {
        this.dir = dir
        this.verifies = false
    }

    async present() {
        try {
            const f = await (await this.dir.getFileHandle('INFO_UF2.TXT')).getFile()
            return /RP2350/.test(await f.text())
        } catch (_e) {
            return false
        }
    }

    /** The boot ROM reboots on the last block, so the end of the write
     *  (Chrome renames its temp file) can fail because the drive has gone.
     *  The drive going away is how we know it worked. */
    async writeUf2(bytes, progress = () => {}, goneMs = 15000) {
        firmwareBlocks(bytes)                   // only to check it
        progress(0.05, 'Writing')
        let err = null
        try {
            const fh = await this.dir.getFileHandle('openspand-card.uf2', { create: true })
            const w = await fh.createWritable()
            await w.write(bytes)
            progress(0.6, 'Writing')
            await w.close()
        } catch (e) {
            err = e
        }
        const end = Date.now() + goneMs
        while (await this.present()) {
            if (Date.now() >= end) throw err || new Error('the file was written but the card didn’t restart')
            await sleep(300)
        }
        progress(1, 'Writing')
    }

    async reboot() { /* the write reboots it */ }
    async close() {}
}
