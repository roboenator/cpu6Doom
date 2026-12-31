"""Compare one XWALLF frame at the WebCenREE MUX and the PC bridge."""

import argparse
from itertools import pairwise
import json
from pathlib import Path
import re
from statistics import median


REFERENCE = Path(__file__).resolve().parents[1] / 'wallview' / 'preview.gfx'
END_OF_RECORD = rb'(?:\r\n|\n\r|\r|\n)'


def read_trace(path, point):
    with path.open(encoding='utf-8-sig') as source:
        trace = json.load(source)
    if trace['point'] != point:
        raise ValueError(f'{path} does not contain a {point} trace')
    if trace['truncated']:
        raise ValueError(f'{path} exceeded the capture limit')
    return trace


def frame_span(wire, label):
    wall, present = REFERENCE.read_bytes().splitlines()
    pattern = re.escape(wall) + END_OF_RECORD + re.escape(present) + END_OF_RECORD
    matches = list(re.finditer(pattern, wire))
    if len(matches) != 1:
        raise ValueError(f'{label} contains {len(matches)} complete reference frames; '
                         'capture one XWALLF option 1 run')
    return slice(*matches[0].span())


def report_gaps(label, samples, per_unit, unit):
    gaps = [(right - left) / per_unit for left, right in pairwise(samples)]
    if any(gap < 0 for gap in gaps):
        raise ValueError(f'{label} timestamps run backwards')
    print(f'{label} gaps ({unit})   '
          f'min {min(gaps):.3f}, median {median(gaps):.3f}, max {max(gaps):.3f}')
    return gaps


def compare(mux, bridge):
    if not mux['cycleLocked'] or mux['stepSize'] not in (1, 100):
        raise ValueError('capture on local Cycle Locked WebCenREE with known step size')
    mux_wire = bytes(event[2] for event in mux['events'])
    mux_span = frame_span(mux_wire, 'MUX trace')
    mux_frame = mux['events'][mux_span]
    mux_time, cycles, _ = zip(*mux_frame)

    if bridge is not None:
        bridge_wire = bytearray()
        arrivals = []
        for timestamp, packet in bridge['events']:
            data = bytes.fromhex(packet)
            bridge_wire.extend(data)
            arrivals.extend([timestamp] * len(data))
        bridge_span = frame_span(bridge_wire, 'bridge trace')
        if mux_wire[mux_span] != bridge_wire[bridge_span]:
            raise ValueError('MUX and bridge frame bytes differ, including record endings')
        bridge_time = arrivals[bridge_span]

    print(f'MUX{mux["port"]} reference frame   {len(mux_frame)} bytes including record endings')
    print(f'Guest clock estimate   {mux["tickCycles"]} cycles/tick, '
          f'sampled in {mux["stepSize"]}-cycle steps')
    tick_gaps = report_gaps('MUX guest clock', cycles, mux['tickCycles'], 'ticks')
    tolerance = mux['stepSize'] / mux['tickCycles']
    near_tick = sum(abs(gap - 1) <= tolerance + 1e-9 for gap in tick_gaps)
    near_five_percent = sum(0.95 <= gap <= 1.05 for gap in tick_gaps)
    same_step = sum(gap == 0 for gap in tick_gaps)
    print(f'MUX gaps within one sample step of one tick   {near_tick}/{len(tick_gaps)}')
    print(f'MUX gaps within 5% of one tick   {near_five_percent}/{len(tick_gaps)}')
    print(f'MUX gaps in the same sample step   {same_step}/{len(tick_gaps)}')
    report_gaps('MUX host clock', mux_time, 1000, 'ms')
    mux_elapsed = (mux_time[-1] - mux_time[0]) / 1000
    print(f'MUX first-to-last byte   {mux_elapsed:.3f} ms')
    if bridge is not None:
        report_gaps('Bridge host clock', bridge_time, 1000, 'ms')
        bridge_elapsed = (bridge_time[-1] - bridge_time[0]) / 1000
        print(f'Bridge first-to-last byte   {bridge_elapsed:.3f} ms')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mux_trace', type=Path)
    parser.add_argument('bridge_trace', type=Path, nargs='?')
    args = parser.parse_args()
    try:
        mux = read_trace(args.mux_trace, 'mux')
        bridge = read_trace(args.bridge_trace, 'bridge') if args.bridge_trace else None
        compare(mux, bridge)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        parser.exit(1, f'MUX trace: {exc}\n')


if __name__ == '__main__':
    main()
