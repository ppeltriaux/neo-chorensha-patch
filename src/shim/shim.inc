; ==============================================================================
; THE SHIM'S STATE AND THE WORK RAM MAP (the v1.10 port's Plan 1 Task 2 since 2026-11-15; Plan 2's
; global constraints before). The 62,208 bytes below the BIOS's area, in address order:
;   $100000 .. GAME_RAM_HI - 1        the game's window: its RAM objects (tools/layout.py RAM_LIMIT)
;   SHIM_EXT_LO .. SHIM_EXT_HI - 1    the shim extension: the sprite pipeline (below)
;   SHIM_RES_LO .. STACK_LO - 1       the port reserve: the shim's state, the I/O shadow, the boot
;                                     stack, the preserved block (its map is at the end of this file)
;   STACK_LO .. STACK_TOP - 1         the stack (STACK_SIZE bytes), top $10F300: the BIOS's own
;                                     stack top (SYSTEM_RETURN sets SP = $10F300), so the BIOS runs
;                                     on it only once the game has handed the machine back
;   $10F300 ..                        the BIOS's work area, never touched
; The shim is every byte from SHIM_EXT_LO to STACK_LO (tools/shim_ram.py measures it; the asserts
; at the end keep the map exact); docs/notes/shim.md "The port reserve" has the same table.
; ==============================================================================
STACK_TOP         EQU $0010F300
STACK_SIZE        EQU 2048           ; (4,096 before the v1.10 port's Plan 1 Task 2: the deepest
                                     ; use measured is about 1,540 bytes; the replays fail past
                                     ; STACK_SIZE - 256, so 256 bytes are never touched)
STACK_LO          EQU STACK_TOP-STACK_SIZE
GAME_RAM_LO       EQU $00100000
SHIM_RES_LO       EQU $0010DD22      ; the port reserve's start (SHIM_EXT_HI)

; --- fault record and counters (tests/neo/lib.lua reads these) ------------------
SHIM_FAULT        EQU $0010DD22  ; 8 bytes: long vector number, long stacked PC (not cleared at a
                                 ; resume, as the next four)
SHIM_HEARTBEAT    EQU $0010DD2A  ; long, the VBlank handler increments it
SHIM_MAGIC        EQU $0010DD2E  ; long "SHIM" once the shim owns the machine
SHIM_MAGIC_VALUE  EQU $5348494D
SHIM_FAULT_PC     EQU $0010DD32  ; call faults: the F-line word / the trap #15 / a wait's caller
SHIM_FAULT_ARG    EQU $0010DD36  ; call faults: d1 at the call, or the argument at fault
SHIM_RESTARTS     EQU $0010DD3A  ; word: times the game exited and was resumed again
; --- cleared at every resume from here (SHIM_STATE_LO) ---
SHIM_SUPER        EQU $0010DD3C  ; word: the game's virtual supervisor flag (_B_SUPER/_SUPER)
SHIM_IOCS_COUNT   EQU $0010DD3E  ; long: IOCS calls served
SHIM_DOS_COUNT    EQU $0010DD42  ; long: DOS/FLOAT calls served
SHIM_VSYNC        EQU $0010DD46  ; word: XSP's blank count (VBlanks since the last xsp_vsync)
SHIM_JOY_COUNT    EQU $0010DD4A  ; long: _JOYGET calls served (the game polling its controls)

; --- XSP replacement state (xsp.asm) ------------------------------------------------
SHIM_XSP_ON       EQU $0010DD4E  ; word: 1 after xsp_on, 0 after xsp_off
SHIM_XSP_W        EQU $0010DD50  ; word: XSP's frame being written (0-2)
SHIM_XSP_D        EQU $0010DD52  ; word: XSP's frame shown (0-2)
SHIM_XSP_MODE     EQU $0010DD54  ; word: xsp_mode2(mode)
SHIM_XSP_VERT     EQU $0010DD56  ; word: xsp_vertical(flag)
; (v1.10 Plan 2 Task 4: the frame queue's state in the place of v0.10's xsp_divy_set2 words and
; xsp_objdat_set's frm, xsp_mask_set's and xsp_wtrans' longs, which v1.10's XSP does not have;
; SHIM_XSP_OUTS moved to the xsp_wpoke buffer's place)
SHIM_XSP_VWAIT    EQU $0010DD58  ; word: xsp_vwait(n): a frame shown every n blanks (1-)
SHIM_XSP_VCOUNT   EQU $0010DD5A  ; word: the blanks left until the next frame may be shown
SHIM_XSP_QUEUED   EQU $0010DD5C  ; word: frames xsp_out queued, not yet shown
SHIM_XSP_PROC     EQU $0010DD5E  ; long: xsp_vproc_set(proc): the VBlank calls it (0: none)
SHIM_XSP_REF      EQU $0010DD62  ; long: xsp_objdat_set(ref): the composite sprite table
SHIM_XSP_PCG      EQU $0010DD66  ; long: xsp_pcgdat_set(pcg, ...)
SHIM_XSP_ALT      EQU $0010DD6A  ; long: xsp_pcgdat_set(..., alt, ...)
SHIM_XSP_ALTSZ    EQU $0010DD6E  ; long: xsp_pcgdat_set(..., size)
SHIM_XSP_PARAM    EQU $0010DD72  ; 3 longs: each frame's xsp_out2 param (xsp_out: 0)

; --- the view (Plan 3 Task 7, view.asm) ------------------------------------------------------
; The Neo Geo screen (224 lines) shows field lines view .. view + 223 of the original's 256-line
; field, at screen x = field x + 32. The view belongs to each sprite list: xsp_out's build
; computes it (view.asm View_Build: from the ship's y, PB_VIEW) and lays the list's objects, its
; guard's bands and its text reservation out for it; the VBlank that puts the list into VRAM
; takes it for the background (SHIM_BG_VIEW) and the text (SHIM_VIEW): one view per displayed
; frame for everything on the screen.
SHIM_VIEW         EQU $0010DDCE  ; word, 0..32: the view on the screen (the PB_VIEW of the list in
                                 ; VRAM: Spr_Upload sets it); Text_Flush draws the text for it

; --- the sprite drawing's state (sprites.asm) --------------------------------------------
SHIM_SPR_KEY      EQU $0010DDD0  ; 12 bytes: the published list's seq.l and the image (8 bytes)
                                 ; the last upload drew (an unchanged one is not drawn again)
SHIM_SPR_LOW      EQU $0010DDDC  ; word: the lowest object sprite number shown (SPR_OBJ_END: none)
SHIM_SPR_SHOWN    EQU $0010DDDE  ; long: seq of the list the last upload drew (tests)
SHIM_SPR_HB       EQU $0010DDE2  ; long: SHIM_HEARTBEAT at that upload (its image phase: & 3)
SHIM_SPR_LINES    EQU $0010DDE6  ; word: the most raster lines one VBlank's sprite upload took
                                 ; (this and the next two: test builds only, COST_START below)
SHIM_VBL_LINES    EQU $0010DDE8  ; word: the most raster lines one whole VBlank took (to the end of
                                 ; Text_Flush)
SHIM_SPR_BLINES   EQU $0010DDEA  ; word: the most raster lines one list's build took (xsp_out, in
                                 ; the game's time)
SHIM_SPR_DROPS    EQU $0010DDEC  ; long: sprites the guard dropped, all lists since the resume
SHIM_SPR_RUN      EQU $0010DDF0  ; word: the open list's last priority run: INFO & $3F, x 4
                                 ; (-4: none yet)
SHIM_SPR_END      EQU $0010DDF2  ; (sprites.asm's build variables follow, SPR_VARS_BYTES of them;
                                 ; sprites.asm asserts its SPR_VARS_END is SHIM_SPR_AVAIL)
SPR_VARS_BYTES    EQU 34
SHIM_SPR_AVAIL    EQU SHIM_SPR_END+SPR_VARS_BYTES  ; word ($10DE14): PB_AVAIL of the list in VRAM
                                 ; (Spr_Upload copies it when it draws a list: the text gate's)

; --- DOS file handles (dos.asm): handles 5-14, 8 bytes each ---------------------------
DOS_FIRST_FH      EQU 5
DOS_HANDLES       EQU 10
SHIM_FILES        EQU $0010DD7E  ; per handle: table entry.l (0 = free), position.l
SHIM_FILES_END    EQU SHIM_FILES+8*DOS_HANDLES

; --- sound command ring (MCDRV trap #4, IOCS ADPCM): sound.asm's Snd_Drain plays them ----
SND_ENTRIES       EQU 32         ; a power of two
SND_SIZE          EQU 16         ; +0 source.b (1 MCDRV, 2 IOCS), +1 fn.b, +2 pad.w,
                                 ; +4 d1.l, +8 d2.l, +12 a0.l (MCDRV) / a1.l (ADPCM)
SND_SRC_MCDRV     EQU 1
SND_SRC_IOCS      EQU 2
; SHIM_SND_HEAD and SHIM_SND_TAIL are instrumentation, written in every build and read by nothing in
; the shim (as SHIM_PROF is reserved in every build): the Lua tests' write taps see each recorded
; entry by the head's write (replay_neo.lua ls_snd, sound.lua snd_head) and each drain by the
; tail's (sound.lua snd_tail). The drain itself reads SHIM_SND_COUNT and SHIM_SND_DONE.
SHIM_SND_HEAD     EQU $0010DE16  ; word: SHIM_SND_COUNT & 31 after each recorded entry (test tap)
SHIM_SND_TAIL     EQU $0010DE18  ; word: SHIM_SND_DONE & 31 after each drain (test tap)
SHIM_SND_COUNT    EQU $0010DE1A  ; long: commands recorded (an entry is in once this counts it)
SHIM_SND          EQU $0010DE1E  ; SND_ENTRIES * SND_SIZE = 512 bytes
SHIM_SND_END      EQU SHIM_SND+SND_ENTRIES*SND_SIZE

; SND_PUT source, fn, addr, dN, aN: one call into the ring (source.b, fn.b, pad, d1, d2, addr) at
; entry SHIM_SND_COUNT & 31, then SHIM_SND_COUNT + 1, which puts it in for the drain in one
; instruction, then SHIM_SND_HEAD. No interrupt mask: the VBlank's drain reads only counted
; entries, and at most SND_ENTRIES - 1 of them, so never the slot being written (with 32 or more
; pending that slot is the oldest's: sound.asm counts it lost). dN and aN are used.
; The entry layout (SND_SIZE above) is written here and, hand-inlined, in iocs.asm Iocs_Snd (whose
; -11(a0) reads the fn byte back from the last field's address): change both, and
; tests/tools/test_shim_map.py TestSoundRing holds them to the same writes.
SND_PUT macro
    move.l  SHIM_SND_COUNT, \4
    andi.w  #SND_ENTRIES-1, \4
    lsl.w   #4, \4
    lea     SHIM_SND, \5
    adda.w  \4, \5
    move.b  \1, (\5)+
    move.b  \2, (\5)+
    clr.w   (\5)+
    move.l  d1, (\5)+
    move.l  d2, (\5)+
    move.l  \3, (\5)
    addq.l  #1, SHIM_SND_COUNT
    lsr.w   #4, \4
    addq.w  #1, \4
    andi.w  #SND_ENTRIES-1, \4
    move.w  \4, SHIM_SND_HEAD
    endm

; --- the sound drain (sound.asm, Plan 4 Task 5): the ring sent to the Z80 once a frame ---------
SHIM_SND_DONE     EQU $0010E036  ; long: SHIM_SND_COUNT at the last drain (later entries are new)
SHIM_SND_ERR      EQU $0010E03A  ; word: commands whose echo did not come in SND_ECHO_POLLS polls,
                                 ; and _ADPCMOUT samples that are no cue's (none is sent for them)
SHIM_SND_LOST     EQU $0010E03C  ; word: entries not taken: more than 31 pending
SHIM_SND_TUNE     EQU $0010E03E  ; word: the tune MCDRV fn $01 set last (its index: SND_CMD_PLAY +
                                 ; index plays it), SND_NO_TUNE before any
SHIM_SND_LAST     EQU $0010E040  ; word: the echo of the last command sent, not yet seen (the next
                                 ; drain waits for it before it sends), 0: none
SHIM_SND_MUSIC    EQU $0010E042  ; word: nonzero after an MCDRV call (Shim_MCDRV), until a drain walks
                                 ; the ring (Snd_Walk); while 0, a drain may take its newest entry alone
SHIM_SND_FXC      EQU $0010E044  ; 2 x (sample.l, STAT.w, command.w): the (a1, d1.w) pairs mapped
                                 ; last, the latest first (a cache in front of sound.asm Snd_Find's
                                 ; search of the cue table: v1.10 Plan 4 Task 6, keyed on both)
SND_FXC_SIZE      EQU 8          ; (an entry: +0 sample, +4 STAT, +6 command)
SHIM_SND_STATE_END EQU SHIM_SND_FXC+2*SND_FXC_SIZE                   ; $10E054
; (v1.10 Plan 4 Task 6: v0.10's SHIM_SND_FXPTR, 32 longs then, is gone -- the effect is found by its
; sample and STAT in the cue table in ROM, sound.asm Snd_Find; its 128 bytes were the caches' three
; STAT words (6) and the free range RES_FREE0 (122). The v1.10 co-op plan's Task 2: the co-op's
; block's 288 more bytes are PB_PAL's 260, RES_FREE1's 8 and 20 of RES_FREE0's (the extension 260
; bytes shorter, the reserve's blocks below the co-op's moved down); RES_FREE0 holds the 102 left)
; The v1.10 co-op plan's Task 4 takes 6 of RES_FREE0's 102 (96 left): the two-player score split's
; state (coop.asm Coop_Hit, Coop_Objects, Coop_PassOne; set before each read, never across a resume)
SHIM_COOP_HITBY   EQU SHIM_SND_STATE_END   ; byte: whose hit came last in the object the objects'
                                           ; pass runs (1 P1, 2 P2, 0 none yet): its kill's score
SHIM_COOP_1E      EQU SHIM_COOP_HITBY+1    ; byte: collision slot $1E's player this step (the bomb's
                                           ; box, the shield blast's: 1 P1, 2 P2)
SHIM_COOP_P1DMG   EQU SHIM_COOP_1E+1       ; long: P1's scored damage in that object's handler (the
                                           ; part of its score_add change that is not a kill's)
; The co-op plan's Task 9 takes 6 more (90 left): player 2's colours' walk (coop.asm Coop_PassOne
; sets it in P2's pass, Coop_Colour reads it in that pass's fire routine; never across a resume)
SHIM_COOP_SPR     EQU SHIM_COOP_P1DMG+4    ; long: the open sprite list's end (SHIM_SPR_PTR) as P2's
                                           ; pass began: P2's entries from there
SHIM_COOP_SPRL    EQU SHIM_COOP_SPR+4      ; word: the list's lost count (SHIM_SPR_WORK+2) then
; The co-op plan's Task 9b takes 6 more (84 left): the stage clear's tally's players (coop.asm
; Coop_TallyKey, Coop_TallyJoin, Coop_Objects; cleared at every game's setup, Coop_Setup)
SHIM_COOP_TKEY    EQU SHIM_COOP_SPRL+2     ; long: the tally SHIM_COOP_TALLY is about: its object's
                                           ; address (low word) : its serial (+$2A)
SHIM_COOP_TALLY   EQU SHIM_COOP_TKEY+4     ; byte: COOP_T_* (bits 0 / 1: P1 / P2 joined or bought in
                                           ; during it)
SHIM_BG_COPY      EQU SHIM_COOP_TALLY+1    ; byte (not the co-op's: a spare one before): Bg_Copy's next
                                           ; sprite, 0-63 (sprites.asm)
SHIM_TEXT_WAIT    EQU SHIM_COOP_TALLY+2    ; word: VBlanks in a row that ended with text still to write, FULL VIEW
                                           ; on (resume.asm Shim_VBlank): TEXT_WAIT_MAX hold the objects' upload
RES_FREE0         EQU SHIM_TEXT_WAIT+2                                ; $10E068
RES_FREE0_END     EQU $0010E0BA
; --- _ADPCMSNS's busy model (Plan 4 Task 6, iocs.asm, sound.asm Snd_Frames): game steps left ----
SHIM_SE_BUSY      EQU $0010E0BA  ; word: game steps the effect channel still reads busy: _ADPCMOUT
                                 ; sets SND_FX_FRAMES[its effect], _ADPCMMOD(0) clears it, every
                                 ; game step takes 1 (SE_TICK); _ADPCMSNS: 0 idle, 2 busy
SHIM_SE_SMP       EQU $0010E0BC  ; long: the sample of the last _ADPCMOUT (a cache: -1 none) ...
SHIM_SE_STAT      EQU $0010E0C0  ; word: ... and its STAT (d1.w): the cache keys on both
SHIM_SE_SMPF      EQU $0010E0C2  ; word: their SND_FX_FRAMES (0: no effect's)
SHIM_SE_END       EQU $0010E0C4

; --- the BIOS layer (Plan 5 Task 1, bios.asm): cleared at every resume, set by it -------------
SHIM_BIOS_MODE    EQU $0010E0C4  ; word: the USER request the resume serves (USER_REQ_DEMO /
                                 ; USER_REQ_TITLE); 0 from Shim_Boot until the resume sets it
SHIM_START_REQ    EQU $0010E0C6  ; word: nonzero once PLAYER_START accepted a start (the demo:
                                 ; Bios_Frame resumes the title; the title: its hook, Task 3)
SHIM_TITLE_ON     EQU $0010E0C8  ; word: nonzero while the title loop waits for a start (the
                                 ; title's hook sets it, Plan 5 Task 3): PLAYER_START accepts
SHIM_DEMO_LEFT    EQU $0010E0CA  ; word: frames the demo has left at most (BIOS_DEMO_FRAMES at its
                                 ; resume): its backstop (demo.asm; it ends at its recording's end first)
SHIM_BIOS_END     EQU $0010E0CC
BIOS_DEMO_FRAMES  EQU 6410       ; the demo's backstop (108 s): its resume to its recording's end
                                 ; (the game's title, its ranking and DEMO.REP's play: 5,807 frames,
                                 ; tests/neo/bios.lua demo_play) + 600, rounded

; --- the title's hook (v0.10 Plan 5 Task 3; v1.10 Plan 5 Task 2, title.asm): cleared at every resume
SHIM_TITLE_STATE  EQU $0010E0CC  ; word: TITLE_FRESH (the title opens: from the resume or after a
                                 ; game), TITLE_LOOP (its loop runs), TITLE_MENU (CONFIGURE, or
                                 ; CREDITS where no credit is counted, chosen: the loop comes back
                                 ; from it), TITLE_PAGE / TITLE_PAGE_EDGE (CREDITS where credits are
                                 ; counted: the title still waits; iocs.asm gives an accepted start
                                 ; to the page's trigger read, released then pressed)
SHIM_TITLE_PASS   EQU $0010E0CE  ; word: the hook's passes (the blink's clock)
SHIM_BG_LAYOUT    EQU $0010E0D0  ; word: the sprite numbers' layout (FULL VIEW Task 1, sprites.asm
                                 ; Bg_Layout; SHIM_TITLE_IDLE's word, dead since v1.10 Plan 5 Task 6;
                                 ; not the title's, but in its block): low byte the layout in VRAM
                                 ; (LAYOUT_OFF / LAYOUT_ON), high byte the one asked for (Bg_Ask, at
                                 ; _VPAGE(0)), its bit 7 (LAYOUT_NEW_BIT) set from a change until the
                                 ; pages are drawn in it (Bg_Heads: no head shown before), its bit 1
                                 ; (LAYOUT_MARK_BIT) from a request to the first mark taken after it,
                                 ; its bits 2-4 the ending's switch to the pages' right halves in
                                 ; LAYOUT_ON (LAYOUT_RIGHT_BIT: they show; LAYOUT_ARMED_BIT: the left
                                 ; ones have; LAYOUT_COPY_BIT: Bg_Copy is on its way);
                                 ; the word 0: OFF in VRAM, nothing else asked for, no change to come.
                                 ; The resume's clear: OFF, as Bg_Init lays the sprites out
SHIM_TITLE_COIN   EQU $0010E0D2  ; word: the menu's rows as the hook left them: 0 the menu (its
                                 ; four lines), 1 INSERT COIN (no credit: no menu)
SHIM_TITLE_END    EQU $0010E0D4
TITLE_FRESH       EQU 0
TITLE_LOOP        EQU 1
TITLE_MENU        EQU 2
TITLE_PAGE        EQU 3
TITLE_PAGE_EDGE   EQU 4

; (v1.10 Plan 5 Task 6: v0.10's attract demo state -- SHIM_DEMO_STATE, SHIM_DEMO_RUN, SHIM_DEMO_FROM,
; the stream reader's -- is gone with the stream: the demo is the game's own DEMO.REP, its end read
; from the game's playback pointers and demo flag, demo.asm. Its 8 bytes were the free range
; RES_FREE1 until the co-op plan's Task 2 gave them to the co-op's block.)

; --- the kakushi code's window (v0.10 Plan 5 Task 5 fix round 1; v1.10 Plan 5 Task 4, title.asm,
; group kakushi): cleared at every resume ---------------------------------------------------------
SHIM_TITLE_KWAIT  EQU $0010E0D4  ; byte: the passes the title has held its CONFIGURE choice back for
                                 ; the code's other trigger (0: none held back, at most
                                 ; TITLE_KWAIT_PASSES), or TITLE_KCODE: the pass that chose
                                 ; CONFIGURE saw the code (Title_Gate opens kakushi and clears it)
SHIM_FULL         EQU $0010E0D5  ; byte (FULL VIEW Task 3; not the window's, but in its word: a spare
                                 ; byte before): the mode of the picture in VRAM, the PB_FULL of the
                                 ; list the last upload drew (sprites.asm Spr_Upload): 0 full size, else
                                 ; squeezed. The object sprites' SCB2 is written when it changes
SHIM_KWAIT_END    EQU $0010E0D6

; --- the test builds' words (reserved in every build, read only by a test build's code; in the
; resume's clear: 0 until a test writes them after the resume). In the reserve: $10F000-$10F2FF,
; where they were once, is the stack's top since the v1.10 port's Plan 1 Task 2 ---------------
SHIM_TEST_UNTIL   EQU $0010E1D4  ; word (make cart SHIM_TEST_LATE=1): a VBlank waits until the
                                 ; LSPC line counter reaches it (0: none)
SHIM_TEST_RET     EQU $0010E1D6  ; word (make cart SHIM_TEST_RETURN=1): nonzero, the next _JOYGET
                                 ; calls Bios_Return from the game's code just before a VBlank,
                                 ; this many polls late (bios.asm Test_Return)
SHIM_TEST_CO      EQU $0010E1D8  ; word (make cart SHIM_TEST_COOP=1, coop.asm Coop_Test): its high
                                 ; byte nonzero, Coop_Pass acts on it at its step's start (2: P2
                                 ; joins, 1: P1 buys in, 3: P2 out), then clears it; 4: the game
                                 ; over's last look waits a VBlank first (Coop_TestLate); its low
                                 ; byte: who ran first in the last two-player step (1 P1, 2 P2)
                                 ; (v0.10's: the v1.10 co-op plan's Task 2 has no Coop_Test, its
                                 ; two-player tasks bring it back)
SHIM_TEST_END     EQU $0010E1DA

; --- the preserved block (Plan 5 Task 2, resume.asm Keep_*): the settings that survive a return --
; Outside the resume's clears (SHIM_HIGH_HI stops below it), at the top of the reserve. The
; settings live in the game's own RAM (their homes, GV_<name>: link.py SHIM_VARS), which every
; resume reloads from the snapshot; the block keeps a copy that a title-mode resume puts back
; (Keep_Restore), never a demo's. Written at every screen change in title mode (the text clear
; the title, CONFIGURE, kakushi and the game over make: Keep_Screen) and on the game's own way back
; to the BIOS (Bios_Return), so it always holds the settings as the last menu left them. Valid
; when KEEP_MAGIC holds KEEP_MAGIC_VALUE, KEEP_SUM the sum of the words KEEP_LEVEL .. KEEP_KENTRY and
; KEEP_FULLVIEW (Keep_Sum) and every setting is in its menu's range (resume.asm KEEP_RANGES:
; v110.CONFIG_MENU's and KAKUSHI_MENU's); else (power-on: the BIOS's RAM test) the snapshot's values apply. v1.10's
; settings (v1.10 Plan 5 Task 2), one byte each: the home's low byte (no setting is wider). The
; ranking (v1.10 Plan 5 Task 8): its mark and the HUD's HI, KEEP_SCORE_SUM and KEEP_HI.
SHIM_KEEP         EQU $0010EAE0
KEEP_MAGIC        EQU 0          ; long: KEEP_MAGIC_VALUE
KEEP_LEVEL        EQU 4          ; CONFIGURE's GAME LEVEL (GV_LEVEL, $4A0F8)
KEEP_SWAP         EQU 5          ; the shot/bomb swap (GV_SWAP, $4A10C)
KEEP_MUTE_SE      EQU 6          ; MUTE SE (GV_MUTE_SE, $4A116)
KEEP_MUTE_BGM     EQU 7          ; MUTE BGM (GV_MUTE_BGM, $4A118)
KEEP_SE_TEST      EQU 8          ; SE TEST's number (GV_SE_TEST, $4A0FC)
KEEP_MUSIC_TEST   EQU 9          ; MUSIC TEST's number (GV_MUSIC_TEST, $4A0FE)
KEEP_VWAIT        EQU 10         ; kakushi's VWAIT (GV_VWAIT, $4A102)
KEEP_MUTEKI       EQU 11         ; kakushi's MUTEKI (GV_MUTEKI, $4A104)
KEEP_STAGE        EQU 12         ; kakushi's STAGE: the CONTINUE block's stage word's low nibble
                                 ; (GV_STAGE, $4A0E0)
KEEP_ACCHO        EQU 13         ; kakushi's ACCHO: the same word's high nibble (of its low byte; a
                                 ; game's end puts its loop bit there): the byte, both, is put back
                                 ; only under KEEP_KSTAGE (Task 2 fix round 1)
KEEP_TD_SPEED     EQU 14         ; kakushi's TD_SPEED (GV_TD_SPEED, $4A106; GV_TD_COPY, $4A0E6)
KEEP_JK_SPEED     EQU 15         ; kakushi's JK_SPEED (GV_JK_SPEED, $4A108; GV_JK_COPY, $4A0E8)
KEEP_BOSS_ONLY    EQU 16         ; kakushi's BOSS_ONLY (GV_BOSS_ONLY, $4A10A; GV_BOSS_COPY, $4A0E4)
KEEP_DEBUG        EQU 17         ; kakushi's DEBUG_MODE (GV_DEBUG, $4A110)
KEEP_KSTAGE       EQU 18         ; nonzero while kakushi set the stage byte last (it is put back
                                 ; only then: a CONTINUE after a return or a demo starts fresh)
KEEP_AUTOFIRE     EQU 19         ; AUTO FIRE, 0 OFF / 1 ON (the block is its only home: title.asm's
                                 ; coin-op item and CONFIGURE's toggle it and seal the block again,
                                 ; Keep_Seal; iocs.asm reads it; power-on: the soft DIP's default)
KEEP_KENTRY       EQU 20         ; the stage byte (STAGE and ACCHO) when kakushi last opened; 21: 0
KEEP_SUM          EQU 22         ; word: the sum of the words KEEP_LEVEL .. KEEP_KENTRY and KEEP_FULLVIEW
KEEP_SCORE_SUM    EQU 24         ; word: the ranking's mark (v1.10 Plan 5 Task 8, the pre-flight's
                                 ; F3): the sum of the score table's 120 words in place (GV_SCORE_TABLE)
                                 ; and KEEP_HI's two (Score_Sum); with the block valid, every resume
                                 ; keeps the table where it is (Shim_Resume: its clear and copy leave
                                 ; it out) and puts KEEP_HI back as the HUD's HI; else the snapshot's
KEEP_HI           EQU 26         ; long: the HUD's HI (GV_SCORE_HI, $4A0A6) as the last save found it
                                 ; (Keep_Save: title mode only, so a demo's raise is never kept)
KEEP_FULLVIEW     EQU 30         ; FULL VIEW, 0 OFF / 1 ON (the FULL VIEW plan's Task 2; the block is its
                                 ; only home: CONFIGURE's line toggles it and seals the block again;
                                 ; sprites.asm Bg_Ask reads it; power-on: the soft DIP's default); 31: 0.
                                 ; The bytes were spare, 0, before: such a block is valid, OFF
KEEP_SIZE         EQU 32         ; (31 spare, kept 0)
SHIM_KEEP_END     EQU SHIM_KEEP+KEEP_SIZE
KEEP_MAGIC_VALUE  EQU $4B454550  ; "KEEP"

; SE_TICK: a game step has passed for _ADPCMSNS's busy model (v1.10 Plan 4 Task 6): in play, the
; play loop's pace, xsp_queue_wait's return (its one call, $3CF8, once a step: xsp.asm); outside
; play, each blank the blank wait $2FF62 waits (resume.asm Shim_BlankWait, hook group sound: every
; menu, and the play loop's stage start and game over; not the pause's: v1.10 Plan 5 Task 9); and
; xsp_vsync's return (the name entry's one call, $1646). SHIM_SE_BUSY - 1, down to 0
SE_TICK macro
    tst.w   SHIM_SE_BUSY
    beq.s   .tick\@
    subq.w  #1, SHIM_SE_BUSY
.tick\@:
    endm
SND_NO_TUNE       EQU $FF
SND_ECHO_POLLS    EQU 1000       ; latch reads a command's echo is waited for (about 1.5 ms)
SND_STALE_POLLS   EQU 60         ; latch reads waited instead when the latch already holds the
                                 ; command's echo and another command follows (about 90 us: the
                                 ; Z80's NMI takes about 30)

; --- the background (sprites.asm, Plan 3 Tasks 5 and 8): the two graphic pages as sprite chains ---
; The cells the game draws (Shim_BgCell, the cell routine $301F6's place) wait in the ring
; SHIM_BG_RING (below, in the free range: BG_RING_N entries) for the VBlank (Bg_Flush); the chains'
; heads follow the X68000's graphic scroll as the blank routine leaves it in the I/O shadow (R12/R13
; page 0, R16/R17 page 1) and the pages shown (_VPAGE: bit 0 page 0, bit 1 page 1; 0 at the title).
; (v1.10 Plan 3 Task 8: the ring's head and tail in the place of v0.10's scroll words, which came
; from xsp_wpoke: v1.10 has none)
SHIM_BG_HEAD      EQU $0010E01E  ; word: cells queued (the ring's next entry: SHIM_BG_HEAD & 31)
SHIM_BG_TAIL      EQU $0010E020  ; word: cells written into the chains (Bg_Flush)
SHIM_BG_VIEW      EQU $0010E022  ; word: the view of the list in VRAM (its PB_VIEW)
SHIM_VPAGE        EQU $0010E024  ; word: _VPAGE(pages): the graphic pages shown
; the view's state (view.asm, Plan 3 Task 7)
SHIM_VIEW_LAST    EQU $0010E026  ; word: the view of the list being built (View_Build sets it at the
                                 ; build's start; the next list's view moves on from it)
SHIM_VIEW_FORCE   EQU $0010E028  ; word (make cart SHIM_TEST_VIEW=1 only): the tests' override:
                                 ; $8000 | v sets every list's view to v (0: the view follows the ship)
SHIM_VIEW_PLAY    EQU $0010E02A  ; word: nonzero when the last list built (not forced) was a play
                                 ; list (0: the next play list starts at its target)
SHIM_BG_END       EQU SHIM_VIEW_PLAY+2  ; $10E02C (the reserve's map, below: what follows)

; --- the time profile (make cart SHIM_TEST_PROFILE=1 only; tests/lockstep/replay_neo.lua
; LS_PROFILE=1, docs/notes/graphics.md "Timing") -------------------------------------------
; One byte per kind of shim code, $FF while it runs (st) and 0 when it returns (sf: neither
; changes the condition codes, so a marker sits anywhere, the exits included). The script times
; the writes (MAME's clock is the CPU's own inside a tap): while VBL or L2 is set the time is the
; interrupts', else while WAIT is set idle (a shim wait for the VBlank), else while CALL or TRAP is
; set the shim's (an XSP or text entry; a DOS, IOCS or MCDRV trap: a trap made inside a call sets
; TRAP, so the call stays set), else the game's own.
SHIM_PROF         EQU $0010E02C  ; 6 bytes, reserved in every build (written by the profile's only)
PROF_CALL         EQU 0          ; the XSP and text entries (link.py's jump table)
PROF_TRAP         EQU 1          ; F-line (DOS, FLOAT), trap #15 (IOCS), trap #4 (MCDRV)
PROF_VBL          EQU 2          ; the VBlank interrupt
PROF_L2           EQU 3          ; the LSPC timer interrupt
PROF_WAIT         EQU 4          ; Shim_WaitVBlank (xsp_out's and xsp_vsync's waits)
PROF_PHASE        EQU 5          ; xsp_out's part running (PROF_MARK; 0 outside xsp_out)
SHIM_PROF_END     EQU SHIM_PROF+6
SHIM_SPR_PTR      EQU $0010E032  ; long (every build: live): where xsp_set / xobj_set put the open
                                 ; list's next entry (xsp.asm PUT)

PROF_ON macro
    ifd     SHIM_TEST_PROFILE
    st      SHIM_PROF+\1
    endif
    endm

PROF_OFF macro
    ifd     SHIM_TEST_PROFILE
    sf      SHIM_PROF+\1
    endif
    endm

; PROF_MARK n: xsp_out's part n from here (a move: only where the condition codes are not live)
PROF_MARK macro
    ifd     SHIM_TEST_PROFILE
    move.b  #\1, SHIM_PROF+PROF_PHASE
    endif
    endm

; --- XSP's frame count (v1.10 Plan 2 Task 4: in the place of v0.10's xsp_wpoke buffer, whose
; rest is free: v1.10's XSP has no xsp_wpoke) ---------------------------------------------------
SHIM_XSP_OUTS     EQU $0010E0D6  ; long: xsp_out calls (frames closed)
; --- the palette upload's spread (v1.10 Plan 3 Task 7, palette.asm Pal_Blank: from the free
; range's start) -----------------------------------------------------------------------------
SHIM_PAL_PEND     EQU $0010E0DA  ; word: what is still to write -- PAL_PEND_GR / PAL_PEND_SP (the
                                 ; blocks of the lap under way) and the lap's colours left to visit
                                 ; (PAL_PEND_LEFT, from PAL_LAP)
SHIM_PAL_POS      EQU $0010E0DC  ; word: the lap's next X68000 colour (0-511)
; --- the background's cells and overlay sprites (v1.10 Plan 3 Task 8, sprites.asm Shim_BgCell,
; Bg_Flush, Bg_Heads: the free range's next bytes) -------------------------------------------
BG_RING_N         EQU 32             ; entries (a power of two): cell.w, place.w (sprites.asm)
BG_OVL_SLOTS      EQU 33             ; the overlay sprites (SPR_BG_OVL_COUNT, below)
SHIM_BG_RING      EQU $0010E0DE  ; BG_RING_N x 4 bytes: the cells queued, not yet written
SHIM_BG_OVL       EQU SHIM_BG_RING+4*BG_RING_N  ; BG_OVL_SLOTS words: per overlay sprite the
                                 ; tile it lies on (0: free; $8000 | chain << 9 | column << 5 | row)
SHIM_BG_OVLN      EQU SHIM_BG_OVL+2*BG_OVL_SLOTS  ; word: overlay sprites taken
SHIM_BG_LOST      EQU SHIM_BG_OVLN+2 ; word: overlay tiles no sprite was free for (none measured; the
                                 ; bound holds while the pages scroll together: test_bg_overlay_bound)
; (Task 8 fix round 1)
SHIM_BG_OVLC      EQU SHIM_BG_LOST+2 ; 4 bytes: overlay sprites taken per chain (0-3: page 1 left,
                                 ; right, page 0 left, right): a chain with none skips Bg_Ovl's scan
SHIM_BG_APAGE     EQU SHIM_BG_OVLC+4 ; word: _APAGE(page): the page _FILL and _WIPE draw on
SHIM_GPAL_N       EQU SHIM_BG_APAGE+2 ; word: gpalet's colour to write at the next blank: $8000 | n
                                 ; (0: none; palette.asm Shim_GPalet, Pal_Cycle)
SHIM_GPAL_C       EQU SHIM_GPAL_N+2  ; word: ... its X68000 colour
; (Plan 3 Task 9) the screen flash, palette.asm Flash_Pre / Pal_Flash: FLASH_LIT (text colour 0 lit
; this blank), FLASH_HIDE (the chains hidden this blank: Bg_Heads), FLASH_ACTIVE (Pal_Flash has work
; this blank: the lap stops FLASH_ROOM lines earlier), FLASH_BACKED (the black graphic colours'
; entries hold the back: to give back once unlit), FLASH_MAP (Flash_Map this blank)
SHIM_FLASH        EQU SHIM_GPAL_C+2
SHIM_FLASH_MAP    EQU SHIM_FLASH+2   ; 32 bytes: the fed graphic colours of word 0 (bit c & 7 of byte
                                 ; c >> 3), found ahead of a flash's lit blanks (palette.asm Flash_Map)
SHIM_TEXT_COLS    EQU SHIM_FLASH_MAP+32  ; long (fix round 4; $10E1D0 since the co-op plan's Task 2, $10E2F0 then: fix round 2's dirty flag, round
                                 ; 3's SHIM_TEXT_WIPED and the free range's last 2 bytes): bit x =
                                 ; column x of the text model may hold a dirty cell -- set after
                                 ; the cell's bit by every writer of SHIM_TEXT_DIRTY, cleared by
                                 ; Text_Flush when the column is clean (text.asm)
SHIM_TEXT_COLS_END EQU $0010E1D4 ; (v1.10 Plan 2's free range ended here: none of it is left; v1.10
                                 ; Plan 4 Task 6 freed v0.10's SHIM_SND_FXPTR: RES_FREE0, above,
                                 ; 84 bytes since the co-op plan's Tasks 2, 4, 9 and 9b took the rest, RES_FREE1
                                 ; and PB_PAL; 12 more are reclaimable from dead v0.10 state:
                                 ; docs/notes/shim.md "The port reserve")

; ==============================================================================
; THE SHIM EXTENSION SHIM_EXT_LO .. SHIM_EXT_HI - 1: the sprite pipeline, SPR_PIPE_BYTES (12,236)
; bytes in all (12,496 until the co-op plan's Task 2 removed PB_PAL from the published lists) -- the two published lists, the open list, the build's work areas and the ring's
; buffer table, one block after the other (asserted below), right under the port reserve. The
; game's window ends at SHIM_EXT_LO (GAME_RAM_HI): tools/layout.py's RAM_LIMIT follows it,
; sprites.asm fails the build if GAME_RAM_END passes it. It was 19,706 bytes before the v1.10
; port's Plan 1 Task 1 (16 KB of lists at $107000 and the work areas in the port reserve); Task 2
; moved it up against the reserve, which it shrank: docs/notes/shim-slim.md.
; ==============================================================================
SHIM_EXT_LO       EQU $0010AD56
SHIM_EXT_HI       EQU SHIM_RES_LO
GAME_RAM_HI       EQU SHIM_EXT_LO    ; the game's window: $100000 .. here (the resume clears it and
                                     ; the extension: GAME_RAM_LO .. SHIM_EXT_HI)

; --- the open sprite list: count.w, lost.w, then SPR_MAX x SPR_SIZE bytes ------------------
; entry: x.w, y.w (in pixels: what the game passed >> 6, as XSP stores them), pt.w, info.w,
; next.w (v1.10 Plan 2 Task 4: xobj_set sets its pieces, one entry each; pt's bit 15 is never
; set, but by Spr_Full's marks while it runs). The entries are chained by priority (INFO & $3F) as they are set, in
; runs: next = 0: the entry after it (same priority); -1: the last of its priority; else the
; byte offset (from the first entry) of the next run of its priority. SHIM_SPR_HEADS holds each
; priority's first entry. Priorities below $10 (not shown) are not chained. SPR_CAP entries at
; most (512 before the v1.10 port's Plan 1; the whole game's most is 178 with two players, 147
; with one: docs/notes/shim-slim.md): lost.w counts the entries XSP sets past a full list (its own
; buffer holds 512: xsp.asm, fix round 1 of v1.10 Plan 2 Task 4). In MODE 2 a full list keeps the
; first SPR_MODE2_CAP of its priority order and counts the rest as lost (xsp.asm Spr_Full: pt's
; bit 15 marks them for that moment only; v1.10 Plan 3 Task 6).
SPR_MAX           EQU 384
SPR_MODE2_CAP     EQU 256            ; XSP MODE 2 shows the first 256 of its priority order
SPR_SIZE          EQU 10
SPR_NEXT          EQU 8
SPR_LIST_BYTES    EQU 4+SPR_MAX*SPR_SIZE

; --- the published lists (XSP's three buffers on two lists of RAM; xsp_out builds one, the
; VBlank draws one) -----------------------------------------------------------------------------
; Each is ready for the VBlank (sprites.asm): the shown sprites' SCB words in four arrays of
; SPR_CAP words (tile, attribute, SCB3, SCB4), filled from the top down in drawing order: the
; front-most sprite (highest XSP priority, earliest set) at index SPR_CAP - 1, which the upload
; puts on the highest object sprite number. PB_IMG gives, per VBlank phase (the VBlank count
; & 3), the one or two runs of the arrays the upload draws, the first on the lower numbers:
; XSP MODE 1 shows 128 at a time and alternates (XSP's SP_TRANS); modes 2 and 3 one run always.
; XSP's ring of three (SHIM_XSP_W the one being written, SHIM_XSP_D the one on display) runs as
; before, but only two of its lists ever need their words at once (docs/notes/shim.md,
; "Sprites"): the list xsp_out builds takes the RAM of its number's parity (PB_SEQ & 1: buffer
; p at SHIM_PUB + p * PB_SIZE), and SHIM_XSP_BUF says which buffer each ring slot's list is in.
SPR_CAP           EQU 384            ; sprites one list holds (MODE 1 shows up to 384 in turns)
PB_COUNT          EQU 2              ; the buffers of RAM
PB_SEQ            EQU 0              ; long: SHIM_XSP_OUTS of the xsp_out that built it
PB_VIEW           EQU 4              ; word: the view its Y were computed for
PB_N              EQU 6              ; word: sprites in the arrays
PB_REQ            EQU 8              ; word: sprites XSP's caps let through (shown on the X68000
                                     ; by priority, before the Neo Geo guard; off-screen ones too)
PB_DROP           EQU 10             ; word: of those, on the Neo Geo's lines and dropped by the
                                     ; guard (one band full, or the total)
PB_MODE           EQU 12             ; word: the XSP MODE it was built in (1, 2, 3)
PB_TEXT           EQU 14             ; word: text sprites reserved: row 14's << 8 | row 16's
PB_IMG            EQU 16             ; 4 phases x (start.w, count.w, start2.w, count2.w)
PB_LINES          EQU 48             ; word: raster lines its build took (xsp_out; test and
                                     ; profile builds only: COST_START)
PB_AVAIL          EQU 50             ; 2 bytes: places left for text sprites on text row 14's
                                     ; bands, row 16's (64 less the most objects on one of them):
                                     ; Text_Flush shows no more text sprites on a row than this
PB_BG             EQU 52             ; word: nonzero for a play list (v0.10: the graphic scroll
                                     ; words its xsp_wpoke set; v1.10 Plan 3 Task 10: 1 when
                                     ; xsp_out2 gave a param -- the play loop's scroll block --
                                     ; else 0: Spr_Build)
PB_FULL           EQU PB_BG          ; byte, that word's high one (FULL VIEW Task 3): the list's mode, 0
                                     ; or, a play list built squeezed, PB_FULL_ON (view.asm
                                     ; View_Build; Spr_Build's write of PB_BG clears it)
PB_FULL_ON        EQU $80
PB_LINE           EQU 54             ; word: the places a band has for objects and text
                                     ; (SPR_LINE_OBJ, or SPR_LINE_OBJ_OVL: Spr_Build)
PB_HUDF           EQU 56             ; word: nonzero when the HUD's cells follow the list's view
                                     ; (fix-v110-menu-nameentry: the name entry's screen; view.asm
                                     ; View_Fixed, xsp.asm Xsp_Out; text.asm Text_VRow reads the
                                     ; list on display's. v0.10's R17 word, then unused)
                                     ; (v0.10's PB_PAL, the colours a list set -- count.w, then 32 x
                                     ; (palette RAM offset.w, Neo Geo colour.w) -- went with the
                                     ; co-op plan's Task 2: v1.10's lists set none, their colours go
                                     ; through palette.asm Pal_Blank; its 2 x 130 bytes are the
                                     ; co-op's block's)
PB_TILE           EQU PB_HUDF+2      ; SPR_CAP words each: SCB1 tile, SCB1 attribute, SCB3, SCB4
PB_ATTR           EQU PB_TILE+2*SPR_CAP
PB_SCB3           EQU PB_TILE+4*SPR_CAP
PB_SCB4           EQU PB_TILE+6*SPR_CAP
PB_SIZE           EQU PB_TILE+8*SPR_CAP   ; 3,130 bytes (3,260 with PB_PAL)

; --- the build's work areas ------------------------------------------------------------------
SPR_BANDS         EQU 34             ; 2 above the screen, 28 on it (224 lines), 4 below
; A priority the guard cuts is walked again (sprites.asm Spr_Cut): its candidates (on the
; screen's lines, within XSP's cap) by number c in set order; those it dropped in the list
; before go first. SPR_PREV keeps, per priority $30-$3F (the game's: graphics-recon 1.1), the
; bitmap of the candidates dropped last time (bit c; c < SPR_CAND_MAX: past it a candidate is
; never kept). XSP's cap holds MODE 1's and 2's below SPR_CAP; MODE 3 (the tests') has no cap:
; its most on one priority is 395 (step 27550, priority $34). 1,024 before the v1.10 port.
SPR_CAND_MAX      EQU 512
SPR_PREV_BYTES    EQU SPR_CAND_MAX/8 ; one priority's bitmap
SPR_PREV_SHIFT    EQU 4              ; x 4 (a priority x 4) -> x SPR_PREV_BYTES
    if 4<<SPR_PREV_SHIFT!=SPR_PREV_BYTES
    fail "shim.inc: SPR_PREV_SHIFT does not match SPR_PREV_BYTES"
    endif

; --- the pipeline's blocks, in address order -------------------------------------------------
SHIM_PUB          EQU SHIM_EXT_LO    ; PB_COUNT x PB_SIZE: buffer p at SHIM_PUB + p * PB_SIZE
SHIM_SPR_WORK     EQU SHIM_PUB+PB_COUNT*PB_SIZE       ; the open list (SPR_LIST_BYTES)
SHIM_SPR_HEADS    EQU SHIM_SPR_WORK+SPR_LIST_BYTES    ; 64 x (first.w, last.w), per priority
                                     ; (INFO & $3F): its first entry's byte offset (-1: none), and
                                     ; the last entry's of its last closed run (-1: none: xsp.asm)
SHIM_SPR_ROOM     EQU SHIM_SPR_HEADS+4*64             ; per 8-line band: places left (words)
SHIM_SPR_ROOM0    EQU SHIM_SPR_ROOM+2*SPR_BANDS       ; ... before the list's first sprite
SHIM_SPR_GWORK    EQU SHIM_SPR_ROOM0+2*SPR_BANDS      ; 2 x SPR_PREV_BYTES: kept (bit c), then
                                     ; dropped before (bit c), the priority being cut
SHIM_SPR_PREV     EQU SHIM_SPR_GWORK+2*SPR_PREV_BYTES ; 16 x SPR_PREV_BYTES, priority $30 + n
SHIM_SPR_PREVSEQ  EQU SHIM_SPR_PREV+16*SPR_PREV_BYTES ; 16 longs: the list (PB_SEQ) whose drops
                                     ; the bitmap holds (used only by the list after it)
SHIM_SPR_CIDX     EQU SHIM_SPR_PREVSEQ+4*16           ; SPR_CAND_MAX bytes: per candidate
                                     ; its SPR_YTAB index / 4 (Spr_Cut's walk 1)
SHIM_XSP_BUF      EQU SHIM_SPR_CIDX+SPR_CAND_MAX      ; 3 longs: ring slot n's buffer (xsp_out
                                     ; sets its W's as it builds; the VBlank draws its D's)
SHIM_SPR_PIPE_END EQU SHIM_XSP_BUF+4*3
SPR_PIPE_BYTES    EQU SHIM_SPR_PIPE_END-SHIM_EXT_LO
    if SHIM_SPR_PIPE_END!=SHIM_EXT_HI
    fail "shim.inc: the sprite pipeline's blocks do not fill the shim extension exactly"
    endif

; --- sprite numbers ---------------------------------------------------------------------
; 1-32 page 1's chains (left half 1-16, right 17-32), SPR_BG_OVL_FIRST .. the overlay sprites
; (BG_OVL's tiles, over their base: in front of page 1, behind page 0), then page 0's chains (left,
; right: sprites.asm BG_P0_SPR), SPR_OBJ_FIRST .. SPR_OBJ_END - 1 the objects, TEXT_SPR_FIRST ..
; 380 the text (text.asm). The hardware draws at most 96 on a line, the higher numbers in front, and
; only the sprites 1-380 (SPR_HW_LAST): one above is never drawn, whatever its words say.
; LAYOUT_ON (FULL VIEW, docs/notes/v110-fullview.md) has the same numbers, but a page's 32 sprites are the
; two half chains (16 sprites of 16 tiles) of its one half that shows; the tiles of the other wait on the
; sprites 381-444 (sprites.asm BG_PARK_SPR). SHIM_BG_LAYOUT names the one in VRAM; it changes only in
; Bg_Layout.
SPR_BG_FIRST      EQU 1
SPR_BG_COUNT      EQU 64             ; the four chains (v1.10 Plan 3 Task 8: a page's two halves)
SPR_BG_OVL_FIRST  EQU SPR_BG_FIRST+32
SPR_BG_OVL_COUNT  EQU BG_OVL_SLOTS   ; 33 overlay sprites: the most BG_OVL tiles the pages hold
                                     ; at once is 26 (the muteki census); MODE 2's 256 objects fit
SPR_OBJ_FIRST     EQU SPR_BG_FIRST+SPR_BG_COUNT+SPR_BG_OVL_COUNT    ; 98
SPR_OBJ_END       EQU 354            ; = TEXT_SPR_FIRST
SPR_OBJ_MAX       EQU SPR_OBJ_END-SPR_OBJ_FIRST       ; 256
SPR_HW_LAST       EQU 380            ; the last sprite number the hardware draws
LAYOUT_OFF        EQU 0
LAYOUT_ON         EQU 1
LAYOUT_NEW_BIT    EQU 7              ; (of the high byte)
LAYOUT_MARK_BIT   EQU 1              ; (of the high byte)
LAYOUT_RIGHT_BIT  EQU 2              ; (of the high byte)
LAYOUT_ARMED_BIT  EQU 3              ; (of the high byte)
LAYOUT_COPY_BIT   EQU 4              ; (of the high byte)
SPR_SHIP_PIECES   EQU 4              ; the most sprites the ship is made of (two, or four: xobj_set)
SPR_SHIP_PT       EQU 524            ; the ships' pieces' first pattern (either player's), and how many
SPR_SHIP_PTS      EQU 37
SPR_SHIP_PRIO     EQU $3A            ; the priority of the ship (its first) and its shots, behind the
                                     ; bullets, beams, missiles and smoke of $3F-$3B
SPR_SHIP_RES      EQU 32             ; the first of that priority's in which Ships_Keep looks for them
SPR_LINE_MAX      EQU 96             ; the hardware's sprites per line
SPR_LINE_BG       EQU 32             ; chain sprites on a line: one chain of each page (a half)
SPR_LINE_OVL      EQU 5              ; overlay sprites on a line at most (map 0's bound: 3 of page
                                     ; 0's, 2 of page 1's on one 16-line tile row)
SPR_LINE_OBJ      EQU SPR_LINE_MAX-SPR_LINE_BG        ; 64 for objects and text on a line
SPR_LINE_OBJ_OVL  EQU SPR_LINE_OBJ-SPR_LINE_OVL       ; 59 while the pages' right halves
                                     ; may show (the list's X scroll $90464 non-zero: the
                                     ; ending): the overlay sprites' places (PB_LINE)

; --- text (text.asm): the original's text plane as a cell model --------------------------
; The X68000 text plane shows 32 x 32 cells of 8x8 over the 256 x 256 field. v1.10 draws on it
; only through $2F06A (8x8 character) and $2F2AA (clear) (v1.10 Plan 3 Task 9; v0.10's were $1618,
; $173C, $1888); link.py sends those to Shim_Text8 / Shim_TextClear, which write this model. The
; VBlank (Text_Flush) draws each changed cell where TEXT_PLACE (text.asm) puts it:
;   HUD cells          -> fixed places on the fix layer at (col + 4, row + 2), whatever the view:
;                         v1.10's score and high score (text row 0), lives (row 1), bombs (rows
;                         2-3). The text font (palette PAL_TEXT, colour 0 transparent). The side
;                         strips' columns 0-3 and 36-39 hold only the strips (gfx.inc STRIP_MAP,
;                         palettes 10/11 entries 2-15, opaque), drawn once by Text_Init
;   field cells        -> the fix layer at (col + 4, row + 2 - view/8)
;   stage card / GAME OVER cells (field row 14 cols 8-24, row 16 cols 11-20) -> text sprites
;                         at (32 + 8 col, 8 row - view): they follow the view without drift
; (v0.10's bomb places, title lift and player 2's corner are off in v1.10: text.asm)
TEXT_COLS         EQU 32
TEXT_ROWS         EQU 32
SHIM_TEXT         EQU $0010E1DA  ; 1024 bytes: cell (x, y) at x * 32 + y = its character (0 blank)
SHIM_TEXT_DIRTY   EQU $0010E5DA  ; 32 longs: column x's long, bit y = the cell changed and is not
                                 ; drawn yet (set by the game's calls, cleared by the VBlank)
SHIM_TEXT_USED    EQU $0010E65A  ; 32 longs: bit y = the cell holds a nonzero character
SHIM_TEXT_ON      EQU $0010E6DA  ; long: TEXT_ON_MAGIC once Text_Init has run (the VBlank draws)
SHIM_TEXT_VROW    EQU $0010E6DE  ; word: the view / 8 the fix layer's field cells are drawn for
                                 ; (v0.10's title lift's $100 is gone: v1.10 Plan 3 Task 10)
SHIM_TEXT_SVIEW   EQU $0010E6E0  ; word: the view the text sprites' Y was last set for
SHIM_TEXT_SPRDIRTY EQU $0010E6E2 ; word: nonzero when a text sprite's cell changed
SHIM_TEXT_SPR_N   EQU $0010E6E4  ; word: text sprites shown now (see the contract below)
SHIM_TEXT_LINES   EQU $0010E6E6  ; word: the most raster lines one Text_Flush has taken (test
                                 ; builds only: COST_START)
SHIM_TEXT_SPR_MASK EQU $0010E6EA ; long: bit k = text sprite k shown
SHIM_TEXT_SPRSEQ  EQU $0010E6EE ; long: SHIM_SPR_SHOWN when the text sprites were last placed
                                 ; (a new list on display: placed again against its PB_AVAIL)
SHIM_TEXT_FIELDN  EQU $0010E6F2  ; word: field cells (TEXT_PLACE 0) holding a glyph (text.asm
                                 ; Text_Put; v1.10 Plan 3 Task 10: view.asm snaps the view to a
                                 ; multiple of 8 while nonzero -- v0.10's SHIM_TEXT_LIFT's word)
SHIM_TEXT_FIXON   EQU $0010E6F4  ; word: nonzero once a field cell with a character is drawn on the
                                 ; fix map (cleared by Text_NewRow's blank): a view row change
                                 ; then blanks the field's fix map
SHIM_BOMB_BITS    EQU $0010E6F6  ; long: bit 2 x + r - 27 = bomb place (fix column 4 + x, row r:
                                 ; 27-28; x 0-15, player 1's bombs) holds its bomb's glyph (the last
                                 ; cell drawn there was a bomb cell with a character >=
                                 ; TEXT_BOMB_BLANK); a blank bomb is drawn only over that, so field
                                 ; text sharing the place stays. Bits 32-63 (x 16-31, player 2's:
                                 ; two-player plan Task 7) are SHIM_BOMB_BITS2's 0-31
SHIM_TEXT_END     EQU $0010E6FA
SHIM_TEXT_WIPED   EQU $0010E6FA  ; byte (Task 9 fix round 3; here since round 4, in the place of
                                 ; v0.10's blank request SHIM_TEXT_BLANK, which v1.10 never set):
                                 ; a text clear with glyphs on the field's fix map whose cells are
                                 ; being drawn blank, no field glyph put since; once none is left
                                 ; dirty the fix map is blank (FIXON cleared)
SHIM_TEXT_HUDANY  EQU SHIM_TEXT_WIPED+1 ; byte (fix round 4, the word's second): a HUD cell (text rows
                                 ; 0-3) may be dirty -- set after the cell's and the column's bits
                                 ; by every writer of SHIM_TEXT_DIRTY, cleared by Text_Flush when
                                 ; its HUD walk ends with none left: only then is that walk made
SHIM_TEXT_WIPED_END EQU $0010E6FC
TEXT_ON_MAGIC     EQU $54455854  ; "TEXT"
TEXT_BUDGET       EQU 48         ; cells one VBlank draws at most, only while a palette lap is in
                                 ; flight or its request waits (the rest stay dirty): their units
                                 ; (text.asm TU_CELL; a HUD cell costs half one); else no flat cap:
                                 ; what the lines left allow (v1.10 Plan 3 Task 9 fix round 4)
TEXT_BLANK_COST   EQU 48         ; ... less this many when it blanks the field's fix map
TEXT_BOMB_CAP     EQU 28         ; v0.10's bomb cells a flush at most (about 455 cycles each); dead
                                 ; in v1.10: TEXT_BOMB_PLACES 0, no cell has a bomb place (text.asm)
; TEXT_PLACE words: TP_FIELD, TP_SPRITE + k, or the fix map address of the cell's fixed place
; (the HUD)
TP_FIELD          EQU $0000
TP_SPRITE         EQU $8000

; Text sprites -- the contract with the sprite drawing (Task 4):
; * sprites TEXT_SPR_FIRST .. TEXT_SPR_FIRST + TEXT_SPR_COUNT - 1 belong to the text: the highest
;   numbers, so they are in front of every object sprite (text in front of sprites, VC R1).
;   Object and background sprites use numbers below TEXT_SPR_FIRST and never touch these.
; * each covers 16 lines from its row's top: all of them lie on field lines TEXT_SPR_LINE_TOP ..
;   TEXT_SPR_LINE_END - 1 (screen lines minus SHIM_VIEW). SHIM_TEXT_SPR_N of them are shown now
;   (height 1; the others height 0); at most TEXT_SPR_ROW_MAX on one line. The per-line guard
;   must count SHIM_TEXT_SPR_N on every line of that span, so the hardware's 96-per-line limit
;   (which drops the highest numbers first) never reaches a text sprite.
TEXT_SPR_COUNT    EQU 27         ; row 14 cols 8-24 (k 0-16), row 16 cols 11-20 (k 17-26)
TEXT_SPR_FIRST    EQU 354        ; 354..380 (text.asm checks: the last one is sprite 380)
TEXT_SPR_LINE_TOP EQU 112        ; field row 14's top line
TEXT_SPR_LINE_END EQU 144        ; field row 16's sprites end 16 lines below line 128
TEXT_SPR_ROW_MAX  EQU 17
TEXT_FULL_TOP     EQU TEXT_SPR_LINE_TOP*7/8      ; a squeezed picture's text sprites: screen lines 98 ..
TEXT_FULL_END     EQU (TEXT_SPR_LINE_END-16)*7/8+16 ; .. 127 (row 14's 98-113, row 16's 112-127)
FULL_TEXT_ROWS    EQU 2          ; a squeezed picture's field text on the fix layer: fix row = text row + 2 - this
                                 ; (FULL VIEW Task 5: the text's rows 8-23 centred on the screen; its text
                                 ; sprites keep to the squeezed field: text.asm TEXT_SPR_CELLS_FULL)

; --- the two-player co-op (two-player plan, coop.asm): cleared at every resume (in SHIM_HIGH_LO ..
; SHIM_HIGH_HI) and, SHIM_COOP_PAD and SHIM_COOP_START2 aside, at every game's setup (Coop_Setup:
; the first step after a title pass, Coop_Pass) --------------------------------------------------
SHIM_COOP         EQU $0010E6FC
SHIM_COOP_2P      EQU SHIM_COOP+0    ; byte: 0 until P2 first joins a game (every game's setup clears
                                     ; it: ruling R1); every hook tests it first (0: the replaced
                                     ; instruction alone, no game RAM written)
SHIM_COOP_NEW     EQU SHIM_COOP+1    ; byte: COOP_NEW_SETUP from a title pass (Title_Hook) to the next
                                     ; game's first step, whose Coop_Pass sets the block up;
                                     ; COOP_NEW_REQ while a request waits (Coop_Start, Coop_P2Key);
                                     ; COOP_NEW_WORK with either (the step's start: Coop_Work): Coop_Pass
                                     ; tests this byte and SHIM_COOP_2P as one word (one test a step)
SHIM_COOP_PAD     EQU SHIM_COOP+2    ; byte: where _JOYGET's port 0 reads (iocs.asm): 0 REG_P1CNT,
                                     ; else COOP_PAD_DEMO (the demo: nothing pressed, Bios_Resume) or
                                     ; COOP_PAD_P2 (P2's context in: REG_P2CNT; Coop_Exchange)
SHIM_COOP_START2  EQU SHIM_COOP+3    ; byte: the title chose a two-player start (P2's START, Title_Hook;
                                     ; the game's first step joins P2: Coop_Starts)
SHIM_COOP_LIVE    EQU SHIM_COOP+4    ; byte: bit 0 the block is set up for this game (Title_Hook clears
                                     ; it every pass), bit 1 joins closed (the game over's last
                                     ; look, Coop_Over: no request after it; the ending, Coop_Blink)
SHIM_COOP_IN      EQU SHIM_COOP+5    ; byte: bit 0 P1, bit 1 P2 in play (alive or dying, not out)
SHIM_COOP_CTX     EQU SHIM_COOP+6    ; byte: 1 while P2's context is in the game's globals
SHIM_COOP_REQ     EQU SHIM_COOP+7    ; byte: join requests, bit 0 P1, bit 1 P2 (PLAYER_START accepted
                                     ; them, their credits taken: Coop_Start; the next Coop_Pass,
                                     ; Coop_Starts, or the game over's last look, Coop_Over, joins them)
SHIM_COOP_BOMB    EQU SHIM_COOP+8    ; byte: the bomb's owner, 1 P1, 2 P2 (Coop_PassOne)
SHIM_COOP_TAIL    EQU SHIM_COOP+9    ; byte: nonzero while the step's last pass runs (the fire
                                     ; routine $6470's tail runs in it alone: Coop_Tail)
SHIM_COOP_NFREE   EQU SHIM_COOP+10   ; word: the free-shot stack's count as each pass's $6470 began
SHIM_COOP_SCORE2  EQU SHIM_COOP+12   ; long: P2's score (Coop_Pass adds P2's score_add)
SHIM_COOP_OWN     EQU SHIM_COOP+16   ; long: bit n, shot n is P2's (Coop_Tail: Coop_Own)
SHIM_COOP_P2      EQU SHIM_COOP+20   ; COOP_P2_SIZE bytes: P2's context while P1's is in the globals
                                     ; (Coop_Exchange swaps them): v1.10's 8 runs, tools/v110.py
                                     ; COOP context (v0.10's: 40 bytes in 4 runs; the co-op plan's
                                     ; Task 2 sized it, Task 4 lays the runs out)
COOP_P2_SIZE      EQU 66
COOP_P2_SHIP      EQU 0              ; the runs' places in it (Task 4; coop.asm Coop_Exchange, COOP_RUNS):
COOP_P2_POWER     EQU 8              ; the ship's x, y, pattern, attribute ($4CC9E, 8 bytes); the power
COOP_P2_STATE     EQU 22             ; ($9047E, 14); the ship's state ($9048E, 18); the item chain
COOP_P2_CHAIN     EQU 40             ; ($4A0B6, 2); the ship's serial ($4CCC8, 2) at +$2A, as in the
COOP_P2_SERIAL    EQU 42             ; ship's own block (P2's bomb object follows SHIM_COOP_P2 as the
COOP_P2_SHIELD    EQU 44             ; original's follows $4CC9E: its +$2A, $F892); the shield
COOP_P2_STOCK     EQU 50             ; ($5938A, 6); the stock ($59392, 12: +2 bombs, +6 the death timer,
COOP_P2_SCORE_ADD EQU 62             ; +8 invulnerability, +10 lives); score_add ($4A0AA, 4)
    if (COOP_P2_SERIAL!=$2A)|(COOP_P2_SCORE_ADD+4!=COOP_P2_SIZE)
    fail "shim.inc: P2's context: the serial at +$2A (the bomb object's), the runs COOP_P2_SIZE bytes"
    endif
SHIM_COOP_TGT     EQU SHIM_COOP_P2+COOP_P2_SIZE   ; COOP_OBJECTS words, one per object's slot
                                     ; (Coop_Objects): an aimer's key when its ship was chosen (its
                                     ; handler's low word ^ its serial, bits 0-14), bit 15 set when
                                     ; it is P2 (a bullet's, an item's: chosen at each run, none kept)
COOP_OBJECTS      EQU 256            ; v1.10's pool (v110.POOL_CAP; v0.10's: 128)
SHIM_COOP_EXT2    EQU SHIM_COOP_TGT+2*COOP_OBJECTS  ; 6 bytes: P2's extend, the next extend's score
                                     ; (long) and the extends due (word): v110.COOP score_p2, the play
                                     ; loop's own being P1's ($3B62; P2's score: SHIM_COOP_SCORE2)
SHIM_COOP_SWAP    EQU SHIM_COOP_EXT2+6      ; byte: the object loop's swap in the globals around
                                     ; the handler it runs (0 none: P1 the target; COOP_SWAP_PART
                                     ; the ships' x:y longs, an aimer's; COOP_SWAP_ALL Coop_Exchange,
                                     ; a bullet's or the item's); bit 7 while a hit (Coop_Hit_2P) has
                                     ; it undone
SHIM_COOP_PROMPT  EQU SHIM_COOP_SWAP+1   ; byte: what the join prompt's cells hold (the v1.10 co-op
                                     ; plan's Task 3, Coop_Prompt): bit COOP_PR_P2 player 2's corner
                                     ; is the prompt's (PRESS START or INSERT COIN on its cells,
                                     ; COOP_PROMPT_X/_Y), COOP_PR_OFF the blink's off half (no
                                     ; text), COOP_PR_COIN INSERT COIN's text; 0: no prompt cell.
                                     ; (Player 1's corner, the plan's final fix wave: COOP_PR_P1 in
                                     ; what is due, coop.asm Coop_Want1; not held here: its cells
                                     ; are its state)
SHIM_COOP_END     EQU SHIM_COOP_PROMPT+1
SHIM_BOMB_BITS2   EQU SHIM_COOP_END  ; long: SHIM_BOMB_BITS's bits 32-63 (player 2's bomb places,
                                     ; field columns 16-31: Task 7, text.asm); not the co-op's block
                                     ; (the fix map's, as SHIM_BOMB_BITS: cleared by the resume,
                                     ; Text_Init and Text_NewRow alone)
SHIM_COOP_CREDITS EQU SHIM_BOMB_BITS2+4  ; byte: BIOS_CREDITS as Coop_Prompt last read it (the MVS;
                                     ; Coop_Blink asks again when it changes)
SHIM_COOP_P2KEY   EQU SHIM_COOP_CREDITS+1  ; byte: P2's START where the US BIOS drops it (the MVS
                                     ; only): COOP_KEY_UP up at the VBlank's last read (Coop_Blink's
                                     ; MVS path: Coop_P2Key), COOP_KEY_TUP up at the title's last
                                     ; counted pass (title.asm Title_Counts: Title_UsP2), both 0
                                     ; after a resume (a START held then is no press), COOP_KEY_SEEN a
                                     ; press in play the BIOS dropped (Coop_P2Key; Coop_Take takes it,
                                     ; masked); and the AES's START with two players (iocs.asm
                                     ; Iocs_BITSNS, the co-op plan's Task 7): COOP_KEY_HELD1 / _HELD2
                                     ; that player's START held since its join (Coop_Join; no pause
                                     ; from it until let go)
SHIM_COOP_CLR     EQU SHIM_COOP_LIVE ; the setup clears SHIM_COOP_2P, SHIM_COOP_NEW and from here on
COOP_SWAP_PART    EQU 1              ; SHIM_COOP_SWAP's kinds
COOP_SWAP_ALL_BIT EQU 1
COOP_SWAP_ALL     EQU 1<<COOP_SWAP_ALL_BIT
COOP_SWAP_UNDONE  EQU 7              ; (its bit: a hit has the swap undone)
COOP_NEW_WORK     EQU 0              ; SHIM_COOP_NEW's bits (Title_Hook's st sets them all; WORK
COOP_NEW_SETUP    EQU 1              ; bit 0, the bit the setup's test read before Task 7: Coop_Pass's
COOP_NEW_REQ      EQU 7              ; slow path for the prompt alone as then, Task 7 fix round 1)
COOP_NEW_PROMPT   EQU 6              ; (the VBlank, Coop_Blink: the join prompt's cells are due)
COOP_T_KEY        EQU 4              ; SHIM_COOP_TALLY's bits (0 / 1: a player's SHIM_COOP_IN bit,
COOP_T_OWN        EQU 5              ; joined during the tally): KEY SHIM_COOP_TKEY holds a tally's,
COOP_T_P2         EQU 6              ; OWN its panel's player chosen, P2 that player P2 (else P1)
COOP_PR_P1        EQU 0              ; the prompt's bits (the corners: SHIM_COOP_IN's bits; P1's in
                                     ; Coop_Want1's due value alone, P2's held in SHIM_COOP_PROMPT)
COOP_PR_P2        EQU 1
COOP_PR_OFF       EQU 5              ; (= GV_FRAME's blink bit, TITLE_BLINK)
COOP_PR_COIN      EQU 6
COOP_PROMPT_X     EQU 20             ; the join prompt's cells (the v1.10 co-op plan's Task 3: player 2's
COOP_PROMPT_Y     EQU 3              ; corner, text row 3 from column 20, under the HUD's HI; fixed places
COOP_PROMPT_LEN   EQU 11             ; on the fix map, text.asm TP_OF; docs/notes/v110-graphics.md row 22)
COOP_PROMPT1_X    EQU 1              ; player 1's corner's (the plan's final fix wave, the user's
                                     ; ruling of 2026-12-17: P1 out while P2 plays): row
                                     ; COOP_PROMPT_Y from column 1, under P1's score (x 1-5 its
                                     ; bombs' lower halves: blank while P1 is out); fixed places,
                                     ; TP_OF; v110-graphics.md row 24
COOP_HUD_EDGE     EQU 32             ; player 2's HUD (the v1.10 co-op plan's Task 8; coop.asm Coop_Text8,
COOP_LIVES_MAX    EQU 15             ; Coop_Score2, Coop_Blank2): player 1's row 1 / rows 2-3 cell x drawn
COOP_SCORE_X      EQU 15             ; at COOP_HUD_EDGE - x (lives x 17-31, bombs 27-31); COOP_LIVES_MAX
COOP_SCORE_Y      EQU 3              ; lives each with two players (x 16 blank between them); its score
                                     ; "SC" at (COOP_SCORE_X, COOP_SCORE_Y), 8 digits from x + 3 (18-25);
                                     ; fixed places, text.asm TP_OF; docs/notes/v110-graphics.md row 23
COOP_KEY_HELD1    EQU 0              ; SHIM_COOP_P2KEY's bits (HELD1 / HELD2: SHIM_COOP_IN's bits,
COOP_KEY_HELD2    EQU 1              ; the players'; UP: REG_STATUS_B's P2 START bit)
COOP_KEY_UP       EQU 2
COOP_KEY_TUP      EQU 3
COOP_KEY_SEEN     EQU 7              ; (bit 7: coop.asm Coop_Starts tests it with tst.b)
    if COOP_KEY_SEEN!=7
    fail "shim.inc: COOP_KEY_SEEN is SHIM_COOP_P2KEY's bit 7 (coop.asm Coop_Starts: tst.b, bpl)"
    endif
    if (COOP_KEY_HELD1!=0)|(COOP_KEY_HELD2!=1)
    fail "shim.inc: COOP_KEY_HELD1 / _HELD2 are SHIM_COOP_IN's bits (coop.asm Coop_JoinIn, iocs.asm)"
    endif
COOP_PAD_DEMO     EQU 1              ; SHIM_COOP_PAD's bits
COOP_PAD_P2_BIT   EQU 1
COOP_PAD_P2       EQU 1<<COOP_PAD_P2_BIT

; --- areas the resume clears (resume.asm Shim_Resume) ------------------------------------------
; GAME_RAM_LO .. SHIM_EXT_HI (the game's window and the extension), SHIM_STATE_LO .. SHIM_STATE_HI
; and SHIM_HIGH_LO .. SHIM_HIGH_HI (one run: the reserve from after the fault record to the I/O
; shadow), and the I/O shadow (then its image). Not cleared: the fault record, heartbeat, magic
; and restarts (below SHIM_STATE_LO), the boot stack and the preserved block (above the shadow).
SHIM_STATE_LO     EQU $0010DD3C  ; after the fault record, heartbeat, magic and restarts
SHIM_STATE_HI     EQU $0010E1DA  ; to the test builds' words' end (SHIM_HIGH_LO)
SHIM_HIGH_LO      EQU $0010E1DA  ; the text model on
SHIM_HIGH_HI      EQU $0010E960  ; to P2's START byte's end: the I/O shadow follows
; --- the I/O shadow (link.py IO_SHADOW, game.inc: the X68000 I/O operands folded into RAM) ----
; IOSH_SIZE: the linker's clusters of folded addresses take 56 bytes (patches.json io_fold:
; $E80000-$E8002B the CRTC's, $E88001 GPIP, $E8E007, $EB080A-$EB0811), rounded up to 256 (4,096
; before the v1.10 port's Plan 1 Task 2); link.py fails the build past it.
SHIM_IOSH         EQU $0010E960
IOSH_SIZE         EQU $100
; --- the boot stack: the shim's own stack while the resume fills the game's stack and copies
; main's live frames into it (interrupts masked: Shim_Fill's 44 bytes, Bios_Resume's and
; Keep_Restore's calls about 16 more), 128 bytes (512 before the v1.10 port's Plan 1 Task 2) ---
BOOT_STACK_SIZE   EQU 128
SHIM_BOOT_LO      EQU SHIM_IOSH+IOSH_SIZE
SHIM_BOOT_SP      EQU SHIM_BOOT_LO+BOOT_STACK_SIZE   ; the preserved block follows
STACK_FILL        EQU $A5C3      ; the stack below main's live frames at every resume: the
                                 ; deepest word that no longer holds it is the high-water mark

; --- timing --------------------------------------------------------------------------
; The original polls MFP GPIP bit 4 (V-DISP: 0 in vertical blank) at $1F92. The shadow
; byte IOSH_E88001 follows the Neo Geo: the VBlank IRQ clears bit 4, the LSPC timer
; (IRQ2, reloaded at every VBlank) sets it again GPIP_BLANK_LINES lines later.
GPIP_BLANK_LINES  EQU 24
GPIP_VDISP        EQU 4          ; bit
GPIP_IDLE         EQU $90        ; bits 7 (H-sync) and 4 (display) set
LSPC_TIMER_ON     EQU $0050      ; REG_LSPCMODE: timer IRQ enabled, reloaded at VBlank

; --- cost instrumentation (Plan 3 final fix wave, review M6) ----------------------------
; The most raster lines the VBlank, the sprite upload, Text_Flush and xsp_out's build took
; (SHIM_VBL_LINES, SHIM_SPR_LINES, SHIM_TEXT_LINES, SHIM_SPR_BLINES, each list's PB_LINES) are
; measured only in the test and profile builds (SHIM_TEST_VIEW, SHIM_TEST_LATE: tests/neo/
; sprites.lua and text.lua print them; SHIM_TEST_PROFILE: make timing). The cart as it ships
; leaves them 0 (tests/neo/view.lua checks it). COST_START pushes the line counter (d0 the
; line), COST_END \1 pops it and keeps the lines since in the word \1 if more (d0 the lines).
    ifd     SHIM_TEST_VIEW
SHIM_COST set 1
    endif
    ifd     SHIM_TEST_LATE
SHIM_COST set 1
    endif
    ifd     SHIM_TEST_PROFILE
SHIM_COST set 1
    endif

COST_START macro
    ifd     SHIM_COST
    bsr     Spr_Line
    move.w  d0, -(sp)
    endif
    endm

COST_END macro
    ifd     SHIM_COST
    move.w  (sp)+, d0
    bsr     Spr_Lines
    cmp.w   \1, d0
    bls.s   .\@
    move.w  d0, \1
.\@:
    endif
    endm

; --- the original's environment ----------------------------------------------------------
SSP_VALUE         EQU $00008364  ; Human68k's SSP: what _B_SUPER/_SUPER(0) return (x68k_hle)

; --- call faults: numbers stored at SHIM_FAULT+4 (vector 0) ----------------------------
FAULT_IOCS        EQU $0F00      ; + IOCS fn
FAULT_MCDRV       EQU $0400      ; + trap #4 fn: a function other than $01/$02/$03/$05/$14, or
                                 ; (group sound) fn $01 whose data is none of the tunes
FAULT_WAIT_MASKED EQU $5741      ; "WA": a shim wait with VBlank masked by the caller

; ==============================================================================
; THE PORT RESERVE'S MAP (SHIM_RES_LO-$10EAFF), in address order: every block the shim uses, and
; every free range if there is one (RES_FREE<n> .. RES_FREE<n>_END - 1, numbered from 0: the
; v1.10 port's Plan 1 Task 2 closed them up; v1.10 Plan 2 Task 4 freed v0.10's xsp_wpoke buffer,
; which Plan 3 took; v1.10 Plan 4 Task 6 freed v0.10's SHIM_SND_FXPTR: RES_FREE0; v1.10 Plan 5
; Task 6 v0.10's demo stream's state: RES_FREE1; the v1.10 co-op plan's Task 2 took PB_PAL's 260
; bytes, RES_FREE1's 8 and 20 of RES_FREE0's for the co-op's block: the reserve starts 260 bytes
; lower).
; Each block's end is asserted to be the next one's start (RES_MEETS, below; IO_SHADOW's two ends
; in resume.asm, after game.inc), so a block that grows into the next fails the build;
; tests/tools/test_shim_map.py fails on an equate
; of the shim's that lies inside a free range (an allocation not entered here), checks
; docs/notes/shim.md's table against these and that every block but the kept ones lies in a range
; the resume clears; tests/tools/test_shim_ram.py that the extension's and the reserve's blocks
; tile the shim from SHIM_EXT_LO to the stack (tools/shim_ram.py BLOCKS).
;   $10DD22-$10DD3B  the fault record, heartbeat, magic, restarts (not cleared at a resume)
;   $10DD3C-$10DD4D  the virtual supervisor flag and the call counters (SHIM_STATE_LO on: cleared)
;   $10DD4E-$10DD7D  XSP's state (xsp.asm; its frame count SHIM_XSP_OUTS below)
;   $10DD7E-$10DDCD  DOS file handles (dos.asm)
;   $10DDCE-$10DE15  the view on the screen, the sprite drawing's state (sprites.asm's build
;                    variables at SHIM_SPR_END), SHIM_SPR_AVAIL
;   $10DE16-$10DE1D  the sound ring's head, tail and count
;   $10DE1E-$10E01D  the sound ring (SND_ENTRIES x SND_SIZE)
;   $10E01E-$10E02B  the background's cell ring head and tail, view and pages; the view's
;                    build state
;   $10E02C-$10E031  SHIM_PROF (written by the profile build only; reserved in every build)
;   $10E032-$10E035  SHIM_SPR_PTR (live in every build: the open list's append pointer)
;   $10E036-$10E053  the sound drain's state (SHIM_SND_DONE .. SHIM_SND_FXC: sound.asm)
;   $10E054-$10E059  the co-op's score split (SHIM_COOP_HITBY, SHIM_COOP_1E, SHIM_COOP_P1DMG: coop.asm,
;                    the co-op plan's Task 4)
;   $10E05A-$10E05F  player 2's colours' walk (SHIM_COOP_SPR, SHIM_COOP_SPRL: coop.asm, the co-op
;                    plan's Task 9)
;   $10E060-$10E065  the stage clear's tally's players (SHIM_COOP_TKEY, SHIM_COOP_TALLY: coop.asm, the
;                    co-op plan's Task 9b)
;   $10E066-$10E067  the text's wait with FULL VIEW on (SHIM_TEXT_WAIT: resume.asm)
;   $10E068-$10E0B9  free: RES_FREE0 (82 bytes; v0.10's SHIM_SND_FXPTR, v1.10 Plan 4 Task 6, less
;                    what the co-op plan's Tasks 2, 4, 9 and 9b took)
;   $10E0BA-$10E0C3  _ADPCMSNS's busy model (SHIM_SE_BUSY .. SHIM_SE_SMPF: iocs.asm, sound.asm)
;   $10E0C4-$10E0CB  the BIOS layer's state (SHIM_BIOS_MODE .. SHIM_DEMO_LEFT: bios.asm)
;   $10E0CC-$10E0D3  the title hook's state (SHIM_TITLE_STATE .. SHIM_TITLE_COIN: title.asm) and, in it,
;                    the sprite layout ($10E0D0, SHIM_BG_LAYOUT: sprites.asm)
;   $10E0D4-$10E0D5  the kakushi code's window (SHIM_TITLE_KWAIT: title.asm); the picture's mode
;                    (SHIM_FULL: sprites.asm)
;   $10E0D6-$10E0D9  XSP's frame count (SHIM_XSP_OUTS: xsp.asm)
;   $10E0DA-$10E0DD  the palette upload's spread (SHIM_PAL_PEND, SHIM_PAL_POS: palette.asm)
;   $10E0DE-$10E1AD  the background's cell ring and overlay sprites (SHIM_BG_RING ..
;                    SHIM_BG_APAGE: sprites.asm), gpalet's colour (SHIM_GPAL_N, _C: palette.asm)
;   $10E1AE-$10E1D3  the flash's word and map, the text's columns (SHIM_FLASH .. SHIM_TEXT_COLS)
;   $10E1D4-$10E1D9  the test builds' words (SHIM_TEST_UNTIL, SHIM_TEST_RET, SHIM_TEST_CO)
;   $10E1DA-$10E6F9  the text model (SHIM_TEXT .. SHIM_TEXT_END; SHIM_BOMB_BITS last)
;   $10E6FA-$10E6FB  the text clear's mark, the HUD's dirty flag (SHIM_TEXT_WIPED, SHIM_TEXT_HUDANY: text.asm)
;   $10E6FC-$10E959  the co-op's state (SHIM_COOP .. SHIM_COOP_END: coop.asm; sized for v1.10 by
;                    the co-op plan's Task 2)
;   $10E95A-$10E95D  player 2's bomb places' bits (SHIM_BOMB_BITS2: text.asm)
;   $10E95E-$10E95F  the credits the join prompt was written for (SHIM_COOP_CREDITS), P2's START
;                    (SHIM_COOP_P2KEY: coop.asm)
;   $10E960-$10EA5F  IO_SHADOW (SHIM_IOSH, IOSH_SIZE: link.py, game.inc; its own clear)
;   $10EA60-$10EADF  the boot stack (SHIM_BOOT_LO .. SHIM_BOOT_SP)
;   $10EAE0-$10EAFF  the preserved block (SHIM_KEEP: not cleared at a resume)
; Cleared at every resume: SHIM_STATE_LO .. SHIM_HIGH_HI (two clears that meet) and the I/O
; shadow; the stack follows at STACK_LO ($10EB00).

; RES_MEETS end, start: a block's (or free range's) end must be the next one's start
RES_MEETS macro
    if (\1)!=(\2)
    fail "the port reserve's map (shim.inc): \1 is not \2"
    endif
    endm

    RES_MEETS SHIM_SPR_PIPE_END, SHIM_RES_LO
    RES_MEETS SHIM_FAULT, SHIM_RES_LO
    RES_MEETS SHIM_FAULT+8, SHIM_HEARTBEAT
    RES_MEETS SHIM_HEARTBEAT+4, SHIM_MAGIC
    RES_MEETS SHIM_MAGIC+4, SHIM_FAULT_PC
    RES_MEETS SHIM_RESTARTS+2, SHIM_STATE_LO
    RES_MEETS SHIM_STATE_LO, SHIM_SUPER
    RES_MEETS SHIM_JOY_COUNT+4, SHIM_XSP_ON
    RES_MEETS SHIM_XSP_PARAM+4*3, SHIM_FILES
    RES_MEETS SHIM_FILES_END, SHIM_VIEW
    RES_MEETS SHIM_VIEW+2, SHIM_SPR_KEY
    RES_MEETS SHIM_SPR_KEY+12, SHIM_SPR_LOW
    RES_MEETS SHIM_SPR_RUN+2, SHIM_SPR_END
    RES_MEETS SHIM_SPR_AVAIL+2, SHIM_SND_HEAD
    RES_MEETS SHIM_SND_COUNT+4, SHIM_SND
    RES_MEETS SHIM_SND_END, SHIM_BG_HEAD
    RES_MEETS SHIM_BG_END, SHIM_PROF
    RES_MEETS SHIM_PROF_END, SHIM_SPR_PTR
    RES_MEETS SHIM_SPR_PTR+4, SHIM_SND_DONE
    RES_MEETS SHIM_SND_TUNE+2, SHIM_SND_LAST
    RES_MEETS SHIM_SND_LAST+2, SHIM_SND_MUSIC
    RES_MEETS SHIM_SND_MUSIC+2, SHIM_SND_FXC
    RES_MEETS SHIM_SND_FXC+16, SHIM_SND_STATE_END
    RES_MEETS SHIM_SND_STATE_END, SHIM_COOP_HITBY
    RES_MEETS SHIM_COOP_P1DMG+4, SHIM_COOP_SPR
    RES_MEETS SHIM_COOP_SPR+4, SHIM_COOP_SPRL
    RES_MEETS SHIM_COOP_SPRL+2, SHIM_COOP_TKEY
    RES_MEETS SHIM_COOP_TKEY+4, SHIM_COOP_TALLY
    RES_MEETS SHIM_COOP_TALLY+2, SHIM_TEXT_WAIT
    RES_MEETS SHIM_TEXT_WAIT+2, RES_FREE0
    RES_MEETS RES_FREE0_END, SHIM_SE_BUSY
    RES_MEETS SHIM_SE_BUSY+2, SHIM_SE_SMP
    RES_MEETS SHIM_SE_SMP+4, SHIM_SE_STAT
    RES_MEETS SHIM_SE_STAT+2, SHIM_SE_SMPF
    RES_MEETS SHIM_SE_SMPF+2, SHIM_SE_END
    RES_MEETS SHIM_SE_END, SHIM_BIOS_MODE
    RES_MEETS SHIM_DEMO_LEFT+2, SHIM_BIOS_END
    RES_MEETS SHIM_BIOS_END, SHIM_TITLE_STATE
    RES_MEETS SHIM_TITLE_COIN+2, SHIM_TITLE_END
    RES_MEETS SHIM_TITLE_END, SHIM_TITLE_KWAIT
    RES_MEETS SHIM_TITLE_KWAIT+1, SHIM_FULL
    RES_MEETS SHIM_FULL+1, SHIM_KWAIT_END
    RES_MEETS SHIM_KWAIT_END, SHIM_XSP_OUTS
    RES_MEETS SHIM_XSP_OUTS+4, SHIM_PAL_PEND
    RES_MEETS SHIM_PAL_PEND+2, SHIM_PAL_POS
    RES_MEETS SHIM_PAL_POS+2, SHIM_BG_RING
    RES_MEETS SHIM_TEXT_COLS+4, SHIM_TEXT_COLS_END
    RES_MEETS SHIM_TEXT_COLS_END, SHIM_TEST_UNTIL
    RES_MEETS SHIM_TEST_UNTIL+2, SHIM_TEST_RET
    RES_MEETS SHIM_TEST_RET+2, SHIM_TEST_CO
    RES_MEETS SHIM_TEST_CO+2, SHIM_TEST_END
    RES_MEETS SHIM_TEST_END, SHIM_STATE_HI
    RES_MEETS SHIM_STATE_HI, SHIM_HIGH_LO
    RES_MEETS SHIM_HIGH_LO, SHIM_TEXT
    RES_MEETS SHIM_TEXT+TEXT_COLS*TEXT_ROWS, SHIM_TEXT_DIRTY
    RES_MEETS SHIM_TEXT_DIRTY+4*TEXT_COLS, SHIM_TEXT_USED
    RES_MEETS SHIM_TEXT_USED+4*TEXT_COLS, SHIM_TEXT_ON
    RES_MEETS SHIM_TEXT_FIXON+2, SHIM_BOMB_BITS
    RES_MEETS SHIM_BOMB_BITS+4, SHIM_TEXT_END
    RES_MEETS SHIM_TEXT_END, SHIM_TEXT_WIPED
    RES_MEETS SHIM_TEXT_HUDANY+1, SHIM_TEXT_WIPED_END
    RES_MEETS SHIM_TEXT_WIPED_END, SHIM_COOP
    RES_MEETS SHIM_COOP_2P+1, SHIM_COOP_NEW
    RES_MEETS SHIM_COOP_NEW+1, SHIM_COOP_PAD
    RES_MEETS SHIM_COOP_PAD+1, SHIM_COOP_START2
    RES_MEETS SHIM_COOP_START2+1, SHIM_COOP_LIVE
    RES_MEETS SHIM_COOP_LIVE+1, SHIM_COOP_IN
    RES_MEETS SHIM_COOP_IN+1, SHIM_COOP_CTX
    RES_MEETS SHIM_COOP_CTX+1, SHIM_COOP_REQ
    RES_MEETS SHIM_COOP_REQ+1, SHIM_COOP_BOMB
    RES_MEETS SHIM_COOP_BOMB+1, SHIM_COOP_TAIL
    RES_MEETS SHIM_COOP_TAIL+1, SHIM_COOP_NFREE
    RES_MEETS SHIM_COOP_NFREE+2, SHIM_COOP_SCORE2
    RES_MEETS SHIM_COOP_SCORE2+4, SHIM_COOP_OWN
    RES_MEETS SHIM_COOP_OWN+4, SHIM_COOP_P2
    RES_MEETS SHIM_COOP_P2+COOP_P2_SIZE, SHIM_COOP_TGT
    RES_MEETS SHIM_COOP_TGT+2*COOP_OBJECTS, SHIM_COOP_EXT2
    RES_MEETS SHIM_COOP_EXT2+6, SHIM_COOP_SWAP
    RES_MEETS SHIM_COOP_SWAP+1, SHIM_COOP_PROMPT
    RES_MEETS SHIM_COOP_PROMPT+1, SHIM_COOP_END
    RES_MEETS SHIM_COOP_END, SHIM_BOMB_BITS2
    RES_MEETS SHIM_BOMB_BITS2+4, SHIM_COOP_CREDITS
    RES_MEETS SHIM_COOP_CREDITS+1, SHIM_COOP_P2KEY
    RES_MEETS SHIM_COOP_P2KEY+1, SHIM_HIGH_HI
    RES_MEETS SHIM_HIGH_HI, SHIM_IOSH
    RES_MEETS SHIM_BOOT_SP, SHIM_KEEP
    if (KEEP_SUM+2>KEEP_SIZE)|(KEEP_FULLVIEW!=KEEP_HI+4)|(KEEP_FULLVIEW+2>KEEP_SIZE)
    fail "the preserved block's fields (shim.inc KEEP_*) are past KEEP_SIZE"
    endif
    RES_MEETS SHIM_KEEP_END, STACK_LO
    if STACK_TOP!=$0010F300
    fail "shim.inc: the stack's top is not the BIOS's area's start ($10F300)"
    endif
    if (SHIM_STATE_LO|SHIM_HIGH_LO|SHIM_IOSH|SHIM_BOOT_SP|SHIM_KEEP|STACK_LO|SHIM_EXT_LO)&1
    fail "shim.inc: a block of the map starts at an odd address"
    endif
