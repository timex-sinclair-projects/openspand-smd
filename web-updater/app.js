/*
 * OpenSpand Card firmware page. Loads release/manifest.json (written by
 * build-payload.sh), then on a click opens the card's boot ROM and writes the
 * firmware. See README.md.
 */
import { UsbBootsel, DriveBootsel } from './flasher.js'

const $ = (id) => document.getElementById(id)
const show = (el, on) => { el.hidden = !on }
const kb = (n) => `${Math.round(n / 1024)} KB`

let manifest = null
let busy = false

function log(msg, cls) {
    show($('log-panel'), true)
    const line = document.createElement('div')
    if (cls) line.className = 'log-' + cls
    line.textContent = msg
    $('log').append(line)
    $('log').scrollTop = $('log').scrollHeight
}

function status(state, msg) {
    $('st-install').dataset.state = state
    $('install-msg').textContent = msg
}

function progress(frac, what) {
    show($('install-progress'), true)
    $('install-progress').firstElementChild.style.width = Math.round(Math.min(1, frac) * 100) + '%'
    $('install-msg').textContent = `${what}… keep the cable connected.`
}

function buttons() {
    $('btn-usb').disabled = $('btn-drive').disabled = busy || !manifest
}

async function loadManifest() {
    try {
        const r = await fetch('release/manifest.json', { cache: 'no-store' })
        if (!r.ok) throw new Error('HTTP ' + r.status)
        manifest = await r.json()
    } catch (err) {
        $('version').textContent = 'could not be loaded'
        log(`Could not load the release: ${err.message}`, 'error')
        return
    }
    $('version').textContent = manifest.version
    $('source').textContent = 'Release notes'
    $('source').href = manifest.source_url
    $('size').textContent = kb(manifest.size)
    $('sha').textContent = manifest.sha256
    $('dl').href = 'release/' + manifest.uf2
    $('dl').classList.remove('disabled')
    buttons()
}

async function fetchFirmware() {
    const r = await fetch('release/' + manifest.uf2, { cache: 'no-store' })
    if (!r.ok) throw new Error(`could not download the firmware (HTTP ${r.status})`)
    const bytes = new Uint8Array(await r.arrayBuffer())
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
    const hex = [...hash].map((b) => b.toString(16).padStart(2, '0')).join('')
    if (hex !== manifest.sha256) throw new Error('the download doesn’t match its checksum. Reload the page and try again')
    return bytes
}

async function install(Way) {
    busy = true
    buttons()
    show($('done'), false)
    show($('install-progress'), false)
    let card = null
    let writing = false
    try {
        // The picker first: it has to open straight from the click.
        status('active', Way === UsbBootsel ? 'Pick “RP2350 Boot” in the browser’s list.'
            : 'Pick the RP2350 drive, and allow the page to save to it.')
        card = await Way.request()
        log('Connected to the card’s boot loader.', 'ok')
        const bytes = await fetchFirmware()
        log(`Firmware ${manifest.version}, ${kb(bytes.length)}, checksum right.`)
        writing = true
        await card.writeUf2(bytes, progress)
        await card.reboot()
        const how = card.verifies ? 'Written, and read back to check it.' : 'Written. The card restarted.'
        status('done', how)
        log(how, 'ok')
        show($('install-progress'), false)
        $('trouble').open = false
        show($('done'), true)
        $('done').scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    } catch (err) {
        if (card) await card.close()
        show($('install-progress'), false)
        if (!card && (err.name === 'NotFoundError' || err.name === 'AbortError')) {
            status('active', 'Nothing picked. If the card isn’t in the list, do step 2 again.')
        } else {
            status('error', `${writing ? 'The install stopped' : 'Could not start'}: ${err.message}. ` +
                (writing ? 'Put the card in boot mode again (use BOOTSEL and RUN) and retry.'
                    : 'Nothing was changed on the card.'))
            log(err.message, 'error')
            if (Way === UsbBootsel) $('trouble').open = true
        }
    } finally {
        busy = false
        buttons()
    }
}

$('btn-usb').addEventListener('click', () => install(UsbBootsel))
$('btn-drive').addEventListener('click', () => install(DriveBootsel))
window.addEventListener('beforeunload', (e) => { if (busy) e.preventDefault() })

show($('btn-usb'), UsbBootsel.supported())
show($('drive-way'), DriveBootsel.supported())
show($('unsupported'), !UsbBootsel.supported())
if (!UsbBootsel.supported()) $('by-hand').open = true
loadManifest()
