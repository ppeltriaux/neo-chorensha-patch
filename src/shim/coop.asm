; ==============================================================================
; TWO-PLAYER CO-OP (docs/superpowers/specs/2026-12-10-v110-coop-design.md, the v1.10 co-op plan:
; docs/superpowers/plans/2026-12-10-v110-coop.md; the map: docs/notes/v110-coop.md). link.py's
; GAME_HOOKS send nine of v1.10's instructions here (tools/v110.py COOP["sites"]):
;   $3D10 jsr $5E50.l          (6 bytes) -> jsr (Coop_Pass).l       the play loop: the ship, then
;                                                                   the fire routine, the stage
;                                                                   counter's clear, the objects
;   $6710 move.w $59390.l,d5   (6 bytes) -> jsr (Coop_Tail).l       the fire routine's tail: the
;                                                                   bomb timer (bne.w $6A16 follows)
;   $6176 moveq #3,d3; moveq #$1F,d4  (4) -> jsr GHOOKJT_Coop_ShipSlot.w  the ship's box: its half
;                                                                   size and slot (jsr $2F580 next)
;   $6D02 cmp.w #$1D,d3        (4 bytes) -> jsr GHOOKJT_Coop_Hit.w  the hit routine's shots test
;                                                                   (bhi.b $6D72 follows)
;   $3A60 move.l $4A0AA.l,d0   (6 bytes) -> jsr (Coop_Over).l       the play loop's game over (once
;                                                                   a game): score_add flushed
;   $17080 move.w $4A0B2.l,d0  (6 bytes) -> jsr (Coop_Item).l       the item spawner's 1UP choice:
;                                                                   the extends due (beq.b follows)
;   $DE30 bra.w $CCBC          (4 bytes) -> jsr GHOOKJT_Coop_Final.w  the ending's start (Task 7)
;   $3B16 jsr $132C.l          (6 bytes) -> jsr (Coop_Names).l      the name entry: the game over's
;   $3E3A jsr $132C.l          (6 bytes) -> jsr (Coop_Names).l      and the ending's (Task 11)
; A 6-byte site calls its label directly (game.asm assembles the jsr between pieces of game.bin)
; and returns to site + 6; a 4-byte one goes through its slot of GHOOK_JT ($7F00: game.asm's
; `jmp (<label>).l`) and returns to site + 4. The play loop's other calls, the fire routine $6470,
; `clr.w $4A0C0.l` and the objects' loop $4094 ($3D16-$3D27), are a bra.s to $3D28 now (link.py
; GAME_CODE; no branch lands in them: test_coop_recon.py test_pass_site): Coop_Pass makes them all,
; so the loop pays one test a step for them (ruling R5).
; Coop_Tail, Coop_ShipSlot, Coop_Hit, Coop_Item and Coop_Names first test SHIM_COOP_2P (0 until P2
; first joins a game; the block is cleared at every resume and at every game's setup): at 0 each
; does the replaced work alone and writes no game RAM but what the replaced instructions wrote, so
; one player runs as before (the lock-step, the timing, the demo). Coop_Over (once a game, at its
; game over: the joins' last look, Coop_Last, then the prompt's cells blanked; a P2 START in that
; step joins P2) and Coop_Final (once, at the ending's start: the joins closed) do not test it: both
; run with one player too and write shim RAM alone (no game RAM; the replaced instructions' own work
; aside). Coop_Pass tests it together with SHIM_COOP_NEW as one word: a title pass sets that byte
; (title.asm Title_Hook), so a game's first step takes the slow path once, to set the block up
; (Coop_Setup), and every other one-player step passes through. Coop_Pass ends with a jmp to the
; objects' loop, whose rts returns to $3D16 (the bra.s); the others end with the instructions
; themselves, then rts, which keeps their CCR (move and cmp set it for the bne / bhi after them;
; the moveqs' is dead: set_box's asr sets it). The routines at $5E50, $6470 and $4094 set CCR
; before they read it. While $5E50 and $6470 run, the stack holds Coop_Pass's return address too
; (4 bytes deeper than the original's).
;
; v0.10's two-player code, ported part by part to v1.10's addresses by the v1.10 co-op plan's tasks
; (Task 2 turned the group on, passing through; v0.10's coop.asm: git history, `git show
; 1ed8957:src/shim/coop.asm`); each task's part is described below. The other files' calls:
; Coop_Start (bios.asm PLAYER_START in play), Coop_Blink (bios.asm Bios_Frame's VBlank),
; Coop_NoneLeft (sprites.asm, P1's last ship's death: Z when no player is left), Coop_Text8
; (text.asm Shim_Text8, two players) and Coop_View (view.asm View_Build, two players).
; Task 3: the join prompt (v0.10's Coop_Prompt and Coop_Blink, the user's choice of 2026-10-28:
; every one-player game too; player 1's corner too since the plan's final fix wave: see Task 8 and
; Coop_Prompt1). In a title-mode game's play with the joins open player 2's corner --
; text cells COOP_PROMPT_X .. + COOP_PROMPT_LEN - 1 on row COOP_PROMPT_Y (shim.inc: row 3 from
; column 20, under the HUD's HI; text.asm TP_OF gives them fixed places, fix row 5 cols 24-34) --
; blinks PRESS START (the MVS with a credit, Free Play, the AES) or INSERT COIN (the MVS with none),
; 32 steps on and 32 off by the step counter's bit 5 (GV_FRAME, the title's TITLE_BLINK). Not in the
; demo, the title, CONFIGURE, kakushi, the game over or the name entry. Its cells are written only
; when they change (the blink's half, the text), in the main code: the step's one word test takes
; Coop_Pass's slow path for it only when the VBlank finds it due (Coop_Blink), so a one-player step
; pays nothing for it otherwise; the game over (Coop_Over) closes the joins and blanks it.
; docs/notes/v110-graphics.md row 22 declares it.
; Task 4: player 2's pass. With SHIM_COOP_2P set (a test build's join for now, SHIM_TEST_CO 2:
; Coop_Test, Coop_Join; the joins are Task 7's) a step runs the ship and the fire routine once per
; player in (Coop_PassOne), P1 first on even steps and P2 first on odd ones (GV_FRAME's bit 0),
; P2's with P2's context exchanged into the game's globals (Coop_Exchange: v110.COOP context's
; eight runs, shim.inc COOP_P2_*; _JOYGET's port 0 reads REG_P2CNT meanwhile, iocs.asm, AUTO FIRE
; with it). The fire routine's tail -- the bomb's run and the shots' move and the free list's
; rebuild -- runs in the step's last pass alone (Coop_Tail): the first one leaves through the
; routine's epilogue, so the one shot array is shared (each pass pops the free list as it finds it,
; Coop_Own marks P2's slots in SHIM_COOP_OWN) and each shot moves once a step. P2's ship is
; collision slot $1D (Coop_ShipSlot), taken off the shots for good while P2 is in (Coop_P2Enter,
; Coop_Take1D after each step's rebuild). The hits (Coop_Hit, in the objects' pass, P1's context
; in) go to their player: a shot by SHIM_COOP_OWN, slot $1E by SHIM_COOP_1E (the bomb's box: its
; owner, SHIM_COOP_BOMB, set by the pass that set it off; the shield blast's: the pass whose
; countdown ran out), $1F P1's ship, $1D P2's (the kill with P2's context in; none from the
; ship-blind hits: Coop_Blind); hits_score's damage of P2's moved to P2's score_add, and an
; object's kill score to P2's when P2's hit came last in its handler (Coop_Objects, the objects'
; loop the original's way with that look after each handler). The bomb going off in P2's pass is
; drawn from P2's ship (Coop_BombShip) and its object follows P2's (Coop_BombP2); a respawn's clear
; of the other player's bomb timer is put back. P2's score: its score_add added every fourth step
; (as the play loop adds P1's). The original's recorder never sees P2's buttons: its record halves
; are cut on the port (link.py BUILD_CODE $0F52, $1078), so the fire routine's call of $1048 only
; reads them.
; Task 5: each object's ship (Coop_Objects). The enemies' code reads the ship's place from the
; globals (player_x / player_y: v110.COOP aim), so around an object whose ship is P2 the loop puts
; P2's place in (an aimer: the nearer ship in play, chosen when first seen and every 16th step,
; SHIM_COOP_TGT) or P2's whole context (a bullet, which tests the ship itself and calls the kill;
; the item, whose tests and effects act on the globals: the ship inside its window, Coop_Reach), so
; a pickup acts on the player who touched it and a bullet kills the ship it touched; a hit inside a
; swapped handler has the swap undone (Coop_Hit_2P). A ship dead, exploding, flying out or not in
; is never a ship to aim at (Coop_InPlay); none in play: P1's place, the original's.
; Task 6: deaths, out of ships, the game over, the joining stock. A death and its respawn are the
; original's code in that player's pass (Coop_PassOne; P2's respawn 32 px right of P1's place). A
; last ship's end -- the ship's code sets the game over flag at $6152 when its death timer reaches
; $68 with no spare ship -- puts that player out (Coop_Out: its SHIM_COOP_IN bit cleared, its passes
; skipped from then on, its score_add flushed into its score, BIOS_PLAYER_MOD<n> 3) and the flag is
; cleared again while the other player is in: the play loop's game over (Coop_Over, the joins
; closed) comes once, when no player is left. An out player scores nothing (Coop_End: its score_add
; cleared at every step's end -- P1's kill shards, which the original adds to P1's, among them).
; A join or a buy-in (Coop_Join; the test build's requests for now, the joins are Task 7's): a new
; game's stock by the original's code with that player's context in ($5E0E: power 0, bombs 3, no
; shield, the respawn), 2 spare ships, score 0, a new game's extends, BIOS_PLAYER_MOD<n> 1. The
; stage clear (v1.10 has no bonus stage: its tally object $DE7C counts P1's stock into P1's score)
; pays P2's stock to P2 (Coop_Tally2), or with P1 out runs on P2's stock alone (Coop_Objects); the
; ending's fly-out ($6DD8, P1's) is P2's too (Coop_Pass_2P); P2 has its own extends (the next one
; and those due, SHIM_COOP_EXT2: Coop_Pass_2P) and the item spawner's 1UP choice is P2's with P1
; out, or with P1 in and none of its own due (Coop_Item; the latter the user's ruling of 2026-12-17:
; P2's due extends paid while P1 is in).
; Task 7: the starts, the joins and the buy-ins through the BIOS's handshake and the credits. P2's
; START at the title a two-player game (bios.asm PLAYER_START: two credits where counted, one in:
; nothing; title.asm Title_P2, the US BIOS fallback's); in play (Coop_Start, from PLAYER_START in the
; VBlank) P2's START while P2 is out, and P1's while P1 is out in a two-player game, a request
; whose credit the BIOS takes as it accepts it (one where counted: the AES and Free Play free),
; served at the next step's start (Coop_Starts) or by the game over's last look (Coop_Over: P2's
; START in the step P1's last ship ends joins P2 and the game goes on), so a credit taken always
; brings its ship in. Refused (no credit): outside a title-mode game's play, after the last look,
; in the ending (Coop_Ending: loop 2's stage 7 from its phase $300; the ending's start closes the
; joins: Coop_Final, its hook) and while the AES's pause runs (Coop_Paused; iocs.asm Iocs_BITSNS: there
; either START only ends it). The US BIOS, which never passes P2's START while P2's own credits are
; 0: Coop_P2Key reads it in play, title.asm Title_UsP2 at the title. Fix round 1: nothing of this is
; read or written in a one-player game's VBlank, pause reads or title passes on the AES (make
; cabinet's one-player cycle, cycle for cycle: iocs.asm, Coop_Blink).
; Task 8: player 2's HUD (Coop_Text8, Coop_Score2, Coop_Blank2): its score, lives and bombs mirrored
; at the right in its font; player 1's lives 15 at most while P2 is in (Task 9b: its whole row again
; from P2's out, Coop_Out); the corner the prompt's while P2 is out, its HUD's while it is in
; (text.asm Shim_Text8 routes a two-player game's text). The plan's final fix wave (the user's
; ruling of 2026-12-17; v0.10 spec lines 87-88): player 1's corner the same while P1 is out and P2
; plays --
; row 3 x 1-11 (COOP_PROMPT1_X), under P1's score, PRESS START or INSERT COIN by the same rule, its
; bombs' cells (rows 2-3 x 1-5) blank from its out (Coop_Out: Coop_Blank1) and printed again by its
; buy-in's stock (Coop_JoinIn: the prompt's cells blanked first). Coop_Prompt1 writes it at each
; two-player step's end while P1 is out (Coop_End), stateless; two-player code alone, so the
; one-player prompt's routines (Coop_Prompt, Coop_PromptWant, Coop_Row, Coop_Blink) are Task 3's
; instructions still.
; Task 9: player 2's colours. Its sprites take Neo palette PAL_P2_BASE + their block (INFO bit 13,
; which the X68000 ignores: sprites.asm ATTR's mask $2F00), the block through Coop_P2Map (the game's
; own bit 13 -- an explosion's parts, blocks 1, 5, 12: tools/mkgfx.py P2_GAME_BLOCKS -- keeps those
; palettes, since Task 9b copying the plain ones, fed with them: the original's colours; player 2's
; sprites of those blocks take 3, 6, 13 instead): what its
; pass sets before the fire routine's tail -- its ship, its muzzle flashes (Coop_Colour, from the
; open list's end as its pass began, SHIM_COOP_SPR) -- and its shots (Coop_Own: bit 13 in the
; attribute word of each it fires, which the tail draws). Their colours are static in palettes.bin
; (tools/mkgfx.py p2_palette: the ship's block 9 -- its pieces' INFO $6xx ^ the object's $F3A --
; gold, the shots' blocks 2 and 5 pink and violet; its font gold, P2_HUD), fed
; by no X68000 colour. One player: none of it runs (Coop_Tail_2P and Coop_PassOne are the two-
; player paths).
; Task 10: the view for two ships (Coop_View, from view.asm View_Build's two-player path): v0.10's
; rule -- the ships in play and alive counted, the higher whole first, the lower too when both fit,
; one ship counted followed as one player's, none the dying hold -- with v1.10's field text snap.
; Task 11: the ranking with two players (Coop_Names, at the name entry's two calls): player 1's
; entry as the original's, then player 2's on player 2's pad, each when that player's final score
; ranks; neither: player 1's call, the table alone, the original's. Each ends as the original's
; does (the END, the last letter, or by itself after its closing state: about 94 s; the user's
; ruling of 2026-12-16: no timeout added). One player: the routine itself.
; Task 12: the HUD's HI raised past player 2's score as past player 1's (Coop_Hi2: $2336's tail, at
; each of player 2's flushes: Coop_Pass_2P, Coop_Out, Coop_Names; the plan's Task 11 review M2). The
; pool with two players measured over a whole game (tests/neo/coop.lua coop_game): nothing here.
; COOP_CODE (boot.asm, after PAL_DATA) places it all in high P-ROM, above the palettes: the
; labels follow game.asm, which names them without ifd (a missing one: undefined symbol).
; ==============================================================================
COOP_SHIP       EQU GAME_ROM+$5E50  ; the ship (v110.COOP ship: its move, death, respawn, box)
COOP_FIRE       EQU GAME_ROM+$6470  ; the fire routine (v110.FIRE routine)
COOP_OBJECTS_LOOP EQU GAME_ROM+$4094 ; the objects' loop (v110.COOP objects)
COOP_TAIL_OUT   EQU GAME_ROM+$676E  ; the fire routine's epilogue (v110.COOP tail_epilogue)
COOP_HIT_OUT    EQU GAME_ROM+$6D68  ; the hit routine's epilogue (v110.COOP hit_epilogue: d0 out)
COOP_KILL       EQU GAME_ROM+$6C0E  ; the ship's kill (v110.COOP collision kill: invulnerability,
                                    ; MUTEKI, the shield, the death timer, the explosion)
COOP_HITS_LO    EQU GAME_ROM+$416C  ; hits_score (v110.COOP collision hits_score): its eight
COOP_HITS_HI    EQU GAME_ROM+$424C  ; jsr (a4) calls of the hit routine ($41AC .. $4226, one per
                                    ; slot of a byte of the collision mask; their returns $41AE ..
                                    ; $4228: collision hits_rets) all inside it, its sum added to
                                    ; score_add at $423E; hits_noscore at COOP_HITS_HI adds none.
                                    ; The hit routine is called only from those two (its address
                                    ; only in their lea $6CF6,a4: test_coop_recon), so a return in
                                    ; [COOP_HITS_LO, COOP_HITS_HI) is a scored hit
COOP_NEW_STOCK  EQU GAME_ROM+$5E0E  ; a new stock ($5E0E: power 0, bombs 3, no shield, then the
                                    ; respawn $5DA8 and the HUD's lives and bombs)
COOP_HUD_STOCK  EQU GAME_ROM+$5D36  ; the HUD's lives and bombs ($5D36: row 1 x 1-31, rows 2-3 x 1-5,
                                    ; the context's: Coop_Out reprints player 1's at P2's out)
COOP_LIVES_RET  EQU GAME_ROM+$5D56  ; the HUD's lives' print's return ($5D36's one jsr (a3) for row
                                    ; 1, a life or a blank: Coop_Text8 clips player 1's while P2 is in)
COOP_BOMB_OBJ   EQU GAME_ROM+$F882  ; the bomb object's handler ($46D00's: follows +$2C's ship)
COOP_P2_SLOT    EQU $1D             ; P2's ship's collision slot (v110.COOP p2_ship; P1's: $1F)
COOP_BOMB_SLOT  EQU $1E             ; the bomb's and the shield blast's (the hit's damage $40)
COOP_SHOT_LOG2  EQU 7               ; a shot's entry, v110.SLOT bytes (the shots: slots 0-$1D)
COOP_SHOT_SIZE  EQU 1<<COOP_SHOT_LOG2
COOP_P2_DX      EQU $800            ; P2's entry x: 32 px right of P1's ($5DA8's $2200)
COOP_TAIL_LAST  EQU 0               ; SHIM_COOP_TAIL's bits: the step's last pass (its tail runs),
COOP_TAIL_SWAP  EQU 1               ; the bomb's draw on its owner's ship (Coop_BombShip, undone)
COOP_REACH_LO   EQU GAME_ROM+$10CAA ; COOP_REACH's handlers lie in [COOP_REACH_LO, COOP_REACH_HI]
COOP_REACH_HI   EQU GAME_ROM+$1747A ; (the first bullet's, the item's)
COOP_REACH_SIZE EQU 10              ; an entry: the handler (long), wx, wy, the kind (words)
COOP_R_PLAIN    EQU 0               ; COOP_REACH's kinds: it reads the ship's place in its test alone;
COOP_R_STEER    EQU 1               ; also to turn toward the ship's side ($120BA);
COOP_R_BEAM     EQU 2               ; its test in a loop along its segments ($10E4A);
COOP_R_ITEM     EQU 3               ; the item ($1747A)
COOP_ITEM_OFF   EQU $4800           ; the item's last y ($17492: past it the chain cleared, it freed)
COOP_SCORE_SHOW EQU GAME_ROM+$2336  ; P1's score printed (and the high score raised: the flush's)
COOP_HI_RAISE   EQU GAME_ROM+$2360  ; its tail (Task 12): cmp.l HI,d0; ble; HI = d0, printed at x 23
                                    ; row 0 through a3 ($3206); a3 and a4 popped, rts
COOP_PRINT_NUM  EQU GAME_ROM+$3206  ; the number print $2336 loads into a3 ($2352)
COOP_SE_QUEUE   EQU GAME_ROM+$34AE  ; se_queue (an effect: the item spawner's 1UP cue $30)
COOP_EXTEND_STEP EQU 1000000        ; the extends' step ($38C2 the first, $3B70 each next)
COOP_TALLY      EQU GAME_ROM+$DE7C  ; the stage clear's tally (its state $78(a3), its sum $64(a3)):
COOP_TALLY_BOMB EQU $C8             ;   a bomb ($DEDA's muls.w), the shield ($DF22's addi.w),
COOP_TALLY_SHIELD EQU $1F4          ;   a spare ship ($DF90's muls.w) -- counted COOP_TALLY_STEP at
COOP_TALLY_LIFE EQU $1F4            ;   a time ($DFD0), COOP_TALLY_PAY to score_add for each count
COOP_TALLY_STEP EQU $32             ;   ($DFD8); the spare ships' state COOP_TALLY_SHIPS ($DF2C)
COOP_TALLY_PAY  EQU $1388           ;   (tests/tools/test_neo_coop.py TestCoopLivesStatic)
COOP_TALLY_SHIPS EQU $20
COOP_NAME_ENTRY EQU GAME_ROM+$132C  ; the name entry's routine (v110.COOP name_entry fn): its two
                                    ; arguments the score and the stage (pushed in that order last
                                    ; first), the table's rank searched (a score above an entry's)
COOP_RANKS      EQU 10              ; the table (GV_SCORE_TABLE: v110.SCORE_TABLE): 10 entries of
COOP_RANK_SIZE  EQU $18             ; $18 bytes, each its score's long first

COOP_CODE macro
    cnop    0, 2
COOP_IMAGE:

; ------------------------------------------------------------------------------
; The hooks: one player (SHIM_COOP_2P 0, no setup due) does the replaced work.
; ------------------------------------------------------------------------------
Coop_Pass:                          ; the play loop: the ship, the fire routine, the objects
    ifd     SHIM_TEST_COOP
    tst.b   SHIM_TEST_CO            ; (the test build: a test's request, Coop_Test)
    bne.s   Coop_Pass_New
    endif
    tst.w   SHIM_COOP_2P            ; SHIM_COOP_2P and SHIM_COOP_NEW
    bne.s   Coop_Pass_New
Coop_Pass_1P:
    jsr     (COOP_SHIP).l
    jsr     (COOP_FIRE).l
    clr.w   GV_STAGE_COUNTER        ; (the play loop's clr.w between them, kept in its place)
    jmp     (COOP_OBJECTS_LOOP).l   ; its rts: to $3D16, bra.s $3D28

; Coop_Pass's slow path: the step's start's work (SHIM_COOP_NEW's COOP_NEW_WORK, Coop_Work: a
; game's first step, COOP_NEW_SETUP set by the title's pass, the block set up; the starts and the
; requests, Coop_Starts: the title's two-player start, the joins and buy-ins Coop_Start accepted); a
; test build's request (Coop_Test); the join prompt due (COOP_NEW_PROMPT: Coop_Blink, a text clear,
; the title's pass for the game's first step): Coop_Prompt; then the one-player calls, or with
; SHIM_COOP_2P set the two-player step. A one-player game's slow path for the prompt alone takes the
; instructions it took before Task 7 (fix round 1). d0-d2/a0-a2 used ($5E50, $6470 and $4094 use
; them too: the play loop keeps nothing there).
Coop_Pass_New:
    btst    #COOP_NEW_WORK, SHIM_COOP_NEW
    beq.s   .set
    bsr     Coop_Work
.set:
    ifd     SHIM_TEST_COOP
    bsr     Coop_Test
    endif
    btst    #COOP_NEW_PROMPT, SHIM_COOP_NEW
    beq.s   .prompt
    bsr     Coop_Prompt
.prompt:
    tst.b   SHIM_COOP_2P
    beq.s   Coop_Pass_1P
; the two-player step: P2's score_add added every fourth step; the passes in the step's order (each
; player in: SHIM_COOP_IN), the last one's tail alone run (SHIM_COOP_TAIL); slot $1D taken off the
; free list again (the tail rebuilt it); the stage counter's clear; the objects' pass (Coop_Objects:
; its rts returns to $3D16).
Coop_Pass_2P:
    moveq   #3, d0                  ; P2's score: its score_add added every fourth step, as the
    and.w   GV_FRAME, d0            ; play loop adds P1's ($3B40: GV_FRAME & 3 = 0) (its print:
    bne.s   .score                  ; Coop_Score2)
    move.l  SHIM_COOP_P2+COOP_P2_SCORE_ADD, d0
    beq.s   .score
    add.l   d0, SHIM_COOP_SCORE2
    clr.l   SHIM_COOP_P2+COOP_P2_SCORE_ADD
    bsr     Coop_Hi2                ; the HUD's HI raised past it, as $2336 raises it past P1's
    btst    #1, SHIM_COOP_IN
    beq.s   .shown                  ; (P2 out: its corner the prompt's)
    bsr     Coop_Score2             ; its HUD's score (Task 8), as $3B60 prints P1's at its add
.shown:
    move.l  SHIM_COOP_EXT2, d0      ; P2's extend (as $3B62 after P1's add): its next one reached,
    cmp.l   SHIM_COOP_SCORE2, d0    ; one more due, the next a step on
    bgt.s   .score
    addi.l  #COOP_EXTEND_STEP, SHIM_COOP_EXT2
    addq.w  #1, SHIM_COOP_EXT2+4
.score:
    tst.w   GV_SHIP_STATE+6         ; the ending's fly-out ($DB1A's jsr $6DD8 in the stage's script,
    beq.s   .fly                    ; before the passes: P1's $90494 set) set for P2 too, so both
    tst.w   SHIM_COOP_P2+COOP_P2_STATE+6    ; fly out from this step's passes
    bne.s   .fly
    move.w  #1, SHIM_COOP_P2+COOP_P2_STATE+6
.fly:
    clr.b   SHIM_COOP_1E            ; (the step's collision clear, $3D0A, cleared slot $1E's box)
    moveq   #1, d0                  ; the first pass: P1 (bit 0 of SHIM_COOP_IN) ...
    moveq   #2, d1                  ; ... then P2 (bit 1)
    btst    #0, GV_FRAME+1
    beq.s   .order
    exg     d0, d1                  ; odd steps: P2 first
.order:
    and.b   SHIM_COOP_IN, d0        ; each 0 when that player is not in
    and.b   SHIM_COOP_IN, d1
    ifd     SHIM_TEST_COOP
    move.b  d0, SHIM_TEST_CO+1      ; (the test build: who runs first)
    bne.s   .trace
    move.b  d1, SHIM_TEST_CO+1
.trace:
    endif
    move.b  d1, -(sp)               ; the second pass's player (0: none)
    tst.b   d0
    beq.s   .second
    tst.b   d1
    seq     SHIM_COOP_TAIL          ; the tail in the first pass when no second one runs
    andi.b  #1<<COOP_TAIL_LAST, SHIM_COOP_TAIL
    bsr     Coop_PassOne
.second:
    move.b  (sp)+, d0
    beq.s   .take
    move.b  #1<<COOP_TAIL_LAST, SHIM_COOP_TAIL
    bsr     Coop_PassOne
.take:
    btst    #1, SHIM_COOP_IN
    beq.s   .objects
    bsr     Coop_Take1D             ; the tail freed it: P2's ship's slot again
.objects:
    clr.w   GV_STAGE_COUNTER        ; (the play loop's clr.w, after the passes as after $6470)
    bsr     Coop_Objects
; Coop_End (the two-player step's end, after the objects' pass): an out player scores nothing -- its
; score_add cleared (P1's: the kill shards' adds, $E0D2-$E6BC, which the original makes to P1's
; whoever shot; P2's: a hit by a shot still in flight); P1 out, its corner's cells (Coop_Prompt1:
; the co-op plan's final fix wave). Its rts returns to $3D16. d0 used.
Coop_End:
    move.b  SHIM_COOP_IN, d0
    btst    #0, d0
    bne.s   .p1
    clr.l   GV_SCORE_ADD
    bsr     Coop_Prompt1            ; P1 out: its corner's prompt, or blanks (registers kept)
.p1:
    btst    #1, d0
    bne.s   .out
    clr.l   SHIM_COOP_P2+COOP_P2_SCORE_ADD
.out:
    rts

; Coop_PassOne: one player's pass, d0.b = its bit in SHIM_COOP_IN (1 P1, 2 P2), P2's context in
; around it. Its ship ($5E50):
;   * the shield blast set off in it (its countdown, GV_SHIELD, 1 -> 0: $5EB4, the box on slot $1E
;     at the ship) makes slot $1E this player's this step (SHIM_COOP_1E);
;   * a respawn ($5DA8) clears the bomb timer: when the bomb is the other player's, it is put back
;     (the tail runs it on).
; Its sprites: P2's from the open list's end as its pass begins (SHIM_COOP_SPR, the lost count
; SHIM_COOP_SPRL: Coop_Colour).
; Its fire routine ($6470): the free list's count as it begins (SHIM_COOP_NFREE: Coop_Own); the
; bomb timer going 0 -> nonzero in it (B's edge, $6924: one bomb at a time) makes this player the
; bomb's owner (SHIM_COOP_BOMB) -- P2's: its bomb object follows P2's ship (Coop_BombP2); the
; bomb's draw on its owner's ship undone (Coop_Tail_2P). Its deaths (the original's: Task 6): P2's
; respawn ($5DA8: x $2200, invulnerability $100 -- after the ship's call only in the pass that
; respawned it, $5E70 takes one off first) moved COOP_P2_DX right; its last ship's end (the game over
; flag 0 -> 1 in it: $6152) puts the player out (Coop_Out). Frame: 6(sp) the player, 4(sp) the game
; over flag as the pass began, 2(sp) the bomb timer, 0(sp) the shield blast's countdown.
; d0-d2/a0-a1 used.
Coop_PassOne:
    move.b  d0, -(sp)               ; 6(sp): the player
    cmpi.b  #2, d0
    bne.s   .in
    bsr     Coop_Exchange           ; P2's context in
    move.l  SHIM_SPR_PTR, SHIM_COOP_SPR ; its sprites from here (Coop_Colour)
    move.w  SHIM_SPR_WORK+2, SHIM_COOP_SPRL ; the lost count then
.in:
    move.w  GV_GAME_OVER, -(sp)     ; 4(sp): the game over flag as the pass began
    move.w  GV_BOMB_TIMER, -(sp)    ; 2(sp): the bomb timer as the pass began
    move.w  GV_SHIELD, -(sp)        ; 0(sp): the shield blast's countdown
    jsr     (COOP_SHIP).l
    tst.b   SHIM_COOP_CTX
    beq.s   .placed
    cmpi.w  #$100, GV_STOCK+8
    bne.s   .placed
    addi.w  #COOP_P2_DX, GV_SHIP    ; P2 respawned in it: 32 px right of P1's place
.placed:
    cmpi.w  #1, (sp)
    bne.s   .blast
    tst.w   GV_SHIELD
    bne.s   .blast
    move.b  6(sp), SHIM_COOP_1E     ; the blast went off: slot $1E this player's
.blast:
    tst.w   GV_BOMB_TIMER
    bne.s   .kept                   ; (no respawn, or no bomb)
    move.w  2(sp), d0
    beq.s   .kept
    move.b  SHIM_COOP_BOMB, d1      ; a respawn cut a bomb short: the other player's goes on
    cmp.b   6(sp), d1
    beq.s   .kept
    move.w  d0, GV_BOMB_TIMER
.kept:
    move.w  GV_BOMB_TIMER, (sp)     ; 0(sp): the bomb timer as the fire routine begins
    move.w  GV_SHOTS_FREE, SHIM_COOP_NFREE
    jsr     (COOP_FIRE).l
    bclr    #COOP_TAIL_SWAP, SHIM_COOP_TAIL
    beq.s   .drawn
    bsr     Coop_BombShip           ; the bomb drawn on its owner's ship: the ships back
.drawn:
    moveq   #0, d2
    tst.w   (sp)
    bne.s   .owner
    tst.w   GV_BOMB_TIMER
    beq.s   .owner
    move.b  6(sp), d2               ; set off in this pass: this player's
    move.b  d2, SHIM_COOP_BOMB
.owner:
    tst.b   SHIM_COOP_CTX
    beq.s   .over
    bsr     Coop_Exchange           ; and out again
    tst.b   d2
    beq.s   .over
    bsr     Coop_BombP2             ; P2's bomb object: on P2's ship
.over:
    tst.w   4(sp)
    bne.s   .out
    tst.w   GV_GAME_OVER
    beq.s   .out
    move.b  6(sp), d0               ; its last ship's end: out
    bsr     Coop_Out
.out:
    addq.l  #8, sp
    rts

; Coop_Out (Coop_PassOne, P1's context in: d0.b the player, 1 | 2, whose last ship's end set the game
; over flag; Coop_Over, P1 in a one-player game whose last look took P2's request): the player out
; -- its SHIM_COOP_IN bit cleared, BIOS_PLAYER_MOD<n> PLAYER_MOD_OVER, its score_add flushed into its
; score (P1's as the play loop's flush, $3B4C-$3B60: its print too; P2's into SHIM_COOP_SCORE2, the
; HUD's HI raised past it, Coop_Hi2) -- its corner the join prompt's while the other plays on
; (COOP_NEW_PROMPT: P2's again; P1's, the co-op plan's final fix wave, the user's ruling of
; 2026-12-17: its bombs' cells blank at once, Coop_Blank1 -- at every P1 out, P2 out before it or
; not, as Coop_Blank2 at every P2 out: no bomb cut in half under Coop_Prompt1's row -- its lives
; row 0 lives already, the prompt Coop_Prompt1's from this step's end, Coop_End), P2 out
; with P1 in: P1's lives and bombs printed again, COOP_HUD_STOCK, its lives row whole now P2 is
; out -- Coop_Text8 clips it only while P2 is in, the user's ruling of 2026-12-16 -- and the flag
; cleared while the other player is in (kept: the play loop's game over at its next top, $3A50).
; d0-d3/a0-a2 used ($2336's tail, through Coop_Hi2 too; $5D36's).
Coop_Out:
    andi.w  #3, d0
    lea     BIOS_PLAYER_MOD1-1, a0
    move.b  #PLAYER_MOD_OVER, (a0,d0.w)
    cmpi.b  #2, d0
    beq.s   .p2
    bclr    #0, SHIM_COOP_IN
    move.l  GV_SCORE_ADD, d0
    beq.s   .p1
    add.l   d0, GV_SCORE
    clr.l   GV_SCORE_ADD
    jsr     (COOP_SCORE_SHOW).l
.p1:
    bsr     Coop_Blank1             ; its bombs' cells blank at once, P2 in or out (the prompt:
    bra.s   .left                   ; Coop_Prompt1, at this step's end, Coop_End)
.p2:
    bclr    #1, SHIM_COOP_IN
    bset    #COOP_NEW_PROMPT, SHIM_COOP_NEW ; (its corner the join prompt's again: Coop_Prompt)
    move.l  SHIM_COOP_P2+COOP_P2_SCORE_ADD, d0
    add.l   d0, SHIM_COOP_SCORE2
    clr.l   SHIM_COOP_P2+COOP_P2_SCORE_ADD
    bsr     Coop_Hi2                ; (the HUD's HI past it: Task 12)
    bsr     Coop_Blank2             ; its HUD's cells blank at once (the prompt's next step)
    btst    #0, SHIM_COOP_IN
    beq.s   .left
    jsr     (COOP_HUD_STOCK).l      ; P1's lives row whole again (P2 out: no clip), its bombs
.left:
    tst.b   SHIM_COOP_IN
    beq.s   .none
    clr.w   GV_GAME_OVER            ; a player left: no game over
.none:
    rts

; Coop_BombShip: the ship's x and y ($4CC9E's first long) and the other player's exchanged (twice
; the identity). d0 used.
Coop_BombShip:
    move.l  GV_SHIP, d0
    move.l  SHIM_COOP_P2+COOP_P2_SHIP, GV_SHIP
    move.l  d0, SHIM_COOP_P2+COOP_P2_SHIP
    rts

; Coop_BombP2 (P1's context back in): the bomb object B's edge spawned in P2's pass ($69C2: its +$2C
; the ship's block, $4CC9E, its +$2A the serial; $F882 follows +$2C's x and y and frees itself when
; +$2C's serial is not its own) follows SHIM_COOP_P2, P2's ship's block (COOP_P2_SERIAL at +$2A, as
; in the ship's). a0 used.
Coop_BombP2:
    movea.l GV_OBJ_HEAD, a0
.next:
    cmpa.w  #0, a0
    beq.s   .out
    cmpi.l  #COOP_BOMB_OBJ, $24(a0)
    bne.s   .step
    cmpi.l  #GV_SHIP, $2C(a0)
    bne.s   .step
    move.l  #SHIM_COOP_P2+COOP_P2_SHIP, $2C(a0)
.step:
    movea.l $1E(a0), a0
    bra.s   .next
.out:
    rts

; Coop_Objects (the two-player step's objects' pass): the original's loop ($4094: the list from its
; head, each handler called with its object pushed, the next read after it), each object run with
; its ship's place or context in (Coop_Run) and a look after its handler (Coop_Run). Its ship:
;   * the bomb object ($F882): none (it follows its ship's block, +$2C: Coop_BombP2);
;   * a bullet's or the item's (COOP_REACH, Coop_Reach; the ships in play looked at again first, a
;     bullet earlier in the pass may have killed one): P2 -- P2's whole context in around it (its
;     own test of the ship, its kill's call, the item's tests and effects all act on the globals);
;   * an aimer's (any other: the enemies' code reads player_x / player_y, v110.COOP aim): the nearer
;     ship in play (Coop_Near), chosen when the object is first seen at its slot (SHIM_COOP_TGT: its
;     handler's low word ^ its serial, bit 15 P2), every 16th step (GV_FRAME & 15 = 0) and when its
;     ship has left play -- P2: P2's place in around it (the x:y long, Coop_BombShip).
; The item gone past the field's bottom ($17492: its chain cleared) clears both players' chains.
; d0-d2/a0-a1 used, d3-d7/a3-a5 kept (the handlers keep them too: C's).
Coop_Objects:
    movem.l d3-d7/a3-a5, -(sp)
    move.l  GV_SHIP, d7             ; P1's place (x:y), as the passes left it (no handler moves it)
    move.l  SHIM_COOP_P2+COOP_P2_SHIP, d6   ; P2's
    bsr     Coop_InPlay             ; d5: the ships in play
    moveq   #15, d4
    and.w   GV_FRAME, d4            ; d4 0: the aimers choose again
    lea     SHIM_COOP_TGT, a5
    movea.l GV_OBJ_HEAD, a3
.next:
    cmpa.w  #0, a3
    beq     .done
    clr.b   SHIM_COOP_HITBY         ; (first: the test build's look at the object, coop.lua)
    clr.l   SHIM_COOP_P1DMG
    moveq   #-1, d3                 ; (no reach kind)
    moveq   #0, d1                  ; (no swap)
    move.l  $24(a3), d0
    cmpi.l  #COOP_REACH_LO, d0
    bcs.s   .low
    cmpi.l  #COOP_REACH_HI, d0
    bhi.s   .aim
    lea     COOP_REACH(pc), a4
    moveq   #COOP_REACH_N-1, d2
.find:
    cmp.l   (a4), d0
    beq.s   .reach
    lea     COOP_REACH_SIZE(a4), a4
    dbra    d2, .find
    bra.s   .aim
.low:
    cmpi.l  #COOP_BOMB_OBJ, d0
    beq.s   .run                    ; the bomb object: no swap
    cmpi.l  #COOP_TALLY, d0
    beq     .tally
.aim:
    move.w  a3, d1                  ; its slot's word in SHIM_COOP_TGT ((a3 >> 7) & $FF, the pool
    lsr.w   #6, d1                  ; $80-byte objects)
    andi.w  #(COOP_OBJECTS-1)*2, d1
    lea     (a5,d1.w), a4
    move.w  $2A(a3), d1
    eor.w   d0, d1
    andi.w  #$7FFF, d1              ; d1: its key
    move.w  (a4), d0
    move.w  d0, d2
    andi.w  #$7FFF, d2
    cmp.w   d2, d1
    bne.s   .choose                 ; first seen at its slot
    tst.w   d4
    beq.s   .choose                 ; the 16th step
    moveq   #1, d2
    tst.w   d0
    bpl.s   .was
    moveq   #2, d2
.was:
    and.b   d5, d2
    bne.s   .chosen                 ; its ship still in play
.choose:
    bsr     Coop_Near
    cmpi.b  #2, d0
    bne.s   .key
    ori.w   #$8000, d1
.key:
    move.w  d1, (a4)
    move.w  d1, d0
.chosen:
    moveq   #0, d1
    tst.w   d0
    bpl.s   .run
    moveq   #COOP_SWAP_PART, d1
    bra.s   .run
.reach:
    bsr     Coop_InPlay
    move.w  8(a4), d3               ; its kind
    bsr     Coop_Reach
    moveq   #0, d1
    cmpi.b  #2, d0
    bne.s   .run
    moveq   #COOP_SWAP_ALL, d1
.run:
    bsr     Coop_Run
    cmpi.w  #COOP_R_ITEM, d3
    bne.s   .step
    cmpi.w  #COOP_ITEM_OFF, 2(a3)
    ble.s   .step
    clr.w   GV_CHAIN                ; the item lost: both players' chains
    clr.w   SHIM_COOP_P2+COOP_P2_CHAIN
.step:
    movea.l $1E(a3), a3
    bra     .next
.tally:
    movea.l a3, a0
    bsr     Coop_TallyKey           ; (d1 used)
    moveq   #0, d1
    move.b  SHIM_COOP_TALLY, d2
    move.b  d2, d0
    not.b   d0
    and.b   SHIM_COOP_IN, d0        ; d0 bit n: player n + 1 counts (in, not joined during it)
    bset    #COOP_T_OWN, d2
    bne.s   .owner                  ; (its panel's player chosen already)
    btst    #0, d0
    bne.s   .tpick                  ; P1 counts: the panel P1's (the original's)
    btst    #1, d0
    beq.s   .tpick                  ; (neither: P1's, its pay an out player's or dropped)
    bset    #COOP_T_P2, d2          ; P2 alone counts: the panel P2's
.tpick:
    move.b  d2, SHIM_COOP_TALLY
.owner:
    btst    #COOP_T_P2, d2
    bne.s   .alone
    cmpi.w  #COOP_TALLY_SHIPS, $78(a3)
    bne.s   .p1
    btst    #1, d0
    beq.s   .p1
    bsr     Coop_Tally2             ; P2 counts: its stock to P2's score
    moveq   #0, d1
.p1:
    btst    #0, SHIM_COOP_TALLY
    beq.s   .run                    ; (P1's stock: the original's)
    move.l  GV_SCORE_ADD, -(sp)     ; P1 bought back in during it: its pay dropped
    bsr     Coop_Run
    move.l  (sp)+, GV_SCORE_ADD
    bra     .step
.alone:
    move.l  SHIM_COOP_P2+COOP_P2_SCORE_ADD, -(sp)
    bsr     Coop_Exchange           ; the tally on P2's stock (shown and paid), its text the field's
    eori.b  #1, SHIM_COOP_CTX       ; (Shim_Text8's P1 path: no P2 HUD cell)
    bsr     Coop_Run
    eori.b  #1, SHIM_COOP_CTX
    bsr     Coop_Exchange
    move.l  (sp)+, d0
    btst    #1, SHIM_COOP_TALLY
    beq     .step
    move.l  d0, SHIM_COOP_P2+COOP_P2_SCORE_ADD ; P2 bought back in during it: its pay dropped
    bra     .step
.done:
    movem.l (sp)+, d3-d7/a3-a5
    rts

; Coop_TallyKey (a0 the tally object): SHIM_COOP_TALLY this tally's -- SHIM_COOP_TKEY its slot's
; address (low word) and serial (+$2A: the pool's free and alloc each change it); another tally's
; starts with nothing known (COOP_T_KEY alone). d1 used.
Coop_TallyKey:
    move.w  a0, d1
    swap    d1
    move.w  $2A(a0), d1
    btst    #COOP_T_KEY, SHIM_COOP_TALLY
    beq.s   .new
    cmp.l   SHIM_COOP_TKEY, d1
    beq.s   .out
.new:
    move.l  d1, SHIM_COOP_TKEY
    move.b  #1<<COOP_T_KEY, SHIM_COOP_TALLY
.out:
    rts

; Coop_TallyJoin (Coop_JoinIn: d0.b the player, 1 | 2): a join or a buy-in while the stage clear's
; tally runs (its object, COOP_TALLY, in the list) -- the player's bit in SHIM_COOP_TALLY: its stock
; counts 0 in that tally (the user's ruling of 2026-12-16: Coop_Objects). d1/a0 used, d0 kept.
Coop_TallyJoin:
    movea.l GV_OBJ_HEAD, a0
.next:
    cmpa.w  #0, a0
    beq.s   .out
    cmpi.l  #COOP_TALLY, $24(a0)
    beq.s   .tally
    movea.l $1E(a0), a0
    bra.s   .next
.tally:
    bsr.s   Coop_TallyKey
    or.b    d0, SHIM_COOP_TALLY
.out:
    rts

; Coop_Tally2 (Coop_Objects: the tally at its spare ships' state, both players in): P2's stock paid
; to P2 as the tally pays P1's -- the sum, bombs x COOP_TALLY_BOMB, the shield COOP_TALLY_SHIELD,
; spare ships x COOP_TALLY_LIFE, paid COOP_TALLY_PAY for each COOP_TALLY_STEP of it or part
; ($DFC4-$DFD8's count) -- added to P2's score_add at once: the panel shows P1's figures (v1.10's
; tally is one panel), P2's shows on its HUD's score at the next flush (Coop_Score2). d0-d1 used.
Coop_Tally2:
    move.w  SHIM_COOP_P2+COOP_P2_STOCK+2, d0
    muls.w  #COOP_TALLY_BOMB, d0
    tst.w   SHIM_COOP_P2+COOP_P2_SHIELD+4
    beq.s   .ships
    addi.w  #COOP_TALLY_SHIELD, d0
.ships:
    move.w  SHIM_COOP_P2+COOP_P2_STOCK+10, d1
    muls.w  #COOP_TALLY_LIFE, d1
    add.w   d1, d0
    ble.s   .out
    ext.l   d0
    addi.l  #COOP_TALLY_STEP-1, d0
    divu.w  #COOP_TALLY_STEP, d0    ; (the counts in the low word)
    mulu.w  #COOP_TALLY_PAY, d0
    add.l   d0, SHIM_COOP_P2+COOP_P2_SCORE_ADD
.out:
    rts

; Coop_Run (Coop_Objects: a3 the object, d1.b the swap around its handler -- 0, COOP_SWAP_PART,
; COOP_SWAP_ALL -- in SHIM_COOP_SWAP while it runs, undone after it): its handler called; then,
; when P2's hit came last in it (SHIM_COOP_HITBY, Coop_Credit), what it added to P1's score_add
; beyond P1's scored hits (SHIM_COOP_P1DMG; P2's were moved already) -- its kill's score ($6D9A) --
; is moved to P2's score_add. d0-d1/a0 used.
Coop_Run:
    move.l  GV_SCORE_ADD, -(sp)     ; (P1's: the swap not in yet)
    move.b  d1, SHIM_COOP_SWAP
    beq.s   .call
    bsr     Coop_Swap
.call:
    move.l  a3, -(sp)
    movea.l $24(a3), a0
    jsr     (a0)
    addq.l  #4, sp
    tst.b   SHIM_COOP_SWAP
    beq.s   .look
    bsr     Coop_Swap               ; (undone: P1's in again)
    clr.b   SHIM_COOP_SWAP
.look:
    move.l  (sp)+, d0               ; score_add before it
    cmpi.b  #2, SHIM_COOP_HITBY
    bne.s   .out
    sub.l   GV_SCORE_ADD, d0
    neg.l   d0                      ; its change ...
    sub.l   SHIM_COOP_P1DMG, d0     ; ... less P1's scored hits: the kill's
    beq.s   .out
    sub.l   d0, GV_SCORE_ADD
    add.l   d0, SHIM_COOP_P2+COOP_P2_SCORE_ADD
.out:
    rts

; Coop_Swap: SHIM_COOP_SWAP's swap in, or out (twice the identity): COOP_SWAP_ALL the contexts
; (Coop_Exchange), else the ships' places (Coop_BombShip). Every register kept.
Coop_Swap:
    btst    #COOP_SWAP_ALL_BIT, SHIM_COOP_SWAP
    bne     Coop_Exchange
    move.l  d0, -(sp)
    bsr     Coop_BombShip
    move.l  (sp)+, d0
    rts

; Coop_InPlay: d5.b the ships in play -- bit 0 P1, bit 1 P2: in (SHIM_COOP_IN), the death timer 0
; (not dead, not exploding), the fly-out 0 (the ship's state's +6). d0 used.
Coop_InPlay:
    moveq   #0, d5
    move.b  SHIM_COOP_IN, d0
    btst    #0, d0
    beq.s   .p2
    tst.w   GV_STOCK+6
    bne.s   .p2
    tst.w   GV_SHIP_STATE+6
    bne.s   .p2
    moveq   #1, d5
.p2:
    btst    #1, d0
    beq.s   .out
    tst.w   SHIM_COOP_P2+COOP_P2_STOCK+6
    bne.s   .out
    tst.w   SHIM_COOP_P2+COOP_P2_STATE+6
    bne.s   .out
    addq.b  #2, d5
.out:
    rts

; Coop_Near: d0 = the nearer ship in play (d5) to the object (a3), 1 | 2, by |dx| + |dy| (d7 P1's
; place, d6 P2's; a tie: P1); none in play: P1, the original's. d2/a0-a1 used.
Coop_Near:
    moveq   #1, d0
    cmpi.b  #3, d5
    beq.s   .both
    cmpi.b  #2, d5
    bne.s   .out
    moveq   #2, d0
.out:
    rts
.both:
    move.l  d6, d0
    bsr.s   Coop_Dist
    movea.l d0, a1                  ; P2's
    move.l  d7, d0
    bsr.s   Coop_Dist               ; P1's
    cmp.l   a1, d0
    bhi.s   .p2
    moveq   #1, d0
    rts
.p2:
    moveq   #2, d0
    rts

; Coop_Dist: d0 a ship's place (x:y) -> d0.l its |dx| + |dy| from the object (a3). d2/a0 used.
Coop_Dist:
    movea.w 2(a3), a0
    move.w  d0, d2
    ext.l   d2
    sub.l   a0, d2
    bpl.s   .y
    neg.l   d2
.y:
    swap    d0
    movea.w (a3), a0
    ext.l   d0
    sub.l   a0, d0
    bpl.s   .x
    neg.l   d0
.x:
    add.l   d2, d0
    rts

; Coop_Reach: d0 = the ship of a bullet or the item (a3; a4 its COOP_REACH entry, d3 its kind; d5
; the ships in play), 1 | 2 -- none in play: P1; the ships in play inside its window where it is
; tested: a bullet's after its handler's move (its place + its speed $3C/$3E: each moves first, then
; tests, so a ship is found in the step the original finds it), the item's around its place (its
; reach holds its fall), the beam: both (its segments trail its head) -- both, the step's first
; pass's player (P1 on even steps, P2 on odd:
; one of two touching an item in one step, the first to touch it gets it); one: that one; none:
; the steerer the nearer (it turns toward its ship's side), else P1 when in play, else P2 (never a
; ship out of play: no hit on, no pickup by a dead ship). d0-d2/a0-a1 used.
Coop_Reach:
    moveq   #1, d0
    tst.b   d5
    beq.s   .out
    moveq   #3, d2
    cmpi.w  #COOP_R_BEAM, d3
    beq.s   .ins
    movea.w (a3), a0                ; the place it is tested at (a0 x, a1 y)
    movea.w 2(a3), a1
    cmpi.w  #COOP_R_ITEM, d3
    beq.s   .at
    adda.w  $3C(a3), a0             ; a bullet: after its move
    adda.w  $3E(a3), a1
.at:
    moveq   #0, d2
    move.l  d7, d0
    bsr.s   Coop_Window
    bne.s   .w2
    moveq   #1, d2
.w2:
    move.l  d6, d0
    bsr.s   Coop_Window
    bne.s   .ins
    addq.b  #2, d2
.ins:
    move.b  d2, d1
    and.b   d5, d1
    beq.s   .none
    cmpi.b  #3, d1
    beq.s   .first
    moveq   #0, d0
    move.b  d1, d0
    rts
.first:
    moveq   #1, d0
    btst    #0, GV_FRAME+1
    beq.s   .out
    moveq   #2, d0
    rts
.none:
    cmpi.w  #COOP_R_STEER, d3
    beq     Coop_Near
    moveq   #1, d0
    btst    #0, d5
    bne.s   .out
    moveq   #2, d0
.out:
    rts

; Coop_Window: Z set when the place a0 (x), a1 (y) is inside the window of COOP_REACH's entry a4
; around the ship at d0 (x:y): |y - sy| <= wy, |x - sx| <= wx (words, as the original's test). d0-d1
; used.
Coop_Window:
    move.w  a1, d1
    sub.w   d0, d1
    bpl.s   .y
    neg.w   d1
.y:
    cmp.w   6(a4), d1
    bhi.s   .out                    ; (Z clear)
    swap    d0
    move.w  a0, d1
    sub.w   d0, d1
    bpl.s   .x
    neg.w   d1
.x:
    cmp.w   4(a4), d1
    bhi.s   .out
    moveq   #0, d1                  ; (Z)
.out:
    rts

; COOP_REACH: the bullets (v110.COOP aim bullets: the kill's callers) and the item, by handler; each
; one's window, the immediates of its own test of the ship's place (|dx| <= wx, |dy| <= wy around
; it: `move.w #w, dn; sub.w <ship>, dn; add.w <object>, dn; cmp.w #2w, dn`) -- the item's its parts'
; reach (a ring of radius $540, each part's $200 by $2C0, its fall of $20 first) -- and its kind
; (tests/tools/test_neo_coop.py TestCoopAimStatic holds them to the original's code).
    cnop    0, 2
COOP_REACH:
    dc.l    GAME_ROM+$10CAA         ; reach: the kill at $10D58
    dc.w    $80, $100, COOP_R_PLAIN
    dc.l    GAME_ROM+$10E4A         ; reach: the beam, its test along its segments (the kill $10ECC)
    dc.w    $C0, $140, COOP_R_BEAM
    dc.l    GAME_ROM+$10FF0         ; reach
    dc.w    $100, $180, COOP_R_PLAIN
    dc.l    GAME_ROM+$11198         ; reach
    dc.w    $80, $100, COOP_R_PLAIN
    dc.l    GAME_ROM+$112CC         ; reach
    dc.w    $C0, $140, COOP_R_PLAIN
    dc.l    GAME_ROM+$11418         ; reach
    dc.w    $100, $180, COOP_R_PLAIN
    dc.l    GAME_ROM+$120BA         ; reach: it turns toward its ship's side as it crosses its line
    dc.w    $C0, $140, COOP_R_STEER
    dc.l    GAME_ROM+$12786         ; reach: back to its parent, its score ($6D9A)
    dc.w    $440, $4C0, COOP_R_PLAIN
    dc.l    GAME_ROM+$1747A         ; reach: the item, its three parts
    dc.w    $740, $820, COOP_R_ITEM
COOP_REACH_N    EQU (*-COOP_REACH)/COOP_REACH_SIZE
    if (COOP_REACH_N!=9)
    fail "coop.asm COOP_REACH: the eight bullets and the item"
    endif

; ------------------------------------------------------------------------------
; The other hooks: one player (SHIM_COOP_2P 0) does the replaced work, two players theirs.
; ------------------------------------------------------------------------------
Coop_Tail:                          ; move.w $59390.l,d5 (the bomb timer; bne.w $6A16 follows)
    tst.b   SHIM_COOP_2P
    bne.s   Coop_Tail_2P
    move.w  GV_BOMB_TIMER, d5
    rts

Coop_ShipSlot:                      ; moveq #3,d3; moveq #$1F,d4 (the ship's box; set_box follows)
    tst.b   SHIM_COOP_2P
    bne.s   Coop_ShipSlot_2P
    moveq   #3, d3
    moveq   #$1F, d4
    rts
Coop_ShipSlot_2P:                   ; (two players: the slot of the ship whose context is in)
    moveq   #3, d3
    moveq   #$1F, d4
    tst.b   SHIM_COOP_CTX
    beq.s   .p1
    moveq   #COOP_P2_SLOT, d4       ; P2's pass: P2's ship's slot
.p1:
    rts

; Coop_Over (move.l $4A0AA.l,d0 at $3A60: the play loop's game over, once no player is left): the
; last look (Coop_Last, masked: a request Coop_Start accepted -- its credit taken -- since this
; step's Coop_Pass, a START in the step the last ship ended). None: the joins closed in that same
; masked moment, the prompt's cells blanked (Coop_Prompt), the replaced move (shim RAM only; no CCR
; read after it). A request: one player, P1 out first (Coop_Out: its last ship ended, as a
; two-player game's out player); the players asked for join (Coop_JoinReq), the flag cleared, and
; the loop goes on at $3B20 (the step, as $3A56's beq.w would: d6 the flag, 0; a3 loaded again before
; its use; the return to $3A66 dropped). The test build: a VBlank first on request (Coop_TestLate).
; d0-d2/a0-a1 used (the loop keeps nothing there across $3A60).
COOP_LOOP_STEP  EQU GAME_ROM+$3B20  ; the play loop's step ($3A56's beq.w target)
Coop_Over:
    ifd     SHIM_TEST_COOP
    bsr     Coop_TestLate
    endif
    bsr     Coop_Last
    bne.s   .join
    bsr     Coop_Prompt             ; the joins closed: the prompt's cells blanked
    move.l  GV_SCORE_ADD, d0        ; the replaced instruction
    rts
.join:
    tst.b   SHIM_COOP_2P
    bne.s   .in
    move.b  d0, -(sp)
    moveq   #1, d0
    bsr     Coop_Out                ; one player: P1 out
    move.b  (sp)+, d0
.in:
    bsr     Coop_JoinReq
    clr.w   GV_GAME_OVER
    moveq   #0, d6                  ; (the flag as $3A50 read it)
    addq.l  #4, sp
    jmp     (COOP_LOOP_STEP).l

; Coop_Tail_2P (the fire routine's tail, two players): P2's or P1's new shots marked (Coop_Own),
; P2's pass's sprites in its colours (Coop_Colour); the step's first pass leaves through the
; routine's epilogue (its tail not run: the bomb's run,
; the shots' move and the free list's rebuild are the last pass's); the last runs it, d5 the bomb
; timer and its CCR as the replaced move's. While the bomb runs its box goes on slot $1E at even
; timer values ($6A5A): slot $1E its owner's this step; while it is drawn at the ship (timer 1-$20,
; $6A16: the ship's x and y, $4CC9E) and the last pass is not its owner's, the owner's x and y are
; put in for it (Coop_BombShip; Coop_PassOne puts them back). d0-d2/a0 used (the tail sets each
; before it reads it).
Coop_Tail_2P:
    bsr     Coop_Own
    tst.b   SHIM_COOP_CTX
    beq.s   .p1
    bsr     Coop_Colour             ; P2's pass: its ship and muzzle flashes
.p1:
    btst    #COOP_TAIL_LAST, SHIM_COOP_TAIL
    beq.s   .skip
    move.w  GV_BOMB_TIMER, d5
    beq.s   .out
    btst    #0, d5
    bne.s   .ship
    move.b  SHIM_COOP_BOMB, SHIM_COOP_1E    ; the bomb's box this step
.ship:
    cmpi.w  #$20, d5
    bhi.s   .out
    move.b  SHIM_COOP_CTX, d0       ; this pass's player (0 P1's context, 1 P2's) + 1
    addq.b  #1, d0
    cmp.b   SHIM_COOP_BOMB, d0
    beq.s   .out
    bsr     Coop_BombShip           ; the bomb drawn on its owner's ship
    bset    #COOP_TAIL_SWAP, SHIM_COOP_TAIL
.out:
    tst.w   d5                      ; (the replaced move's CCR: bne.w $6A16)
    rts
.skip:
    addq.l  #4, sp                  ; (the hook's return)
    jmp     (COOP_TAIL_OUT).l

; Coop_Own (Coop_Tail_2P): the shots' owner. The fire routine pops the free list from its top
; ($6522, $6664, $6870: the count less one, then the entry at it), so the slots this pass took are
; the entries from GV_SHOTS_FREE up to SHIM_COOP_NFREE (the count as it began): each one's
; SHIM_COOP_OWN bit set in P2's pass, cleared in P1's. P2's new shots also get bit 13 of their
; attribute word (+6: the fire routine's $53A at $6572, or its table word ^ $23A / $423A at $663C /
; $66BC, or ^ $B3A at $684E / $68DE, just written, bit 13 never set) and their block through
; Coop_P2Map (the centre shot's 5 -> 6): Neo palette PAL_P2_BASE + that block from their first draw
; (the tail's, after this: its draw reads +6), kept while they fly (nothing writes the word again
; before the slot's next shot: $6710-$6D70's only writes of a +6 are the firing's own at $684E /
; $68DE, a new shot's). d0-d2/a0 used, d3/a1 kept.
Coop_Own:
    move.w  SHIM_COOP_NFREE, d1
    sub.w   GV_SHOTS_FREE, d1       ; the slots popped (the bomb pops none)
    ble.s   .owned                  ; (never fewer: a guard)
    movem.l d3/a1, -(sp)
    move.w  GV_SHOTS_FREE, d0
    add.w   d0, d0
    lea     GV_FREE_LIST, a0
    adda.w  d0, a0
    lea     GV_SHOTS+6, a1          ; (the shots' attribute words: slot x COOP_SHOT_SIZE on)
    move.l  SHIM_COOP_OWN, d0
    subq.w  #1, d1
.own:
    move.w  (a0)+, d2               ; a slot, 0-$1C
    bclr    d2, d0
    tst.b   SHIM_COOP_CTX
    beq.s   .p1
    bset    d2, d0                  ; P2's
    lsl.w   #COOP_SHOT_LOG2, d2
    moveq   #$0F, d3
    and.b   (a1,d2.w), d3           ; its block
    move.b  Coop_P2Map(pc,d3.w), d3 ; player 2's
    andi.b  #$F0, (a1,d2.w)
    or.b    d3, (a1,d2.w)
    bset    #13-8, (a1,d2.w)        ; its attribute word's bit 13: P2's palette
.p1:
    dbra    d1, .own
    move.l  d0, SHIM_COOP_OWN
    movem.l (sp)+, d3/a1
.owned:
    rts

; Coop_Colour (Coop_Tail_2P, P2's pass: its context in): every entry the open list got since P2's
; pass began (SHIM_COOP_SPR, Coop_PassOne) -- its ship ($5E50's xobj_set_st of $4CC9E at $6320: INFO
; $F3A, or its blinks' $E3A, $A3A, $83A / $D3A, and xobj_set's $A31 at $6314) and its muzzle flashes
; (the fire routine's xsp_set of $23A / $423A at $665A-$68EE) -- gets INFO bit 13: Neo palette
; PAL_P2_BASE + its block (sprites.asm ATTR), the block through Coop_P2Map. Its priority (INFO &
; $3F, the chains') unchanged; the
; tail's sprites come after this (the shots: Coop_Own; the bomb, the original's colours). Not when
; the list's lost count changed since (SHIM_COOP_SPRL): Spr_Full ran in the pass, and its MODE 2
; compaction moves entries down, so the range may no longer be P2's alone -- that step its ship and
; flashes keep player 1's colours rather than another sprite taking P2's. d0-d2/a0 used.
Coop_Colour:
    move.w  SHIM_SPR_WORK+2, d0
    cmp.w   SHIM_COOP_SPRL, d0
    bne.s   .out                    ; (a full list in the pass)
    movea.l SHIM_COOP_SPR, a0
    move.l  SHIM_SPR_PTR, d0
    bra.s   .test
.entry:
    move.b  6(a0), d1               ; INFO's high byte (an entry: x, y, pt, INFO, next: SPR_SIZE)
    moveq   #$0F, d2
    and.b   d1, d2                  ; its block
    andi.b  #$F0, d1
    or.b    Coop_P2Map(pc,d2.w), d1 ; player 2's
    ori.b   #$20, d1                ; bit 13
    move.b  d1, 6(a0)
    lea     SPR_SIZE(a0), a0
.test:
    cmpa.l  d0, a0
    blo.s   .entry
.out:
    rts

; Coop_P2Map: block -> player 2's block (gfx.inc P2_MAP_<n>: tools/mkgfx.py P2_REMAP; the blocks the
; game itself draws with INFO bit 13, P2_GAME_BLOCKS, to blocks player 2 never draws in)
Coop_P2Map:
    dc.b    P2_MAP_0, P2_MAP_1, P2_MAP_2, P2_MAP_3, P2_MAP_4, P2_MAP_5, P2_MAP_6, P2_MAP_7
    dc.b    P2_MAP_8, P2_MAP_9, P2_MAP_10, P2_MAP_11, P2_MAP_12, P2_MAP_13, P2_MAP_14, P2_MAP_15

Coop_Hit:                           ; cmp.w #$1D,d3 (the shots' test; bhi.b $6D72 follows)
    tst.b   SHIM_COOP_2P
    bne.s   Coop_Hit_2P
    cmp.w   #$1D, d3
    rts

; Coop_Hit_2P (the hit routine's $6D02: d3 the slot $6CF6(slot) was given, a6 its frame, the hook's
; return on the stack; the objects' pass calls it through hits_score / hits_noscore, P1's context
; in): each hit its player's (Coop_Credit), the damage the original's --
;   * a shot (slots 0-$1C; $1D while P2 is out): SHIM_COOP_OWN's player, its +$64 damage: back to
;     the original's code with the cmp's CCR (the spark, the shot's y cleared, d0 its damage);
;   * $1E: SHIM_COOP_1E's player (P1 when none), $40: back to the original's ($6D72's);
;   * $1F, P1's ship: the original's kill ($6C0E), d0 $400 ($20 while invulnerable after it), here;
;   * $1D while P2 is in, P2's ship: nothing for a ship-blind hit (Coop_Blind: d0 0); else the kill
;     with P2's context in (its invulnerability, MUTEKI, its shield, its death timer, the explosion
;     at P2's ship), d0 by P2's invulnerability after it, here.
; The ships' leave through the routine's epilogue (the hook's return dropped). A hit inside a handler
; run with a swap in (Coop_Objects: SHIM_COOP_SWAP) has it undone around it (P1's context and place
; in, as the hit's code assumes; COOP_SWAP_UNDONE set meanwhile). d0-d1/a0 used (the routine's
; callers keep nothing there: C's scratch).
Coop_Hit_2P:
    tst.b   SHIM_COOP_SWAP
    ble.s   .plain                  ; (no swap in)
    bsr     Coop_Swap               ; undone ...
    bset    #COOP_SWAP_UNDONE, SHIM_COOP_SWAP
    bsr.s   Coop_HitWho
    bclr    #COOP_SWAP_UNDONE, SHIM_COOP_SWAP
    bsr     Coop_Swap               ; ... and in again (d0, d1 kept)
    bra.s   .back
.plain:
    bsr.s   Coop_HitWho
.back:
    tst.b   d1
    beq.s   .leave
    cmp.w   #$1D, d3                ; back to the original's code: the shot's path (ls) or $6D72 (hi)
    rts
.leave:
    addq.l  #4, sp                  ; (the hook's return)
    jmp     (COOP_HIT_OUT).l

; Coop_HitWho (Coop_Hit_2P's body, P1's context in): d0 the damage; d1.b 1 back to the original's
; code (a shot, the bomb's box), 0 through the routine's epilogue (a ship). d0-d1/a0 used.
Coop_HitWho:
    cmpi.w  #COOP_BOMB_SLOT, d3
    beq.s   .bomb
    bhi.s   .p1ship                 ; ($1F)
    cmpi.w  #COOP_P2_SLOT, d3
    bne.s   .shot
    btst    #1, SHIM_COOP_IN
    bne.s   .p2ship
.shot:
    moveq   #1, d1
    move.l  SHIM_COOP_OWN, d0
    btst    d3, d0
    beq.s   .p1shot
    moveq   #2, d1
.p1shot:
    move.w  d3, d0
    lsl.w   #COOP_SHOT_LOG2, d0
    lea     GV_SHOTS, a0
    move.w  $64(a0,d0.w), d0        ; its damage ($6D64's)
    bsr.s   Coop_Credit
    moveq   #1, d1                  ; (ls: the shot's path)
    rts
.bomb:
    moveq   #$40, d0                ; ($6D92's)
    move.b  SHIM_COOP_1E, d1
    bne.s   .owned
    moveq   #1, d1
.owned:
    bsr.s   Coop_Credit
    moveq   #1, d1                  ; (hi: $6D72, d0 $40)
    rts
.p1ship:
    jsr     (COOP_KILL).l           ; ($6D7E's)
    moveq   #1, d1
    bra.s   .damage
.p2ship:
    bsr     Coop_Blind
    beq.s   .p2hit
    moveq   #0, d0                  ; a ship-blind hit: none (no damage, no credit)
    bra.s   .leave
.p2hit:
    bsr     Coop_Exchange           ; P2's ship hit: its kill, P2's context in
    jsr     (COOP_KILL).l
    bsr     Coop_Exchange
    moveq   #2, d1
.damage:
    move.w  #$400, d0               ; ($6D82-$6D8E: $20 while invulnerable)
    lea     GV_STOCK+8, a0          ; (the ship's invulnerability: P1's, or P2's in its context)
    cmpi.b  #2, d1
    bne.s   .inv
    lea     SHIM_COOP_P2+COOP_P2_STOCK+8, a0
.inv:
    tst.w   (a0)
    beq.s   .scored
    moveq   #$20, d0
.scored:
    bsr.s   Coop_Credit
.leave:
    moveq   #0, d1                  ; (through the epilogue, d0 out)
    rts

; Coop_Credit (Coop_Hit_2P: d1.b the hit's player, 1 | 2, d0.w its damage): SHIM_COOP_HITBY that
; player (the object's kill: Coop_Objects); a hit hits_score made (the routine's caller, 4(a6), one
; of its eight calls' returns, all in [COOP_HITS_LO, COOP_HITS_HI): it adds its sum to score_add at
; its end, $423E) -- P2's: its damage
; moved from score_add (P1's, in the globals) to P2's ahead of that add; P1's: added up in
; SHIM_COOP_P1DMG. Every register kept.
Coop_Credit:
    move.b  d1, SHIM_COOP_HITBY
    cmpi.l  #COOP_HITS_LO, 4(a6)
    blo.s   .out
    cmpi.l  #COOP_HITS_HI, 4(a6)
    bhs.s   .out                    ; (hits_noscore's: no score)
    move.l  d0, -(sp)
    ext.l   d0                      ; (as $423C's ext of the sum)
    cmpi.b  #2, d1
    beq.s   .p2
    add.l   d0, SHIM_COOP_P1DMG
    bra.s   .done
.p2:
    sub.l   d0, GV_SCORE_ADD
    add.l   d0, SHIM_COOP_P2+COOP_P2_SCORE_ADD
.done:
    move.l  (sp)+, d0
.out:
    rts

; Coop_Blind (Coop_Hit_2P, P2's ship hit): d0 1 (Z clear) when the hits call is one whose mask the
; object made blind to the ship (v110.COOP collision ship_blind: the eight objects whose +$E mask
; leaves bit 31 out, the three bclr #$1F sites; tests/tools/test_neo_coop.py TestCoopPassStatic):
; its handler's return from hits_score / hits_noscore ($2C(a6): above the hit's frame, the call's
; slot, hits_score's eight saved registers) in COOP_BLIND. $19E48 is shared by the $19DC8 object's
; states: blind in state 0 ($19FB2's path, its bclr at $19FE8) and in the step that leaves it
; ($1A000: state $10, its +$4C cleared) -- its object from the handler's frame (hits_score keeps a6:
; the hit's link saved it). Else d0 0 (Z set). d0-d1/a0 used.
Coop_Blind:
    move.l  $2C(a6), d0
    lea     COOP_BLIND(pc), a0
    moveq   #COOP_BLIND_N-1, d1
.find:
    cmp.l   (a0)+, d0
    dbeq    d1, .find
    bne.s   .no
    cmpi.l  #GAME_ROM+$19E48, d0
    bne.s   .yes
    movea.l (a6), a0                ; the handler's frame
    movea.l 8(a0), a0               ; its object
    tst.w   $7A(a0)
    beq.s   .yes
    cmpi.w  #$10, $7A(a0)
    bne.s   .no
    tst.w   $4C(a0)
    beq.s   .yes
.no:
    moveq   #0, d0
    rts
.yes:
    moveq   #1, d0
    rts
COOP_BLIND:
    dc.l    GAME_ROM+$13152         ; blind: $130D0's hits_score ($1314C; +$E $7FFFFFFF, $13026)
    dc.l    GAME_ROM+$1631A         ; blind: $1616A's ($16314; $160CE)
    dc.l    GAME_ROM+$165CE         ; blind: $16472's ($165C8; $163C8)
    dc.l    GAME_ROM+$169C4         ; blind: $167A8's ($169BE; $166FE)
    dc.l    GAME_ROM+$16E38         ; blind: $16BF0's ($16E32; $16B58)
    dc.l    GAME_ROM+$24746         ; blind: $24386's ($24740; $2421E)
    dc.l    GAME_ROM+$292A4         ; blind: $2862E's ($2929E; $2857A)
    dc.l    GAME_ROM+$2B15C         ; blind: $2AE1A's ($2B156; +$E $3FFFFFFF, $2ACEA)
    dc.l    GAME_ROM+$26FFA         ; blind: bclr at $26FD6, $26FF8's jsr (a0) (hits_score)
    dc.l    GAME_ROM+$2789A         ; blind: bclr at $26FD6, $27898's jsr (a0) (hits_score)
    dc.l    GAME_ROM+$28162         ; blind: bclr at $28144, $2815C's hits_score
    dc.l    GAME_ROM+$28262         ; blind: bclr at $28144, $2825C's hits_noscore
    dc.l    GAME_ROM+$19E48         ; blind: bclr at $19FE8, $19E42's hits_score (the state's)
COOP_BLIND_N    EQU (*-COOP_BLIND)/4

Coop_Item:                          ; move.w $4A0B2.l,d0 (the extends due; beq.b $170AA follows)
    tst.b   SHIM_COOP_2P
    bne.s   Coop_Item_2P
    move.w  GV_EXTENDS, d0
    rts
; Coop_Item_2P (the item spawner $17040, a3 the new item; ruling 3: the kind from a player in play):
; P1 in with an extend due, P1's extends and shield (the original's); P1 out, or P1 in with none due
; and P2 in (the user's ruling of 2026-12-17: P2's due extends paid while P1 is in), P2's -- one due
; and the shield on: one spent, a 1UP (kind 4 at $68(a3)), its cue ($17090-$170A8 for P2) -- then Z
; (the original's choice skipped: beq.b $170AA). Each player's extends are its own (P2's:
; SHIM_COOP_EXT2, Coop_Pass_2P); who takes the 1UP is the item's (its first pass's toucher:
; Coop_Reach). d0 used (and $34AE's d0-d1/a0-a1, as the original's call).
Coop_Item_2P:
    btst    #0, SHIM_COOP_IN
    beq.s   .p2
    move.w  GV_EXTENDS, d0
    bne.s   .p1                     ; P1's due: the original's (P1's shield)
    btst    #1, SHIM_COOP_IN
    beq.s   .p1                     ; (P2 not in: none due, Z)
.p2:
    tst.w   SHIM_COOP_EXT2+4
    beq.s   .none
    move.w  SHIM_COOP_P2+COOP_P2_SHIELD+4, d0
    tst.b   SHIM_COOP_CTX
    beq.s   .shield
    move.w  GV_SHIELD+4, d0         ; (P2's context in: a swapped handler's spawn)
.shield:
    tst.w   d0
    ble.s   .none
    subq.w  #1, SHIM_COOP_EXT2+4
    move.w  #4, $68(a3)
    pea     ($30).w
    jsr     (COOP_SE_QUEUE).l
    addq.l  #4, sp
.none:
    moveq   #0, d0
.p1:
    rts

; ------------------------------------------------------------------------------
; Coop_P2Enter (P2's entry, a join): collision slot $1D becomes P2's ship's. A shot live there is
; retired (its y, the shots' active word, cleared: the tail frees it), the slot taken off the free
; list if it is on it. Coop_Take1D: slot $1D off the free list. The tail rebuilds the list from slot
; $1D down ($6722 moveq #$1D,d4; $675A: each free one pushed), so a free $1D is its entry 0 (the
; bottom, popped last): the entries above it move down one. d0/a0 used.
; ------------------------------------------------------------------------------
    if GV_SHOT_1D!=GV_SHOTS+COOP_P2_SLOT*COOP_SHOT_SIZE
    fail "coop.asm: the shots' slot $1D (GV_SHOT_1D) not right after slots 0-$1C (Coop_Hit_2P's index)"
    endif
Coop_P2Enter:
    clr.w   GV_SHOT_1D+2
Coop_Take1D:
    move.w  GV_SHOTS_FREE, d0
    beq.s   .out
    cmpi.w  #COOP_P2_SLOT, GV_FREE_LIST
    bne.s   .out
    subq.w  #1, d0
    move.w  d0, GV_SHOTS_FREE
    lea     GV_FREE_LIST, a0
    bra.s   .next
.down:
    move.w  2(a0), (a0)+
.next:
    dbra    d0, .down
.out:
    rts

;------------------------------------------------------------------------------
; Coop_Join (d0.b the player, 1 | 2: a join or a buy-in -- the title's two-player start and the
; requests Coop_Start accepted, Coop_Starts and Coop_Over; the test build's, Coop_Test): the player
; in (nothing for one in already, alive or dying; Coop_JoinIn: its SHIM_COOP_IN bit set already, by
; Coop_Take's masked moment) with a new game's stock by the original's code with its context in --
; 2 spare ships first ($5E42's: the stock's HUD print shows them), then $5E0E (power 0 and its shot
; parameters, bombs 3, no shield, the chain, then the respawn $5DA8: x $2200, y $5400,
; invulnerability $100, the serial, the buttons; its HUD print, P2's to its own HUD: Coop_Text8,
; SHIM_COOP_2P set before it) -- the bomb timer kept ($5DA8 clears it: shared), score_add 0, score 0
; and a new game's extends (P1's as the play loop's entry sets them, $38B6-$38C2, its score shown;
; P2's SHIM_COOP_SCORE2, SHIM_COOP_EXT2), BIOS_PLAYER_MOD<n> PLAYING; P2: x 32 px right of P1's
; entry, slot $1D its ship's (Coop_P2Enter). The joiner's corner's prompt is blanked before its
; stock (P2's: Coop_Prompt, it is in, and its HUD's cells, Coop_Blank2, its score drawn after it,
; Coop_Score2; P1's: Coop_Blank1, the prompt's row holding its bombs' lower halves, which the stock
; prints).
; Its START held since the join is no pause (SHIM_COOP_P2KEY's COOP_KEY_HELD<n>: iocs.asm
; Iocs_BITSNS, the AES). The bomb going off with no owner yet (a one-player game's: SHIM_COOP_BOMB
; 0) is P1's from here (Coop_PassOne
; keeps an owner's bomb through the other's respawn). d0-d1/a0-a1 used.
;------------------------------------------------------------------------------
Coop_Join:
    andi.w  #3, d0
    btst    #0, SHIM_COOP_LIVE
    bne.s   .live
    bsr     Coop_Setup              ; (a request before the game's setup: P1 in)
.live:
    move.b  SHIM_COOP_IN, d1
    and.b   d0, d1
    bne     Coop_JoinOut            ; in already
    or.b    d0, SHIM_COOP_IN
Coop_JoinIn:
    or.b    d0, SHIM_COOP_P2KEY     ; COOP_KEY_HELD<n>: its START held (the player's bit)
    bsr     Coop_TallyJoin          ; (in a stage clear's tally: its stock counts 0 there)
    tst.w   GV_BOMB_TIMER
    beq.s   .bomb
    tst.b   SHIM_COOP_BOMB
    bne.s   .bomb
    move.b  #1, SHIM_COOP_BOMB      ; a one-player game's bomb going off: P1's
.bomb:
    move.b  #1, SHIM_COOP_2P        ; (before the stock's print: Shim_Text8's two-player path)
    move.w  d0, -(sp)               ; the player
    cmpi.b  #2, d0
    beq.s   .two
    bsr     Coop_Blank1             ; P1's corner: its prompt's cells blank before the stock's print
    bra.s   .stock                  ; (its bombs' lower halves among them: the final fix wave)
.two:
    bsr     Coop_Prompt             ; P2's corner: the prompt's cells blank (P2 in) and its HUD's
    bsr     Coop_Blank2             ; (row 1 x 16 on: a one-player game's 16th life and on)
    bsr     Coop_Exchange           ; P2's context in
.stock:
    move.w  #2, GV_STOCK+10         ; the spare ships (first, as $5E42: the stock's HUD print shows them)
    move.w  GV_BOMB_TIMER, -(sp)
    jsr     (COOP_NEW_STOCK).l
    move.w  (sp)+, GV_BOMB_TIMER
    clr.l   GV_SCORE_ADD
    move.w  (sp)+, d0
    lea     BIOS_PLAYER_MOD1-1, a0
    move.b  #PLAYER_MOD_PLAYING, (a0,d0.w)
    cmpi.b  #2, d0
    beq.s   .p2
    clr.l   GV_SCORE                ; P1's buy-in: score 0, a new game's extends, its score shown
    move.l  #COOP_EXTEND_STEP, GV_EXTEND
    clr.w   GV_EXTENDS
    jsr     (COOP_SCORE_SHOW).l
    bra.s   .in
.p2:
    addi.w  #COOP_P2_DX, GV_SHIP
    bsr     Coop_Exchange           ; and out again
    clr.l   SHIM_COOP_SCORE2
    move.l  #COOP_EXTEND_STEP, SHIM_COOP_EXT2
    clr.w   SHIM_COOP_EXT2+4
    bsr     Coop_P2Enter
    bsr     Coop_Score2             ; its HUD's score (its lives and bombs: the stock's print)
.in:
    bra     Coop_Prompt

; ------------------------------------------------------------------------------
; Coop_Exchange: SHIM_COOP_P2's COOP_P2_SIZE bytes <-> the game's runs (COOP_RUNS, in
; SHIM_COOP_P2's order: shim.inc COOP_P2_*), SHIM_COOP_CTX and SHIM_COOP_PAD's P2 bit toggled. Run
; twice it is the identity. Every register and the CCR kept.
; ------------------------------------------------------------------------------
Coop_Exchange:
    move.w  sr, -(sp)
    movem.l d0-d2/a0-a2, -(sp)
    lea     SHIM_COOP_P2, a0
    lea     COOP_RUNS(pc), a2
    moveq   #COOP_RUN_N-1, d1
.run:
    movea.l (a2)+, a1
    move.w  (a2)+, d0
.word:
    move.w  (a0), d2
    move.w  (a1), (a0)+
    move.w  d2, (a1)+
    dbra    d0, .word
    dbra    d1, .run
    eori.b  #1, SHIM_COOP_CTX
    eori.b  #COOP_PAD_P2, SHIM_COOP_PAD
    movem.l (sp)+, d0-d2/a0-a2
    move.w  (sp)+, ccr
    rts
COOP_RUNS:                          ; (the run's game address, its words - 1)
    dc.l    GV_SHIP
    dc.w    (COOP_P2_POWER-COOP_P2_SHIP)/2-1
    dc.l    GV_POWER
    dc.w    (COOP_P2_STATE-COOP_P2_POWER)/2-1
    dc.l    GV_SHIP_STATE
    dc.w    (COOP_P2_CHAIN-COOP_P2_STATE)/2-1
    dc.l    GV_CHAIN
    dc.w    (COOP_P2_SERIAL-COOP_P2_CHAIN)/2-1
    dc.l    GV_SERIAL
    dc.w    (COOP_P2_SHIELD-COOP_P2_SERIAL)/2-1
    dc.l    GV_SHIELD
    dc.w    (COOP_P2_STOCK-COOP_P2_SHIELD)/2-1
    dc.l    GV_STOCK
    dc.w    (COOP_P2_SCORE_ADD-COOP_P2_STOCK)/2-1
    dc.l    GV_SCORE_ADD
    dc.w    (COOP_P2_SIZE-COOP_P2_SCORE_ADD)/2-1
COOP_RUN_N      EQU (*-COOP_RUNS)/6
    if (COOP_P2_POWER-COOP_P2_SHIP!=8)|(COOP_P2_STATE-COOP_P2_POWER!=14)|(COOP_P2_CHAIN-COOP_P2_STATE!=18)
    fail "coop.asm COOP_RUNS: the runs' sizes are v110.COOP context's (8, 14, 18, ...)"
    endif
    if (COOP_P2_SERIAL-COOP_P2_CHAIN!=2)|(COOP_P2_SHIELD-COOP_P2_SERIAL!=2)|(COOP_P2_STOCK-COOP_P2_SHIELD!=6)
    fail "coop.asm COOP_RUNS: the runs' sizes are v110.COOP context's (... 2, 2, 6, ...)"
    endif
    if (COOP_P2_SCORE_ADD-COOP_P2_STOCK!=12)|(COOP_RUN_N!=8)
    fail "coop.asm COOP_RUNS: the runs' sizes are v110.COOP context's (... 12, 4): eight runs"
    endif

; ------------------------------------------------------------------------------
; The other files' calls (group coop): bios.asm's VBlank and PLAYER_START, sprites.asm's last
; ship's death, text.asm's character, view.asm's two-player view.
; ------------------------------------------------------------------------------

;------------------------------------------------------------------------------
; Coop_Start (bios.asm PLAYER_START, in the VBlank inside SYSTEM_IO: a START anywhere but the demo
; and the waiting title): a join or a buy-in, through the BIOS's start handshake (v0.10's). Accepted,
; its bit is left in BIOS_START_FLAG (the BIOS takes one of P1's credits for it, MVS without Free
; Play: PLAYER_START's header) and it is a request: its SHIM_COOP_REQ bit, and SHIM_COOP_NEW's
; request bit, which Coop_Pass's one test sees in a one-player game. The next Coop_Pass serves it
; (Coop_Starts), or the game over's last look (Coop_Over), which closes the joins: so a credit taken
; always brings its ship in. Joins are open in the title mode's game once it is set up and until
; its last look (SHIM_BIOS_MODE the title's, SHIM_COOP_LIVE exactly 1: not in the loader, CONFIG,
; KAKUSI, the title's passes, the game over after its look, the ending once its start closed them
; (Coop_Final), nor a resume's settle frames), not while the AES's pause runs (Coop_Paused: the START
; only ends it, iocs.asm) and not in the ending (Coop_Ending: a guard). Then:
;   * P2's START (bit 1): P2 not in and not asked for already: P2 joins a one-player game, or buys
;     back in;
;   * P1's START (bit 0): a two-player game (SHIM_COOP_2P) with P1 out and not asked for already:
;     P1 buys back in;
;   * where credits are counted, as many as there are credits for, P2's first (with no credit in,
;     the BIOS calls for neither START).
; Anything else is refused (its bit cleared: no credit taken). Every register kept.
;------------------------------------------------------------------------------
Coop_Start:
    movem.l d0-d2, -(sp)
    moveq   #0, d1                  ; the starts accepted
    cmpi.w  #USER_REQ_TITLE, SHIM_BIOS_MODE
    bne.s   .take
    cmpi.b  #1, SHIM_COOP_LIVE
    bne.s   .take                   ; joins not open
    bsr     Coop_Paused
    beq.s   .take                   ; the AES's pause: its START ends it, joins no one
    bsr     Coop_Ending
    beq.s   .take                   ; the ending
    jsr     Bios_Credits
    move.w  d0, d2                  ; the credits (BCD: compared as a binary count up to 2), -1 none
    move.b  SHIM_COOP_IN, d0        ; counted
    or.b    SHIM_COOP_REQ, d0       ; in, or asked for (a request's bit goes into SHIM_COOP_IN
    tst.b   SHIM_COOP_START2        ; under Coop_Take's mask), or joining from the title's
    beq.s   .asked                  ; two-player start (SHIM_COOP_START2 set until that join is
    bset    #1, d0                  ; done: Coop_Starts)
.asked:
    btst    #1, BIOS_START_FLAG
    beq.s   .p1
    btst    #1, d0
    bne.s   .p1
    tst.w   d2
    beq.s   .p1                     ; no credit (counted)
    bmi.s   .p2
    subq.w  #1, d2
.p2:
    bset    #1, d1
.p1:
    btst    #0, BIOS_START_FLAG
    beq.s   .take
    tst.b   SHIM_COOP_2P
    beq.s   .take
    btst    #0, d0
    bne.s   .take
    tst.w   d2
    beq.s   .take
    bset    #0, d1
.take:
    move.b  d1, BIOS_START_FLAG     ; the accepted (0: refused)
    beq.s   .out
    or.b    d1, SHIM_COOP_REQ
    ori.b   #(1<<COOP_NEW_REQ)|(1<<COOP_NEW_WORK), SHIM_COOP_NEW
.out:
    movem.l (sp)+, d0-d2
    rts

; Coop_Ending: Z in the ending -- loop 2's stage 7 (the stage word's low five bits $17) from its
; phase $300 on (the ending's scroll, v110.AUTOPLAY ending_phase: $DE28; stages 4 and $14 reach a
; phase $300 too, loop 1's stage 7 none). d0 used.
COOP_END_PHASE  EQU $300
COOP_END_STAGE  EQU $17
Coop_Ending:
    cmpi.w  #COOP_END_PHASE, GV_PHASE
    blo.s   .no
    moveq   #$1F, d0
    and.w   GV_PLAY_STAGE, d0
    cmpi.w  #COOP_END_STAGE, d0
    rts
.no:
    moveq   #1, d0                  ; (not Z)
    rts

; Coop_Paused (Coop_Start): Z while the AES's pause runs -- the game's own "pause" (its string,
; GV_PAUSE_STR, which the pause loop pushes at $3B98 and draws once it waited its first frame, then
; wipes as it ends) in the text model's cells (13, 16) on (tests/neo/bios.lua's P.SPR_X, _Y). Read
; here, so the pause's reads write nothing (iocs.asm Iocs_BITSNS: their cycles as without the
; group, Task 7 fix round 1). The pause's first frame, before the string is drawn, is not seen (a
; START then is a join), nor is its last, after the release read and before the wipe (a START then
; is refused). Every register kept but the condition codes.
COOP_PAUSE_LEN  EQU 5               ; (link.py SHIM_VARS PAUSE_STR's size)
COOP_PAUSE_CELL EQU SHIM_TEXT+13*TEXT_ROWS+16
Coop_Paused:
    movem.l d0/a0-a1, -(sp)
    lea     GV_PAUSE_STR, a0
    lea     COOP_PAUSE_CELL, a1
    moveq   #COOP_PAUSE_LEN-1, d0
.cell:
    cmpm.b  (a0)+, (a1)+
    bne.s   .out                    ; (not Z)
    lea     TEXT_ROWS-1(a1), a1     ; the next column's cell
    dbra    d0, .cell
    cmp.b   d0, d0                  ; Z: the string's every cell
.out:
    movem.l (sp)+, d0/a0-a1         ; (the condition codes kept)
    rts

; Coop_Final (bra.w $CCBC at $DE30, v110.COOP sites' ending: loop 2's stage 7 has just written its
; phase $300, `move.w #$300, $59328.l` at $DE28, the ending's start; reached from there alone): the
; joins closed (SHIM_COOP_LIVE's bit 1, as the game over's last look closes them) and the slow path
; asked for, whose Coop_Prompt blanks the prompt's cells (the next step: none drawn in the ending);
; then the branch's target. Once a game, in the ending only, so no one-player step pays for it (it
; was Coop_Blink's per frame test before fix round 1). Every register kept (the condition codes:
; clr.w at $CCBC sets them).
COOP_END_NEXT   EQU GAME_ROM+$CCBC
Coop_Final:
    move.l  d0, -(sp)
    bsr     Coop_Ending
    bne.s   .go                     ; (a guard: $DE28 is loop 2's stage 7's alone)
    cmpi.b  #1, SHIM_COOP_LIVE
    bne.s   .go
    bset    #1, SHIM_COOP_LIVE      ; the ending: the joins closed
    bset    #COOP_NEW_PROMPT, SHIM_COOP_NEW
.go:
    move.l  (sp)+, d0
    addq.l  #4, sp                  ; (the hook's return)
    jmp     COOP_END_NEXT

; Coop_Work (Coop_Pass's slow path, COOP_NEW_WORK set: the title's pass for a game's first step, or
; a request, Coop_Start and Coop_P2Key setting it with COOP_NEW_REQ): the bit cleared, the block set
; up on a game's first step (COOP_NEW_SETUP: Coop_Setup), then the starts (Coop_Starts; a request
; Coop_Start accepts meanwhile sets the bit again: the next step finds nothing more). d0-d1/a0-a1
; used.
Coop_Work:
    bclr    #COOP_NEW_WORK, SHIM_COOP_NEW
    btst    #COOP_NEW_SETUP, SHIM_COOP_NEW
    beq.s   Coop_Starts
    bsr     Coop_Setup
; ------------------------------------------------------------------------------
; Coop_Starts (Coop_Pass's slow path, at a step's start, after the setup): a two-player start
; chosen at the title (SHIM_COOP_START2: the game's first step; P1 is in from Coop_Setup) joins P2;
; then the requests Coop_Start accepted (their credits taken), each player's join. d0-d1/a0-a1 used.
; Coop_JoinReq: d0.b's players (bit 0 P1, bit 1 P2; their SHIM_COOP_IN bits set: Coop_Take) join
; (Coop_JoinIn). d0-d1/a0-a1 used.
; ------------------------------------------------------------------------------
Coop_Starts:
    tst.b   SHIM_COOP_START2
    beq.s   .req
    moveq   #2, d0
    bsr     Coop_Join
    clr.b   SHIM_COOP_START2        ; (after the join: P2 asked for or in throughout, Coop_Start)
.req:
    tst.b   SHIM_COOP_REQ
    bne.s   .take
    tst.b   SHIM_COOP_P2KEY         ; (bit 7, COOP_KEY_SEEN: a P2 START the BIOS dropped)
    bpl.s   Coop_JoinOut
.take:
    bsr.s   Coop_Req
    beq.s   Coop_JoinOut
Coop_JoinReq:
    move.b  d0, -(sp)
    btst    #0, d0
    beq.s   .two
    moveq   #1, d0
    bsr     Coop_JoinIn             ; P1 buys in
.two:
    btst    #1, (sp)+
    beq.s   Coop_JoinOut
    moveq   #2, d0
    bra     Coop_JoinIn             ; P2 joins
Coop_JoinOut:
    rts

; Coop_Req / Coop_Last: the requests of players out taken, d0.b (Z: none), SHIM_COOP_REQ and
; SHIM_COOP_NEW's request bit cleared, interrupts masked around it (Coop_Start sets them from the
; VBlank). A P2 START the BIOS dropped (COOP_KEY_SEEN, Coop_P2Key: the US BIOS) is taken there too,
; its credit spent then (Coop_Spend). The players taken are in SHIM_COOP_IN from that same masked
; moment (a START between it and the join's end finds them in, so no second credit is taken for a
; request this look would drop); the caller joins them at once (Coop_JoinReq). Coop_Last (the game
; over's last look): with none, SHIM_COOP_LIVE's closed bit set in that same masked moment, so
; Coop_Start accepts nothing after it. d0-d1 used.
Coop_Req:
    moveq   #0, d1
    bra.s   Coop_Take
Coop_Last:
    moveq   #2, d1                  ; (SHIM_COOP_LIVE's bit 1)
Coop_Take:
    move.w  sr, -(sp)
    move.w  #$2700, sr
    move.b  SHIM_COOP_IN, d0
    not.b   d0
    and.b   SHIM_COOP_REQ, d0
    andi.b  #3, d0
    bclr    #COOP_KEY_SEEN, SHIM_COOP_P2KEY
    beq.s   .bios
    bsr.s   Coop_Spend              ; P2's START the BIOS dropped: its credit here
.bios:
    or.b    d0, SHIM_COOP_IN
    clr.b   SHIM_COOP_REQ
    bclr    #COOP_NEW_REQ, SHIM_COOP_NEW
    tst.b   d0
    bne.s   .req
    or.b    d1, SHIM_COOP_LIVE
.req:
    move.w  (sp)+, sr
    tst.b   d0
    rts

; Coop_Spend (Coop_Take, masked: SYSTEM_IO's coin count does not run in between): the US BIOS
; fallback's join. P2 not in, not asked for through the BIOS (d0's bit 1), the joins open: one of
; P1's credits taken (title.asm Title_Spend: CREDIT_CHECK, then CREDIT_DOWN), and then d0's bit 1
; set, so the join follows in this same step (none in: nothing). d0's bit 1 set when taken; every
; other register kept.
Coop_Spend:
    btst    #1, d0
    bne.s   .out                    ; (the BIOS's request too: that credit is the one)
    btst    #1, SHIM_COOP_IN
    bne.s   .out
    cmpi.b  #1, SHIM_COOP_LIVE
    bne.s   .out
    tst.b   BIOS_CREDITS
    beq.s   .out                    ; (none in: no BIOS call)
    jsr     Title_Spend             ; (Z: taken)
    bne.s   .out
    bset    #1, d0
.out:
    rts

Coop_NoneLeft:                      ; (sprites.asm: P1's last ship's death, or P1 out) Z: no
    tst.b   SHIM_COOP_2P            ; player left -- one player: Z; two: P2 out, or on its last
    beq.s   .out                    ; ship and dying (v0.10's)
    btst    #1, SHIM_COOP_IN
    beq.s   .out                    ; (P2 out: Z)
    tst.w   SHIM_COOP_P2+COOP_P2_STOCK+10
    bne.s   .out                    ; (a spare ship: NZ)
    tst.w   SHIM_COOP_P2+COOP_P2_STOCK+6
    eori.b  #4, ccr                 ; (dying: Z; alive: NZ)
.out:
    rts

; ------------------------------------------------------------------------------
; Player 2's HUD (Task 8; v0.10's Coop_Text8 / Coop_Score2 at v1.10's places: shim.inc
; COOP_HUD_EDGE, COOP_LIVES_MAX, COOP_SCORE_X / _Y; text.asm TP_OF fixes them on the screen). It
; mirrors player 1's at the right, in player 2's font (a model byte | $80: the font's copy at
; P2_FONT_BASE, its colours palette PAL_TEXT's entries P2_FONT_MAP gives): its lives on row 1 from
; x 31 leftwards (life i at x 32 - i, COOP_LIVES_MAX at most: x 17-31), its bombs on rows 2-3 from
; x 31 (x 27-31), its score on row 3 -- "SC" at x 15-16, x 17 blank, 8 digits at x 18-25. While
; player 2 is in player 1's lives are drawn COOP_LIVES_MAX at most too (x 1-15); x 16 is left blank
; (player 2 out: player 1's whole row, the original's x 1-31, reprinted at its out: Coop_Out). Player
; 2's corner is the join prompt's while it is out (Coop_Prompt) and its HUD's while it is in: the
; join blanks the prompt's cells, then draws the HUD (Coop_JoinIn); its out blanks the HUD's cells
; at once (Coop_Out), the prompt's text comes at the next step.
; Coop_Text8 (text.asm Shim_Text8, a two-player game: SHIM_COOP_2P set): d0.w x, d1.w y, d2.b the
; character; 8(sp) the return into the caller of $2F06A. In player 2's context (SHIM_COOP_CTX: its
; passes, its join's stock) the HUD's cells $5D36 prints are moved to player 2's places in its font
; (row 1 x 1-COOP_LIVES_MAX, rows 2-3 x 1-5; row 1's others dropped); in player 1's context
; $5D36's lives past x COOP_LIVES_MAX are dropped while P2 is in (SHIM_COOP_IN bit 1; its return
; COOP_LIVES_RET: nothing else -- the name entry, the tally's text, Coop_Objects' P2-alone tally --
; is clipped; P2 out, the original's whole row: Coop_Out reprints it); every other cell as Text_Put
; writes it. d0-d2 used (Shim_Text8 loads them again).
; ------------------------------------------------------------------------------
Coop_Text8:
    tst.b   SHIM_COOP_CTX
    bne.s   .p2
    cmpi.w  #1, d1
    bne.s   .put                    ; (not the lives' row)
    cmpi.w  #COOP_LIVES_MAX, d0
    bls.s   .put
    cmpi.l  #COOP_LIVES_RET, 8(sp)
    bne.s   .put
    btst    #1, SHIM_COOP_IN
    bne.s   .drop                   ; player 1's lives past COOP_LIVES_MAX, P2 in: P2's side of the row
.put:
    jmp     Text_Put                ; (its rts: Shim_Text8's)
.p2:
    cmpi.w  #1, d1
    bne.s   .bombs
    cmpi.w  #COOP_LIVES_MAX, d0
    bhi.s   .drop                   ; (its lives past COOP_LIVES_MAX: not drawn)
.mirror:
    neg.w   d0
    addi.w  #COOP_HUD_EDGE, d0      ; x -> COOP_HUD_EDGE - x
    tst.b   d2
    beq.s   .put                    ; (a blank: 0, either font)
    ori.b   #$80, d2                ; player 2's font
    bra.s   .put
.bombs:
    cmpi.w  #2, d1
    blo.s   .put
    cmpi.w  #3, d1
    bhi.s   .put                    ; (rows 2-3 only)
    tst.w   d0
    beq.s   .put
    cmpi.w  #5, d0
    bls.s   .mirror                 ; its bombs, x 1-5
    bra.s   .put
.drop:
    rts

; Coop_Score2 (P2's join; Coop_Pass_2P's flush while P2 is in): player 2's score
; (SHIM_COOP_SCORE2, its last 8 digits, leading zeros as $2336 prints player 1's) at its HUD's
; place: "SC" at COOP_SCORE_X, a blank, the digits; through Text_Put (an unchanged cell left
; alone). Every register kept.
Coop_Score2:
    movem.l d0-d3, -(sp)
    move.l  SHIM_COOP_SCORE2, d3
    moveq   #COOP_SCORE_X+10, d0    ; the last digit's x
    moveq   #COOP_SCORE_Y, d1
.digit:
    moveq   #0, d2                  ; d3 / 10 in two divu (d3 = H:L): H / 10, then (rH:L) / 10
    swap    d3
    move.w  d3, d2
    divu    #10, d2                 ; d2 = rH:qH
    move.w  d2, d3
    swap    d3                      ; d3 = qH:L
    move.w  d3, d2                  ; d2 = rH:L
    divu    #10, d2                 ; d2 = r:qL
    move.w  d2, d3                  ; d3 = the quotient
    swap    d2
    addi.b  #$80+'0', d2            ; the digit, player 2's font
    jsr     Text_Put
    subq.w  #1, d0
    cmpi.w  #COOP_SCORE_X+2, d0
    bgt.s   .digit
    moveq   #0, d2                  ; x 17: a blank
    jsr     Text_Put
    subq.w  #1, d0
    move.b  #$80+'C', d2
    jsr     Text_Put
    subq.w  #1, d0
    move.b  #$80+'S', d2
    jsr     Text_Put
    movem.l (sp)+, d0-d3
    rts

; Coop_Blank2 (P2's join, before its HUD's print; its out): player 2's HUD's cells blank -- row 1 x
; COOP_LIVES_MAX + 1 to 31, rows 2-3 x 27-31, row 3 x COOP_SCORE_X to COOP_SCORE_X + 10 -- through
; Text_Put. Every register kept.
Coop_Blank2:
    movem.l d0-d3, -(sp)
    moveq   #0, d2
    moveq   #1, d1
    moveq   #COOP_LIVES_MAX+1, d0
    moveq   #31, d3
    bsr.s   Coop_Cells
    moveq   #2, d1
    moveq   #COOP_HUD_EDGE-5, d0
    bsr.s   Coop_Cells
    moveq   #3, d1
    moveq   #COOP_HUD_EDGE-5, d0
    bsr.s   Coop_Cells
    moveq   #COOP_SCORE_X, d0
    moveq   #COOP_SCORE_X+10, d3
    bsr.s   Coop_Cells
    movem.l (sp)+, d0-d3
    rts
Coop_Cells:                         ; cells d0-d3 of row d1 (Coop_Blank1 too)
    jsr     Text_Put
    addq.w  #1, d0
    cmp.w   d3, d0
    bls.s   Coop_Cells
    rts

; Coop_Blank1 (the co-op plan's final fix wave: P1's out with P2 in play; P1's buy-in, before its
; stock's print): player 1's corner blank -- row 2 x 1-5, its bombs' upper halves, and its prompt's
; row, row 3 x COOP_PROMPT1_X to COOP_PROMPT1_X + COOP_PROMPT_LEN - 1, the bombs' lower halves
; among them (v0.10's: the out corner's HUD blank while the prompt shows) -- through Text_Put; the
; buy-in's stock prints the bombs again ($5E0E's $5D36: Coop_JoinIn). Every register kept.
    if COOP_PROMPT1_X!=1
    fail "coop.asm Coop_Blank1: player 1's corner's prompt from column 1, over its bombs' x 1-5"
    endif
Coop_Blank1:
    movem.l d0-d3, -(sp)
    moveq   #0, d2
    moveq   #5, d3
    moveq   #2, d1
    moveq   #1, d0
    bsr.s   Coop_Cells
    moveq   #COOP_PROMPT1_X+COOP_PROMPT_LEN-1, d3
    moveq   #COOP_PROMPT_Y, d1
    moveq   #COOP_PROMPT1_X, d0
    bsr.s   Coop_Cells
    movem.l (sp)+, d0-d3
    rts

; ------------------------------------------------------------------------------
; Coop_View (view.asm View_Build, a two-player game's play list: the game's time, after the step's
; passes and its objects, P1's context in the globals): the view's bounds and target from both
; ships (the spec's "The view", v0.10's rule -- its Coop_View, `git show 1ed8957:src/shim/coop.asm`
; -- at v1.10's places, with v1.10's field text snap). A ship counts while it is in play
; (SHIM_COOP_IN) with its death timer 0: an out player (not in SHIM_COOP_IN: Coop_Out) and one
; exploding or waiting for its respawn (the timer from the hit to the respawn at $50) do not; a new
; ship rising in from below (invulnerability above $80, the timer 0) counts, as one player's view
; follows it. Each counted ship gives view.asm's one-ship range -- its least view and its most (its
; lines on the field whole; none while it is below the field, rising in) and its target (its bottom
; VIEW_MARGIN lines above the screen's last line, 0..VIEW_MAX):
;   * d4, the most: the least of the mosts (the higher ship's: its top on the screen);
;   * d3, the least: the most of the leasts (the lower ship's), but at most d4: the higher ship
;     whole first, the lower too whenever both fit (the lower's least at most the higher's most:
;     its bottom at most 223 lines below the higher's top, the ships some 190 lines apart);
;   * d2, the target: the most of the targets (the lower's), at most d4 -- inside [d3, d4], as
;     each target lies at or above its ship's least;
;   * under field text (view.asm's snap: SHIM_TEXT_FIELDN, or SHIM_TEXT_FIXON past a game's first
;     play list) the target is the multiple of VIEW_ALIGN nearest the view inside [d3, d4]; with
;     none inside (the ships' lines 217-223 apart, refs 186-192: both whole at 1-7 views, maybe
;     no multiple among them) the one below d4, d3 lowered to it: the higher whole first, the
;     lower's bottom off the screen by less than 8 lines, so the field text lines up (text.asm
;     draws a field glyph only at a view on a multiple of 8).
; Apart, d3 = d4 = the higher's most: its top on the screen's first line, the lower's bottom off
; the screen. One ship counted: its own range and target (and snap), view.asm's one-player rule
; exactly (P2 alone is followed as P1 is in a one-player game). View_Build then smooths
; (VIEW_STEP) and clamps to [d3, d4] as for one ship: the clamp keeps the higher ship whole even
; where that moves the view more than VIEW_STEP (the higher rising while the lower holds the view
; at the higher's most).
; No ship counted: Z set, View_Build's dying hold in d3 / d4. One ship in play (the other out, or
; never in): its bounds, as one player's hold (none in play: [0, VIEW_MAX]). Both in play, both
; dying: the bounds of the explosions the view shows whole now, the higher first, the lower too
; while a multiple of VIEW_ALIGN stays inside (.hold); they always hold the view and a multiple of
; 8, so the hold moves a line a list to one and settles there (no snap to an explosion the view had
; left; a game over freezes 8-aligned). Reads GV_PLAYER_Y, GV_DEATH_TIMER, SHIM_COOP_IN, P2's y and
; death timer in SHIM_COOP_P2, the field text's words and SHIM_VIEW_PLAY; writes nothing. Out: d0
; SHIM_VIEW_LAST, d2-d4; Z set: no ship counted. Uses d0-d4 (2 bytes of stack and a return address
; in the hold). About 350 cycles a list.
; ------------------------------------------------------------------------------
COOP_P2_Y       EQU COOP_P2_SHIP+2  ; P2's y in its context (the ship's x, y: $4CC9E, $4CCA0)
COOP_P2_DEATH   EQU COOP_P2_STOCK+6 ; P2's death timer in its context (the stock's +6: $59398)
    if (GV_PLAYER_Y-GV_SHIP!=COOP_P2_Y-COOP_P2_SHIP)|(GV_DEATH_TIMER-GV_STOCK!=COOP_P2_DEATH-COOP_P2_STOCK)
    fail "coop.asm Coop_View: P2's y and death timer at the globals' places in its context"
    endif
Coop_View:
    moveq   #-1, d2                 ; the target (-1: no ship counted)
    moveq   #0, d3
    moveq   #VIEW_MAX, d4
    btst    #0, SHIM_COOP_IN
    beq.s   .p2
    tst.w   GV_DEATH_TIMER
    bne.s   .p2
    move.w  GV_PLAYER_Y, d1
    bsr.s   .ship
.p2:
    btst    #1, SHIM_COOP_IN
    beq.s   .counted
    tst.w   SHIM_COOP_P2+COOP_P2_DEATH
    bne.s   .counted
    move.w  SHIM_COOP_P2+COOP_P2_Y, d1
    bsr.s   .ship
.counted:
    move.w  SHIM_VIEW_LAST, d0
    tst.w   d2
    bmi.w   .none
    cmp.w   d4, d2                  ; the target at most the most
    ble.s   .tmost
    move.w  d4, d2
.tmost:
    cmp.w   d4, d3                  ; the least at most the most: the higher ship whole first
    ble.s   .field
    move.w  d4, d3
.field:
    tst.w   SHIM_TEXT_FIELDN        ; field text (view.asm's snap, its tests)
    bne.s   .snap
    tst.w   SHIM_TEXT_FIXON
    beq.s   .live
    tst.w   SHIM_VIEW_PLAY
    beq.s   .live
.snap:
    move.w  d0, d2                  ; the multiple of VIEW_ALIGN nearest the view ...
    addq.w  #VIEW_ALIGN/2, d2
    andi.w  #-VIEW_ALIGN, d2
    cmp.w   d3, d2
    bge.s   .slo
    move.w  d3, d2                  ; ... below the least: the multiple above it ...
    addq.w  #VIEW_ALIGN-1, d2
    andi.w  #-VIEW_ALIGN, d2
.slo:
    cmp.w   d4, d2
    ble.s   .live
    move.w  d4, d2                  ; ... above the most: the multiple below it
    andi.w  #-VIEW_ALIGN, d2
    cmp.w   d3, d2
    bge.s   .live
    move.w  d2, d3                  ; none inside: the higher whole, the lower's bottom off by < 8
.live:
    moveq   #1, d1                  ; (NZ: a ship counted)
    rts
; one ship (d1 its y): its target into d2 (the most of them), its least view into d3 (the most of
; them), its most into d4 (the least of them) -- view.asm's one-ship rule. Uses d0-d1.
.ship:
    asr.w   #6, d1
    subi.w  #16, d1                 ; ref: the ship's line on the field
    move.w  d1, d0                  ; its target: its bottom VIEW_MARGIN lines above the screen's
    addi.w  #VIEW_SHIP_DOWN+VIEW_MARGIN-223, d0     ; last line, 0..VIEW_MAX
    bpl.s   .tmax
    moveq   #0, d0
.tmax:
    cmpi.w  #VIEW_MAX, d0
    ble.s   .tgt
    moveq   #VIEW_MAX, d0
.tgt:
    cmp.w   d2, d0
    ble.s   .bounds
    move.w  d0, d2
.bounds:
    move.w  d1, d0
    subi.w  #VIEW_SHIP_UP, d0       ; its top line
    cmpi.w  #255, d0
    bgt.s   .done                   ; below the field (rising in): no bound
    tst.w   d0                      ; its most: max(top, 0)
    bpl.s   .most
    moveq   #0, d0
.most:
    cmp.w   d4, d0
    bge.s   .lst
    move.w  d0, d4
.lst:
    move.w  d1, d0                  ; its least: min(bottom, 255) - 223 (at most VIEW_MAX)
    addi.w  #VIEW_SHIP_DOWN-223, d0
    cmpi.w  #VIEW_MAX, d0
    ble.s   .lmax
    moveq   #VIEW_MAX, d0
.lmax:
    cmp.w   d3, d0
    ble.s   .done
    move.w  d0, d3
.done:
    rts
.none:
    ; no ship counted: the hold's bounds from the ships in play, the higher first (one not in play:
    ; y $7FFF, below the field: no bound)
    move.w  #$7FFF, d1
    move.w  d1, d2
    btst    #0, SHIM_COOP_IN
    beq.s   .n2
    move.w  GV_PLAYER_Y, d1
.n2:
    btst    #1, SHIM_COOP_IN
    beq.s   .n3
    move.w  SHIM_COOP_P2+COOP_P2_Y, d2
.n3:
    cmp.w   d1, d2
    bge.s   .n4
    exg     d1, d2                  ; d1 the higher (a tie: P1)
.n4:
    cmpi.w  #$7FFF, d2
    beq.s   .lone
    move.w  d2, -(sp)               ; both in play, both dying
    bsr.s   .hold
    move.w  (sp)+, d1
    bsr.s   .hold
    bra.s   .held
.lone:
    bsr.w   .ship                   ; one ship in play: its bounds, one player's hold (none: no bound)
.held:
    move.w  SHIM_VIEW_LAST, d0
    moveq   #0, d1                  ; (Z: no ship counted)
    rts
; one dying ship in the hold (d1 its y): its bounds narrow d3 / d4 only if the view (the list
; before's) shows it whole now -- an explosion the view has left stays off (no snap back to it) --
; and a multiple of VIEW_ALIGN is left inside them (else it is left out: the higher, taken first,
; whole). So the hold's bounds always hold the view, and a multiple of VIEW_ALIGN (one ship's
; bounds always do: [0, x] or [y, VIEW_MAX]): View_Build's hold settles on one a line a list, and
; never moves the view by its clamp. Uses d0-d2; d3 / d4 (the bounds so far) narrowed.
.hold:
    asr.w   #6, d1
    subi.w  #16+VIEW_SHIP_UP, d1    ; its top line
    cmpi.w  #255, d1
    bgt.s   .hdone                  ; below the field: no bound
    move.w  d1, d0                  ; its most: its top, 0..VIEW_MAX
    bpl.s   .hm0
    moveq   #0, d0
.hm0:
    cmpi.w  #VIEW_MAX, d0
    ble.s   .hm1
    moveq   #VIEW_MAX, d0
.hm1:
    addi.w  #VIEW_SHIP_UP+VIEW_SHIP_DOWN-223, d1    ; its least: its bottom - 223, 0..VIEW_MAX
    bpl.s   .hl0
    moveq   #0, d1
.hl0:
    cmpi.w  #VIEW_MAX, d1
    ble.s   .hl1
    moveq   #VIEW_MAX, d1
.hl1:
    cmp.w   SHIM_VIEW_LAST, d1      ; whole at the view now?
    bgt.s   .hdone
    cmp.w   SHIM_VIEW_LAST, d0
    blt.s   .hdone
    cmp.w   d3, d1                  ; with the bounds so far
    bge.s   .hl2
    move.w  d3, d1
.hl2:
    cmp.w   d4, d0
    ble.s   .hm2
    move.w  d4, d0
.hm2:
    move.w  d1, d2                  ; a multiple of VIEW_ALIGN left inside?
    addq.w  #VIEW_ALIGN-1, d2
    andi.w  #-VIEW_ALIGN, d2
    cmp.w   d0, d2
    bgt.s   .hdone
    move.w  d1, d3
    move.w  d0, d4
.hdone:
    rts

; ------------------------------------------------------------------------------
; Coop_Setup (Coop_Pass's slow path: a game's first step): the block cleared from SHIM_COOP_CLR
; (SHIM_COOP_PAD and SHIM_COOP_START2 kept; SHIM_COOP_PROMPT among it: the title's text clear left
; no prompt cell), SHIM_COOP_2P cleared and SHIM_COOP_NEW but its COOP_NEW_PROMPT (the title's pass
; set it: this step draws the prompt; the demo's title clears it), SHIM_COOP_P2KEY's held bits and a
; P2 START a last game's play left (COOP_KEY_SEEN) cleared, P1 in play and the block set up for this
; game. Every register kept.
; ------------------------------------------------------------------------------
Coop_Setup:
    movem.l d0/a0, -(sp)
    clr.b   SHIM_COOP_2P
    andi.b  #1<<COOP_NEW_PROMPT, SHIM_COOP_NEW
    lea     SHIM_COOP_CLR, a0
    move.w  #(SHIM_COOP_END-SHIM_COOP_CLR)/2-1, d0
.clr:
    clr.w   (a0)+
    dbra    d0, .clr
    andi.b  #$FF&~((1<<COOP_KEY_SEEN)|(1<<COOP_KEY_HELD1)|(1<<COOP_KEY_HELD2)), SHIM_COOP_P2KEY
    clr.b   SHIM_COOP_TALLY         ; (no tally known)
    move.b  #1, SHIM_COOP_IN
    move.b  #1, SHIM_COOP_LIVE
    movem.l (sp)+, d0/a0
    rts

; ------------------------------------------------------------------------------
; The join prompt (Task 3; v0.10's Coop_Prompt, Coop_Blink at v1.10's places). Coop_Prompt
; (Coop_Pass's slow path when COOP_NEW_PROMPT is set; Coop_Over at the game over): what is due
; (Coop_PromptWant) against what the cells hold (SHIM_COOP_PROMPT: one compare); when they differ
; the corner's COOP_PROMPT_LEN cells are made the text, or blanks (the blink's off half, or no
; prompt any more: the game over), by Coop_Row, which writes only the cells that change (a blink:
; 10, the text's gap a 0 both ways). It clears COOP_NEW_PROMPT first and sets it again when a
; prompt is due and the next step changes the blink's half (so that step's Coop_Pass takes the slow
; path whenever the VBlank falls: Coop_Blink). Player 2's corner alone (SHIM_COOP_PROMPT is its);
; player 1's, out of a two-player game while P2 plays, is Coop_Prompt1's (the co-op plan's final
; fix wave: two-player code alone, so a one-player game runs these routines' instructions as before
; it). Every register kept.
; ------------------------------------------------------------------------------
Coop_Prompt:
    movem.l d0-d2/a0-a2, -(sp)
    bclr    #COOP_NEW_PROMPT, SHIM_COOP_NEW
    bsr.s   Coop_PromptWant
    tst.b   d0
    beq.s   .due
    move.w  GV_FRAME, d1            ; a prompt, and the next step changes the blink's half: that
    move.w  d1, d2                  ; step's slow path asked for now (Coop_Blink's VBlank may have
    addq.w  #1, d2                  ; fallen before this step's Coop_Pass, and none falls between
    eor.w   d2, d1                  ; it and the next's when this step runs long)
    btst    #COOP_PR_OFF, d1
    beq.s   .due
    bset    #COOP_NEW_PROMPT, SHIM_COOP_NEW
.due:
    cmp.b   SHIM_COOP_PROMPT, d0
    beq.s   .out                    ; what the cells hold: nothing written
    move.b  d0, SHIM_COOP_PROMPT
    lea     COOP_STR_BLANK, a0      ; no prompt, or the off half: blanks
    tst.b   d0
    beq.s   .row
    btst    #COOP_PR_OFF, d0
    bne.s   .row
    lea     COOP_STR_START, a0
    btst    #COOP_PR_COIN, d0
    beq.s   .row
    lea     COOP_STR_COIN, a0
.row:
    bsr.s   Coop_Row
.out:
    movem.l (sp)+, d0-d2/a0-a2
    rts

; Coop_PromptWant: d0.b = the cells due, SHIM_COOP_PROMPT's form (0: no prompt cell): a title-mode
; game (not the demo) with its block set up and the joins open (SHIM_COOP_LIVE 1: 0 from a title
; pass to the game's first step, 3 from the game over on), player 2 not in: COOP_PR_P2, with
; COOP_PR_COIN where credits are counted and none is in (Bios_Credits 0: the MVS without Free Play),
; and COOP_PR_OFF while GV_FRAME's blink bit is set -- P2 out of a two-player game too (its out:
; Coop_Out). (Player 1's corner, P1 out with P2 playing: Coop_Want1.) Uses d0-d1.
Coop_PromptWant:
    moveq   #0, d0
    cmpi.w  #USER_REQ_TITLE, SHIM_BIOS_MODE
    bne.s   .out                    ; (the demo)
    cmpi.b  #1, SHIM_COOP_LIVE
    bne.s   .out                    ; not set up, or the joins closed
    btst    #1, SHIM_COOP_IN
    bne.s   .out                    ; player 2 in: its corner its HUD's (Coop_Text8)
    tst.b   BIOS_MVS_FLAG
    beq.s   .cr                     ; (the AES: no credits byte, $D00034 not backup RAM)
    move.b  BIOS_CREDITS, SHIM_COOP_CREDITS ; (the byte this text is decided on: Coop_Blink)
.cr:
    jsr     Bios_Credits            ; d0: -1 none counted, else the credits
    moveq   #1<<COOP_PR_P2, d1
    tst.w   d0
    bne.s   .start                  ; credits in, or none counted: PRESS START
    bset    #COOP_PR_COIN, d1
.start:
    move.w  GV_FRAME, d0
    andi.w  #1<<COOP_PR_OFF, d0
    or.b    d1, d0
.out:
    rts

; Coop_Row: the corner's COOP_PROMPT_LEN cells from the characters at a0, written as Text_Put writes
; a cell (the model's byte, its used bit, then its dirty bit; an unchanged cell left alone) but
; straight, the row's addresses stepped (v0.10's: about a third of Text_Put's cost a cell); then the
; corner's columns named in SHIM_TEXT_COLS (after the bits) and SHIM_TEXT_HUDANY set. The cells are
; fixed places (text.asm TP_OF): not the field's, so SHIM_TEXT_FIELDN and SHIM_TEXT_WIPED are not
; theirs to touch. Row COOP_PROMPT_Y is bit COOP_PROMPT_Y of each column's longs' last byte (rows
; 0-7). Uses d0/a0-a2.
    if (COOP_PROMPT_Y>=8)|(COOP_PROMPT_Y>=TEXT_HUD_ROWS)|(COOP_PROMPT_X+COOP_PROMPT_LEN>TEXT_COLS)
    fail "coop.asm Coop_Row: the prompt's cells on a HUD row of the last byte, inside the field"
    endif
Coop_Row:
    lea     SHIM_TEXT+COOP_PROMPT_X*TEXT_ROWS+COOP_PROMPT_Y, a1
    lea     SHIM_TEXT_USED+4*COOP_PROMPT_X+3, a2
    moveq   #COOP_PROMPT_LEN-1, d1
.cell:
    move.b  (a0)+, d0
    cmp.b   (a1), d0
    beq.s   .same
    move.b  d0, (a1)
    beq.s   .unused
    bset    #COOP_PROMPT_Y, (a2)
    bra.s   .dirty
.unused:
    bclr    #COOP_PROMPT_Y, (a2)
.dirty:
    bset    #COOP_PROMPT_Y, SHIM_TEXT_DIRTY-SHIM_TEXT_USED(a2)
.same:
    lea     TEXT_ROWS(a1), a1
    addq.l  #4, a2
    dbra    d1, .cell
    or.l    #((1<<COOP_PROMPT_LEN)-1)<<COOP_PROMPT_X, SHIM_TEXT_COLS
    st      SHIM_TEXT_HUDANY        ; (a HUD row's cells: Text_Flush's HUD walk)
    rts

; ------------------------------------------------------------------------------
; Coop_Prompt1 (the co-op plan's final fix wave, the user's ruling of 2026-12-17; v0.10's per-corner
; prompt, its spec's lines 87-88): player 1's corner -- text row COOP_PROMPT_Y from column
; COOP_PROMPT1_X, under P1's score: fix row 5, columns 5-15 (text.asm TP_OF) -- in a two-player
; game while P1 is out. Coop_End (the two-player step's end) calls it in every step P1 is out: the
; cells due (Coop_Want1: PRESS START / INSERT COIN by P2's corner's rule while P2 plays and the
; joins are open, else blanks -- the game over, the ending) written by Coop_Row1, which changes only
; the cells that differ. Its rows 2-3 x 1-5, P1's bombs' cells, are blank from P1's out (Coop_Out,
; Coop_Blank1) until its buy-in's stock prints them again (Coop_JoinIn); P1 in, nothing here
; touches the corner. Nothing is stored: the cells are the state. P1's buy-in asked for
; (SHIM_COOP_REQ bit 0: a START accepted after this step's Coop_Pass, its credit spent) leaves the
; cells as they are -- no INSERT COIN for the step before the next step's Coop_Starts takes it in,
; as P2's corner, whose Coop_Starts runs before its Coop_Prompt. Every register kept.
; ------------------------------------------------------------------------------
Coop_Prompt1:
    btst    #0, SHIM_COOP_REQ
    bne.s   .keep                   ; (P1's buy-in asked for: the cells kept)
    movem.l d0-d3/a0-a2, -(sp)
    bsr.s   Coop_Want1
    lea     COOP_STR_BLANK, a0      ; no prompt, or the off half: blanks
    tst.b   d0
    beq.s   .row
    btst    #COOP_PR_OFF, d0
    bne.s   .row
    lea     COOP_STR_START, a0
    btst    #COOP_PR_COIN, d0
    beq.s   .row
    lea     COOP_STR_COIN, a0
.row:
    bsr.s   Coop_Row1
    movem.l (sp)+, d0-d3/a0-a2
.keep:
    rts

; Coop_Want1: d0.b = player 1's corner's cells due (0: blanks): a title-mode game with the joins
; open (SHIM_COOP_LIVE 1), P1 out and P2 in play (SHIM_COOP_IN 2): COOP_PR_P1, with COOP_PR_COIN
; where credits are counted and none is in (a START there buys P1 in where one is: Coop_Start), and
; COOP_PR_OFF while GV_FRAME's blink bit is set: Coop_PromptWant's rule. Uses d0-d1.
Coop_Want1:
    moveq   #0, d0
    cmpi.w  #USER_REQ_TITLE, SHIM_BIOS_MODE
    bne.s   .out
    cmpi.b  #1, SHIM_COOP_LIVE
    bne.s   .out                    ; the joins closed: the game over, the ending
    cmpi.b  #2, SHIM_COOP_IN
    bne.s   .out                    ; (P1 out, P2 in: else none)
    jsr     Bios_Credits            ; d0: -1 none counted, else the credits
    moveq   #1<<COOP_PR_P1, d1
    tst.w   d0
    bne.s   .start                  ; credits in, or none counted: PRESS START
    bset    #COOP_PR_COIN, d1
.start:
    move.w  GV_FRAME, d0
    andi.w  #1<<COOP_PR_OFF, d0
    or.b    d1, d0
.out:
    rts

; Coop_Row1: player 1's corner's COOP_PROMPT_LEN cells from the characters at a0, each written as
; Coop_Row writes one (an unchanged cell left alone); the corner's columns named in SHIM_TEXT_COLS
; and SHIM_TEXT_HUDANY set only when a cell changed. Uses d0-d3/a0-a2.
    if (COOP_PROMPT1_X<1)|(COOP_PROMPT1_X+COOP_PROMPT_LEN>COOP_PROMPT_X)
    fail "coop.asm Coop_Row1: player 1's corner from column 1, left of player 2's"
    endif
Coop_Row1:
    lea     SHIM_TEXT+COOP_PROMPT1_X*TEXT_ROWS+COOP_PROMPT_Y, a1
    lea     SHIM_TEXT_USED+4*COOP_PROMPT1_X+3, a2
    moveq   #COOP_PROMPT_LEN-1, d1
    moveq   #0, d3                  ; (a cell changed)
.cell:
    move.b  (a0)+, d0
    cmp.b   (a1), d0
    beq.s   .same
    moveq   #1, d3
    move.b  d0, (a1)
    beq.s   .unused
    bset    #COOP_PROMPT_Y, (a2)
    bra.s   .dirty
.unused:
    bclr    #COOP_PROMPT_Y, (a2)
.dirty:
    bset    #COOP_PROMPT_Y, SHIM_TEXT_DIRTY-SHIM_TEXT_USED(a2)
.same:
    lea     TEXT_ROWS(a1), a1
    addq.l  #4, a2
    dbra    d1, .cell
    tst.b   d3
    beq.s   .out
    or.l    #((1<<COOP_PROMPT_LEN)-1)<<COOP_PROMPT1_X, SHIM_TEXT_COLS
    st      SHIM_TEXT_HUDANY        ; (a HUD row's cells: Text_Flush's HUD walk)
.out:
    rts

; ------------------------------------------------------------------------------
; Coop_Blink (the VBlank: bios.asm Bios_Frame's last, after SYSTEM_IO; never in the demo's, whose
; frames' cost is unchanged): the join prompt possibly due to change -- the blink's half changing
; at this step or the next (GV_FRAME & 31 is 31 or 0), or the MVS's credits byte not the one
; Coop_PromptWant last read (SHIM_COOP_CREDITS: a coin, a start; the AES and Free Play never change
; what is due) -- in a game with the joins open (SHIM_COOP_LIVE 1: 0 in the settle frames, the
; title, CONFIGURE, kakushi; 3 from the game over or the ending's start, Coop_Final) and P2 not in:
; Coop_Pass's one test asked for its slow path (SHIM_COOP_NEW's COOP_NEW_PROMPT), where Coop_Prompt
; writes the cells if they changed (the main code's: no VRAM here). Each step waits for a VBlank
; before its Coop_Pass ($3D0A, the list's wait), so one falls between two steps' waits at least --
; in the step before (GV_FRAME one less) or in the step itself, before its Coop_Pass -- and the step
; whose GV_FRAME changes the half finds the request at its Coop_Pass either way (a step before it
; that was asked takes a slow path that changes nothing but asks for the next: Coop_Prompt): the
; cells change in that very step. A coin's text is served by the next step. With P2 out of a
; two-player game (SHIM_COOP_2P set), its corner's prompt the same way (player 1's corner, P1 out:
; Coop_Prompt1 at every step's end, nothing asked here). The MVS's path (no blink due) reads P2's
; START for the US BIOS fallback in play first (Coop_P2Key). On the AES and in a one-player game
; every path is the instructions it was before Task 7 (fix round 1: make cabinet's one-player
; cycle); most frames of a one-player game: the tests above .near, about 120 cycles. Uses d0 (the
; VBlank's).
; ------------------------------------------------------------------------------
Coop_Blink:
    move.w  GV_FRAME, d0
    addq.w  #1, d0
    andi.w  #$1E, d0                ; GV_FRAME & 31: 31 or 0 (the blink's bit COOP_PR_OFF, 5)
    beq.s   .near
    tst.b   BIOS_MVS_FLAG
    beq.s   .out                    ; (the AES: no credits byte, no P2 START to read)
    bsr     Coop_P2Key
    move.b  BIOS_CREDITS, d0
    cmp.b   SHIM_COOP_CREDITS, d0
    bne.s   .near
.out:
    rts
.near:
    cmpi.b  #1, SHIM_COOP_LIVE
    bne.s   .out
    tst.b   SHIM_COOP_2P
    bne.s   .two
.ask:
    bset    #COOP_NEW_PROMPT, SHIM_COOP_NEW
    rts
.two:
    btst    #1, SHIM_COOP_IN
    beq.s   .ask                    ; P2 out: its corner's prompt again (P2 in: its corner its
    rts                             ; HUD's; P1's prompt, P1 out: Coop_Prompt1)

; Coop_Names (jsr $132C.l at the game over's $3B16 and the ending's $3E3A: the name entry, BEST
; FIGHTERS; 4(sp) the score, 8(sp) the stage, the caller's to pop). One player (SHIM_COOP_2P 0): the
; routine itself, its stack the original's (its rts returns to the site's next instruction). Two
; players: player 2's final score -- SHIM_COOP_SCORE2 with its score_add not yet added (the
; ending's: player 2 still in; at a game over its out has flushed it, Coop_Out) -- then player 1's
; entry when its score ranks (Coop_Ranks: the original's own test), player 2's when its score ranks
; against the table as player 1's entry left it, each with the stage the call has; neither ranked:
; player 1's call, the table alone, the original's. Player 2's entry reads player 2's pad
; (SHIM_COOP_PAD's P2 bit: _JOYGET's port 0 is REG_P2CNT, iocs.asm) with player 1's context in
; the globals (SHIM_COOP_CTX 0: Coop_Text8's player 2 paths, the mirror of rows 1-3, never run); its
; cursor ship is the one the routine draws for player 1's. Each ends as the original's: the END,
; its last letter, or by itself (v110.COOP name_entry: its closing state, about 94 s; the user's
; ruling of 2026-12-16: no timeout added). Task 12: the HUD's HI raised past player 2's final score
; before the entries (Coop_Hi2). d0-d2/a0-a2 used (the routine uses them itself).
Coop_Names:
    tst.b   SHIM_COOP_2P
    bne.s   .two
    jmp     (COOP_NAME_ENTRY).l     ; one player: the routine (its rts to the site's caller)
.two:
    move.l  SHIM_COOP_P2+COOP_P2_SCORE_ADD, d0
    add.l   d0, SHIM_COOP_SCORE2    ; player 2's final score
    clr.l   SHIM_COOP_P2+COOP_P2_SCORE_ADD
    bsr     Coop_Hi2                ; the HI past it (Task 12: at least rank 1 after the entries)
    move.l  4(sp), d0
    bsr.s   Coop_Ranks
    bne.s   .p1                     ; player 1 ranks: its entry first
    move.l  SHIM_COOP_SCORE2, d0
    bsr.s   Coop_Ranks
    bne.s   .p2                     ; player 2 alone ranks: its entry alone
.p1:
    move.l  8(sp), -(sp)            ; the stage (read before the push: 8(sp) as the call left it)
    move.l  8(sp), -(sp)            ; player 1's score
    jsr     (COOP_NAME_ENTRY).l     ; (neither ranked: the table alone, the original's)
    addq.l  #8, sp
    move.l  SHIM_COOP_SCORE2, d0
    bsr.s   Coop_Ranks              ; player 2's against the table player 1's entry left
    beq.s   .done
.p2:
    bset    #COOP_PAD_P2_BIT, SHIM_COOP_PAD ; player 2's pad, its context not in
    move.l  8(sp), -(sp)            ; the stage
    move.l  SHIM_COOP_SCORE2, -(sp)
    jsr     (COOP_NAME_ENTRY).l
    addq.l  #8, sp
    bclr    #COOP_PAD_P2_BIT, SHIM_COOP_PAD
.done:
    rts

; Coop_Hi2 (Task 12; the plan's Task 11 review M2, the controller's ruling): the HUD's HI (GV_SCORE_HI)
; raised past player 2's score by player 1's rule -- $2336's tail (COOP_HI_RAISE): signed, above the HI
; only, then printed at its place -- wherever player 2's score_add is flushed (Coop_Pass_2P, Coop_Out,
; Coop_Names), so the HI is never below either score and, the entries made, at least rank 1's (the
; original's: rank 1 into the HI at start-up, $11A4, raised in play). Two players only. The tail is
; entered with its frame as $2336 makes it (a4 and a3 pushed, a3 the number print) and returns here.
; d0-d2/a0-a2 used ($2336's).
Coop_Hi2:
    move.l  a4, -(sp)
    move.l  a3, -(sp)
    lea     (COOP_PRINT_NUM).l, a3
    move.l  SHIM_COOP_SCORE2, d0
    jmp     (COOP_HI_RAISE).l       ; its rts: to Coop_Hi2's caller

; Coop_Ranks: d0.l a score; Z clear when it ranks in the table (above an entry's score, signed: the
; name entry's own test, `cmp.l (a0),d3; ble`), Z set when not. d1/a0 used.
Coop_Ranks:
    lea     GV_SCORE_TABLE, a0
    moveq   #COOP_RANKS-1, d1
.rank:
    cmp.l   (a0), d0
    bgt.s   .yes
    lea     COOP_RANK_SIZE(a0), a0
    dbra    d1, .rank
    moveq   #0, d1                  ; Z: no rank
    rts
.yes:
    moveq   #1, d1                  ; not Z: a rank
    rts

; Names_Grid (the user, 2026-12-29; jsr for the name entry's `lea $30F8.l,a3` at $157A, one player or
; two): the routine's opening has the letter grid's first string, y and x pushed. A rank: the lea,
; the opening as it is. No rank (-$A8(a6) -1: the table alone, no letter taken): the original drew
; the letters and a cursor that never moves, which read as a name entry that does not answer the
; stick; they are not drawn, the opening going on at $15C6 with the stack (the six longs its
; `lea $18(a7),a7` at $1614 drops) and a3 as the drawing leaves them. Its passes with no rank never
; draw them again ($1684).
NAMES_PRINT     EQU GAME_ROM+$30F8  ; the string print
NAMES_CHAR      EQU GAME_ROM+$2F06A ; one character (a3 from $159E)
NAMES_DRAWN     EQU GAME_ROM+$15C6  ; past the grid, its ED and its cursor
Names_Grid:
    lea     (NAMES_PRINT).l, a3
    cmpi.w  #-1, -$A8(a6)
    beq.s   .none
    rts
.none:
    lea     (NAMES_CHAR).l, a3
    lea     4+12-24(sp), sp         ; the return address dropped, three longs pushed: 24 bytes
    jmp     (NAMES_DRAWN).l

; Coop_P2Key (Coop_Blink's MVS path, every frame no blink is due -- in play GV_FRAME moves each step,
; so a press is read within two steps; at the title, where it may stand on a due frame, title.asm
; Title_UsP2 reads it): P2's START read (REG_STATUS_B bit 2), its press an edge (COOP_KEY_UP, the
; last read's: 0 after a resume, a START held then is no press). The US BIOS fallback in play (v0.10's,
; ruling R19): an SNK BIOS with its "game start compulsion" off (BIOS_COMPULSION_OFF: the US BIOS's
; default) never passes P2's START to PLAYER_START while P2's own credits ($D00035) are 0, so it could
; not spend P1's: there (credits counted, that BIOS setting, P2's byte 0) and where PLAYER_START
; would have served it -- the joins open (SHIM_COOP_LIVE 1: Coop_Take at the next step's start, or
; the last look, one credit, SHIM_COOP_NEW's request bit for Coop_Pass's one test) -- the press is
; kept (COOP_KEY_SEEN), and the game spends the credit itself, under the mask, in the moment its
; ship's join is decided (CREDIT_CHECK / CREDIT_DOWN, as CONTINUE: title.asm Title_Spend): no credit
; without its ship. Where the BIOS passes the START (compulsion on: the euro and Universe BIOSes; or a
; P2 credit in, which the BIOS then takes), nothing. Uses d0.
Coop_P2Key:
    btst    #2, REG_STATUS_B        ; P2's START (active low)
    bne.s   .up
    bclr    #COOP_KEY_UP, SHIM_COOP_P2KEY
    beq.s   .out                    ; (held: no press)
    btst    #DIP_FREE_PLAY, REG_DIPSW
    beq.s   .out                    ; (Free Play: active low)
    tst.b   BIOS_COMPULSION_OFF
    beq.s   .out                    ; the BIOS passes it
    tst.b   BIOS_CREDITS+1
    bne.s   .out                    ; P2's own credit: the BIOS passes it (and takes that one)
    tst.b   BIOS_CREDITS
    beq.s   .out                    ; no credit: no press kept (a coin landing before its take would
                                    ; be spent on it), as the BIOS calls for no START with none in
    cmpi.w  #USER_REQ_TITLE, SHIM_BIOS_MODE
    bne.s   .out
    cmpi.b  #1, SHIM_COOP_LIVE
    bne.s   .out                    ; joins not open (the title's: Title_UsP2)
    move.b  SHIM_COOP_IN, d0        ; P2 in, or asked for (through the BIOS, or the title's
    or.b    SHIM_COOP_REQ, d0       ; start: as Coop_Start counts them)
    or.b    SHIM_COOP_START2, d0
    btst    #1, d0
    bne.s   .out
    ori.b   #(1<<COOP_NEW_REQ)|(1<<COOP_NEW_WORK), SHIM_COOP_NEW
    bset    #COOP_KEY_SEEN, SHIM_COOP_P2KEY
.out:
    rts
.up:
    bset    #COOP_KEY_UP, SHIM_COOP_P2KEY
    rts

COOP_STR_START:
    dc.b    "PRESS", 0, "START"     ; (the gap a 0 both ways: one cell less to write a blink)
COOP_STR_COIN:
    dc.b    "INSERT", 0, "COIN"
COOP_STR_BLANK:
    dcb.b   COOP_PROMPT_LEN, 0
    even
    if (COOP_STR_COIN-COOP_STR_START!=COOP_PROMPT_LEN)|(COOP_STR_BLANK-COOP_STR_COIN!=COOP_PROMPT_LEN)
    fail "coop.asm: the join prompt's strings are COOP_PROMPT_LEN characters"
    endif

    ifd     SHIM_TEST_COOP
; ------------------------------------------------------------------------------
; Coop_Test (make cart SHIM_TEST_COOP=1; Coop_Pass at a step's start): SHIM_TEST_CO's request,
; cleared once seen (a test reads the join's state at that write, before the step's passes). 1 P1,
; 2 P2: that player joins or buys in (Coop_Join); 4 left for the game over's last look
; (Coop_TestLate); others: cleared, nothing done. d0-d1/a0-a1 used.
; ------------------------------------------------------------------------------
Coop_Test:
    move.b  SHIM_TEST_CO, d0
    beq.s   .out
    cmpi.b  #4, d0
    beq.s   .out
    cmpi.b  #2, d0
    bhi.s   .done
    bsr     Coop_Join
.done:
    clr.b   SHIM_TEST_CO
.out:
    rts

; Coop_TestLate (the test build: Coop_Over's last look, first): SHIM_TEST_CO's high byte 4 (a test
; sets it in the step a last ship ends) cleared, then a VBlank waited for, so that a START the test
; pressed in that step reaches PLAYER_START between the passes and the last look (as when the step
; runs long). d0 used.
Coop_TestLate:
    cmpi.b  #4, SHIM_TEST_CO
    bne.s   .out
    clr.b   SHIM_TEST_CO
    move.l  SHIM_HEARTBEAT, d0
.wait:
    cmp.l   SHIM_HEARTBEAT, d0
    beq.s   .wait
.out:
    rts
    endif

COOP_IMAGE_END:
    if COOP_IMAGE_END>$100000
    fail "the co-op's code does not fit in the 1 MB P-ROM"
    endif
    if (GHOOK_JT!=$7F00)|(PCREL_STUBS+PCREL_STUBS_SIZE!=GHOOK_JT)
    fail "coop.asm: the game hooks' table is GHOOK_JT $7F00, after the PC-relative stubs"
    endif
    endm
