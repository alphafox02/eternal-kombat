#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The flip on the select screen (tools/lib/flip.py): A on Raiden's square switches him and Chin Wo, A on
Scorpion's him and the Senator, each on its own.

From the main menu, a Duel (player 2 joins):
  1. player 1's A on Raiden's square: mode 1, the square's icon Chin Wo's (VRAM), his name, palette and
     the MK slots (the stage pick's, Test Your Might's) for the mode; A on Scorpion's: mode 3, the Senator's
     icon too. Player 1 picks Chin Wo; the fight: mode 3 applied, the health bar's name CHIN WO, player 1's
     code not Raiden's; won (player 2 kept low), the statistics, the select screen again (the menus loaded
     again: the switch sets both squares for the mode): still both switched
  2. A on Raiden's square: mode 2 (Raiden's icon, the Senator's still); player 1 picks the Senator: his
     name on the health bar, his code not Scorpion's
  3. A on Scorpion's square: mode 0; player 1 picks Raiden: the fight back to this build's files, player
     1's code Raiden's own (CHW.CO but the bytes it changes as it runs), the health bar's name RAIDEN
  4. player 2's A on the squares switches them too; after player 1 has picked one, player 2's A on it
     doesn't; A on another square does nothing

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
CHW, SEN = flip.SQUARES           # Raiden's square (Chin Wo), Scorpion's (the Senator)
CELL = {CHW: 7, SEN: 20}          # presses right from the first cell to their squares (a locked cell skipped)
FAILS = []


def ok(cond, what):
    print(f'  {"ok  " if cond else "FAIL"}  {what}', flush=True)
    if not cond:
        FAILS.append(what)


class Run:
    def __init__(self):
        d = Disc(CUE)
        sub = d.read_file('SUB.BIN')
        o = flip.LOADER - 0x6000
        assert sub[o:o + 2] == b'\x61\x00', 'not a flip build'
        self.mode = flip.LOADER + 2 + int.from_bytes(sub[o + 2:o + 4], 'big', signed=True) - 2
        self.co = {q: d.read_file(q.co) for q in flip.SQUARES}
        co, dat = d.read_file('GAME.CO'), d.read_file('GAME.DAT')
        self.menu = co[0x21800 - 0x14000:0x21900 - 0x14000]   # (on_select)
        # the switch's sets (flip.select_switch: the modes' runs, then each square's off, on, art), found
        # by mode 0's first run (Test Your Might's MK slots, this build's own; the stage pick's next)
        t = flip.TYM_MASK
        m0 = t.to_bytes(4, 'big') + b'\0\4' + co[t - 0x14000:t - 0x14000 + 4]
        k = dat.find(m0, 0x3C000)
        assert k > 0 and dat.find(m0, k + 1) < 0, 'the select switch\'s sets not at GAME.DAT\'s end'
        at = flip.SEL_INIT[0] - 0x14000 + 2
        self.org = int.from_bytes(co[at:at + 4], 'big')      # the block's start (init, its first code)
        self.dat, self.shown = dat, k - 2                       # ('shown': the byte before the modes' runs)
        self.art = {}

        def runs(at):                     # a set's runs: [(address, bytes)], and where it ends
            out = []
            while int.from_bytes(dat[at:at + 4], 'big'):
                a, n = int.from_bytes(dat[at:at + 4], 'big'), int.from_bytes(dat[at + 4:at + 6], 'big')
                out.append((a, dat[at + 6:at + 6 + n]))
                at += 6 + n
            return out, at + 4
        self.modes = []
        for _ in range(1 << len(flip.SQUARES)):
            r, k = runs(k)
            self.modes.append(r)
        self.sq, self.icons = {}, {}
        for q in flip.SQUARES:
            off, k = runs(k)
            on, k = runs(k)
            self.sq[q] = (off, on)
            self.icons[q] = (dat[flip.icon_dat(q):flip.icon_dat(q) + flip.ICON], dat[k:k + flip.ICON])
            self.art[q] = k
            k += flip.ICON + flip.PORT
            assert [a for a, _ in off] == [a for a, _ in on] and off != on
        self.c = scd.Core()
        self.c.load(CUE)
        self.shots = []

    def ram(self):
        return self.c.prg_ram()

    def memory(self):
        """PRG-RAM and word RAM ($00000-$BFFFF), big-endian (word RAM follows PRG-RAM in the core's state)."""
        st = self.c.snapshot()
        b = bytearray(st[scd.Core.STATE_PRGRAM:scd.Core.STATE_PRGRAM + 0xC0000])
        b[0::2], b[1::2] = b[1::2], b[0::2]
        return bytes(b)

    def block_ok(self, mode):
        """GAME.DAT in RAM as the mode has it: the switch's block whole to its end (nothing of the menus'
        over it), each switched square's icon and portrait swapped with his (flip.select_switch)."""
        want = bytearray(self.dat)
        want[self.shown] = mode
        for q in flip.SQUARES:
            if mode & q.bit:
                for live, n in ((flip.icon_dat(q), flip.ICON), (flip.port_dat(q), flip.PORT)):
                    a = self.art[q] + (0 if n == flip.ICON else flip.ICON)
                    want[live:live + n], want[a:a + n] = self.dat[a:a + n], self.dat[live:live + n]
        m = self.memory()
        lo = flip.DAT_RAM
        spans = [(self.org - lo, len(want))] + [(w, w + n) for q in flip.SQUARES for w, n in
                                                ((flip.icon_dat(q), flip.ICON), (flip.port_dat(q), flip.PORT))]
        return all(m[lo + a:lo + b] == want[a:b] for a, b in spans)

    def runs_are(self, mode, low=True):
        """The mode's runs (GAME.CO's names, palettes, home stages, Test Your Might's MK slots; the stage
        pick's in SUB) in RAM. low=False: not those in $10000-$1FFFF (the home stages, Test Your Might's
        slots): the select screen's own A doesn't get them written (seen: dropped there, the rest
        written), the menus' next load does (flip.py)."""
        r = self.ram()
        want = self.modes[mode] + [x for q in flip.SQUARES for x in self.sq[q][bool(mode & q.bit)]]
        return all(r[a:a + len(b)] == b for a, b in want if low or not 0x10000 <= a < 0x20000)

    def shot(self, tag):
        import numpy as np
        self.shots.append((tag, np.array(self.c.frame).copy()))

    def icon_is(self, q):
        """0 / 1: whose icon the select screen's VRAM holds on q's square (None: neither)."""
        r = self.ram()
        at = (int.from_bytes(r[0x30000 + flip.TILE_BASE:0x30000 + flip.TILE_BASE + 2], 'big') + flip.icon_tile(q)) * 32
        from vdp import VDPState
        v = VDPState(self.c.snapshot()).vram[at:at + flip.ICON]
        return next((k for k in (0, 1) if v == self.icons[q][k]), None)

    def is_mode(self, mode):
        return self.ram()[self.mode] == mode and all(self.icon_is(q) == bool(mode & q.bit) for q in flip.SQUARES)

    def hud(self, r, q):
        p = int.from_bytes(r[HUD_NAMES + 4 * q.idx:HUD_NAMES + 4 * q.idx + 4], 'big')
        return r[p:r.index(b'\0', p)]

    def to_select(self):
        c = self.c
        c.load_state(MENU)
        c.press(['start']); c.run(240); c.press(['down']); c.run(20); c.press(['start']); c.run(240)
        c.press(['start'], port=1); c.run(40)
        self.cell = [0, 0]

    def move(self, q, port=0):
        """The player's cursor to q's square (right through the cells, left back)."""
        n = CELL[q] - self.cell[port]
        for _ in range(abs(n)):
            self.c.press(['right' if n > 0 else 'left'], port=port); self.c.run(20)
        self.cell[port] = CELL[q]

    def on_select(self, r):
        """The menus' GAME.CO in RAM: the select hook, and GAME.CO's bytes where player 2's module loads for a
        fight ($21800: the Senator's module, short, leaves the hook at $1FDA0 as it was)."""
        return r[0x1FDA0:0x1FDA2] == b'\x4e\xb9' and r[0x1FDA6:0x1FDA8] == b'\x4e\x71' and r[0x21800:0x21900] == self.menu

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
                hit = ('x', 'a', 'b')[f // 24 % 3]          # (the Senator's X doesn't reach: each attack in turn)
                c.buttons[0] = {toward} if k < 12 else ({hit} if k < 15 else set())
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

    def pick_and_fight(self, q, label, mode):
        """Player 1 picks q's square, player 2 his; the fight. Its RAM (None: it didn't play out)."""
        c = self.c
        c.press(['start']); c.run(40); c.press(['start'], port=1); c.run(200)
        self.shot(label + ': versus')
        ok(self.block_ok(mode), f'on the versus screen GAME.DAT\'s end in RAM is whole (the switch\'s block to '
                                f'${flip.DAT_RAM + len(self.dat):X}), the icons and portraits the mode\'s')
        fr = self.fight(label)
        ok(fr is not None, 'the fight played and the select screen came back')
        if fr is not None:
            ok(fr[self.mode + 1] == mode, f'the fight: mode {fr[self.mode + 1]} applied')
        return fr

    def code_differs(self, fr, q):
        return sum(x != y for x, y in zip(fr[0x1B000:0x1B000 + len(self.co[q])], self.co[q]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--sheet', default=os.path.join(ROOT, 'build', 'shots', 'flipcheck.png'))
    a = ap.parse_args()
    R = Run()
    c = R.c

    print('1. player 1 switches both squares and fights as Chin Wo')
    R.to_select()
    ok(R.is_mode(0), 'the select screen opens on Raiden and Scorpion (mode 0, their icons)')
    R.move(CHW)
    c.press(['a']); c.run(10)
    R.shot('A on Raiden\'s square')
    ok(R.is_mode(1), 'A: mode 1, Chin Wo\'s icon on the square')
    ok(R.runs_are(1, low=False), 'the stage pick counts Chin Wo as EC\'s from now (not from his fight on), his name, palette')
    R.move(SEN)
    c.press(['a']); c.run(10)
    R.shot('A on Scorpion\'s square')
    ok(R.is_mode(3), 'A on Scorpion\'s: mode 3, the Senator\'s icon too')
    ok(R.runs_are(3, low=False), 'the stage pick counts both as EC\'s, their names, palettes')
    R.move(CHW)
    fr = R.pick_and_fight(CHW, 'Chin Wo', 3)
    if fr is not None:
        ok(R.hud(fr, CHW) == b'CHIN WO', f'the health bar says {R.hud(fr, CHW).decode()}')
        n = R.code_differs(fr, CHW)
        ok(n > 1000, f'player 1\'s code is not Raiden\'s ({n} bytes differ from CHW.CO)')
    ok(R.is_mode(3), 'back on the select screen: both still switched')
    ok(R.runs_are(3), 'and the menus\' load wrote their home stages and Test Your Might\'s slots (both EC\'s)')

    print('2. A on Raiden\'s square again; the Senator\'s fight')
    c.press(['a']); c.run(10)
    R.shot('A again')
    ok(R.is_mode(2), 'A: mode 2, Raiden\'s icon, the Senator\'s still')
    ok(R.runs_are(2, low=False), 'the stage pick counts Raiden as MK\'s again, his name, palette')
    R.move(SEN)
    fr = R.pick_and_fight(SEN, 'the Senator', 2)
    if fr is not None:
        name = R.hud(fr, SEN)
        ok(name not in (b'', b'SCORPION'), f'the health bar says {name.decode()}')
        n = R.code_differs(fr, SEN)
        ok(n > 1000, f'player 1\'s code is not Scorpion\'s ({n} bytes differ from SEN.CO)')
    ok(R.is_mode(2), 'back on the select screen: the Senator still')
    ok(R.runs_are(2), 'and the menus\' load wrote the mode\'s home stages and Test Your Might\'s slots')

    print('3. A on Scorpion\'s square: mode 0; Raiden\'s fight')
    c.press(['a']); c.run(10)
    R.shot('A on Scorpion\'s again')
    ok(R.is_mode(0), 'A: mode 0, both MK fighters\' icons')
    ok(R.runs_are(0, low=False), 'the stage pick counts both as MK\'s again, their names, palettes')
    R.move(CHW)
    fr = R.pick_and_fight(CHW, 'Raiden', 0)
    if fr is not None:
        ok(R.hud(fr, CHW) == b'RAIDEN', f'the health bar says {R.hud(fr, CHW).decode()}')
        n = R.code_differs(fr, CHW)
        ok(n <= 32, f'player 1\'s code is Raiden\'s CHW.CO ({n} bytes differ: its data as it runs, 17 in a plain fight)')
    ok(R.is_mode(0), 'back on the select screen: Raiden\'s and Scorpion\'s icons')
    ok(R.runs_are(0), 'and the menus\' load wrote their home stages and Test Your Might\'s slots back (both MK\'s)')

    print('4. player 2; a picked square; another square')
    R.to_select()
    R.move(CHW, port=1)
    c.press(['a'], port=1); c.run(10)
    ok(R.is_mode(1), 'player 2\'s A on Raiden\'s square switches it')
    R.move(SEN, port=1)
    c.press(['a'], port=1); c.run(10)
    ok(R.is_mode(3), 'and on Scorpion\'s')
    c.press(['a'], port=1); c.run(10)
    R.move(CHW, port=1)
    c.press(['a'], port=1); c.run(10)
    ok(R.is_mode(0), 'and both back')
    R.to_select()
    R.move(SEN)
    c.press(['start']); c.run(40)
    R.move(SEN, port=1)
    c.press(['a'], port=1); c.run(10)
    ok(R.is_mode(0), 'player 1 picked Scorpion: player 2\'s A on him does nothing')
    R.move(CHW, port=1)
    c.press(['a'], port=1); c.run(10)
    ok(R.is_mode(1), 'but on Raiden\'s square it switches')
    R.to_select()
    for _ in range(3):
        c.press(['right']); c.run(20)
    c.press(['a']); c.run(10)
    ok(R.is_mode(0), 'A on another square does nothing')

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
