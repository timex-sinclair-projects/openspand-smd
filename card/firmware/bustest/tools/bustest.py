#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Talk to the bus timing test firmware and turn its sweeps into tables.

    bustest.py cmd run                 send a console command, print the answer
    bustest.py sweep rd 0              sample the bus at each delay after RD falls
    bustest.py sweep m1 0 --to 160     ... after M1 falls
    bustest.py table sweep.log         the tables again, from a saved sweep
    bustest.py soak 60 --hdmi 1        run for 60 s with HDMI out, then print the result
    bustest.py watch trace.txt         arm the trace, wait for its trigger, save the dump
    bustest.py watch trace.txt --now   ... or freeze it at once: a trace of a good screen

A sweep prints, for each class of bus cycle and each delay after the edge, how often
each line was high. "same" is how often the data byte already equalled what it was at the
reference time, when the card's answer was certainly out: the first delay at which it
reaches 100% is the card's worst response time for that class.
"""
import argparse
import glob
import re
import sys
import time

CONTROL = ["HALT", "MREQ", "IORQ", "RD", "WR", "RST", "M1", "RFSH", "CLK"]
PROMPT = b"> "


def find_port():
    ports = sorted(glob.glob("/dev/cu.usbmodem*"))
    if len(ports) != 1:
        sys.exit(f"expected one /dev/cu.usbmodem* port, found {ports or 'none'}: use --port")
    return ports[0]


def command(port, text, timeout):
    """Send one console command; return the lines it printed."""
    import serial  # pyserial

    with serial.Serial(port, 115200, timeout=0.2) as ser:
        ser.reset_input_buffer()
        ser.write(b"\r")
        time.sleep(0.3)
        ser.reset_input_buffer()
        ser.write(text.encode() + b"\r")
        data = b""
        deadline = time.time() + timeout
        while time.time() < deadline:
            chunk = ser.read(4096)
            data += chunk
            if not chunk and data.endswith(PROMPT):
                break
        else:
            print("(timed out waiting for the prompt)", file=sys.stderr)
    lines = data.decode("ascii", "replace").replace("\r", "").split("\n")
    if lines and lines[0].strip() == text:  # the echo
        lines = lines[1:]
    if lines and lines[-1] == PROMPT.decode():
        lines = lines[:-1]
    return lines


def watch(port, path, mask, now, timeout, addr=None):
    """Arm the trace, wait for a trigger (or force one), and save the dump to path."""
    import serial  # pyserial

    left = [b""]  # what came after the last match: the next wait starts with it

    def until(ser, end, seconds, echo):
        data = left[0]
        deadline = time.time() + seconds
        while time.time() < deadline:
            chunk = b"" if end in data else ser.read(65536)
            data += chunk
            if end in data:
                at = data.index(end) + len(end)
                left[0] = data[at:]
                return data[:at]
            if echo and chunk:
                sys.stderr.write(".")
                sys.stderr.flush()
        return None

    with serial.Serial(port, 115200, timeout=0.2) as ser:
        ser.write(b"\r")
        time.sleep(0.3)
        ser.reset_input_buffer()
        if addr is not None:
            ser.write(f"at {addr.replace(',', ' ')}\r".encode())
            if until(ser, b"AT ", 5, False) is None:
                sys.exit("no answer to 'at'")
        ser.write(f"arm {mask}\r".encode())
        armed = until(ser, b"TRACE state=", 5, False)
        if armed is None:
            sys.exit("no answer to 'arm'")
        time.sleep(0.5)  # let the ring fill before a forced trigger
        if now:
            time.sleep(1.0)
            ser.write(b"trig\r")
        print(f"Armed (mask {mask}). Waiting up to {timeout:.0f} s for the trigger...",
              file=sys.stderr)
        fired = until(ser, b"TRIGGER", timeout, False)
        if fired is None:
            sys.exit("no trigger in that time: the trace is still armed")
        time.sleep(0.5)
        ser.reset_input_buffer()
        left[0] = b""
        ser.write(b"dump\r")
        dump = until(ser, b"\nEND", 120, True)
        sys.stderr.write("\n")
        if dump is None:
            sys.exit("the dump did not finish")
    lines = [l for l in fired.decode("ascii", "replace").replace("\r", "").split("\n")
             if l.startswith(("TRIGGER", "STAT", "DISPLAY", "CHG", "ODD", "RESTART"))]
    text = dump.decode("ascii", "replace").replace("\r", "")
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n" + text[text.index("DUMP"):] + "\n")
    print("\n".join(lines))
    print(f"Saved {text.count(chr(10)) - 1} lines to {path}")


def soak(port, text, seconds):
    """Start a soak, wait for the card to leave USB and come back, and return 'last'."""
    import os
    import serial  # pyserial

    with serial.Serial(port, 115200, timeout=0.2) as ser:
        ser.write(b"\r")
        time.sleep(0.3)
        ser.reset_input_buffer()
        ser.write(text.encode() + b"\r")
        time.sleep(0.2)
    deadline = time.time() + seconds + 60
    gone = False
    while time.time() < deadline:
        there = os.path.exists(port)
        if not there:
            gone = True
        elif gone:
            break
        time.sleep(0.5)
    else:
        sys.exit("the card didn't come back" if gone else "the card never left USB")
    time.sleep(1.5)
    return command(port, "last", 10)


def parse(lines):
    """-> (header dict, {class: [row]}, [problem lines]); a row is a dict."""
    header, classes, problems = {}, {}, []
    for line in lines:
        line = line.strip()
        if line.startswith("SWEEP "):
            header = dict(item.split("=") for item in line.split()[1:])
        elif line.startswith("X "):
            problems.append(line)
        elif line.startswith("S "):
            fields = dict(item.split("=") for item in line.split()[1:])
            row = {"d": int(fields["d"]), "ref": int(fields["ref"]), "n": int(fields["n"]),
                   "eq": int(fields["eq"])}
            for key in "DREC":
                row[key] = [int(v) for v in fields[key].split(",")]
            classes.setdefault(fields["cls"], []).append(row)
    return header, classes, problems


def pct(count, n):
    """Two characters: how often a line was high."""
    if count == 0:
        return " ."
    if count == n:
        return " #"
    return f"{min(99, max(1, round(100 * count / n))):2d}"


def settle(rows):
    """The first delay from which the data equals the reference in every cycle, up to the
    reference; None if it never does."""
    first = None
    for row in rows:
        if row["d"] > row["ref"]:
            break
        if row["eq"] == row["n"]:
            first = row["d"] if first is None else first
        else:
            first = None
    return first


def tables(lines, out=sys.stdout):
    header, classes, problems = parse(lines)
    if not classes:
        print("no sweep data", file=out)
        for line in problems:
            print(line, file=out)
        return
    ns = 1e6 / int(header.get("khz", 208000))
    print(f"Edge: {header.get('line', '?').upper()} going to {header.get('level', '?')}; "
          f"one step is {ns:.2f} ns. Lines are sampled about 2 steps ({2 * ns:.0f} ns) late,\n"
          f"the same for every line, so times between lines are true.", file=out)
    for name, rows in classes.items():
        total = sum(row["n"] for row in rows)
        print(f"\n== {name}: {total} cycles ==", file=out)
        print("  d    ns      n  same   D7 D6 D5 D4 D3 D2 D1 D0   "
              + " ".join(f"{c:>4}" for c in CONTROL), file=out)
        for row in rows:
            n = row["n"]
            data = " ".join(pct(row["D"][b], n) for b in range(7, -1, -1))
            ctrl = " ".join(f"  {pct(c, n)}" for c in row["C"])
            same = f"{100 * row['eq'] / n:5.1f}"
            print(f"{row['d']:3d} {row['d'] * ns:5.0f} {n:6d} {same}   {data}   {ctrl}", file=out)
        last = rows[-1]
        print("ref" + " " * 22 + " ".join(pct(last["R"][b], last["n"]) for b in range(7, -1, -1))
              + f"   (at d={last['ref']})", file=out)
        first = settle(rows)
        if first is None:
            print("The data never held steady up to the reference.", file=out)
        else:
            print(f"Data steady from d={first} ({first * ns:.0f} ns after the edge) in every "
                  f"cycle sampled.", file=out)
    for line in problems:
        print(line, file=out)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port")
    sub = ap.add_subparsers(dest="what", required=True)
    c = sub.add_parser("cmd", help="send a console command")
    c.add_argument("words", nargs="+")
    c.add_argument("--timeout", type=float, default=15)
    s = sub.add_parser("sweep", help="run a sweep and print its tables")
    s.add_argument("line", choices=["rd", "wr", "mreq", "iorq", "m1", "rfsh", "halt", "clk"])
    s.add_argument("level", type=int, choices=[0, 1])
    s.add_argument("--from", dest="start", type=int, default=6)
    s.add_argument("--to", type=int, default=120)
    s.add_argument("--step", type=int, default=2)
    s.add_argument("--ref", type=int, default=70)
    s.add_argument("--blocks", type=int, default=8)
    s.add_argument("--save", help="also write the raw lines here")
    k = sub.add_parser("soak", help="run without USB for a while, HDMI on or off")
    k.add_argument("seconds", type=int)
    k.add_argument("--hdmi", type=int, choices=[0, 1], default=1)
    k.add_argument("--prio", default="0", help="bus priority register, hex: 10 core 1, "
                   "1110 core 1 and DMA")
    k.add_argument("--fill", type=int, choices=[0, 1], default=1)
    k.add_argument("--deadline", type=int, default=24, help="the first of 8 delays")
    k.add_argument("--step", type=int, default=6, help="between the 8 delays")
    k.add_argument("--ref", type=int, default=84)
    k.add_argument("--lag", type=int, nargs=2, default=[0, 0], metavar=("OPCODE", "DISPLAY"))
    w = sub.add_parser("watch", help="arm the trace, wait for its trigger, save the dump")
    w.add_argument("file")
    w.add_argument("--mask", default="27", help="triggers, hex: 1 frame counts changed, "
                   "2 odd line, 4 restart, 8 opcode from RAM, 20 no frames, 40 opcode at --addr, "
                   "80 write to --addr, 100 read of --addr")
    w.add_argument("--addr", help="hex: the address for triggers 40 and 80, and for 80 "
                   "optionally ,byte: 4004,DF")
    w.add_argument("--now", action="store_true", help="freeze at once: no trigger wanted")
    w.add_argument("--timeout", type=float, default=600)
    t = sub.add_parser("table", help="print the tables for a saved sweep")
    t.add_argument("file")
    args = ap.parse_args()

    if args.what == "table":
        tables(open(args.file).read().split("\n"))
        return
    port = args.port or find_port()
    if args.what == "cmd":
        text = " ".join(args.words)
        if not re.fullmatch(r"[ -~]+", text):
            sys.exit("printable ASCII only")
        print("\n".join(command(port, text, args.timeout)))
        return
    if args.what == "watch":
        if not re.fullmatch(r"[0-9a-fA-F]+", args.mask):
            sys.exit("--mask is hex")
        if args.addr and not re.fullmatch(r"[0-9a-fA-F]{1,4}(,[0-9a-fA-F]{1,2})?", args.addr):
            sys.exit("--addr is hex: addr or addr,byte")
        watch(port, args.file, "0" if args.now else args.mask, args.now, args.timeout, args.addr)
        return
    if args.what == "soak":
        text = (f"soak {args.seconds} {args.hdmi} {args.prio} {args.fill} {args.deadline} "
                f"{args.ref} {args.step} {args.lag[0]} {args.lag[1]}")
        print("\n".join(soak(port, text, args.seconds + 7)))
        return
    text = (f"sweep {args.line} {args.level} {args.start} {args.to} {args.step} {args.ref} "
            f"{args.blocks}")
    steps = (args.to - args.start) // args.step + 1
    lines = command(port, text, timeout=20 + steps * args.blocks * 0.4)
    if args.save:
        with open(args.save, "w") as f:
            f.write("\n".join(lines) + "\n")
    tables(lines)


if __name__ == "__main__":
    main()
