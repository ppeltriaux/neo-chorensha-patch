; ==============================================================================
; THE TITLE AS A CABINET'S (v0.10 Plan 5 Task 3; v1.10 Plan 5 Task 2: docs/notes/v110-cabinet.md,
; the spec docs/superpowers/specs/2026-12-02-v110-plan5-cabinet-design.md). v1.10's title menu
; ($2DAC-$30AA) runs as it is; link.py's TITLE_CODE has its cursor wrap over four items (START,
; CONTINUE, CONFIGURE, CREDITS: exit, item 4, is never chosen), and TITLE_HOOKS calls Title_Hook
; from four sites, told apart by the return address:
;   * the loop's pass (from $2E22), after its blank wait and its four reads, at `or.w d0,d4; addq.l
;     #8,a7` (START's answer or'ed into the triggers, two arguments popped: the hook does both),
;     before the loop acts on them. The hook may change the loop's registers: d5 the cursor (0-3),
;     d3 / a6 the stick's new and last values (a stick edge: a6 0, d3 not), d4 / d6 the triggers'
;     new and last values (the loop chooses item d5 on a press edge: d6 0, d4 bit 0 set), d7 the
;     idle count (past CABINET idle_limit, $180, with no input, the game's ranking, then its demo:
;     the title mode goes back to the BIOS there instead, the demo mode lets it run);
;   * the redraw (each time the loop comes back, d7 0): the menu's print (`pea $D.w`: the hook
;     prints the game's own string line by line on rows 20-26 -- never its line 4, exit, on row 28
;     -- and gives the printer an empty string) and the cursor's character (`pea $5.w`), and the
;     moved cursor's character ($2F10).
; Credits are counted on the MVS without Free Play (bios.asm Bios_Credits); there:
;   * no credit: no menu at all. INSERT COIN blinks at field (13, 22); no line of the menu is
;     printed and the cursor is drawn as a blank cell (the redraw's sites, Title_Draw), and the loop
;     sees no stick edge and no trigger edge (a6 = d6 = 1 every pass: Title_NoCoin): A, B and the
;     stick choose nothing, move nothing (no CONFIGURE, no kakushi, no toggle);
;   * credits: five lines, from one row higher than the game's four (TITLE_COUNT_Y, rows 18-26): START,
;     CONTINUE and CREDITS from the game's string and, between them, AUTO FIRE OFF / ON and FULL VIEW
;     OFF / ON (ours: the preserved block's KEEP_AUTOFIRE, KEEP_FULLVIEW; FULL VIEW by the user's word
;     of 2026-12-27), the cursor to START when the first credit comes. The game's loop knows four items
;     on rows 20-26, so the cursor is the hook's here (Title_Move: d5 0-4, the game's sound; the loop
;     sees no stick edge, and its own cursor prints are blank cells), and CREDITS is given to it as its
;     item 3. A trigger press edge on a setting's line toggles it
;     (the block's byte, sealed again: resume.asm Keep_Seal) and redraws it, and chooses nothing (d6
;     = 1: the loop sees no edge; d4 kept, so a trigger held on is no edge in the next pass either:
;     one toggle a press); CONFIGURE and kakushi are not reached there (on the coin-op MVS the other
;     settings keep their defaults). CREDITS opens its page (the game's $294A) with the title still
;     waiting (SHIM_TITLE_STATE TITLE_PAGE: SHIM_TITLE_ON and USER_MODE 1 kept, so the countdown runs
;     and PLAYER_START accepts there); the page's own press leaves it and spends nothing; a start
;     PLAYER_START accepted while it shows is given to the page's trigger read as one press edge
;     (iocs.asm Iocs_JOYGET: no hook in $294A), and the title's next pass chooses START. The BIOS's
;     countdown (BIOS_COMPULSION_TIMER, TIME nn at (25, 18)) runs: USER_MODE 1 while the loop waits
;     (a toggle's pass too), so the BIOS counts it and, at 0, starts a game through PLAYER_START
;     (its forced start). It is reloaded as the title opens with credits in and as its first credit
;     comes (Title_Reload: BIOS_COMPULSION_RELOAD, as the BIOS does after a game; TITLE_COUNTDOWN
;     where that word reads 0). With credits in the loop's idle
;     count is held (d7 = 1 each pass): no ranking, no demo while the countdown runs. In play
;     USER_MODE is 2: no countdown, no forced start. Where the SNK BIOS's "game start compulsion" is
;     off (BIOS_COMPULSION_OFF: the US BIOS's default) it never counts: no TIME is shown, and the
;     title waits for START;
;   * CREDIT nn at (23, 26), at 0 too;
;   * A on START or CONTINUE takes a credit (CREDIT_CHECK, then CREDIT_DOWN; none: no choice);
;   * the menus' SELECT and START reads answer 0 (iocs.asm: the pad's Up+Down and Left+Right read
;     as nothing while the title waits): SELECT moves nothing, a pad's START chooses nothing.
; Everywhere (the AES, the MVS on Free Play too): START (PLAYER_START accepted it while the loop
; waited: SHIM_START_REQ) starts a new game whatever the cursor is on: the loop chooses START (item
; 0, $3008). The BIOS took its credit. SHIM_TITLE_ON (PLAYER_START accepts while it is set) holds
; from the end of a pass that chose nothing to the next pass, on every machine; USER_MODE 1 with it
; while credits are in (the pre-flight's F16, as v0.10's code: elsewhere the BIOS would end the
; title for a coin as it ends a demo). A pass that chooses clears both (USER_MODE first: never 1
; with the title not waiting, or the BIOS's forced start would be refused and the BIOS would end
; the game: DEMO_END, SYSTEM_RETURN). Where no countdown runs (no credit counted, or none in), the
; pass whose idle count passes CABINET idle_limit with no input goes back to the BIOS (Bios_Return,
; v1.10 Plan 5 Task 6: the preserved block saved, the sound stopped), where the game would start its
; ranking: the BIOS's attract cycle takes over, its demo the game's own ranking and DEMO.REP (demo
; mode, demo.asm). With no credit counted, no text is added and no countdown runs.
; A pass that chooses also kills its stick edge (a6 = 1): the loop moves its cursor before it
; chooses, so the item the hook judged (took a credit for, or not) is the item the loop takes. A
; toggle's pass kills it too: the cursor stays on the item toggled.
; The menu comes back in the first pass that sees a credit after one with none (SHIM_TITLE_COIN:
; set by that pass, Title_NoCoin, and by a redraw at 0 credits, Title_Draw, so a coin counted
; between the redraw and the loop's first pass brings it too). That pass chooses nothing (d6 = 1:
; no trigger edge), and a trigger still held after it is no edge either: A or B down as the coin
; lands never becomes START spending the new credit.
;
; kakushi (v1.10 Plan 5 Task 4, group kakushi): opened by the v0.10 port's code alone -- on CONFIGURE,
; C and D held and A and B down within TITLE_KWAIT_PASSES (4) frames of each other -- where no
; credit is counted (the AES, the MVS on Free Play); on a coin-op MVS item 2 is AUTO FIRE's and
; CONFIGURE's entry is never taken. The game's own gate, CONFIGURE's entry ($3050), opened it on
; SELECT (the pad's Up+Down, read as nothing elsewhere) and the stick's 6: link.py makes SELECT's
; branch a nop and its stick test a hook (TITLE_HOOKS $3068: Title_Gate), so the reads run and decide
; nothing. As v0.10's, the rule is the same whichever trigger comes first: the game's loop chooses
; on A alone, so on CONFIGURE where no credit is counted, with C and D held, B's press edge (A up)
; is taken as the choice's edge too (.edge; B elsewhere chooses nothing, as v1.10's). The pass
; that chooses CONFIGURE judges the code (.config): C, D, A and B down marks it (TITLE_KCODE) for
; the gate's test; C, D and one of A and B hold the choice back for up to TITLE_KWAIT_PASSES passes
; (SHIM_TITLE_KWAIT), judged again each pass: the other trigger in that time (1-4 frames after the
; first), the code; else (5 frames after), or the trigger let go, CONFIGURE -- C+D with A alone or
; with B alone too. kakushi's labels (one string, printed as it
; opens) come without SAVE DEMO.REP's line, exit's on its row (TITLE_HOOKS $29E4: Title_KLabels);
; link.py's TITLE_CODE wraps its cursor over nine lines and gives line 8 exit's handler, so SAVE
; DEMO.REP is never printed, never the cursor's, never run.
; Co-op (group coop: v0.10's, its tables still v0.10's) and the demo's title (group demo, v1.10 Plan
; 5 Task 6: the cabinet's text, no choice, no input; demo.asm Demo_Title) keep their lines under
; their groups. All text goes through the text model (Text_Put), on the
; title's fixed view: rows 18-26 (TITLE_ROW_LO .. TITLE_ROW_HI: the assembly check below), clear of
; the screen's last 8 lines.
; ==============================================================================
TITLE_CURSOR    EQU 5               ; the cursor's character (CABINET cursor_char: $2F06A(12, y, 5))
TITLE_CUR_X     EQU 12              ; (CABINET cursor_x)
TITLE_MENU_X    EQU 13              ; the menu's string at (13, 20) (CABINET menu_xy): item n on row
TITLE_MENU_Y    EQU 20              ; 20 + 2 n ("\n" is the next row at the same x)
TITLE_ITEMS     EQU 4               ; START, CONTINUE, CONFIGURE (AUTO FIRE), CREDITS: no exit
TITLE_CONFIG    EQU 2               ; CONFIGURE's item (AUTO FIRE's where credits are counted)
TITLE_CREDITS   EQU 3               ; CREDITS' item
TITLE_COUNT_Y   EQU 18              ; the menu where credits are counted: item n on row 18 + 2 n
TITLE_C_ITEMS   EQU 5               ; START, CONTINUE, AUTO FIRE, FULL VIEW, CREDITS
TITLE_C_FULLVIEW EQU 3              ; (AUTO FIRE's is TITLE_CONFIG)
TITLE_C_CREDITS EQU 4               ; (the loop's TITLE_CREDITS when chosen)
TITLE_STICK_UP  EQU 8               ; the loop's stick values that move its cursor ($2EEC, $3090)
TITLE_STICK_DOWN EQU 2
TITLE_MOVE_SE   EQU $41             ; its sound ($2EF6), by $3500
TITLE_IDLE_LIMIT EQU $180           ; the loop's idle count past which the ranking starts (CABINET
                                    ; idle_limit: `cmp.w #$180,d7; ble`, $2F8A)
TITLE_KWAIT_PASSES EQU 4            ; the kakushi code's window: passes CONFIGURE's choice is held back
                                    ; (C+D held, one of A and B down) for the other (group kakushi)
TITLE_KCODE     EQU $80             ; SHIM_TITLE_KWAIT: the code seen (Title_Gate's Z)
TITLE_KCODE_BIT EQU 7
    if (TITLE_KWAIT_PASSES>=TITLE_KCODE)||(TITLE_KCODE!=1<<TITLE_KCODE_BIT)
    fail "title.asm: the window's count below TITLE_KCODE"
    endif
TITLE_COIN_X    EQU 13              ; INSERT COIN (no menu then)
TITLE_COIN_Y    EQU 22
TITLE_BLINK     EQU 5               ; on and off for 2^5 = 32 passes each
TITLE_COUNTDOWN EQU $303B           ; 30 s (BCD seconds, frames): the countdown when the BIOS's
                                    ; setting word reads 0
TITLE_TIME_X    EQU 25              ; "TIME nn": right of START, to field column 31
TITLE_TIME_Y    EQU TITLE_COUNT_Y
TITLE_CREDIT_X  EQU 23              ; "CREDIT nn": right of CREDITS (field 13-19), to column 31
TITLE_CREDIT_Y  EQU 26
TITLE_AF_LEN    EQU 13              ; AUTO FIRE OFF / ON, FULL VIEW OFF / ON (the same length)
TITLE_ROW_LO    EQU TITLE_COUNT_Y
TITLE_ROW_HI    EQU TITLE_MENU_Y+2*(TITLE_ITEMS-1)  ; the last row the hook prints on (26)
    if (TITLE_ROW_HI!=26)||(TITLE_COUNT_Y+2*TITLE_C_CREDITS!=TITLE_ROW_HI)||(TITLE_TIME_Y<TITLE_ROW_LO)||(TITLE_COIN_Y<TITLE_ROW_LO)||(TITLE_COIN_Y>TITLE_ROW_HI)||(TITLE_CREDIT_Y>TITLE_ROW_HI)||(TITLE_CREDIT_Y<TITLE_ROW_LO)
    fail "title.asm: the cabinet's text must stay on rows 18-26 (exit's row 28 and below: none)"
    endif
    if (TITLE_TIME_X+7>32)||(TITLE_CREDIT_X+9>32)||(TITLE_MENU_X+TITLE_AF_LEN>32)||(TITLE_COIN_X+11>32)
    fail "title.asm: the cabinet's text must stay in field columns 0-31"
    endif
    if (TITLE_CREDIT_Y==TITLE_MENU_Y+2*TITLE_CREDITS)&&(TITLE_CREDIT_X<TITLE_MENU_X+8)
    fail "title.asm: CREDIT nn would overlap CREDITS on its row"
    endif
TITLE_AT_LOOP   EQU GAME_ROM+$2EC2  ; Title_Hook's return addresses (link.py TITLE_HOOKS): the loop
TITLE_AT_PRINT  EQU GAME_ROM+$2E50  ; the redraw's menu print
TITLE_AT_CURSOR EQU GAME_ROM+$2E5A  ; the redraw's cursor (the moved cursor's: $2F14)
TITLE_AT_PAGE   EQU GAME_ROM+$298A  ; the CREDITS page's trigger read (its `jsr (a4)`, a4 = $45AE:
TITLE_AT_STRIG  EQU GAME_ROM+$45BE  ; the trigger helper's call of XC's strig, 16 bytes below it at
                                    ; the _JOYGET trap: iocs.asm Iocs_JOYGET)
    ifd     GRP_kakushi
TITLE_AT_GATE   EQU GAME_ROM+$306C  ; kakushi's sites (link.py TITLE_HOOKS): the gate's test ($3068:
TITLE_AT_KLABELS EQU GAME_ROM+$29E8 ; Title_Gate), the labels' print ($29E4: Title_KLabels)
TITLE_KLABEL_X  EQU 7               ; kakushi's labels: one string at (7, 5) (pushed at $29DA, $29E0)
TITLE_KLABEL_Y  EQU 5
TITLE_KSAVE_ROW EQU 21              ; SAVE DEMO.REP's row in the string (v110.KAKUSHI_MENU): not printed;
                                    ; the rows below it 2 higher (exit on SAVE DEMO.REP's)
    if (KAKUSHI_ROW_EXIT!=TITLE_KSAVE_ROW)||(KAKUSHI_ROW_DEBUG+2!=TITLE_KSAVE_ROW)||(KAKUSHI_ROW_VWAIT!=TITLE_KLABEL_Y)
    fail "title.asm: kakushi's exit on SAVE DEMO.REP's row, the items from the labels' row (link.py kakushi_port_rows)"
    endif
    endif

; ------------------------------------------------------------------------------
; Title_Hook (link.py TITLE_HOOKS: jsr from the title loop's $2EBE, `or.w d0,d4; addq.l #8,a7`
; replaced). d3-d7/a6 the loop's (above); every other register kept.
; ------------------------------------------------------------------------------
Title_Hook:
    cmpi.l  #TITLE_AT_LOOP, (sp)
    bne     Title_Draw              ; one of the redraw's sites
    move.l  (sp), 8(sp)             ; the replaced instructions: the two reads' arguments popped,
    addq.l  #8, sp                  ; START's answer or'ed into the triggers
    or.w    d0, d4
    movem.l d0-d2/a0-a1, -(sp)
    addq.w  #1, SHIM_TITLE_PASS
    ifd     GRP_coop
    st      SHIM_COOP_NEW           ; the next game's first step sets the co-op's block up, and
    clr.b   SHIM_COOP_LIVE          ; until then it is no game's (coop.asm Coop_Setup)
    endif
    bsr     Bios_Credits            ; -1 none counted, else the credits (BCD): kept in a1
    movea.w d0, a1
    move.w  SHIM_TITLE_STATE, d1
    cmpi.w  #TITLE_PAGE, d1
    bhs.s   .open                   ; back from the CREDITS page (coin-op): the title waited on
    tst.w   d1
    bne.s   .open
    lea     BIOS_PLAYER_MOD1, a0    ; the title opens (from the resume, or after a game): P1's and
    moveq   #1, d1                  ; P2's game over (the BIOS's convention; the BIOS clears them at
.mod:                               ; every USER)
    cmpi.b  #PLAYER_MOD_PLAYING, (a0)
    bne.s   .over
    move.b  #PLAYER_MOD_OVER, (a0)
.over:
    addq.l  #1, a0
    dbra    d1, .mod
    tst.w   d0
    ble.s   .open
    bsr     Title_Reload            ; credits in as it opens: the countdown whole
.open:
    move.w  #TITLE_LOOP, SHIM_TITLE_STATE
    tst.w   d0
    bne.s   .menu
    bsr     Title_NoCoin            ; no credit: INSERT COIN, no menu, no edge
    bra.s   .text
.menu:
    tst.w   SHIM_TITLE_COIN
    beq.s   .text
    bsr     Title_Menu              ; the first credit: the menu back (the cursor on START), and
    bsr     Title_Reload            ; the countdown whole (before USER_MODE 1 lets the BIOS count)
    moveq   #1, d6                  ; and no choice in this pass: a trigger down now (first seen,
                                    ; or held from before, when there was no menu) was meant for
                                    ; nothing: never START with the new credit
.text:
    move.w  a1, d0
    bsr     Title_Counts            ; CREDIT nn, TIME nn
    ifd     GRP_demo
    cmpi.w  #USER_REQ_TITLE, SHIM_BIOS_MODE
    beq.s   .mode
    ifd     GRP_coop
    bclr    #COOP_NEW_PROMPT, SHIM_COOP_NEW ; (the demo's game shows no join prompt: coop.asm)
    endif
    bsr     Demo_Title              ; the demo's title: its text, nothing chosen; the title again
                                    ; after the demo's game ends the demo (demo.asm)
    bra     .out
.mode:
    endif
    move.w  a1, d0
    ble.s   .moved                  ; no credit counted: the loop's own cursor
    bsr     Title_Move
.moved:
    move.w  sr, -(sp)
    ori.w   #$0700, sr              ; no VBlank (PLAYER_START, the BIOS's count) until it is set
    moveq   #0, d2                  ; 1: a setting toggled, its line redrawn once unmasked (.done)
    tst.w   SHIM_START_REQ          ; (group coop: P2's START the US BIOS dropped, Title_UsP2 at
                                    ; Title_Counts, set it 2 already)
    bne     .start
    ifd     GRP_kakushi
    move.b  SHIM_TITLE_KWAIT, d0
    beq.s   .edge
    bmi.s   .kdrop                  ; (TITLE_KCODE left by a pass whose gate did not run: a guard)
    cmpi.w  #TITLE_CONFIG, d5
    bne.s   .kdrop
    movea.w #1, a6                  ; CONFIGURE's choice held back last pass (the kakushi code's
    moveq   #0, d6                  ; window, .config): judged again in this one (no stick edge, a
    moveq   #1, d4                  ; trigger edge), whatever the triggers are now (let go: CONFIGURE)
    bra     .config
.kdrop:
    clr.b   SHIM_TITLE_KWAIT        ; (the cursor left CONFIGURE: a guard)
.edge:
    tst.w   d6                      ; the code with B first (v0.10's rule, either trigger's press
    bne.s   .kedge                  ; opens the window): B's press edge with A up, on CONFIGURE where
    moveq   #3, d0                  ; no credit is counted, C and D held, is the choice's edge
    and.w   d4, d0                  ; (the trigger read: A bit 0, B bit 1)
    cmpi.w  #2, d0
    bne.s   .kedge
    cmpi.w  #TITLE_CONFIG, d5
    bne.s   .kedge
    move.w  a1, d0
    bpl.s   .kedge                  ; (credits counted: B chooses nothing)
    move.b  REG_P1CNT, d0
    andi.b  #$C0, d0                ; C and D (active low: bits 6, 7)
    bne.s   .kedge
    moveq   #1, d4                  ; the loop's choice, should .config not hold it back
    bra     .config
.kedge:
    endif
    tst.w   d6
    bne     .stay                   ; the triggers held from the last pass: no edge
    btst    #0, d4
    beq     .stay                   ; (A or START: the loop's own test)
    move.w  a1, d0                  ; a choice: item d5
    bpl.s   .counted
    cmpi.w  #TITLE_CONFIG, d5       ; no credit counted: CONFIGURE,
    beq     .config
    cmpi.w  #TITLE_CREDITS, d5      ; CREDITS as a menu of its own
    beq     .chosen
    bra.s   .item
.counted:                           ; (credits in: none has no edge, Title_NoCoin)
    cmpi.w  #TITLE_CONFIG, d5
    blo.s   .item
    cmpi.w  #TITLE_C_CREDITS, d5
    blo     .toggle                 ; AUTO FIRE, FULL VIEW
    moveq   #TITLE_CREDITS, d5      ; CREDITS, the loop's item 3 (back to 4: Title_Draw)
    move.w  #TITLE_PAGE, SHIM_TITLE_STATE   ; its page, the title still waiting
    movea.w #1, a6                  ; (no stick edge: the loop takes CREDITS)
    bra     .wait
.item:
    ifd     GRP_coop
    clr.b   SHIM_COOP_START2        ; A on START or CONTINUE: one player
    endif
    tst.w   d0
    bmi.s   .game                   ; no credit counted
    bsr     Title_Spend             ; (none in: no edge comes here, but the check holds)
    beq.s   .game
    moveq   #1, d6                  ; no credit taken: no choice (and a trigger still held is no
    bra     .stay                   ; edge in the next pass)
.start:
    ifd     GRP_coop
    cmpi.w  #2, SHIM_START_REQ      ; START: a new game, whatever the cursor is on; P2's START
    seq     SHIM_COOP_START2        ; (PLAYER_START: 2) a two-player one (coop.asm Coop_Starts
    endif                           ; joins P2 at its first step)
    clr.w   SHIM_START_REQ
    moveq   #0, d5                  ; the loop chooses START: item 0, a trigger edge
    moveq   #0, d6
    moveq   #1, d4
.game:
    move.w  #TITLE_FRESH, SHIM_TITLE_STATE  ; after the game, the title opens again
    move.b  #PLAYER_MOD_PLAYING, BIOS_PLAYER_MOD1   ; P1 plays (the BIOS's convention)
    bra.s   .leave
.config:
    ifd     GRP_kakushi
    move.b  REG_P1CNT, d0           ; the kakushi code: C and D held, A and B down (active low: bits
    andi.b  #$F0, d0                ; 4-7 A B C D, A bit 4, B bit 5)
    beq.s   .kboth
    cmpi.b  #$10, d0                ; C, D, B held, A not yet
    beq.s   .kwait
    cmpi.b  #$20, d0                ; C, D, A held, B not yet
    bne.s   .chosen
.kwait:
    cmpi.b  #TITLE_KWAIT_PASSES, SHIM_TITLE_KWAIT
    bhs.s   .chosen                 ; the window over: CONFIGURE
    addq.b  #1, SHIM_TITLE_KWAIT
    moveq   #0, d4                  ; no choice in this pass (and the next pass's d6 is 0: the
    movea.w #1, a6                  ; choice is judged again then); no cursor move either
    moveq   #1, d7                  ; an input: the idle count starts again (v1.10 Plan 5 Task 7,
    bra     .wait                   ; Task 6 review M1: the pass skips .free, so the game's own
                                    ; idle check would start its ranking in title mode)
.kboth:
    move.w  #TITLE_MENU, SHIM_TITLE_STATE   ; the code: the gate's test opens kakushi (Title_Gate),
    move.b  #TITLE_KCODE, SHIM_TITLE_KWAIT  ; then back to this loop
    bra.s   .kleave
    endif
.chosen:
    move.w  #TITLE_MENU, SHIM_TITLE_STATE   ; CONFIGURE (CREDITS where none is counted), then back
.leave:                                     ; to this loop
    ifd     GRP_kakushi
    clr.b   SHIM_TITLE_KWAIT
.kleave:
    endif
    movea.w #1, a6                  ; no stick edge in this pass: the loop chooses the item judged
                                    ; here (its cursor move comes before its choice)
    move.b  #USER_MODE_GAME, BIOS_USER_MODE ; the countdown paused, no forced start
    clr.w   SHIM_TITLE_ON
    bra.s   .done
.toggle:
    lea     SHIM_KEEP, a0           ; a setting's toggle: the block's byte, the block sealed again
    moveq   #KEEP_AUTOFIRE, d0
    cmpi.w  #TITLE_C_FULLVIEW, d5
    bne.s   .flip
    moveq   #KEEP_FULLVIEW, d0
.flip:
    eori.b  #1, (a0,d0.w)
    bsr     Keep_Seal               ; (resume.asm; uses d0-d1)
    moveq   #1, d2                  ; the line redrawn after the mask (.done)
    moveq   #1, d6                  ; no choice: no trigger edge for the loop (d4 kept: held on, the
    movea.w #1, a6                  ; next pass sees none either); no stick edge: the cursor stays
    bra.s   .wait                   ; (an input: the loop's idle count starts again)
.stay:
    move.w  a1, d0
    ble.s   .free
    moveq   #1, d7                  ; credits in: the idle count held (no ranking, no demo: the
    bra.s   .wait                   ; countdown starts a game instead)
.free:
    tst.w   d3                      ; no countdown (no credit counted, or none in): the pass whose
    bne.s   .wait                   ; idle count is past the game's limit with no input, where the
    tst.w   d4                      ; game would start its ranking, goes back to the BIOS (v1.10
    bne.s   .wait                   ; Plan 5 Task 6): its attract cycle, the demo the game's own
    cmpi.w  #TITLE_IDLE_LIMIT, d7   ; ranking and DEMO.REP (demo.asm)
    bgt     Bios_Return             ; (it never returns: the stack and the mask go with it)
.wait:
    move.w  #1, SHIM_TITLE_ON       ; waiting: the next VBlank's START is the title's
    move.w  a1, d0
    ble.s   .done                   ; no countdown: USER_MODE stays 2
    move.b  #1, BIOS_DEMO_COIN      ; credits seen (else, in USER_MODE 1 with credits, the BIOS
                                    ; would end this title as a demo: a power-on with credits)
    move.b  #USER_MODE_TITLE, BIOS_USER_MODE    ; the BIOS counts the countdown
.done:
    move.w  (sp)+, sr
    tst.w   d2
    beq.s   .out
    bsr     Title_Settings          ; a toggle's: its cells drawn with the VBlank free to come
.out:
    movem.l (sp)+, d0-d2/a0-a1
    rts

; ------------------------------------------------------------------------------
; Title_Move (a pass with credits in; d3-d7/a6 the loop's): the loop's cursor move ($2ECE-$2F26) over
; the five items: a stick edge Up or Down with no choice in the same pass (the item judged is the one
; the cursor was on) moves the cursor, with its sound; a6 1: no edge for the loop. Uses d0-d2/a0.
; ------------------------------------------------------------------------------
Title_Move:
    move.w  a6, d0
    bne.s   .out                    ; the stick held
    tst.w   d6
    bne.s   .stick
    btst    #0, d4
    bne.s   .out                    ; a choice
.stick:
    cmpi.w  #TITLE_STICK_UP, d3
    beq.s   .move
    cmpi.w  #TITLE_STICK_DOWN, d3
    bne.s   .out
.move:
    moveq   #0, d2
    bsr.s   Title_Cursor            ; the cell it leaves
    cmpi.w  #TITLE_STICK_UP, d3
    beq.s   .up
    addq.w  #1, d5
    cmpi.w  #TITLE_C_ITEMS, d5
    blo.s   .show
    moveq   #0, d5
    bra.s   .show
.up:
    subq.w  #1, d5
    bpl.s   .show
    moveq   #TITLE_C_CREDITS, d5
.show:
    moveq   #TITLE_CURSOR, d2
    bsr.s   Title_Cursor
    movem.l a1-a2, -(sp)            ; (the game's functions keep d3-d7/a3-a6)
    pea     TITLE_MOVE_SE.w
    jsr     GAME_ROM+$3500
    addq.l  #4, sp
    movem.l (sp)+, a1-a2
    movea.w #1, a6
.out:
    rts

; Title_Cursor: the character d2 on item d5's cursor cell where credits are counted. Uses d0-d1.
Title_Cursor:
    moveq   #TITLE_CUR_X, d0
    move.w  d5, d1
    add.w   d1, d1
    addi.w  #TITLE_COUNT_Y, d1
    bra     Text_Put

; ------------------------------------------------------------------------------
; Title_Draw (Title_Hook from the redraw: $2E4C, the menu's print, `pea $D.w`; $2E56 and $2F10, the
; cursor's character, `pea $5.w`): the replaced push pushed. The print gets an empty string; the
; menu's lines are the hook's: the game's string on rows 20-26 (Title_Lines: where credits are
; counted, the five on rows 18-26), none with no credit in (SHIM_TITLE_COIN set:
; the first pass with a credit draws them, Title_Menu). The cursor's character is 5, or 0 (a blank
; cell: no cursor) with no credit in, and with credits in, where the hook draws it on its own row
; (d5, back from the CREDITS page as the loop's item 3, the menu's 4 again). So the menu and the cursor are never on the screen at 0
; credits, not even before the loop's first pass. Every register kept (d5 but there).
; ------------------------------------------------------------------------------
Title_Draw:
    ifd     GRP_kakushi
    cmpi.l  #TITLE_AT_GATE, (sp)
    beq     Title_Gate
    cmpi.l  #TITLE_AT_KLABELS, (sp)
    beq     Title_KLabels
    endif
    move.l  (sp), -(sp)             ; the return address, the replaced push's long below it
    movem.l d0-d3/a0, -(sp)
    bsr     Bios_Credits
    move.w  d0, d3
    cmpi.l  #TITLE_AT_PRINT, 20(sp)
    bne.s   .cursor
    move.l  #TITLE_MENU_X, 24(sp)   ; pea $D.w: the menu's x (above it the y, then the string)
    move.l  #TITLE_STR_EMPTY, 32(sp)    ; the printer prints nothing
    tst.w   d3
    beq.s   .blank                  ; no credit in: no line
    bsr     Title_Lines
    bra.s   .out
.cursor:
    move.l  #TITLE_CURSOR, 24(sp)   ; pea $5.w: the cursor's character
    tst.w   d3
    bmi.s   .out
    clr.l   24(sp)                  ; counted: a blank cell where the game draws it
    cmpi.w  #TITLE_PAGE, SHIM_TITLE_STATE
    blo.s   .item
    cmpi.w  #TITLE_CREDITS, d5
    bne.s   .item
    moveq   #TITLE_C_CREDITS, d5    ; back from the CREDITS page
.item:
    tst.w   d3
    beq.s   .blank                  ; no credit: no cursor
    moveq   #TITLE_CURSOR, d2
    bsr.s   Title_Cursor
    bra.s   .out
.blank:
    move.w  #1, SHIM_TITLE_COIN     ; the menu not drawn: the first pass with a credit draws it
.out:
    movem.l (sp)+, d0-d3/a0
    rts

    ifd     GRP_kakushi
; ------------------------------------------------------------------------------
; Title_Gate (Title_Hook from the kakushi gate's $3068, `cmp.w #6,d0` -- the stick's 6 -- replaced;
; `bne.b $3076`, CONFIGURE, follows, else `bsr $29B8`, kakushi): Z set when the title's pass that
; chose CONFIGURE saw the code (Title_Hook .kboth: TITLE_KCODE in SHIM_TITLE_KWAIT, cleared here),
; clear otherwise. Its SELECT and stick reads before it decide nothing (link.py TITLE_CODE $305E:
; SELECT's beq a nop). Every register kept.
; ------------------------------------------------------------------------------
Title_Gate:
    btst    #TITLE_KCODE_BIT, SHIM_TITLE_KWAIT
    beq.s   .no
    clr.b   SHIM_TITLE_KWAIT
    move.w  #4, ccr                 ; Z: kakushi
    rts
.no:
    move.w  #0, ccr                 ; CONFIGURE
    rts

; ------------------------------------------------------------------------------
; Title_KLabels (Title_Hook from kakushi's opening, $29E4: `pea $7.w`, the x of its one string of
; labels at (7, 5), printed once): 7 pushed, the game's printer given an empty string, and the
; string's lines put here ("\n" the next row at the same x, as the printer $30F8 reads them): the
; rows above SAVE DEMO.REP's (TITLE_KSAVE_ROW: the items, VWAIT to DEBUG_MODE, rows 5-19) as they are,
; SAVE DEMO.REP's not at all, the rows below it 2 higher (exit on row 21: KAKUSHI_ROW_EXIT, the
; cursor's row for line 8). Every register kept; the condition codes not (the call follows).
; ------------------------------------------------------------------------------
Title_KLabels:
    move.l  (sp), -(sp)             ; the return address, the replaced push's long below it
    move.l  #TITLE_KLABEL_X, 4(sp)  ; pea $7.w: the labels' x (above it the y, then the string)
    movem.l d0-d3/a0, -(sp)
    movea.l 20+12(sp), a0           ; the game's string of labels (pushed at $29DA) ...
    move.l  #TITLE_STR_EMPTY, 20+12(sp) ; ... and its printer prints nothing
    moveq   #TITLE_KLABEL_X, d0
    moveq   #TITLE_KLABEL_Y, d1     ; the string's row
.char:
    move.b  (a0)+, d2
    beq.s   .out
    cmpi.b  #10, d2
    bne.s   .put
    addq.w  #1, d1                  ; "\n": the next row, at the labels' x
    moveq   #TITLE_KLABEL_X, d0
    bra.s   .char
.put:
    move.w  d1, d3
    cmpi.w  #TITLE_KSAVE_ROW, d3
    blo.s   .show                   ; an item's row
    beq.s   .skip                   ; SAVE DEMO.REP's: gone
    subq.w  #2, d3                  ; below it: closed up
.show:
    exg     d1, d3
    bsr     Text_Put
    exg     d1, d3
.skip:
    addq.w  #1, d0
    bra.s   .char
.out:
    movem.l (sp)+, d0-d3/a0
    rts
    endif

; Title_Lines: the menu's lines from the game's own string (GV_TITLE_MENU: "\n" the next row at the
; same x, as its printer $30F8 reads it) on rows 20-26 from x 13: its first four lines, never its
; line 4 (exit, row 28); where credits are counted (d3 > 0), START and CONTINUE two rows higher and, for
; its line 2 (CONFIGURE's), AUTO FIRE and FULL VIEW (Title_Settings). d3 = Bios_Credits' answer (kept). Uses d0-d2/a0.
Title_Lines:
    lea     GV_TITLE_MENU, a0
    moveq   #TITLE_MENU_X, d0
    moveq   #TITLE_MENU_Y, d1
.char:
    move.b  (a0)+, d2
    beq.s   .end
    cmpi.b  #10, d2
    bne.s   .put
    addq.w  #1, d1                  ; "\n": the next row, at the menu's x
    moveq   #TITLE_MENU_X, d0
    cmpi.w  #TITLE_ROW_HI, d1
    bls.s   .char
    bra.s   .end                    ; (past CREDITS' row: exit's line never)
.put:
    tst.w   d3
    ble.s   .show                   ; none counted: every line as the game's
    cmpi.w  #TITLE_MENU_Y+2*TITLE_CONFIG, d1
    beq.s   .skip                   ; counted: CONFIGURE's line is the settings'
    bhi.s   .show                   ; (CREDITS: the same row)
    subq.w  #TITLE_MENU_Y-TITLE_COUNT_Y, d1
    bsr     Text_Put
    addq.w  #TITLE_MENU_Y-TITLE_COUNT_Y, d1
    bra.s   .skip
.show:
    bsr     Text_Put
.skip:
    addq.w  #1, d0
    bra.s   .char
.end:
    tst.w   d3
    ble.s   .out
    bra     Title_Settings
.out:
    rts

; Title_NoCoin: INSERT COIN blinking on its row; no stick edge (a6) and no trigger edge (d6): with
; no credit in, nothing is chosen or moved. The menu was not printed and the cursor drawn blank
; (the redraw's sites: Title_Draw). Uses d0-d2/a0.
Title_NoCoin:
    move.w  #1, SHIM_TITLE_COIN
    movea.w #1, a6
    moveq   #1, d6
    lea     TITLE_STR_COIN, a0
    moveq   #TITLE_COIN_X, d0
    moveq   #TITLE_COIN_Y, d1
    btst    #TITLE_BLINK, SHIM_TITLE_PASS+1
    beq     Title_Puts              ; on
    bra     Title_Wipe              ; off

; Title_Menu: the first credit in: the menu's lines drawn (the five),
; INSERT COIN off, the cursor drawn on START (its cell on item d5's row, blank till now, cleared).
; d5 = 0. Uses d0-d2/a0 (a1 Bios_Credits' answer).
Title_Menu:
    clr.w   SHIM_TITLE_COIN
    lea     TITLE_STR_COIN, a0
    moveq   #TITLE_COIN_X, d0
    moveq   #TITLE_COIN_Y, d1
    bsr     Title_Wipe
    move.w  d3, -(sp)               ; (the loop's stick)
    move.w  a1, d3
    bsr     Title_Lines
    move.w  (sp)+, d3
    moveq   #0, d2
    bsr     Title_Cursor
    moveq   #0, d5
    moveq   #TITLE_CURSOR, d2
    bra     Title_Cursor

; Title_Reload: the countdown whole, as the title opens with credits in or its first credit comes:
; the SNK BIOS's setting (BIOS_COMPULSION_RELOAD: seconds, frames), or TITLE_COUNTDOWN where a BIOS
; keeps its own elsewhere and that word is 0 (0 would start a game at once). Uses d1.
Title_Reload:
    move.w  BIOS_COMPULSION_RELOAD, d1
    bne.s   .set
    move.w  #TITLE_COUNTDOWN, d1
.set:
    move.w  d1, BIOS_COMPULSION_TIMER
    rts

; Title_Settings: lines 2 and 3 where credits are counted, AUTO FIRE and FULL VIEW, OFF / ON as the
; preserved block's bytes are. Uses d0-d2/a0.
Title_Settings:
    lea     TITLE_STR_AF_OFF, a0
    tst.b   SHIM_KEEP+KEEP_AUTOFIRE
    beq.s   .auto
    lea     TITLE_STR_AF_ON, a0
.auto:
    moveq   #TITLE_MENU_X, d0
    moveq   #TITLE_COUNT_Y+2*TITLE_CONFIG, d1
    bsr     Title_Puts
    lea     TITLE_STR_FV_OFF, a0
    tst.b   SHIM_KEEP+KEEP_FULLVIEW
    beq.s   .full
    lea     TITLE_STR_FV_ON, a0
.full:
    moveq   #TITLE_MENU_X, d0
    moveq   #TITLE_COUNT_Y+2*TITLE_C_FULLVIEW, d1
    bra     Title_Puts

; Title_Counts: d0 = Bios_Credits' answer (kept). Counted: CREDIT nn; with credits, TIME nn (the
; BIOS's countdown, BCD seconds), else its cells blank. Uses d1-d2/a0.
Title_Counts:
    tst.w   d0
    bmi.s   .out
    move.w  d0, -(sp)
    lea     TITLE_STR_CREDIT, a0
    moveq   #TITLE_CREDIT_X, d0
    moveq   #TITLE_CREDIT_Y, d1
    bsr     Title_Puts
    move.w  (sp), d2
    bsr     Title_Bcd
    lea     TITLE_STR_TIME, a0
    moveq   #TITLE_TIME_X, d0
    moveq   #TITLE_TIME_Y, d1
    tst.w   (sp)
    beq.s   .notime
    tst.b   BIOS_COMPULSION_OFF
    ifd     GRP_coop
    bne.s   .us                     ; the BIOS does not count it: no TIME (the US BIOS: P2's START)
    else
    bne.s   .notime                 ; the BIOS does not count it: no TIME
    endif
    bsr     Title_Puts
    move.b  BIOS_COMPULSION_TIMER, d2
    bsr     Title_Bcd
    bra.s   .done
.notime:
    bsr     Title_Wipe              ; "TIME " and the two digits' cells
    moveq   #0, d2
    bsr     Text_Put
    addq.w  #1, d0
    bsr     Text_Put
.done:
    move.w  (sp)+, d0
.out:
    rts
    ifd     GRP_coop
.us:
    bsr     Title_UsP2
    bra.s   .notime
    endif

; Title_Spend: A on START or CONTINUE takes P1's credit (and the US BIOS fallback's join: coop.asm
; Coop_Spend): CREDIT_CHECK, then CREDIT_DOWN if it left the request (interrupts masked by the
; caller: SYSTEM_IO's coin count does not run in between). Title_SpendDec: as many as
; BIOS_CREDIT_DEC's P1 byte (Title_P2's two). Z set: taken. Every register kept but the condition
; codes.
Title_Spend:
    move.b  #$01, BIOS_CREDIT_DEC   ; P1: one credit
Title_SpendDec:
    movem.l d0-d7/a0-a6, -(sp)
    clr.b   BIOS_CREDIT_DEC+1
    jsr     CREDIT_CHECK            ; clears the byte if the credits are short
    tst.b   BIOS_CREDIT_DEC
    beq.s   .short
    jsr     CREDIT_DOWN
    movem.l (sp)+, d0-d7/a0-a6
    move.w  #4, ccr                 ; Z: taken
    rts
.short:
    movem.l (sp)+, d0-d7/a0-a6
    move.w  #0, ccr
    rts

    ifd     GRP_coop
; Title_UsP2 (Title_Counts, the US BIOS's title pass: credits counted and in, its game start
; compulsion off; a1 Bios_Credits' answer): the US BIOS fallback at the title (coop.asm Coop_P2Key's
; in play). That BIOS never passes P2's START to PLAYER_START while P2's own credits ($D00035) are 0,
; so P2's START is read here, each pass (REG_STATUS_B bit 2; its press an edge, COOP_KEY_TUP the
; last such pass's: 0 after a resume), and pressed in the title mode's waiting title with no START
; taken yet, it is a two-player game (Title_P2, masked as PLAYER_START's VBlank would be: SHIM_START_REQ
; 2, which the pass's own test then finds, so PLAYER_START refuses any START until then). Here and
; not in the VBlank or the masked pass: the AES's title passes and frames take no cycle of it (fix
; round 1: make cabinet's one-player cycle). Every register kept.
Title_UsP2:
    move.l  d0, -(sp)
    btst    #2, REG_STATUS_B        ; P2's START (active low)
    bne.s   .up
    bclr    #COOP_KEY_TUP, SHIM_COOP_P2KEY
    beq.s   .out                    ; (held: no press)
    cmpi.w  #USER_REQ_TITLE, SHIM_BIOS_MODE
    bne.s   .out                    ; (the demo's title)
    tst.w   SHIM_TITLE_ON
    beq.s   .out
    tst.b   BIOS_CREDITS+1
    bne.s   .out                    ; P2's own credit: the BIOS passes it (and takes that one)
    move.w  sr, -(sp)
    ori.w   #$0700, sr              ; (PLAYER_START, the BIOS's count)
    tst.w   SHIM_START_REQ
    bne.s   .unmask                 ; (a START the BIOS passed: that one)
    bsr     Title_P2
    bne.s   .unmask                 ; (one credit: nothing, as the BIOS's handshake)
    move.w  #2, SHIM_START_REQ      ; two taken: a two-player game, as PLAYER_START's
.unmask:
    move.w  (sp)+, sr
.out:
    move.l  (sp)+, d0
    rts
.up:
    bset    #COOP_KEY_TUP, SHIM_COOP_P2KEY
    bra.s   .out

; Title_P2 (Title_UsP2, masked; a1 Bios_Credits' answer): P2's START that the BIOS dropped (the US
; BIOS fallback: only where credits are counted) is a two-player game for two of P1's credits, taken
; here (Title_SpendDec), as PLAYER_START's handshake takes them elsewhere; with one in, nothing. Z
; set: taken. Uses d0.
Title_P2:
    move.w  a1, d0
    cmpi.w  #2, d0                  ; (BCD: 2 or more)
    blt.s   .short
    move.b  #$02, BIOS_CREDIT_DEC
    bra     Title_SpendDec
.short:
    moveq   #1, d0                  ; (not Z)
    rts
    endif

; Title_Puts: the string at a0 (0 ends it) from field cell (d0, d1) on; Title_Wipe: as many cells
; blank. d0 past the last cell, a0 past the 0; d2 used.
Title_Puts:
    move.b  (a0)+, d2
    beq.s   .out
    bsr     Text_Put
    addq.w  #1, d0
    bra.s   Title_Puts
.out:
    rts
Title_Wipe:
    moveq   #0, d2
.cell:
    tst.b   (a0)+
    beq.s   .out
    bsr     Text_Put
    addq.w  #1, d0
    bra.s   .cell
.out:
    rts

; Title_Bcd: the BCD byte d2 as two digits from (d0, d1); d0 past them. d2 used.
Title_Bcd:
    move.w  d2, -(sp)
    lsr.b   #4, d2
    addi.b  #'0', d2
    bsr     Text_Put
    addq.w  #1, d0
    move.w  (sp)+, d2
    andi.b  #$0F, d2
    addi.b  #'0', d2
    bsr     Text_Put
    addq.w  #1, d0
    rts

TITLE_STR_COIN:
    dc.b    "INSERT COIN", 0
TITLE_STR_CREDIT:
    dc.b    "CREDIT ", 0
TITLE_STR_TIME:
    dc.b    "TIME ", 0
TITLE_STR_EMPTY:
    dc.b    0
TITLE_STR_AF_OFF:                   ; (the same length: ON's redraw covers OFF's last cell)
    dc.b    "AUTO FIRE OFF", 0
TITLE_STR_AF_ON:
    dc.b    "AUTO FIRE ON ", 0
TITLE_STR_FV_OFF:
    dc.b    "FULL VIEW OFF", 0
TITLE_STR_FV_ON:
    dc.b    "FULL VIEW ON ", 0
    even
