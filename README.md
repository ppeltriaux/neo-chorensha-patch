# Neo-Chorensha 2026-12-27 (5b7906c)

Neo-Chorensha is Chorensha v1.10, the X68000 shooter by Famibe No Yosshin, on the Neo Geo: the
original's own program runs on the Neo Geo's 68000, with its graphics, music and sound, the full
game (seven stages), two players at once, and the ways of a coin-op cabinet (coins and credits,
the attract demo). FULL VIEW, on by default, shows the whole playfield at once, one or two
players; it can be set to OFF for the view that scrolls with the ship. There is no WAVES mode in
this one. The project page, with videos and screenshots:
https://continuearcade.com/neo-chorensha/

This repository's releases v1.0 to v1.2 build the earlier port, of Chorensha v0.10 (v1.1 and v1.2
with WAVES, its endless mode), from that game's own disk image; they stay available as those
releases. Releases from v2.0 on, this one included, are for Chorensha v1.10 and need its disk
image, not v0.10's.

Chorensha v1.10 is a free download from its author's page:
https://yosshin4004.github.io/x68k/crs68k/official/index.html
This repository is a patch for it: one command builds the Neo Geo version on your machine from
that download. The patch holds none of the game (see "What is in the patch").

## What you need

- **The game:** the Chorensha v1.10 disk image, `CH68_110.xdf` (1,261,568 bytes, SHA1
  `2c0b275d1e27b87309e84c5ab05bcf6356f1affb`), free from the author's page (the link above), as it
  is or in a zip, as downloaded: an emulator that has run it changes the file, and the build then
  refuses it (keep a clean copy).
- **The X68000 system ROMs:** `iplrom.dat` (SHA1 `0ed038ed2133b9f78c6e37256807424e0d927560`, the
  IPL ROM MAME 0.289's `x68000` boots) and `cgrom.dat` (786,432 bytes), in a folder or a zip.
  `iplrom.dat` is found by its contents whatever its name, `cgrom.dat` by its name in any case;
  nothing else there is read.
- **MAME 0.289, exactly:** the build plays the original in MAME's X68000 to record its music, and
  checks the recording against the tested build's. Another version stops the build with a message.
  The build was tested on macOS on Apple silicon with Homebrew's MAME 0.289; no other system has
  been run. MAME builds for other systems may record it slightly differently; the build then cannot
  guarantee the tested game and stops with a message: please open an issue on this repository
  with it.
- **Python 3.12 or later**, with internet on the first run: `build.py` installs the Python
  packages `requirements.txt` pins into `.venv` beside it.
- **vasm** (`vasmm68k_mot`, its 68000 assembler, Motorola syntax) and **z80asm** (Bas
  Wijnen's), on PATH. The tested build used vasm 2.0f with its Motorola syntax module 3.19f
  (`vasmm68k_mot -v` shows yours) and z80asm 1.8 (`z80asm --version`). MAME, vasm and z80asm
  come from their authors' sites or your package manager.
- macOS or Linux (on Windows: in WSL2).
- **To play the game** (not to build it): a Neo Geo BIOS. In MAME, its `neogeo` set; on a MiSTer,
  the BIOS files the Neo Geo core's documents list.

The game comes from its author's page, above. This project doesn't redistribute it, or a
ready-made ROM of the port, because its author states no terms that allow it. The X68000 ROMs
and the Neo Geo BIOS are not included or linked to.

## How to use it

```
python3 build.py --disk PATH --x68k-roms PATH [--mame PATH] [-o FOLDER]
```

`--disk` is the disk image or its zip, `--x68k-roms` the folder or zip holding the two ROMs,
`--mame` MAME (default: `$MAME`, else `mame` on PATH), `-o` the folder written (default
`neo-chorensha`). It takes a few minutes and writes:

- `neo-chorensha/lastblad.zip`: the game as a Neo Geo ROM set, under the name of MAME's
  `lastblad` (The Last Blade, an existing Neo Geo set whose files fit the port's 16 MB of sound).
  Put it where MAME looks for ROMs, beside the Neo Geo BIOS set (`neogeo`), in place of any
  `lastblad` you have (keep yours elsewhere), and run `lastblad`. MAME warns that the ROMs'
  checksums are wrong: they are the port's, that is expected.
- `neo-chorensha/neo-chorensha.neo`: the same game for the MiSTer Neo Geo core. Copy it into the
  core's games folder on the MiSTer's SD card (`games/NeoGeo/`, where its BIOS files go too) and
  load it from the core's menu.

Your files are only read. Every input is checked first, and a wrong or missing one is named (all
of them at once). The build replaces no file of yours: if the `-o` folder already holds a
`lastblad.zip` or a `neo-chorensha.neo` that is not this patch's own output (MAME's real
`lastblad` set, say), it stops before writing anything; choose another folder or move that file.
A `neo-chorensha.neo` there from releases v1.0 to v1.2 (the v0.10 port, with WAVES from v1.1) is
this patch's own output and is replaced by this one: move it first to keep it. Every file written
is checked against the SHA1 of the tested build's, so what you get is byte for byte the game that
was tested; a file that differs is renamed `NAME.mismatch` (not for play) and the message says
what made it (the assembler, say), to check.

The build needs MAME 0.289 exactly, and the ROM set it writes was played in MAME 0.289. The
`.neo` is built to the format the MiSTer core's loader reads, but it has not yet been run on a
MiSTer.

## What is in the patch

- the port's 68000 code and its Z80 sound driver, as source (`src/`);
- the build tools (`tools/`, Python) and the MAME scripts that record the music (`tests/x68k/`);
- facts about the program: addresses, the memory layout, sizes, SHA1s;
- the RAM census (`data/census.json`): which addresses the game uses;
- the background's near-colour merges (`data/bg_merges.json`): pairs of colour indexes;
- the SHA1s of the music recordings the build checks its own against (`data/recordings.json`);
- the side strips' art (`art/strips/strip.png`), ours.

None of the game, and no demo stream: the game plays its own demo. Where the build checks the
original's instructions it checks SHA1s, and the 112 bytes that 20 of our edits to the
program share with the original are copied from your disk at build time; the edits' other 78
bytes are ours. The patch's data holds no 3 bytes in a row of the original program, and its files
quote none of the game's text.

## Legal

This is an unofficial, free, non-commercial fan project, not affiliated with or endorsed by
Famibe No Yosshin or any rights holder. Chorensha's program and graphics are
©1995-1998 FAMIBE NO YOSSHIN, its music and sound ©1995-1998 LOSER KASHIWAGI, named here only to
say which game the patch is for; the X68000 system ROMs are Sharp's, the Neo Geo and its BIOS
SNK's, MAME its developers'. The patch is not the game and cannot run without it: it holds none
of the game's program, graphics, music or sound and none of the system ROMs (see above). Get the
game from its author's page; please don't ask here for a ready-made ROM. The patch's own code is
under the MIT licence (LICENSE), which grants nothing for anyone else's work. If you hold rights
in Chorensha and object to this patch, write to dev@continuearcade.com and it will be taken down.

## Contact

dev@continuearcade.com, or an issue on this repository. More about how the port was made, with
videos and screenshots: https://continuearcade.com/neo-chorensha/
