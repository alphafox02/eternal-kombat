#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""MK CD's own Test Your Might, as the reference for ours.

MK CD (RJC.PRG, sub-CPU PRG-RAM; RJC.PRG loads at $30000):
- when: after a won one-player match the count $8F3E goes up; at $8F44 (3, set at
  $31860) it is cleared and Test Your Might runs ($3364C, bsr'd at $319A2). Two
  players: every $8F46 (5) matches, both at once ($319E4).
- the block: $8F40 (-1 at the start: the first is 0) goes up at each entry, 0-4: wood,
  stone, steel, ruby, diamond (table $34324, $2C bytes each: palette, art, name, prize
  text, prize in BCD, the meter needed as $A5 - the word at +$1C). Not broken: $8F40
  goes back one ($33A64), the same block next time.
- the meter: a byte per player ($78A42 player 1, $78A43 player 2; 4 at the start),
  3 off a frame ($33BDE); the expected button ($78A70 per player: bit 5 or 6, A or C,
  turn about) adds 24 less the pad's count at +$C (faster presses add more), up to $7F.
  Start strikes ($33C26); ~20 frames on, the meter >= $A5 - need breaks it ($33B22).
- time: ($257 - the frame count $8E00) / 60 on the screen, about 10 s.

    mktymref.py state    # build/states/mk_tym_1p.state: Kano's first Test Your Might (wood),
                         # its first frame (3 won matches from mk_select.state)
    mktymref.py video    # build/shots/tym/mk_tym_break.mp4 (A, C mashed, Start: broken) and
                         # mk_tym_fail.mp4 (nothing pressed: time up), with sound
"""
import os, subprocess, sys, tempfile
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))   # (the library: tools/lib/)
from inputs import ROOT, require
import scd

STATES = os.path.join(ROOT, 'build', 'states')
STATE = os.path.join(STATES, 'mk_tym_1p.state')
OUT = os.path.join(ROOT, 'build', 'shots', 'tym')
P1_HP, P2_HP = 0x7D6C4, 0x7D7CA   # full 119
LEVEL = 0x8F40                    # the block, 0-4 (-1 before the first)
METER = 0x78A42                   # player 1's meter byte (player 2's next)
STATUS = 0x78A62                  # player 1's state byte (bit 7 struck, bit 0 broken)
BROKEN = 0x78A74                  # set when a block breaks


def core(audio=False):
    c = scd.Core(audio=audio, saves=os.path.join(ROOT, 'build', 'shots', 'capture-saves'))
    c.load(require('mk_us').cue)
    return c


def make_state():
    c = core()
    W = lambda a: int.from_bytes(c.prg_ram()[a:a + 2], 'big')
    c.load_state(os.path.join(STATES, 'mk_select.state'))
    c.run(10)
    c.press(['start'])
    c.run(5 + 1200)                          # the ladder screen
    c.press(['start'])
    c.run(10)
    c.press(['a'])                           # Kano (the cursor's start)
    c.run(600)
    for t in range(60000):                   # matches won fast until Test Your Might starts
        h1, h2 = W(P1_HP), W(P2_HP)
        if 0 < h1 <= 119 and 0 < h2 <= 119:
            c.poke_prg(P1_HP, (119).to_bytes(2, 'big'))
            if h2 > 1:
                c.poke_prg(P2_HP, (1).to_bytes(2, 'big'))
            c.buttons[0] = {'right', 'a'} if (t // 4) % 2 else {'right'}
        else:
            c.buttons[0] = {'start'} if t % 300 == 0 else set()
        c.run(1)
        if W(LEVEL) == 0:
            break
    else:
        raise SystemExit('no Test Your Might')
    c.buttons[0] = set()
    c.save_state(STATE)
    print(f'{os.path.relpath(STATE, ROOT)}: Kano, Test Your Might (wood), after {t} frames')


def record(name, inputs, seconds):
    """inputs(t, meter) -> the buttons held on frame t."""
    os.makedirs(OUT, exist_ok=True)
    c = core(audio=True)
    c.load_state(STATE)
    tmp = tempfile.mkdtemp(dir=os.path.join(ROOT, 'build', 'tmp'))
    c.run(1)
    h, w = np.array(c.frame).shape[:2]
    v = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{w}x{h}',
                          '-r', '60', '-i', '-', '-vf', 'scale=iw*2:ih*2:flags=neighbor', '-pix_fmt', 'yuv420p',
                          '-c:v', 'libx264', '-crf', '18', f'{tmp}/v.mp4'], stdin=subprocess.PIPE)
    import wave
    wav = wave.open(f'{tmp}/a.wav', 'wb'); wav.setnchannels(2); wav.setsampwidth(2); wav.setframerate(int(c.sample_rate))
    log = []
    for t in range(60 * seconds):
        r = c.prg_ram()
        c.buttons[0] = inputs(t, r[METER])
        c.audio.clear()
        c.run(1)
        r = c.prg_ram()
        log.append((t, r[METER], r[STATUS], r[BROKEN]))
        v.stdin.write(np.asarray(c.frame).tobytes())
        wav.writeframes(b''.join(c.audio))
    v.stdin.close(); v.wait(); wav.close()
    out = os.path.join(OUT, f'mk_tym_{name}.mp4')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', f'{tmp}/v.mp4', '-i', f'{tmp}/a.wav', '-c:v', 'copy',
                    '-c:a', 'aac', '-shortest', out], check=True)
    with open(os.path.join(OUT, f'mk_tym_{name}.log'), 'w') as f:
        f.writelines(f'{t} meter {m} status ${s:02X} broken {b}\n' for t, m, s, b in log)
    print(out)
    return log


def video():
    struck = []

    def mash(t, meter):                      # A, C, A, C every 2 frames once it's up (4 s); Start once it's full
        if struck or t < 240:
            return set()
        if meter >= 0x7C:
            struck.append(t)
            return {'start'}
        return [{'a'}, set(), {'c'}, set()][t % 4]
    record('break', mash, 14)
    record('fail', lambda t, m: set(), 16)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'state':
        make_state()
    elif cmd == 'video':
        video()
    else:
        print(__doc__)
