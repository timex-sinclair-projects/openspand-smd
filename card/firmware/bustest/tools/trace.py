#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode a trace from the bus test's 'dump' (see bustest.h for the record).

    trace.py trace.txt                  a summary, and the records around the trigger
    trace.py trace.txt --all            every record
    trace.py trace.txt --from 100 --to 400
    trace.py --selftest

One line a read cycle:

    index  +T-states  kind  address  first  last  notes

"first" and "last" are the data bus at the two sample times after RD fell (about 260 and
395 ns unless 'arm' said otherwise). Kinds: M1 an opcode fetch, m1h a fetch while HALT is
low, rd a memory read, IN an I/O read. Notes: "late" the byte still changed between the
two samples, "INT" a fetch at 0038h, "NMI" at 0066h, "addr?" the two state machines
disagreed about the address (the trace is then not to be trusted).
"""
import argparse
import sys

HALT, MREQ, IORQ, RD, WR, RST, M1, RFSH = (1 << b for b in range(8))


def rbit(v, bits):
    return int(format(v, f"0{bits}b")[::-1], 2)


def low_addr(word):
    """A0..A15 from a sample of GPIO0..31: A0..A3 on 8..11, A15..A4 on 20..31."""
    return (word >> 8 & 0xF) | rbit(word >> 20 & 0xFFF, 12) << 4


def mid_addr(time_word):
    """A4..A11, in place, from a time word: GPIO24..31 in bits 16..23."""
    return rbit(time_word >> 16 & 0xFF, 8) << 4


class Record:
    def __init__(self, time_word, first, last):
        self.ctrl = time_word >> 24
        self.count = -time_word & 0xFFFF
        self.addr = low_addr(first)
        self.addr_last = low_addr(last)
        self.first = first & 0xFF
        self.last = last & 0xFF
        self.aligned = (self.addr & 0x0FF0) == mid_addr(time_word)
        if not self.ctrl & IORQ:
            self.kind = "IN"
        elif not self.ctrl & M1:
            self.kind = "M1" if self.ctrl & HALT else "m1h"
        elif not self.ctrl & MREQ:
            self.kind = "rd"
        else:
            self.kind = "?"
        self.cycles = 0  # system clock cycles since the record before


def load(path):
    header, records = {}, []
    for line in open(path):
        words = line.split()
        if line.startswith("DUMP"):
            header = dict(w.split("=", 1) for w in words[1:])
        elif len(words) == 3 and all(len(w) == 8 for w in words):
            try:
                records.append(Record(*(int(w, 16) for w in words)))
            except ValueError:
                pass
    for before, record in zip(records, records[1:]):
        # the counter goes down once every 3 cycles, and a record costs it 2 more
        record.cycles = 3 * ((record.count - before.count) & 0xFFFF) + 2
    return header, records


def notes(record):
    out = []
    if record.first != record.last:
        out.append("late")
    if record.kind == "M1" and record.addr == 0x0038:
        out.append("INT")
    if record.kind == "M1" and record.addr == 0x0066:
        out.append("NMI")
    if record.kind == "M1" and record.addr == 0x0000:
        out.append("RESTART")
    if record.addr != record.addr_last:
        out.append(f"then {record.addr_last:04X}")
    if not record.aligned:
        out.append("addr?")
    return " ".join(out)


def show(records, start, stop, per_t, trigger, out=sys.stdout):
    for index in range(max(start, 0), min(stop, len(records))):
        r = records[index]
        mark = " <- trigger seen" if index == trigger else ""
        print(f"{index:6d} {r.cycles / per_t:7.2f} {r.kind:3s} {r.addr:04X} {r.first:02X} "
              f"{r.last:02X} {notes(r)}{mark}", file=out)


def summary(header, records, per_t, out=sys.stdout):
    print(f"{len(records)} records. " + " ".join(f"{k}={v}" for k, v in header.items()),
          file=out)
    kinds = {}
    for r in records:
        k = kinds.setdefault(r.kind, [0, 0])
        k[0] += 1
        k[1] += r.first != r.last
    for kind, (n, late) in sorted(kinds.items()):
        print(f"  {kind:3s} {n:6d} cycles, {late} still changing at the first sample", file=out)
    bad = sum(not r.aligned for r in records)
    print(f"  {bad} records where the two state machines disagree"
          + (": don't trust this trace" if bad else ""), file=out)
    # display lines: the T-states from one interrupt to the next
    lines, since, counting = [], 0.0, False
    for index, r in enumerate(records):
        since += r.cycles / per_t
        if r.kind == "M1" and r.addr == 0x0038:
            if counting:
                lines.append((round(since), index))
            since, counting = 0.0, True
    lengths = {}
    for length, _ in lines:
        lengths[length] = lengths.get(length, 0) + 1
    print("  T-states from one INT to the next: "
          + ", ".join(f"{length} x{n}" for length, n in sorted(lengths.items())), file=out)
    usual = max(lengths, key=lengths.get) if lengths else 0
    odd = [(length, index) for length, index in lines if abs(length - usual) > 1]
    for length, index in odd[:20]:
        print(f"    {length} T-states before the INT at record {index}", file=out)


def selftest():
    def sample(addr, data):
        word = data | (addr & 0xF) << 8
        for a in range(4, 16):
            word |= (addr >> a & 1) << (35 - a)
        return word

    def time_word(addr, low_lines, count):
        ctrl = 0xFF & ~low_lines
        return ctrl << 24 | (sample(addr, 0) >> 24 & 0xFF) << 16 | (-count & 0xFFFF)

    for addr in range(0, 0x10000, 0x0123):
        assert low_addr(sample(addr, 0x5A)) == addr
        assert mid_addr(time_word(addr, 0, 0)) == addr & 0x0FF0
    r = Record(time_word(0x0038, M1 | MREQ | RD, 100), sample(0x0038, 0x0D), sample(0x0038, 0x0D))
    assert (r.kind, r.addr, r.first, r.aligned, r.count) == ("M1", 0x0038, 0x0D, True, 100)
    assert notes(r) == "INT"
    r = Record(time_word(0xC123, M1 | MREQ | RD | HALT, 5), sample(0xC123, 0), sample(0xC123, 0))
    assert r.kind == "m1h"
    r = Record(time_word(0xFEFE, IORQ | RD, 5), sample(0xFEFE, 0xFF), sample(0xFEFE, 0xBF))
    assert r.kind == "IN" and notes(r) == "late"
    r = Record(time_word(0x4010, MREQ | RD, 5), sample(0x4020, 1), sample(0x4020, 1))
    assert r.kind == "rd" and not r.aligned
    print("trace.py selftest: ok")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--from", dest="start", type=int)
    ap.add_argument("--to", type=int)
    ap.add_argument("--around", type=int, default=60, help="records each side of the trigger")
    ap.add_argument("--t-cycles", type=float, default=13125 / 207,
                    help="system clock cycles a T-state (this TS1500: 13125 / 207)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        selftest()
        return
    if not args.file:
        ap.error("a trace file, or --selftest")
    header, records = load(args.file)
    trigger = int(header.get("trigger_at", -1))
    summary(header, records, args.t_cycles)
    if args.all:
        show(records, 0, len(records), args.t_cycles, trigger)
    elif args.start is not None or args.to is not None:
        show(records, args.start or 0, len(records) if args.to is None else args.to,
             args.t_cycles, trigger)
    elif trigger >= 0:
        show(records, trigger - args.around, trigger + args.around, args.t_cycles, trigger)


if __name__ == "__main__":
    main()
