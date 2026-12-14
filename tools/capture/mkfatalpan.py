#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read how MK CD's camera pans in a fatality (mkinputs.CAP_PAN).

MK's camera follows the fighters: in Liu Kang's fatality it pans after the loser
his uppercut sends flying, so in his capture (tools/lib/mkfatality_capture.py,
sprites in screen terms) he slides back while he stands. The floor's scroll (plane B,
line 200: the fighters' feet; its sprites move with it) per frame, from the same start
as the capture, printed where it changes.

    mkfatalpan.py NAME      (an mkfatality_capture.FATALITIES key)
        -> {frame: px, ...}: the pan since the capture's first frame
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))   # (the library: tools/lib/)
import scd
from vdp import VDPState
from inputs import ROOT, require
import mkfatality_capture as fc

LINE = 200


def floor_x(v):
    base = (v.regs[13] & 0x3F) * 0x400                   # the scroll table (mode: line by line)
    a = base + 4 * LINE + 2                              # (plane B's word)
    return (-(v.vram[a] << 8 | v.vram[a + 1])) & 0x3FF


def pan(name):
    c = scd.Core(saves=os.path.join(ROOT, 'build', 'shots', 'capture-saves'))
    c.load(require('mk_us').cue)
    fc.start(c, name=name)
    out, first, last = {}, None, None
    for t in range(fc.FATALITIES[name][3]):
        c.run(1)                                         # (frame t of the capture: run, then read)
        x = floor_x(VDPState(c.snapshot()))
        first = x if first is None else first
        if x != last:
            out[t] = x - first
            last = x
    return out


if __name__ == '__main__':
    print(pan(sys.argv[1]))
