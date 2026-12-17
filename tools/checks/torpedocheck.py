#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Raiden's torpedo (back, back, forward) as MK's: the flight, and the roll back when it connects.

From a 2-player duel, Raiden against Shadow (player 2 standing still; --as-p2: Raiden player 2,
facing the other way). After the taps he must
  - show MK's crouch, spring, dive and head-first flight (mkinputs.TORP_STEPS' frames), flying
    6-8 px a frame (MK ~7.5);
  - hit Shadow (her health drops) and fly no more than 12 px on after it;
  - then show MK's roll back, step by step (mkinputs.TORP_TUMBLE: each tumble step's frame, in
    order, then his stance), each step at its height over the floor (his ground y, $B6) within 2 px
    and along from where it connected at its x within 2 px (TORP_TUMBLE x SCALE, his way round:
    away from her; no nearer the screen's edge than EC lets him, TORP_EDGE), facing her all the way;
  - knock her back and down no more than 110 px (MK's Sub-Zero ~60: Blade's dash flung her ~150, and
    with her at the screen's edge he had no room to roll back);
  - be on the floor again as the move ends, within 72 frames of the hit (MK: 47; EC's slow frames
    while the camera scrolls), as far back as MK's (149 px x SCALE, within 3; the edge as above).
--mirror: Raiden against Raiden (the roll's places are kept a player each).

    torpedocheck.py [--as-p2] [--mirror] [--disc CUE]   (after play.py test has made build/states/menu.state)
"""
import argparse, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))   # (the library: tools/lib/)
import scd
from inputs import ROOT

P1, P2 = 0x2E188, 0x2E330
W = lambda r, o: int.from_bytes(r[o:o + 2], 'big', signed=True)
U = lambda r, o: int.from_bytes(r[o:o + 2], 'big')
RAIDEN, SHADOW = 7, 0
DASH = 0x35
CAMERA_X = 0x2B070             # the screen's left edge in stage x (mkinputs.CAMERA_X)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--disc', default=os.path.join(ROOT, 'build', 'Eternal Kombat', 'Eternal Kombat.cue'))
    ap.add_argument('--as-p2', action='store_true')
    ap.add_argument('--mirror', action='store_true')
    a = ap.parse_args()
    import mkinputs, patches, scorpion_full as sf
    shift = (patches.RAIDEN.sheet_base - 0x40) << 8
    fr = lambda f: f + shift
    port = 1 if a.as_p2 else 0
    me, her = (P1, P2) if port == 0 else (P2, P1)
    other = RAIDEN if a.mirror else SHADOW
    pair = (RAIDEN, other) if port == 0 else (other, RAIDEN)
    flight = [fr(f) for _, _, f, _, _ in mkinputs.TORP_STEPS[:4]]
    tumble = []                  # (frame, x, height) a run of steps on one frame: its last step's place
    for k, _, x, h in mkinputs.TORP_TUMBLE:
        if tumble and tumble[-1][0] == fr(mkinputs.TORP_SLOTS[k]):
            tumble.pop()
        tumble.append((fr(mkinputs.TORP_SLOTS[k]), round(x * sf.SCALE), round(h * sf.SCALE)))
    bad = []
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'build')) as tmp:
        st = os.path.join(tmp, 'duel.state')
        subprocess.run([sys.executable, '-P', '-E', os.path.join(ROOT, 'tools', 'lib', 'duelstate.py'), '--disc', a.disc,
                        '--p1', str(pair[0]), '--p2', str(pair[1]), '--stage', '11', '--out', st],   # (one stage: the taps
                       check=True, capture_output=True)                                           #  meet EC's recogniser the same way)
        c = scd.Core(saves=os.path.join(tmp, 'saves'))
        c.load(a.disc)
        c.load_state(st)
        c.run(30)
        r = c.prg_ram()
        way = 1 if W(r, me + 0x4E) < W(r, her + 0x4E) else -1        # toward her, in x
        floor = W(r, me + 0xB6)
        back, fwd = ('left', 'right') if way == 1 else ('right', 'left')
        steps = [(back, 4), ('', 2), (back, 4), ('', 2), (fwd, 4), ('', 150)]   # (4-frame taps: eitherpunchcheck.duel)
        log, f = [], 0
        for held, n in steps:
            for _ in range(n):
                c.buttons[port] = {held} - {''}
                c.run(1)
                f += 1
                r = c.prg_ram()
                log.append((f, W(r, me + 0xBE) & 0x7FFF, U(r, me + 0x1A), W(r, me + 0x4E), W(r, me + 0xB6),
                            W(r, her + 0x76), bool(r[me + 0x20] & 8), W(r, CAMERA_X), W(r, her + 0x4E)))
        c.buttons[port] = set()
    dash = [e for e in log if e[1] == DASH]
    if not dash:
        print('torpedocheck: FAIL no torpedo (move $35)')
        sys.exit(1)
    seen = []
    for e in dash:
        if not seen or seen[-1] != e[2]:
            seen.append(e[2])
    print(f'player {port + 1}{" (mirror)" if a.mirror else ""}: frames {" ".join(f"{v:04X}" for v in seen)}')
    if seen[:4] != flight:
        bad.append(f'the flight showed {[hex(v) for v in seen[:4]]}, expected {[hex(v) for v in flight]}')
    fly = [(f, x) for f, mv, fr_, x, *_ in dash if fr_ == flight[3]]
    hit = next((e[0] for e in log if e[5] < log[0][5]), None)
    before = [(f, way * x) for f, x in fly if hit is None or f < hit]
    speed = (before[-1][1] - before[0][1]) / (before[-1][0] - before[0][0]) if len(before) > 1 else 0
    print(f'  flight {speed:.1f} px a frame; her health dropped at frame {hit}')
    if not 6 <= speed <= 8:
        bad.append(f'flew {speed:.1f} px a frame (MK ~7.5)')
    if hit is None:
        print('torpedocheck: FAIL ' + '; '.join(bad + ['it never hit her']))
        sys.exit(1)
    xh = next(x for f, mv, fr_, x, *_ in log if f == hit)
    x0 = None
    on = max((way * x - way * xh for f, x in fly if f >= hit), default=0)
    if on > 12:
        bad.append(f'flew {on} px on after the hit')
    # the roll: each tumble step's frame in order, then the stance
    after = [e for e in dash if e[0] > hit]
    order = []
    for e in after:
        if e[2] != flight[3] and (not order or order[-1][0] != e[2]):
            order.append((e[2], e))
    want = [t[0] for t in tumble]
    want_seq = [w for i, w in enumerate(want) if i == 0 or want[i - 1] != w]
    got_seq = [o[0] for o in order]
    if got_seq != want_seq:
        bad.append(f'the roll showed {[hex(v) for v in got_seq]}, expected {[hex(v) for v in want_seq]}')
    else:
        edge = mkinputs.TORP_EDGE
        place = lambda x, cam: min(max(x, cam + edge), cam + 320 - edge)   # (EC keeps both on the screen)
        for i, ((frame, e), (wf, wx, wh)) in enumerate(zip(order, tumble)):
            # its place is set on EC's next tick after its frame (as its picture comes: emit_torpedo), the
            # tick the next step's frame is set
            k0 = after.index(e)
            rows = []
            k = k0
            while k < len(after) and after[k][2] == frame:
                rows.append(after[k])
                k += 1
            q = after[after.index(order[i + 1][1])] if i + 1 < len(order) else after[min(k0 + 3, len(after) - 1)]
            h = floor - q[4]
            if x0 is None:
                x0 = q[3] - way * wx       # where it connected (emit_torpedo keeps it), from the first step
            kq = after.index(q)
            cams = {after[j][7] for j in range(max(0, kq - 2), kq + 1)}   # (the camera may scroll that tick)
            want_x = min((place(x0 + way * wx, cam) for cam in cams), key=lambda v: abs(q[3] - v))
            if abs(h - wh) > 2 or abs(q[3] - want_x) > 2:
                bad.append(f'roll step {i} ({frame:04X}): {h} px up, at x {q[3]}; expected {wh}, {want_x} '
                           f'({wx} px along{"" if want_x == x0 + way * wx else ", at the screen edge"})')
            if any(q_[6] != (way == -1) for q_ in rows):
                bad.append(f'roll step {i}: facing away from her')
        print(f'  roll: {len(order)} steps; connected at x {xh}, the roll from x {x0}')
    end = next((e for e in log if e[0] > hit and e[1] != DASH), None)
    if end is None or end[0] - hit > 72:      # (MK 47: EC's slow frames as the camera scrolls, ~10 more)
        bad.append(f'the move went on {None if end is None else end[0] - hit} frames after the hit')
    else:
        last = [e for e in log if e[0] < end[0]][-1]
        back_px = None if x0 is None else way * (x0 - end[3])
        print(f'  the move over {end[0] - hit} frames after the hit, {back_px} px back from where it connected, '
              f'{floor - end[4]} px up')
        if end[4] != floor or last[4] != floor:
            bad.append(f'not on the floor as the move ended ({floor - end[4]} px up)')
        want_end = None if x0 is None else place(x0 - way * round(149 * sf.SCALE), last[7])
        if want_end is None or abs(end[3] - want_end) > 3:
            bad.append(f'{back_px} px back from where it connected (MK: {round(149 * sf.SCALE)}; at x {end[3]}, '
                       f'expected {want_end})')
    push = way * (log[-1][8] - log[0][8])
    print(f'  she was knocked {push} px back (MK ~60)')
    if not 20 <= push <= 110:             # (TORP_REACTION's knockdown: Blade's dash flung her ~150, to the edge)
        bad.append(f'she was knocked {push} px back (MK ~60)')
    print('torpedocheck:', 'FAIL ' + '; '.join(bad) if bad else 'ok')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
