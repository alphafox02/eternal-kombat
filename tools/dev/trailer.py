#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A trailer of the built disc, cut to MK CD's Mortal Monday music (MK track 20, the menus'
song: cdaudio.menu_song): the title, the select screen, then on the song's bars - the versus
screen's fight (Scorpion's spear on MK's Courtyard), the stages' deaths and EC champions'
Vendettas on MK fighters through its groove, the fatalities, each fighter's special as the song
calls his name, the rest of the fatalities, the Pit, each once, the move's start on the cut (not
the stand before it), Test Your Might (the block breaking on a bar), the boulder landing on the
song's drop, the title again. About 85 s. Each hit lands on a beat: a cut names a window around its hit, the
loudest onset of the clip's own sound in it is found, and the cut starts that many beats before.
The game's own sound is left out; the music plays over it all.

    trailer.py record [--jobs 6]   every clip, recorded from build/Eternal Kombat with the
                                   project's recorders -> build/shots/trailer/clips/ (a clip
                                   already there is kept: delete it to record it again)
    trailer.py cut                 the clips cut together (CUTS) -> build/shots/trailer/eternal_kombat_trailer.mp4
    trailer.py sheet CLIP          a frame every half second of a clip, numbered (for choosing CUTS)

Needs ffmpeg, requirements-dev.txt and the BIOS (the emulator), and build/states/menu.state
(tools/play.py test). Takes about 15 minutes to record.
"""
import argparse, os, shutil, subprocess, sys, tempfile, wave
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))   # (the library: tools/lib/)
from inputs import ROOT

OUT = os.path.join(ROOT, 'build', 'shots', 'trailer')
CLIPS = os.path.join(OUT, 'clips')
DISC = os.path.join(ROOT, 'build', 'Eternal Kombat', 'Eternal Kombat.cue')
PY = [sys.executable, '-P']
T = lambda d, name: os.path.join(ROOT, 'tools', d, name)
W, H = 640, 448                 # 2x the Genesis' 320 x 224 (sharp pixels, and under GitHub's 10 MB for a video)
CRF = 25
FADE = 1.5                      # s: in from black, out to black

# select-grid presses (tools/lib/duelstate.py): MK's and some of EC's
MK = {'scorpion': 20, 'raiden': 7, 'subzero': 15, 'sonya': 16, 'liukang': 17, 'kano': 18, 'johnny': 19}
# a stage per showcase (stage modes, tools/lib/duelstate.py --stage)
SHOWCASE_STAGE = {'scorpion': '1D', 'raiden': '21', 'subzero': '1A', 'liukang': '20', 'johnny': '1B', 'kano': '17', 'sonya': '19'}
FATALITIES = (('scorpion', 4), ('subzero', 1), ('raiden', 5), ('kano', 6), ('johnny', 8), ('liukang', 3),
              ('sonya', 10))
STAGES = (('larcen_sudden_scorpion', '1B', 20, 1, 'sudden'),   # (the theater's ticket-booth lady)
          ('blast_overkill_subzero', '13', 15, 0, 'overkill'),  # (Blast's Huey gunship)
          ('rax_overkill_raiden', '17', 7, 2, 'overkill'),
          ('dawson_sudden_kano', '21', 18, 13, 'sudden'),
          ('jetta_sudden_scorpion', '20', 20, 8, 'sudden'),     # (the clown car)
          ('raven_sudden_sonya', '1E', 16, 0, 'sudden'),        # (the skull's fire)
          ('phantom_sudden_subzero', '1D', 15, 0, 'sudden'),    # (the panthers)
          ('xavier_overkill_scorpion', '14', 20, 6, 'overkill'),   # (the green fire)
          ('midknight_overkill_raiden', '22', 7, 5, 'overkill'))   # (down the shaft into the machine)
# EC champions' Vendettas on MK fighters: (name, winner, loser (select-grid presses), the gap for
# the input (each one's reach), stage)
VENDETTAS = (('larcen_on_kano', 1, 18, 90, '1B'),         # (Larcen's stab)
             ('dawson_on_subzero', 13, 15, 130, '14'),    # (Dawson's shotgun)
             ('riptide_on_johnny', 10, 19, 90, '1E'))     # (Riptide's kiss: an ice monster)

# The cut, in order. The music (MK track 20) runs under it from MUSIC_FROM: the title until the
# song's first hit (15.8 s into it), the select and versus screens until its drums (21.07 s), then
# bars of 4 beats (BEAT: 135.9 to the minute, measured: a beat at 21.09 s). The song: its groove,
# bars 0-15; louder from bar 16; a breakdown, bars 36-39; the drop, bar 40.
# A cut: (clip, from s, length s), or HIT(clip, window from, to, beats, lead): the clip's loudest
# onset in the window lands `lead` beats into a cut `beats` long; AT(clip, at s, beats, lead): the hit
# at a given time (the clips as recorded on 2026-12-02: re-recorded, check them with sheet).
MUSIC_FROM = 12.0
BEAT = 0.4415
B = lambda n: n * BEAT


def HIT(clip, lo, hi, beats, lead, sound=False):
    return (clip, (lo, hi, lead), B(beats), sound)


def AT(clip, t, beats, lead, sound=False):
    """HIT with the hit's time in the clip given (where its loudest onset is another sound)."""
    return (clip, (t, t, lead), B(beats), sound)


SOUND_DUCK = 0.3        # the music's volume under a cut that plays its own sound (HIT(..., sound=True))


CUTS = (('title', 0.0, 3.8), ('select', 11.0, 2.6), ('select', 20.3, 21.07 - 15.8 - 2.6),
        # bars 0-11: the versus screen's fight (the spear), the stages' deaths and EC's Vendettas on MK
        # fighters, each once
        AT('spear_scorpion', 1.59, 8, 3),
        AT('stage_larcen_sudden_scorpion', 16.53, 8, 6), AT('vendetta_larcen_on_kano', 6.86, 4, 2),
        AT('stage_rax_overkill_raiden', 7.79, 4, 2),
        AT('stage_jetta_sudden_scorpion', 15.60, 8, 1, sound=True),   # (its crash and the car's horn)
        AT('stage_xavier_overkill_scorpion', 6.78, 4, 1),
        AT('vendetta_riptide_on_johnny', 8.25, 8, 5),                 # (the kiss, the lips, the ice)
        AT('stage_midknight_overkill_raiden', 17.22, 4, 2),
        # bars 12-19 and 27-31, the fatalities from where the move starts (each one's own wait after
        # the stage darkens is left out), its blow on the second beat; Dawson's shotgun among them
        AT('fatality_scorpion', 4.53, 8, 3), AT('fatality_subzero', 10.83, 6, 2),
        AT('fatality_kano', 11.79, 6, 2), AT('fatality_raiden', 10.92, 6, 2),
        AT('vendetta_dawson_on_subzero', 5.75, 6, 1),
        # bars 20-26, the song's roll call (a name on each bar's first beat): each one's special
        AT('moves_kano', 22.88, 4, 2), AT('moves_liukang', 22.49, 4, 2), AT('moves_raiden', 22.66, 4, 2),
        AT('moves_johnny', 10.25, 4, 2), AT('moves_scorpion', 35.25, 4, 3), AT('moves_subzero', 19.16, 4, 2),
        AT('moves_sonya', 10.18, 4, 2),
        AT('fatality_johnny', 11.05, 6, 2), AT('fatality_sonya', 10.46, 6, 2),
        AT('stage_blast_overkill_subzero', 13.12, 4, 3), AT('stage_raven_sudden_sonya', 12.15, 4, 1),
        AT('fatality_liukang', 10.32, 8, 2),
        # bars 34-35, the Pit
        AT('pit_liukang', 8.37, 8, 1),
        # bars 36-39 (the song's breakdown), Test Your Might: two bars' mash, the block breaking on bar 38
        AT('tym_kano', 12.16, 14, 8),
        # the last kill: the boulder lands on the drop (bar 40)
        AT('stage_dawson_sudden_kano', 41.0, 6, 2),
        ('title', 0.0, B(8)))


def jobs():
    """(clip name, [commands]) for every clip."""
    j = [('title', [PY + [__file__, '_title', os.path.join(CLIPS, 'title.mp4')]]),
         ('select', [PY + [__file__, '_select', os.path.join(CLIPS, 'select.mp4')]])]
    for who, stage in SHOWCASE_STAGE.items():
        st = os.path.join(OUT, f'duel_{who}.state')
        j.append((f'moves_{who}', [
            PY + [T('lib', 'duelstate.py'), '--p1', str(MK[who]), '--p2', '0', '--stage', stage, '--out', st],
            PY + [T('dev', 'showcase.py'), '--fighter', who, '--state', st,
                  '--out', os.path.join(CLIPS, f'moves_{who}.mp4')]]))
    for who, p2 in FATALITIES:
        made = os.path.join(ROOT, 'build', 'shots', f'fatality_{who}_on_{p2}.mp4')
        j.append((f'fatality_{who}', [PY + [T('lib', 'mkfatalitycheck.py'), who, '--p2', str(p2), '--video'],
                                      ['mv', made, os.path.join(CLIPS, f'fatality_{who}.mp4')],
                                      ['rm', '-f', made[:-4] + '.png']]))
    for name, stage, loser, winner, kind in STAGES:
        j.append((f'stage_{name}', [PY + [T('dev', 'stagevideo.py'), stage, str(loser), str(winner), kind,
                                          '--tail', '900', '--out', os.path.join(CLIPS, f'stage_{name}.mp4')]]))
    for name, winner, loser, gap, stage in VENDETTAS:
        st = os.path.join(OUT, f'vendetta_{name}.state')      # (its own duel, made fresh: on its stage)
        j.append((f'vendetta_{name}', [['rm', '-f', st],
                                       PY + [T('lib', 'vendettacheck.py'), str(winner), str(loser), '--keep-block',
                                             '--gap', str(gap), '--stage', stage, '--state', st, '--frames', '1800',
                                             '--video', os.path.join(CLIPS, f'vendetta_{name}.mp4')]]))
    sp = os.path.join(OUT, 'duel_spear.state')
    j.append(('spear_scorpion', [PY + [T('lib', 'duelstate.py'), '--p1', str(MK['scorpion']), '--p2', str(MK['subzero']),
                                       '--mk-stage', 'courtyard', '--out', sp],
                                 PY + [__file__, '_spear', os.path.join(CLIPS, 'spear_scorpion.mp4')]]))
    j.append(('tym_kano', [PY + [__file__, '_tym', os.path.join(CLIPS, 'tym_kano.mp4')]]))
    pit = os.path.join(OUT, 'duel_pit.state')
    j.append(('pit_liukang', [PY + [T('lib', 'duelstate.py'), '--p1', str(MK['liukang']), '--p2', '2',
                                    '--stage', '1F', '--out', pit],
                              PY + [T('dev', 'pitvideo.py'), '--state', pit,
                                    '--out', os.path.join(CLIPS, 'pit_liukang.mp4')]]))
    return j


def run_job(job):
    name, cmds = job
    if os.path.exists(os.path.join(CLIPS, name + '.mp4')):
        return f'kept     {name}'
    log = os.path.join(OUT, 'logs', name + '.log')
    with open(log, 'w') as f:
        for cmd in cmds:
            if subprocess.run(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT).returncode:
                return f'FAILED   {name} ({log})'
    ok = os.path.exists(os.path.join(CLIPS, name + '.mp4'))
    return f'{"recorded" if ok else "FAILED  "} {name}' + ('' if ok else f' ({log})')


def recorder(out):
    from scd import Core
    from finishvideo import Rec
    c = Core(audio=True, saves=os.path.join(OUT, 'saves'))
    c.load(DISC)
    c.load_state(os.path.join(ROOT, 'build', 'states', 'menu.state'))
    c.run(1)
    c.audio.clear()
    return c, Rec(c, out)


def title(out):
    """The title screen as the game shows it, 8 s."""
    c, r = recorder(out)
    r.run(8 * 60)
    r.close()


def select(out):
    """Title -> main menu -> Duel -> the select screen: player 2 joins, player 1's cursor runs
    along the grid to Scorpion, player 2's to Sub-Zero, both pick, the versus screen."""
    c, r = recorder(out)

    def press(button, port=0, after=20):
        c.buttons[port] = {button}
        r.tick(3)
        c.buttons[port] = set()
        r.tick(after)
    press('start', after=240)
    press('down')
    press('start', after=240)
    press('start', port=1, after=40)
    for _ in range(MK['scorpion']):
        press('right', after=12)
    press('start', after=40)
    for _ in range(MK['subzero']):
        press('right', port=1, after=12)
    press('start', port=1, after=300)
    r.close()


def spear(out):
    """Scorpion spears Sub-Zero on MK's Courtyard (from MK's FIGHT!): walked in to ~150 px, back, back
    + X, the rope, GET OVER HERE, the pull and daze, an uppercut."""
    from scd import Core
    from finishvideo import Rec
    P1, P2 = 0x2E188, 0x2E330
    c = Core(audio=True, saves=os.path.join(OUT, 'saves'))
    c.load(DISC)
    c.load_state(os.path.join(OUT, 'duel_spear.state'))
    c.run(1)
    c.audio.clear()
    r = Rec(c, out)
    r.run(40)
    X = lambda o: int.from_bytes(c.prg_ram()[o + 0x4E:o + 0x50], 'big', signed=True)
    for _ in range(120):
        if abs(X(P2) - X(P1)) <= 150:
            break
        r.run(1, held=('right',))
    r.run(20)
    for b, n in ((('left',), 3), ((), 2), (('left',), 3), (('x',), 4), ((), 110), (('down', 'x'), 6), ((), 70)):
        r.run(n, held=b)
    r.close()


TYM_STRIKE = 440        # the strike's frame in Test Your Might (its block breaks ~20 frames on)


def tym(out):
    """Kano's Contest to his third win (tools/checks/contestcheck.py), then Test Your Might: a steady
    mash (the meter hovering), a hard one from frame 370 (it fills), the strike at TYM_STRIKE."""
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'checks'))
    import contestcheck, tym as T_
    from finishvideo import Rec
    st = os.path.join(OUT, 'won3.state')

    def won(c, f):
        if int.from_bytes(c.prg_ram()[0x31C04:0x31C06], 'big') == 3:
            c.save_state(st)
            raise StopIteration
    try:
        contestcheck.contest(MK['kano'], 7, 90000, on_frame=won)
    except StopIteration:
        pass
    T_.files()
    V = T_.code.labels['vars']
    from scd import Core
    c = Core(audio=True, saves=os.path.join(OUT, 'saves'))
    c.load(DISC)
    c.load_state(st, check=False)            # (made just now on this disc; TYM's hook has STATS.CO's entry changed)
    c.run(1)
    c.audio.clear()
    r = Rec(c, out)
    started, struck = False, 0
    for _ in range(60 * 16):
        m = c.prg_ram()
        now = m[0x3400A:0x3400C] == b'\x60\x00'
        L = int.from_bytes(m[V:V + 2], 'big') if now else 0
        started = started or (now and L == 1)
        b = ()
        if started and not struck:
            if L >= TYM_STRIKE:
                b, struck = ('start',), 1
            elif L >= 60:
                cyc = [('a',), ('a',)] + [()] * 4 + [('c',), ('c',)] + [()] * 4 if L < 370 else \
                    [('a',), ('a',), (), (), ('c',), ('c',), (), ()]
                b = cyc[L % len(cyc)]
        elif struck == 1:
            b, struck = ('start',), 2
        r.run(1, held=b)
    r.close()


def hit_time(clip, lo, hi):
    """The loudest onset (10 ms steps) of the clip's own sound between lo and hi s."""
    import numpy as np
    if hi - lo < 0.03:
        return lo
    p = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{lo:.3f}', '-t', f'{hi - lo:.3f}', '-i', os.path.join(CLIPS, clip + '.mp4'),
                        '-vn', '-ac', '1', '-ar', '44100', '-f', 's16le', '-'], capture_output=True, check=True)
    a = np.frombuffer(p.stdout, '<i2').astype(np.float32)
    n = len(a) // 441
    if n < 3:
        return lo
    e = np.sqrt((a[:n * 441].reshape(n, 441) ** 2).mean(1))
    on = np.diff(np.log(e + 1.0))
    return lo + (int(np.argmax(on)) + 1) * 0.01


def placed():
    """CUTS with each hit placed: [(clip, from, length)]."""
    out = []
    for clip, start, dur, *snd in CUTS:
        if isinstance(start, tuple):
            lo, hi, lead = start
            t = hit_time(clip, lo, hi)
            start = t - B(lead)
            if start < 0:
                print(f'  {clip}: its hit at {t:.2f} s is {-start:.2f} s too early for {lead} beats before it: from 0')
                start = 0.0
        out.append((clip, start, dur, bool(snd and snd[0])))
    return out


def cut():
    """CUTS over the music, from black and back to black."""
    import cdaudio
    if not CUTS:
        sys.exit('no CUTS yet: record, then choose them (trailer.py sheet CLIP)')
    from inputs import scan
    found, _, _ = scan()
    song = cdaudio.menu_song(found['mk_us'].cue)
    cuts = placed()
    total = sum(c[2] for c in cuts)
    tmp = tempfile.mkdtemp(dir=os.path.join(ROOT, 'build', 'tmp'))
    wav = os.path.join(tmp, 'song.wav')
    with wave.open(wav, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(44100)
        a = int(MUSIC_FROM * 44100) * 4
        w.writeframes(song[a:a + int((total + 1) * 44100) * 4])
    ins, parts = [], []
    sounds, at = [], 0.0                       # (input, where in the trailer, how long): their own sound
    for i, (clip, start, dur, snd) in enumerate(cuts):
        if snd:
            sounds.append((i, at, dur))
        at += dur
        ins += ['-ss', f'{start:.3f}', '-t', f'{dur:.3f}', '-i', os.path.join(CLIPS, clip + '.mp4')]
        parts.append(f'[{i}:v]fps=60,scale={W}:{H}:flags=neighbor,setsar=1,settb=1/60,setpts=PTS-STARTPTS[v{i}]')
    n = len(cuts)
    graph = ';'.join(parts) + ';' + ''.join(f'[v{i}]' for i in range(n)) + f'concat=n={n}:v=1:a=0[cat];' \
        f'[cat]fade=t=in:d={FADE},fade=t=out:st={total - FADE:.3f}:d={FADE}[v];' \
        f'[{n}:a]atrim=0:{total:.3f},volume=0.89,afade=t=in:d=0.5,afade=t=out:st={total - FADE * 1.5:.3f}:d={FADE * 1.5}' + \
        ''.join(f",volume='if(between(t,{t0:.3f},{t0 + d:.3f}),{SOUND_DUCK},1)':eval=frame" for _, t0, d in sounds) + \
        ('[mus];' + ''.join(f'[{i}:a]aresample=44100,asetpts=PTS-STARTPTS,adelay={int(t0 * 1000)}|{int(t0 * 1000)}[s{i}];'
                            for i, t0, _ in sounds) +
         '[mus]' + ''.join(f'[s{i}]' for i, _, _ in sounds) + f'amix=inputs={len(sounds) + 1}:normalize=0:duration=first[a]'
         if sounds else '[a]')
    out = os.path.join(OUT, 'eternal_kombat_trailer.mp4')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error'] + ins + ['-i', wav, '-filter_complex', graph,
                    '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-preset', 'slow', '-crf', str(CRF), '-tune', 'animation',
                    '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', out],
                   check=True)
    shutil.rmtree(tmp)
    print(f'{os.path.relpath(out, ROOT)}: {total:.1f} s, {os.path.getsize(out) / 1e6:.1f} MB')


def sheet(clip):
    """Every half second of a clip, numbered with its time -> build/shots/trailer/sheet_<clip>.png."""
    path = os.path.join(CLIPS, clip + '.mp4')
    out = os.path.join(OUT, f'sheet_{clip}.png')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', path, '-vf',
                    "fps=2,scale=320:224,drawtext=text='%{pts\\:hms}':x=4:y=4:fontcolor=yellow:fontsize=18:"
                    "box=1:boxcolor=black,tile=6x8", '-frames:v', '1', out], check=True)
    print(os.path.relpath(out, ROOT))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', choices=('record', 'cut', 'sheet', '_title', '_select', '_spear', '_tym'))
    ap.add_argument('arg', nargs='?')
    ap.add_argument('--jobs', type=int, default=6)
    a = ap.parse_args()
    if a.what == '_title':
        return title(a.arg)
    if a.what == '_select':
        return select(a.arg)
    if a.what == '_spear':
        return spear(a.arg)
    if a.what == '_tym':
        return tym(a.arg)
    if a.what == 'sheet':
        return sheet(a.arg)
    if a.what == 'cut':
        return cut()
    os.makedirs(os.path.join(OUT, 'logs'), exist_ok=True)
    os.makedirs(CLIPS, exist_ok=True)
    with ThreadPoolExecutor(a.jobs) as ex:
        for line in ex.map(run_job, jobs()):
            print(line, flush=True)


if __name__ == '__main__':
    main()
