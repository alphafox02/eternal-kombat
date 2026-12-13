# SPDX-License-Identifier: MIT
"""The remade Cinekills: EC's fatality movies (ZK.1-13) replaced by the AI-made ones in data/cinekills/.

data/cinekills/ is its own repository (eternal-kombat-cinekills, a submodule here): one silent movie per
fighter, NAME.zk, an EC movie file (Sega FILM, as zkfilm reads them) with every sound chunk blanked. The
sound is EC's: this reads the factory movie off the disc being built, levels it as the movies were made
(to EC's ZK.9 loudness, 16.9/127 RMS, peaks under 32000/32768), and fills the blank chunks with it. Each
movie is the factory one's length (frames, sound chunks) and no larger, so it is rewritten in place.

No data/cinekills/ (cloned without its submodule, or skipped): the factory movies stay.

    python3 tools/lib/mkcinekills.py check FILE.zk FACTORY.zk     (frames, chunks and size against the factory)
"""
import os, struct, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, '..', '..', 'data', 'cinekills')

ZK = {'slash': 1, 'ramses': 2, 'trident': 3, 'riptide': 4, 'xavier': 5, 'raven': 6, 'dawson': 7,
      'jetta': 8, 'larcen': 9, 'shadow': 10, 'midknight': 11, 'blade': 12, 'rax': 13}
AUDIO = 0xFFFFFFFF          # a record's info1 for a sound chunk (else the frame's time)
CHUNK = 16384               # sound bytes per chunk (one per 12 frames, the last one short)
RMS = 16.9 * 256


def records(data):
    """[(at, length, info1)] of every record's payload in a FILM file."""
    assert data[:4] == b'FILM' and data[0x24:0x28] == b'STAB', 'not an EC movie'
    hlen = struct.unpack('>I', data[4:8])[0]
    count = struct.unpack('>I', data[0x30:0x34])[0]
    off, ln, i1, _ = struct.unpack('>IIII', data[0x34:0x44])
    out = [(hlen + off, ln, i1)]
    pos = hlen + off + ln
    while pos < len(data):
        off, ln, i1, _ = struct.unpack('>IIII', data[pos:pos + 16])
        assert off + hlen == pos + 16, f'record offset mismatch at {pos:#x}'
        out.append((pos + 16, ln, i1))
        pos += 16 + ln
    assert len(out) == count, (len(out), count)
    return out


def sound(factory):
    """The factory movie's sound, levelled, as the chunks of a movie with as many frames."""
    recs = records(factory)
    raw = np.frombuffer(b''.join(factory[a:a + n] for a, n, i in recs if i == AUDIO), np.uint8).astype(np.int16)
    pcm = (np.where(raw & 0x80, 1, -1) * (raw & 0x7F) * 256).astype(np.float64)     # sign-magnitude (RF5C164)
    rms = np.sqrt((pcm ** 2).mean())
    x = np.clip(pcm * min(RMS / rms, 32000 / max(1, np.abs(pcm).max())), -32768, 32767).astype(np.int16)
    total = sum(1 for _, _, i in recs if i != AUDIO) * 4000 // 3
    p = np.zeros(total, np.int16)
    p[:min(len(x), total)] = x[:total]
    q = np.clip(np.round(p.astype(np.float64) / 256.0), -126, 126).astype(np.int16)
    b = np.where(q >= 0, 0x80 | q, (-q) & 0x7F).astype(np.uint8)
    b[b == 0xFF] = 0xFE                     # (0xFF: the PCM chip's loop marker)
    b = b.tobytes()
    return [b[k:k + CHUNK] for k in range(0, len(b), CHUNK)]


def fit(movie, factory):
    """Why the silent movie can't replace the factory one, or None."""
    m, f = records(movie), records(factory)
    frames = lambda r: sum(1 for _, _, i in r if i != AUDIO)
    if frames(m) != frames(f):
        return f'{frames(m)} frames, the factory movie {frames(f)}'
    if [n for _, n, i in m if i == AUDIO] != [len(c) for c in sound(factory)]:
        return 'its sound chunks are not the factory length'
    if -(-len(movie) // 2048) > -(-len(factory) // 2048):
        return f'{len(movie)} bytes, more sectors than the factory {len(factory)}'
    return None


def with_sound(movie, factory):
    """The silent movie with the factory movie's sound in its chunks."""
    out = bytearray(movie)
    chunks = iter(sound(factory))
    for at, n, i in records(movie):
        if i == AUDIO:
            c = next(chunks)
            assert len(c) == n
            out[at:at + n] = c
    return bytes(out)


def available():
    return [n for n in ZK if os.path.exists(os.path.join(DIR, n + '.zk'))]


def install(ec):
    """Every movie in data/cinekills/ onto the disc in place of its factory one; returns the names."""
    done = []
    for name in available():
        movie = open(os.path.join(DIR, name + '.zk'), 'rb').read()
        file = f'ZK.{ZK[name]}'
        factory = ec.read_file(file)
        why = fit(movie, factory)
        if why:
            raise SystemExit(f'data/cinekills/{name}.zk does not fit {file}: {why}')
        ec.replace_file(file, with_sound(movie, factory))
        done.append(name)
    return done


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == 'check':
        m, f = (open(p, 'rb').read() for p in sys.argv[2:])
        print(fit(m, f) or 'fits')
    else:
        print(__doc__)
