#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""EC's restored stages (mkstages.RESTORED: Chin Wo's, the Senator's) in a fight, and their finishers.

For each: a Duel on it (duelstate --ec-stage), its card and music word as EC's; then its Overkill and
Sudden Death (tools/dev/stageaudit.py's deciding round, at a spot where each plays) on Shadow and on an MK
loser, to the round's end without a still picture of 20 s. Also Kano's Sudden Death on Riptide's ship
($1C: RIP2.OD loads over player 1's art; his flight's poses crashed the main CPU - mkinputs.emit_kd_drive).
And Chin Wo's Overkill on Shadow, every frame: no sprite drawn from tile 0 (EC's own striped box for two
frames where its flash starts, at 293-294 / 298-299 from spot 490 - mkstages' satfix leaves them out).

    restoredstagecheck.py [--losers shadow,kano]
"""
import argparse, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))   # (the library: tools/lib/)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'dev'))
from inputs import ROOT
import stageaudit as S

# stage -> {finisher type: (spot, side)} (found with stageaudit's search; Chin Wo's windows are narrow)
SPOTS = {'chinwo': {1: (480, 50), 2: (550, 50)}, 'senator': {1: (340, -50), 2: (220, -50)}, 0x1C: {2: (40, 50)}}
CARD = {'chinwo': b'STONE MONKEY TEMPLE', 'senator': b'WASHINGTON DC'}
TRACK = {'chinwo': 4, 'senator': 24}
BOX = ('chinwo', 'shadow', 490, 50, 330)  # stage, loser, spot, side, frames: where EC's striped box showed


def tile0(disc, tmp):
    """[(frame, x, y)] of on-screen sprites drawn from tile 0 (not at x 0: a mask) in BOX's finisher."""
    import scd
    from vdp import VDPState
    stage, who, spot, side, frames = BOX
    c = scd.Core()
    c.load(disc)
    c.load_state(S.duel(disc, stage, S.LOSERS[who], tmp))
    S.setup(c, spot, side)
    hits = []
    for f in range(frames):
        c.run(1)
        for s in VDPState(c.snapshot()).sprites():
            if s['tile'] == 0 and -32 < s['y'] < 224 and -32 < s['x'] < 320 and s['x'] != -128:
                hits.append((f, s['x'], s['y']))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--disc', default=os.path.join(ROOT, 'build', 'Eternal Kombat', 'Eternal Kombat.cue'))
    ap.add_argument('--losers', default='shadow,kano')
    a = ap.parse_args()
    import scd, mkstages
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        for stage, spots in SPOTS.items():
            losers = a.losers.split(',') if stage in CARD else ['kano']
            for who in losers:
                st = S.duel(a.disc, stage, S.LOSERS[who], tmp)
                name = S.tag(stage)
                if stage in CARD and who == losers[0]:
                    c = scd.Core()
                    c.load(a.disc)
                    c.load_state(st)
                    r = c.prg_ram()
                    card = int.from_bytes(r[mkstages.CARDS + 4 * (mkstages.MODE - 0x11):][:4], 'big')
                    ids = [int.from_bytes(r[mkstages.MUSIC_IDS + 2 * i:][:2], 'big') for i in range(18)]
                    track = int.from_bytes(r[mkstages.MUSIC_TRACKS + 2 * ids.index(mkstages.MODE):][:2], 'big')
                    ok = r[card + 3:card + 3 + len(CARD[stage])] == CARD[stage] and track == TRACK[stage]
                    print(f'{"ok  " if ok else "FAIL"} {name}: card {r[card + 3:card + 3 + len(CARD[stage])].decode("latin-1")!r}'
                          f', music track {track}', flush=True)
                    if not ok:
                        bad.append(f'{name} card/music')
                for fin, (spot, side) in sorted(spots.items()):
                    got, pics, still, _ = S.run_case(a.disc, st, spot, side)
                    ok = got == fin and still < S.FREEZE
                    print(f'{"ok  " if ok else "FAIL"} {name} {who:7s} {("", "Overkill", "Sudden Death")[fin]}: finisher {got}, '
                          f'longest still picture {still} frames', flush=True)
                    if not ok:
                        bad.append(f'{name} {who} {fin}')
        hits = tile0(a.disc, tmp)
        print(f'{"FAIL" if hits else "ok  "} {S.tag(BOX[0])} {BOX[1]:7s} Overkill: sprites from tile 0 {len(hits)} '
              f'{hits[:4]}', flush=True)
        if hits:
            bad.append('the striped box')
    print('restored stages:', 'FAILED (' + ', '.join(bad) + ')' if bad else 'ok')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
