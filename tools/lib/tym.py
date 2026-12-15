#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Test Your Might between Contest matches, for an MK fighter (MK CD's: tools/capture/mktymref.py,
its art from the MK disc: tools/lib/mktym_disc.py).

EC has no such screen; this adds one as files of its own, loaded by their places on the disc
(EC's file ids are all taken: SUB.BIN's names table, full to $14000, can't take another, so each
load points STATS.CO's entry in EC's file table at the file a moment: load_file):
- TYM.CO, loaded over $34000 (where STATS.CO loads, free between matches) and called at $3400A,
  as EC's statistics screen: the code, the shared art (the background, the meter, the fonts);
- TYMBn.BIN (a block's art, its maps; wood, stone, steel, ruby, diamond) and TYMFn.BIN (an MK
  fighter's art and poses, by MK's numbering), which TYM.CO loads right after itself. All three
  end below $43000 (the sub CPU's stack is at ~$43800).
- the hook: GAME.CO's Contest loop, after a won match ($14A1E: bsr $14C5A, the winner; bcc.w the
  next match), branches to hook()'s two parts (the versus block's spare bytes, GAME.CO's end - the
  32X build's payload follows it, below $28000): a Contest win by an MK player 1, every third (MK
  CD: its $8F44, 3), runs TYM.CO through STATS.CO's own loader, then the next match.
- the screen draws through the main CPU's command list (Word RAM $BDACE: the write pointer,
  $BDAD2 the count; MAIN.BIN $FF083C runs it each frame): command $8C writes a rectangle of VRAM
  words (rows, columns, address, the words; rows $80 bytes apart: plane rows). The sprites: each
  frame SUB $F502 copies -$4EE8(a6) (81 VDP entries) to Word RAM $B9810 for the main CPU; EC's
  builder of that list ($F518, at $C246 while -$7FFF(a6) bit 4) is off while the screen writes it.
- a frame: SUB $C0FA (d0 = frames - 1: runs the frame, the command list with it). Word RAM is the
  sub CPU's after one (not straight after a disc load).
- the pad: the main CPU's raw word in the comm register $FF8010 ($40 A, $20 C, $80 Start: MK's
  own bits).
- the sound (MK's: RJC.PRG $3776E, $9030): MK's music (its track 15: our TYM_TRACK) played once from
  the start (BIOS MSCPLAY1, the volume up as the screen shows, cut at the fade; MK's starts before its
  screen is drawn, 2 s of pregap ahead of it: ours has none, cdaudio.add_tym_track); MK's voices
  (SFX6.BIN) in two banks of our own (TYMS0.BIN, TYMS1.BIN: loaded where the block's file goes, then
  handed to EC's sound driver - $47776, as mkstages' FIGHT! - over the fighters' banks: sound RAM from
  $3F00, which every fight's start loads again; FIGHT.SND, below, keeps MK's SMACK1 and BLOCK1, played
  from there): "TEST YOUR MIGHT" at the start, the yell 16 frames after the strike, the smack (broken)
  or the block's knock (not) as it's judged, the cheering with the flex.
- which block: a word at $13CF0 (the end of SUB.BIN's file names, read only at boot): the next
  one to try; the Contest's first Test Your Might starts at wood; broken, the next (diamond, then
  wood again); not, the same again (MK CD's $8F40).
"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from mkinputs import Asm

BASE = 0x34000                     # where TYM.CO loads (STATS.CO's place: free between matches)
ENTRY = BASE + 0x0A                # (after the module header, as EC's .CO files)
TOP = 0x43000                      # all of it below here (the sub CPU's stack at ~$43800)
HEADER = bytes.fromhex('00000000' '0018' '00000000')
NAME = 'TYM.CO'

GAME_WON = 0x14A1E - 0x14000       # GAME.CO: bsr.w $14C5A (carry clear: player 1 won) ; bcc.w $14900 (the next match)
NEXT_MATCH = 0x14900
WINNER = 0x14C5A
VERSUS_HOLE, VERSUS_ROOM = 0x14942, 32   # GAME.CO: the versus block's spare bytes (patches.pit_card: a jsr and a
                                   #  bra.w over them, 42 - 10)
STATS_LOADER = 0xB3B4              # SUB: file $93 (STATS.CO) to $34000, jsr $3400A, a few frames
BOSSES = 0x31                      # the Contest's ladder: the bosses' matches from here
THIRDS = sum(1 << n for n in range(3, 16, 3))   # ladder positions with a Test Your Might (btst: the
                                   #  position mod 32 - the bosses' 49 on look like 17 on: none in it, and
                                   #  TYM.CO goes straight back from BOSSES on)
LEVEL_WORD = 0x13CF0               # the next block (0-4): SUB.BIN's last file name, dead after boot

QPTR, QCOUNT = 0xBDACE, 0xBDAD2    # the main CPU's command list: write pointer, count (8 KB a frame)
SPRITES = 0x2B118                  # -$4EE8(a6): the sprite list (81 x 8 bytes) SUB $F502 copies to Word RAM each frame
FRAME = 0xC0FA                     # run d0 + 1 frames
LOAD = 0x65C8                      # load file d0 at -$6E70(a6) (refused while the id is marked loaded: -$734C(a6))
FREE = 0x65AC                      # file d0 no longer loaded (its mark cleared)
PAD = 0x8010                       # (.w: $FF8010) the main CPU's raw pad word
SET_PALETTE = 0x69FC               # a0 colours, d0 .. d1 (inclusive) palette indices
FILL_PALETTE = 0x6A02              # d2 into palette indices d0 .. d1
FILES = 0x12E9E                    # EC's file table (built at boot: per id the LBA, the sectors - longs)
STATS_ID = 0x93                    # STATS.CO's id: our files are loaded as it, its entry pointed at them

# the sound
SND_LOAD = 0x47776                 # EC's driver: a0 a table chunk's +$C, a1 its PCM chunk's +$C - into sound RAM
                                   #  from the committed page (below), its ids playable
SND_COMMIT = 0x47696               # the driver's commit: the next load goes on after the last
SND_SET, SND_PAGE, SND_IDS, SND_MORE = 0x473C8, 0x473CA, 0x47010, 0x47562   # the committed state (words)
SND_FIRST_PAGE = 0x3F              # sound RAM $3F00: FIGHT.SND below, the fighters' banks from here
PLAY = 0x6D58                      # play sound d0
BIOS, BIOS_WAIT = 0x5F22, 0x6288   # the BIOS call; EC's, then waiting until it's done
EC_VOLUME = 0x2B3                  # the CD's volume as EC sets it (BIOS FDRSET)
SMACK, KNOCK = 0x3EF, 0x3EB        # FIGHT.SND: MK's SMACK1, BLOCK1 (patches.FIGHT_SOUNDS)
SND_TESTMITE, SND_MALE, SND_FEMALE, SND_CHEER = 0x3F8, 0x3F9, 0x3FA, 0x3FB   # ours (no .SND has them)
TESTMITE_RATE = 12038              # Hz: MK's 16051 x 3/4 (at MK's, the banks don't fit sound RAM)
SOUND_BANKS = [[(SND_TESTMITE, 'TESTMITE.SVX', TESTMITE_RATE), (SND_MALE, 'MALEHURT.SVX', None),
                (SND_FEMALE, 'GIRLHURT.SVX', None)],
               [(SND_CHEER, 'CHEERING.SVX', None)]]
SONYA = 6                          # (MK's number: her yell, GIRLHURT - MK's $33ABE)
YELL, JUDGED, CHEER = 0x10, 0x15, 0x45   # frames after the strike (MK's $33AA6, $33AFA, $33B80)

PLANE_A, PLANE_B = 0x0000, 0x2000  # (EC's between matches: reg 2 = 0, reg 4 = 1, 64 x 32 cells)

# our tiles (VRAM tile numbers; EC's planes, scroll and sprite tables are below $4000)
BLANK, SOLID, DIGIT = 0x200, 0x201, 0x202          # (tile 0 is plane A's first words here, not blank)
BG = 0x204
BG_N = 302
METER = BG + BG_N
SMALL85 = METER + 24
SMALL82 = SMALL85 + 47
BIG67 = SMALL82 + 47
BLOCK = BIG67 + 86
CHIPS = BLOCK + 124
FIGHTER = CHIPS + 24
assert FIGHTER + 700 <= 0x800

# EC slot (id - 2) -> MK fighter (MK's numbering: 0 Johnny, 1 Kano, 2 Raiden, 3 Liu Kang, 4 Scorpion,
# 5 Sub-Zero, 6 Sonya)
MK_OF_SLOT = {18 - 2: 0, 13 - 2: 1, 19 - 2: 2, 12 - 2: 3, 22 - 2: 4, 20 - 2: 5, 17 - 2: 6}
MK_OF_SLOT = {s: k for s, k in MK_OF_SLOT.items() if s + 2 not in __import__('mkinputs')._DROP}   # (the flip's variants)
MK_SLOTS = sum(1 << s for s in MK_OF_SLOT)

# the variables (a5)
V_T, V_METER, V_EXPECT, V_CNT, V_PREV, V_STATUS, V_STRIKE, V_DRAWN = range(0, 16, 2)
V_LEVEL, V_DIGIT, V_MLVL, V_FIGHTER, V_NEED, V_BUILDER, V_POSE, V_SHAKE = range(16, 32, 2)
V_CHIPS = 32                       # 20 x (x, y, vx, vy) words
V_SHCNT, V_SHVAL = V_CHIPS + 160, V_CHIPS + 162   # the shake: frames left at this step, the scroll
V_SND = V_CHIPS + 164             # the driver's committed state, kept (4 words)
V_END = V_SND + 8
SHAKE = (0, 0, 4, -4, 8, -8)       # MK's ($34156, walked from the end: -8, 8, -4, 4, 0, 0; 5 frames each)
# status bits (MK's $78A62)
S_STRUCK, S_JUDGED, S_BROKEN, S_DONE, S_CHIPS, S_SPAWN = 0x80, 0x40, 0x01, 0x02, 0x04, 0x08

# a fighter's file: palette (16 words), tiles (word), pose blobs' offsets (8 words, 0: none), tiles, blobs
F_PAL, F_NTILES, F_POSES, F_TILES = 0, 32, 34, 52
# a block's file: palette, tiles (word), need (word), offsets: tiles, chips, whole, broken, end
B_PAL, B_NTILES, B_NEED, B_TILES, B_CHIPS, B_WHOLE, B_BROKEN, B_END = 0, 32, 34, 36, 38, 40, 42, 44
B_HEAD = 46


# ---------------------------------------------------------------------------
# the data
# ---------------------------------------------------------------------------
def vdp_colours(colours):
    """mktym_disc's palettes (tools/vdp.py's 9-bit BBBGGGRRR) as VDP words (0BBB0GGG0RRR0)."""
    return [((v >> 6 & 7) << 9) | ((v >> 3 & 7) << 5) | ((v & 7) << 1) for v in colours]


def tile_bytes(t):
    t = np.asarray(t, np.uint8)
    return ((t[:, :, 0::2] << 4) | t[:, :, 1::2]).astype(np.uint8).tobytes()


def sound_bank(at, sounds):
    """sounds [(id, MK sample, Hz or None: MK's)] as a bank in the form EC's loader leaves a .SND's
    chunks in (as mkstages.fight_voice_bank, with more sounds) -> (the sound table chunk, $1C: its
    entries, their pointers absolute for the chunk at address at; the PCM chunk, $20: clip 0, then a
    length and a clip each; the clips). The driver keeps pointers to the entries (it reads them as
    the sounds play): the table stays in TYM.CO; the PCM chunk is in a file of its own (TYMSn.BIN)."""
    import patches, mkstages
    n = len(sounds)
    entries, clips = b'', []
    for k, (sid, name, hz) in enumerate(sounds):
        rate, body = patches.mk_sample(name)
        hz = hz or rate
        pcm = patches.to_rf5c164(body, rate, hz, int(len(body) * hz / rate))
        clips.append(pcm + b'\x80' * ((len(pcm) + 1) & 1) + b'\xff')
        entries += (sid.to_bytes(2, 'big') + bytes(2) + b'\xff\xff\x3f\x00\xff\x7f' + hz.to_bytes(2, 'big')
                    + bytes(12) + k.to_bytes(2, 'big'))
    head = 0x10 + 4 * n
    table = (0x1C).to_bytes(2, 'big') + bytes(4) + mkstages.FIGHT_VOICE_TABLE.to_bytes(2, 'big') + n.to_bytes(2, 'big') \
        + b''.join((at + head + 0x1A * k).to_bytes(4, 'big') for k in range(n)) + bytes(2) + entries
    table = (4 + len(table)).to_bytes(4, 'big') + table
    data = clips[0] + b''.join(len(c).to_bytes(4, 'big') + c for c in clips[1:])
    pcm = (12 + 4 + len(data)).to_bytes(4, 'big') + (0x20).to_bytes(2, 'big') + bytes(4) \
        + mkstages.FIGHT_VOICE_SLOT.to_bytes(2, 'big') + len(clips[0]).to_bytes(4, 'big') + data
    return table, pcm, clips


def sound_files():
    """The banks' PCM chunks (SOUND_BANKS; each loaded where the block's file goes, its +$C the
    driver's a1); checked: they fit sound RAM from SND_FIRST_PAGE."""
    import patches
    out, pages = [], SND_FIRST_PAGE + 1           # (+1: the commit between them starts the next a page on)
    for sounds in SOUND_BANKS:
        _, pcm, clips = sound_bank(0, sounds)
        out.append(pcm)
        pages += sum(patches.fight_pages(c) for c in clips)
    assert pages <= 0x100, f'Test Your Might sounds: {pages} pages of sound RAM, room 256'
    return out


class Cells:
    """Name-table words to write, as $8C commands (a rectangle each)."""
    def __init__(self):
        self.rects = []

    def rect(self, plane, x, y, w, h, words):
        words = np.broadcast_to(np.asarray(words, np.int64), (h, w))
        self.rects.append((plane, x, y, w, h, words))

    def blob(self):
        """word entries, word bytes, then the commands ($8C: len, rows - 1, cols - 1, address, words)."""
        body = b''
        for plane, x, y, w, h, words in self.rects:
            base = PLANE_A if plane == 'A' else PLANE_B
            body += struct.pack('>HHHHH', 0x8C, 10 + 2 * w * h, h - 1, w - 1, base + 2 * (y * 64 + x))
            body += b''.join(struct.pack('>H', int(v) & 0xFFFF) for v in words.reshape(-1))
        assert len(body) <= 7000, len(body)
        return struct.pack('>HH', len(self.rects), len(body)) + body


def text_cells(c, ops, base, h):
    """mktym_disc.Screen.text's: a glyph (h cells high) or a blank cell; line 3, plane A."""
    for x, y, g in ops:
        for row in range(h):
            c.rect('A', x, y + row, 1, 1, 0x6000 | (BLANK if g is None else base + g * h + row))


def assets():
    """Everything from MK's disc: (common data pieces, [block files], [fighter files])."""
    import mktym_disc as M
    from mklair_disc import tiles_of
    from inputs import ROOT
    r = M.Rjc(os.path.join(ROOT, 'extracted', 'mk_us'))
    C = M.CODE
    small, big = M.fonts(r)
    bgmap = np.frombuffer(r.unpack(M.BG_MAP), '>u2').reshape(28, 40).astype(np.int64)
    out = {}
    # the tiles every screen has
    blank = np.zeros((1, 8, 8), np.uint8)
    solid = np.full((1, 8, 8), 8, np.uint8)
    t = [blank, solid, blank, blank, tiles_of(r.unpack(M.BG_TILES)), tiles_of(r.unpack(M.METER_TILES)),
         M.recolour(small, 0x85), M.recolour(small, 0x82), M.recolour(big, 0x67)]
    assert len(t[4]) == BG_N
    out['tiles'] = tile_bytes(np.concatenate(t))
    assert len(out['tiles']) == (BLOCK - BLANK) * 32
    # the timer's digits (MK's big font through its timer colours, $33F1C)
    tc = np.array(C['timer_colours'], np.uint8)
    out['digits'] = b''.join(tile_bytes(tc[big[2 * n:2 * n + 2] >> 1]) for n in range(10))
    # the background (plane B, rows below it blank) and plane A cleared
    c = Cells()
    c.rect('B', 0, 0, 40, 28, (bgmap + BG) | 0x6000)
    c.rect('B', 0, 28, 40, 4, 0x6000 | BLANK)
    c.rect('A', 0, 0, 40, 32, 0x6000 | BLANK)
    out['bg'] = c.blob()
    # the instructions (small font, $85)
    c = Cells()
    text_cells(c, M.press_text(r)[1], SMALL85, 1)
    out['instr'] = c.blob()
    c = Cells()
    x, y = C['times_up'][0]
    text_cells(c, M.text_ops(r, r.cstr(M.TIMES_UP), x, y, 3), SMALL82, 1)
    text_cells(c, M.text_ops(r, r.cstr(M.BLANK), x, y + 1, 3), SMALL82, 1)
    out['timesup'] = c.blob()
    # the meter: its column's background (plane B, 2 cells, rows 5-20) and fill
    (cx, cy), rows = C['meter_column']['cell'], C['meter_column']['rows']
    out['mcol'] = b''.join(struct.pack('>H', int((bgmap[cy + k, cx + j] + BG) | 0x6000) & 0xFFFF)
                           for k in range(rows) for j in range(2))
    out['mfill'] = 0x6000 | (METER + 15)
    out['mcol_at'] = PLANE_B + 2 * (cy * 64 + cx)
    # the meter's sprites (wood's mark: each block's mark is its need, set at run time)
    sp = M.meter_sprites(r, 0x70)
    out['msprites'] = [(x, y, (w - 1) << 2 | (h - 1), 0x6000 | (METER + t) | (0x800 if hf else 0))
                       for x, y, w, h, t, hf in sp]
    # the chips: their start (one step on: MK's first moves without gravity), their frames
    pieces = []
    for x, y, vx, vy in M.chip_pieces(r):
        pieces += [(x + vx) & 0xFFFF, (y + vy) & 0xFFFF, vx & 0xFFFF, vy & 0xFFFF]
    out['chips'] = struct.pack('>80H', *pieces)
    mk_chip = {C['vram']['chips'][0] + k: CHIPS + k for k in range(4)}
    mk_chip.update({C['vram']['chips'][1] + k: CHIPS + 4 + k for k in range(20)})
    out['chipframes'] = struct.pack('>16H', *[(w & 0xF800) | mk_chip[w & 0x7FF] for cyc in M.chip_frames(r) for w in cyc])
    out['bgpal'] = struct.pack('>16H', *vdp_colours(r.pal(M.BG_PAL)))
    # the blocks
    blocks = []
    for bi in range(5):
        b = M.block(r, bi)
        bt = tiles_of(r.unpack(b['tiles_at']))
        ch = tiles_of(r.unpack(b['chips_at']))
        assert len(bt) <= 124 and len(ch) == 24
        bmap = np.frombuffer(r.unpack(b['map_at']), '>u2').reshape(-1, b['stride']).astype(np.int64)
        whole, broken, end = Cells(), Cells(), Cells()
        x, y = M.block_cell(b['whole'])
        whole.rect('A', x, y, b['whole']['w'], b['whole']['h'],
                   (bmap[:b['whole']['h'], :b['whole']['w']] + BLOCK) | 0xC000)
        nx, ny = C['block_name'][0]
        text_cells(whole, M.text_ops(r, r.cstr(r.l(M.BLOCK_TABLE + bi * 0x2C + 0x10)), nx - (bi == 4), ny, 2), BIG67, 2)
        x0, y0, w, h = C['name_clear'][0]
        broken.rect('A', x0, y0, w, h, 0x6000 | BLANK)
        x, y = M.block_cell(b['broken'])
        k = b['broken']['map_col']
        broken.rect('A', x, y, b['broken']['w'], b['broken']['h'],
                    (bmap[:b['broken']['h'], k:k + b['broken']['w']] + BLOCK) | 0xC000)
        x, y = C['excellent'][0]
        text_cells(end, M.text_ops(r, r.cstr(M.EXCELLENT), x, y, 3), SMALL82, 1)
        text_cells(end, M.text_ops(r, r.cstr(r.l(M.BLOCK_TABLE + bi * 0x2C + 0x14)), x, y + 1, 3), SMALL82, 1)
        parts = [tile_bytes(bt), tile_bytes(ch), whole.blob(), broken.blob(), end.blob()]
        offs, at = [], B_HEAD
        for p in parts:
            offs.append(at)
            at += len(p)
        head = struct.pack('>16H', *vdp_colours(r.pal(b['palette_at']))) + struct.pack('>HH5H', len(bt), b['meter_needed'], *offs)
        assert len(head) == B_HEAD
        blocks.append(head + b''.join(parts))
    # the fighters
    fighters = []
    for f in range(7):
        lay = M.layout(r, f)
        ft = tiles_of(r.unpack(lay['tiles_at']))
        assert len(ft) <= 700
        blobs = {}
        for n, p in enumerate(lay['poses']):
            if n in (4, 6):                   # (3's and 5's: nothing drawn)
                continue
            c = Cells()
            if n == 3:
                x, y, w, h = C['strike_clear']
                c.rect('A', x, y, w, h, 0x6000 | BLANK)
            for o in p['ops']:
                x, y, w, h = o['x'], o['y'], o['w'], o['h']
                if o['kind'] == 'clear':
                    c.rect(o['plane'], x, y, w, h, 0x6000 | BLANK)
                elif o['kind'] == 'solid':
                    c.rect(o['plane'], x, y, w, h, 0x6000 | SOLID)
                else:
                    t0 = o['first'] + FIGHTER
                    c.rect(o['plane'], x, y, w, h, (t0 + np.arange(w)[None, :] * h + np.arange(h)[:, None]) | 0x8000)
            blobs[n] = c.blob()
        body = tile_bytes(ft)
        offs = [0] * 8
        at = F_TILES + len(body)
        for n in sorted(blobs):
            offs[n] = at
            body += blobs[n]
            at += len(blobs[n])
        head = struct.pack('>16H', *vdp_colours(r.pal(lay['palette_at']))) + struct.pack('>H8H', len(ft), *offs) + bytes(2)
        assert len(head) == F_TILES
        fighters.append(head + body)
    return out, blocks, fighters


# ---------------------------------------------------------------------------
# the code
# ---------------------------------------------------------------------------
class A(Asm):
    """Asm with the few forms the screen uses (a5: the variables)."""
    def mvi(self, imm, off):    self.w(0x3B7C, imm, off)              # move.w #imm,off(a5)
    def ld(self, off, d):       self.w(0x302D | d << 9, off)          # move.w off(a5),Dd
    def st(self, d, off):       self.w(0x3B40 | d, off)               # move.w Dd,off(a5)
    def clr(self, off):         self.w(0x426D, off)                   # clr.w off(a5)
    def tst(self, off):         self.w(0x4A6D, off)                   # tst.w off(a5)
    def cmpi(self, off, imm):   self.w(0x0C6D, imm, off)              # cmpi.w #imm,off(a5)
    def addq(self, q, off):     self.w(0x506D | (q & 7) << 9, off)    # addq.w #q,off(a5)
    def ori(self, imm, off):    self.w(0x006D, imm, off)              # ori.w #imm,off(a5)
    def andi(self, imm, off):   self.w(0x026D, imm, off)              # andi.w #imm,off(a5)
    def eori(self, imm, off):   self.w(0x0A6D, imm, off)              # eori.w #imm,off(a5)
    def moveq(self, v, d):      self.w(0x7000 | d << 9 | (v & 0xFF))
    def movei(self, imm, d):    self.w(0x303C | d << 9, imm)          # move.w #imm,Dd
    def cmpid(self, imm, d):    self.w(0x0C40 | d, imm)               # cmpi.w #imm,Dd
    def btst(self, b, d):       self.w(0x0800 | d, b)                 # btst #b,Dd
    def lea_pc(self, label, an=0): self.pcrel(0x41FA | an << 9, label)
    def lea_a5(self, off, an):  self.w(0x41ED | an << 9, off)         # lea off(a5),An
    def movea_l(self, imm, an): self.w(0x207C | an << 9); self.l(imm)  # movea.l #imm,An
    def bsr(self, label):       self.bccw(0x61, label)
    def save(self):             self.w(0x48E7, 0xFFFC)                # movem.l d0-d7/a0-a5,-(sp)
    def restore(self):          self.w(0x4CDF, 0x3FFF)                # movem.l (sp)+,d0-d7/a0-a5


def code(layout):
    """TYM.CO's code at ENTRY. layout: block_at, fighter_at, ext (the files' (lba, sectors): 5 blocks,
    then 7 fighters), and the data's labels' contents (assets()[0])."""
    d = layout['data']
    a = A(ENTRY)
    a.bccw(0x60, 'main')

    # ---- q_rect: a0 words, d4 columns - 1, d5 rows - 1, d7 VRAM address: one $8C command (d0-d2/a1)
    a.label('q_rect')
    a.w(0x2279); a.l(QPTR)                    # movea.l QPTR,a1
    a.w(0x32FC, 0x008C)                       # move.w #$8C,(a1)+
    a.w(0x3004, 0x5240, 0x3205, 0x5241)       # move.w d4,d0 ; addq.w #1,d0 ; move.w d5,d1 ; addq.w #1,d1
    a.w(0xC0C1, 0x3400, 0xD040)               # mulu.w d1,d0 ; move.w d0,d2 ; add.w d0,d0
    a.w(0x0640, 10, 0x32C0)                   # addi.w #10,d0 ; move.w d0,(a1)+   the entry's length
    a.w(0x32C5, 0x32C4, 0x32C7)               # move.w d5,(a1)+ ; d4 ; d7
    a.w(0x5342)                               # subq.w #1,d2
    a.label('q_cp')
    a.w(0x32D8)                               # move.w (a0)+,(a1)+
    a.dbra(2, 'q_cp')
    a.w(0x23C9); a.l(QPTR)                    # move.l a1,QPTR
    a.w(0x5279); a.l(QCOUNT)                  # addq.w #1,QCOUNT
    a.w(0x4E75)

    # ---- q_blob: a0 a blob (entries, bytes, the commands): onto the list (d0-d1/a0-a1)
    a.label('q_blob')
    a.w(0x2279); a.l(QPTR)                    # movea.l QPTR,a1
    a.w(0x3018, 0x3018 | 1 << 9)              # move.w (a0)+,d0 ; move.w (a0)+,d1
    a.w(0xD179); a.l(QCOUNT)                  # add.w d0,QCOUNT
    a.w(0xE249, 0x5341)                       # lsr.w #1,d1 ; subq.w #1,d1
    a.label('qb_cp')
    a.w(0x32D8)                               # move.w (a0)+,(a1)+
    a.dbra(1, 'qb_cp')
    a.w(0x23C9); a.l(QPTR)                    # move.l a1,QPTR
    a.w(0x4E75)

    # ---- wait1: a frame (the engine's: the command list, the palette, the sprites go)
    a.label('wait1')
    a.save()
    a.moveq(0, 0)
    a.jsr(FRAME)
    a.restore()
    a.w(0x4E75)

    # ---- q_tiles: a0 tiles, d3 how many, d7 VRAM address: 128 a frame
    a.label('q_tiles')
    a.w(0x3003)                               # move.w d3,d0
    a.cmpid(128, 0)
    a.bcc(0x63, 'qt1')                        # bls
    a.movei(128, 0)
    a.label('qt1')
    a.w(0x9640)                               # sub.w d0,d3
    a.w(0xE948, 0x5340, 0x3800)               # lsl.w #4,d0 ; subq.w #1,d0 ; move.w d0,d4
    a.moveq(0, 5)
    a.bsr('q_rect')
    a.w(0x3004, 0x5240, 0xD040, 0xDE40)       # move.w d4,d0 ; addq.w #1,d0 ; add.w d0,d0 ; add.w d0,d7
    a.w(0x4A43)                               # tst.w d3
    a.bcc(0x67, 'qt_done')
    a.bsr('wait1')
    a.bcc(0x60, 'q_tiles')
    a.label('qt_done')
    a.w(0x4E75)

    # ---- load_file: a0 (lba, sectors), a1 where: STATS.CO's entry pointed at it for the load
    a.label('load_file')
    a.save()
    a.w(0x48E7, 0x00C0)                       # movem.l a0-a1,-(sp)   (FREE uses a0, d1)
    a.movei(STATS_ID, 0)                      # (the id marked loaded refuses another load)
    a.jsr(FREE)
    a.w(0x4CDF, 0x0300)                       # movem.l (sp)+,a0-a1
    a.w(0x45F9); a.l(FILES + 8 * STATS_ID)    # lea entry,a2
    a.w(0x2F12, 0x2F2A, 4)                    # move.l (a2),-(sp) ; move.l 4(a2),-(sp)
    a.w(0x2490, 0x2568, 4, 4)                 # move.l (a0),(a2) ; move.l 4(a0),4(a2)
    a.w(0x2D49, 0x9190)                       # move.l a1,-$6E70(a6)
    a.movei(STATS_ID, 0)
    a.jsr(LOAD)
    a.w(0x42AE, 0x9190)                       # clr.l -$6E70(a6)
    a.w(0x45F9); a.l(FILES + 8 * STATS_ID)    # lea entry,a2
    a.w(0x255F, 4, 0x249F)                    # move.l (sp)+,4(a2) ; move.l (sp)+,(a2)
    a.restore()
    a.w(0x4E75)

    # ---- play: sound d0 (EC's driver; every register kept)
    a.label('play')
    a.w(0x48E7, 0xFFFE)                       # movem.l d0-d7/a0-a6,-(sp)
    a.jsr(PLAY)
    a.w(0x4CDF, 0x7FFF)
    a.w(0x4E75)

    # ---- volume: the CD's volume d1 (BIOS FDRSET; every register kept)
    a.label('volume')
    a.w(0x48E7, 0xFFFE)
    a.w(0x303C, 0x0085)                       # move.w #$85,d0
    a.jsr(BIOS)
    a.w(0x4CDF, 0x7FFF)
    a.w(0x4E75)

    # ---- bank: sound bank k into sound RAM (its file loaded at block_at; d0-d7/a0-a6 kept)
    for k, sounds in enumerate(SOUND_BANKS):
        a.label(f'bank{k}')
        a.w(0x48E7, 0xFFFE)
        a.lea_pc(f'sndtab{k}', 0)
        a.movea_l(layout['block_at'] + 0xC, 1)
        a.jsr(SND_LOAD)
        a.w(0x4CDF, 0x7FFF)
        a.w(0x4E75)

    # ---- draw_pose: d0 the pose (0-7): its blob from the fighter's file (none: nothing)
    a.label('draw_pose')
    a.movea_l(layout['fighter_at'], 0)
    a.w(0xD040)                               # add.w d0,d0
    a.w(0x3230, 0x0000 | F_POSES)             # move.w F_POSES(a0,d0.w),d1
    a.bcc(0x67, 'dp_none')
    a.w(0xD0C1)                               # adda.w d1,a0
    a.bccw(0x60, 'q_blob')
    a.label('dp_none')
    a.w(0x4E75)

    # ---- draw_column: the meter's plane-B column for level d0 (rows: 16 - d0 background, d0 fill)
    a.label('draw_column')
    a.lea_pc('mcol', 0)
    a.lea_pc('colbuf', 1)
    a.moveq(16, 1)
    a.w(0x9240)                               # sub.w d0,d1           background rows
    a.moveq(15, 2)
    a.label('dc_row')
    a.w(0x5341)                               # subq.w #1,d1
    a.bcc(0x6B, 'dc_fill')                    # bmi
    a.w(0x22D8)                               # move.l (a0)+,(a1)+
    a.bcc(0x60, 'dc_next')
    a.label('dc_fill')
    a.w(0x22FC); a.l(d['mfill'] << 16 | d['mfill'])    # move.l #fill,(a1)+
    a.w(0x5888)                               # addq.l #4,a0
    a.label('dc_next')
    a.dbra(2, 'dc_row')
    a.lea_pc('colbuf', 0)
    a.moveq(1, 4)
    a.moveq(15, 5)
    a.movei(d['mcol_at'], 7)
    a.bccw(0x60, 'q_rect')

    # ---- put_spr: d0 x, d1 y, d2 size, d3 attribute -> (a1)+, link d6 (+1)
    a.label('put_spr')
    a.w(0x0641, 128, 0x32C1)                  # addi.w #128,d1 ; move.w d1,(a1)+
    a.w(0x12C2, 0x12C6)                       # move.b d2,(a1)+ ; move.b d6,(a1)+
    a.w(0x32C3)                               # move.w d3,(a1)+
    a.w(0x0640, 128, 0x32C0)                  # addi.w #128,d0 ; move.w d0,(a1)+
    a.w(0x5246)                               # addq.w #1,d6
    a.w(0x4E75)

    # ---- sprites: the meter's, the timer's digit, the chips (MK's), into the list the main CPU copies
    a.label('sprites')
    a.w(0x227C); a.l(SPRITES)                 # movea.l #SPRITES,a1
    a.moveq(1, 6)
    a.lea_pc('msprites', 0)
    a.moveq(len(d['msprites']) - 2, 5)        # (all but the cap)
    a.label('sp_m')
    a.w(0x3018, 0x3218, 0x3418, 0x3618)       # move.w (a0)+,d0 / d1 / d2 / d3
    a.w(0x926D, V_SHVAL)                      # sub.w V_SHVAL(a5),d1   (the meter shakes with the planes)
    a.bsr('put_spr')
    a.dbra(5, 'sp_m')
    a.w(0x3018, 0x3218, 0x3418, 0x3618)       # the cap: y = $A7 - meter (4 at least)
    a.ld(V_METER, 4)
    a.cmpid(4, 4)
    a.bcc(0x6C, 'sp_c')                       # bge
    a.moveq(4, 4)
    a.label('sp_c')
    a.movei(0xA7, 1)
    a.w(0x9244)                               # sub.w d4,d1
    a.w(0x926D, V_SHVAL)                      # sub.w V_SHVAL(a5),d1
    a.bsr('put_spr')
    a.movei(0x9C, 0)                          # the timer's digit
    a.movei(0xC0, 1)
    a.moveq(1, 2)
    a.movei(0x6000 | DIGIT, 3)
    a.bsr('put_spr')
    a.ld(V_STATUS, 0)
    a.btst(2, 0)                              # chips flying?
    a.bcc(0x67, 'sp_end')
    a.lea_a5(V_CHIPS, 2)
    a.moveq(19, 5)
    a.label('sp_ch')
    a.w(0x322A, 2)                            # move.w 2(a2),d1      y
    a.cmpid(0x4100, 1)
    a.bcc(0x6E, 'sp_chn')                     # bgt: past the floor
    a.w(0x3012)                               # move.w (a2),d0       x
    a.w(0xEC48, 0xEC49)                       # lsr.w #6,d0 ; lsr.w #6,d1
    a.ld(V_T, 3)                              # the frame: ((t + 11 i) >> 3) & 7, the cycle: i & 1
    a.w(0x3805, 0xE74C, 0x9845, 0xD644)       # move.w d5,d4 ; lsl.w #3,d4 ; sub.w d5,d4 ; add.w d4,d3  (+7i)
    a.w(0xE64B, 0x0243, 7)                    # lsr.w #3,d3 ; andi.w #7,d3
    a.w(0x0805, 0)                            # btst #0,d5
    a.bcc(0x67, 'sp_c0')
    a.w(0x5043)                               # addq.w #8,d3
    a.label('sp_c0')
    a.w(0xD643)                               # add.w d3,d3
    a.lea_pc('chipframes', 0)
    a.w(0x3630, 0x3000)                       # move.w (a0,d3.w),d3
    a.moveq(5, 2)                             # 2 x 2
    a.bsr('put_spr')
    a.label('sp_chn')
    a.w(0x508A)                               # addq.l #8,a2
    a.dbra(5, 'sp_ch')
    a.label('sp_end')
    a.w(0x4229, 0xFFFB)                       # clr.b -5(a1)          the last one's link: 0
    a.w(0x4E75)

    # ---- move_chips: MK's ($3079C): vy += 6, x += vx, y += vy while y <= $4100; d0 = how many left
    a.label('move_chips')
    a.lea_a5(V_CHIPS, 0)
    a.moveq(19, 5)
    a.moveq(0, 0)
    a.label('mv_c')
    a.w(0x3228, 2)                            # move.w 2(a0),d1
    a.cmpid(0x4100, 1)
    a.bcc(0x6E, 'mv_n')                       # bgt
    a.w(0x5C68, 6)                            # addq.w #6,6(a0)
    a.w(0x3228, 4, 0xD350)                    # move.w 4(a0),d1 ; add.w d1,(a0)
    a.w(0x3228, 6, 0xD368, 2)                 # move.w 6(a0),d1 ; add.w d1,2(a0)
    a.w(0x3228, 2)                            # move.w 2(a0),d1
    a.cmpid(0x4100, 1)
    a.bcc(0x6E, 'mv_n')
    a.w(0x5240)                               # addq.w #1,d0
    a.label('mv_n')
    a.w(0x5088)                               # addq.l #8,a0
    a.dbra(5, 'mv_c')
    a.w(0x4E75)

    # ---- shake: MK's $34162: every 5 frames the next of SHAKE (from its end) as both planes' scroll
    a.label('shake')
    a.ld(V_SHAKE, 0)
    a.w(0x5540)                               # subq.w #2,d0
    a.bcc(0x6B, 'sh_out')                     # bmi
    a.w(0x536D, V_SHCNT)                      # subq.w #1,V_SHCNT(a5)
    a.bcc(0x6A, 'sh_out')                     # bpl
    a.mvi(4, V_SHCNT)
    a.st(0, V_SHAKE)
    a.lea_pc('shaketab', 0)
    a.w(0x3030, 0x0000)                       # move.w (a0,d0.w),d0
    a.st(0, V_SHVAL)
    a.bccw(0x60, 'q_vsram')
    # ---- q_vsram: both planes' vertical scroll = d0 (commands $04 $4000, $04 $0010: VSRAM 0; $84: the long)
    a.label('q_vsram')
    a.w(0x2279); a.l(QPTR)                    # movea.l QPTR,a1
    a.w(0x32FC, 0x0004, 0x32FC, 6, 0x32FC, 0x4000)   # move.w #4,(a1)+ ; #6 ; #$4000
    a.w(0x32FC, 0x0004, 0x32FC, 6, 0x32FC, 0x0010)   # move.w #4,(a1)+ ; #6 ; #$0010
    a.w(0x32FC, 0x0084, 0x32FC, 8)            # move.w #$84,(a1)+ ; move.w #8,(a1)+
    a.w(0x32C0, 0x32C0)                       # move.w d0,(a1)+ ; move.w d0,(a1)+   (A, B)
    a.w(0x23C9); a.l(QPTR)                    # move.l a1,QPTR
    a.w(0x5679); a.l(QCOUNT)                  # addq.w #3,QCOUNT
    a.label('sh_out')
    a.w(0x4E75)

    # ---- fade: MK's $30978 to black: each colour's three parts one step down, 7 times, 3 frames each
    a.label('fade')
    a.mvi(7, V_SHAKE)                         # (a count)
    a.label('fd_step')
    a.lea_pc('pal', 0)
    a.moveq(63, 2)
    a.label('fd_col')
    a.w(0x3010)                               # move.w (a0),d0
    for mask, step in ((0x000E, 2), (0x00E0, 0x20), (0x0E00, 0x200)):
        a.w(0x3200, 0x0241, mask)             # move.w d0,d1 ; andi.w #mask,d1
        a.bcc(0x67, f'fd_{mask}')
        a.w(0x0440, step)                     # subi.w #step,d0
        a.label(f'fd_{mask}')
    a.w(0x30C0)                               # move.w d0,(a0)+
    a.dbra(2, 'fd_col')
    a.lea_pc('pal', 0)
    a.moveq(0, 0)
    a.moveq(63, 1)
    a.jsr(SET_PALETTE)
    for _ in range(3):
        a.bsr('wait1')
    a.w(0x536D, V_SHAKE)                      # subq.w #1,V_SHAKE(a5)
    a.bcc(0x66, 'fd_step')
    a.w(0x4E75)

    # ================================================================ main
    a.label('main')
    a.w(0x48E7, 0xFFFE)                       # movem.l d0-d7/a0-a6,-(sp)
    a.w(0x4DF9); a.l(0x30000)                 # lea $30000,a6
    # STATS.CO's entry as it was (the hook pointed it at this file for EC's loader, $B3B4)
    a.w(0x23FC); a.l(layout['stats'][0]); a.l(FILES + 8 * STATS_ID)        # move.l #lba,entry
    a.w(0x23FC); a.l(layout['stats'][1]); a.l(FILES + 8 * STATS_ID + 4)    # move.l #sectors,entry+4
    a.w(0x0C6E, BOSSES, 0x1C04)               # cmpi.w #$31,$1C04(a6)   the bosses' matches (the hook's
    a.bccw(0x65, 'm_go')                      # blo.w                    mask is a long: 49 on look like 17 on)
    a.movei(STATS_ID, 0)
    a.jsr(FREE)                               # (not left marked loaded: the statistics' next load)
    a.w(0x4CDF, 0x7FFF)
    a.w(0x4E75)
    a.label('m_go')
    a.lea_pc('vars', 5)
    a.lea_a5(0, 0)
    a.movei(V_END // 2 - 1, 0)
    a.label('m_clr')
    a.w(0x4258)                               # clr.w (a0)+
    a.dbra(0, 'm_clr')
    a.bsr('wait1')                            # (Word RAM back)
    # the fighter: player 1's slot -> MK's number
    a.w(0x302E, 0x1428)                       # move.w $1428(a6),d0
    a.w(0x0240, 31)                           # andi.w #31,d0
    a.lea_pc('slot2mk', 0)
    a.w(0x1030, 0x0000)                       # move.b (a0,d0.w),d0
    a.w(0x4880)                               # ext.w d0
    a.st(0, V_FIGHTER)
    # the block: the Contest's first Test Your Might, wood; else the one saved
    a.w(0x0C6E, 3, 0x1C04)                    # cmpi.w #3,$1C04(a6)
    a.bcc(0x62, 'm_keep')                     # bhi
    a.w(0x4279); a.l(LEVEL_WORD)              # clr.w LEVEL_WORD
    a.label('m_keep')
    a.w(0x3039); a.l(LEVEL_WORD)              # move.w LEVEL_WORD,d0
    a.cmpid(4, 0)
    a.bcc(0x63, 'm_lvl')                      # bls
    a.moveq(0, 0)
    a.label('m_lvl')
    a.st(0, V_LEVEL)
    # the sounds: the banks over the fighters' (sound RAM from $3F00), the driver's committed state kept
    for k, addr in enumerate((SND_SET, SND_PAGE, SND_IDS, SND_MORE)):
        a.w(0x3B79); a.l(addr); a.w(V_SND + 2 * k)    # move.w addr,V_SND+2k(a5)
    a.w(0x33FC, 1); a.l(SND_SET)              # move.w #1,SND_SET     (loads start at the committed page:)
    a.w(0x33FC, SND_FIRST_PAGE); a.l(SND_PAGE)   # move.w #$3F,SND_PAGE
    for k in range(len(SOUND_BANKS)):
        a.lea_pc('ext', 0)
        a.w(0xD0FC, (12 + k) * 8)             # adda.w #..,a0         TYMSk.BIN
        a.movea_l(layout['block_at'] - len(HEADER), 1)
        a.bsr('load_file')
        a.bsr(f'bank{k}')
        a.w(0x48E7, 0xFFFE)
        a.jsr(SND_COMMIT)                     # (the next bank after it)
        a.w(0x4CDF, 0x7FFF)
    for k, addr in enumerate((SND_SET, SND_PAGE, SND_IDS, SND_MORE)):
        a.w(0x33ED, V_SND + 2 * k); a.l(addr)    # move.w V_SND+2k(a5),addr   (as it was)
    # their files
    a.ld(V_LEVEL, 0)
    a.w(0xE740)                               # asl.w #3,d0
    a.lea_pc('ext', 0)
    a.w(0xD0C0)                               # adda.w d0,a0
    a.movea_l(layout['block_at'] - len(HEADER), 1)
    a.bsr('load_file')
    a.ld(V_FIGHTER, 0)
    a.w(0xE740)                               # asl.w #3,d0
    a.lea_pc('ext', 0)
    a.w(0xD0FC, 5 * 8)                        # adda.w #40,a0
    a.w(0xD0C0)                               # adda.w d0,a0
    a.movea_l(layout['fighter_at'] - len(HEADER), 1)
    a.bsr('load_file')
    # MK's music (the disc read): its track once (BIOS MSCPLAY1), the volume 0 until the screen shows
    a.moveq(0, 1)
    a.bsr('volume')
    a.w(0x48E7, 0xFFFE)
    a.lea_pc('track', 0)
    a.moveq(0x12, 0)
    a.jsr(BIOS_WAIT)
    a.w(0x4CDF, 0x7FFF)
    a.bsr('wait1')
    # the engine's sprites off (we write the list); the screen black while it's drawn
    a.w(0x102E, 0x8001)                       # move.b -$7FFF(a6),d0
    a.w(0x0240, 0x10)                         # andi.w #$10,d0
    a.st(0, V_BUILDER)
    a.w(0x08AE, 4, 0x8001)                    # bclr #4,-$7FFF(a6)
    a.moveq(0, 0)
    a.moveq(63, 1)
    a.moveq(0, 2)
    a.jsr(FILL_PALETTE)
    a.w(0x426E, 0xB070, 0x426E, 0xB074)       # clr.w -$4F90(a6) ; clr.w -$4F8C(a6)   (the scroll)
    a.bsr('wait1')
    # the tiles
    a.lea_pc('tiles', 0)
    a.movei((BLOCK - BLANK), 3)
    a.movei(BLANK * 32, 7)
    a.bsr('q_tiles')
    a.bsr('wait1')
    a.movea_l(layout['block_at'], 2)
    a.w(0x204A, 0xD0EA, B_TILES)              # movea.l a2,a0 ; adda.w B_TILES(a2),a0
    a.w(0x362A, B_NTILES)                     # move.w B_NTILES(a2),d3
    a.movei(BLOCK * 32, 7)
    a.bsr('q_tiles')
    a.w(0x204A, 0xD0EA, B_CHIPS)              # movea.l a2,a0 ; adda.w B_CHIPS(a2),a0
    a.moveq(24, 3)
    a.movei(CHIPS * 32, 7)
    a.bsr('q_tiles')
    a.bsr('wait1')
    a.movea_l(layout['fighter_at'], 2)
    a.lea_a5(0, 0)                            # (a0 set below)
    a.w(0x41EA, F_TILES)                      # lea F_TILES(a2),a0
    a.w(0x362A, F_NTILES)                     # move.w F_NTILES(a2),d3
    a.movei(FIGHTER * 32, 7)
    a.bsr('q_tiles')
    a.bsr('wait1')
    # the planes: the background, the block (and its name), the instructions, pose 0
    a.lea_pc('bg', 0)
    a.bsr('q_blob')
    a.bsr('wait1')
    a.movea_l(layout['block_at'], 2)
    a.w(0x204A, 0xD0EA, B_WHOLE)              # movea.l a2,a0 ; adda.w B_WHOLE(a2),a0
    a.bsr('q_blob')
    a.w(0x3B6A, B_NEED, V_NEED)               # move.w B_NEED(a2),V_NEED(a5)
    a.lea_pc('instr', 0)
    a.bsr('q_blob')
    a.moveq(0, 0)
    a.bsr('draw_pose')
    a.mvi(4, V_METER)
    a.mvi(5, V_EXPECT)                        # (MK's first: C)
    a.mvi(30, V_CNT)
    a.mvi(0xFFFF, V_PREV)
    a.mvi(0xFFFF, V_DIGIT)
    a.mvi(0xFFFF, V_MLVL)
    # the need's mark: msprites' 7th: y = $A5 - need ... (MK: the block's word, = $A5 - need)
    a.movei(0xA5, 0)
    a.w(0x906D, V_NEED)                       # sub.w V_NEED(a5),d0
    a.lea_pc('msprites', 0)
    a.w(0x3140, 8 * (len(d['msprites']) - 2) + 2)    # move.w d0,y(a0)
    a.bsr('wait1')
    # the colours: line 0 the fighter, 2 the block, 3 the background
    a.movea_l(layout['fighter_at'], 0)
    a.lea_pc('pal', 1)
    a.moveq(7, 0)
    a.label('m_p0')
    a.w(0x22D8)                               # move.l (a0)+,(a1)+
    a.dbra(0, 'm_p0')
    a.movea_l(layout['block_at'], 0)
    a.lea_pc('pal2', 1)
    a.moveq(7, 0)
    a.label('m_p2')
    a.w(0x22D8)
    a.dbra(0, 'm_p2')
    a.lea_pc('pal', 0)
    a.moveq(0, 0)
    a.moveq(63, 1)
    a.jsr(SET_PALETTE)
    a.w(0x223C); a.l(EC_VOLUME)               # move.l #vol,d1
    a.bsr('volume')
    a.movei(SND_TESTMITE, 0)                  # "TEST YOUR MIGHT" (MK's $338E6)
    a.bsr('play')

    # ================================================================ the loop (MK's $339BE)
    a.label('loop')
    a.bsr('wait1')
    a.addq(1, V_T)
    a.w(0x3038, PAD)                          # move.w $8010.w,d0
    a.ld(V_PREV, 1)
    a.st(0, V_PREV)
    a.w(0x4641, 0xC240)                       # not.w d1 ; and.w d0,d1      d1: pressed now
    a.addq(1, V_CNT)
    a.cmpi(V_CNT, 200)
    a.bcc(0x63, 'l_cnt')                      # bls
    a.mvi(200, V_CNT)
    a.label('l_cnt')
    a.ld(V_STATUS, 2)
    a.btst(7, 2)
    a.bccw(0x66, 'struck')
    # the meter: 3 off a frame; up: the idle poses cycle
    a.ld(V_METER, 0)
    a.w(0x5740)                               # subq.w #3,d0
    a.bcc(0x6A, 'l_up')                       # bpl
    a.moveq(0, 0)
    a.st(0, V_METER)
    a.bcc(0x60, 'l_press')
    a.label('l_up')
    a.st(0, V_METER)
    a.ld(V_T, 0)
    a.w(0xE648, 0x0240, 3)                    # lsr.w #3,d0 ; andi.w #3,d0
    a.lea_pc('cycle', 0)
    a.w(0x1030, 0x0000)                       # move.b (a0,d0.w),d0
    a.w(0x4880)                               # ext.w d0
    a.st(0, V_POSE)
    a.label('l_press')
    # the expected button (A or C, by turns) adds 24 less the frames since the last press
    a.ld(V_EXPECT, 0)
    a.w(0x0101)                               # btst d0,d1
    a.bcc(0x67, 'l_any')
    a.eori(3, V_EXPECT)
    a.moveq(24, 0)
    a.w(0x906D, V_CNT)                        # sub.w V_CNT(a5),d0
    a.clr(V_CNT)
    a.w(0x4A40)                               # tst.w d0
    a.bccw(0x6B, 'after')                     # bmi (MK: rts - no Start this frame either)
    a.w(0xD06D, V_METER)                      # add.w V_METER(a5),d0
    a.cmpid(127, 0)
    a.bcc(0x6F, 'l_m')                        # ble
    a.moveq(127, 0)
    a.label('l_m')
    a.st(0, V_METER)
    a.label('l_any')
    a.w(0x3001, 0x0240, 0x60)                 # move.w d1,d0 ; andi.w #$60,d0
    a.bcc(0x67, 'l_start')
    a.clr(V_CNT)
    a.label('l_start')
    a.btst(7, 1)                              # Start: the strike
    a.bccw(0x67, 'after')
    a.ori(S_STRUCK, V_STATUS)
    a.w(0x3B6D, V_T, V_STRIKE)                # move.w V_T(a5),V_STRIKE(a5)
    a.mvi(3, V_POSE)
    a.bccw(0x60, 'after')
    # struck: MK's $33A76 (frames since the strike)
    a.label('struck')
    a.ld(V_T, 3)
    a.w(0x966D, V_STRIKE)                     # sub.w V_STRIKE(a5),d3
    a.cmpid(YELL, 3)                          # the yell (Sonya's: GIRLHURT)
    a.bcc(0x66, 's_ny')
    a.movei(SND_MALE, 0)
    a.cmpi(V_FIGHTER, SONYA)
    a.bcc(0x66, 's_m')
    a.movei(SND_FEMALE, 0)
    a.label('s_m')
    a.bsr('play')
    a.label('s_ny')
    a.cmpid(0x12, 3)                          # (MK: past $12 the struck pose)
    a.bcc(0x6F, 's_1')                        # ble
    a.mvi(5, V_POSE)
    a.label('s_1')
    a.btst(6, 2)                              # judged?
    a.bcc(0x66, 's_2')
    a.cmpid(0x14, 3)                          # (MK: past $14 judged)
    a.bccw(0x6F, 'after')                     # ble
    a.ori(S_JUDGED, V_STATUS)
    a.ld(V_METER, 0)
    a.w(0xB06D, V_NEED)                       # cmp.w V_NEED(a5),d0
    a.bcc(0x6D, 's_fail')                     # blt
    a.ori(S_BROKEN | S_SPAWN, V_STATUS)
    a.movei(SMACK, 0)
    a.bsr('play')
    a.mvi(12, V_SHAKE)                        # (MK's $78326: the shake from the table's end)
    a.movea_l(layout['block_at'], 0)
    a.w(0xD0E8, B_BROKEN)                     # adda.w B_BROKEN(a0),a0
    a.bsr('q_blob')
    a.bcc(0x60, 'after')
    a.label('s_fail')
    a.ori(S_DONE, V_STATUS)
    a.movei(KNOCK, 0)
    a.bsr('play')
    a.bcc(0x60, 'after')
    a.label('s_2')
    a.btst(0, 2)                              # broken: the flex at 69
    a.bcc(0x67, 'after')
    a.cmpid(68, 3)
    a.bcc(0x6F, 'after')
    a.mvi(7, V_POSE)
    a.cmpid(CHEER, 3)                         # the cheering with the flex
    a.bcc(0x66, 'after')
    a.movei(SND_CHEER, 0)
    a.bsr('play')
    a.label('after')
    # the pose
    a.ld(V_POSE, 0)
    a.w(0xB06D, V_DRAWN)                      # cmp.w V_DRAWN(a5),d0
    a.bcc(0x67, 'l_nopose')
    a.st(0, V_DRAWN)
    a.bsr('draw_pose')
    a.label('l_nopose')
    # the timer: (599 - t) / 60, still from the strike
    a.ld(V_STATUS, 2)
    a.btst(7, 2)
    a.bcc(0x66, 'l_notimer')
    a.movei(599, 0)
    a.w(0x906D, V_T)                          # sub.w V_T(a5),d0
    a.bcc(0x6A, 'l_t')                        # bpl
    a.moveq(0, 0)
    a.label('l_t')
    a.w(0x48C0, 0x80FC, 60)                   # ext.l d0 ; divu.w #60,d0
    a.w(0xB06D, V_DIGIT)                      # cmp.w V_DIGIT(a5),d0
    a.bcc(0x67, 'l_notimer')
    a.st(0, V_DIGIT)
    a.w(0xED48)                               # lsl.w #6,d0
    a.lea_pc('digits', 0)
    a.w(0xD0C0)                               # adda.w d0,a0
    a.moveq(2, 3)
    a.movei(DIGIT * 32, 7)
    a.bsr('q_tiles')
    a.label('l_notimer')
    # the meter's column
    a.ld(V_METER, 0)
    a.cmpid(4, 0)
    a.bcc(0x6C, 'l_mc')                       # bge
    a.moveq(4, 0)
    a.label('l_mc')
    a.w(0xE648)                               # lsr.w #3,d0
    a.w(0xB06D, V_MLVL)                       # cmp.w V_MLVL(a5),d0
    a.bcc(0x67, 'l_nomc')
    a.st(0, V_MLVL)
    a.bsr('draw_column')
    a.label('l_nomc')
    # the chips
    a.ld(V_STATUS, 2)
    a.btst(3, 2)
    a.bcc(0x67, 'l_ch1')
    a.andi(0xFFFF ^ S_SPAWN, V_STATUS)
    a.ori(S_CHIPS, V_STATUS)
    a.lea_pc('chips', 0)
    a.lea_a5(V_CHIPS, 1)
    a.moveq(39, 0)
    a.label('l_chc')
    a.w(0x22D8)                               # move.l (a0)+,(a1)+
    a.dbra(0, 'l_chc')
    a.bcc(0x60, 'l_chend')
    a.label('l_ch1')
    a.btst(2, 2)
    a.bcc(0x67, 'l_chend')
    a.bsr('move_chips')
    a.w(0x4A40)                               # tst.w d0
    a.bcc(0x66, 'l_chend')
    a.andi(0xFFFF ^ S_CHIPS, V_STATUS)
    a.ori(S_DONE, V_STATUS)
    a.label('l_chend')
    a.bsr('shake')
    a.bsr('sprites')
    # done? (broken and the chips down, or not broken); the time up and no strike
    a.ld(V_STATUS, 2)
    a.btst(1, 2)
    a.bcc(0x66, 'finish')
    a.btst(7, 2)
    a.bccw(0x66, 'loop')
    a.tst(V_DIGIT)
    a.bccw(0x66, 'loop')

    # ================================================================ the end (MK's $33A32)
    a.label('finish')
    a.btst(0, 2)
    a.bcc(0x67, 'f_1')
    a.movea_l(layout['block_at'], 0)
    a.w(0xD0E8, B_END)                        # adda.w B_END(a0),a0
    a.bsr('q_blob')
    a.bcc(0x60, 'f_3')
    a.label('f_1')
    a.btst(7, 2)
    a.bcc(0x66, 'f_3')
    a.lea_pc('timesup', 0)
    a.bsr('q_blob')
    a.label('f_3')
    a.mvi(240, V_SHAKE)                       # (a count: sprites uses the registers; MK's 2 x 120, $33A36)
    a.label('f_wait')
    a.bsr('wait1')
    a.bsr('sprites')
    a.w(0x536D, V_SHAKE)                      # subq.w #1,V_SHAKE(a5)
    a.bcc(0x66, 'f_wait')
    # the next block: broken, on (diamond: wood again); not, the same
    a.ld(V_STATUS, 2)
    a.btst(0, 2)
    a.bcc(0x67, 'f_lvl')
    a.ld(V_LEVEL, 0)
    a.w(0x5240)                               # addq.w #1,d0
    a.cmpid(4, 0)
    a.bcc(0x63, 'f_l2')                       # bls
    a.moveq(0, 0)
    a.label('f_l2')
    a.w(0x33C0); a.l(LEVEL_WORD)              # move.w d0,LEVEL_WORD
    a.label('f_lvl')
    # faded out (the music cut first: MK's $377B6), the sprites gone, the scroll back, the engine's renderer back
    a.moveq(0, 1)
    a.bsr('volume')
    a.bsr('fade')
    a.w(0x48E7, 0xFFFE)
    a.moveq(2, 0)                             # BIOS MSCSTOP
    a.jsr(BIOS_WAIT)
    a.w(0x4CDF, 0x7FFF)
    a.w(0x223C); a.l(EC_VOLUME)               # EC's volume back
    a.bsr('volume')
    a.moveq(0, 0)
    a.bsr('q_vsram')
    a.w(0x42B9); a.l(SPRITES)                 # clr.l SPRITES
    a.w(0x42B9); a.l(SPRITES + 4)             # clr.l SPRITES+4
    a.bsr('wait1')
    a.bsr('wait1')
    a.movei(STATS_ID, 0)                      # (STATS.CO's id not left marked: the next statistics load)
    a.jsr(FREE)
    a.tst(V_BUILDER)
    a.bcc(0x67, 'f_nb')
    a.w(0x08EE, 4, 0x8001)                    # bset #4,-$7FFF(a6)
    a.label('f_nb')
    a.w(0x4CDF, 0x7FFF)                       # movem.l (sp)+,d0-d7/a0-a6
    a.w(0x4E75)

    # ================================================================ the data
    def words(label, ws):
        a.label(label)
        a.w(*ws)
    a.label('slot2mk')
    a.out += bytes(MK_OF_SLOT.get(s, 0) for s in range(32))
    a.label('cycle')
    a.out += bytes([0, 1, 2, 1])
    import cdaudio
    words('track', [cdaudio.disc_track(cdaudio.TYM_TRACK)])   # (played by number: its place on the disc)
    a.label('ext')
    for lba, secs in layout['ext']:
        a.l(lba); a.l(secs)
    a.label('msprites')
    for x, y, size, attr in d['msprites']:
        a.w(x & 0xFFFF, y & 0xFFFF, size, attr)
    words('chipframes', struct.unpack('>16H', d['chipframes']))
    words('shaketab', [v & 0xFFFF for v in SHAKE])
    a.label('pal')
    a.out += bytes(32 * 2)                    # lines 0, 1 (the fighter's put here)
    a.label('pal2')
    a.out += bytes(32)                        # line 2 (the block's)
    a.out += d['bgpal']                       # line 3
    a.label('mcol')
    a.out += d['mcol']
    a.label('colbuf')
    a.out += bytes(64)
    a.label('vars')
    a.out += bytes(V_END)
    for k, sounds in enumerate(SOUND_BANKS):      # the sound tables (the driver's a0: each one's +$C)
        a.out += bytes(len(a.out) & 1)
        tab, _, _ = sound_bank(a.org + len(a.out), sounds)
        a.out += tab[:0xC]
        a.label(f'sndtab{k}')
        a.out += tab[0xC:]
    for label in ('chips', 'digits', 'bg', 'instr', 'timesup'):
        a.label(label)
        a.out += d[label]
    a.label('tiles')
    a.out += d['tiles']
    code.labels = {k: ENTRY + v for k, v in a.labels.items()}   # (for the tests)
    return a.build()


def files(ext=None, block_at=0x10000, fighter_at=0x10000, stats=(0, 0)):
    """TYM.CO, the block files, the fighter files (their data: install puts the header on; ext:
    their places, (lba, sectors); None: a first pass, for the sizes; block_at, fighter_at: where
    their data is once loaded)."""
    data, blocks, fighters = assets()
    ext = ext or [(0, 0)] * (12 + len(SOUND_BANKS))
    co = HEADER + code(dict(data=data, ext=ext, block_at=block_at, fighter_at=fighter_at, stats=stats))
    return co, blocks, fighters


def sectors(n):
    return (n + 2047) // 2048


def hook(end_at, lba, secs, every_win=False):
    """GAME.CO's Contest loop, after a match ($14A1E: bsr.w $14C5A, the winner; bcc.w $14900, the next
    match): its bcc.w aims at the first part, in the versus block's spare bytes (patches.GAME_VERSUS: a
    jsr and a bra.w over 32 bytes), the rest at GAME.CO's end (end_at) - the 32X build appends its
    select screen's payload after GAME.CO and must end below $28000: a few dozen bytes left. A Contest
    win by an MK player 1, every third (a ladder position in THIRDS; every_win: any) -> TYM.CO, by
    STATS.CO's own loader (SUB $B3B4: file $93 to $34000, jsr $3400A) with STATS.CO's entry pointed
    at TYM.CO (TYM.CO puts it back); then the next match. -> (versus part, end part)."""
    v = Asm(VERSUS_HOLE)
    v.w(0x0C6E, 7, 0x1438)                    # cmpi.w #7,$1438(a6)  the Contest
    v.bcc(0x66, 'next')
    v.w(0x302E, 0x1428)                       # move.w $1428(a6),d0  player 1's slot
    v.w(0x223C); v.l(MK_SLOTS)                # move.l #mk,d1
    v.w(0x0101)                               # btst d0,d1           an MK fighter
    v.bcc(0x67, 'next')
    v.jmp(0x14000 + end_at)
    v.label('next')
    v.w(0x6000, (NEXT_MATCH - (VERSUS_HOLE + len(v.out) + 2)) & 0xFFFF)   # bra.w $14900
    e = Asm(0x14000 + end_at)
    e.w(0x302E, 0x1C04)                       # move.w $1C04(a6),d0  wins in the ladder
    e.w(0x223C); e.l(0xFFFFFFFF if every_win else THIRDS)   # move.l #thirds,d1
    e.w(0x0101)                               # btst d0,d1
    e.bcc(0x67, 'next')
    e.w(0x303C, STATS_ID)                     # move.w #$93,d0
    e.jsr(FREE)                               # (its mark cleared: another load of the id is refused)
    e.w(0x23FC); e.l(lba); e.l(FILES + 8 * STATS_ID)        # move.l #lba,entry      TYM.CO's place
    e.w(0x23FC); e.l(secs); e.l(FILES + 8 * STATS_ID + 4)   # move.l #sectors,entry+4
    e.jsr(STATS_LOADER)
    e.label('next')
    e.jmp(NEXT_MATCH)
    return v.build(), e.build()


def install(ec, every_win=False):
    co, blocks, fighters = files()
    # (each file opens with EC's module header: the loader reads any other start as resource chunks)
    blocks = [HEADER + b for b in blocks]
    fighters = [HEADER + f for f in fighters]
    block_at = BASE + sectors(len(co)) * 2048
    fighter_at = block_at + max(sectors(len(b)) for b in blocks) * 2048
    assert fighter_at + max(sectors(len(f)) for f in fighters) * 2048 <= TOP, hex(fighter_at)
    block_at, fighter_at = block_at + len(HEADER), fighter_at + len(HEADER)   # (their data)
    ext = []
    for i, b in enumerate(blocks):
        ext.append((ec.add_file(f'TYMB{i}.BIN', b), sectors(len(b))))
    for i, f in enumerate(fighters):
        ext.append((ec.add_file(f'TYMF{i}.BIN', f), sectors(len(f))))
    for i, b in enumerate(sound_files()):
        b = HEADER + b
        assert block_at - len(HEADER) + sectors(len(b)) * 2048 <= TOP, f'TYMS{i}.BIN: no room'
        ext.append((ec.add_file(f'TYMS{i}.BIN', b), sectors(len(b))))
    st_lba, st_size = ec.files()['STATS.CO']
    stats = (st_lba, sectors(st_size))              # (as EC's file table has it: the LBA, the sectors)
    co2, _, _ = files(ext, block_at, fighter_at, stats)
    assert len(co2) == len(co)
    lba = ec.add_file(NAME, co2)
    game = ec.read_file('GAME.CO')
    assert game[GAME_WON:GAME_WON + 8] == bytes.fromhex('6100023a' '6400fedc'), game[GAME_WON:GAME_WON + 8].hex()
    hole = VERSUS_HOLE - 0x14000
    assert game[hole - 4:hole] == bytes.fromhex('60000022') and not any(game[hole:hole + VERSUS_ROOM]), \
        "GAME.CO: the versus block's spare bytes aren't there (patches.pit_card's jsr + bra.w)"
    at = (len(game) + 1) & ~1
    part1, part2 = hook(at, lba, sectors(len(co2)), every_win)
    assert len(part1) <= VERSUS_ROOM, f'the hook\'s first part: {len(part1)} bytes, room {VERSUS_ROOM}'
    ec.patch_file('GAME.CO', hole, part1, expect=bytes(len(part1)))
    ec.replace_file('GAME.CO', ec.read_file('GAME.CO') + bytes(at - len(game)) + part2)
    bcc = (VERSUS_HOLE - (0x14000 + GAME_WON + 6)) & 0xFFFF       # bcc.w: the won match to the first part
    ec.patch_file('GAME.CO', GAME_WON + 4, bytes.fromhex('6400') + bcc.to_bytes(2, 'big'), expect=bytes.fromhex('6400fedc'))
    return lba, len(co2), 0x14000 + at
