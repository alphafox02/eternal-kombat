# Engine room: memory, fighters and stages (research, 2026-12-14)

Read-only research. Nothing in the game was changed. Every claim is marked:

- **seen**: measured or disassembled for this report (the tool or the address is given);
- **from notes**: taken from `docs/notes/2026-11.md` (the line is given), not checked again;
- **guess**: an inference, with the reason.

Most measurements are on the disc built 2026-12-13 (`build/Eternal Kombat`, tree at commit
`aa74dd6`) and the states of that build; the last tests (marked "second build") ran on a copy of
the disc rebuilt 2026-12-14. The scripts were scratch work outside the repository.

## Summary

**What is possible**

1. **Seven of the nine MK fighters are not out of art memory today.** Only Scorpion (848 bytes
   left) and Raiden (3,022 bytes left) are full. Liu Kang has 35 KB unused, Reptile 25 KB,
   Sub-Zero 20 KB, Johnny Cage 15 KB, Shang Tsung 10 KB, Kano 9 KB, Sonya 7 KB. What holds
   their pose counts down is the art builder's pose caps (one table for all fighters) and the
   animation scripts, not memory. At about 1 KB a pose that is 7 to 30 more poses each with no
   change to the engine.
2. **The art limit itself can go up by 8 KB a fighter** (about 7 poses), because the limit the
   build uses (188,416 bytes) is lower than what the game allows. EC's own Ramses already
   loads 190,718 bytes as player 2, running past the end of program RAM into Word RAM. The
   real limit is 196,608 bytes, the same for both players.
3. **About 15 KB more for Scorpion and 12 to 17 KB for Raiden, Kano and Sonya** if the poses
   only a fatality shows are taken out of the fight's art and read from the disc when the
   fatality starts (the game already stops there to read the loser's death art).
4. **About 40 KB of program RAM is idle during every fight**: 13 KB at `$43C00` that nothing
   touched from the main menu to after the match, and the 30 KB at `$4A000` where the fight's
   sound files are read in. The second is not all free: the sound driver keeps a little live
   data at the head of each sound file there (about 120 bytes were read in one of six test
   fights), so it has to be mapped before use. This is the room the earlier survey said was
   missing. It can hold code and tables (the MK code blocks are full; Johnny and Sub-Zero each
   keep 13 KB of scripts inside their art file for lack of room elsewhere).
5. **EC's displaced fighters can come back**, by one of two routes (question 3). Neither is
   small. The cheaper one gives each of the nine MK slots a second occupant (the EC fighter it
   replaced), chosen on the select screen; no table has to grow, but a fighter and his
   slot-mate cannot fight each other.
6. **Stages are not limited by a count any more.** The build already runs five stages in one
   stage mode. EC's two lost stages (Chin Wo's and the Senator's) can come back with tools the
   repo already has.

**What is not possible, or not worth it**

- Reading art from the disc in the middle of a fight: a read stops the music and holds the
  game about 1.5 s (from notes).
- A new, stronger art compressor: it would save 20 to 35 %, but needs new unpacking code on
  both CPUs inside a frame's time budget.
- More MK stages: all six on MK's disc are in. EC's disc has no unused stage.

**What I would try first**

1. Raise the pose caps for the fighters that have room (start with Liu Kang).
2. Raise the art limit to 196,608 bytes and test Scorpion and Raiden as player 2.
3. Prove the 13 KB at `$43C00` stays untouched through a whole Contest, then load a small
   resident module there (room for code and tables: the step the roster and stage work wait
   on).

## Question 1: fighter art memory

### Where a fighter's art lives, and who loads it

- **seen** A fighter's art is one file, his `.PL`. It is loaded whole when the fight loads and
  stays in memory until the match ends. Player 1's goes to Word RAM at `$81800`; player 2's to
  program RAM at `$51800`. (Files found in a savestate's memory: `memmap.py` on
  `scorpion_fight.state`: `SEN.PL` at `$81800`-`$AF4B0`, `BLA.PL` at `$51800`-`$7A364`.)
- **seen** The loader is a plain list of calls in `SUB.BIN` (`$ACCC`-`$AE6A`), each "file id,
  destination, `jsr $65C8`":
  1. the sound driver (file `$94`) to `$47000`, once;
  2. `FIGHT.SND` staged at `$4A000`, then handed to the driver (`$47776`, `$47696`);
  3. player 1's `.SND` staged at `$4A000`; player 2's at `$4C800` (skipped in a mirror match);
  4. `PLYR.CO` to `$14000`, `PLYRSPR.BIN` to `$32000`;
  5. player 1: `.CO` to `$1B000`, `.PL` to `$81800`;
  6. player 2: `.CO` to `$21800`, `.PL` to `$51800` (skipped when a round restarts: `$AB7`
     bit 5).
- **seen** Nothing is read per round. In a mirror match one copy of the art serves both
  players (`duel.state`, Scorpion against Scorpion: one `SEN.PL`, at `$81800`).
- **from notes** (line 82, 2213) Player 1's poses are unpacked by the main CPU (it can only
  reach Word RAM); player 2's by the sub CPU. A fighter's flag `$2A` bit 8 chooses, per pose.
- **from notes** (line 1360) A fatality reads the loser's death art (`Z<xx>.BIN` and our
  files) over the loser's own `.PL`: about 1.5 s with the game held.

### How big each player's area is

| | start | end | bytes |
|---|---|---|---|
| player 2 | `$51800` | `$7FFFF` (end of program RAM) | 190,464 |
| player 2, with the 6 KB after it | `$51800` | `$817FF` | 196,608 |
| player 1 | `$81800` | `$B17FF` | 196,608 |
| the build's cap (`scorpion_full.MAX_PL`, `mkshang.MAX_PL`) | | | 188,416 |

- **seen** The sub CPU sees program RAM and Word RAM as one run of addresses, and EC itself
  loads across the join: with Ramses as player 2 (`sco_ram.state`, made by `mkduel.py
  --p2-id 15`), `RAM.PL` (190,718 bytes, stock) is in memory byte for byte from `$51800` to
  `$800FE` (`ramcheck.py`: 190,592 of 190,718 bytes match in 16-byte rows; the last matching
  row ends the file). The comment at `scorpion_full.py` line 604 sets this file aside as "not
  proof"; it is proof that the read crosses `$80000`.
- **seen** `$80000`-`$817FF` kept a test pattern through six fights (`poke.py`: Scorpion
  against CPU Blade 4,200 frames; Kano's fight 2,400; the mirror duel 2,400; Scorpion against
  Ramses 2,400; on the second build Scorpion against Blade and Kano against CPU Liu Kang on
  an MK stage, 2,400 each) and the picture was the same as the run without the pattern. It is written
  only after the match (the menus' `GAME.DAT` loads over the whole area).

### Why we hit "full"

- **seen** (`pltable.py`, the built files)

  | fighter (file) | file size | art | frame records | tail (scripts, tables) | free under 188,416 | free under 196,608 |
  |---|---|---|---|---|---|---|
  | Scorpion (SEN) | 187,568 | 152,422 | 32,416 | 2,730 | 848 | 9,040 |
  | Raiden (CHW) | 185,394 | 151,328 | 28,782 | 5,284 | 3,022 | 11,214 |
  | Sonya (OWL) | 181,054 | 148,872 | 30,066 | 2,116 | 7,362 | 15,554 |
  | Kano (SNA) | 179,236 | 146,770 | 30,606 | 1,860 | 9,180 | 17,372 |
  | Shang Tsung (ECH) | 178,296 | 120,808 | 30,858 | 26,630 | 10,120 | 18,312 |
  | Johnny Cage (MON) | 173,728 | 129,242 | 31,170 | 13,316 | 14,688 | 22,880 |
  | Sub-Zero (DOG) | 167,992 | 123,994 | 31,002 | 12,996 | 20,424 | 28,616 |
  | Reptile (ECX) | 162,978 | 127,052 | 32,758 | 3,168 | 25,438 | 33,630 |
  | Liu Kang (CHI) | 152,898 | 120,808 | 30,198 | 1,892 | 35,518 | 43,710 |

- So "the fighters' art memory is full" (README, Known issues) is true of Scorpion and Raiden
  only. **seen** The pose counts of the others are set by `scorpion_full.CAP` and
  `DEFAULT_CAP = 6` (`scorpion_full.py` line 245), one table for every fighter, written when
  Scorpion's file was the measure. **guess** The second limit is frame slots and script steps
  (Blade's sheets have 293 frame slots; `grow_sheet` adds more to sheet `$43`): more poses for
  an action also need the action's script to show them.
- **seen** A pose costs about 1 KB: Scorpion 159 poses in 151,726 bytes, Raiden 123 in
  150,632, Sonya 162 in 148,176 (build log).
- **seen** Why MK art is heavy (`dedupe.py`, every frame decoded with EC's own unpacker):

  | file | distinct frames | raw tile bytes | packed | ratio | tiles that are unique |
  |---|---|---|---|---|---|
  | EC's Blade | 233 | 726,272 | 120,808 | 6.0 | 22 % |
  | EC's Shadow | 253 | 852,864 | 107,300 | 7.9 | 18 % |
  | Scorpion | 137 | 300,544 | 152,422 | 2.0 | 76 % |
  | Raiden | 115 | 278,016 | 151,328 | 1.8 | 73 % |
  | Sonya | 138 | 262,720 | 148,872 | 1.8 | 81 % |

  EC drew its fighters from body parts used again and again; MK's poses are whole pictures.

### Options, ranked

"Poses" below assumes 1 KB a pose.

| # | option | gain per fighter | effort | risk |
|---|---|---|---|---|
| 1 | Spend the room that is already free: pose caps per fighter | 7 to 35 KB for seven fighters; 0 for Scorpion and Raiden | low (builder and scripts) | low |
| 2 | Raise the cap to 196,608 | +8,192 bytes (about 7 poses), all nine | very low (two constants, one check) | low to medium |
| 3 | Fatality-only poses out of the fight's art, read at the fatality | Scorpion 14.8 KB, Sonya 17.5, Raiden 11.7, Kano 10.5, Sub-Zero 8.7, Liu Kang 7.2, Johnny 7.0 | medium | medium |
| 4 | Scripts and tables (the "tail") out of the art file into free program RAM | Johnny 13.3 KB, Sub-Zero 13.0, Raiden 5.3, Reptile 3.2, Scorpion 2.7 | medium | medium |
| 5 | Repeated tiles stored once (EC's shared sub-frames, opcodes `$F4`-`$F7`) | Raiden about 10 KB, Kano 7, Reptile 6, Scorpion 5, others 3 to 4 | medium (builder only) | medium |
| 6 | Extra art banks in free program RAM, unpacked by the sub CPU for both players | about 20 KB each (about 40 KB shared) | high | high |
| 7 | A stronger compressor | 30 to 45 KB each at best | very high | high |
| 8 | Reading art mid-fight from the disc | - | - | not workable |

**1. Pose caps per fighter.** Evidence above. Nothing in the engine changes. The work is in
`scorpion_full.py` (a cap table per fighter, `extra_frames`) and `mkscripts.py` (script steps
for the added poses). `tools/dev/artproof.py` shows which stored frames changed.

**2. The cap at 196,608.** Evidence above (Ramses; the pattern test). What it has not been
tested against: a Vendetta, a stage Overkill or Sudden Death, and a fatality, with an MK
fighter as player 2 whose file reaches past `$80000`. **from notes** (line 1307) EC's stage
Sudden Deaths load a per-victim file at `$7C000`; today's MK files already reach past
`$7C000` as player 2 (Scorpion's ends at `$7F4B0`) and `stageaudit.py` passes, so that load is
either harmless or lands elsewhere: worth one look before relying on the extra room. The
notes' `tools/p2check.py` (line 541) is no longer in the repo; a check like it is needed.

**3. Fatality poses read at the fatality.** **seen** (`poses_by_action.py`: the builder run in
memory with a counter, no file changed) poses only a finisher shows, held in memory all fight:

| fighter | poses | bytes (estimate from tile counts) |
|---|---|---|
| Scorpion | 20 (`fatality`, `fatality_fire`, `fatality_skeleton`) | 14,813 |
| Sonya | 17 (`fatality_mk`, `fatality_burn`) | 17,531 |
| Raiden | 8 | 11,687 |
| Kano | 8 | 10,459 |
| Sub-Zero | 8 (`fatality_held`) | 8,734 |
| Liu Kang | 8 | 7,238 |
| Johnny Cage | 8 | 7,023 |

A place for them exists: the sound staging area `$4A000`-`$517FF` (30,720 bytes) is not
written after the fight has loaded (**seen**: the loader above; the pattern survives all six
fights), and all but the heads of the staged sound files is idle (question 2 has the detail:
the largest clear piece is `$4C850`-`$517FF`, 20 KB). It is program RAM, so the sub CPU must
unpack these poses; for a player-1 winner
that means clearing `$2A` bit 8 for those frames, which the fatalities already do for victim
poses (**from notes**, line 2213, with its caveat: the sub CPU has one unpack job in progress
at a time). Cost: a second disc read at the fatality (short if the file sits beside the death
art), sheet numbers for the new file, and the 7-pose daze stays in the fight's art (FINISH HIM
shows it before any read). **guess** The file can be a chunk file as the `Z` files are, so
EC's loader registers its sheets.

**4. Tails into free program RAM.** The MK code blocks are full (build log: 5,594, 5,590,
5,568, 5,592 of 5,600 bytes), so scripts and fatality tables went into the art file. They
could live in the free areas instead (question 2). Johnny against Sub-Zero needs 26.3 KB for
both tails: more than the 20 KB clear piece of the sound area, so one tail would go to
`$43C00` (13,312 bytes: Sub-Zero's 12,996 fits, Johnny's 13,316 is 4 bytes over) and the
other to `$4C850` up.

**5. Repeated tiles stored once.** **seen** (`subframe_est.py`) 22 to 30 % of an MK fighter's
tiles are blank or one colour (cheap already); of the rest, 160 to 620 tiles per fighter are
exact repeats of an earlier tile (Raiden 618, Reptile 466, Kano 429, Scorpion 343), plus 7 to
122 mirrored repeats. **seen** (`SUB.BIN` `$11DEA`-`$11E20`) EC's unpacker has a call: opcode
`$F4`/`$F5`/`$F6` + an index runs a shared piece (its own 6-byte record in the table at the
bank section's first word; up to 768 pieces), `$F7` returns; one level deep. A repeat then
costs 2 bytes instead of about 20. Estimate after overheads: Raiden 10.3 KB, Kano 7.2,
Reptile 6.3, Scorpion 5.3, Sub-Zero 4.4, Liu Kang 4.4, Johnny 3.3, Sonya 2.6. **guess** A
shared piece must not hold a yield (`$F8` pops two registers the call has buried under four
more: read from the code, not run). The builder writes an empty shared table today
(`scorpion_full.py`: "word0 -> (empty) shared sub-frame table").

**6. Extra banks in free RAM.** **seen** Bank offsets are 32-bit and relative (`$1179A`-
`$117BC`), so a bank can sit anywhere the unpacking CPU can reach. Player 1's are unpacked by
the main CPU, which cannot reach program RAM: his overflow poses would have to go through the
sub CPU (as option 3), on every such pose of a fight, not only in a fatality. High effort for
about 20 KB each.

**7. A stronger compressor.** **seen** `zlib -9` on the distinct raw frames: Scorpion 100,791
(packed today 152,422), Raiden 118,679 (151,328), Johnny 83,704 (129,242), Sub-Zero 79,820
(123,994), Kano 107,986 (146,770), Sonya 107,303 (148,872), Reptile 82,521 (127,052). That is
an upper bound: a 68000 unpacker that fits a frame's time would do worse. It needs new code on
both CPUs. Not recommended while options 1 to 5 are open.

**8. Mid-fight reads.** **from notes** (line 1364, 4871) a data read holds the sub CPU about
1.5 s and stops CD music. Only usable where the game already stops (fatalities, finishers).

**Other ideas looked at**

- *The VRAM transfer heap* (`$B1800`-`$B97FB`, 32 KB, after player 1's art): **seen** 88 to
  100 % of `$B2C00`-`$B97FF` kept a test pattern in the four fights. Shrinking it would give
  player 1 more, but player 2 could not match it, and its peak (stage finishers, Vendettas)
  was not measured. Not pursued.
- *Moving player 2's art down to `$4A000`*: **seen** `$51800` is written into 6 places in
  `SUB.BIN`, 1 in `PLYR.CO` and 41 other modules (Vendetta and stage-finisher loads). Too wide
  a change for what options 3 and 4 give with no base moved.
- *Word RAM in 1M mode*: **guess** no gain; the game needs all of Word RAM for player 1's art
  and the transfer lists in 2M mode.

## Question 2: code and RAM room

### Map of program RAM in a fight

**seen** (`memmap.py`, `blocks.py`, `poke.py`; "free" = a test pattern survived and the
picture did not change)

| range | bytes | what | free? |
|---|---|---|---|
| `$06000`-`$13FFF` | 57,344 | `SUB.BIN` | full: the built file ends exactly at `$14000` |
| `$14000`-`$1AFF1` | 28,658 | `PLYR.CO` (in the menus: `GAME.CO`) | 14 bytes to `$1B000` |
| `$1B000`-`$217FF` | 26,624 | player 1's module | MK modules 25,868 to 26,624 |
| `$21800`-`$27FFF` | 26,624 | player 2's module | the same |
| `$28000`-`$31FFF` | 40,960 | the game's variables (a6 = `$30000`) | no |
| `$32000`-`$33F4F` | 8,016 | `PLYRSPR.BIN` | no |
| `$34000`-`$36FFF` | 12,288 | the stage's code (`.BGI`); after a match `STATS.CO`, `TYM.CO` | what the stage leaves |
| `$37000`-`$407FF` | 38,912 | the stage's art file(s), as read | no: read during the fight |
| `$40800`-`$42FFF` | 10,240 | the CPU fighter's `.AI` | MK slots: 9,234 used |
| `$43400`-`$43BFF` | 2,048 | the stack | no |
| **`$43C00`-`$46FFF`** | **13,312** | nothing | **free in every mode tested** |
| `$47000`-`$49FFF` | 12,288 | the sound driver | no |
| **`$4A000`-`$517FF`** | **30,720** | sound files as read, at fight load | **mostly idle; small live parts (below)** |
| `$51800`-`$7FFFF` | 190,464 | player 2's art | per fighter (table above) |
| **`$80000`-`$817FF`** | **6,144** | nothing during a fight | **free in a fight** (question 1, option 2) |
| `$81800`-`$B17FF` | 196,608 | player 1's art | per fighter |
| `$B1800`-`$B97FB` | 32,764 | VRAM transfer heap | mostly idle, not safe to take |
| `$B9800`-`$BFFFF` | 26,624 | sprite list, command lists for the main CPU | partly; not mapped further |

- **seen** `$43C00`-`$46FFF` is all zero at the main menu, and a pattern written there at the
  menu was whole after the main menu, the select screen, the versus screen, the fight's load,
  10,800 frames of fight, and the screens after it (`pokeflow.py duel`). The notes found it
  free in a fight (line 4871); this adds the menus. Not tested: the Contest's screens (bios,
  ladder, Test Your Might, endings, credits), the intro films, Cinekills, Vendettas.
- **seen** `$4A000`-`$517FF` in the same run: written when the fight loads (the sound files),
  then not again. But it is read. In six test fights a pattern over the whole area changed
  nothing in five; in the sixth (second build: Scorpion against a human Blade, Slash's stage)
  the picture changed from frame 1,260, just after a round ended. Narrowed with
  `pokebisect.py` (4,000 frames, steps of 64 bytes): the bytes that matter are
  `$4C7D8`-`$4C84F`, around the start of player 2's sound file (staged at `$4C800`). The first
  96 bytes of that file in memory no longer match the disc: the driver changes its header in
  place. **from notes** (line 4812) the sound driver keeps pointers to a bank's table entries
  and reads them as it plays. So: the head of each staged sound file is live, the sample data
  after it is idle (it has been copied to sound RAM). Player 1's file starts at `$4A000`,
  player 2's at `$4C800`; how long each live head is was only measured for the sounds that
  played in these runs. Until it is mapped, treat `$4C850`-`$517FF` (20 KB) as the usable
  piece, and `$4A000`-`$4C7D7` as usable only past player 1's head.
- **seen** (second build) The stage's art at `$37000` is not free: a pattern over any third
  of `$37000`-`$407FF` changed the picture on Slash's stage and on an MK stage. The stage's
  code reads it during the fight.

### Room inside the files

- `SUB.BIN`: none. **seen** One small piece could be won: at boot the game builds its file
  table (308 entries of 8 bytes) over the start of the file-name list, `$12E9E`-`$1383D`; the
  rest of the names, `$1383E`-`$13CF3` (1,206 bytes), is still the file's text in a fight
  (`scorpion_fight` memory against the file). **guess** It is dead after boot, but code cannot
  simply be placed there: the names must be there while the boot reads them.
- `PLYR.CO`: 14 bytes.
- `GAME.CO`: **seen** ends at `$24116`; **from notes** (line 4836) it may reach `$28000`, so
  about 16 KB is free in the plain build, and none in the 32X build (its select-screen payload
  ends at `$27FFE`). `GAME.CO` is not in memory during a fight.
- Fighter modules: the slot is `$6800` (26,624) bytes; Shang's is exactly full.

### Overlays

- **seen** EC is built from overlays already. One loader (`$65C8`: file id in d0, destination
  in `-$6E70(a6)`) puts each file where its caller says: `GAME.CO` and `PLYR.CO` + the two
  fighter modules take turns in `$14000`-`$27FFF`; `STATS.CO` loads over the stage's code at
  `$34000`; Vendetta code and death art load over a player's art.
- **from notes** (line 4795, 4399) All 308 file ids are taken, but a file's entry in the
  runtime table (`$12E9E`, sector and length) can be pointed at another file for one load:
  Test Your Might and the five packed MK stages do this.
- So an extra resident module needs one more load call (the loader's list above is the place)
  and a table entry borrowed for the read. If `$43C00` proves free in every mode it can be
  loaded once, after boot, and stay: room for hooks that `SUB.BIN` and `PLYR.CO` cannot hold,
  for tables that must grow (question 3), and for the stage dispatcher (question 4).

## Question 3: more fighters

### Where the roster stands

- **seen** (`ids.py`, `SUB.BIN` `$AED2`/`$AF04`/`$AF36`/`$AF68`/`$B6B8`) Ids 2 to 26, all 25
  taken. MK fighters hold: 11 Shang Tsung (the Eternal Champion's first form), 12 Liu Kang
  (Crispy), 13 Kano (Slither), 17 Sonya (Hooter), 18 Johnny Cage (Zuni), 19 Raiden (Chin Wo),
  20 Sub-Zero (Yappy), 22 Scorpion (the Senator), 26 Reptile (the Eternal Champion's second
  form).
- The brief asked whether CHI, OWL and SNA are still free: **no**. No hidden slot is free.
  Blast (23) is back. Thanatos (16) and the Dark Champion (25) are EC's own still. (Correction,
  2026-12-14: Thanatos does have a Vendetta - his files are EXE.*, EXE.VC; docs/notes.)
- So eight EC characters are displaced (nine slots), and MK's Goro is on MK's disc
  (`GORO.OBJ` 44,212 bytes, `GORO.SCH` 141,504) and not in the game.

### Tables indexed by fighter

**seen** = bytes read for this report; the rest **from notes** (lines 328-337, 1328-1356,
3113-3131).

| where | what | entries | seen? |
|---|---|---|---|
| `SUB` `$AED2` | id by select index | 25 words | seen (identity) |
| `SUB` `$AF04` | `.CO` file | 25 words | seen |
| `SUB` `$AF36` | `.PL` file | 25 words | seen |
| `SUB` `$AF68` | `.SND` file and sound bank slot | 25 x 4 bytes | seen; other data follows at once |
| `SUB` `$B6B8` | `.AI` file | 25 words | seen |
| `SUB` `$B970` | HUD name pointers | 25 | notes |
| `SUB` `$12A46`, `$CB84`.. | win names | 25 | notes |
| `SUB` `$11E8C` | object descriptors, 34 bytes, by id | 38 (ids 27-37 are other objects) | seen: ids 27-38 hold non-fighter records |
| `SUB` `$D448` | tile sources (RAM table) | 300 x 8; 5 ids left | notes |
| `SUB` `$12E9E` | file table | 308, full | seen |
| `GAME` `$14C28` | home stage | 25 words | seen |
| `GAME` `$21620` | select index to grid slot | 25 bytes | seen |
| `GAME` `$2163A` | select grid: x, y, id | 25 x 6 bytes | seen |
| `GAME` `$21B1C` | versus names | 25 | notes |
| `GAME` `$22048` | versus palettes | 24 | notes |
| `GAME.DAT` | versus portraits (`$EA0` each), select icons (`$300` each) | 25 | notes |
| `GAME` `$1EC32`, `$14DCE`, `$2263A` | Contest ladder lists (index 0-22) | - | notes |
| `PLYR` `$148EC`, `$15F1B`, `$153A0`, `$18096` | per-fighter data, move handlers | 25 | notes |
| `STATS` `$346B4` | names on the statistics screen | 25 | notes |
| every fighter module | throw and victim tables | 25 (ids 2-26) | notes |
| stage `.BGI`/`.OC` files | per-victim death-art file and frame tables | 17 or 18 tables | notes |
| `SUB` `$BC6C`, `$BC84` | unlock mask, one long, tested mod 32 | 32 bits | seen: `$007FBDFF` in this build |

Every table has exactly 25 entries and other data straight after it, as the earlier survey
said.

### Route A: two fighters in one slot (smallest change)

Each of the nine MK slots gets a second occupant, the EC fighter it replaced, chosen on the
select screen (a button on the slot, or a second page of the same grid). No id is added and no
table grows.

What it takes:

1. **The files.** The build keeps EC's original files for those slots beside the MK ones
   (they come from the user's own EC disc, so the build stays reproducible). About 2.3 MB
   with their stage and finisher files; the disc has room (question 4).
2. **A flag per player** for "the other occupant", and a hook in the loader (`$AE0E`,
   `$AE3E`: before each player's `.CO` and `.PL` loads, and the `.SND` loads at `$AD2C`,
   `$AD76`) that points that slot's file-table entries at the chosen set. The entry-repoint
   is proven (Test Your Might, the packed stages).
3. **What the id alone decides today has to ask the flag too**: names (HUD, versus, win,
   statistics), versus portrait and palette, select icon, the object descriptor (first sheet),
   home stage, and every place our own code asks "is this an MK fighter" by id
   (`mkinputs`' id tests, `FEMALE`, the stage pick, the Senator's special case that
   `patches.senator_slot` turned off, the Eternal Champion's two-form show).
4. **The select screen**: one more button, and the icon and name switching.

Limits, honestly:

- A fighter cannot meet his slot-mate (Raiden against Chin Wo, Scorpion against the Senator):
  the game treats equal ids as a mirror match and loads one set of files (**seen**: one art
  file in the mirror duel). The select screen would have to refuse the pair.
- The Eternal Champion is two slots and a scripted change of form (**from notes**, line
  2817); bringing him back as a boss is its own job.
- The code for the hook and the flag tests does not fit `SUB.BIN` or `PLYR.CO`: it needs the
  resident room of question 2 first.

### Route B: true new ids

As the earlier survey (line 1328): ids 38 and up, every table above moved and grown, a new
unlock rule, select-grid code rewritten for a fourth row, tile-source table grown (5 ids left;
a fighter needs 6), sheet numbers found (`$D9`-`$F7` are in use by MK fighters), sound bank
slots, file ids. What is new since that survey: the room exists (13 KB at `$43C00`, about
20 KB more in the sound area during fights, 16 KB after `GAME.CO` in the plain build), so
"free resident RAM" is no longer the blocker. The rest stands: about 20 tables in five files, their PC-relative users
hooked one by one, and an untested risk (modules telling objects apart by id). It gives
everything Route A cannot: any pair can fight, and Goro could have a slot.

**Ranking:** Route A first (weeks, most of it in presentation and id tests); Route B only if
slot-mates must be able to fight each other.

### Could the select screen grow?

- **seen** The grid is 25 records (x, y, id) at `GAME` `$2163A`; 21 are switched on in this
  build.
- **from notes** (line 1338) Up and down are hard-coded for three rows (`GAME` `$1FF90`-
  `$2011C`, about 400 bytes); icons are 24 tiles each; the 32X build has no room after
  `GAME.CO`.
- A second page over the same 25 places (Route A's "other occupant") avoids all of that. A
  fourth row is possible in the plain build (16 KB free after `GAME.CO`) but then the 32X
  build's payload must move or shrink.

## Question 4: stages

### EC's stages

**seen** (`stages.py`: `ecstage.parse_init` on stock and built `SUB.BIN`; home stages from
`GAME.CO` `$C28`)

| mode | files | whose (stock) | in our build |
|---|---|---|---|
| `$11` | DEC | the Dark Champion's arena | stock |
| `$12` | EC | the Eternal Champion's arena | stock |
| `$13` | BST | Blast (and the default for ids 11, 12, 25, 26) | stock |
| `$14` | XAV | Xavier, Thanatos, Hooter | stock |
| `$15` | BLA | Blade | stock |
| `$16` | JET | Chin Wo | **MK's five packed stages** |
| `$17` | RAX | R.A.X. | stock |
| `$18` | TRI | Trident | stock |
| `$19` | SHA | Shadow | stock |
| `$1A` | SLA | Slash | stock |
| `$1B` | MAW + LAR | Larcen | stock |
| `$1C` | RIP | Riptide | stock |
| `$1D` | PHA | Ramses | stock |
| `$1E` | RAV | Raven | stock |
| `$1F` | SEN | the Senator, Yappy | **the Pit** |
| `$20` | CIR | Jetta, Zuni | stock |
| `$21` | DAW | Dawson, Slither | stock |
| `$22` | MID | Midknight | stock |

- **seen** No unused or cut stage is on EC's disc. There are 19 `.BG` files for 18 modes; the
  odd one, `MAW.BG`, is the first of two art files Larcen's theater loads (`SUB` `$9518` loads
  file 9 to `$37000`, then `$9530` loads file 8 to the same address). Every file on the disc
  but the three text files is in the game's file list (`maw.py`).
- Left out of our game: Chin Wo's stage and the Senator's, with their Overkills and Sudden
  Deaths. Their files are on the user's EC disc.

### MK's stages

- **seen** MK's disc has six stage files, `BACKGD1`-`6.BIN` (the `XACKGD` files are the
  copies the notes describe). **from notes** (line 4381) They are the Courtyard, Palace Gates,
  Warrior Shrine, the Pit, the Throne Room and Goro's Lair, and all six are in. No MK stage is
  left out.

### What limits the number of stages

- **Stage modes: not a limit any more.** There are 18, each with its set-up code in
  `SUB.BIN`, but the build already runs five stages in mode `$16` through a dispatcher
  (**from notes**, line 4399). What is tight is the dispatcher's own room: **seen** (build
  log) 776 of 778 bytes. More stages need it moved (the resident room of question 2, or into
  the stages' `.BGI`).
- **Art size.** **from notes** (line 4482) one `.BG` may reach `$43000`: 49,152 bytes.
  **seen** EC itself loads two art files for one stage (Larcen's), so a stage's art can be
  split over two reads. That would give the Pit the room it lacks for MK's FIGHT! text (line
  4486) and allow larger stages.
- **Stage code.** `$34000`-`$36FFF`: 12,288 bytes (the Gates' is 12,200).
- **Music and disc space.** **seen** The built disc is 648,270,000 bytes: 61.2 minutes of a
  74-minute disc, 24 tracks of 99. About 12 minutes of audio, or 110 MB of data, are free.
- **Bringing back Chin Wo's and the Senator's stages.** Their set-up code in `SUB.BIN` was
  overwritten (the dispatcher; the Pit's). `tools/lib/stageinit.py` already moves a stage's
  set-up into its `.BGI`, and the dispatcher already switches files in one mode. So: two more
  dispatcher entries, the two stages' original files added to the disc, their set-up moved
  into their `.BGI`. The Senator's stage finishers need `SEN.OC`, `SEN1.OD` and `SEN2.OD`;
  `SEN1.OD` now holds Sonya's death art (build log), which would need another file. Medium
  effort; no engine limit in the way.
  **Done 2026-12-14** (docs/notes/2026-11.md, 'EC's two lost stages back'): both packed in mode
  `$16`, the dispatcher's data moved after the Pit's init head, `SEN1.OD` swapped in for the
  Senator's loads only, his theme as track 24.

## Question 5: anything else structural

- **A resident module at `$43C00`** (question 2) is the one change that unblocks the most:
  code room, growing tables, the stage dispatcher, the scripts now held in art files.
- **Two art files per stage** (question 4): EC's own mechanism.
- **Free disc space** (above): room for the EC originals of Route A, the two EC stages and
  more music.
- **1,206 bytes of dead name text in `SUB.BIN`** (question 2): small and awkward; last resort.
- **The PCM chip.** **from notes** (line 46) `FIGHT.SND` must end below `$3F00` of sound RAM,
  where the fighters' banks start. Not looked at further here; it holds sound, not art.
- **Main CPU RAM.** Not examined. `MAIN.BIN` is 25,418 bytes of the 64 KB; whether the rest is
  free in a fight was not measured. It cannot be loaded from the disc directly (the sub CPU
  reads; data would pass through Word RAM), so it suits buffers more than files.
- **A second disc, or a disc swap:** not needed for anything above.

## First experiments

Each is safe to try on a branch: none touches the default build until its checks pass.

### 1. Pose caps per fighter (question 1, option 1)

- File: `tools/lib/scorpion_full.py`, `CAP` and `DEFAULT_CAP` (line 245). Make the caps a
  per-fighter table (in `CFG` or `patches.Spec`) and raise one action for one fighter with
  room: Liu Kang's `knockdown` from 6 toward MK's count.
- Verify: the build's own line for him ("140 Liu Kang poses ... bytes") and the `MAX_PL`
  check; `tools/dev/artproof.py <rev> --fighters liukang` lists the frames that changed (only
  the knockdown's should); `tools/dev/animaudit.py` and `tools/dev/movestrip.py` to look at
  the action, enlarged; `allchecks`.
- Expect: the added poses need script steps to show (`mkscripts.py`); without them the bytes
  are spent and nothing new appears. That is the real work of this option.

### 2. The cap at 196,608 (question 1, option 2)

- Files: `tools/lib/scorpion_full.py` line 608 and `tools/lib/mkshang.py` line 279:
  `MAX_PL = 188416` to `196608`. Then give Scorpion poses until his file passes 190,464 (for
  example the `spear` cap from 8 up).
- Verify, with Scorpion as player 2 (`duelstate.py --p2 20`), in this order:
  1. a check like the notes' `p2check` (it is no longer in the repo; `build/research_fable/
     ramcheck.py` is the same idea): the file is whole in memory from `$51800` to its end,
     past `$80000`, at the fight's start and after 1,200 frames;
  2. `mkfatalitycheck` with him as winner and as loser, on both sides;
  3. `tools/dev/stageaudit.py` (every EC stage's Overkill and Sudden Death on him) and
     `vendettacheck`: these are the loads over a player's art that this research did not
     exercise;
  4. `soakcheck`, then `allchecks`.
- A pass means 8 KB more for every MK fighter. A failure in step 3 would say what uses
  `$80000`-`$817FF` at a finisher; 190,464 (93 sectors, inside program RAM) is the fallback:
  still 2 KB more than today.

### 3. Is `$43C00` free everywhere? Then a resident module (question 2)

- No build needed for the first half. Write a pattern over `$43C00`-`$46FFF` in
  `menu.state` (`scd.Core.poke_prg`) and run the long scenarios with it: a whole Contest with
  an MK fighter (`contestcheck --ending`, which passes Test Your Might, the bosses, the ending
  and credits), a Vendetta, a stage Sudden Death, a Cinekill, the intro films from a cold
  boot. The pattern must be whole at the end of each and the run's result unchanged.
  `build/research_fable/pokeflow.py` does this for a Duel.
- If it holds: add one load call for a small test module at `$43C00` (in the fight loader
  after `$ADF8`, or once after boot), reading through a borrowed file-table entry as
  `tools/lib/tym.py` does, and move one fighter's tail (Raiden's 5.3 KB: he is one of the two
  full fighters) or the stage dispatcher into it. Verify with that fighter's checks and `allchecks`.
- This is the step that Route A, Route B and more stages all wait on.

### 4. Done: the fatality's poses read from the disc (Sonya, Raiden, Johnny)

- An MK fighter's fatality-only poses (`scorpion_full.FATAL_ACTIONS`) no longer sit in his
  fight art. They are packed into banks numbered as banks of poses he uses only in a fight
  (`SWAP_SAFE`: throws, jumps, specials). The fight's set goes at the end of his `.PL` (after
  its tail); the fatality's set is a disc file, `<HOST>SW.PAK` (`OWLSW.PAK`, `CHWSW.PAK`,
  `MONSW.PAK`).
- When the fatality starts (`gk_load`, in the loser's move task) an 8-byte call runs
  `sw_load` in the `.PL`'s tail (`mkinputs.swap_load_code`). It borrows file id `$48`'s
  table entry and cache entry, reads the file over the fight's set (`$65C8`), and puts both
  back. The game reads the whole `.PL` again for the next match, so the fight's poses come
  back on their own (`mkfatalitycheck --after` checks this, byte for byte).
- The CD's DMA writes to a destination that is a multiple of 8. A read 6 bytes off it lands
  early, and EC's chunk walk then reads garbage and crashes. The fight's set therefore starts
  8-aligned, with 4 zero bytes before it (the file's first 4 bytes).
- Art room gained (the build's figures): Sonya 28.0 KB, Raiden 17.5 KB, Johnny 19.2 KB (before his green
  bolt's 4.6 KB). The cost is about a second's pause as the fatality starts.
- The flip's copies of a `.PL` (`flip.py`) carry the variant disc's sector for the file;
  `flip.patch` translates it with `SWAP_TAG` and checks each copy at build time.

## Not determined

- How long the live head of each staged sound file is (`$4A000`, `$4C800`), over every sound
  a fight can play: only what two long fights read was mapped.
- `$43C00`-`$46FFF` outside a Duel (experiment 3).
- What uses `$80000`-`$817FF` during Vendettas, stage finishers and fatalities.
- What a round's restart reloads (the loader skips player 2's files then; the sound loads
  were not traced). One test fight crossed a round's end; none was followed into round 2's
  load on purpose.
- The peak use of the VRAM transfer heap.
- Free main-CPU RAM.
- Shared sub-frames on real hardware timing: read from the code and estimated, not built.
- The tables marked "notes" in question 3 were not read again.
