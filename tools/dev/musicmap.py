#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The music map: what the CD plays at every musical moment of the game, found by its sound.

Each scenario is played on the built disc with the sound recorded; every 3 s of it is matched
(normalised cross-correlation, 5.5 kHz mono) against each of the disc's audio tracks and named by
that track's content (the first bytes' SHA-1, so a track renumbered or moved is the same name), with
where in the track it is. Scenarios:
  - boot: a cold boot, 240 s (the BIOS, the backup-RAM warning, EC's intro films - their sound the data
    track's, '?' - and the title);
  - title: the menu state, 40 s; select: into the 2-player select screen, 20 s;
  - fight_<mode>: a duel on each EC stage mode ($11-$22, Shadow against Larcen) and each MK stage
    (Scorpion against Shadow), 12 s from the fight's start;
  - fatal_<who>: each MK fatality (tools/lib/mkfatalitycheck.py on Shadow), 15 s from the input's
    last tap, and its timing: s to the fatality music (music_start) and frames to the winner's frame
    ($1A) first changing;
  - pit: the Pit's fall (tools/dev/pitvideo.py: Scorpion uppercuts Shadow off the bridge);
  - contest: Kano's Contest to his third win, then Test Your Might, all of it.
The map (JSON) also keeps each recording's loudness every 0.1 s, so sound no track names (the intro
films', streamed from the data track) is compared too. --compare names every scenario whose sequence
of tracks differs, whose windows sit more than 0.5 s apart in their track (not the Contest's: its
fights run as the CPU plays them), or - with no track named - whose sound isn't alike (each 10 s
against the other within 6 s: correlation 0.9+); and lists the fatality timings side by side.

    musicmap.py [--disc CUE] [--only boot,fatal] --out MAP.json
    musicmap.py --compare OLD.json NEW.json
"""
import argparse, glob, hashlib, json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'checks'))
import numpy as np
from scipy.signal import decimate, fftconvolve
import scd
from disc import parse_cue
from inputs import ROOT

R = 44100 // 8                   # Hz, the matching rate
WIN = 3                          # s
P1, P2 = 0x2E188, 0x2E330
W = lambda r, a: int.from_bytes(r[a:a + 2], 'big')
SHADOW, LARCEN, SCORPION, KANO_GRID = 0, 1, 20, 18
FIGHT_MODES = [f'{m:X}' for m in range(0x11, 0x23)]


def mono(pcm):
    x = np.frombuffer(pcm, np.int16).reshape(-1, 2).mean(1).astype(np.float32)
    return decimate(decimate(x, 4), 2).astype(np.float32)


class Tracks:
    """The disc's audio tracks, each named by its content, with its FFT for matching WIN s of sound."""
    def __init__(self, cue):
        self.t = []
        n = WIN * R
        for t in parse_cue(cue):
            if t.mode != 'AUDIO':
                continue
            with open(t.file, 'rb') as f:
                name = hashlib.sha1(f.read(1 << 22)).hexdigest()[:10]
            a = mono(np.fromfile(t.file, np.int16).tobytes())
            size = 1 << int(np.ceil(np.log2(len(a) + n)))
            e = np.concatenate([[0], np.cumsum(a.astype(np.float64) ** 2)])
            self.t.append(dict(number=t.number, name=name, fft=np.fft.rfft(a, size).astype(np.complex64), size=size,
                               energy=(e[n:] - e[:-n]).astype(np.float32), len=len(a)))

    def match(self, q):
        """-> (name, track number, s into the track, score), or 'silent'. (Music that repeats itself
        can match a repeat elsewhere in its track: stage $17's, every 9.3 s.)"""
        if q.std() < 30:
            return ('silent', 0, 0.0, 0.0)
        q = (q - q.mean()) / q.std()
        best = (0.0, None, 0)
        for t in self.t:
            if t['len'] < len(q):
                continue
            c = np.fft.irfft(t['fft'] * np.conj(np.fft.rfft(q, t['size'])), t['size'])[:len(t['energy'])]
            e = np.sqrt(np.maximum(t['energy'], 1e-9))
            v = c / e / np.sqrt(len(q))
            v[t['energy'] < 0.05 * np.median(t['energy'][t['energy'] > 0] if (t['energy'] > 0).any() else 1)] = 0
            k = int(np.argmax(v))
            if v[k] > best[0]:
                best = (float(v[k]), t, k)
        s, t, k = best
        if t is None or s < 0.6:
            return ('?', 0, 0.0, round(s, 2))
        return (t['name'], t['number'], round(k / R, 1), round(s, 2))


def music_start(tracks, pcm, ws):
    """s from the recording's start to the fatality music: the track and offset its later windows agree on
    (rec time t is the track's t + d), then the first 0.05 s step from which 0.5 s of the recording matches
    the track there (FINISH HIM's music, from elsewhere on the track, doesn't)."""
    from collections import Counter
    named = [(w[2], round(w[3] - w[0])) for w in ws if w[1] not in ('silent', '?')]
    if not named:
        return None
    (number, d), _ = Counter(named).most_common(1)[0]
    t = next(t for t in tracks.t if t['number'] == number)
    src = np.fft.irfft(t['fft'], t['size'])[:t['len']]
    a = mono(pcm)
    n = int(0.5 * R)
    for k in range(0, int(8 / 0.05)):
        s0 = int(k * 0.05 * R)
        q = a[s0:s0 + n]
        if len(q) < n or q.std() < 30:
            continue
        lo = int((k * 0.05 + d - 1.5) * R)
        ref = src[max(lo, 0):lo + n + 3 * R]
        if len(ref) < n:
            continue
        qn = (q - q.mean()) / q.std()
        c = fftconvolve(ref - ref.mean(), qn[::-1], 'valid')
        e = np.sqrt(np.maximum(fftconvolve(ref ** 2, np.ones(n), 'valid'), 0)) + 1e-9
        if (c / e / np.sqrt(n)).max() > 0.8:
            return round(k * 0.05, 2)
    return None


def windows(tracks, pcm, step=WIN):
    a = mono(pcm)
    return [[t] + list(tracks.match(a[int(t * R):int((t + WIN) * R)])) for t in range(0, int(len(a) / R) - WIN + 1, step)]


def core(disc):
    c = scd.Core(audio=True, saves=os.path.join(ROOT, 'build', 'shots', 'map-saves'))
    c.load(disc)
    return c


def heard(c, frames):
    c.audio.clear()
    c.run(frames)
    return b''.join(c.audio)


def duel(disc, tmp, args):
    st = os.path.join(tmp, 'duel.state')
    subprocess.run([sys.executable, '-P', '-E', os.path.join(ROOT, 'tools', 'lib', 'duelstate.py'), '--disc', disc,
                    '--out', st] + args, check=True, capture_output=True)
    return st


def fatal(disc, who):
    """mkfatalitycheck's duel and input, every frame logged: (sound from the last tap, frames to the move)."""
    import mkfatalitycheck
    log, cores = [], []
    run, init = scd.Core.run, scd.Core.__init__

    def init_audio(self, *a, **k):
        k['audio'] = True
        init(self, *a, **k)
        cores.append(self)

    def logged(self, n=1):
        for _ in range(n):
            run(self, 1)
            if self is cores[-1]:
                log.append((bool(self.buttons[0]), W(self.prg_ram(), P1 + 0x1A), len(self.audio)))   # (his frame)
    scd.Core.__init__, scd.Core.run = init_audio, logged
    try:
        sys.argv = ['mkfatalitycheck.py', who, '--p2', str(SHADOW), '--frames', '900']
        try:
            mkfatalitycheck.main()
        except SystemExit:
            pass
    finally:
        scd.Core.__init__, scd.Core.run = init, run
    c = cores[-1]
    last = max(i for i, (b, _, _) in enumerate(log) if b)          # the input's last frame held
    pose = log[last][1]
    move = next((i - last for i in range(last + 1, len(log)) if log[i][1] != pose), None)
    start = len(b''.join(c.audio[:log[last][2]]))
    return b''.join(c.audio)[start:start + 15 * 44100 * 4], move


def scenarios(disc, only):
    tmp = tempfile.mkdtemp(dir=os.path.join(ROOT, 'build', 'tmp'))
    want = lambda n: not only or any(n.startswith(o) for o in only)
    if want('boot'):
        # a cold boot (empty backup RAM), as tools/checks/scenarios/01_boot.txt: the BIOS, the backup-RAM
        # warning (A), Start: the title; left alone, EC's intro films (their sound the data track's: '?')
        c = scd.Core(audio=True, saves=os.path.join(tmp, 'cold-saves'))
        c.load(disc)
        c.audio.clear()
        c.run(1800); c.press(['a']); c.run(180); c.press(['start'])
        c.run(240 * 60 - 1984)
        yield 'boot', b''.join(c.audio), {}
    menu = os.path.join(ROOT, 'build', 'states', 'menu.state')
    if want('title'):
        c = core(disc)
        c.load_state(menu)
        yield 'title', heard(c, 40 * 60), {}
    if want('select'):
        c = core(disc)
        c.load_state(menu)
        c.press(['start']); c.run(240); c.press(['down']); c.run(20); c.press(['start'])
        yield 'select', heard(c, 20 * 60), {}
    fights = [(f'fight_{m}', ['--p1', str(SHADOW), '--p2', str(LARCEN), '--stage', m]) for m in FIGHT_MODES] + \
        [(f'fight_{k}', ['--p1', str(SCORPION), '--p2', str(SHADOW), '--mk-stage', k])
         for k in ('courtyard', 'gates', 'shrine', 'throne', 'lair', 'pit')]
    for name, args in fights:
        if want(name):
            c = core(disc)
            c.load_state(duel(disc, tmp, args))
            yield name, heard(c, 12 * 60), {}
    import mkfatalitycheck
    for who in sorted(mkfatalitycheck.INPUTS):
        if want(f'fatal_{who}'):
            for f in glob.glob(os.path.join(ROOT, 'build', 'states', 'checks', f'fatal_{who}_*.state')):
                os.remove(f)                       # (made from this disc's menu)
            pcm, move = fatal(disc, who)
            yield f'fatal_{who}', pcm, {'move_frames': move}
    if want('pit'):                             # the Pit's fall (its sound and announcer: the cues, by disc time)
        st = duel(disc, tmp, ['--p1', str(SCORPION), '--p2', str(SHADOW), '--stage', '1F'])
        mp4 = os.path.join(tmp, 'pit.mp4')
        subprocess.run([sys.executable, '-P', '-E', os.path.join(ROOT, 'tools', 'dev', 'pitvideo.py'), '--state', st,
                        '--out', mp4], check=True, capture_output=True)
        pcm = subprocess.run(['ffmpeg', '-v', 'error', '-i', mp4, '-vn', '-ac', '2', '-ar', '44100', '-f', 's16le', '-'],
                             capture_output=True, check=True).stdout
        yield 'pit', pcm, {}
    if want('contest'):
        import contestcheck
        st = os.path.join(tmp, 'won3.state')
        rec = []
        init = scd.Core.__init__

        def init_audio(self, *a, **k):
            k['audio'] = True
            init(self, *a, **k)
            rec.append(self)

        def won(c, f):
            if W(c.prg_ram(), 0x31C04) == 3:
                c.save_state(st)
                raise StopIteration
        scd.Core.__init__ = init_audio
        try:
            contestcheck.contest(KANO_GRID, 7, 90000, on_frame=won)
        except StopIteration:
            pass
        finally:
            scd.Core.__init__ = init
        pcm = b''.join(rec[-1].audio)
        c = core(disc)
        c.load_state(st, check=False)           # (made just now on this disc; TYM's hook has STATS.CO's entry changed)
        c.run(1)
        pcm += heard(c, 40 * 60)
        yield 'contest', pcm, {}


def envelope(pcm):
    """The loudness every 0.1 s (dB, rounded): a fingerprint of all the sound, the films' too."""
    a = np.frombuffer(pcm, np.int16).reshape(-1, 2).astype(np.float32).mean(1)
    a = a[:len(a) // 4410 * 4410].reshape(-1, 4410)
    return [int(v) for v in np.round(20 * np.log10(np.sqrt((a ** 2).mean(1)) + 1))]


def env_match(ea, eb, chunk=100, slack=60):
    """Each 10 s of ea against eb within 6 s of the same time: (worst chunk's correlation, its time s,
    the largest lag s). Quiet chunks are skipped."""
    ea, eb = np.array(ea, float), np.array(eb, float)
    worst, at, lag = 1.0, None, 0
    for i in range(0, len(ea) - chunk + 1, chunk):
        x = ea[i:i + chunk]
        if x.std() < 2:
            continue
        best = (-1.0, 0)
        for k in range(max(0, i - slack), min(len(eb) - chunk, i + slack) + 1):
            y = eb[k:k + chunk]
            if y.std() < 1e-6:
                continue
            best = max(best, (float(np.corrcoef(x, y)[0, 1]), k - i))
        if best[0] < worst:
            worst, at = best[0], i / 10
        lag = max(lag, abs(best[1]))
    return round(worst, 2), at, lag / 10


def compare(old, new):
    a, b = json.load(open(old)), json.load(open(new))
    runs = lambda ws: [w[1] for i, w in enumerate(ws) if w[1] not in ('silent', '?') and (i == 0 or ws[i - 1][1] != w[1])]
    bad = 0
    for name in a:
        if name not in b:
            print(f'{name}: not in {new}')
            bad += 1
            continue
        wa, wb = a[name]['windows'], b[name]['windows']
        ra, rb = runs(wa), runs(wb)
        ok = ra == rb
        extra = ''
        if 'move_frames' in a[name]:            # (a fatality's sound moves on purpose)
            extra = (f"  move {a[name]['move_frames']} -> {b[name]['move_frames']} frames; "
                     f"music {a[name]['music_s']} -> {b[name]['music_s']} s")
        elif ra:
            # where in its track each window is, old against new (the same moment, the same track)
            shift = [wy[3] - wx[3] for wx, wy in zip(wa, wb) if wx[1] == wy[1] and wx[1] not in ('silent', '?')]
            worst = max((abs(d) for d in shift), default=0.0)
            extra = f'  in the track {min(shift, default=0):+.1f} to {max(shift, default=0):+.1f} s'
            ok = ok and (worst <= 0.5 or name == 'contest')     # (the Contest's fights run as the CPU plays)
        elif 'env' in a[name] and 'env' in b[name]:   # no track to name (the intro films): the sound itself
            r, at, lag = env_match(a[name]['env'], b[name]['env'])
            extra = f'  sound alike {r} (worst at {at} s; lags up to {lag} s)'
            ok = ok and r >= 0.9
        bad += not ok
        print(f'{name}: {"same" if ok else "DIFFERENT"} ({len(ra)} pieces){extra}')
        if not ok:
            print(f'    old {ra}\n    new {rb}')
    print('music map:', 'the same everywhere' if not bad else f'{bad} scenario(s) differ')
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--disc', default=os.path.join(ROOT, 'build', 'Eternal Kombat', 'Eternal Kombat.cue'))
    ap.add_argument('--only', default='')
    ap.add_argument('--out')
    ap.add_argument('--compare', nargs=2)
    a = ap.parse_args()
    if a.compare:
        sys.exit(1 if compare(*a.compare) else 0)
    tracks = Tracks(a.disc)
    out = {}
    if a.out and os.path.exists(a.out):
        out = json.load(open(a.out))
    for name, pcm, extra in scenarios(a.disc, [o for o in a.only.split(',') if o]):
        ws = windows(tracks, pcm)
        if 'move_frames' in extra:
            extra['music_s'] = music_start(tracks, pcm, ws)
        out[name] = dict(windows=ws, env=envelope(pcm), **extra)
        seq = ' '.join(f'{w[0]}:{w[2] or w[1]}@{w[3]:.0f}' for w in ws if w[1] != 'silent')
        print(f'{name}: {seq}' + (f"  (music {extra['music_s']} s, move {extra['move_frames']} frames)" if extra else ''), flush=True)
        if a.out:
            json.dump(out, open(a.out, 'w'), indent=0)


if __name__ == '__main__':
    main()
