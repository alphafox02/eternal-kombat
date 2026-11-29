#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Test Your Might between Contest matches, for an MK fighter (MK CD's, tools/capture/mktymref.py).

EC has no such screen; this adds one as a file of its own, TYM.CO (loaded by its place on the disc:
FILES), over $34000 (where STATS.CO loads) and called at $3400A, like EC's statistics screen:
- the hook: GAME.CO's match loop, after a won match ($14A1E: bsr $14C5A, the winner; bcc.w the next
  match) calls hook(); a Contest win by an MK player 1 loads and runs TYM.CO, then the next match.
- the screen draws through the main CPU's command list (Word RAM $BDACE: the write pointer, $BDAD2
  the count; MAIN.BIN $FF083C runs it each frame): command $8C writes a rectangle of VRAM words
  (rows, columns, address, the words; rows $80 bytes apart: plane rows), $04 a VDP register.
- a frame: SUB $C0FA (d0 = frames - 1: runs the frame, the command list with it).
- the pad: the main CPU's raw word in the comm register $FF8010 ($80 Start).
"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mkinputs import Asm

BASE = 0x34000                     # where it loads (STATS.CO's place: free between matches)
ENTRY = BASE + 0x0A                # (after the module header, as EC's .CO files)
HEADER = bytes.fromhex('00000000' '0018' '00000000')
NAME = 'TYM.CO'

GAME_WON = 0x14A1E - 0x14000       # GAME.CO: bsr.w $14C5A (carry clear: player 1 won) ; bcc.w $14900 (the next match)
NEXT_MATCH = 0x14900
WINNER = 0x14C5A

QPTR, QCOUNT = 0xBDACE, 0xBDAD2    # the main CPU's command list: write pointer, count
QEND = 0xBFAD4                     # (MAIN.BIN: $BDAD4 - $BFAD4, 8 KB a frame)
FRAME = 0xC0FA                     # run d0 + 1 frames
LOAD = 0x65C8                      # load file d0 at -$6E70(a6)
PAD = 0x8010                       # (.w: $FF8010) the main CPU's raw pad word
SET_PALETTE = 0x69FC               # a0 colours, d0 .. d1 (inclusive) palette indices

PLANE_A, PLANE_B = 0x0000, 0x2000  # (EC's between matches: reg 2 = 0, reg 4 = 1, 64 x 32 cells)
TILES = 0x4000                     # our tiles from VRAM $4000 (tile $200)

# EC slot (id - 2) -> MK fighter (MK's numbering: 0 Johnny, 1 Kano, 2 Raiden, 3 Liu Kang, 4 Scorpion,
# 5 Sub-Zero, 6 Sonya)
MK_OF_SLOT = {18 - 2: 0, 13 - 2: 1, 19 - 2: 2, 12 - 2: 3, 22 - 2: 4, 20 - 2: 5, 17 - 2: 6}
MK_SLOTS = sum(1 << s for s in MK_OF_SLOT)


# ---------------------------------------------------------------------------
# the file
# ---------------------------------------------------------------------------
FILES = 0x12E9E                    # EC's file table (built at boot: per id the LBA, the sectors - longs)
STATS_ID = 0x93                    # STATS.CO's id: TYM.CO is loaded as it, its entry pointed at TYM.CO a moment
# (EC's ids are all taken - the names' table in SUB.BIN, full to $14000, can't take another - so TYM.CO
#  has no id of its own: it is on the disc (a directory record, for the tools) and loaded by its place)


# ---------------------------------------------------------------------------
# the module
# ---------------------------------------------------------------------------
def emit_queue_rect(a):
    """q_rect: a0 words, d4 columns - 1, d5 rows - 1, d7 VRAM address -> one $8C command.
    Uses d0-d2/a1."""
    a.label('q_rect')
    a.w(0x2279); a.l(QPTR)                    # movea.l QPTR,a1
    a.w(0x32FC, 0x008C)                       # move.w #$8C,(a1)+
    a.w(0x3004)                               # move.w d4,d0
    a.w(0x5240)                               # addq.w #1,d0
    a.w(0x3205)                               # move.w d5,d1
    a.w(0x5241)                               # addq.w #1,d1
    a.w(0xC0C1)                               # mulu.w d1,d0         words
    a.w(0x3400)                               # move.w d0,d2
    a.w(0xD040)                               # add.w d0,d0
    a.w(0x0640, 10)                           # addi.w #10,d0        the entry's length
    a.w(0x32C0)                               # move.w d0,(a1)+
    a.w(0x32C5)                               # move.w d5,(a1)+
    a.w(0x32C4)                               # move.w d4,(a1)+
    a.w(0x32C7)                               # move.w d7,(a1)+
    a.w(0x5342)                               # subq.w #1,d2
    a.label('q_cp')
    a.w(0x32D8)                               # move.w (a0)+,(a1)+
    a.dbra(2, 'q_cp')
    a.w(0x23C9); a.l(QPTR)                    # move.l a1,QPTR
    a.w(0x5279); a.l(QCOUNT)                  # addq.w #1,QCOUNT
    a.w(0x4E75)


def emit_vdp_reg(a, value):
    """Queue a VDP register write (command $04: the word to the control port). Uses a1."""
    mark(a)
    a.w(0x2279); a.l(QPTR)                    # movea.l QPTR,a1
    a.w(0x32FC, 0x0004)                       # move.w #4,(a1)+
    a.w(0x32FC, 0x0006)                       # move.w #6,(a1)+
    a.w(0x32FC, value)                        # move.w #value,(a1)+
    a.w(0x23C9); a.l(QPTR)                    # move.l a1,QPTR
    a.w(0x5279); a.l(QCOUNT)                  # addq.w #1,QCOUNT


MARK = 0x3FFFE                     # (dev: a step counter, read after a crash)


def mark(a):
    a.w(0x5279); a.l(MARK)                    # addq.w #1,MARK


def frame(a, n=1):
    mark(a)
    a.w(0x303C, n - 1)                        # move.w #n-1,d0
    a.jsr(FRAME)


def rect(a, label, cols, rows, vram):
    a.pcrel(0x41FA, label)                    # lea label(pc),a0
    a.w(0x383C, cols - 1)                     # move.w #cols-1,d4
    a.w(0x3A3C, rows - 1)                     # move.w #rows-1,d5
    a.w(0x3E3C, vram)                         # move.w #vram,d7
    a.bsr_back('q_rect')


def module(seconds=10):
    """Step 1: the screen shows a test card (two tiles, a checkerboard) until Start or seconds."""
    a = Asm(ENTRY)
    a.bccw(0x60, 'main')
    emit_queue_rect(a)
    a.label('main')
    a.w(0x48E7, 0xFFFE)                       # movem.l d0-d7/a0-a6,-(sp)
    a.w(0x33FC, 0x100); a.l(MARK)             # move.w #$100,MARK
    a.w(0x4DF9); a.l(0x30000)                 # lea $30000,a6
    frame(a)                                  # (Word RAM, the command list's, is the sub CPU's again after a frame)
    for v in (0x8200 | PLANE_A >> 10, 0x8400 | PLANE_B >> 13, 0x9001, 0x8B00):
        emit_vdp_reg(a, v)
    a.w(0x426E, 0xB070)                       # clr.w -$4F90(a6)     (the scroll: as STATS' set-up)
    a.w(0x426E, 0xB074)                       # clr.w -$4F8C(a6)
    rect(a, 'tiles', 32, 1, TILES)            # two tiles
    frame(a)
    for p in (PLANE_A, PLANE_B):              # the planes: 64 x 28, half a plane a frame
        for half in (0, 1):
            rect(a, 'blank' if p == PLANE_A else 'checker', 64, 14, p + half * 14 * 0x80)
            frame(a)
    a.pcrel(0x41FA, 'pal')                    # lea pal(pc),a0
    a.w(0x7000)                               # moveq #0,d0
    a.w(0x720F)                               # moveq #15,d1
    a.jsr(SET_PALETTE)
    a.w(0x3C3C, 60 * seconds)                 # move.w #frames,d6
    a.w(0x7AFF)                               # moveq #-1,d5         the pad before (all held: no press yet)
    a.label('wait')
    frame(a)
    a.w(0x3038, PAD)                          # move.w $8010.w,d0
    a.pcrel(0x41FA, 'padlog')                 # lea padlog(pc),a0
    a.w(0x3080)                               # move.w d0,(a0)       (for the tests)
    a.w(0x3200)                               # move.w d0,d1
    a.w(0x4645)                               # not.w d5
    a.w(0xC245)                               # and.w d5,d1          pressed now, not before
    a.w(0x3A00)                               # move.w d0,d5
    a.w(0x0C46, 60 * seconds - 60)            # cmpi.w #frames-60,d6 (the first second: no)
    a.bcc(0x6C, 'next')                       # bge next
    a.w(0x0801, 7)                            # btst #7,d1           Start
    a.bcc(0x66, 'done')
    a.label('next')
    a.dbra(6, 'wait')
    a.label('done')
    a.w(0x4CDF, 0x7FFF)                       # movem.l (sp)+,d0-d7/a0-a6
    a.w(0x4E75)
    a.label('padlog')
    a.w(0)
    a.label('pal')
    a.w(0x000, 0x00E, 0x0E0, *([0x0EE] * 13))
    a.label('tiles')
    a.out += bytes([0x11] * 32) + bytes([0x22] * 32)
    a.label('checker')
    t = TILES // 32
    for y in range(14):
        a.w(*[t + ((x // 2 + y // 2) & 1) for x in range(64)])
    a.label('blank')
    a.w(*([0] * (64 * 14)))
    return HEADER + a.build()


def hook(game_len, lba, secs, every_win=False):
    """GAME.CO: (at its end, game_len) the match loop's 'player 1 won' becomes jsr here: the winner
    as before; a Contest win by an MK player 1, every third (every_win: each) -> TYM.CO; then the
    next match."""
    at = (game_len + 1) & ~1
    a = Asm(0x14000 + at)
    a.jsr(WINNER)                             # jsr $14C5A          who won (carry set: player 2)
    a.bcc(0x65, 'lost')                       # bcs lost
    a.w(0x48E7, 0xFFFE)                       # movem.l d0-d7/a0-a6,-(sp)
    a.w(0x0C6E, 7, 0x1438)                    # cmpi.w #7,$1438(a6)  the Contest
    a.bcc(0x66, 'out')
    a.w(0x302E, 0x1428)                       # move.w $1428(a6),d0  player 1's slot
    a.w(0x0C40, 31)                           # cmpi.w #31,d0
    a.bcc(0x62, 'out')                        # bhi out
    a.w(0x223C); a.l(MK_SLOTS)                # move.l #mk,d1
    a.w(0x0101)                               # btst d0,d1
    a.bcc(0x67, 'out')                        # an MK fighter
    if not every_win:
        a.w(0x302E, 0x1C04)                   # move.w $1C04(a6),d0  wins in the ladder
        a.w(0x0C40, 0x31)                     # cmpi.w #$31,d0      (the bosses)
        a.bcc(0x6C, 'out')                    # bge out
        a.w(0x48C0)                           # ext.l d0
        a.w(0x80FC, 3)                        # divu.w #3,d0
        a.w(0x4840)                           # swap d0             the remainder
        a.w(0x4A40)                           # tst.w d0
        a.bcc(0x66, 'out')
    a.w(0x41F9); a.l(FILES + 8 * STATS_ID)    # lea STATS.CO's entry,a0
    a.w(0x2F10)                               # move.l (a0),-(sp)
    a.w(0x2F28, 4)                            # move.l 4(a0),-(sp)
    a.w(0x20BC); a.l(lba)                     # move.l #lba,(a0)      TYM.CO's place
    a.w(0x217C); a.l(secs); a.w(4)            # move.l #secs,4(a0)
    a.w(0x303C, STATS_ID)                     # move.w #id,d0
    a.w(0x2D7C); a.l(BASE); a.w(0x9190)       # move.l #BASE,-$6E70(a6)
    a.jsr(LOAD)
    a.w(0x42AE, 0x9190)                       # clr.l -$6E70(a6)
    a.w(0x41F9); a.l(FILES + 8 * STATS_ID)    # lea the entry,a0      back as it was
    a.w(0x215F, 4)                            # move.l (sp)+,4(a0)
    a.w(0x209F)                               # move.l (sp)+,(a0)
    a.jsr(ENTRY)
    a.label('out')
    a.w(0x4CDF, 0x7FFF)                       # movem.l (sp)+,d0-d7/a0-a6
    a.w(0x588F)                               # addq.l #4,sp        (not back: the next match)
    a.jmp(NEXT_MATCH)
    a.label('lost')
    a.w(0x4E75)                               # rts: on at $14A26, as a bcc not taken
    return at, a.build()


RESERVE = 24 * 2048                # TYM.CO's room on the disc (loaded whole: $34000 - $40000; the sub CPU's stack is at ~$43800)


def install(ec, every_win=False):
    data = module()
    assert len(data) <= RESERVE, len(data)
    data = data.ljust(RESERVE, b'\0')
    lba = ec.add_file(NAME, data)
    secs = (len(data) + 2047) // 2048
    game = ec.read_file('GAME.CO')
    assert game[GAME_WON:GAME_WON + 8] == bytes.fromhex('6100023a' '6400fedc'), game[GAME_WON:GAME_WON + 8].hex()
    at, code = hook(len(game), lba, secs, every_win)
    ec.replace_file('GAME.CO', game + bytes(at - len(game)) + code)
    ec.patch_file('GAME.CO', GAME_WON, bytes.fromhex('4eb9') + (0x14000 + at).to_bytes(4, 'big') + bytes.fromhex('4e71'),
                  expect=bytes.fromhex('6100023a6400fedc'))
    return lba, len(data), 0x14000 + at
