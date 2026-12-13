#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The built disc's Cinekills are data/cinekills/'s movies with EC's sound from your disc.

For every movie in data/cinekills/ (the eternal-kombat-cinekills submodule): it fits its factory movie
on your EC disc (frames, sound chunks, sectors), and the built disc's ZK.N is it with that movie's sound
(tools/lib/mkcinekills.py), byte for byte. A movie not there: the built disc's ZK.N is EC's own.

    cinekillcheck.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib'))   # (the library: tools/lib/)
from disc import Disc
from inputs import ROOT, scan
import mkcinekills as M


def main():
    found, _, _ = scan()
    ec = Disc(found['ec_us'].cue)
    out = Disc(os.path.join(ROOT, 'build', 'Eternal Kombat', 'Eternal Kombat.cue'))
    have, bad = M.available(), []
    for name, z in M.ZK.items():
        file = f'ZK.{z}'
        factory, built = ec.read_file(file), out.read_file(file)
        if name in have:
            movie = open(os.path.join(M.DIR, name + '.zk'), 'rb').read()
            why = M.fit(movie, factory) or (None if built == M.with_sound(movie, factory) else
                                             'the built disc\'s is not it with EC\'s sound')
        else:
            why = None if built == factory else 'not in data/cinekills/, yet not EC\'s own'
        if why:
            bad.append(name)
            print(f'{name} ({file}): {why}')
    print(f'{len(have)} remade Cinekills, {len(M.ZK) - len(have)} of EC\'s, '
          f'{len(M.ZK) - len(bad)} of {len(M.ZK)} as they should be: {"ok" if not bad else "FAIL"}')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
