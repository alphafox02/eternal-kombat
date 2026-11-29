#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""MK CD's Test Your Might screen, its art from the MK disc (RJC.PRG, loaded at $30000).

All of it is RJC.PRG's: RNC method-1 blocks and raw tiles, palettes, and the tables MK's
code ($3364C-$34600) draws from. Where MK puts each thing is in that code; the numbers
are kept here (CODE: each with its address) and checked against MK's own screen.

  the background   tiles $42A94 (302), map $60F12 (40 x 28 words), palette $37CA2 (line 3):
                   plane B, cell (0, 0), low priority ("TEST YOUR MIGHT" is in it)
  the blocks       table $34324, $2C bytes each (wood, stone, steel, ruby, diamond; ruby and
                   diamond share art): +0 palette (line 2), +4 tiles, +8 map (whole on the left,
                   broken on the right, +$2A bytes a row), +$C the chips' tiles (24: 4 to
                   VRAM $DF80, 20 to $FD60), +$10 name, +$14 prize text, +$18 prize (BCD),
                   +$1C need (the meter must reach $A5 - need), +$1E / +$20 x (bytes) of whole /
                   broken, +$22 / +$24 whole w, h, +$26 / +$28 broken w, h. Plane A, line 2,
                   high priority, centred on cell (10, 16) ($814; player 2 20 cells right)
  the fighters     $345E2 (layouts) and $345FE (palette, tiles) by MK fighter id. A layout:
                   8 poses (0-2 idle, 3 strike, 5 struck, 7 flex; 4 and 6 are 3's and 5's
                   and draw nothing), each: first tile, bytes (player 2 streams them), then
                   rectangles of 4 words until 0: kind (+ plane A, - plane B; 1 clear to
                   tile 0, 2 fill tile $7FF (solid colour 8), else the next w x h tiles,
                   column-major), byte offset from $894 (cell 10, 17; player 2 $8BC), w, h.
                   Line 0 (player 2 line 1), high priority. Each pose draws over the last.
  the meter        tiles $45AB2 (24): sprites (frame, the need mark, the level cap; lists at
                   $33D4C) and tile 15 filling plane B's column (cells 1-2, rows 5-20)
  the chips        2 x 2 sprites, line 2: frames $34132 (8 a cycle, two cycles), 20 pieces
                   ($33FC0: x, y, vx, vy in 1/64 px; gravity 6)
  the text         fonts $397C8 (8 x 8, 47 glyphs) and $39DA8 (8 x 16, 43), glyphs by $314B2;
                   two-colour (nibbles $F and $C take the colours MK gives each use)

    mktym_disc.py --out extracted        -> extracted/mk_tym/ (see README_FILES below)
    mktym_disc.py --check [--fighters kano,...|all] [--blocks wood,...|all]
                                         our pieces drawn as MK draws them, against MK's planes,
                                         sprites (the chips' flight too) and CRAM at each pose, from
                                         build/states/mk_tym_1p.state ($8E8C, $8F40 set at its start);
                                         the other blocks with Kano; Kano also left to time up
    mktym_disc.py --sheet PNG            a contact sheet of everything, enlarged
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # (tools run with python -P)
import argparse
import io
import json
from pathlib import Path
import numpy as np
from PIL import Image
from mkpitbottom import rnc1
from mkpit_disc import words, cram
from mklair_disc import tiles_of

ROOT = Path(__file__).resolve().parent.parent.parent
BASE = 0x30000
FIGHTERS = ('johnny', 'kano', 'raiden', 'liukang', 'scorpion', 'subzero', 'sonya')   # MK's ids 0-6
BLOCKS = ('wood', 'stone', 'steel', 'ruby', 'diamond')
POSES = {0: 'idle0', 1: 'idle1', 2: 'idle2', 3: 'strike', 5: 'struck', 7: 'flex'}

# RJC.PRG addresses
BLOCK_TABLE, LAYOUTS, FIGHTER_ART = 0x34324, 0x345E2, 0x345FE
BG_TILES, BG_MAP, BG_PAL = 0x42A94, 0x60F12, 0x37CA2
METER_TILES, METER_LISTS = 0x45AB2, 0x33D4C
SMALL_FONT, BIG_FONT, GLYPHS = 0x397C8, 0x39DA8, 0x314B2
CHIP_FRAMES, CHIP_PIECES = 0x34132, 0x33FC0
PRESS_TEXT = 0x367AE                      # 01 FD 03 "PRESS A AND C TO INCREASE POWER" FE FD 04 "START BUTTON STRIKES"
EXCELLENT, TIMES_UP, BLANK = 0x36834, 0x3681D, 0x36829

# MK's code, as numbers (address: what)
CODE = dict(
    vram=dict(fighter=0x003,              # $337D2: player 1's whole art at VRAM $60
              fighter2=[0x2C1, 0x35C],    # $3387A: player 2's pose at a time, two buffers turn about
              background=0x3F7,           # $337EA: $7EE0
              block=0x525,                # $3372E: $A4A0
              chips=[0x6FC, 0x7EB],       # $33758 / $33770: 4 tiles at $DF80, 20 at $FD60
              meter=0x7B4,                # $336D6: $F680
              timer=0x001,                # $33EC6: the timer's digit, tiles 1-2
              solid=0x7FF,                # $33796: tile $7FF = 16 words $8888 (solid colour 8)
              small_font=0x680),          # $33814: slot 1, $D000 (the whole small font)
    planes=dict(A=0xE000, B=0xC000, width=64),   # $7809C, $7809E
    pose_origin=[0x894, 0x8BC],           # $34452 / $34530: cell (10, 17) / (30, 17)
    block_origin=[0x814, 0x83C],          # $342E6 (+$28 player 2): cell (10, 16) / (30, 16)
    block_name=[[8, 24], [28, 24]],       # $3425C: slot 2 (big font, colours 7 / 6), x 7 for diamond
    name_clear=[[7, 24, 7, 2], [27, 24, 7, 2]],   # $3429C: at the break, tile 0
    strike_clear=[5, 3, 31, 2],           # $34586: pose 3 clears the instructions (plane A, tile 0)
    excellent=[[6, 24], [26, 24]],        # $33C78: slot 3 (small font, colours 2 / 8), prize a row down
    times_up=[[5, 24], [25, 24]],         # $33CC8
    meter_x=[4, 0x118 - 0x80],            # $33936: player 1 slides in from -24 to 4 (4 frames)
    meter_y=32,                           # $33D0C
    meter_column=dict(cell=[1, 5], rows=16),     # $33E00: plane B, 2 cells wide; rows 5-20
    mark_x=[8, 0x118], cap_x=[8, 0x118 + 0x10],  # $33D8E / $33DA2
    cap_y=0xA7,                           # $33E40: $127 - meter - $80 (meter < 4 counts 4)
    timer=dict(x=0x9C, y=0xC0, frames=0x257),    # $33F54; ($257 - frame) / 60
    timer_colours=[0, 0, 0, 0, 0, 0, 8, 7],      # $33F1C: nibble / 2 -> colour
    chips_dy=6, chips_player2_dx=0x2800,  # $33FAE, $33F78
    shake=[-8, 8, -4, 4, 0, 0],           # $34156 from +$A down: plane V scroll at the break, 5 frames each
    idle_cycle=[0, 1, 2, 1],              # $33C46: by (frame >> 3) & 3 while the meter is up
    strike=dict(sound=16, struck=19, judge=21, flex_pose6=65, flex=69),   # $33A76: frames after Start
    meter=dict(start=4, decay=3, press=24, max=0x7F, need_from=0xA5),
)

README_FILES = """\
background.png      plane B as MK shows it (320 x 224, colour 0 clear)
background.json     tiles (count), map (28 rows x 40 words: tile index in background_tiles.bin
                    | $800 h-flip | $1000 v-flip | line << 13 | priority << 15), palette (line 3)
background_tiles.bin, meter_tiles.bin, fonts/*.bin, blocks/*/tiles.bin, blocks/*/chips.bin,
fighters/*/tiles.bin   4bpp Genesis tiles (32 bytes each) as MK loads them to VRAM
blocks/<b>/whole.png, broken.png, block.json (map words relative to tiles.bin, rects, palette),
            chips.png (the 6 2x2 chip frames), chips.json (the frame cycles and pieces)
fighters/<f>/pose_<n>_<name>.png    the fighter after pose n (planes B then A, line 0), at
            fighter.json's box; fighter.json: palette, box, each pose's rectangles
meter.png, meter.json    the meter's sprites, from its tiles; fonts/small.png, big.png; text.json
palettes.json            every palette (CRAM words, BBBGGGRRR as tools/vdp.py)
tym.json                 the code's numbers (CODE), sizes, and this list
"""


class Rjc:
    def __init__(self, disc):
        self.d = (Path(disc) / 'RJC.PRG').read_bytes()

    def b(self, a, n):
        return self.d[a - BASE:a - BASE + n]

    def w(self, a, signed=False):
        return int.from_bytes(self.b(a, 2), 'big', signed=signed)

    def l(self, a):
        return int.from_bytes(self.b(a, 4), 'big')

    def unpack(self, a):
        return rnc1(self.d, a - BASE)

    def packed(self, a):
        """The packed size of the RNC block at a (header 18 bytes + its packed length)."""
        return 18 + int.from_bytes(self.b(a + 8, 4), 'big')

    def pal(self, a):
        return cram(words(self.b(a, 32)))

    def cstr(self, a):
        e = self.d.index(b'\0', a - BASE)
        return self.d[a - BASE:e]


def rgb(colors):
    return np.array([((v & 7) * 36, ((v >> 3) & 7) * 36, ((v >> 6) & 7) * 36) for v in colors], np.uint8)


def recolour(tiles, colours):
    """MK's two-colour fonts ($311B4): nibble $F takes colours & $F, $C takes colours >> 4."""
    t = tiles.copy()
    t[tiles == 15] = colours & 15
    t[tiles == 12] = colours >> 4
    return t


def png(array, mode='RGBA'):
    out = io.BytesIO()
    Image.fromarray(array, mode).save(out, format='PNG')
    return out.getvalue()


# ---- the data ---------------------------------------------------------------------------

def block(r, i):
    e = BLOCK_TABLE + i * 0x2C
    f = [r.w(e + k) for k in range(0x1C, 0x2C, 2)]
    return dict(name=r.cstr(r.l(e + 0x10)).decode(), prize_text=r.cstr(r.l(e + 0x14)).decode().strip(),
                prize=int(f'{r.l(e + 0x18):x}'), need=f[0], meter_needed=0xA5 - f[0],
                palette_at=r.l(e), tiles_at=r.l(e + 4), map_at=r.l(e + 8), chips_at=r.l(e + 12),
                whole=dict(x=f[1], w=f[3], h=f[4], map_col=0), broken=dict(x=f[2], w=f[5], h=f[6], map_col=f[3]),
                stride=f[7] // 2)


def block_cell(part, player=0):
    """Where MK puts a block's whole or broken part ($342E6): $814 (+$28) + x - w, in bytes."""
    a = CODE['block_origin'][player] + part['x'] - part['w']
    return (a % 0x80) // 2, a // 0x80


def layout(r, f):
    """A fighter's 8 poses: first tile, bytes, rectangles [plane, kind, x, y, w, h, first] (cells, player 1)."""
    lay = r.l(LAYOUTS + 4 * f)
    poses = []
    for n in range(8):
        p = r.l(lay + 4 * n)
        t, q, ops = r.w(p), p + 4, []
        while r.w(q, True):
            k, off, w, h = r.w(q, True), r.w(q + 2, True), r.w(q + 4), r.w(q + 6)
            q += 8
            a = CODE['pose_origin'][0] + off
            kind = {1: 'clear', 2: 'solid'}.get(abs(k), 'tiles')
            ops.append(dict(plane='A' if k > 0 else 'B', kind=kind, x=(a % 0x80) // 2, y=a // 0x80, w=w, h=h,
                            first=t if kind == 'tiles' else None))
            if kind == 'tiles':
                t += w * h
        poses.append(dict(at=p, first=r.w(p), bytes=r.w(p + 2), ops=ops))
    return dict(layout_at=lay, palette_at=r.l(FIGHTER_ART + 8 * f), tiles_at=r.l(FIGHTER_ART + 8 * f + 4), poses=poses)


def text_ops(r, s, x, y, slot):
    """A string as MK's $313C2 lays it: [(x, y, glyph)] (cells), FE: next line (FD: centred)."""
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        if c == 0xFE:
            x, y = s[i + 1], s[i + 2]
            i += 3
            if x >= 0x80:
                n = 0
                while i + n < len(s) and s[i + n] < 0x80 and s[i + n]:
                    n += 1
                x = 20 - n // 2
            continue
        out.append((x, y, None if c == 0x20 else r.b(GLYPHS + c - 0x20, 1)[0]))   # (a space: a blank cell, $31512)
        x += 1
        i += 1
    return out


def press_text(r):
    s = r.cstr(PRESS_TEXT)
    slot, x, y = s[0], s[1], s[2]
    body = s[3:]
    n = 0
    while n < len(body) and body[n] < 0x80:
        n += 1
    return slot, text_ops(r, body, 20 - n // 2 if x >= 0x80 else x, y, slot)


def fonts(r):
    small = tiles_of(r.b(SMALL_FONT, 47 * 32))
    big = tiles_of(r.b(BIG_FONT, 43 * 64))
    return small, big


# ---- a model of MK's VDP: our tiles at MK's VRAM places, MK's name tables -------------

class Screen:
    """Planes A and B (64 x 32), tiles (past 2048: room for the fonts MK loads glyph by glyph),
    CRAM. A cell is (tile << 16) | MK's attribute bits (priority, line, flips)."""
    SLOT2, SLOT3 = 0x800, 0x800 + 43 * 2

    def __init__(self, r, fighter, blk):
        self.r, self.f, self.bi = r, fighter, blk
        self.tiles = np.zeros((0x900, 8, 8), np.uint8)
        self.nt = {'A': np.zeros((32, 64), np.int64), 'B': np.zeros((32, 64), np.int64)}
        V = CODE['vram']
        bt = tiles_of(r.unpack(BG_TILES))
        self.tiles[V['background']:V['background'] + len(bt)] = bt
        self.blk = block(r, blk)
        t = tiles_of(r.unpack(self.blk['tiles_at']))
        self.tiles[V['block']:V['block'] + len(t)] = t
        ch = tiles_of(r.unpack(self.blk['chips_at']))
        self.tiles[V['chips'][0]:V['chips'][0] + 4] = ch[:4]
        self.tiles[V['chips'][1]:V['chips'][1] + 20] = ch[4:]
        mt = tiles_of(r.unpack(METER_TILES))
        self.tiles[V['meter']:V['meter'] + len(mt)] = mt
        self.tiles[V['solid']] = 8
        small, big = fonts(r)
        self.tiles[V['small_font']:V['small_font'] + 47] = recolour(small, 0x85)
        self.tiles[self.SLOT3:self.SLOT3 + 47] = recolour(small, 0x82)
        self.tiles[self.SLOT2:self.SLOT2 + 86] = recolour(big, 0x67)
        self.big = big
        self.lay = layout(r, fighter)
        ft = tiles_of(r.unpack(self.lay['tiles_at']))
        self.tiles[V['fighter']:V['fighter'] + len(ft)] = ft
        # lines: player 1, player 2 (none: $345D0 leaves Johnny's), the block, the background
        self.cram = (r.pal(self.lay['palette_at']) + r.pal(r.l(FIGHTER_ART)) + r.pal(self.blk['palette_at'])
                     + r.pal(BG_PAL))
        self.bgmap = np.frombuffer(r.unpack(BG_MAP), '>u2').reshape(28, 40).astype(np.int64)
        self.bmap = np.frombuffer(r.unpack(self.blk['map_at']), '>u2').reshape(-1, self.blk['stride']).astype(np.int64)
        self.drawn = None
        self.shake = self.cap_meter = 0

    def rect(self, plane, x, y, w, h, words):
        """MK's name-table words (tile | attributes) into a w x h rectangle."""
        words = np.asarray(words, np.int64)
        self.nt[plane][y:y + h, x:x + w] = ((words & 0x7FF) << 16) | (words & 0xF800)

    def setup(self):
        """$33842-$338E0: the background, pose 0, the block (and its name), the instructions."""
        V = CODE['vram']
        self.rect('B', 0, 0, 40, 28, (self.bgmap + V['background']) | 0x6000)
        self.pose(0)
        self.whole()
        slot, ops = press_text(self.r)
        self.text(ops, V['small_font'], 1)

    def text(self, ops, base, h):
        for x, y, g in ops:
            for row in range(h):
                self.nt['A'][y + row, x] = 0x6000 if g is None else ((base + g * h + row) << 16) | 0x6000

    def string(self, a, x, y, slot):
        base, h = (self.SLOT2, 2) if slot == 2 else (self.SLOT3, 1)
        self.text(text_ops(self.r, self.r.cstr(a), x, y, slot), base, h)

    def whole(self):
        b = self.blk
        x, y = block_cell(b['whole'])
        self.rect('A', x, y, b['whole']['w'], b['whole']['h'],
                  (self.bmap[:b['whole']['h'], :b['whole']['w']] + CODE['vram']['block']) | 0xC000)
        nx, ny = CODE['block_name'][0]      # (diamond, 7 letters: a cell left)
        self.string(self.r.l(BLOCK_TABLE + self.bi * 0x2C + 0x10), nx - (self.bi == 4), ny, 2)

    def broken(self):
        b = self.blk
        x, y = block_cell(b['broken'])
        c = b['broken']['map_col']
        x0, y0, w, h = CODE['name_clear'][0]
        self.rect('A', x0, y0, w, h, 0x6000)
        self.rect('A', x, y, b['broken']['w'], b['broken']['h'],
                  (self.bmap[:b['broken']['h'], c:c + b['broken']['w']] + CODE['vram']['block']) | 0xC000)

    def pose(self, n):
        """$34400: pose n over what's there (nothing for 4 and 6, or the one last drawn)."""
        if n in (4, 6) or n == self.drawn:
            return
        self.drawn = n
        if n == 3:
            x, y, w, h = CODE['strike_clear']
            self.rect('A', x, y, w, h, 0)
        for o in self.lay['poses'][n]['ops']:
            x, y, w, h = o['x'], o['y'], o['w'], o['h']
            if o['kind'] == 'clear':
                self.rect(o['plane'], x, y, w, h, 0x6000)
            elif o['kind'] == 'solid':
                self.rect(o['plane'], x, y, w, h, 0x6000 | CODE['vram']['solid'])
            else:
                t = o['first'] + CODE['vram']['fighter']
                self.rect(o['plane'], x, y, w, h, (t + np.arange(w)[None, :] * h + np.arange(h)[:, None]) | 0x8000)

    def meter(self, m):
        """$33DF4: plane B's column: the background down to the level, tile 15 below."""
        m = max(m & 0x7F, 4) >> 3
        (cx, cy), rows = CODE['meter_column']['cell'], CODE['meter_column']['rows']
        keep = rows - m
        self.rect('B', cx, cy, 2, keep, (self.bgmap[cy:cy + keep, cx:cx + 2] + CODE['vram']['background']) | 0x6000)
        self.rect('B', cx, cy + keep, 2, m, 0x6000 | (CODE['vram']['meter'] + 15))

    def end_text(self, broken, struck):
        """$33C4A: EXCELLENT and the prize, or TIME'S UP!! (struck and not broken: nothing)."""
        if broken:
            x, y = CODE['excellent'][0]
            self.string(EXCELLENT, x, y, 3)
            self.string(self.r.l(BLOCK_TABLE + self.bi * 0x2C + 0x14), x, y + 1, 3)
        elif not struck:
            x, y = CODE['times_up'][0]
            self.string(TIMES_UP, x, y, 3)
            self.string(BLANK, x, y + 1, 3)

    def timer_digit(self, frame):
        n = max(CODE['timer']['frames'] - frame, 0) // 60
        g = self.big[2 * n:2 * n + 2]
        self.tiles[1:3] = np.array(CODE['timer_colours'], np.uint8)[g >> 1]

    def plane(self, which, cells=(40, 28)):
        """RGB and opaque mask of the screen's cells of a plane, as tools/vdp.py's VDPState.plane."""
        pal = rgb(self.cram)
        w, h = cells
        img = np.zeros((h * 8, w * 8, 3), np.uint8)
        used = np.zeros((h * 8, w * 8), bool)
        for cy in range(h):
            for cx in range(w):
                e = int(self.nt[which][cy, cx])
                t = self.tiles[e >> 16]
                if e & 0x800:
                    t = t[:, ::-1]
                if e & 0x1000:
                    t = t[::-1]
                img[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8] = pal[((e >> 13) & 3) * 16 + t]
                used[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8] = t > 0
        return img, used


# ---- the files ----------------------------------------------------------------------------

def cells_image(nt, tiles, pal, line_of=None):
    """RGBA of a name table (h x w words) from tiles, colour 0 clear."""
    h, w = nt.shape
    img = np.zeros((h * 8, w * 8, 4), np.uint8)
    for cy in range(h):
        for cx in range(w):
            e = int(nt[cy, cx])
            if e < 0:
                continue
            t = tiles[e & 0x7FF]
            if e & 0x800:
                t = t[:, ::-1]
            if e & 0x1000:
                t = t[::-1]
            line = (e >> 13) & 3 if line_of is None else line_of
            cell = img[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8]
            cell[:, :, :3] = pal[line * 16 + t]
            cell[:, :, 3] = (t > 0) * 255
    return img


def sprite_image(tiles, first, w, h, colors, hf=False, vf=False):
    px = np.zeros((h * 8, w * 8), np.uint8)
    for cx in range(w):
        for cy in range(h):
            px[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8] = tiles[first + cx * h + cy]
    if hf:
        px = px[:, ::-1]
    if vf:
        px = px[::-1]
    img = np.zeros((h * 8, w * 8, 4), np.uint8)
    img[:, :, :3] = rgb(colors)[px]
    img[:, :, 3] = (px > 0) * 255
    return img


def sheet(images, cols, pad=4):
    """Images side by side (RGBA), rows of cols."""
    rows = [images[i:i + cols] for i in range(0, len(images), cols)]
    W = max(sum(i.shape[1] + pad for i in r) for r in rows)
    H = sum(max(i.shape[0] for i in r) + pad for r in rows)
    out = np.zeros((H, W, 4), np.uint8)
    y = 0
    for r in rows:
        x = 0
        for i in r:
            out[y:y + i.shape[0], x:x + i.shape[1]] = i
            x += i.shape[1] + pad
        y += max(i.shape[0] for i in r) + pad
    return out


def meter_sprites(r, need, meter=4, player=0):
    """The meter's sprites as MK builds them ($33CF6, $33D84): [x, y, w, h, tile (meter-relative), hf]."""
    out = []
    x, y = CODE['meter_x'][player], CODE['meter_y']
    a = METER_LISTS
    while True:
        t, s, dx, dy = r.w(a), r.w(a + 2), r.w(a + 4, True), r.w(a + 6, True)
        out.append([x, y, ((s >> 10) & 3) + 1, ((s >> 8) & 3) + 1, t & 0x7FF, bool(t & 0x800)])
        a += 8
        if s & 0x8000:
            break
        x, y = x + dx, y + dy
    mark = METER_LISTS + 0x2C + 4 * player                  # $33D78 / $33D7C
    t, s = r.w(mark), r.w(mark + 2)
    out.append([CODE['mark_x'][player], need, ((s >> 10) & 3) + 1, ((s >> 8) & 3) + 1, t & 0x7FF, bool(t & 0x800)])
    t, s = r.w(METER_LISTS + 0x34), r.w(METER_LISTS + 0x36)  # $33D80: the level's cap
    out.append([CODE['cap_x'][player] if player else CODE['cap_x'][0], CODE['cap_y'] - max(meter & 0x7F, 4),
                ((s >> 10) & 3) + 1, ((s >> 8) & 3) + 1, t & 0x7FF, bool(t & 0x800)])
    return out


def chip_frames(r):
    """$34132: two cycles of 8 words (priority, line 2, flips, tile): the 2x2 sprite each frame."""
    return [[r.w(CHIP_FRAMES + 16 * c + 2 * k) for k in range(8)] for c in range(2)]


def chip_pieces(r):
    return [[r.w(CHIP_PIECES + 8 * i + k, k >= 4) for k in (0, 2, 4, 6)] for i in range(20)]


def fighter_files(r, f):
    lay = layout(r, f)
    raw = r.unpack(lay['tiles_at'])
    tiles = tiles_of(raw)
    colors = r.pal(lay['palette_at'])
    pal = rgb(colors * 4)
    # the box every pose draws in (cells)
    rects = [(o['x'], o['y'], o['w'], o['h']) for p in lay['poses'] for o in p['ops']]
    x0, y0 = min(a[0] for a in rects), min(a[1] for a in rects)
    x1, y1 = max(a[0] + a[2] for a in rects), max(a[1] + a[3] for a in rects)
    files, info = {}, dict(name=FIGHTERS[f], mk_id=f, tiles=len(tiles), bytes=len(raw), packed=r.packed(lay['tiles_at']),
                           tiles_at=f"${lay['tiles_at']:X}", palette_at=f"${lay['palette_at']:X}", palette=colors,
                           box=dict(x=x0, y=y0, w=x1 - x0, h=y1 - y0, px=[x0 * 8, y0 * 8]), poses={})
    files['tiles.bin'] = raw
    # each pose after the game's own order: idle 0, 1, 2, 1, 0 ... then strike, struck, flex
    nt = {p: np.full((32, 64), -1, np.int64) for p in 'AB'}
    order = [0, 1, 2, 1, 0, 3, 5, 7]
    seen = set()
    for n in order:
        for o in lay['poses'][n]['ops']:
            x, y, w, h = o['x'], o['y'], o['w'], o['h']
            if o['kind'] == 'tiles':
                nt[o['plane']][y:y + h, x:x + w] = o['first'] + np.arange(w)[None, :] * h + np.arange(h)[:, None]
            else:
                nt[o['plane']][y:y + h, x:x + w] = -1       # (clear; solid: behind the broken block, not the fighter)
        if n in seen:
            continue
        seen.add(n)
        layers = [cells_image(nt[p][y0:y1, x0:x1], tiles, pal, 0) for p in 'BA']
        img = layers[0].copy()
        a = layers[1][:, :, 3] > 0
        img[a] = layers[1][a]
        files[f'pose_{n}_{POSES[n]}.png'] = png(img)
        p = lay['poses'][n]
        info['poses'][n] = dict(name=POSES[n], first=p['first'], tiles=p['bytes'] // 32, bytes=p['bytes'],
                                rects=[dict(o, first=o['first']) for o in p['ops']])
    for n in (4, 6):
        info['poses'][n] = dict(name=f'as {n - 1}, nothing drawn', same_as=n - 1)
    info['note'] = ('rects: plane (A in front, B behind the block), kind (tiles: the next w x h tiles from first, '
                    'column-major; clear: tile 0; solid: tile $7FF, all colour 8, line 3), x, y, w, h (cells, player 1; '
                    'player 2 20 cells right, line 1). A pose draws over the last: cells it leaves keep the last '
                    "pose's (MK's own: e.g. Kano's strike keeps plane B rows 16-17 from the idle pose before it). "
                    'The PNGs: after 0, 1, 2, 1, 0, 3, 5, 7, inside box.')
    files['fighter.json'] = json.dumps(info, indent=1).encode()
    return files, info


def block_files(r, i):
    b = block(r, i)
    raw = r.unpack(b['tiles_at'])
    tiles = tiles_of(raw)
    m = np.frombuffer(r.unpack(b['map_at']), '>u2').reshape(-1, b['stride']).astype(np.int64)
    colors = r.pal(b['palette_at'])
    pal = rgb(colors * 4)
    out = {'tiles.bin': raw}
    for k in ('whole', 'broken'):
        s = b[k]
        out[f'{k}.png'] = png(cells_image(m[:s['h'], s['map_col']:s['map_col'] + s['w']], tiles, pal, 0))
        s['cell'] = list(block_cell(s))
    chips = r.unpack(b['chips_at'])
    ct = tiles_of(chips)
    out['chips.bin'] = chips
    # the 6 frames' 2x2 tiles: VRAM $6FC (chips 0-3) and $7EB (chips 4-23)
    V = CODE['vram']['chips']
    vt = np.zeros((0x800, 8, 8), np.uint8)
    vt[V[0]:V[0] + 4], vt[V[1]:V[1] + 20] = ct[:4], ct[4:]
    frames = sorted({w & 0x7FF for c in chip_frames(r) for w in c})
    out['chips.png'] = png(sheet([sprite_image(vt, t, 2, 2, colors) for t in frames], 6))
    cyc = [[dict(tile=w & 0x7FF, frame=frames.index(w & 0x7FF), hf=bool(w & 0x800), vf=bool(w & 0x1000)) for w in c]
           for c in chip_frames(r)]
    out['chips.json'] = json.dumps(dict(vram_tiles=frames, size=[2, 2], line=2, priority=True, cycles=cyc,
                                        cycle_frames=8, pieces=chip_pieces(r), gravity=CODE['chips_dy'],
                                        note='piece: x, y, vx, vy in 1/64 px; each frame vy += 6, then x += vx, y += vy; '
                                             'frame (frame count + random) >> 3 & 7, cycle (random) bit 4; '
                                             'drawn while y <= $4100; player 2 x + $2800'), indent=1).encode()
    info = dict(name=b['name'], prize=b['prize'], prize_text=b['prize_text'], need_word=b['need'],
                meter_needed=b['meter_needed'], palette=colors, tiles=len(tiles), bytes=len(raw),
                packed=r.packed(b['tiles_at']), map=m.tolist(), map_stride=b['stride'],
                map_packed=r.packed(b['map_at']), chips_tiles=len(ct), chips_packed=r.packed(b['chips_at']),
                whole=b['whole'], broken=b['broken'],
                at=dict(palette=f"${b['palette_at']:X}", tiles=f"${b['tiles_at']:X}", map=f"${b['map_at']:X}",
                        chips=f"${b['chips_at']:X}"),
                note='map words + VRAM block base | $C000 (line 2, priority); whole / broken: x (bytes from '
                     '$814 less w), w, h (cells), cell (x, y) for player 1 (player 2: 20 cells right), map_col')
    out['block.json'] = json.dumps(info, indent=1).encode()
    return out, info


def build(disc):
    r = Rjc(disc)
    out, sizes = {}, {}
    # background
    raw = r.unpack(BG_TILES)
    bt = tiles_of(raw)
    bmap = np.frombuffer(r.unpack(BG_MAP), '>u2').reshape(28, 40).astype(np.int64)
    bg_colors = r.pal(BG_PAL)
    out['background_tiles.bin'] = raw
    out['background.png'] = png(cells_image(bmap, bt, rgb(bg_colors * 4), 3))
    out['background.json'] = json.dumps(dict(tiles=len(bt), map=(bmap | 0x6000).tolist(), palette=bg_colors,
                                             plane='B', cell=[0, 0], tiles_at=f'${BG_TILES:X}', map_at=f'${BG_MAP:X}',
                                             palette_at=f'${BG_PAL:X}'), separators=(',', ':')).encode()
    sizes['background'] = dict(tiles=len(bt), bytes=len(raw), packed=r.packed(BG_TILES), map_bytes=bmap.size * 2,
                               map_packed=r.packed(BG_MAP))
    # meter
    raw = r.unpack(METER_TILES)
    mt = tiles_of(raw)
    out['meter_tiles.bin'] = raw
    sp = meter_sprites(r, block(r, 0)['need'], 0x40)
    canvas = np.zeros((224, 64, 4), np.uint8)
    for x, y, w, h, t, hf in sp:
        img = sprite_image(mt, t, w, h, bg_colors, hf)
        m = img[:, :, 3] > 0
        canvas[y:y + img.shape[0], x:x + img.shape[1]][m] = img[m]
    out['meter.png'] = png(sheet([canvas[24:184, :40], sheet([sprite_image(mt, i, 1, 1, bg_colors) for i in range(len(mt))], 6)], 2))
    out['meter.json'] = json.dumps(dict(tiles=len(mt), line=3, sprites=sp, fill_tile=15, column=CODE['meter_column'],
                                        note='sprites: x, y, w, h, first tile, h-flip (player 1, wood\'s mark, meter $40); '
                                             'the frame 3x1 + 4 x 3x4 + 3x1, the need mark at y = need word, the cap at '
                                             '$A7 - meter; plane B column rows 5-20: background down to 16 - meter/8 rows, '
                                             'tile 15 below'), indent=1).encode()
    sizes['meter'] = dict(tiles=len(mt), bytes=len(raw), packed=r.packed(METER_TILES))
    # fonts and text
    small, big = fonts(r)
    out['fonts/small.bin'] = r.b(SMALL_FONT, 47 * 32)
    out['fonts/big.bin'] = r.b(BIG_FONT, 43 * 64)
    for name, t, h, n, colours in (('small', small, 1, 47, 0x85), ('big', big, 2, 43, 0x67)):
        img = np.zeros((8 * h, n * 8, 4), np.uint8)
        rec = recolour(t, colours)
        for g in range(n):
            for k in range(h):  # noqa
                img[k * 8:k * 8 + 8, g * 8:g * 8 + 8, :3] = rgb(bg_colors)[rec[g * h + k]]
                img[k * 8:k * 8 + 8, g * 8:g * 8 + 8, 3] = (rec[g * h + k] > 0) * 255
        out[f'fonts/{name}.png'] = png(img)
    slot, press = press_text(r)
    out['text.json'] = json.dumps(dict(
        glyphs={chr(c + 0x20): r.b(GLYPHS + c, 1)[0] for c in range(0x60) if r.b(GLYPHS + c, 1)[0] or c == 0x10},
        fonts=dict(small=dict(glyphs=47, cell=[1, 1], at=f'${SMALL_FONT:X}'), big=dict(glyphs=43, cell=[1, 2], at=f'${BIG_FONT:X}')),
        colours='nibble $F -> the low digit, $C -> the high: instructions $85 (small), end text $82 (small), '
                'block name $67 (big); line 3, plane A; timer (big font, sprite) by nibble / 2 through CODE timer_colours',
        instructions=dict(lines=['PRESS A AND C TO INCREASE POWER', 'START BUTTON STRIKES'], rows=[3, 4],
                          cells=[[x, y, g] for x, y, g in press], note='cells: x, y, glyph (null: a space, a blank cell)'),
        end=dict(excellent='EXCELLENT', times_up="TIME'S UP!!", prizes=[block(r, i)['prize_text'] for i in range(5)])),
        indent=1).encode()
    sizes['fonts'] = dict(small_bytes=47 * 32, big_bytes=43 * 64)
    # blocks
    pals = dict(background=bg_colors, blocks={}, fighters={})
    for i, name in enumerate(BLOCKS):
        files, info = block_files(r, i)
        for k, v in files.items():
            out[f'blocks/{name}/{k}'] = v
        pals['blocks'][name] = info['palette']
        sizes[f'block_{name}'] = dict(tiles=info['tiles'], bytes=info['bytes'], packed=info['packed'],
                                      map_packed=info['map_packed'], chips_tiles=info['chips_tiles'],
                                      chips_packed=info['chips_packed'])
    # fighters
    for f, name in enumerate(FIGHTERS):
        files, info = fighter_files(r, f)
        for k, v in files.items():
            out[f'fighters/{name}/{k}'] = v
        pals['fighters'][name] = info['palette']
        sizes[f'fighter_{name}'] = dict(tiles=info['tiles'], bytes=info['bytes'], packed=info['packed'],
                                        pose_tiles={n: p.get('tiles') for n, p in info['poses'].items() if 'tiles' in p})
    out['palettes.json'] = json.dumps(pals, indent=1).encode()
    out['tym.json'] = json.dumps(dict(code=CODE, sizes=sizes, files=README_FILES.splitlines()), indent=1).encode()
    return out


# ---- the contact sheet ------------------------------------------------------------------

def compose(s, sprites=()):
    """The screen from our model (no scroll): plane B low, A low, B high, A high, then sprites
    [(x, y, w, h, tile, line, hf, vf)] (first on top)."""
    pal = rgb(s.cram)
    out = np.zeros((224, 320, 3), np.uint8)
    out[:] = pal[0]
    layers = {}
    for p in 'AB':
        img, used = s.plane(p)
        prio = np.kron((s.nt[p][:28, :40] & 0x8000) > 0, np.ones((8, 8), bool))
        layers[p] = (img, used, prio)
    for p, hi in (('B', False), ('A', False), ('B', True), ('A', True)):
        img, used, prio = layers[p]
        m = used & (prio == hi)
        out[m] = img[m]
    for x, y, w, h, t, line, hf, vf in reversed(list(sprites)):
        px = sprite_image(s.tiles, t, w, h, s.cram[line * 16:line * 16 + 16], hf, vf)
        for yy in range(px.shape[0]):
            for xx in range(px.shape[1]):
                if px[yy, xx, 3] and 0 <= y + yy < 224 and 0 <= x + xx < 320:
                    out[y + yy, x + xx] = px[yy, xx, :3]
    return out


def scene(r, f, b, poses, broken=False, end=None, meter=4, chips=0):
    s = Screen(r, f, b)
    s.setup()
    for n in poses:
        s.pose(n)
    if broken:
        s.broken()
    if end is not None:
        s.end_text(*end)
    s.meter(meter)
    s.timer_digit(0)
    V = CODE['vram']
    sp = [(x, y, w, h, V['meter'] + t, 3, hf, False) for x, y, w, h, t, hf in meter_sprites(r, s.blk['need'], meter)]
    sp.append((CODE['timer']['x'], CODE['timer']['y'], 1, 2, V['timer'], 3, False, False))
    cyc = chip_frames(r)[0]
    for i, (x, y) in enumerate(chip_positions(r, chips)):
        w = cyc[(chips // 8 + i) % 8]
        sp.append((x, y, 2, 2, w & 0x7FF, 2, bool(w & 0x800), bool(w & 0x1000)))
    return compose(s, sp)


def contact_sheet(disc, path, scale=2):
    from PIL import ImageDraw
    r = Rjc(disc)
    d = Path(disc).parent / 'mk_tym'
    if not d.exists():
        d = ROOT / 'extracted' / 'mk_tym'
    rows = []

    def tile(img, label):
        a = np.asarray(img.convert('RGBA')) if isinstance(img, Image.Image) else img
        if a.shape[2] == 3:
            a = np.dstack([a, np.full(a.shape[:2], 255, np.uint8)])
        bg = np.zeros_like(a)
        bg[:, :] = (40, 0, 48, 255)
        m = a[:, :, 3] > 0
        bg[m] = a[m]
        im = Image.fromarray(bg).resize((a.shape[1] * scale, a.shape[0] * scale), Image.NEAREST)
        out = Image.new('RGBA', (im.width, im.height + 14), (0, 0, 0, 255))
        out.paste(im, (0, 14))
        ImageDraw.Draw(out).text((2, 1), label, fill=(255, 255, 255, 255))
        return out
    k = FIGHTERS.index('kano')
    rows.append([tile(np.asarray(Image.open(d / 'background.png')), 'background (plane B)'),
                 tile(scene(r, k, 0, [0]), 'ours: Kano, wood, idle'),
                 tile(scene(r, k, 2, [0, 3, 5], True, meter=0x7C, chips=12), 'ours: steel struck, broken, chips +12'),
                 tile(scene(r, k, 4, [0, 3, 5, 7], True, (True, True), meter=0x7C), 'ours: diamond, flex, EXCELLENT')])
    for f, name in enumerate(FIGHTERS):
        rows.append([tile(np.asarray(Image.open(p)), f'{name} {p.stem}')
                     for p in sorted((d / 'fighters' / name).glob('pose_*.png'))])
    rows.append([tile(np.asarray(Image.open(d / 'blocks' / b / f'{k2}.png')), f'{b} {k2}')
                 for b in BLOCKS for k2 in ('whole', 'broken')])
    rows.append([tile(np.asarray(Image.open(d / 'blocks' / b / 'chips.png')), f'{b} chips') for b in BLOCKS]
                + [tile(np.asarray(Image.open(d / 'meter.png')), 'meter (sprites, tiles)')])
    rows.append([tile(np.asarray(Image.open(d / 'fonts' / f'{n}.png')), f'font {n}') for n in ('small', 'big')])
    W = max(sum(i.width + 6 for i in row) for row in rows)
    H = sum(max(i.height for i in row) + 6 for row in rows)
    out = Image.new('RGBA', (W, H), (0, 0, 0, 255))
    y = 0
    for row in rows:
        x = 0
        for i in row:
            out.paste(i, (x, y))
            x += i.width + 6
        y += max(i.height for i in row) + 6
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    out.convert('RGB').save(path)
    print(path, out.size)


# ---- the check: our pieces, drawn as MK draws them, against MK ---------------------------

P1_FIGHTER, POSE, STATUS, METER, BROKEN, FRAME, SHAKE = 0x8E8C, 0x78A64, 0x78A62, 0x78A42, 0x78A74, 0x8E00, 0x78322
# MK's sub CPU queues, its main CPU draws later: what VRAM shows is RAM this many frames back
# (measured on the meter's cap, its column and the timer's digit)
LAGS = dict(planes=1, column=2, sprites=2, chips=1, timer=0)
STATE = ROOT / 'build' / 'states' / 'mk_tym_1p.state'      # (Kano, wood: its first frame, $8F40 just set)
LEVEL = 0x8F40


def emulator():
    import scd
    from inputs import require
    c = scd.Core(saves=str(ROOT / 'build' / 'tmp' / 'tym_art' / 'saves'))
    c.load(require('mk_us').cue)
    return c


def play(c, fighter, plan, frames, want=(), blk=0):
    """Run MK's Test Your Might as fighter with plan(t, meter, struck) -> buttons; log each frame's
    (pose, status, meter, broken, frame count); snapshots (bytes) at the frames in want."""
    c.load_state(str(STATE))
    if fighter != 1:
        c.poke_prg(P1_FIGHTER, bytes([fighter + 1]))
    if blk:
        c.poke_prg(LEVEL, blk.to_bytes(2, 'big'))
    log, snaps, struck = [], {}, []
    for t in range(frames):
        ram = c.prg_ram()
        c.buttons[0] = plan(t, ram[METER], struck)
        c.run(1)
        snap = c.snapshot()
        b = bytearray(snap[c.STATE_PRGRAM:c.STATE_PRGRAM + 0x80000])
        b[0::2], b[1::2] = b[1::2], b[0::2]
        log.append((b[POSE], b[STATUS], b[METER], b[BROKEN], int.from_bytes(b[FRAME:FRAME + 4], 'big'),
                    int.from_bytes(b[SHAKE:SHAKE + 2], 'big', signed=True)))
        if t in want:
            snaps[t] = snap
    return log, snaps


def mash(t, meter, struck):
    """Once the screen is up: A, C turn about, every 6 frames to 420 (the meter rises slowly, the
    idle poses cycle), then every 2; Start when the meter is full."""
    if struck or t < 260:
        return set()
    if meter >= 0x7C:
        struck.append(t)
        return {'start'}
    step = 6 if t < 420 else 2
    return [{'a'}, {'c'}][(t // step) % 2] if t % step == 0 else set()


def loop_start(log):
    """The frame MK's Test Your Might loop starts (its frame count $8E00 cleared, $3399C)."""
    return next(t for t in range(1, len(log)) if log[t][4] < log[t - 1][4])


def shake(log, t):
    """The break's V scroll ($34162) at frame t, from the code: CODE shake, 5 frames each, from the
    frame the block broke."""
    t0 = loop_start(log)
    tb = next((k for k in range(t0, t + 1) if log[k][1] & 1), None)
    if tb is None or (t - tb) // 5 >= len(CODE['shake']):
        return 0
    return CODE['shake'][(t - tb) // 5]


def model_at(r, fighter, blk, log, t):
    """Our screen at frame t of a logged run: MK's draws replayed from the log (pose changes,
    the break, the meter, the timer - stopped by the strike), LAG frames behind."""
    s = Screen(r, fighter, blk)
    s.setup()
    broke = struck = False
    t0 = loop_start(log)
    tp = t - LAGS['planes']
    for k in range(t0, tp + 1):
        pose, status, meter, broken, frame, _ = log[k]
        if status & 1 and not broke:
            broke = True
            s.broken()
        struck |= bool(status & 0x80)
        s.pose(pose)
    s.meter(log[t - LAGS['column']][2])
    tt = t - LAGS['timer']
    start = next((k for k in range(t0, tt + 1) if log[k][1] & 0x80), tt)
    s.timer_digit(log[start][4])
    s.shake = shake(log, t - LAGS['sprites'])
    s.cap_meter = log[t - LAGS['sprites']][2]
    return s, broke, struck


def compare_planes(s, v, mask_text_rows=()):
    """Plane A and B, the screen's 40 x 28 cells: pixels (colour where either is opaque, and
    which are). Returns {plane: differing pixel count}."""
    res = {}
    for p in 'AB':
        ours, oused = s.plane(p)
        img, used = v.plane(p)
        img, used = img[:224, :320], used[:224, :320]
        diff = (np.any(ours != img, axis=2) & (oused | used)) | (oused != used)
        for y in mask_text_rows:
            diff[y * 8:y * 8 + 8] = False
        res[p] = int(diff.sum())
    return res


def chip_positions(r, steps):
    """The 20 chips' screen places after steps frames of $3079C from $33F64's start (the first
    step: no gravity, its time just stored), as code: CODE chips_dy, CHIP_PIECES. A chip moves and
    is drawn while y <= $4100 (signed); the first frame none is, all stop ($34128) (player 1)."""
    p = [list(c) for c in chip_pieces(r)]
    sw = lambda v: (v & 0xFFFF) - 0x10000 if v & 0x8000 else v & 0xFFFF
    for k in range(steps):
        for c in p:
            if c[1] > 0x4100:                                     # (past the floor: left alone, $340DE)
                continue
            if k:
                c[3] += CODE['chips_dy']
            c[0], c[1] = sw(c[0] + c[2]), sw(c[1] + c[3])
        shown = [(((((c[0] & 0xFFFF) >> 6) + 0x80) & 0x1FF) - 0x80, ((((c[1] & 0xFFFF) >> 6) + 0x80) & 0x3FF) - 0x80)
                 for c in p if c[1] <= 0x4100]                       # (as the VDP reads $307E6's sprite words)
        if not shown:
            return []
    return sorted(shown) if steps else []


def compare_sprites(s, v, meter, need, frame, chip_tiles):
    """MK's sprites: the meter's (place, size, tile) and every sprite's pixels from our tiles."""
    live = v.sprites()
    bad = []
    V = CODE['vram']
    ours = [(x, y - s.shake, w, h, V['meter'] + t, hf) for x, y, w, h, t, hf in meter_sprites(s.r, need, meter)]
    ours.append((CODE['timer']['x'], CODE['timer']['y'], 1, 2, V['timer'], False))
    for o in ours:
        if not any((l['x'], l['y'], l['w'], l['h'], l['tile'], l['hf']) == o for l in live):
            bad.append(f'missing sprite {o}')
    n_chips = 0
    for l in live:
        if l['y'] >= 224 or l['x'] >= 320 or l['x'] + l['w'] * 8 <= 0:
            continue
        theirs = v.sprite_pixels(l)
        px = np.zeros_like(theirs)
        for cx in range(l['w']):
            for cy in range(l['h']):
                px[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8] = s.tiles[l['tile'] + cx * l['h'] + cy]
        if l['hf']:
            px = px[:, ::-1]
        if l['vf']:
            px = px[::-1]
        n_chips += l['tile'] in chip_tiles
        if not np.array_equal(px, theirs):
            bad.append(f"sprite {l['n']} tile ${l['tile']:X} at {l['x']},{l['y']}: pixels differ")
    return bad, n_chips


def check(disc, fighters, blocks=(0,)):
    from vdp import VDPState
    r = Rjc(disc)
    c = emulator()
    bad = 0
    timing = {}
    for f, bi in [(f, 0) for f in fighters] + [(1, bi) for bi in blocks if bi]:
        name = FIGHTERS[f] + ('' if not bi else f' {BLOCKS[bi]}')
        # pass 1: the log; pass 2: snapshots at each state held 5 frames (VRAM catches up a frame later)
        log, _ = play(c, f, mash, 1000, blk=bi)
        t0 = loop_start(log)
        done = next(t for t in range(t0, len(log)) if log[t][1] & 2)      # (the loop's end: $33A22)
        log = log[:done + 60]
        picks, last, seen = {}, None, set()
        for t in range(t0 + 5, len(log) - 1):
            key = (log[t][0], log[t][1] & 0x81, log[t][3])
            if all((log[k][0], log[k][1] & 0x81, log[k][3]) == key for k in range(t - 4, t + 1)) and key != last:
                if (last, key) not in seen:              # (each pose after each other once)
                    picks[t] = key
                    seen.add((last, key))
                last = key
        picks[len(log) - 1] = 'end'
        _, snaps = play(c, f, mash, len(log), set(picks), bi)
        start = next((t for t in range(t0, len(log)) if log[t][1] & 0x80), None)
        changes = [(t - start, log[t][0]) for t in range(start + 1, len(log)) if log[t][0] != log[t - 1][0]]
        broke_at = next((t - start for t in range(t0, len(log)) if log[t][1] & 1), None)
        timing[name] = dict(start=start, poses_after_start=changes, broken_after_start=broke_at)
        print(f'{name}: Start at frame {start}; after it poses {changes}, broken at +{broke_at}')
        for t, key in sorted(picks.items()):
            s, broke, struck = model_at(r, f, bi, log, t)
            v = VDPState(snaps[t])
            if key == 'end':
                s.end_text(broke, struck)
            res = compare_planes(s, v)
            ok_cram = v.cram_raw == s.cram
            if s.shake != log[t - LAGS['sprites']][5]:
                print(f"  frame {t}: shake {s.shake}, MK's {log[t - LAGS['sprites']][5]} DIFFERENT")
                bad += 1
            sp_bad, n_chips = compare_sprites(s, v, s.cap_meter, block(r, bi)['need'], log[t][4],
                                              set(range(CODE['vram']['chips'][0], CODE['vram']['chips'][0] + 4)) |
                                              set(range(CODE['vram']['chips'][1], CODE['vram']['chips'][1] + 20)))
            tb = next((k for k in range(t0, t + 1) if log[k][1] & 1), None)
            if tb is not None:
                theirs = sorted((l['x'], l['y']) for l in VDPState(snaps[t]).sprites() if l['tile'] in
                                {w & 0x7FF for c in chip_frames(r) for w in c} and l['y'] < 224 + 32)
                steps = t - LAGS['chips'] - tb + 1
                ours = [(x, y) for x, y in chip_positions(r, steps) if y < 224 + 32]
                if ours != theirs:
                    sp_bad.append(f'chips at {theirs[:4]}..., ours {ours[:4]}... (steps {steps})')
            good = not res['A'] and not res['B'] and ok_cram and not sp_bad
            print(f"  frame {t:3d} pose {log[t][0]} {'broken ' if broke else ''}{'(end) ' if key == 'end' else ''}"
                  f"plane A {'identical' if not res['A'] else str(res['A']) + ' px DIFFERENT'}, "
                  f"plane B {'identical' if not res['B'] else str(res['B']) + ' px DIFFERENT'}, "
                  f"CRAM {'identical' if ok_cram else 'DIFFERENT'}, "
                  f"{len(v.sprites())} sprites {'identical' if not sp_bad else '; '.join(sp_bad[:3])}"
                  f"{f' ({n_chips} chips)' if n_chips else ''}")
            bad += not good
            if os.environ.get('TYM_DUMP'):
                d = ROOT / 'build' / 'tmp' / 'tym_art' / 'check'
                d.mkdir(parents=True, exist_ok=True)
                for p in 'AB':
                    a, _ = s.plane(p)
                    b, _ = v.plane(p)
                    Image.fromarray(np.hstack([a, b[:224, :320]])).save(d / f'{name}_{t}_{p}.png')
    # the fail run: nothing pressed, time up (Kano)
    if 1 in fighters:
        idle = lambda t, m, s: set()
        log, _ = play(c, 1, idle, 1000)
        t0 = loop_start(log)
        end = next(t for t in range(t0, len(log)) if log[t][1] & 2 or t - t0 > CODE['timer']['frames'] + 2) + 60
        _, snaps = play(c, 1, idle, end + 1, {end})
        s, broke, struck = model_at(r, 1, 0, log, end)
        s.end_text(broke, struck)
        v = VDPState(snaps[end])
        res = compare_planes(s, v)
        print(f"kano, nothing pressed, frame {end} (time up): plane A {'identical' if not res['A'] else str(res['A']) + ' px DIFFERENT'}, "
              f"plane B {'identical' if not res['B'] else str(res['B']) + ' px DIFFERENT'}")
        bad += bool(res['A'] or res['B'])
        if os.environ.get('TYM_DUMP'):
            a, _ = s.plane('A')
            b, _ = v.plane('A')
            Image.fromarray(np.hstack([a, b[:224, :320]])).save(ROOT / 'build' / 'tmp' / 'tym_art' / 'check' / 'kano_timeup_A.png')
    (ROOT / 'build' / 'tmp' / 'tym_art').mkdir(parents=True, exist_ok=True)
    (ROOT / 'build' / 'tmp' / 'tym_art' / 'timing.json').write_text(json.dumps(timing, indent=1))
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--disc', type=Path, default=ROOT / 'extracted' / 'mk_us')
    ap.add_argument('--fighters', default='kano', help='with --check: names, or all')
    ap.add_argument('--blocks', default='wood', help='with --check: names, or all (the others with Kano)')
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--check', action='store_true')
    group.add_argument('--out', type=Path, metavar='EXTRACTED')
    group.add_argument('--sheet', type=Path, metavar='PNG')
    a = ap.parse_args()
    if a.sheet:
        contact_sheet(a.disc, a.sheet)
        return
    if a.out:
        d = a.out / 'mk_tym'
        for name, data in build(a.disc).items():
            (d / name).parent.mkdir(parents=True, exist_ok=True)
            (d / name).write_bytes(data)
        print(d)
        return
    names = FIGHTERS if a.fighters == 'all' else a.fighters.split(',')
    blocks = BLOCKS if a.blocks == 'all' else a.blocks.split(',')
    if check(a.disc, [FIGHTERS.index(n) for n in names], [BLOCKS.index(b) for b in blocks]):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
