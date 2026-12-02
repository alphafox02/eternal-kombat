#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The menus' music: EC's song, then MK's Mortal Monday music, round again, never the MK cues.

The menus' track (19) holds EC's song, then MK's (cdaudio.MENU_SONG_TRACK); EC repeats it with the
BIOS. The fight cues (FINISH HIM's music, the fatalities', the announcer) followed them on that
track once, and a menu left running played on into them (random MK announcer lines); they are the
disc's track 2 now (cdaudio.CUE_DISC_TRACK). Each 3 s of sound every 10 s is matched (normalised
cross-correlation) against EC's song (the EC disc's track 19), MK's track 20 and the built disc's
cue track:
  - the title, left 4 min 55 s (it hands over to EC's intro video at 5:00, inside MK's song): EC's
    song first, then MK's (0.9+, 10 windows or more);
  - Controller Setup (no such timeout), left 7 min: EC's song, MK's, then EC's again;
  - nothing like the cues in either (under 0.5).

    menumusiccheck.py [--disc CUE]     (after play.py test has made build/states/menu.state)
"""
import argparse, glob, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))   # (the library: tools/lib/)
import numpy as np
from scipy.signal import fftconvolve, decimate
import scd, cdaudio
from disc import parse_cue, RAW
from inputs import ROOT

SECONDS = 295
SETUP_SECONDS = 420
R = 44100 / 4


def mono(x):
    return decimate(x.reshape(-1, 2).mean(1).astype(float), 4)


def ncc(src, q):
    q = (q - q.mean()) / (q.std() + 1e-9)
    c = fftconvolve(src, q[::-1], 'valid')
    e = np.sqrt(np.maximum(fftconvolve(src ** 2, np.ones(len(q)), 'valid'), 1e-9))
    n = c / e / np.sqrt(len(q))
    n[e < 0.2 * np.median(e)] = 0                  # (not the sources' silences)
    k = int(np.argmax(n))
    return float(n[k]), k / R


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--disc', default=os.path.join(ROOT, 'build', 'Eternal Kombat', 'Eternal Kombat.cue'))
    a = ap.parse_args()
    track = lambda cue, n: {t.number: t for t in parse_cue(cue)}[n].file
    ec_cue = glob.glob(os.path.join(ROOT, 'roms', 'ec_us', '*', '*.cue'))[0]
    mk_cue = glob.glob(os.path.join(ROOT, 'roms', 'mk_us', '*', '*.cue'))[0]
    ec = np.fromfile(track(ec_cue, 19), np.int16)
    song = np.frombuffer(cdaudio.menu_song(mk_cue), np.int16)
    cues = np.fromfile(track(a.disc, cdaudio.CUE_DISC_TRACK), np.int16)
    src = {'EC': mono(ec), 'MK': mono(song), 'cues': mono(cues)}

    def listen(c, seconds):
        """-> [(t, 'EC' / 'MK' / '?' / 'silent', score, where)], the best match with the cues"""
        c.audio.clear()
        c.run(seconds * 60)
        A = mono(np.frombuffer(b''.join(c.audio), np.int16))
        seq, worst_cue = [], 0.0
        for t in range(0, seconds - 3, 10):
            q = A[int(t * R):int((t + 3) * R)]
            if q.std() < 50:
                seq.append((t, 'silent', 0, 0))
                continue
            m = {k: ncc(v, q) for k, v in src.items()}
            worst_cue = max(worst_cue, m['cues'][0])
            k = max(('EC', 'MK'), key=lambda k: m[k][0])
            seq.append((t, k if m[k][0] >= 0.9 else '?', m[k][0], m[k][1]))
        print(' '.join(f'{t}:{k}@{at:.0f}' for t, k, _, at in seq))
        return seq, worst_cue

    bad = []
    c = scd.Core(audio=True)
    c.load(a.disc)
    c.load_state(os.path.join(ROOT, 'build', 'states', 'menu.state'))
    c.run(1)
    seq, worst_cue = listen(c, SECONDS)
    mk_at = [i for i, s in enumerate(seq) if s[1] == 'MK']
    print(f'title: EC first: {seq[0][1] == "EC"}; MK\'s song: {len(mk_at)} windows; best match with the cues {worst_cue:.2f}')
    if not (seq[0][1] == 'EC' and len(mk_at) >= 10 and worst_cue < 0.5):
        bad.append('the title')

    c = scd.Core(audio=True)
    c.load(a.disc)
    c.load_state(os.path.join(ROOT, 'build', 'states', 'menu.state'))
    c.run(30)
    c.press(['start'])
    c.run(240)                                    # the main menu
    for _ in range(4):
        c.press(['down'])
        c.run(20)
    c.press(['start'])                            # Controller Setup
    c.run(60)
    seq, worst_cue = listen(c, SETUP_SECONDS)
    order = [k for _, k, _, _ in seq if k in ('EC', 'MK')]
    runs = [k for i, k in enumerate(order) if i == 0 or order[i - 1] != k]
    print(f'Controller Setup: {" -> ".join(runs)}; best match with the cues {worst_cue:.2f}')
    if runs[:3] != ['EC', 'MK', 'EC'] or worst_cue >= 0.5:
        bad.append('Controller Setup')
    print('menumusiccheck:', 'FAIL (' + ', '.join(bad) + ')' if bad else 'ok')
    sys.exit(1 if bad else 0)

if __name__ == '__main__':
    main()
