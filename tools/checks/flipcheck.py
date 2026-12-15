#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The flip on the select screen (tools/lib/flip.py): A on Raiden's square switches him and Chin Wo.

From the main menu, a Duel (player 2 joins):
  1. player 1's cursor on Raiden's square, A: the mode byte 1, the square's icon Chin Wo's (VRAM),
     the versus screen's name CHIN WO; the fight: the flip applied, the health bar's name CHIN WO,
     player 1's code not Raiden's (and from the A on, the stage pick's list of MK fighters without him); won (player 2 kept low), the statistics, the select screen again
     (the menus loaded again: the switch sets the square for the mode): the square still Chin Wo's
  2. A again: mode 0, the icon Raiden's; the fight: back to this build's files, player 1's code
     Raiden's own (CHW.CO but the bytes it changes as it runs), the health bar's name RAIDEN
  3. player 2's A on the square switches it too; after player 1 has picked it, player 2's A doesn't;
     A on another square does nothing

    flipcheck.py [--sheet build/shots/flipcheck.png]   exits 1 on a failure
"""
import argparse, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))   # (the library: tools/lib/)
from inputs import ROOT
import flip
import scd
from disc import Disc

CUE = os.path.join(ROOT, 'build', 'Eternal Kombat', 'Eternal Kombat.cue')
MENU = os.path.join(ROOT, 'build', 'states', 'menu.state')
P1, P2 = 0x2E188, 0x2E330
HUD_NAMES = 0xB970                # SUB (RAM): the health bar's name pointers, by id - 2
FAILS = []


def ok(cond, what):
    print(f'  {"ok  " if cond else "FAIL"}  {what}', flush=True)
    if not cond:
        FAILS.append(what)


def sw(b):
    b = bytearray(b)
    b[0::2], b[1::2] = b[1::2], b[0::2]
    return bytes(b)


class Run:
    def __init__(self):
        d = Disc(CUE)
        sub = d.read_file('SUB.BIN')
        o = flip.LOADER - 0x6000
        assert sub[o:o + 2] == b'\x61\x00', 'not a flip build'
        self.mode = flip.LOADER + 2 + int.from_bytes(sub[o + 2:o + 4], 'big', signed=True) - 2
        self.chw = d.read_file('CHW.CO')
        dat = d.read_file('GAME.DAT')
        icon0 = dat[flip.ICON_DAT:flip.ICON_DAT + 0x300]          # Raiden's, the build's own
        k = dat.find(icon0, flip.ICON_DAT + 1)                    # set 0's copy (the switch's, at the end)
        assert k > 0, 'the select switch\'s sets not at GAME.DAT\'s end'
        s0 = k - flip.SET_RUNS                                     # set 0's start (its runs, then the icon)

        def runs(at):                     # a set's runs: [(address, bytes)], and where its icon starts
            out = []
            while int.from_bytes(dat[at:at + 4], 'big'):
                a, n = int.from_bytes(dat[at:at + 4], 'big'), int.from_bytes(dat[at + 4:at + 6], 'big')
                out.append((a, dat[at + 6:at + 6 + n]))
                at += 6 + n
            return out, at + 4
        r0, i0 = runs(s0)
        assert i0 == k, 'the select switch\'s set 0'
        r1, i1 = runs(k + 0x300 + 0xEA0)                          # set 1: Chin Wo's
        self.icons = (icon0, dat[i1:i1 + 0x300])
        self.runs = (r0, r1)              # (GAME.CO's name pointer, palette, home stage, Test Your Might's MK
        assert [a for a, _ in r0] == [a for a, _ in r1] and r0 != r1   #  slots; the stage pick's in SUB)
        self.c = scd.Core()
        self.c.load(CUE)
        self.shots = []

    def ram(self):
        return self.c.prg_ram()

    def runs_are(self, mode, low=True):
        """The mode's set's runs (GAME.CO's, the stage pick's mask) in RAM. low=False: not those in
        $10000-$1FFFF (the home stage, Test Your Might's slots): the select screen's own A doesn't get
        them written (seen: dropped there, the rest written), the menus' next load does (flip.py)."""
        r = self.ram()
        return all(r[a:a + len(b)] == b for a, b in self.runs[mode] if low or not 0x10000 <= a < 0x20000)

    def shot(self, tag):
        import numpy as np
        self.shots.append((tag, np.array(self.c.frame).copy()))

    def icon_is(self):
        """0 / 1: whose icon the select screen's VRAM holds on Raiden's square (None: neither)."""
        r = self.ram()
        at = (int.from_bytes(r[0x30000 + flip.TILE_BASE:0x30000 + flip.TILE_BASE + 2], 'big') + flip.ICON_TILE) * 32
        from vdp import VDPState
        v = VDPState(self.c.snapshot()).vram[at:at + 0x300]
        return next((k for k in (0, 1) if v == self.icons[k]), None)

    def hud(self, r, idx=flip.SEL_IDX):
        p = int.from_bytes(r[HUD_NAMES + 4 * idx:HUD_NAMES + 4 * idx + 4], 'big')
        return r[p:r.index(b'\0', p)]

    def to_select(self):
        c = self.c
        c.load_state(MENU)
        c.press(['start']); c.run(240); c.press(['down']); c.run(20); c.press(['start']); c.run(240)
        c.press(['start'], port=1); c.run(40)

    def on_select(self, r):
        return r[0x1FDA0:0x1FDA2] == b'\x4e\xb9' and r[0x1FDA6:0x1FDA8] == b'\x4e\x71'

    def fight(self, label):
        """Player 1 wins the match (player 2 kept low); back to the select screen. The fight's RAM."""
        c, seen, prev, same, kick, fr_ram = self.c, False, None, 0, 0, None
        W = lambda r, o: int.from_bytes(r[o:o + 2], 'big')
        for f in range(12000):
            r = self.ram()
            h1, h2 = W(r, P1 + 0x76), W(r, P2 + 0x76)
            sel = self.on_select(r)
            infight = h1 > 0 and 0 < h2 < 200 and same < 120 and not sel
            if seen and sel:
                c.buttons[0] = set()
                c.run(120); self.shot(label + ': statistics')
                c.run(300); c.press(['start']); c.run(400)
                self.shot(label + ': select again')
                return fr_ram
            if infight:
                if not seen and f > 60:
                    seen = True
                    c.run(90)
                    fr_ram = self.ram()
                    self.shot(label + ': fight')
                    continue
                c.poke_prg(P1 + 0x76, b'\x00\x68')
                if h2 > 3:
                    c.poke_prg(P2 + 0x76, b'\x00\x03')
                k = f % 24
                toward = 'right' if W(r, P2 + 0x4E) > W(r, P1 + 0x4E) else 'left'
                c.buttons[0] = {toward} if k < 12 else ({'x'} if k < 15 else set())
            elif kick:
                c.buttons[0] = {'start'} if kick > 28 else set()
                kick -= 1
            else:
                c.buttons[0] = set()
                if seen and f % 40 == 0 and same > 10:
                    kick = 30
            c.run(1)
            fb = c.frame.tobytes()
            same = same + 1 if fb == prev else 0
            prev = fb
        c.buttons[0] = set()
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--sheet', default=os.path.join(ROOT, 'build', 'shots', 'flipcheck.png'))
    a = ap.parse_args()
    R = Run()
    c, M = R.c, R.mode

    print('1. player 1 switches to Chin Wo and fights')
    R.to_select()
    ok(R.ram()[M] == 0 and R.icon_is() == 0, 'the select screen opens on Raiden (mode 0, his icon)')
    for _ in range(7):
        c.press(['right']); c.run(20)
    c.press(['a']); c.run(10)
    r = R.ram()
    R.shot('A on Raiden\'s square')
    ok(r[M] == 1 and R.icon_is() == 1, 'A: mode 1, Chin Wo\'s icon on the square')
    ok(R.runs_are(1, low=False), 'the stage pick counts Chin Wo as EC\'s from now (not from his fight on), his name, palette')
    c.press(['start']); c.run(40); c.press(['start'], port=1); c.run(200)
    R.shot('versus')
    fr = R.fight('Chin Wo')
    ok(fr is not None, 'the fight played and the select screen came back')
    if fr is not None:
        ok(fr[M + 1] == 1, 'the fight: the flip applied')
        ok(R.hud(fr) == b'CHIN WO', f'the health bar says {R.hud(fr).decode()}')
        n = sum(x != y for x, y in zip(fr[0x1B000:0x1B000 + len(R.chw)], R.chw))
        ok(n > 1000, f'player 1\'s code is not Raiden\'s ({n} bytes differ from CHW.CO)')
    r = R.ram()
    ok(r[M] == 1 and R.icon_is() == 1, 'back on the select screen: still Chin Wo\'s icon')
    ok(R.runs_are(1), 'and the menus\' load wrote his home stage and Test Your Might\'s slots (Chin Wo EC\'s)')

    print('2. A again: Raiden')
    c.press(['a']); c.run(10)
    R.shot('A again')
    ok(R.ram()[M] == 0 and R.icon_is() == 0, 'A: mode 0, Raiden\'s icon')
    ok(R.runs_are(0, low=False), 'the stage pick counts Raiden as MK\'s again, his name, palette')
    c.press(['start']); c.run(40); c.press(['start'], port=1); c.run(200)
    R.shot('versus')
    fr = R.fight('Raiden')
    ok(fr is not None, 'the fight played and the select screen came back')
    if fr is not None:
        ok(fr[M + 1] == 0, 'the fight: the flip off')
        ok(R.hud(fr) == b'RAIDEN', f'the health bar says {R.hud(fr).decode()}')
        n = sum(x != y for x, y in zip(fr[0x1B000:0x1B000 + len(R.chw)], R.chw))
        ok(n <= 32, f'player 1\'s code is Raiden\'s CHW.CO ({n} bytes differ: its data as it runs, 17 in a plain fight)')
    ok(R.icon_is() == 0, 'back on the select screen: Raiden\'s icon')
    ok(R.runs_are(0), 'and the menus\' load wrote his home stage and Test Your Might\'s slots back (Raiden MK\'s)')

    print('3. player 2; a picked square; another square')
    R.to_select()
    for _ in range(7):
        c.press(['right'], port=1); c.run(20)
    c.press(['a'], port=1); c.run(10)
    ok(R.ram()[M] == 1 and R.icon_is() == 1, 'player 2\'s A switches it')
    c.press(['a'], port=1); c.run(10)
    ok(R.ram()[M] == 0 and R.icon_is() == 0, 'and back')
    R.to_select()
    for _ in range(7):
        c.press(['right']); c.run(20)
    c.press(['start']); c.run(40)
    for _ in range(7):
        c.press(['right'], port=1); c.run(20)
    c.press(['a'], port=1); c.run(10)
    ok(R.ram()[M] == 0 and R.icon_is() == 0, 'player 1 picked Raiden: player 2\'s A on him does nothing')
    R.to_select()
    for _ in range(3):
        c.press(['right']); c.run(20)
    c.press(['a']); c.run(10)
    ok(R.ram()[M] == 0 and R.icon_is() == 0, 'A on another square does nothing')

    from PIL import Image
    ims = [Image.fromarray(x) for _, x in R.shots]
    w, h = ims[0].size
    sh = Image.new('RGB', (w * 4, h * ((len(ims) + 3) // 4)))
    for i, im in enumerate(ims):
        sh.paste(im, ((i % 4) * w, (i // 4) * h))
    os.makedirs(os.path.dirname(a.sheet), exist_ok=True)
    sh.save(a.sheet)
    print(f'sheet: {os.path.relpath(a.sheet, ROOT)}')
    print('flip: ok' if not FAILS else f'flip: {len(FAILS)} failed')
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
