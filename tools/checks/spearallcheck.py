#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Scorpion's spear on every fighter: each is hit, pinned in his own speared pose, pulled in and
dazed, and the fight goes on.

spearcheck.py throws at Shadow only (from 5 distances), airspearcheck.py at jumpers; this one throws
once (from GAP px) at each fighter id the game has, player 2 picked by id (duelstate --p2-id: over
the select screen's pick, so also the ones not on its grid - Thanatos, the Dark Champion, Shang
Tsung, Reptile; no --unlock, which would move Scorpion on the grid). On the rope the victim must
hold his pose from the rope's table (mkinputs.speared_frames: MK's lean back for an MK fighter,
EC_SPEARED's recoil for an EC one); pulled in, he must be dazed within DAZE_BY frames of the hit (a
wide fighter stopped short of PULL_GAP: Slash, held 60 px off by the bodies, hung on the rope ~100
frames more); and by FREE frames from the press both must be out of the throw and the hit, with no
still picture longer than STILL frames nor the sound queue grown past QUEUE bytes (the two hangs
airspearcheck.py found).

    spearallcheck.py [--disc CUE] [--only ID,...] [--shots DIR]
        (--shots: an enlarged frame of each on the rope)
"""
import argparse, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))   # (the library: tools/lib/)
import scd
import mkinputs
from inputs import ROOT

P1, P2 = 0x2E188, 0x2E330
QUEUE_END = 0x472C0           # the sound queue's write pointer (as airspearcheck.py)
QUEUE, STILL = 200, 150
GAP = 140
HIT_BY, PINNED, DAZE_BY, FREE = 50, 26, 70, 500
SCORPION_GRID, SCORPION_ID = '20', 22
W = lambda r, o: int.from_bytes(r[o:o + 2], 'big', signed=True)
U = lambda r, o: int.from_bytes(r[o:o + 2], 'big')
L = lambda r, o: int.from_bytes(r[o:o + 4], 'big')
# back, back + LP, each held 4 frames: the game skips about 1 frame in 10, and a 2-frame release
# that falls on a skipped one goes unseen (a plain punch comes out at half the starting frames)
SPEAR = (({'left'}, 4), (set(), 4), ({'left'}, 4), ({'x'}, 4))
NAMES = {2: 'Shadow', 3: 'Larcen', 4: 'R.A.X.', 5: 'Slash', 6: 'Trident', 7: 'Midknight', 8: 'Xavier',
         9: 'Blade', 10: 'Jetta', 11: 'Shang Tsung', 12: 'Liu Kang', 13: 'Kano', 14: 'Riptide',
         15: 'Ramses III', 16: 'Thanatos', 17: 'Sonya', 18: 'Johnny Cage', 19: 'Raiden', 20: 'Sub-Zero',
         21: 'Raven', 22: 'Scorpion', 23: 'Blast', 24: 'Dawson', 25: 'the Dark Champion', 26: 'Reptile'}


def expected():
    """id -> the pose the rope's table gives him (0: his own hit pose, not set by the rope)."""
    t = mkinputs.speared_frames()
    return {i: int.from_bytes(t[2 * i:2 * i + 2], 'big') for i in NAMES}


def spear(disc, tmp, vid, want, shots=None):
    """One throw at fighter id vid from GAP px -> a list of what went wrong (empty: ok)."""
    st = os.path.join(tmp, f'{vid}.state')
    subprocess.run([sys.executable, '-P', '-E', os.path.join(ROOT, 'tools', 'lib', 'duelstate.py'), '--disc', disc,
                    '--stage', '11', '--p1', SCORPION_GRID, '--p2', '0', '--p2-id', str(vid),
                    '--out', st], check=True, capture_output=True)
    c = scd.Core(saves=os.path.join(tmp, f'saves-{vid}'))
    c.load(disc)
    c.load_state(st)
    c.run(30)
    r = c.prg_ram()
    if (W(r, P1 + 0x4C), W(r, P2 + 0x4C)) != (SCORPION_ID, vid):
        return [f'the fight is id {W(r, P1 + 0x4C)} on id {W(r, P2 + 0x4C)}, not Scorpion on {vid}']
    d = W(r, P1 + 0xB2) + GAP - W(r, P2 + 0xB2)
    for o in (0xB2, 0x4E):
        c.poke_prg(P2 + o, ((W(r, P2 + o) + d) & 0xFFFF).to_bytes(2, 'big'))
    c.run(20)
    hit = x0 = pinned = daze = None
    poses, q0, grew, pf, same, worst = set(), L(c.prg_ram(), QUEUE_END), 0, None, 0, 0
    for t in range(FREE):
        acc, held = 0, set()
        for h, n in SPEAR:
            if acc <= t < acc + n:
                held = h
            acc += n
        c.buttons[0] = held
        c.run(1)
        r = c.prg_ram()
        s = W(r, P2 + 0xBE) & 0x7FFF
        if hit is None and (mkinputs.HIT_FIRST <= s <= mkinputs.HIT_LAST or s == mkinputs.ROPE_STATE):
            hit, x0 = t, W(r, P2 + 0xB2)
        if hit is not None and pinned is None:
            if abs(W(r, P2 + 0xB2) - x0) > 4:
                pinned = t - hit
            elif t - hit >= 4:
                poses.add(U(r, P2 + 0x1A))
                if shots and t - hit == 12:
                    c.shot(os.path.join(shots, f'speared_{vid:02d}_{NAMES[vid].replace(" ", "_").replace(".", "")}.png'), 3)
        if hit is not None and daze is None and s == mkinputs.DIZZY:
            daze = t
        grew = max(grew, L(r, QUEUE_END) - q0)
        fr = c.frame.tobytes()
        same = same + 1 if fr == pf else 0
        pf, worst = fr, max(worst, same)
    st1, st2 = W(r, P1 + 0xBE) & 0x7FFF, W(r, P2 + 0xBE) & 0x7FFF
    bad = []
    if hit is None or hit > HIT_BY:
        bad.append('no hit' if hit is None else f'the hit {hit} frames in')
    else:
        if pinned is not None and pinned < PINNED:
            bad.append(f'pinned only {pinned} frames')
        if want and want not in poses:
            bad.append(f'on the rope in poses {sorted(f"${p:04X}" for p in poses)}, not his ${want:04X}')
        if daze is None:
            bad.append('not dazed')
        elif daze - hit > DAZE_BY:
            bad.append(f'dazed {daze - hit} frames after the hit (held on the rope)')
    if grew > QUEUE:
        bad.append(f'the sound queue grew {grew} bytes')
    if worst > STILL:
        bad.append(f'the picture stood still {worst} frames')
    if st1 == mkinputs.SPEAR_MOVE or st2 == mkinputs.ROPE_STATE or mkinputs.HIT_FIRST <= st2 <= mkinputs.HIT_LAST:
        bad.append(f'still held {FREE} frames on (Scorpion ${st1:02X}, him ${st2:02X})')
    print(f'  {NAMES[vid]:18s} (id {vid:2d}): hit at {hit}, pinned {pinned}, pose '
          f'{"/".join(f"${p:04X}" for p in sorted(poses)) or "-"} (table ${want:04X}), dazed at {daze}, '
          f'queue +{grew}, still {worst} -> {"ok" if not bad else "FAIL"}', flush=True)
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--disc', default=os.path.join(ROOT, 'build', 'Eternal Kombat', 'Eternal Kombat.cue'))
    ap.add_argument('--only', type=lambda v: [int(x) for x in v.split(',')])
    ap.add_argument('--shots')
    a = ap.parse_args()
    if a.shots:
        os.makedirs(a.shots, exist_ok=True)
    want = expected()
    bad = []
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'build')) as tmp:
        for vid in a.only or sorted(NAMES):
            bad += [f'{NAMES[vid]}: {b}' for b in spear(a.disc, tmp, vid, want[vid], a.shots)]
    for b in bad:
        print('FAIL:', b)
    print('spearallcheck:', 'FAIL' if bad else 'ok')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
