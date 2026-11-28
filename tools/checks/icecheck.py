#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Sub-Zero's ice blast freezes, and a blocked one doesn't (as on MK CD).

In a 2-player duel (Sub-Zero player 1, Shadow player 2), Sub-Zero throws his ice blast (down,
forward + LP: EC's X) twice from the same state:
  - Shadow standing: she is frozen (EC's dazed move $1F held 40 frames or more), no damage;
  - Shadow holding back (blocking): she blocks it (EC's block, move 7) and is never frozen.
mkinputs.emit_freeze: EC calls the projectile's hit back for a blocked shot too. Then, frozen, she is
slid into (back + LK + HK), in the open and backed into the arena's end: the slide's launch ($3E)
takes her out of the freeze for good - never frozen again after it (it froze her again in the air:
in the corner she never landed and his slide waited on its hit, both held for good) - and within FREE
frames both are back to standing, the picture never still for STILL frames.

    icecheck.py [--disc CUE]
"""
import argparse, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))   # (the library: tools/lib/)
import scd
from inputs import ROOT

P1, P2 = 0x2E188, 0x2E330
SUBZERO_GRID, SHADOW_GRID = 15, 0
W = lambda r, o: int.from_bytes(r[o:o + 2], 'big')
MOVE = lambda r, p: W(r, p + 0xBE) & 0x7FFF
FREE, STILL = 600, 120


def throw(c, state, p2_held):
    """Load the duel, have player 2 hold p2_held, throw the ice blast; (frames frozen, blocked, hp lost)."""
    c.load_state(state)
    c.run(30)
    hp = W(c.prg_ram(), P2 + 0x76)
    st = {'run': 0, 'frozen': 0, 'blocked': False}

    def watch(r):
        st['run'] = st['run'] + 1 if MOVE(r, P2) == 0x1F else 0
        st['frozen'] = max(st['frozen'], st['run'])
        st['blocked'] |= MOVE(r, P2) in (0x07, 0x0C)
    c.buttons[1] = set(p2_held)
    for held, n in (({'down'}, 3), ((), 2), ({'right'}, 3), ({'x'}, 4), ((), 150)):
        c.buttons[0] = set(held)
        for _ in range(n):
            c.run(1)
            watch(c.prg_ram())
    c.buttons = [set(), set()]
    return st['frozen'], st['blocked'], hp - W(c.prg_ram(), P2 + 0x76)


def slide(c, state, cornered):
    """Freeze her (backed into the arena's end first if cornered), walk in, slide into her: (frozen when
    slid into, hit by it, frozen again after its hit, both standing at the end, longest still picture)."""
    c.load_state(state)
    c.run(30)
    if cornered:
        c.buttons[1] = {'right'}
        c.run(300)
        c.buttons[1] = set()
        for _ in range(300):                     # (in from the far side, as for the first throw)
            r = c.prg_ram()
            if W(r, P2 + 0x4E) - W(r, P1 + 0x4E) < 150:
                break
            c.buttons[0] = {'right'}
            c.run(1)
        c.buttons[0] = set()
        c.run(10)
    for held, n in (({'down'}, 3), ((), 2), ({'right'}, 3), ({'x'}, 4), ((), 40)):
        c.buttons[0] = set(held)
        c.run(n)
    slid = hit = frozen_at_hit = None
    again, prev, same, worst = False, None, 0, 0
    for f in range(FREE):
        r = c.prg_ram()
        if slid is None and W(r, P2 + 0x4E) - W(r, P1 + 0x4E) < 100:      # (the slide reaches ~110 px)
            slid = f
        c.buttons[0] = {'right'} if slid is None else ({'left', 'a', 'b'} if f - slid < 4 else set())
        before = MOVE(r, P2)
        c.run(1)
        r = c.prg_ram()
        if hit is None and MOVE(r, P2) == 0x3E:
            hit, frozen_at_hit = f, before == 0x1F
        elif hit is not None and MOVE(r, P2) == 0x1F:
            again = True
        fr = c.frame.tobytes()
        same = same + 1 if fr == prev else 0
        prev, worst = fr, max(worst, same)
    c.buttons = [set(), set()]
    r = c.prg_ram()
    return frozen_at_hit, hit is not None, again, MOVE(r, P1) == 0 and MOVE(r, P2) == 0, worst


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--disc', default=os.path.join(ROOT, 'build', 'Eternal Kombat', 'Eternal Kombat.cue'))
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        state = os.path.join(tmp, 'duel.state')
        subprocess.run([sys.executable, '-P', '-E', os.path.join(ROOT, 'tools', 'lib', 'duelstate.py'), '--disc', a.disc,
                        '--p1', str(SUBZERO_GRID), '--p2', str(SHADOW_GRID), '--out', state],
                       check=True, capture_output=True)
        c = scd.Core(saves=os.path.join(tmp, 'saves'))
        c.load(a.disc)
        frozen, blocked, lost = throw(c, state, ())
        hit_ok = frozen >= 40 and lost == 0
        print(f'standing: frozen {frozen} frames, {lost} hp lost -> {"ok" if hit_ok else "FAIL"}')
        frozen, blocked, lost = throw(c, state, {'right'})
        block_ok = blocked and frozen == 0
        print(f'blocking: blocked {blocked}, frozen {frozen} frames -> {"ok" if block_ok else "FAIL"}')
        after_ok = True
        for cornered in (False, True):
            frozen, hit, again, free, worst = slide(c, state, cornered)
            ok1 = frozen and hit and not again and free and worst < STILL
            after_ok &= ok1
            print(f'frozen{" in the corner" if cornered else ""}, then slid into: hit {hit} (frozen then {frozen}), '
                  f'frozen again after {again}, both standing after {free}, longest still picture {worst} -> '
                  f'{"ok" if ok1 else "FAIL"}')
    ok = hit_ok and block_ok and after_ok
    print('icecheck:', 'ok' if ok else 'FAIL')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
