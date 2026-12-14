#!/usr/bin/env python3
"""Run the feature test programs in ZEsarUX and check what they show.

ZEsarUX has no OpenSpand: POKE 16 does nothing there, and nothing answers the
card's own commands. So this checks the programs, not the card: that each one
runs, that its machine code gives the right answer for the memory ZEsarUX has,
and, with ZEsarUX's ZXpand emulation, that FILETEST's file commands all work.

    python3 test_featuretests.py [NAME...]

Needs ZEsarUX (ZESARUX=/path/to/zesarux, default the macOS app). Runs it with no
window and drives it over its remote protocol (ZRCP) on port 10123.
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from zx81basic import CHARSET

HERE = os.path.dirname(os.path.abspath(__file__))
ZESARUX = os.environ.get('ZESARUX', '/Applications/zesarux.app/Contents/MacOS/zesarux')
PORT = 10123


class Zrcp:
    def __init__(self):
        deadline = time.time() + 20
        while True:
            try:
                self.s = socket.create_connection(('127.0.0.1', PORT), timeout=20)
                break
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.3)
        self._read()

    def _read(self):
        buf = b''
        while not buf.endswith(b'command> '):
            chunk = self.s.recv(65536)
            if not chunk:
                break
            buf += chunk
        return buf[:-len(b'command> ')].decode('latin-1')

    def cmd(self, c):
        self.s.sendall(c.encode() + b'\n')
        return self._read()

    def screen(self):
        """The 24 lines of the display file, read from memory: unlike ZEsarUX's
        OCR, this still reads text drawn with another character set. Inverse
        characters read as their normal selves."""
        d_file = int.from_bytes(self.peek(0x400C, 2), 'little')
        raw = self.peek(d_file, 793)
        lines, cur = [], ''
        for b in raw[1:]:
            if b == 0x76:
                lines.append(cur.rstrip())
                cur = ''
                if len(lines) == 24:
                    break
            else:
                cur += CHARSET[b & 0x3F] if (b & 0x7F) < 64 else '?'
        return lines

    def keys(self, text, hold=250):
        """Type text; hold is how long each key is down, in milliseconds."""
        for ch in text:
            self.cmd('send-keys-ascii %d %d' % (hold, 13 if ch == '\n' else ord(ch)))
            time.sleep(hold / 1000 + 0.15)

    def peek(self, addr, n=1):
        h = self.cmd('read-memory %d %d' % (addr, n)).strip()
        return bytes.fromhex(h)

    def wait_for(self, text, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            scr = self.screen()
            if any(text in ln for ln in scr):
                time.sleep(1)           # let the program reach its INPUT
                return self.screen()
            time.sleep(0.3)
        raise TimeoutError('never saw %r; screen:\n%s' % (text, '\n'.join(self.screen())))


def run(prog, extra=(), zxpand_dir=None):
    args = [ZESARUX, '--noconfigfile', '--machine', 'ZX81', '--vo', 'null', '--ao', 'null',
            '--enable-remoteprotocol', '--remoteprotocol-port', str(PORT),
            '--zx8081mem', '16'] + list(extra)
    if zxpand_dir:
        args += ['--enable-zxpand', '--zxpand-root-dir', zxpand_dir]
    if prog:
        args.append(prog if os.sep in prog else os.path.join(HERE, prog + '.P'))
    log = open(os.path.join(tempfile.gettempdir(), 'featuretests-zesarux.log'), 'w')
    p = subprocess.Popen(args, stdout=log, stderr=log)
    try:
        return p, Zrcp()
    except Exception:
        p.kill()
        raise


def stop(p, z):
    try:
        z.cmd('exit-emulator')
    except OSError:
        pass
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        p.kill()


RESULTS = []


def report(name, good, detail=''):
    RESULTS.append(good)
    print('%-58s %s' % (name, 'ok' if good else 'FAIL'))
    if detail and not good:
        print(detail)


def map_rows(scr):
    rows = {}
    for ln in scr:
        if ln[:4] in ('0000', '4000', '8000', 'C000') and len(ln) >= 22:
            rows[ln[:4]] = ln[5:13] + ln[14:22]
    return rows


def t_maptest():
    for extra, want in [
        ((), {'0000': 'O' * 16, '4000': 'R' * 16, 'C000': 'M' * 16}),
        (('--zx8081ram8K2000',), {'0000': 'O' * 8 + 'R' * 8, '4000': 'R' * 16}),
        (('--zx8081ram16K8000',), {'4000': 'R' * 16, '8000': 'R' * 16}),
    ]:
        p, z = run('MAPTEST', extra)
        try:
            z.wait_for('LEAVE IT AS IT IS')
            z.keys('0\n')
            scr = z.wait_for('RAMTOP')
            rows = map_rows(scr)
            ok = all(rows.get(k) == v for k, v in want.items())
            report('MAPTEST %s' % (' '.join(extra) or '16K'), ok, '\n'.join(scr))
            if ok:
                print('   ' + '  '.join('%s %s' % (k, rows[k]) for k in sorted(rows)))
        finally:
            stop(p, z)


def t_banktest():
    p, z = run('BANKTEST', ['--zx8081ram8K2000'])
    try:
        scr = z.wait_for('BANK 1 BACK', 60)
        text = '\n'.join(scr)
        # no banking in ZEsarUX: every bank lands in the one 8K, so only 31 reads back
        report('BANKTEST without banking: 23 of 24 wrong, first bank 8',
               'WRONG (OF 24):  23' in text and 'BANK 8 AT 8192' in text, text)
        report('BANKTEST without banking: says FAIL', any(ln.strip() == 'FAIL' for ln in scr), text)
    finally:
        stop(p, z)


def t_chrtest():
    p, z = run('CHRTEST', ['--zx8081ram8K2000'])
    try:
        z.wait_for('CHR$/WRX SPLIT')
        z.keys('1\n')
        z.wait_for('INVERSE TEXT UPSIDE')
        z.keys('3\n')
        scr = z.wait_for('TABLES AT 2000H')
        text = '\n'.join(scr)
        i = z.cmd('get-registers')
        report('CHRTEST 3: tables right, I = 21h', 'TABLES AT 2000H RIGHT' in text and
               ' I=21' in i.upper(), text + '\n' + i)
        z.keys('1\n')
        time.sleep(1)
        i = z.cmd('get-registers')
        report('CHRTEST 1: I back to 1Eh', ' I=1E' in i.upper(), i)
    finally:
        stop(p, z)


def t_vidtest():
    p, z = run('VIDTEST')
    try:
        scr = z.wait_for('NEWLINE FOR THE NEXT')
        report('VIDTEST: test card, first mode', 'NORMAL,  BORDER WHITE' in '\n'.join(scr) and
               scr[0].count(' ') == 0, '\n'.join(scr))
        for _ in range(4):
            z.keys('\n')
            time.sleep(0.5)
        z.wait_for('BACK IN SLOW MODE', 90)
        report('VIDTEST: modes, moving block, FAST gap, back in SLOW', True)
    finally:
        stop(p, z)


def t_joytest():
    p, z = run('JOYTEST')
    try:
        scr = z.wait_for('KEY CODE', 20)
        time.sleep(2)
        scr = z.screen()
        report('JOYTEST: loops (nothing on port 07h: RAW 255)',
               any(ln.startswith('RAW 255') for ln in scr) and
               any(ln.startswith('-- -- -- -- --') for ln in scr), '\n'.join(scr))
    finally:
        stop(p, z)


def t_ledtest():
    p, z = run('LEDTEST')
    try:
        z.wait_for('CONFIG BYTE', 40)
        scr = z.screen()
        report('LEDTEST: runs to the end (FAIL: no OpenSpand here)',
               any(ln.strip() == 'FAIL' for ln in scr), '\n'.join(scr))
    finally:
        stop(p, z)


def t_files():
    """FILETEST in ZEsarUX's ZXpand. Steps 1 to 6 (folder, SAVE and LOAD of code,
    SAVE + and SAVE >) work there. Its ZXpand doesn't rename, so step 7 finds the
    old file missing and the program stops; that is ZEsarUX, not the program.
    (Upstream parses REN and DEL paths as FILETEST writes them.)"""
    d = tempfile.mkdtemp(prefix='featuretests-sd-')
    for name in ('FILETEST', 'FTARG'):
        shutil.copy(os.path.join(HERE, name + '.P'), os.path.join(d, name + '.P'))
    p, z = run(None, zxpand_dir=d)
    try:
        time.sleep(3)
        z.keys('J"FILETEST"\n')
        scr = z.wait_for('7 RENAME', 120)
        time.sleep(3)
        scr = z.screen()
        text = '\n'.join(scr)
        steps = [ln for ln in scr if ln.strip()]
        i = steps.index('6 SAVE >: OVERWRITE WITH 512')
        good = (steps[i - 3:i - 1] == ['4 LOAD IT ELSEWHERE, COMPARE', '  BYTES WRONG: 0'] and
                steps[i + 1] == '  BYTES WRONG: 0')
        report('FILETEST steps 1-6 in ZEsarUX\'s ZXpand', good, text)
        files = sorted(os.listdir(os.path.join(d, 'FTDIR')))
        sizes = [os.path.getsize(os.path.join(d, 'FTDIR', f)) for f in files]
        report('FILETEST: FTDATA.BAK 1024 bytes, FTDATA.P 512', list(zip(files, sizes)) ==
               [('FTDATA.BAK', 1024), ('FTDATA.P', 512)], str(list(zip(files, sizes))))
        print('   (step 7 on: ZEsarUX\'s ZXpand does not rename; run them on the card)')
    except TimeoutError as e:
        report('FILETEST', False, str(e))
    finally:
        stop(p, z)
        shutil.rmtree(d, ignore_errors=True)


def t_sndtest():
    """SNDTEST's new choices run and come back to the menu's INPUT. ZEsarUX has
    no OpenSpand sound, so this checks the program, not what it sounds like."""
    p, z = run(os.path.join(HERE, '..', 'sndtest', 'SNDTEST.P'))
    try:
        z.wait_for('0  QUIET')
        for choice, secs in (('7', 2), ('5', 8), ('6', 5), ('0', 2)):
            z.keys(choice + '\n')
            time.sleep(secs)
        scr = z.screen()
        pc = z.cmd('get-registers')
        report('SNDTEST 7, 5, 6, 0: back at the INPUT, no report',
               '0  QUIET' in '\n'.join(scr) and not any('/' in ln[:4] for ln in scr[-2:]),
               '\n'.join(scr) + '\n' + pc)
    finally:
        stop(p, z)


TESTS = {'MAPTEST': t_maptest, 'BANKTEST': t_banktest, 'CHRTEST': t_chrtest,
         'VIDTEST': t_vidtest, 'JOYTEST': t_joytest, 'LEDTEST': t_ledtest,
         'FILETEST': t_files, 'SNDTEST': t_sndtest}


def main():
    names = sys.argv[1:] or list(TESTS)
    for n in names:
        TESTS[n.upper()]()
    print('%d of %d checks passed' % (sum(RESULTS), len(RESULTS)))
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == '__main__':
    main()
