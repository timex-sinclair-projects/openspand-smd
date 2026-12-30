// Host test for flasher.js: runs a real UF2 through both ways of writing,
// against a model of the flash and of the RP2350 drive.
//   node web-updater/test/flasher.test.mjs FIRMWARE.uf2
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { UsbBootsel, DriveBootsel, firmwareBlocks } from '../flasher.js'

console.log = () => {}                          // picoflash is chatty
const ok = (m) => process.stdout.write(`ok  ${m}\n`)
const BASE = 0x10000000, SIZE = 16 << 20
const uf2 = new Uint8Array(readFileSync(process.argv[2]))

class FakeConn {
    flash = new Uint8Array(SIZE).fill(0x5A)
    erased = 0
    at(addr, n) { assert.ok(addr >= BASE && addr + n <= BASE + SIZE); return addr - BASE }
    async flashErase(addr, n) {
        assert.equal(addr % 4096, 0); assert.equal(n % 4096, 0)
        const o = this.at(addr, n); this.flash.fill(0xFF, o, o + n); this.erased += n
    }
    async flashWrite(addr, buf) {
        assert.equal(addr % 256, 0)
        const o = this.at(addr, buf.length)
        for (let i = 0; i < buf.length; i++) this.flash[o + i] &= buf[i]    // NOR: only 1 -> 0
    }
    async flashRead(addr, n) { const o = this.at(addr, n); return this.flash.slice(o, o + n) }
}

// USB: every firmware block lands, and nothing past the image is erased
{
    const c = new FakeConn(); let last = 0
    await new UsbBootsel({}, c).writeUf2(uf2, (f) => { assert.ok(f >= last); last = f })
    assert.equal(last, 1)
    let n = 0
    for (let off = 0; off < uf2.length; off += 512) {
        const v = new DataView(uf2.buffer, uf2.byteOffset + off, 512)
        if (v.getUint32(28, true) !== 0xE48BFF59) continue
        const a = v.getUint32(12, true) - BASE, len = v.getUint32(16, true)
        assert.deepEqual(c.flash.slice(a, a + len), uf2.slice(off + 32, off + 32 + len)); n++
    }
    assert.ok(n > 0 && c.erased < n * 256 + 4096)
    assert.ok(c.flash.subarray(c.erased).every((b) => b === 0x5A))
    ok(`USB: ${n} blocks written, ${c.erased} bytes erased, the rest of the flash untouched`)
}
// USB: a bad byte is caught
{
    const c = new FakeConn(), write = c.flashWrite.bind(c)
    c.flashWrite = async (a, b) => { await write(a, b); if (a === BASE) c.flash[1000] ^= 1 }
    await assert.rejects(new UsbBootsel({}, c).writeUf2(uf2), /doesn't match at 0x100003e8/)
    ok('USB: a bad byte fails the check')
}
// Other files are refused
{
    assert.throws(() => firmwareBlocks(new Uint8Array(700)), /not a UF2/)
    assert.throws(() => firmwareBlocks(new Uint8Array(1024)), /bad magic/)
    const other = uf2.slice(512); new DataView(other.buffer).setUint32(28, 0xE48BFF56, true)
    assert.throws(() => firmwareBlocks(other), /not firmware for the RP2350/)
    ok('non-UF2 and RP2040 files are refused')
}
// Drive: the whole UF2 goes over, and the drive vanishing mid-close is success
for (const goes of [true, false]) {
    let here = true, got = null
    const dir = {
        name: 'RP2350',
        async getFileHandle(name) {
            if (!here) throw new Error('gone')
            if (name === 'INFO_UF2.TXT') return { getFile: async () => ({ text: async () => 'Board-ID: RP2350' }) }
            return { createWritable: async () => ({
                write: async (b) => { got = b },
                close: async () => { if (goes) { here = false; throw new Error('drive went away') } },
            }) }
        },
    }
    const run = new DriveBootsel(dir).writeUf2(uf2, () => {}, 400)
    if (goes) await run; else await assert.rejects(run, /didn’t restart/)
    assert.deepEqual(got, uf2)
}
ok('drive: whole file written; success only if the card restarts')
