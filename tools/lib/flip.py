# SPDX-License-Identifier: MIT
"""The flip: Chin Wo back in Raiden's place, the Senator in Scorpion's (docs/research/flip_plan.md).

Each square switches on its own: the mode byte has a bit a square (SQUARES: 1 Chin Wo, 2 the Senator),
so four modes. For each mode but 0 a build without those MK fighters (patches.MK_SPECS less them:
EK_DROP=raiden,scorpion) is the game with EC's own fighters in their slots, and every other fighter's
throws, grabs and finishers on them as the build makes them for an EC fighter. Their files that differ
from this build's go on the disc in FLIP.PAK (one copy of each different file, whichever modes share it);
a mode points EC's file table (PRG $12E9E, 8 bytes a file id: sector, sectors) at its copies and puts its
SUB.BIN bytes in place (SUB.BIN stays in RAM); mode 0 puts this build's back. Nothing else changes: with
the flip off the game runs as before.

When: the fight loader (SUB $AD2C, each fight's files) checks the flip's mode byte against what is
applied; if they differ it reads the flip module (FLIP.PAK's first sectors) to $43C00 (idle in fights:
docs/research/engine_room_research.md) and runs it: the file table entries and SUB's bytes for the
mode. The module is read again for every switch, so nothing has to stay at $43C00.

Disc sectors inside files (the stage packs' records, the Senator's SEN1.OD helper: mkstages; the
Vendetta loaders' packs: VLOAD_TAG; an MK fighter's fatality poses, <HOST>SW.PAK: SWAP_TAG in his .PL's
tail) are the variant disc's in the variant's files: they are translated to this disc's (a file's own
sector, or its place in FLIP.PAK).

    MODE byte: the flip code's first byte (FLIP_AT: the target of the bsr at $AD2C, less 2); APPLIED
    the next. Bit 0 Chin Wo, bit 1 the Senator.
"""
import difflib, os, subprocess, sys
from inputs import ROOT


class Square:
    """A select square that switches: the MK fighter's key (patches.MK_SPECS), the square (id - 2), EC's
    fighter's module, his Vendetta files (their ids: in this build MK fighters' death art, mkdeath.FILES)
    and the module's jsr $6CC6 for each (file offsets), the pack his own go in (the variant's), GAME.CO's
    bytes of his own beyond the name, palette and home stage."""
    def __init__(self, key, idx, who, mk, co, vend, sites, pack, co_runs=()):
        self.key, self.idx, self.who, self.mk, self.co, self.vend, self.sites, self.pack, self.co_runs = \
            key, idx, who, mk, co, vend, sites, pack, co_runs
        self.bit = 1 << len(SQUARES)


SQUARES = []
SQUARES.append(Square('raiden', 17, 'Chin Wo', 'Raiden', 'CHW.CO', (('CHW.VC', 0xE6), ('CHW.VD', 0xE7)),
                      (0x2754, 0x2770), 'CWVEND.PAK'))
SQUARES.append(Square('scorpion', 20, 'the Senator', 'Scorpion', 'SEN.CO', (('SEN.VC', 0xDA), ('SEN.VD', 0xDB)),
                      (0x1BE6, 0x1C02), 'SNVEND.PAK',
                      ((0x21966 + 2, 2),)))   # patches.VERSUS_SENATOR's cmpi: his versus portrait unmirrored
MODES = range(1, 1 << len(SQUARES))          # the variants' modes (0: this build)
VARIANT_ENV = 'EK_FLIP_VARIANT'   # set in the variant builds: no flip of their own
MODULE_AT = 0x43C00               # PRG RAM: the module, only while it runs
LOADER = 0xAD2C                   # SUB: the fight loader's first instruction: lea $AF68(pc),a0
LOADER_OLD = bytes.fromhex('41fa023a')
LOAD = 0x65C8                     # SUB: load file d0 (to -$6E70(a6) when set)
FILE_TABLE = 0x12E9E              # PRG RAM: EC's file table (8 bytes a file id)
FILE_TABLE_END = FILE_TABLE + 8 * 308
CACHE = -0x734C                   # (a6): a loaded file's pointer, 4 bytes a file id: a set one is not loaded again
DEST = -0x6E70                    # (a6): the next load's destination
PACK_OFF = {}                     # name -> [(byte offset in FLIP.PAK, size)]: its copies there (patches.cd_times)
CD_TAGS = ((0x454B4D55, 36), (0x454B5046, 64))   # mkinputs.MUSIC_TAG, ecstage.PIT_SOUND_TAG: the disc times
                                  # after them (patches.cd_times: written last, for this disc, copies too)
BORROW = 0x48                     # the file id whose entry the module's read borrows (PLYR.CO; put back)
UNLOCK = (0xBC6C - 0x6000, 0xBC84 - 0x6000)   # SUB: move.l #mask,$1CC8(a6) / $14A4(a6), the select grid's
                                  # unlocked slots (the variant's lacks the flipped slot's bit): run at start-up
                                  # unless $142D bit 0 is set (a reset with the variant's bytes would lock it)
VLOAD_TAG = b'EKVL'               # a variant module's Vendetta loader ends with it and its pack's sector
SWAP_TAG = b'EKSW'                # (mkinputs.SWAP_TAG) sw_load's: its SW.PAK's sector next, in his .PL's tail


def keys(mode):
    return [q.key for q in SQUARES if mode & q.bit]


def variant_discs(found):
    """Build the game without each mode's MK fighters, side by side (subprocesses: patches reads EK_DROP
    when imported; each writes only its own build/flip_work/<keys>) -> {mode: its cue}."""
    procs = {}
    for m in MODES:
        name = '+'.join(keys(m))
        out = os.path.join(ROOT, 'build', 'flip_work', name)
        log = os.path.join(ROOT, 'build', 'flip_work', f'{name}.log')
        os.makedirs(os.path.dirname(log), exist_ok=True)
        env = dict(os.environ, EK_DROP=','.join(keys(m)), **{VARIANT_ENV: '1'})
        f = open(log, 'w')
        procs[m] = (subprocess.Popen([sys.executable, '-P', '-E', os.path.join(ROOT, 'tools', 'build.py'),
                                      '--out', out], env=env, stdout=f, stderr=subprocess.STDOUT), f, out, log)
    cues = {}
    for m, (p, f, out, log) in procs.items():
        r = p.wait()
        f.close()
        if r:
            raise SystemExit(f'flip: the build without {"+".join(keys(m))} failed (see {os.path.relpath(log, ROOT)})')
        cues[m] = os.path.join(out, 'Eternal Kombat.cue')
    return cues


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


@__import__('functools').lru_cache(maxsize=None)
def _opcodes(norm, var):
    """(the alignment of two files: the same on every pass of patch()'s layout, so it is worked out once)"""
    return difflib.SequenceMatcher(None, norm, var, autojunk=False).get_opcodes()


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
        ops = list(_opcodes(norm, var))
        # (a sector the byte diff splits - 0C 0A to 0A EC: delete 0C, keep 0A, insert EC - is no
        # same-size replace: the changes with less than a long's equal bytes between are joined, and
        # where the join is the same size in both, it is looked at as one)
        groups, cur = [], None
        for op, i1, i2, j1, j2 in ops:
            if op == 'equal':
                if cur and i2 - i1 >= 4:
                    groups.append(cur)
                    cur = None
                continue
            if cur:
                cur = [cur[0], i2, cur[2], j2]
            else:
                cur = [i1, i2, j1, j2]
        if cur:
            groups.append(cur)
        ops += [('replace', i1, i2, j1, j2) for i1, i2, j1, j2 in groups]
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


def missed(norm, var, sectors):
    """The offsets where var (translated) still holds a variant sector whose translation is norm's value
    there: a sector translated() did not see (same-place offsets: up to the shorter's end)."""
    out = []
    for o in range(min(len(norm), len(var)) - 3):
        if norm[o:o + 4] != var[o:o + 4]:
            v = int.from_bytes(var[o:o + 4], 'big')
            if v and sectors(v) == int.from_bytes(norm[o:o + 4], 'big'):
                out.append(o)
    return out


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


def runs_multi(norm, vars, skip):
    """[(offset, [bytes for mode 0, 1, ...])]: where any of the same-size images vars differs from norm
    (runs within 8 bytes joined), none inside skip [(start, end)]."""
    diff = bytearray(len(norm))
    for v in vars:
        assert len(v) == len(norm)
        for o, n, _ in runs(norm, v, skip):
            diff[o:o + len(n)] = b'\1' * len(n)
    out, i = [], 0
    while i < len(norm):
        if not diff[i]:
            i += 1
            continue
        j = i
        while j < len(norm) and (diff[j] or any(diff[j:j + 8])) and not any(s <= j < e for s, e in skip):
            j += 1
        out.append((i, [norm[i:j]] + [v[i:j] for v in vars]))
        i = j
    return out


def module(entries, sub_runs):
    """The module at MODULE_AT: 0.l (the load's chunk walk stops), apply (d0.b: the mode - file table
    entries, SUB's bytes; interrupts off while it writes), its tables: each entry the file id and its
    (sector, sectors) for every mode; each run its address, length and bytes for every mode (each even)."""
    import mkinputs
    nm = 1 << len(SQUARES)
    a = mkinputs.Asm(MODULE_AT)
    a.l(0)
    a.label('apply')
    a.w(0x48E7, 0xF8E0)                   # movem.l d0-d4/a0-a2,-(a7)
    a.w(0x40E7)                           # move.w sr,-(a7)
    a.w(0x007C, 0x0700)                   # ori.w #$0700,sr
    a.w(0x0240, nm - 1)                   # andi.w #modes-1,d0
    a.pcrel(0x41FA, 'ents')               # lea ents(pc),a0
    a.w(0x3218)                           # move.w (a0)+,d1      entries
    a.bcc(0x60, 'e_next')
    a.label('e_loop')
    a.w(0x3418)                           # move.w (a0)+,d2      file id
    a.w(0xE74A)                           # lsl.w #3,d2
    a.w(0x43F9); a.l(FILE_TABLE)          # lea FILE_TABLE,a1
    a.w(0xD2C2)                           # adda.w d2,a1
    a.w(0x3400, 0xE74A)                   # move.w d0,d2; lsl.w #3,d2
    a.w(0x45F0, 0x2000)                   # lea (a0,d2.w),a2     the mode's
    a.w(0x22DA, 0x22DA)                   # move.l (a2)+,(a1)+ (x2)
    a.w(0x41E8, 8 * nm)                   # lea 8*modes(a0),a0
    a.label('e_next')
    a.dbra(1, 'e_loop')
    a.w(0x3218)                           # move.w (a0)+,d1      runs
    a.bcc(0x60, 'r_next')
    a.label('r_loop')
    a.w(0x2258)                           # movea.l (a0)+,a1     address
    a.w(0x3418)                           # move.w (a0)+,d2      bytes
    a.w(0x3602, 0x5243, 0x0243, 0xFFFE)   # move.w d2,d3; addq.w #1,d3; andi.w #-2,d3   (each copy even)
    a.w(0x3803, 0xC8C0)                   # move.w d3,d4; mulu.w d0,d4
    a.w(0x45F0, 0x4800)                   # lea (a0,d4.l),a2     the mode's
    a.w(0x5342)                           # subq.w #1,d2
    a.label('c_loop')
    a.w(0x12DA)                           # move.b (a2)+,(a1)+
    a.dbra(2, 'c_loop')
    a.w(0xC6FC, nm)                       # mulu.w #modes,d3
    a.w(0xD1C3)                           # adda.l d3,a0
    a.label('r_next')
    a.dbra(1, 'r_loop')
    a.w(0x46DF)                           # move.w (a7)+,sr
    a.w(0x4CDF, 0x071F)                   # movem.l (a7)+,d0-d4/a0-a2
    a.w(0x4E75)
    if len(a.out) & 1:
        a.out += b'\0'
    a.label('ents')
    a.w(len(entries))
    for fid, es in entries:
        assert len(es) == nm
        a.w(fid)
        for lba, secs in es:
            a.l(lba); a.l(secs)
    a.w(len(sub_runs))
    for at, bs in sub_runs:
        assert len(bs) == nm
        a.l(at); a.w(len(bs[0]))
        for b in bs:
            a.out += b + b'\0' * (len(b) & 1)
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




HOOK_ROOM = 128                   # bytes at mkstages.ROOM_FREE's start for hook_code


def variant_patch(ec, found):
    """In a build without a square's MK fighter: EC's fighter's Vendetta reads his own Vendetta files (EC's,
    in his pack) - their file ids hold MK fighters' death art, which a fight with him may load too. vload,
    appended to his module (pc-relative: it runs in either player's slot; the MK fighters' modules in those
    slots are longer, so the room is there in every build): the file's table entry pointed at the pack for
    the read (jsr $65C8), then put back. Its pack's sector after VLOAD_TAG, at the module's end."""
    import mkstages, mkinputs
    drop = os.environ.get('EK_DROP', '').split(',')
    for q in SQUARES:
        if q.key not in drop:
            continue
        (vcn, vc_id), (vdn, vd_id) = q.vend
        vc, vd = mkstages.stock_file(vcn), mkstages.stock_file(vdn)
        svc, svd = (len(vc) + 2047) // 2048, (len(vd) + 2047) // 2048
        lba = ec.add_file(q.pack, vc + bytes(-len(vc) % 2048) + vd)
        co = bytearray(ec.read_file(q.co))
        co += bytes(len(co) & 1)
        at = len(co)
        for s, (_, fid) in zip(q.sites, q.vend):
            assert co[s - 8:s - 4] == bytes.fromhex('303c') + fid.to_bytes(2, 'big'), f'{q.co}: his Vendetta\'s load moved'
            assert co[s:s + 6] == bytes.fromhex('4eb900006cc6'), f'{q.co}: his Vendetta\'s load moved'
        a = mkinputs.Asm(at)
        a.label('vload')
        a.w(0x48E7, 0x4040)                   # movem.l d1/a1,-(a7)
        a.w(0x3200, 0xE749)                   # move.w d0,d1; lsl.w #3,d1
        a.w(0x43F9); a.l(FILE_TABLE)          # lea FILE_TABLE,a1
        a.w(0xD2C1)                           # adda.w d1,a1
        a.w(0x2F11, 0x2F29, 0x0004)           # move.l (a1),-(a7); move.l 4(a1),-(a7)
        a.pcrel(0x223A, 'lba')                # move.l lba(pc),d1
        a.w(0x0C40, vc_id); a.bcc(0x66, 'vd') # cmpi.w #VC,d0; bne.s
        a.w(0x237C); a.l(svc); a.w(4)         # move.l #sectors,4(a1)
        a.bcc(0x60, 'go')
        a.label('vd')
        a.w(0x0681); a.l(svc)                 # addi.l #VC's sectors,d1
        a.w(0x237C); a.l(svd); a.w(4)
        a.label('go')
        a.w(0x2281)                           # move.l d1,(a1)
        a.w(0x2F09)                           # move.l a1,-(a7)      ($65C8's chunk walk takes a1)
        a.jsr(LOAD)
        a.w(0x225F)                           # movea.l (a7)+,a1
        a.w(0x235F, 0x0004, 0x229F)           # move.l (a7)+,4(a1); move.l (a7)+,(a1)
        a.w(0x4CDF, 0x0202)                   # movem.l (a7)+,d1/a1
        a.w(0x4E75)
        a.out += VLOAD_TAG
        a.label('lba')
        a.l(lba)
        co += a.build()
        for s in q.sites:                     # jsr $6CC6 -> bsr.w vload; nop
            co[s:s + 6] = bytes.fromhex('6100') + (at - (s + 2)).to_bytes(2, 'big') + bytes.fromhex('4e71')
        ec.replace_file(q.co, bytes(co))
        print(f'        {q.who}\'s Vendetta reads his own files ({q.pack} at {lba}; vload at {q.co} +${at:X})')


# The select screen (GAME.CO, at $14000 while the menus run: the same code in this build's and the
# variants'): A on a switching square flips its bit of the mode byte, and the square's icon, the versus
# screen's name, palette and portrait follow it, from RAM (no disc read: the select screen's music plays
# on). The switch's code and sets ride at GAME.DAT's end: it is read whole on every visit to the menus (to
# $51800, its end in word RAM at $8D878, nothing there until a fight loads player 1's art: seen), so
# GAME.CO only gets four hooks in place (its end is the 32X build's: tools/x32).
SEL_INIT = (0x1FDA0, 0x1FDFC)     # each player's cursor task: lea $21620(pc),a0; move.b (a0,d2.w),d2
SEL_INIT_OLD = (bytes.fromhex('41fa187e14302000'), bytes.fromhex('41fa182214302000'))
SEL_LOOP = ((0x1FDEE, 0xA41), (0x1FE4A, 0xA3F))  # its jmp $68CA (no press this frame), its pad's new presses
SEL_LOOP_OLD = bytes.fromhex('4ef9000068ca')
MENU_LOADS = (0x70EE, 0x71CE)     # SUB: the menus' load of GAME.DAT (after GAME.CO): jsr $65C8
MENU_LOAD_OLD = bytes.fromhex('4eb9000065c8')
CELL_MAP = 0x21620                # GAME.CO: id - 2 -> select cell
DAT_RAM = 0x51800                 # GAME.DAT in RAM on the menus (from $80000 in word RAM)
DAT_ROOM = 0x90000                # the switch's block ends before it (a pattern stayed whole to here: flipcheck)
TILE_BASE = -0x6108               # (a6): resource $10C's first tile in VRAM (-$6320(a6) + 2 * $10C: placed
                                  # where the VRAM heap has room, so not the same on every visit)
VRAM_COPY = 0xCE1A                # SUB: d0 source, d1 VRAM address, d2 bytes: queued for the next frame
VRAM_COPY_OLD = bytes.fromhex('48e7c0e42a6e932c')
TYM_MASK = 0x14942 + 14           # GAME.CO: Test Your Might's MK slots (tym.VERSUS_HOLE: cmpi, bne, move.w, move.l #mk,d1)
ICON, PORT = 0x300, 0xEA0         # an icon's bytes, a versus portrait's


def name_ptr(q): return 0x21B1C + 4 * q.idx      # GAME.CO: the versus screen's name pointer
def vs_pal(q): return 0x220A8 + 32 * q.idx       # GAME.CO: the versus portrait's palette
def home_stage(q): return 0x14C28 + 2 * q.idx    # GAME.CO: the slot's home stage (patches.GAME_HOME_STAGES)
def icon_dat(q): return 0x1FAC8 + ICON * (q.idx - 7)     # GAME.DAT: the select icon (resource $10C)
def icon_tile(q): return 1 + 24 * q.idx           # its first tile in resource $10C's (a blank first, then 24 an icon)
def port_dat(q): return 0x33604 + PORT * (q.idx - 17)    # GAME.DAT: the versus portrait (ids 19+: word RAM)
def co_runs(q): return ((name_ptr(q), 4), (vs_pal(q), 32), (home_stage(q), 2)) + q.co_runs


def set_runs(runs):
    """[(address, bytes)] -> the switch's runs: address.l, bytes.w, the bytes (each even); a zero long ends them."""
    out = b''
    for at, b in runs:
        assert len(b) % 2 == 0
        out += at.to_bytes(4, 'big') + len(b).to_bytes(2, 'big') + b
    return out + bytes(4)


def square_runs(q, co, this_co):
    """A build's (its GAME.CO: co) bytes for square q's co_runs. His name in this build's GAME.CO (this_co) at
    the same place (EC's own names are)."""
    p = int.from_bytes(co[name_ptr(q) - 0x14000:name_ptr(q) - 0x14000 + 4], 'big') - 0x14000
    name = co[p:co.index(b'\0', p) + 1]
    assert this_co[p:p + len(name)] == name, f'flip: {name} not in this build\'s GAME.CO'
    return [(at, co[at - 0x14000:at - 0x14000 + n]) for at, n in co_runs(q)]


def square_key(q, co):
    """What square q's co_runs say in a build's GAME.CO (co): his name (the pointer's string: the strings at
    GAME.CO's end move with the build's MK fighters), then the other runs' bytes."""
    p = int.from_bytes(co[name_ptr(q) - 0x14000:name_ptr(q) - 0x14000 + 4], 'big') - 0x14000
    return [co[p:co.index(b'\0', p)]] + [co[at - 0x14000:at - 0x14000 + n] for at, n in co_runs(q)[1:]]


def mode_runs(co, sub, pick):
    """A build's (GAME.CO, SUB.BIN) bytes that hold every square's bit at once: Test Your Might's MK slots, the
    stage pick's (SUB at pick)."""
    assert co[TYM_MASK - 0x14002:TYM_MASK - 0x14000] == b'\x22\x3c', 'flip: Test Your Might\'s mask moved'
    return [(TYM_MASK, co[TYM_MASK - 0x14000:TYM_MASK - 0x14000 + 4]), (pick, sub[pick - 0x6000:pick - 0x6000 + 4])]


def select_switch(co, dat, mode, sq_sets, mode_sets):
    """(GAME.CO, GAME.DAT) with the select screen's switch, appended to GAME.DAT, GAME.CO's hooks to it.
    sq_sets[k]: square k's (runs off, runs on, his icon and portrait); mode_sets[m]: mode m's runs.
    The runs are written as they are; the icon and portrait swap with the ones in GAME.DAT (both are read
    with it on every visit: in step whatever the switch did before)."""
    import mkinputs
    for at, old in zip(SEL_INIT, SEL_INIT_OLD):
        assert co[at - 0x14000:at - 0x14000 + 8] == old, hex(at)
    for at, _ in SEL_LOOP:
        assert co[at - 0x14000:at - 0x14000 + 6] == SEL_LOOP_OLD, hex(at)
    assert len(dat) % 2 == 0 and DAT_RAM + len(dat) < 0x8E000, 'flip: GAME.DAT grew'
    assert len({len(s) for s in mode_sets}) == 1
    org = DAT_RAM + len(dat)
    a = mkinputs.Asm(org)
    a.label('init')                       # the cursor task's start: show the mode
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
    a.label('toggle')                     # on a switching square, neither player having picked it: switch
    for q in SQUARES:
        a.w(0x0C6D, q.idx, 0x9E); a.bccw(0x66, f'no{q.bit}')    # cmpi.w #idx,$9E(a5); bne
        a.w(0x082E, 0, 0xAB7); a.bcc(0x67, f'p2_{q.bit}')       # btst #0,$AB7(a6) (player 1 has picked); beq
        a.w(0x0C6E, q.idx, 0x1428); a.bccw(0x67, 'out')        # cmpi.w #idx,$1428(a6); beq
        a.label(f'p2_{q.bit}')
        a.w(0x082E, 1, 0xAB7); a.bcc(0x67, f'go{q.bit}')        # btst #1,$AB7(a6) (player 2); beq
        a.w(0x0C6E, q.idx, 0x142A); a.bccw(0x67, 'out')
        a.label(f'go{q.bit}')
        a.w(0x2F00)                       # move.l d0,-(a7)
        a.w(0x1039); a.l(mode)            # move.b mode,d0
        a.w(0x0A00, q.bit)                # eori.b #bit,d0
        a.w(0x13C0); a.l(mode)            # move.b d0,mode
        a.bccw(0x61, 'show')
        a.w(0x201F)                       # move.l (a7)+,d0
        a.w(0x4E75)
        a.label(f'no{q.bit}')
    a.label('out')
    a.w(0x4E75)
    a.label('sync')                       # the menus just loaded (SUB's menuload): the mode in RAM; the
    a.w(0x2F00)                           # icons' tiles are not in VRAM yet (they are sent from RAM later)
    a.w(0x1039); a.l(mode)                # move.b mode,d0
    a.w(0x0000, 0x0080)                   # ori.b #$80,d0      (no VRAM copy)
    a.bccw(0x61, 'show')
    a.w(0x201F, 0x4E75)                   # move.l (a7)+,d0; rts
    a.label('show')                       # d0: the mode, bit 7 RAM only. Unless 'shown' says the menus show
    a.w(0x48E7, 0xF8F0)                   # it already (nothing at all then: the 32X build's select code missed
    a.w(0x1600, 0x1203, 0x0241, 0x007F)   # the screen when the portrait was copied on every visit): the
    a.pcrel(0x183A, 'shown')              # mode's runs, then each square whose bit changed.
    a.w(0xB304)                           # movem.l d0-d4/a0-a3,-(a7); move.b d0,d3; move.b d3,d1;
    a.bccw(0x67, 'shdone')                # andi.w #$7F,d1; move.b shown(pc),d4; eor.b d1,d4; beq
    a.pcrel(0x41FA, 'shown')              # lea shown(pc),a0
    a.w(0x1081)                           # move.b d1,(a0)
    a.pcrel(0x43FA, 'modes')              # lea modes(pc),a1
    a.w(0xC2FC, len(mode_sets[0]))        # mulu.w #a mode's set,d1
    a.w(0xD3C1)                           # adda.l d1,a1
    a.bccw(0x61, 'wruns')
    for k, q in enumerate(SQUARES):
        a.w(0x0804, k); a.bccw(0x67, f'nx{k}')                  # btst #k,d4; beq   (his bit the same)
        a.pcrel(0x43FA, f'off{k}')                            # lea off(pc),a1
        a.w(0x0803, k); a.bcc(0x67, f'w{k}')                    # btst #k,d3; beq.s
        a.pcrel(0x43FA, f'on{k}')                             # lea on(pc),a1
        a.label(f'w{k}')
        a.bccw(0x61, 'wruns')
        a.pcrel(0x43FA, f'art{k}')                            # lea art(pc),a1
        for what, at, n in (('i', icon_dat(q), ICON), ('p', port_dat(q), PORT)):
            a.w(0x45F9); a.l(DAT_RAM + at)                    # lea in RAM,a2
            a.w(0x323C, n // 4 - 1)                           # move.w #longs-1,d1
            a.label(f'{what}{k}')
            a.w(0x2012, 0x24D1, 0x22C0)                       # move.l (a2),d0; move.l (a1),(a2)+; move.l d0,(a1)+
            a.dbra(1, f'{what}{k}')
        a.w(0x4A03); a.bccw(0x6B, f'nx{k}')                    # tst.b d3; bmi   (RAM only)
        a.w(0x48E7, 0x1800)                                   # movem.l d3-d4,-(a7)
        a.w(0x203C); a.l(DAT_RAM + icon_dat(q))               # move.l #icon,d0
        a.w(0x7200, 0x322E, TILE_BASE & 0xFFFF)               # moveq #0,d1; move.w TILE_BASE(a6),d1
        a.w(0x0641, icon_tile(q), 0xEB89)                     # addi.w #tile,d1; lsl.l #5,d1   (its VRAM address)
        a.w(0x343C, ICON)                                     # move.w #$300,d2
        a.jsr(VRAM_COPY)
        a.w(0x4CDF, 0x0018)                                   # movem.l (a7)+,d3-d4
        a.label(f'nx{k}')
    a.label('shdone')
    a.w(0x4CDF, 0x0F1F)                   # movem.l (a7)+,d0-d4/a0-a3
    a.w(0x4E75)
    a.label('wruns')                      # a1: runs, written
    a.w(0x2219)                           # move.l (a1)+,d1
    a.bcc(0x67, 'wdone')                  # beq
    a.w(0x2041, 0x3219, 0x5341)           # movea.l d1,a0; move.w (a1)+,d1; subq.w #1,d1
    a.label('wb'); a.w(0x10D9); a.dbra(1, 'wb')           # move.b (a1)+,(a0)+
    a.bcc(0x60, 'wruns')
    a.label('wdone')
    a.w(0x4E75)
    a.label('shown'); a.out += b'\0\0'   # the mode the menus show: 0 as GAME.CO and GAME.DAT load
    a.label('modes')
    for s in mode_sets:
        a.out += s
    for k, (off, on, art) in enumerate(sq_sets):
        assert len(off) % 2 == 0 and len(on) % 2 == 0 and len(art) == ICON + PORT
        a.label(f'off{k}'); a.out += off
        a.label(f'on{k}'); a.out += on
        a.label(f'art{k}'); a.out += art
    code = a.build()
    assert org + len(code) <= DAT_ROOM, f'flip: the select switch past its room (${org + len(code):X})'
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
    cues = variant_discs(found)
    vds = {m: Disc(cues[m]) for m in MODES}
    sub = ec.read_file('SUB.BIN')
    assert sub[VRAM_COPY - 0x6000:VRAM_COPY - 0x6000 + 8] == VRAM_COPY_OLD, 'flip: SUB $CE1A moved'
    # the select screen's switch (the mode byte: hook_code's first, at the room's start). A variant's GAME.CO
    # and GAME.DAT differ from this build's only in its squares' name, palette, home stage, icon and
    # portrait (and the Senator's unmirrored portrait), and in the MK slots of Test Your Might and the stage
    # pick: the switch writes those for the mode each time the menus load (and on A), so the flip doesn't
    # carry them (the 32X build's GAME.CO, its payload at the end, is then the one in every mode)
    gco, gdat = ec.read_file('GAME.CO'), ec.read_file('GAME.DAT')
    vco = {m: vds[m].read_file('GAME.CO') for m in MODES}
    vdat = {m: vds[m].read_file('GAME.DAT') for m in MODES}
    vsub = {m: vds[m].read_file('SUB.BIN') for m in MODES}
    pm = mkstages.PICK_MASK - 0x6000
    m0 = int.from_bytes(sub[pm:pm + 4], 'big')
    for m in MODES:
        assert sub[pm - 2:pm] == vsub[m][pm - 2:pm] == b'\x22\x3c', 'flip: the stage pick\'s mask not where it is in all'
        mm = int.from_bytes(vsub[m][pm:pm + 4], 'big')
        assert m0 & ~mm == sum(1 << q.idx for q in SQUARES if m & q.bit) and not mm & ~m0, (m, hex(m0), hex(mm))
    import patches, tym
    assert TYM_MASK == tym.VERSUS_HOLE + 14
    sq_sets = []
    for q in SQUARES:
        assert home_stage(q) == 0x14000 + patches.GAME_HOME_STAGES + 2 * q.idx
        off, on = square_runs(q, gco, gco), square_runs(q, vco[q.bit], gco)
        for m in MODES:                   # (a square's bytes are his alone: the same with the other switched)
            assert square_key(q, vco[m]) == square_key(q, vco[q.bit] if m & q.bit else gco), (q.key, m)
            for w in (icon_dat(q), port_dat(q)):
                n = ICON if w == icon_dat(q) else PORT
                assert vdat[m][w:w + n] == (vdat[q.bit] if m & q.bit else gdat)[w:w + n], (q.key, m)
        assert off != on
        sq_sets.append((set_runs(off), set_runs(on), vdat[q.bit][icon_dat(q):icon_dat(q) + ICON] +
                        vdat[q.bit][port_dat(q):port_dat(q) + PORT]))
    mode_sets = [set_runs(mode_runs(gco, sub, mkstages.PICK_MASK))] + \
        [set_runs(mode_runs(vco[m], vsub[m], mkstages.PICK_MASK)) for m in MODES]
    mode_at = mkstages.ROOM_FREE[0]
    gco2, gdat2, sel_org, sel_len, sync = select_switch(gco, gdat, mode_at, sq_sets, mode_sets)
    ec.patch_file('GAME.CO', 0, gco2)
    ec.replace_file('GAME.DAT', gdat2)
    print(f'        select screen: A on ' + ', '.join(f"{q.mk}'s" for q in SQUARES) +
          f' square, at GAME.DAT\'s end (${sel_org:X}, {sel_len} bytes, to ${sel_org + sel_len:X})')
    ids = ec_file_ids(sub)
    nfiles = ec.files()
    names = [n for n in ids if n in nfiles and n not in ('SUB.BIN', 'GAME.CO', 'GAME.DAT')]
    norm = {n: ec.read_file(n) for n in names}
    vfiles, var, extra = {}, {}, {}
    for m in MODES:
        vfiles[m] = vds[m].files()
        var[m] = {n: vds[m].read_file(n) for n in names}
        extra[m] = [n for n in vfiles[m] if n not in nfiles]          # the variant's own files (the packs)
        for n in extra[m] + [n for n in vfiles[m] if n.endswith('SW.PAK') and n in nfiles]:
            var[m][n] = vds[m].read_file(n)           # (and the fatality poses' files: no file id, so
            if n in nfiles and n not in norm:         # not in names; a copy in FLIP.PAK if they differ)
                norm[n] = ec.read_file(n)
        for n in var[m]:                  # the variant's disc times: zeros, as this build's are till cd_times
            b = bytearray(var[m][n])
            for tag, size in CD_TAGS:
                k = b.find(tag.to_bytes(4, 'big'))
                if k >= 0 and norm.get(n, b'').find(tag.to_bytes(4, 'big')) >= 0:
                    b[k + 4:k + 4 + size] = bytes(size)
            var[m][n] = bytes(b)
        vds[m].close()
    assert not set().union(*extra.values()) & set(norm)
    # the files that differ, the variant's sectors translated (to this disc's, or to their place in
    # FLIP.PAK: after the module's msecs sectors, each different copy once; add_file appends to the data
    # track at its end)
    base = ec.data.length
    secs = lambda b: (len(b) + 2047) // 2048
    home = {n: nfiles[n][0] for n in nfiles}
    msecs = 1
    for _ in range(4):
        where = {m: dict(home) for m in MODES}
        for _ in range(8):
            fixed, diff = {}, {}
            for m in MODES:
                tr = Sectors(vfiles[m], where[m])
                fixed[m] = {}
                for n, v in var[m].items():
                    f = translated(norm[n], v, tr) if n in norm and norm[n] != v else v
                    k = len(f) - 8
                    if k >= 0 and f[k:k + 4] == VLOAD_TAG:    # a Vendetta loader's pack
                        x = tr(int.from_bytes(f[k + 4:], 'big'))     # (None till the pack is placed)
                        f = f[:k + 4] + (x or 0).to_bytes(4, 'big')
                    k = v.find(SWAP_TAG) if n.endswith('.PL') else -1
                    if k >= 0:                # his fatality poses' SW.PAK (a .PL of another size is
                        x = tr(int.from_bytes(v[k + 4:k + 8], 'big'))     # left untranslated above)
                        f = f[:k + 4] + (x or 0).to_bytes(4, 'big') + f[k + 8:]
                    fixed[m][n] = f
                diff[m] = [n for n in fixed[m] if fixed[m][n] != norm.get(n)]
            placed, o, new = {}, base + msecs, {}
            for m in MODES:
                new[m] = dict(home)
                for n in diff[m]:
                    if fixed[m][n] not in placed:
                        placed[fixed[m][n]] = o
                        o += secs(fixed[m][n])
                    new[m][n] = placed[fixed[m][n]]
            if new == where:
                break
            where = new
        else:
            raise SystemExit('flip: the files\' sectors did not settle')
        assert all(n in where[m] for m in MODES for n in extra[m]), 'flip: a variant\'s pack not placed'
        # SUB.BIN's bytes: same size, not the file table (built at boot)
        vss = []
        for m in MODES:
            vs = bytearray(translated(sub, vsub[m], Sectors(vfiles[m], where[m])))
            bad = missed(sub, vs, Sectors(vfiles[m], where[m]))
            assert not bad, f'flip: SUB.BIN mode {m}: variant sectors left at ' + ' '.join(f'${0x6000 + o:X}' for o in bad)
            for o2 in UNLOCK:                 # the unlock mask stays this build's (the slots are selectable in all)
                assert sub[o2:o2 + 2] == vs[o2:o2 + 2] == b'\x2d\x7c', 'flip: the unlock mask moved'
                vs[o2 + 2:o2 + 6] = sub[o2 + 2:o2 + 6]
            vss.append(bytes(vs[:len(sub)].ljust(len(sub), b'\0')))
        sub_runs = [(0x6000 + o2, bs) for o2, bs in
                    runs_multi(sub, vss, [(FILE_TABLE - 0x6000, FILE_TABLE_END - 0x6000)])]
        files = [n for n in names if any(n in diff[m] for m in MODES)]
        entries = [(ids.index(n), [(nfiles[n][0], secs(norm[n]))] +
                    [(where[m][n], secs(fixed[m][n])) if n in diff[m] else (nfiles[n][0], secs(norm[n]))
                     for m in MODES]) for n in files]
        mod, apply = module(entries, sub_runs)
        if secs(mod) == msecs:
            break
        msecs = secs(mod)
    nsw = 0
    for m in MODES:                       # each copied .PL's fatality poses: the variant's own SW.PAK's bytes
        for n in diff[m]:
            k = var[m][n].find(SWAP_TAG) if n.endswith('.PL') else -1
            if k < 0:
                continue
            v = int.from_bytes(var[m][n][k + 4:k + 8], 'big')
            sw = [w for w, (l, _) in vfiles[m].items() if l == v and w.endswith('SW.PAK')]
            assert len(sw) == 1 and sw[0] in where[m], f'flip: {n}\'s SW.PAK in mode {m}'
            x = int.from_bytes(fixed[m][n][k + 4:k + 8], 'big')
            assert x == where[m][sw[0]] and fixed[m][sw[0]] == var[m][sw[0]], \
                f'flip: {n} reads its fatality poses from {x}, not its {sw[0]} (mode {m})'
            nsw += 1
    pack = bytearray(mod + bytes(-len(mod) % 2048))
    order = sorted(placed.items(), key=lambda kv: kv[1])
    for b, lba in order:
        assert base + len(pack) // 2048 == lba
        for m in MODES:
            for n in diff[m]:
                if fixed[m][n] == b and (len(pack), len(b)) not in PACK_OFF.setdefault(n, []):
                    PACK_OFF[n].append((len(pack), len(b)))
        pack += b + bytes(-len(b) % 2048)
    lba = ec.add_file('FLIP.PAK', bytes(pack))
    assert lba == base, (lba, base)
    for m in MODES:
        print(f'        mode {m} ({"+".join(q.who for q in SQUARES if m & q.bit)}): {len(diff[m])} files')
    print(f'        FLIP.PAK at {lba}: module {len(mod)} bytes, {len(order)} copies of {len(PACK_OFF)} files '
          f'({len(pack) // 2048} sectors): ' + ' '.join(sorted(PACK_OFF)))
    print(f'        {nsw} copied .PLs read their fatality poses from their own SW.PAK (checked)')
    print(f'        SUB.BIN: {len(sub_runs)} runs, {sum(len(bs[0]) for _, bs in sub_runs)} bytes')
    # the hook
    org, end = mkstages.ROOM_FREE
    code, chk, menuload = hook_code(org, lba, msecs, apply, sync)
    assert len(code) <= HOOK_ROOM, f'flip: hook {len(code)} bytes, HOOK_ROOM {HOOK_ROOM}'
    assert not [r for r in sub_runs if r[0] < org + HOOK_ROOM and r[0] + len(r[1][0]) > org], 'flip: a SUB run over the hook'
    assert org + len(code) <= end, f'flip: hook {len(code)} bytes, room {end - org}'
    ec.patch_file('SUB.BIN', org - 0x6000, code, expect=bytes(len(code)))
    d = chk - (LOADER + 2)
    ec.patch_file('SUB.BIN', LOADER - 0x6000, bytes.fromhex('6100') + (d & 0xFFFF).to_bytes(2, 'big'), expect=LOADER_OLD)
    for site in MENU_LOADS:
        assert not [r for r in sub_runs if r[0] < site + 6 and r[0] + len(r[1][0]) > site], 'flip: a SUB run over a menu load'
        ec.patch_file('SUB.BIN', site - 0x6000, bytes.fromhex('4eb9') + menuload.to_bytes(4, 'big'), expect=MENU_LOAD_OLD)
    print(f'        flipchk at ${chk:X} ({len(code)} bytes of {end - org}); mode byte ${org:X}')
