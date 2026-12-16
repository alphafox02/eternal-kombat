# The flip: Chin Wo and the Senator back, sharing Raiden's and Scorpion's places (plan, 2026-12-14)

Branch `flip`. Merged into main only when the full gate and the flip's own checks pass.

The maintainer's idea: on the select screen a button flips a slot to its other occupant - Raiden's place
to Chin Wo, Scorpion's to the Senator - for that player; the other player can't pick the same fighter.
This is Route A of docs/research/engine_room_research.md (question 3).

## What the game does today (seen)

- The loader (SUB `$AD2C`-`$AED0`): each player's files by his select index (`$1428` / `$142A`, id - 2):
  `.SND` (`$AF68`, 4 bytes: file, bank slot) to `$4A000` / `$4C800`, `.CO` (`$AF04`) to `$1B000` /
  `$21800`, `.PL` (`$AF36`) to `$81800` / `$51800`; the id by index from `$AED2` into `$163C` / `$163E`.
  Player 2's sound is skipped when both have the same index.
- EC's file table (`$12E9E`, 8 bytes a file id: sector, sectors) is full (308). An entry can be pointed
  elsewhere for one load and put back (the stage packs, the Senator's `SEN1.OD`: mkstages).

## The key simplification

Slot-mates never meet (refused on the select screen). So while Chin Wo is in a fight, nobody in it is
Raiden: every change the build made for id 19 can be the stock bytes for that whole fight. The same for
the Senator and id 22.

## Steps

1. **Resident code.** A small module loaded once at boot into `$43C00`-`$46FFF` (13 KB; free through a
   whole Contest to the ending, pattern test 2026-12-14; still to test: the Duel, the Tournament, the
   intro films, the 32X build). Loaded by pointing a pack's file entry at it for one load.
2. **The stock files.** Chin Wo's `CHW.CO/.PL/.SND/CHW.AI` and the Senator's `SEN.*` from the user's EC
   disc, in a pack file; a per-player flag. Loader hook: for a flagged player, point the slot's file
   entries at the stock data for his loads, then back.
3. **Undo lists.** Build once more without Raiden (MK_SPECS less RAIDEN): per file, the bytes that differ
   from the normal build where the layout is the same (other fighters' modules, `.VC`, `.OC`, `.BGI`:
   the per-victim tables) are Raiden's changes. At each load (hook on `$65C8` / `$6CC6`), with Chin Wo
   flagged, the loaded file gets its stock bytes back in RAM. The Senator: the same where a build without
   Scorpion is possible; his special cases (`patches.senator_slot`) by hand.
4. **Our own id tests.** Code we generate that asks "is this an MK fighter" by id (mkinputs' MK_IDS,
   PLYR.CO's gap code, the stage pick's slot mask, FEMALE, death art, finishers) also asks the flag.
5. **Presentation.** Names (HUD, versus, win, statistics), versus portrait and palette, select icon, home
   stage (Chin Wo's and the Senator's stages are back in mode `$16`: mkstages.RESTORED), the select
   screen's button and its refusal of slot-mates.
6. **Checks.** A Duel each way with each flipped fighter (moves, throws on him, his throws, a Vendetta,
   stage finishers on him), the CPU picking them, a Contest; the gate.

## Order

Chin Wo first (Raiden's place: a build without Raiden is the first experiment), then the Senator.

## First experiment: a build without Raiden (2026-12-14)

`EK_DROP=raiden tools/build.py --out build/noraiden` (patches.MK_SPECS, mkinputs' MK_IDS / MK_SHEET_BASE /
BLOOD_IDS, mkdeath.FILES and the per-fighter patch list skip him): it builds, Chin Wo's slot all EC's
(CHW.CO 19,370, .PL 128,404, .SND, .AI stock sizes). Compared with a normal build of the same commit:

- **Same size, a few bytes** (the undo lists): each thrower's throw table entry for victim 19 (BLA, BST,
  CHA, CHI, DAW, DEC, ECX, EXE, JET, LAR, MID, OWL, RAM, RAV, RAX, RIP, SEN, SHA, SLA, SNA, TRI, XAV .CO:
  16-66 bytes each, around $1A00-$2200; the MK modules' copies at $201C-$205E plus two bytes and 34 more),
  .VC (BLA 4, MID 33, TRI 8 bytes), MID.OC 4, the .PL frame words of the MK hosts' sheets (CHI, OWL, SNA
  9; ECX, SEN 2), JET.BGI 2, SEN.BGI 33, PLYR.CO 2 bytes ($AA7, $1F2C), TYM.CO 28 (a word per fighter
  list). About 1 KB in all: a list applied in RAM at each load when Chin Wo is flagged.
- **GAME.DAT** 4,114 bytes (select-screen and versus pictures: his portrait and icon) and **CREDITS.CO**
  1,453 (his ending): presentation, step 5.
- **Size changed** (code that tests id 19, or room): SUB.BIN -12, GAME.CO -8, STATS.CO -16, TRI.OC -12,
  DOG.CO / MON.CO -2 and DOG.PL / MON.PL -288, ZCH.BIN (his death art). These need the flag in the code
  (step 4), not a byte list.
- Chin Wo's and the Senator's own Vendetta files (CHW.VC/.VD, SEN.VC/.VD, SEN1.OD) hold the MK fighters'
  death art now (mkdeath.FILES): their stock copies go in the flip's pack with the rest of their files.

## Built: the switch (2026-12-14)

Instead of undo lists: the whole variant. `tools/lib/flip.py` (the `flip` patch, before `fatality-music`)
runs the build without Raiden (build/flip_work/raiden), takes its files that differ (47: every thrower's
.CO, the MK hosts' .PL / .CO, CHW.*, PLYR.CO, GAME.CO / .DAT, STATS.CO, CREDITS.CO, ...; disc sectors
inside them translated, so JET.BGI / SEN.BGI no longer differ) into FLIP.PAK, and SUB.BIN's differing
bytes (14 runs, 470). The fight loader (SUB $AD2C: bsr flipchk, in mode $16's room after mkstages' code)
compares the mode byte with the applied one; on a change it reads the module (FLIP.PAK's first sector,
borrowing PLYR.CO's entry; cache and entry put back) to $43C00 and runs it: the file table's entries and
SUB's bytes for the mode. cd_times writes the cues' disc times into FLIP.PAK's copies too.

Seen: `duelstate --flip 1 --p1 7`: CHIN WO on the HUD, EC's Chin Wo (his .CO in RAM = the variant's),
against Shadow; against Scorpion both sides (the Courtyard, 1,800 frames of buttons, no freeze).
`--flip-applied 1` (Raiden picked, the flip switched off): SUB, the file table, PLYR.CO and both
fighters' code byte-identical to a fight never flipped. The switch costs about a second (the seek to
FLIP.PAK at the disc's end). The build takes about twice as long (the variant).

Still to do: the select screen (the button, the name and portrait there, slot-mates), the 32X build (its
steps run after the patches: the variant's GAME.CO lacks them), Chin Wo's Vendetta (his CHW.VC / .VD
hold Kano's and Sub-Zero's death art in both builds: mkdeath), a Contest and the CPU with him, the gate.

## Chin Wo's Vendetta; the select screen (2026-12-14, evening)

- **done** His Vendetta reads EC's own CHW.VC / .VD: in the variant build `flip.variant_patch` puts them in
  CWVEND.PAK and points his two loads (CHW.CO $1D754 / $1D770, jsr $6CC6) at `vload` (SUB, after the
  hook's room): the file's entry pointed at the pack for the read, then put back. (First try: $65C8's
  chunk walk takes a1, the entry was not put back and the load's data got two longs: a1 kept now.)
- **seen** vendettacheck (allowed in RAM) Chin Wo on Shadow, Kano, Scorpion: $1CD4 = 3, the final
  statistics, at 40 / 70 / 100 px. On Shadow: his blades, her hit poses, the burst. On Kano and Scorpion
  the loser is not drawn from the start to the burst (no MK poses for it: as Blast's was). With the
  build's own block (--keep-block: he is not in mkinputs.VENDETTA_WINNERS) it doesn't start on Kano:
  nothing breaks. To do: MK losers in it (Blast's way), then allow it.
- **found** The select screen (GAME.CO $1FD9A-$1FF8A, a task per player): $A3F(a6) / $A41(a6) are
  the players' new presses (bit 0 up, 1 down, 2 left, 3 right, 7 START: the pick); A, B, C are not read
  there. $9A(a5) the cursor's cell, $21620 a cell -> fighter table, $20CCC draws the cell's fighter
  (portrait, name). The pick: $9E(a5) -> $1428 / $142A. Plan: A on Raiden's cell switches the mode byte
  (and the slot-mate rule: the other player's pick of the cell gets the same fighter); the portrait and
  name: GAME.CO / GAME.DAT's for him are the variant's (GAME.CO is the running code here: not reloaded),
  so the select screen needs its own small switch (the name text, the portrait's tiles and palette).

## The select screen's switch (2026-12-14, night)

- **done** A on Raiden's square (either player's A: bit 6 of `$A3F` / `$A41`, new presses) flips the mode
  byte; the square's icon, the versus screen's name, palette and portrait follow at once. Refused when the
  other player has already picked the square (`$AB7` bit 0 / 1 and `$1428` / `$142A` = 17), so both players'
  Raiden's square is always the same fighter. GAME.CO's hooks, in place: each cursor task's start
  (`$1FDA0`, `$1FDFC`: the cell lookup, 8 bytes -> jsr init; nop) and its no-press exit (`$1FDEE`, `$1FE4A`:
  jmp $68CA -> jmp key).
- **found** The icons are one VRAM resource ($10C: from GAME.DAT's copy in RAM, `$6FDA8`; its first tile in
  VRAM at `-$6108(a6)`, placed by the VRAM heap; 24 tiles an icon after a blank one); the cell's tilemap
  is drawn once. So a new icon = its 768 bytes into RAM (`$730C8`) and to VRAM with SUB's `$CE1A`
  (d0 source, d1 VRAM address, d2 bytes: queued for the next frame). The versus screen reads its name
  pointer from GAME.CO `$21B60`, the palette at `$222C8`, the portrait (ids 19+) from GAME.DAT's end in
  word RAM (`$84E04`); GAME.DAT is read whole to `$51800`, on into word RAM to `$8D878`.
- **room** GAME.CO's end is the 32X build's (its payload ends 2 bytes short of `$28000`), so the switch's
  code and the two sets (name pointer, palette, icon, portrait: 4,556 bytes each) ride at GAME.DAT's end
  (`$8D878`, 9,356 bytes): read with it on every visit to the menus; a pattern there stayed whole from the
  main menu through select and versus. GAME.CO keeps its size; the 32X build goes through.
- **done** The menus' two GAME.DAT loads (SUB `$70EE`, `$71CE`) go through `menuload` (12 bytes at the
  end of the hook's room: the load, then the switch's `sync`, RAM only), so the menus match the mode
  every time they load. The variant's GAME.CO and GAME.DAT differed only in those four things: the
  flip no longer carries them (46 files in FLIP.PAK), and the 32X build's GAME.CO is the one in either mode.
- **check** `tools/checks/flipcheck.py` (in allchecks with Chin Wo's Vendetta on Shadow, both sides).
- **fixed** The 32X build's select code missed the screen (Genesis portraits on every visit) when the
  switch copied the versus portrait into word RAM on each visit: `shown` (a byte at the block's end, 0 as
  GAME.DAT loads) makes the switch do nothing when the menus already show the mode, so without A
  nothing is written at all. x32check passes with and without a 32X. Not yet tried: A on a 32X.
- **fixed** The stage pick (mkstages, its `move.l #mk slots,d1`: `mkstages.PICK_MASK`) runs before the
  fight's flip, so the first fight after each switch was picked as before it (Chin Wo on an MK stage,
  Raiden on an EC one): each set carries the pick's mask for its mode and the switch writes it too.
- **fixed** The unlock mask (SUB `$BC6C` / `$BC84`: `move.l #mask` to `$1CC8(a6)` / `$14A4(a6)`, the select
  grid's unlocked slots) differed in the variant (no Raiden: his bit clear), so it was one of SUB's runs. It
  runs at start-up only (`$BAE2`, skipped when `$142D` bit 0 is set), but a reset with the variant's bytes in
  place would have locked the square: the flip keeps this build's mask (`flip.UNLOCK`).
- **fixed** Two id tables in the MK fighters' shared code kept the flipped slot's id in the variant: the CPU's
  special filter (`mkinputs.r_ai`, from `GENERIC_MOVES`: a CPU Chin Wo facing an MK fighter had his specials
  turned into Raiden's) and Shang's morph table (`MORPH_BLEND`: Shang would have morphed into Raiden facing
  him). `EK_DROP` takes the slot out of both. Seen: a CPU Chin Wo on Scorpion and Sub-Zero starts his own
  specials ($2C-$36) as on Shadow; Shang on Chin Wo throws his skulls and doesn't morph (on Raiden he does).
- **fixed** GAME.CO is the menus' own copy in either mode, so anything in it that differs between the
  builds is the switch's to write. Diffed (normal against the variant): besides the select screen's hooks,
  the names' pointers (moved with the strings at GAME.CO's end: only the slot's own matters) and his
  palette, two bytes mattered - his home stage (`$14C4A`: the Pit for Raiden, `$16` for Chin Wo) and Test
  Your Might's MK slots (`tym.MK_OF_SLOT`, which kept Raiden's slot in the variant too: a Contest won with
  Chin Wo would have played Raiden's Test Your Might every third win). A set is now runs (address, bytes)
  for those, the stage pick's mask (SUB), then the icon and portrait. The Pit's "<NAME> WINS"
  (`ecstage.PIT_MK_WINNERS`, in SEN.BGI) leaves the slot out too: Chin Wo winning on the Pit isn't
  announced as Raiden.
- **seen** Written on A, the two runs in `$10000`-`$1FFFF` (home stage, Test Your Might) are dropped -
  the same loop's writes above and below them (the name at `$21B60`, the pick's mask at `$86C8`) land -
  and written by the menus' next load (`menuload`'s sync) they land. Cause not found (not GPGX's PRG-RAM
  write protect alone: that is one boundary from 0). Test Your Might is checked after a fight (the menus
  reloaded): right. The home stage: only a Duel on PLAYER 2's background with player 2 switched to Chin
  Wo on that visit has its first fight on the Pit. flipcheck checks those two after the fight.

## The Senator: Scorpion's square (2026-12-15)

- **build** `EK_DROP=scorpion` leaves Scorpion out: his slot is EC's Senator again (patches: `DROPPED`;
  his own patches, `SCORPION_ONLY`, skipped; the MK fighters' shared code still goes in PLYR.CO; the Senator's
  throw checks and unmirrored versus portrait stay EC's). Its files differ from this build's as Raiden's
  variant's do: the fighter modules' id compares, his module, palette, sound, AI, death art (ZSN.BIN),
  ending text, stats - plus GAME.CO's `$21968` (the versus screen's "the Senator: don't mirror" compare).
- **done** The flip is per square: the mode byte has a bit a square (`flip.SQUARES`: 1 Chin Wo, 2 the
  Senator), so four modes, and a variant build for each of 1-3 (run side by side: ~5 minutes for the three).
  FLIP.PAK holds each different copy once (53 files, 135 copies); the module's entries and SUB runs have a
  value for every mode. A square's GAME.CO bytes are his alone in every mode (patch() asserts it); the MK
  slots of Test Your Might and the stage pick are per mode.
- **room** Two squares' full sets didn't fit before `$90000`, so a square's icon and portrait are swapped
  with the live ones (GAME.DAT's own: read with the block on every visit, so a swap always starts from the
  disc's); the GAME.CO bytes are written as they are (GAME.CO is loaded apart from GAME.DAT). The block is
  9,898 bytes, to `$8FF22`: flipcheck reads it back whole on each versus screen (word RAM follows PRG-RAM in
  the core's state, byte-swapped as it).
- **room** SUB had no room for a second Vendetta loader (the hook's 128 bytes and Chin Wo's 82 filled the
  210), so each loader now ends EC's own module (CHW.CO, SEN.CO: pc-relative, `bsr` from its two sites).
  Those slots hold the MK fighters' modules (26.5 KB) in this build, EC's are 19 and 17 KB: the room is
  there. The loader's pack sector follows `VLOAD_TAG` at the module's end; the flip translates it.
- **check** flipcheck: both squares, all four modes' select, versus and fight (Chin Wo with both switched,
  the Senator, Raiden back), both players, a picked square. The Senator's Vendetta on Shadow from both
  sides (at 55 px: at 40 he grabs as player 2), Chin Wo's in mode 3.
- **sectors** (2026-12-15) The MK fighters' fatality poses (`<HOST>SW.PAK`, read by `sw_load` in his `.PL`'s
  tail): its sector follows `SWAP_TAG`; a copied `.PL` of another size than this build's is not diffed, so
  the flip sets it by the tag, and checks each copy at build time ("7 copied .PLs ...").
- **sectors, a miss** (2026-12-15) A sector the byte diff splits was left as the variant disc's: the
  Courtyard's BGI sector in SUB's stage records ($A292: `00010C0A` against `00010AEC` aligned as "delete
  0C, keep 0A, insert EC", so no same-size replace held it). Seen only from the second fight in modes 1
  and 3 (the module applies SUB's bytes at the fight loader, after the first fight's stage has loaded): the
  next fight on the Courtyard waited on its card. `translated` now also looks at the changes with less than
  a long's equal bytes between, joined, when the join is the same size in both (over every copied file in
  every mode, that changes only this sector); `missed` checks SUB.BIN's at build time, and allchecks has Kano's
  fatality in mode 3 with the next fight on the Courtyard.
- **seen** In mode 3 the A writes into `$10000`-`$1FFFF` landed (`$14951`, `$14C4B`): the drop above isn't
  every time.
