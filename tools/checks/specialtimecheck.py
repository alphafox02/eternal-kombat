#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""MK fighters' specials on MK's timing: the projectile leaving his hand, the teleport punch landing, and
each fighter free to move again when MK's is.

(mkinputs.PJ_CAST / pj_cast_end / emit_proj's $C4, TELE_STEPS and r_teleport's flight, SHADOW_STEPS.)
Measured on MK CD from the button that completes the special (2026-12-19): the projectile leaves 20-24
frames on, the thrower jumps again 52-61 frames on (Blade's cast: 25-28 and 87-89); Scorpion's teleport
punch lands 19 frames on from far back (was 36); Johnny's shadow kick, free 49 (was 61). Player 1 in a
duel with Shadow; "free" = the first frame Up held from the button changes his height, less a jump's own
start from the stance. Each MK figure within a few frames:
  - the cast ($34): his projectile out ($122, EC's 'one at a time' field, set) by MK's frame + 3, and free
    within 3 of MK's (one at a time stays EC's: no cast starts while $122 is set - and a projectile that
    misses is off the screen before he can throw again);
  - Scorpion's teleport punch from far back: the hit by frame 22;
  - Johnny's shadow kick: free within 4 of MK's 49, moving by frame 9 (MK 5); and the one it hits falls in
    his knockdown at once (2026-12-27: on Blade's dash's reaction $3E she floated off upright and fell at
    the screen's edge; mkinputs.SHADOW_RECORD) - never in $3E;
  - Scorpion's spear (2026-12-27; MK CD from the button to a jump's start, Up held: a hit 103, blocked 73,
    ducked 74 - ours were 118, 124 and 188: mkinputs.SPEAR_CUT, SPEAR_END, SPEAR_MISS_STEPS, sr_lost): it
    connects by frame 23 (MK 20, ours 26 then) and he jumps by MK's frame + 6 in all three.

    specialtimecheck.py [--disc CUE]     (run after play.py test)
"""
import argparse, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))   # (the library: tools/lib/)
import scd
from inputs import ROOT

P1, P2 = 0x2E188, 0x2E330
W = lambda r, o: int.from_bytes(r[o:o + 2], 'big', signed=True)
L = lambda r, o: int.from_bytes(r[o:o + 4], 'big')
GRID = {'scorpion': 20, 'raiden': 7, 'johnny': 19, 'subzero': 15, 'liukang': 17, 'kano': 18, 'sonya': 16}
SHADOW = 0


def taps(t, btn):
    """Taps 3 frames each, 2 apart; the last tap 2 frames, then held with the button 4: (lead, final)."""
    s = []
    for k in t[:-1]:
        s += [(k, 3), ('', 2)]
    return s + [(t[-1], 2)], [(t[-1] + '+' + btn, 4)]


# fighter: (special, presses (F toward, B away), MK's projectile out, MK's free) - MK CD, 2026-12-19
CASTS = {'liukang': ('fireball', taps('FF', 'y'), 21, 54), 'raiden': ('lightning', taps('DF', 'x'), 20, 61),
         'johnny': ('green bolt', taps('BF', 'x'), 20, 52), 'subzero': ('ice blast', taps('DF', 'x'), 21, 55),
         'kano': ('knife', ([('z', 12), ('z+B', 6), ('z', 3)], [('z+F', 6)]), 24, 56),
         'sonya': ('rings', ([('y', 5), ('', 4), ('B', 5), ('', 4)], [('y', 5)]), 21, 53)}
TELEPORT = taps('DB', 'x')
SPEAR = taps('BB', 'x')
SPEAR_FREE = {'hit': 103, 'blocked': 73, 'ducked': 74}   # MK CD: the press to his jump's start (Up held)
SHADOWKICK = taps('BF', 'a')


def keys(spec, fwd, back, extra=()):
    m = {'F': fwd, 'B': back, 'D': 'down', 'U': 'up'}
    return {m.get(k, k) for k in spec.split('+') if k} | set(extra)


def run(c, presses, fwd, back, after, up=False):
    """-> per frame from the final presses: (his height, x, $122 set, the other's health)."""
    lead, final = presses
    for k, n in lead:
        c.buttons[0] = keys(k, fwd, back); c.run(n)
    g = W(c.prg_ram(), P1 + 0x52)
    out = []
    for k, n in final + [('', after)]:
        for _ in range(n):
            c.buttons[0] = keys(k, fwd, back, ('up',) if up and k == '' else ())
            c.run(1)
            r = c.prg_ram()
            out.append((g - W(r, P1 + 0x52), W(r, P1 + 0x4E), L(r, P1 + 0x122) != 0, W(r, P2 + 0x76)))
    c.buttons[0] = set()
    return out


def free(c, snap, presses, fwd, back, after=160):
    c.restore(snap); a = run(c, presses, fwd, back, after)
    c.restore(snap); b = run(c, presses, fwd, back, after, up=True)
    return next((i + 1 for i, (x, y) in enumerate(zip(a, b)) if abs(x[0] - y[0]) > 2), None), a


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--disc', default=os.path.join(ROOT, 'build', 'Eternal Kombat', 'Eternal Kombat.cue'))
    a = ap.parse_args()
    bad = []
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'build')) as tmp:
        for who in ('liukang', 'raiden', 'johnny', 'subzero', 'kano', 'sonya', 'scorpion'):
            st = os.path.join(tmp, f'{who}.state')
            subprocess.run([sys.executable, '-P', '-E', os.path.join(ROOT, 'tools', 'lib', 'duelstate.py'), '--disc', a.disc,
                            '--p1', str(GRID[who]), '--p2', str(SHADOW), '--out', st], check=True, capture_output=True)
            c = scd.Core()
            c.load(a.disc)
            c.load_state(st)
            c.run(34)
            r = c.prg_ram()
            fwd, back = ('right', 'left') if W(r, P2 + 0x4E) > W(r, P1 + 0x4E) else ('left', 'right')
            snap = c.snapshot()
            j0 = free(c, snap, ([], []), fwd, back, 60)[0]     # a jump's own start from the stance
            if who in CASTS:
                name, presses, mk_out, mk_free = CASTS[who]
                f, tr = free(c, snap, presses, fwd, back)
                out = next((i + 1 for i, t in enumerate(tr) if t[2]), None)
                f = f - j0 if f and j0 else None
                print(f'{who} {name}: out at {out} (MK {mk_out}), free at {f} (MK {mk_free})')
                if out is None or out > mk_out + 3:
                    bad.append(f'{who}: the {name} out at {out}, MK {mk_out}')
                if f is None or abs(f - mk_free) > 3:
                    bad.append(f'{who}: free after the {name} at {f}, MK {mk_free}')
            elif who == 'scorpion':
                for case, held in (('hit', set()), ('blocked', {fwd}), ('ducked', {'down'})):
                    c.restore(snap)                  # (Shadow blocks holding away: his forward is her away)
                    c.buttons[1] = held
                    tr = run(c, SPEAR, fwd, back, 200, up=True)
                    c.buttons[1] = set()
                    jump = next((i + 1 for i, t in enumerate(tr) if t[0] > 8), None)
                    hit = next((i + 1 for i, t in enumerate(tr) if t[3] < tr[0][3]), None)
                    print(f'scorpion spear, {case}: Shadow hit at {hit}, his jump at {jump} (MK {SPEAR_FREE[case]})')
                    if case == 'hit' and (hit is None or hit > 23):
                        bad.append(f'scorpion: the spear hit at {hit} (MK 20)')
                    if case != 'hit' and hit is not None:
                        bad.append(f'scorpion: the spear {case} hit at {hit}')
                    if jump is None or jump > SPEAR_FREE[case] + 6:
                        bad.append(f'scorpion: his jump after the spear ({case}) at {jump}, MK {SPEAR_FREE[case]}')
                c.restore(snap)
                c.buttons[0] = {back}; c.run(40); c.buttons[0] = set(); c.run(20)
                tr = run(c, TELEPORT, fwd, back, 60)
                hit = next((i + 1 for i, t in enumerate(tr) if t[3] < tr[0][3]), None)
                print(f'scorpion teleport punch from far back: the hit at {hit} (MK 19, was 36)')
                if hit is None or hit > 22:
                    bad.append(f'scorpion: the teleport punch hit at {hit} (MK 19)')
            if who == 'johnny':
                c.restore(snap)
                c.buttons[0] = {back}; c.run(40); c.buttons[0] = set(); c.run(20)
                far = c.snapshot()
                f, tr = free(c, far, SHADOWKICK, fwd, back)
                c.restore(snap)                      # (from the start: from far back it falls short)
                states = []
                lead, final = SHADOWKICK
                for k, n in lead:
                    c.buttons[0] = keys(k, fwd, back); c.run(n)
                for k, n in final + [('', 60)]:
                    for _ in range(n):
                        c.buttons[0] = keys(k, fwd, back); c.run(1)
                        states.append(W(c.prg_ram(), P2 + 0xBE) & 0x7FFF)
                c.buttons[0] = set()
                print(f'johnny shadow kick: her states {sorted(set(states))} (knockdown $1C, never $3E)')
                if 0x3E in states or 0x1C not in states:
                    bad.append(f'johnny: the shadow kick\'s victim in states {sorted(set(states))}: not knocked down at once')
                f = f - j0 if f and j0 else None
                moved = next((i + 1 for i, t in enumerate(tr) if abs(t[1] - tr[0][1]) >= 3), None)
                print(f'johnny shadow kick: moving at {moved} (MK 5), free at {f} (MK 49)')
                if moved is None or moved > 9:
                    bad.append(f'johnny: the shadow kick moving at {moved}, MK 5')
                if f is None or abs(f - 49) > 4:
                    bad.append(f'johnny: free after the shadow kick at {f}, MK 49')
    for b in bad:
        print('FAIL:', b)
    print('specialtimecheck:', 'FAIL' if bad else 'ok')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
