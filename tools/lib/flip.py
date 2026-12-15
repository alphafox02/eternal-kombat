# SPDX-License-Identifier: MIT
"""The flip: Chin Wo back in Raiden's place (docs/research/flip_plan.md).

A second build without Raiden (patches.MK_SPECS less him: EK_DROP=raiden) is the game with Chin Wo in
his slot, EC's own, and every other fighter's throws, grabs and finishers on him as the build makes
them for an EC fighter. Its files that differ from this build's go on the disc in FLIP.PAK; switching
the flip on points EC's file table (PRG $12E9E, 8 bytes a file id: sector, sectors) at them and puts
SUB.BIN's few differing bytes in place (SUB.BIN stays in RAM); off puts this build's back. Nothing
else changes: with the flip off the game runs as before.

When: the fight loader (SUB $AD2C, each fight's files) checks the flip's mode byte against what is
applied; if they differ it reads the flip module (FLIP.PAK's first sectors) to $43C00 (idle in fights:
docs/research/engine_room_research.md) and runs it: the file table entries and SUB's bytes for the
mode. The module is read again for every switch, so nothing has to stay at $43C00.

Disc sectors inside files (the stage packs' records, the Senator's SEN1.OD helper: mkstages) are the
variant disc's in the variant's files: they are translated to this disc's (a file's own sector, or its
place in FLIP.PAK).

    MODE byte: the flip code's first byte (FLIP_AT: the target of the bsr at $AD2C, less 2); APPLIED
    the next. 0 = off, 1 = Chin Wo.
"""
import difflib, os, subprocess, sys
from inputs import ROOT

KEY = 'raiden'                    # the MK fighter whose slot flips (Chin Wo's)
VARIANT_ENV = 'EK_FLIP_VARIANT'   # set in the variant build: no flip of its own
MODULE_AT = 0x43C00               # PRG RAM: the module, only while it runs
LOADER = 0xAD2C                   # SUB: the fight loader's first instruction: lea $AF68(pc),a0
LOADER_OLD = bytes.fromhex('41fa023a')
LOAD = 0x65C8                     # SUB: load file d0 (to -$6E70(a6) when set)
FILE_TABLE = 0x12E9E              # PRG RAM: EC's file table (8 bytes a file id)
FILE_TABLE_END = FILE_TABLE + 8 * 308
CACHE = -0x734C                   # (a6): a loaded file's pointer, 4 bytes a file id: a set one is not loaded again
DEST = -0x6E70                    # (a6): the next load's destination
PACK_OFF = {}                     # name -> (byte offset in FLIP.PAK, size): its copy there (patches.cd_times)
CD_TAGS = ((0x454B4D55, 36), (0x454B5046, 64))   # mkinputs.MUSIC_TAG, ecstage.PIT_SOUND_TAG: the disc times
                                  # after them (patches.cd_times: written last, for this disc, copies too)
BORROW = 0x48                     # the file id whose entry the module's read borrows (PLYR.CO; put back)
UNLOCK = (0xBC6C - 0x6000, 0xBC84 - 0x6000)   # SUB: move.l #mask,$1CC8(a6) / $14A4(a6), the select grid's
                                  # unlocked slots (the variant's lacks the flipped slot's bit): run at start-up
                                  # unless $142D bit 0 is set (a reset with the variant's bytes would lock it)


def variant_disc(found):
    """Build the game without KEY (a subprocess: patches reads EK_DROP when imported) -> its cue."""
    out = os.path.join(ROOT, 'build', 'flip_work', KEY)
    env = dict(os.environ, EK_DROP=KEY, **{VARIANT_ENV: '1'})
    log = os.path.join(ROOT, 'build', 'flip_work', f'{KEY}.log')
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with open(log, 'w') as f:
        r = subprocess.run([sys.executable, '-P', '-E', os.path.join(ROOT, 'tools', 'build.py'), '--out', out],
                           env=env, stdout=f, stderr=subprocess.STDOUT)
    if r.returncode:
        raise SystemExit(f'flip: the build without {KEY} failed (see {os.path.relpath(log, ROOT)})')
    return os.path.join(out, 'Eternal Kombat.cue')


class Sectors:
    """Translate a variant-disc sector to this disc's: through the file it falls in."""
    def __init__(self, vfiles, where):
        self.spans = sorted((lba, (size + 2047) // 2048, name) for name, (lba, size) in vfiles.items() if size)
        self.where = where            # name -> this disc's sector for it (its own, or its place in FLIP.PAK)

    def __call__(self, v):
        import bisect
        i = bisect.bisect_right(self.spans, (v, 1 << 30, '')) - 1
        if i >= 0:
            lba, n, name = self.spans[i]
            if lba <= v < lba + n and name in self.where:
                return self.where[name] + v - lba
        return None


def translated(norm, var, sectors):
    """var with each 4-byte disc sector that differs from norm's only as a sector (the same file, the same
    place in it) given norm's value. Aligned through a byte diff (code may have moved)."""
    out = bytearray(var)
    if len(norm) == len(var):             # (same size: in place)
        ops, i = [], 0
        while i < len(norm):
            if norm[i] != var[i]:
                j = i
                while j < len(norm) and norm[j] != var[j]:
                    j += 1
                ops.append(('replace', i, j, i, j))
                i = j
            else:
                i += 1
    elif max(len(norm), len(var)) > 65536:
        return bytes(out)                 # (art and the like: no disc sectors in them)
    else:
        ops = difflib.SequenceMatcher(None, norm, var, autojunk=False).get_opcodes()
    for op, i1, i2, j1, j2 in ops:
        if op != 'replace' or i2 - i1 != j2 - j1:
            continue
        for d in range(-3, i2 - i1):          # every long overlapping the run
            a, b = i1 + d, j1 + d
            if a < 0 or b < 0 or a + 4 > len(norm) or b + 4 > len(var):
                continue
            n, v = int.from_bytes(norm[a:a + 4], 'big'), int.from_bytes(out[b:b + 4], 'big')
            if n != v and sectors(v) == n:
                out[b:b + 4] = norm[a:a + 4]
    return bytes(out)


def runs(norm, var, skip):
    """[(offset, normal bytes, variant bytes)]: where two same-size images differ (runs within 8 bytes
    joined), none inside skip [(start, end)]."""
    out, i = [], 0
    while i < len(norm):
        if norm[i] == var[i] or any(s <= i < e for s, e in skip):
            i += 1
            continue
        j = i
        while j < len(norm) and not any(s <= j < e for s, e in skip) and \
                (norm[j] != var[j] or any(norm[k] != var[k] for k in range(j, min(j + 8, len(norm))))):
            j += 1
        out.append((i, norm[i:j], var[i:j]))
        i = j
    return out


def module(entries, sub_runs):
    """The module at MODULE_AT: 0.l (the load's chunk walk stops), apply (d0.b: 0 this build, 1 the
    variant: file table entries, SUB's bytes; interrupts off while it writes), its tables."""
    import mkinputs
    a = mkinputs.Asm(MODULE_AT)
    a.l(0)
    a.label('apply')
    a.w(0x48E7, 0xF0E0)                   # movem.l d0-d3/a0-a2,-(a7)
    a.w(0x40E7)                           # move.w sr,-(a7)
    a.w(0x007C, 0x0700)                   # ori.w #$0700,sr
    a.pcrel(0x41FA, 'ents')               # lea ents(pc),a0
    a.w(0x3218)                           # move.w (a0)+,d1      entries
    a.bcc(0x60, 'e_next')
    a.label('e_loop')
    a.w(0x3418)                           # move.w (a0)+,d2      file id
    a.w(0xE74A)                           # lsl.w #3,d2
    a.w(0x43F9); a.l(FILE_TABLE)          # lea FILE_TABLE,a1
    a.w(0xD2C2)                           # adda.w d2,a1
    a.w(0x4A00); a.bcc(0x67, 'e_n')       # tst.b d0; beq.s
    a.w(0x5088, 0x22D8, 0x22D8)           # addq.l #8,a0; move.l (a0)+,(a1)+ (x2)   the variant's
    a.bcc(0x60, 'e_next')
    a.label('e_n')
    a.w(0x22D8, 0x22D8, 0x5088)           # this build's; addq.l #8,a0
    a.label('e_next')
    a.dbra(1, 'e_loop')
    a.w(0x3218)                           # move.w (a0)+,d1      runs
    a.bcc(0x60, 'r_next')
    a.label('r_loop')
    a.w(0x2258)                           # movea.l (a0)+,a1     address
    a.w(0x3418)                           # move.w (a0)+,d2      bytes
    a.w(0x3602, 0x5243, 0x0243, 0xFFFE)   # move.w d2,d3; addq.w #1,d3; andi.w #-2,d3   (each copy even)
    a.w(0x2448)                           # movea.l a0,a2
    a.w(0x4A00); a.bcc(0x67, 'r_copy')    # tst.b d0; beq.s
    a.w(0xD4C3)                           # adda.w d3,a2         the variant's
    a.label('r_copy')
    a.w(0x5342)                           # subq.w #1,d2
    a.label('c_loop')
    a.w(0x12DA)                           # move.b (a2)+,(a1)+
    a.dbra(2, 'c_loop')
    a.w(0xD0C3, 0xD0C3)                   # adda.w d3,a0 (x2)
    a.label('r_next')
    a.dbra(1, 'r_loop')
    a.w(0x46DF)                           # move.w (a7)+,sr
    a.w(0x4CDF, 0x070F)                   # movem.l (a7)+,d0-d3/a0-a2
    a.w(0x4E75)
    if len(a.out) & 1:
        a.out += b'\0'
    a.label('ents')
    a.w(len(entries))
    for fid, n, v in entries:
        a.w(fid); a.l(n[0]); a.l(n[1]); a.l(v[0]); a.l(v[1])
    a.w(len(sub_runs))
    for at, n, v in sub_runs:
        a.l(at); a.w(len(n))
        pad = b'\0' * (len(n) & 1)
        a.out += n + pad + v + pad
    return a.build(), MODULE_AT + a.labels['apply']


def hook_code(org, mod_lba, mod_secs, apply, sync):
    """In SUB (org: the room after mkstages' code): mode, applied, flipchk (bsr'd from LOADER); menuload
    (jsr'd for the menus' GAME.DAT load: the load, then the select switch's sync, now in memory)."""
    import mkinputs
    a = mkinputs.Asm(org)
    a.label('mode'); a.out += b'\0'
    a.label('applied'); a.out += b'\0'
    a.label('flipchk')
    a.pcrel(0x103A, 'mode')               # move.b mode(pc),d0
    a.pcrel(0xB03A, 'applied')            # cmp.b applied(pc),d0
    a.bccw(0x67, 'done')
    a.w(0x48E7, 0xFFFE)                   # movem.l d0-d7/a0-a6,-(a7)
    a.w(0x45EE, (CACHE + 4 * BORROW) & 0xFFFF)   # lea cache(a6),a2   the borrowed id's
    a.w(0x2F12, 0x4292)                   # move.l (a2),-(a7); clr.l (a2)
    a.w(0x47F9); a.l(FILE_TABLE + 8 * BORROW)    # lea entry,a3
    a.w(0x2F13, 0x2F2B, 0x0004)           # move.l (a3),-(a7); move.l 4(a3),-(a7)
    a.w(0x26BC); a.l(mod_lba)             # move.l #lba,(a3)
    a.w(0x277C); a.l(mod_secs); a.w(0x0004)      # move.l #sectors,4(a3)
    a.w(0x2D7C); a.l(MODULE_AT); a.w(DEST & 0xFFFF)   # move.l #MODULE_AT,dest(a6)
    a.w(0x303C, BORROW)                   # move.w #BORROW,d0
    a.jsr(LOAD)
    a.w(0x55C7)                           # scs d7               (not read: no switch)
    a.w(0x42AE, DEST & 0xFFFF)            # clr.l dest(a6)
    a.w(0x275F, 0x0004, 0x269F, 0x249F)   # entry and cache back
    a.w(0x4A07); a.bcc(0x66, 'fail')      # tst.b d7; bne.s
    a.pcrel(0x103A, 'mode')               # move.b mode(pc),d0
    a.jsr(apply)
    a.pcrel(0x41FA, 'applied')            # lea applied(pc),a0
    a.w(0x1080)                           # move.b d0,(a0)
    a.label('fail')
    a.w(0x4CDF, 0x7FFF)                   # movem.l (a7)+,d0-d7/a0-a6
    a.label('done')
    a.w(0x41F9); a.l(0xAF68)              # lea $AF68,a0   (the instruction the bsr took the place of)
    a.w(0x4E75)
    a.label('menuload')
    a.jsr(LOAD)
    a.jmp(sync)                           # (its rts returns to the load's caller)
    return a.build(), org + a.labels['flipchk'], org + a.labels['menuload']


HOOK_ROOM = 128                   # bytes at mkstages.ROOM_FREE's start for hook_code; the variant's own code after
VEND_PACK = 'CWVEND.PAK'          # the variant's: Chin Wo's own Vendetta files (EC's), read by vload
VEND_IDS = (0xE6, 0xE7)           # CHW.VC, CHW.VD: in both builds Kano's and Sub-Zero's death art (mkdeath.FILES)
VEND_SITES = (0x1D754, 0x1D770)   # CHW.CO (at $1B000): his Vendetta's jsr $6CC6 for each


def variant_patch(ec, found):
    """In the build without Raiden: Chin Wo's Vendetta reads his own CHW.VC / .VD (EC's, in VEND_PACK) -
    the file ids hold MK fighters' death art, which a fight with him may load too. vload, in SUB after
    HOOK_ROOM: the file's table entry pointed at VEND_PACK for the read (jsr $65C8), then put back."""
    import mkstages, mkinputs
    vc, vd = mkstages.stock_file('CHW.VC'), mkstages.stock_file('CHW.VD')
    svc = (len(vc) + 2047) // 2048
    lba = ec.add_file(VEND_PACK, vc + bytes(-len(vc) % 2048) + vd)
    org = mkstages.ROOM_FREE[0] + HOOK_ROOM
    a = mkinputs.Asm(org)
    a.label('vload')
    a.w(0x48E7, 0x4040)                   # movem.l d1/a1,-(a7)
    a.w(0x3200, 0xE749)                   # move.w d0,d1; lsl.w #3,d1
    a.w(0x43F9); a.l(FILE_TABLE)          # lea FILE_TABLE,a1
    a.w(0xD2C1)                           # adda.w d1,a1
    a.w(0x2F11, 0x2F29, 0x0004)           # move.l (a1),-(a7); move.l 4(a1),-(a7)
    a.w(0x0C40, VEND_IDS[0]); a.bcc(0x66, 'vd')   # cmpi.w #CHW.VC,d0; bne.s
    a.w(0x22BC); a.l(lba)                 # move.l #lba,(a1)
    a.w(0x237C); a.l(svc); a.w(4)         # move.l #sectors,4(a1)
    a.bcc(0x60, 'go')
    a.label('vd')
    a.w(0x22BC); a.l(lba + svc)
    a.w(0x237C); a.l((len(vd) + 2047) // 2048); a.w(4)
    a.label('go')
    a.w(0x2F09)                           # move.l a1,-(a7)      ($65C8's chunk walk takes a1)
    a.jsr(0x65C8)
    a.w(0x225F)                           # movea.l (a7)+,a1
    a.w(0x235F, 0x0004, 0x229F)           # move.l (a7)+,4(a1); move.l (a7)+,(a1)
    a.w(0x4CDF, 0x0202)                   # movem.l (a7)+,d1/a1
    a.w(0x4E75)
    code = a.build()
    assert org + len(code) <= mkstages.ROOM_FREE[1], 'flip: vload past the room'
    ec.patch_file('SUB.BIN', org - 0x6000, code, expect=bytes(len(code)))
    for site in VEND_SITES:
        ec.patch_file('CHW.CO', site - 0x1B000, bytes.fromhex('4eb9') + org.to_bytes(4, 'big'),
                      expect=bytes.fromhex('4eb900006cc6'))
    print(f'        Chin Wo\'s Vendetta reads his own files ({VEND_PACK} at {lba}; vload at ${org:X})')


# The select screen (GAME.CO, at $14000 while the menus run: the same code in this build's and the
# variant's): A on Raiden's square switches the mode byte, and the square's icon, the versus screen's
# name, palette and portrait follow it, from RAM (no disc read: the select screen's music plays on).
# The switch's code and both sets ride at GAME.DAT's end: it is read whole on every visit to the menus
# (to $51800, its end in word RAM at $8D878, nothing there until a fight loads player 1's art: seen),
# so GAME.CO only gets four hooks in place (its end is the 32X build's: tools/x32).
SEL_INIT = (0x1FDA0, 0x1FDFC)     # each player's cursor task: lea $21620(pc),a0; move.b (a0,d2.w),d2
SEL_INIT_OLD = (bytes.fromhex('41fa187e14302000'), bytes.fromhex('41fa182214302000'))
SEL_LOOP = ((0x1FDEE, 0xA41), (0x1FE4A, 0xA3F))  # its jmp $68CA (no press this frame), its pad's new presses
SEL_LOOP_OLD = bytes.fromhex('4ef9000068ca')
SEL_IDX = 17                      # Raiden's / Chin Wo's id - 2 ($9E(a5): the cursor's fighter)
MENU_LOADS = (0x70EE, 0x71CE)     # SUB: the menus' load of GAME.DAT (after GAME.CO): jsr $65C8
MENU_LOAD_OLD = bytes.fromhex('4eb9000065c8')
CELL_MAP = 0x21620                # GAME.CO: id - 2 -> select cell
NAME_PTR = 0x21B1C + 4 * SEL_IDX  # GAME.CO: the versus screen's name pointer
VS_PAL = 0x220A8 + 32 * SEL_IDX   # GAME.CO: the versus portrait's palette
DAT_RAM = 0x51800                 # GAME.DAT in RAM on the menus (from $80000 in word RAM)
ICON_DAT = 0x1FAC8 + 0x300 * (SEL_IDX - 7)        # GAME.DAT: the select icon (resource $10C)
ICON_TILE = 1 + 24 * SEL_IDX      # its first tile in resource $10C's (a blank first, then 24 tiles an icon)
TILE_BASE = -0x6108               # (a6): resource $10C's first tile in VRAM (-$6320(a6) + 2 * $10C: placed
                                  # where the VRAM heap has room, so not the same on every visit)
PORT_DAT = 0x33604 + 0xEA0 * (SEL_IDX - 17)        # GAME.DAT: the versus portrait (ids 19+: word RAM)
VRAM_COPY = 0xCE1A                # SUB: d0 source, d1 VRAM address, d2 bytes: queued for the next frame
VRAM_COPY_OLD = bytes.fromhex('48e7c0e42a6e932c')
HOME_STAGE = 0x14C28 + 2 * SEL_IDX                 # GAME.CO: the slot's home stage (patches.GAME_HOME_STAGES)
TYM_MASK = 0x14942 + 14           # GAME.CO: Test Your Might's MK slots (tym.VERSUS_HOLE: cmpi, bne, move.w, move.l #mk,d1)
CO_RUNS = ((NAME_PTR, 4), (VS_PAL, 32), (HOME_STAGE, 2), (TYM_MASK, 4))   # GAME.CO's bytes a set carries
SET_RUNS = sum(6 + n for _, n in CO_RUNS) + 6 + 4 + 4   # a set's runs (+ the stage pick's mask, the end)


def select_set(co, dat, sub, this_co, pick):
    """Raiden's slot's fighter in a build (co, dat, sub: its GAME.CO, GAME.DAT, SUB.BIN): runs (address.l,
    bytes.w, the bytes; a zero long ends them) - GAME.CO's CO_RUNS (the versus screen's name pointer and
    palette, his home stage, Test Your Might's MK slots) and the stage pick's MK slots in SUB (pick) - then
    his select icon and versus portrait. His name in this build's GAME.CO (this_co) at the same place (EC's
    own CHIN WO is)."""
    ptr = co[NAME_PTR - 0x14000:NAME_PTR - 0x14000 + 4]
    p = int.from_bytes(ptr, 'big') - 0x14000
    name = co[p:co.index(b'\0', p) + 1]
    assert this_co[p:p + len(name)] == name, f'flip: {name} not in this build\'s GAME.CO'
    assert co[TYM_MASK - 0x14002:TYM_MASK - 0x14000] == b'\x22\x3c', 'flip: Test Your Might\'s mask moved'
    out = b''
    for at, n, src, base in [(a, n, co, 0x14000) for a, n in CO_RUNS] + [(pick, 4, sub, 0x6000)]:
        assert n % 2 == 0
        out += at.to_bytes(4, 'big') + n.to_bytes(2, 'big') + src[at - base:at - base + n]
    return out + bytes(4) + dat[ICON_DAT:ICON_DAT + 0x300] + dat[PORT_DAT:PORT_DAT + 0xEA0]


def select_switch(co, dat, mode, sets):
    """(GAME.CO, GAME.DAT) with the select screen's switch: sets[0] shown for mode 0 (Raiden), sets[1]
    for 1; the switch's code and the sets appended to GAME.DAT, GAME.CO's hooks to it."""
    import mkinputs
    for at, old in zip(SEL_INIT, SEL_INIT_OLD):
        assert co[at - 0x14000:at - 0x14000 + 8] == old, hex(at)
    for at, _ in SEL_LOOP:
        assert co[at - 0x14000:at - 0x14000 + 6] == SEL_LOOP_OLD, hex(at)
    assert len(dat) % 2 == 0 and DAT_RAM + len(dat) < 0x8E000, 'flip: GAME.DAT grew'
    org = DAT_RAM + len(dat)
    a = mkinputs.Asm(org)
    a.label('init')                       # the cursor task's start: show the mode's set
    a.w(0x2F00)                           # move.l d0,-(a7)
    a.w(0x1039); a.l(mode)                # move.b mode,d0
    a.bccw(0x61, 'show')
    a.w(0x201F)                           # move.l (a7)+,d0
    a.w(0x41F9); a.l(CELL_MAP)            # lea CELL_MAP,a0      (the code it replaces)
    a.w(0x1430, 0x2000)                   # move.b (a0,d2.w),d2
    a.w(0x4E75)
    for n, (site, pad) in enumerate(SEL_LOOP):
        a.label(f'key{n}')                # each frame without a press the cursor's task ends here
        a.w(0x082E, 6, pad)               # btst #6,pad(a6)    (A)
        a.bcc(0x67, f'k{n}')
        a.bccw(0x61, 'toggle')
        a.label(f'k{n}')
        a.jmp(0x68CA)
    a.label('toggle')                     # on Raiden's square, neither player having picked it: switch
    a.w(0x0C6D, SEL_IDX, 0x9E); a.bcc(0x66, 'out')        # cmpi.w #17,$9E(a5); bne
    a.w(0x082E, 0, 0xAB7); a.bcc(0x67, 'p2')              # btst #0,$AB7(a6) (player 1 has picked); beq
    a.w(0x0C6E, SEL_IDX, 0x1428); a.bcc(0x67, 'out')      # cmpi.w #17,$1428(a6); beq
    a.label('p2')
    a.w(0x082E, 1, 0xAB7); a.bcc(0x67, 'go')              # btst #1,$AB7(a6) (player 2); beq
    a.w(0x0C6E, SEL_IDX, 0x142A); a.bcc(0x67, 'out')
    a.label('go')
    a.w(0x2F00)                           # move.l d0,-(a7)
    a.w(0x1039); a.l(mode)                # move.b mode,d0
    a.w(0x0A00, 1)                        # eori.b #1,d0
    a.w(0x13C0); a.l(mode)                # move.b d0,mode
    a.bccw(0x61, 'show')
    a.w(0x201F)
    a.label('out')
    a.w(0x4E75)
    a.label('sync')                       # the menus just loaded (SUB's menuload): the mode's set in RAM; the
    a.w(0x2F00)                           # icons' tiles are not in VRAM yet (they are sent from RAM later)
    a.w(0x1039); a.l(mode)                # move.b mode,d0
    a.w(0x0000, 0x0080)                   # ori.b #$80,d0      (no VRAM copy)
    a.bccw(0x61, 'show')
    a.w(0x201F, 0x4E75)                   # move.l (a7)+,d0; rts
    a.label('show')                       # d0 bit 0: the mode; bit 7: RAM only. Writes its set's name pointer,
    a.w(0x48E7, 0xE0E0)                   # palette, portrait, and icon (and its tiles when they change), unless
    a.w(0x1200, 0x0201, 1)                # 'shown' says they are: nothing at all then (the 32X build's select
    a.pcrel(0xB23A, 'shown')              # code missed the screen when the portrait was copied on every visit).
    a.bccw(0x67, 'shdone')                # move.b d0,d1; andi.b #1,d1; cmp.b shown(pc),d1; beq
    a.pcrel(0x41FA, 'shown')              # lea shown(pc),a0
    a.w(0x1081)                           # move.b d1,(a0)
    a.pcrel(0x43FA, 'set0')               # lea set0(pc),a1    (movem.l d0-d2/a0-a2,-(a7) above)
    a.w(0x0800, 0); a.bcc(0x67, 's1')     # btst #0,d0; beq
    a.pcrel(0x43FA, 'set1')
    a.label('s1')
    a.label('run')                        # the set's runs (the stage pick's mask among them: before the fight
    a.w(0x2219)                           #  applies the flip; the module's SUB runs write the same)
    a.bcc(0x67, 'icon')                   # move.l (a1)+,d1; beq
    a.w(0x2041, 0x3219, 0x5341)           # movea.l d1,a0; move.w (a1)+,d1; subq.w #1,d1
    a.label('rb'); a.w(0x10D9); a.dbra(1, 'rb')           # move.b (a1)+,(a0)+
    a.bcc(0x60, 'run')
    a.label('icon')
    a.w(0x41F9); a.l(DAT_RAM + ICON_DAT)  # lea icon,a0
    a.w(0x323C, 0x300 // 4 - 1)           # move.w #191,d1
    a.w(0x7400)                           # moveq #0,d2
    a.label('ic')
    a.w(0x2019, 0xB098)                   # move.l (a1)+,d0; cmp.l (a0)+,d0
    a.bcc(0x67, 'same')
    a.w(0x7401, 0x2140, 0xFFFC)           # moveq #1,d2; move.l d0,-4(a0)
    a.label('same'); a.dbra(1, 'ic')
    a.w(0x4A42); a.bcc(0x67, 'port')      # tst.w d2; beq
    a.w(0x4A2F, 3); a.bcc(0x6B, 'port')   # tst.b 3(a7); bmi    (the caller's d0, saved: RAM only)
    a.w(0x203C); a.l(DAT_RAM + ICON_DAT)  # move.l #icon,d0
    a.w(0x7200, 0x322E, TILE_BASE & 0xFFFF)   # moveq #0,d1; move.w TILE_BASE(a6),d1
    a.w(0x0641, ICON_TILE, 0xEB89)        # addi.w #ICON_TILE,d1; lsl.l #5,d1   (its VRAM address)
    a.w(0x343C, 0x300)                    # move.w #$300,d2
    a.jsr(VRAM_COPY)
    a.label('port')
    a.w(0x41F9); a.l(DAT_RAM + PORT_DAT)  # lea portrait,a0
    a.w(0x323C, 0xEA0 // 4 - 1)
    a.label('po'); a.w(0x20D9); a.dbra(1, 'po')
    a.label('shdone')
    a.w(0x4CDF, 0x0707)                   # movem.l (a7)+,d0-d2/a0-a2
    a.w(0x4E75)
    a.label('shown'); a.out += b'\0\0'   # the set in memory: 0 as GAME.CO and GAME.DAT load (Raiden's), both
    for n, st in enumerate(sets):
        a.label(f'set{n}')
        a.out += st
    code = a.build()
    assert org + len(code) <= 0x90000, 'flip: the select switch past its room'
    out = bytearray(co)
    for at2 in SEL_INIT:
        out[at2 - 0x14000:at2 - 0x14000 + 8] = bytes.fromhex('4eb9') + (org + a.labels['init']).to_bytes(4, 'big') + b'\x4e\x71'
    for n, (at2, _) in enumerate(SEL_LOOP):
        out[at2 - 0x14000:at2 - 0x14000 + 6] = bytes.fromhex('4ef9') + (org + a.labels[f'key{n}']).to_bytes(4, 'big')
    return bytes(out), dat + code, org, len(code), org + a.labels['sync']


def patch(ec, found):
    import mkstages
    from disc import Disc, ec_file_ids
    if os.environ.get(VARIANT_ENV):
        variant_patch(ec, found)
        return
    vcue = variant_disc(found)
    vd = Disc(vcue)
    sub = ec.read_file('SUB.BIN')
    assert sub[VRAM_COPY - 0x6000:VRAM_COPY - 0x6000 + 8] == VRAM_COPY_OLD, 'flip: SUB $CE1A moved'
    # the select screen's switch (the mode byte: hook_code's first, at the room's start). The variant's GAME.CO
    # and GAME.DAT differ from this build's only in Raiden's place's name, palette, icon and portrait: the
    # switch writes those for the mode each time the menus load (and on A), so the flip doesn't carry them
    # (the 32X build's GAME.CO, its payload at the end, is then the one in either mode)
    gco = ec.read_file('GAME.CO')
    vsub = vd.read_file('SUB.BIN')
    pm = mkstages.PICK_MASK - 0x6000
    assert sub[pm - 2:pm] == vsub[pm - 2:pm] == b'\x22\x3c', 'flip: the stage pick\'s mask not where it is in both'
    m0, m1 = int.from_bytes(sub[pm:pm + 4], 'big'), int.from_bytes(vsub[pm:pm + 4], 'big')
    assert m0 & ~m1 == 1 << SEL_IDX and not m1 & ~m0, (hex(m0), hex(m1))
    import patches, tym
    assert HOME_STAGE == 0x14000 + patches.GAME_HOME_STAGES + 2 * SEL_IDX and TYM_MASK == tym.VERSUS_HOLE + 14
    sets = [select_set(gco, ec.read_file('GAME.DAT'), sub, gco, mkstages.PICK_MASK),
            select_set(vd.read_file('GAME.CO'), vd.read_file('GAME.DAT'), vsub, gco, mkstages.PICK_MASK)]
    assert sets[0] != sets[1] and len(sets[0]) == len(sets[1])
    mode_at = mkstages.ROOM_FREE[0]
    gco, gdat, sel_org, sel_len, sync = select_switch(ec.read_file('GAME.CO'), ec.read_file('GAME.DAT'), mode_at, sets)
    ec.patch_file('GAME.CO', 0, gco)
    ec.replace_file('GAME.DAT', gdat)
    print(f'        select screen: A on Raiden\'s square, at GAME.DAT\'s end (${sel_org:X}, {sel_len} bytes)')
    ids = ec_file_ids(sub)
    nfiles, vfiles = ec.files(), vd.files()
    names = [n for n in ids if n in nfiles and n not in ('SUB.BIN', 'GAME.CO', 'GAME.DAT')]
    norm = {n: ec.read_file(n) for n in names}
    var = {n: vd.read_file(n) for n in names}
    extra = [n for n in vfiles if n not in nfiles]          # the variant's own files (VEND_PACK)
    for n in extra:
        names.append(n)
        norm[n] = b''
        var[n] = vd.read_file(n)
    for n in names:                       # the variant's disc times: zeros, as this build's are till cd_times
        b = bytearray(var[n])
        for tag, size in CD_TAGS:
            k = b.find(tag.to_bytes(4, 'big'))
            if k >= 0 and norm[n].find(tag.to_bytes(4, 'big')) >= 0:
                b[k + 4:k + 4 + size] = bytes(size)
        var[n] = bytes(b)
    vsub = vd.read_file('SUB.BIN')
    vd.close()
    # the files that differ, the variant's sectors translated (to this disc's, or to their place in
    # FLIP.PAK: after the module's msecs sectors; add_file appends to the data track at its end)
    base = ec.data.length
    msecs = 1
    for _ in range(4):
        where = {n: nfiles[n][0] for n in nfiles}
        for _ in range(8):
            tr = Sectors(vfiles, where)
            fixed = {n: translated(norm[n], var[n], tr) if norm[n] != var[n] else var[n] for n in names}
            diff = [n for n in names if fixed[n] != norm[n]]
            layout, o = {}, base + msecs
            for n in diff:
                layout[n] = o
                o += (len(fixed[n]) + 2047) // 2048
            new = {n: nfiles[n][0] for n in nfiles}
            new.update(layout)
            if new == where:
                break
            where = new
        else:
            raise SystemExit('flip: the files\' sectors did not settle')
        # SUB.BIN's bytes: same size, not the file table (built at boot)
        vs = bytearray(translated(sub, vsub, Sectors(vfiles, where)))
        if VEND_PACK in vfiles:               # (vload's sectors: new code, nothing of this build's to match)
            lo, hi = mkstages.ROOM_FREE[0] + HOOK_ROOM - 0x6000, mkstages.ROOM_FREE[1] - 0x6000
            v0 = vfiles[VEND_PACK][0]
            for k in range(lo, hi - 3, 2):
                x = int.from_bytes(vs[k:k + 4], 'big')
                if v0 <= x < v0 + (vfiles[VEND_PACK][1] + 2047) // 2048:
                    vs[k:k + 4] = (where[VEND_PACK] + x - v0).to_bytes(4, 'big')
        for o in UNLOCK:                      # the unlock mask stays this build's (the slot is selectable in both)
            assert sub[o:o + 2] == vs[o:o + 2] == b'\x2d\x7c', 'flip: the unlock mask moved'
            vs[o + 2:o + 6] = sub[o + 2:o + 6]
        vs = bytes(vs)
        vs = vs[:len(sub)].ljust(len(sub), b'\0')
        sub_runs = [(0x6000 + o, n, v) for o, n, v in runs(sub, vs, [(FILE_TABLE - 0x6000, FILE_TABLE_END - 0x6000)])]
        entries = [(ids.index(n), (nfiles[n][0], (len(norm[n]) + 2047) // 2048),
                    (where[n], (len(fixed[n]) + 2047) // 2048)) for n in diff if n not in extra]
        mod, apply = module(entries, sub_runs)
        if (len(mod) + 2047) // 2048 == msecs:
            break
        msecs = (len(mod) + 2047) // 2048
    pack = bytearray(mod + bytes(-len(mod) % 2048))
    for n in diff:
        PACK_OFF[n] = (len(pack), len(fixed[n]))
        pack += fixed[n] + bytes(-len(fixed[n]) % 2048)
    lba = ec.add_file('FLIP.PAK', bytes(pack))
    assert lba == base, (lba, base)
    print(f'        FLIP.PAK at {lba}: module {len(mod)} bytes, {len(diff)} files ({len(pack) // 2048} sectors): '
          + ' '.join(diff))
    print(f'        SUB.BIN: {len(sub_runs)} runs, {sum(len(n) for _, n, _ in sub_runs)} bytes')
    # the hook
    org, end = mkstages.ROOM_FREE
    code, chk, menuload = hook_code(org, lba, msecs, apply, sync)
    assert len(code) <= HOOK_ROOM, f'flip: hook {len(code)} bytes, HOOK_ROOM {HOOK_ROOM}'
    assert not [r for r in sub_runs if r[0] < org + HOOK_ROOM and r[0] + len(r[1]) > org], 'flip: a SUB run over the hook'
    assert org + len(code) <= end, f'flip: hook {len(code)} bytes, room {end - org}'
    ec.patch_file('SUB.BIN', org - 0x6000, code, expect=bytes(len(code)))
    d = chk - (LOADER + 2)
    ec.patch_file('SUB.BIN', LOADER - 0x6000, bytes.fromhex('6100') + (d & 0xFFFF).to_bytes(2, 'big'), expect=LOADER_OLD)
    for site in MENU_LOADS:
        assert not [r for r in sub_runs if r[0] < site + 6 and r[0] + len(r[1]) > site], 'flip: a SUB run over a menu load'
        ec.patch_file('SUB.BIN', site - 0x6000, bytes.fromhex('4eb9') + menuload.to_bytes(4, 'big'), expect=MENU_LOAD_OLD)
    print(f'        flipchk at ${chk:X} ({len(code)} bytes of {end - org}); mode byte ${org:X}')
