; ==============================================================================
; THE VIEW (Plan 3 Task 7): which 224 of the original's 256 field lines the Neo Geo shows.
;
; The screen shows field lines view .. view + 223 (view 0..VIEW_MAX), at screen x = field x + 32.
; The view belongs to each sprite list: View_Build runs in xsp_out's build (sprites.asm
; Spr_Build, the game's time) and sets the list's PB_VIEW; the build lays the list's objects
; (their SCB3 Y), the guard's 8-line bands and the text reservation (PB_AVAIL) out for that view,
; and the VBlank that puts the list into VRAM takes the same view for the background chains'
; heads (Spr_Upload: SHIM_BG_VIEW) and for the text (SHIM_VIEW: the text sprites' Y, the fix
; layer's rows). So every displayed frame has one view for all of it, whatever the view of the
; lists built since: a list kept (a step overran) or a static screen (the title's logo, the game
; over's frozen field) keeps its view with it, and the text sprites' places come from the list
; that is on the screen (Task 4's 96-per-line guarantee holds while the view moves).
;
; Play lists -- those that set the graphic scroll (v0.10: CRTC R13 / R17 among their xsp_wpoke
; words; v1.10, Plan 3 Task 10: the lists xsp_out2 queues with a param, the scroll block $5A3A shows
; with the list, whose one caller is the play loop's $3D6A: PB_BG, Spr_Build) -- follow the ship (player_y, 1/64 px; its
; reference line on the field ref = player_y / 64 - 16, its sprites on lines ref - 10 .. ref +
; 21, graphics-recon 1.4), but only as far as it needs (fix round 1: the top of the field, where
; the enemies and bullets come from, stays on the screen as long as it can):
;  * the target: 0 (the top) while the ship's bottom line (ref + 21) is at most screen line 223
;    less VIEW_MARGIN; below that it keeps the ship's bottom VIEW_MARGIN lines above the screen's
;    last line: bottom + VIEW_MARGIN - 223, at most VIEW_MAX. So the view leaves 0 when ref
;    passes 186 and is 32 from ref 218 down (the bottom clamp is ref 236). v0.10's ship rested at
;    ref 176 (view 0); v1.10's rests lower, at ref 192 (its bottom line 213), so at rest the view
;    is 7 (6-7 as the ship settles: docs/notes/v110-graphics.md, Plan 3 Task 10);
;  * the smoothing: from the list before's view (SHIM_VIEW_LAST) at most VIEW_STEP lines a list
;    toward the target, down and back up; the first play list after a fixed screen's (a game's
;    start, a CONTINUE: the field comes out of the loading's black) is at its target
;    (SHIM_VIEW_PLAY);
;  * VIEW_MARGIN is the catch-up room for the smoothing: the ship moves at most VIEW_SHIP_SPEED
;    (3) lines a step down. v1.10 (Plan 3 Task 10, re-measured): the ship routine $5E50 adds
;    (speed >> 4) x the stick's direction word to player_y ($5F88-$5FA0; the stage end's centring
;    $5FCA moves (speed >> 4) << 6), the speed $90490 copied at each spawn ($5DAE) from $4A0F6, set
;    at START ($3F86) from kakushi JK SPEED $4A108 -- $30 at the start-up, so speed >> 4 = 3; the
;    direction words ($3E7BE through $489EA, sticks 1-9) at most 64: 3 x 64 = 192 = 3 px, halved
;    while $4A0BA is set, / 8 while dying; measured 3 px in MAME (tests/neo/view.lua "VIEW ship
;    speed"). JK SPEED (a debug setting) goes up to $78: 7 px a step. The sizing stays 3 px (the
;    user's ruling of 2026-11-27): at a raised JK SPEED the view may move more than VIEW_STEP in a
;    list, the clamp below keeping the ship whole (view.lua VW_MODE=fast). Diving from the threshold at
;    full speed from view 0, after k steps the ship's bottom is on field line 223 - VIEW_MARGIN +
;    3k and the screen's last line on 223 + 2k (the target runs ahead, the view moves its 2):
;    whole while 3k - VIEW_MARGIN <= 2k, for every k until the view reaches VIEW_MAX after
;    VIEW_MAX / VIEW_STEP = 16 steps (then the field's last line is on the screen). So
;    VIEW_MARGIN = 16 x (3 - 2) = VIEW_SHIP_SPEED x VIEW_MAX / VIEW_STEP - VIEW_MAX = 16;
;  * the ship whole on the screen, whatever the smoothing: while its top is on the field, the
;    view at most max(ref - 10, 0) and at least min(ref + 21, 255) - 223 -- its lines on the
;    field inside view .. view + 223. The margin keeps the smoothing inside these bounds; the
;    clamp only acts when something else moved the view (a test's override let go). A new ship
;    rises from below the field (y $5000, ref 304: VIEW_MAX the target, no bound while it is
;    below): the view gets there before its top shows (16 lists against 38);
;  * while field text is in the text model (v1.10 Plan 3 Task 10: SHIM_TEXT_FIELDN, the field cells
;    holding a glyph -- not 0, not a space: the bonus tally, the ending's lines) or still on the fix map
;    (SHIM_TEXT_FIXON, a clear's blanks to come; not at a game's first play list) the target is the multiple of 8
;    nearest the view inside the ship's bounds (the death hold's rule below), reached at the view's
;    own speed: the fix layer's rows line up with the field while that text shows;
;  * while the ship is dead (the death timer runs: it explodes where it was) the view holds,
;    settling one line a list on a multiple of 8 -- the nearest one inside the ship's bounds
;    (one ship's bounds always hold one: they are [0, x] or [y, 32]; two players' hold bounds
;    are made to, Coop_View) -- so the exploding ship stays
;    whole and a game over (the last death: the game over loop shows the last play list, no new
;    one) freezes on an 8-aligned view: the fix layer's rows line up with the field's sprites
;    there, as on every fixed screen.
; Two players (the v1.10 co-op plan's Task 10; SHIM_COOP_2P set -- one test at a play list's start, so
; one player's path is the rule above, unchanged): coop.asm's Coop_View makes the bounds and the
; target from the ships that count -- in play (SHIM_COOP_IN) and alive (death timer 0: an exploding
; ship, one waiting for its respawn, or an out one, does not; a new ship rising in from below does,
; as above) -- each giving the range above. The higher ship whole first (the most view the higher's
; most), the lower too whenever both fit (the least view the lower's least, at most that), the
; target the lower's own, at most the higher's most; ships too far apart for both (some 190 lines)
; keep the higher whole at the screen's top, the lower's bottom off the screen. Under field text the
; snap above, in those bounds; with no multiple of 8 inside them (the ships' refs 186-192 apart) the
; one below the higher's most (the higher whole, the lower's bottom off by fewer than 8 lines). One
; ship counted is followed by the rule above exactly (P2 alone as P1 in a one-player game); none
; counted, the dying hold: one ship in play, in its bounds as above; both dying, in the bounds of
; the explosions the view shows whole as the hold begins (the higher first; the lower too while a
; multiple of 8 stays inside) -- bounds that hold the view and a multiple of 8, so the hold never
; snaps the view to an explosion it had left (P1's far below while P2 lived) and settles 8-aligned
; (a game over too). The smoothing, the margin and the clamp are the ones above; the clamp keeping
; the higher ship whole may move the view more than VIEW_STEP (the higher rising while the lower
; holds the view at its bound). tests/neo/coop.lua view_two checks every play list against a model
; of this rule (test_neo_coop.py TestNeoCoopView).
; Every other list is a fixed screen's (v1.10: xsp_out's -- the title's, which CONFIGURE, CREDITS
; and kakushi keep showing, and the name entry's; the game over shows the last play list): its
; view is View_Fixed's, from the game function that called xsp_out (fix-v110-menu-nameentry, the
; user's rulings of 2026-11-30, measured again in v1.10 Plan 5 Task 5: the name entry at
; SCREEN_NAME_VIEW, 32, the user's ruling of 2026-12-08; the title at SCREEN_TITLE_VIEW, 0;
; CONFIGURE, CREDITS, the idle title's ranking and kakushi at their own (View_Relist's
; table); link.py FIXED_VIEWS, RELISTS), else
; VIEW_FIXED (0). Its text
; on the fix layer lines up with the field (a multiple of 8), and the view cannot move without a new
; list. On the name entry's screen the HUD's cells follow the view as field cells do (text.asm
; Text_VRow): its ranking's title on text row 1 goes off the top with the field instead of staying
; over the table's header; the title's HUD (SC / HI, row 0) stays fixed at the screen's top.
;
; FULL VIEW (the FULL VIEW plan's Task 3; docs/notes/v110-fullview.md): a play list built with the
; option on shows the whole field, its 256 lines squeezed onto the 224: no view to follow a ship
; with, so none of the rules above. View_Build gives it PB_FULL and view 0. The option is the one the
; game's last _VPAGE(0) found (SHIM_BG_LAYOUT's bit 0: sprites.asm Bg_Ask, at each play loop's entry
; before its first list), so a game's lists, their object sprites' numbers and the pages' chains agree
; and none changes in play. Every other list is full size at its own view, as below.
;
; Tests (make cart SHIM_TEST_VIEW=1 only): SHIM_VIEW_FORCE = $8000 | v sets every list's view to
; v but a squeezed one's (tests/neo/sprites.lua: the replays at view 0, a view moving every frame; text.lua: the stage
; card at view 13; view.lua: the clamp after a release).
;
; Hook group presentation (game.inc GRP_presentation; off in v1.10 Plan 2: every list at view 0; on
; since v1.10 Plan 3 Task 10, make cart's default). Reads the game's player_y (a word: v1.10 keeps
; x at $4CC9E, before it), death timer (link.py SHIM_VARS: GV_PLAYER_Y $4CCA0, GV_DEATH_TIMER
; $59398, both read only; two players: P2's in SHIM_COOP_P2, SHIM_COOP_IN -- group coop's), never
; writes game RAM. Cost: about 400 cycles a
; list (the game's time; one player: the 2P test's 26 more, tst.b 16 + the taken beq.s 10). State: SHIM_VIEW_LAST,
; SHIM_VIEW_PLAY, SHIM_VIEW_FORCE (shim.inc).
;
; The text sprites and the display (fix round 1): the text sprites' SCB3 pass (text.asm
; Text_Flush) may finish a few lines into the display when a list goes into VRAM late in the
; VBlank (measured once: line 0, in the MODE 3 replay with the view moving every frame; never in
; play). That cannot tear: every text sprite starts at screen line TEXT_SPR_LINE_TOP - VIEW_MAX
; or lower under any view, far below the lines being shown then. The assert below keeps it so.
; ==============================================================================

VIEW_MAX        EQU 32              ; 256 - 224
VIEW_FIXED      EQU 0               ; lists that do not scroll the graphic pages
VIEW_STEP       EQU 2               ; the most the view moves from one list to the next
VIEW_SHIP_SPEED EQU 3               ; the ship's most lines a step down (the game's code at JK SPEED
                                    ; $30, above; v1.10 Plan 3 Task 10: re-measured 3)
VIEW_MARGIN     EQU VIEW_SHIP_SPEED*VIEW_MAX/VIEW_STEP-VIEW_MAX     ; 16: the catch-up room
VIEW_SHIP_UP    EQU 10              ; the ship's sprites: lines ref - 10 ..
VIEW_SHIP_DOWN  EQU 21              ; .. ref + 21
VIEW_ALIGN      EQU 8               ; the view a death settles on: a multiple of the fix rows
TEXT_SPR_SAFE   EQU 80              ; the text sprites' first screen line under any view, at least
    if VIEW_MARGIN<0
    fail "the view's catch-up margin"
    endif
    if TEXT_SPR_LINE_TOP-VIEW_MAX<TEXT_SPR_SAFE
    fail "a text sprite could start near the display's top: its SCB3 pass may run into the display"
    endif

; ------------------------------------------------------------------------------
; View_Fixed (xsp.asm Xsp_Out, d0.l = the return address of the xsp_out call): d0.w = the view a
; fixed screen's list takes, bit 15 set when its HUD's cells follow it (PB_HUDF) -- for a call from
; the name entry SCREEN_NAME_VIEW (32, the HUD following: its row 1), from the title menu
; SCREEN_TITLE_VIEW (0), from View_Relist's call the view word of the table row it came from (the
; return address is that row's stub: CONFIGURE's, CREDITS', the ranking's, kakushi's, the
; title's) (game.inc SCREEN_*: link.py FIXED_VIEWS, RELISTS, which say what each shows), else
; VIEW_FIXED. A play list (xsp_out2's) ignores the view (View_Build). Uses d0 only.
; ------------------------------------------------------------------------------
View_Fixed:
    ifd     GRP_presentation
    cmpi.l  #SCREEN_NAME_LO, d0
    blo.s   .title
    cmpi.l  #SCREEN_NAME_HI, d0
    bhs.s   .title
    move.w  #SCREEN_NAME_VIEW|(SCREEN_NAME_HUD<<15), d0
    rts
.title:
    cmpi.l  #SCREEN_TITLE_LO, d0
    blo.s   .relist
    cmpi.l  #SCREEN_TITLE_HI, d0
    bhs.s   .relist
    move.w  #SCREEN_TITLE_VIEW|(SCREEN_TITLE_HUD<<15), d0
    rts
.relist:
    cmpi.l  #View_RelistTab, d0
    blo.s   .other
    cmpi.l  #View_RelistEnd, d0
    bhs.s   .other
    move.l  a0, -(sp)
    movea.l d0, a0                  ; a row's stub: its view word just before it
    move.w  -2(a0), d0
    movea.l (sp)+, a0
    rts
.other:
    endif
    moveq   #VIEW_FIXED, d0
    rts

; ------------------------------------------------------------------------------
; View_Relist (text.asm Shim_TextClear, d0.l = the clear's return address; the game's context, after
; the clear's own work): a screen that builds no list but has a view of its own (link.py RELISTS,
; measured again in v1.10 Plan 5 Task 5: CONFIGURE, CREDITS, the idle title's ranking, kakushi)
; gets the title's last list built again at it -- its logo, xobj_set(TITLE_LOGO_*) as the opening's
; last pass sets it (link.py title_logo), then xsp_out called with its table row's stub as the return
; address, which View_Fixed reads the row's view from -- when the clear is the one the screen opens
; with (its row's SCREEN_RELIST_<name>_RET) and the list built last has another view
; (SHIM_VIEW_LAST); the title's redraw clear (SCREEN_RELIST_TITLE_RET: each menu pass after a screen
; it opened returns) builds it again at the title's view the same way. Nothing for any other clear.
; The title's list holds that one xobj and nothing else (its opening's 64 passes set it alone), the
; open list is empty then (its last xsp_out emptied it; these screens and the title's loop set no
; sprite). Keeps every register.
; ------------------------------------------------------------------------------
View_Relist:
    ifd     GRP_presentation
    movem.l d0-d7/a0-a6, -(sp)
    lea     View_RelistTab(pc), a0
.row:
    cmpa.l  #View_RelistEnd, a0
    bhs.s   View_RelistDone
    cmp.l   (a0)+, d0               ; the row's clear (its return address)
    beq.s   .found
    addq.l  #VIEW_ROW-4, a0
    bra.s   .row
.found:
    move.w  (a0)+, d1               ; the row's view (bit 15: the HUD following)
    andi.w  #$7FFF, d1
    cmp.w   SHIM_VIEW_LAST, d1
    beq.s   View_RelistDone         ; the list on display has it already
    move.l  a0, -(sp)               ; (the row's stub)
    bsr.s   View_RelistLogo
    movea.l (sp)+, a0
    pea     (a0)                    ; xsp_out returns to the row's stub (View_Fixed: its view) ...
    jmp     Shim_xsp_out
View_RelistDone:                    ; ... which comes here
    movem.l (sp)+, d0-d7/a0-a6
    rts
View_RelistLogo:
    move.w  #TITLE_LOGO_X, d0
    move.w  #TITLE_LOGO_Y, d1
    move.w  #TITLE_LOGO_PT, d2
    move.w  #TITLE_LOGO_INFO, d3
    jmp     XSP_xobj_set            ; (the game's entry: jmp XSPJT_xobj_set; its rts returns here)

; The relists' table (link.py RELISTS; game.inc SCREEN_RELIST_<name>_*): a row each -- the screen's
; clear's return address, its view word (bit 15: the HUD following), and its stub, the return
; address of View_Relist's xsp_out call (View_Fixed reads the view word before it)
VIEW_ROW        EQU 10
VIEW_RELIST macro
    dc.l    SCREEN_RELIST_\1_RET
    dc.w    SCREEN_RELIST_\1_VIEW|(SCREEN_RELIST_\1_HUD<<15)
    bra.w   View_RelistDone
    endm
View_RelistTab:
    VIEW_RELIST CONFIG
    VIEW_RELIST TITLE
    VIEW_RELIST CREDITS
    VIEW_RELIST RANKING
    VIEW_RELIST KAKUSHI
View_RelistEnd:
    if (View_RelistEnd-View_RelistTab)!=5*VIEW_ROW
    fail "view.asm: a relist row is not VIEW_ROW bytes"
    endif
    else
    rts
    endif

; ------------------------------------------------------------------------------
; View_Build (Spr_Build, a6 = the list's buffer, its PB_BG set, PB_FULL 0 with it): the list's view ->
; PB_VIEW(a6) and SHIM_VIEW_LAST (the build's walk and Spr_Rooms lay the list out for it), its mode ->
; PB_FULL(a6). Uses d0-d4.
; ------------------------------------------------------------------------------
View_Build:
    ifnd    GRP_presentation
    ; hook group presentation off (v1.10 Plan 2: game.inc has no GV_PLAYER_Y, GV_DEATH_TIMER):
    ; every list at view 0
    moveq   #VIEW_FIXED, d0
    move.w  d0, PB_VIEW(a6)
    move.w  d0, SHIM_VIEW_LAST
    rts
    else
    ifd     SHIM_TEST_VIEW
    move.w  SHIM_VIEW_FORCE, d0
    bpl.s   .free
    tst.w   PB_BG(a6)
    beq     .forced
    btst    #0, SHIM_BG_LAYOUT
    beq     .forced
.free:
    endif
    tst.w   PB_BG(a6)
    bne.s   .play
    clr.w   SHIM_VIEW_PLAY          ; a fixed screen (the next play list starts at its target)
    move.w  PB_VIEW(a6), d0         ; its view: View_Fixed's, from the game's call (xsp.asm Xsp_Out)
    bra     .done
.play:
    btst    #0, SHIM_BG_LAYOUT      ; FULL VIEW: LAYOUT_ON asked for (Bg_Ask)
    bne     .full
    ifd     GRP_coop
    tst.b   SHIM_COOP_2P
    beq.s   .one
    jsr     Coop_View               ; two players (coop.asm): d3 / d4 the counted ships' bounds, d2
    beq     .dead                   ; their target (snapped under field text), d0 the list before's
    bra     .step                   ; view; Z: no ship counted (the dying hold, in its bounds)
    endif
.one:
    move.w  GV_PLAYER_Y, d1
    asr.w   #6, d1
    subi.w  #16, d1                 ; ref: the ship's line on the field
    ; the ship's bounds: d3 the least view, d4 the most (none while it is below the field)
    moveq   #0, d3
    moveq   #VIEW_MAX, d4
    move.w  d1, d2
    subi.w  #VIEW_SHIP_UP, d2       ; its top line
    cmpi.w  #255, d2
    bgt.s   .bounds                 ; below the field (a new ship rising): nothing shows yet
    cmp.w   d4, d2                  ; at most max(top, 0) ...
    bge.s   .least
    move.w  d2, d4
    bpl.s   .least
    moveq   #0, d4
.least:
    move.w  d1, d2                  ; ... at least min(bottom, 255) - 223
    addi.w  #VIEW_SHIP_DOWN-223, d2
    ble.s   .bounds
    cmpi.w  #VIEW_MAX, d2
    ble.s   .lo
    moveq   #VIEW_MAX, d2
.lo:
    move.w  d2, d3
.bounds:
    move.w  SHIM_VIEW_LAST, d0
    tst.w   GV_DEATH_TIMER
    bne.s   .dead
    tst.w   SHIM_TEXT_FIELDN        ; field text in the text model (v1.10 Plan 3 Task 10): the snap
    bne.s   .snap
    tst.w   SHIM_TEXT_FIXON         ; ... or a field glyph still on the fix map (a clear's blanks to
    beq.s   .target                 ; come: the view holds till they are drawn), but for a game's
    tst.w   SHIM_VIEW_PLAY          ; first play list (the title's glyphs: v0.10's Text_NewRow at its
    bne.s   .snap                   ; target, unchanged)
.target:
    ; the target: the ship's bottom VIEW_MARGIN lines above the screen's last line, 0..VIEW_MAX
    move.w  d1, d2
    addi.w  #VIEW_SHIP_DOWN+VIEW_MARGIN-223, d2
    bpl.s   .tmax
    moveq   #0, d2
.tmax:
    cmpi.w  #VIEW_MAX, d2
    ble.s   .step
    moveq   #VIEW_MAX, d2
    bra.s   .step
.snap:
    ; the snap (v1.10 Plan 3 Task 10, the user's ruling of 2026-11-27): while a field cell holds a
    ; glyph (text.asm SHIM_TEXT_FIELDN: the bonus tally, the ending's lines), the target is the
    ; multiple of VIEW_ALIGN nearest the list before's view inside the ship's bounds -- the death
    ; hold's rule, at the view's own speed (VIEW_STEP a list, the smoothing below), so the field's
    ; text on the fix layer (rows of 8 lines) lines up with the field; Text_Flush draws a field glyph
    ; only with the view on a multiple of 8 (text.asm .row)
    move.w  d0, d2
    addq.w  #VIEW_ALIGN/2, d2
    andi.w  #-VIEW_ALIGN, d2
    cmp.w   d3, d2
    bge.s   .snaplo
    move.w  d3, d2                  ; below the least: the multiple of 8 above it
    addq.w  #VIEW_ALIGN-1, d2
    andi.w  #-VIEW_ALIGN, d2
.snaplo:
    cmp.w   d4, d2
    ble.s   .step
    move.w  d4, d2                  ; above the most: the multiple of 8 below it
    andi.w  #-VIEW_ALIGN, d2
.step:
    tst.w   SHIM_VIEW_PLAY
    bne.s   .smooth
    move.w  #1, SHIM_VIEW_PLAY      ; the first play list after a fixed screen (the field comes
    move.w  d2, d0                  ; out of the loading's black): at the target
    bra.s   .bound
.smooth:
    ; toward the target, VIEW_STEP lines a list at most
    sub.w   d0, d2
    cmpi.w  #VIEW_STEP, d2
    ble.s   .up
    moveq   #VIEW_STEP, d2
.up:
    cmpi.w  #-VIEW_STEP, d2
    bge.s   .move
    moveq   #-VIEW_STEP, d2
.move:
    add.w   d2, d0
    bra.s   .bound
.dead:
    ; the ship dead: the view holds, settling on the nearest multiple of VIEW_ALIGN inside the
    ; ship's bounds, a line a list (two players: d3 / d4 hold the view and a multiple, Coop_View)
    move.w  d0, d2
    addq.w  #VIEW_ALIGN/2, d2
    andi.w  #-VIEW_ALIGN, d2
    cmp.w   d3, d2
    bge.s   .dlo
    move.w  d3, d2                  ; below the least: the multiple of 8 above it
    addq.w  #VIEW_ALIGN-1, d2
    andi.w  #-VIEW_ALIGN, d2
.dlo:
    cmp.w   d4, d2
    ble.s   .dhi
    move.w  d4, d2                  ; above the most: the multiple of 8 below it
    andi.w  #-VIEW_ALIGN, d2
.dhi:
    cmp.w   d0, d2
    beq.s   .bound
    blt.s   .down
    addq.w  #1, d0
    bra.s   .bound
.down:
    subq.w  #1, d0
.bound:
    ; the ship whole: inside its bounds (0..VIEW_MAX)
    cmp.w   d4, d0
    ble.s   .most
    move.w  d4, d0
.most:
    cmp.w   d3, d0
    bge.s   .done
    move.w  d3, d0
    ifd     SHIM_TEST_VIEW
    bra.s   .done
.forced:
    andi.w  #$7FFF, d0
    cmpi.w  #VIEW_MAX, d0
    bls.s   .done
    moveq   #VIEW_MAX, d0
    endif
.done:
    move.w  d0, PB_VIEW(a6)
    move.w  d0, SHIM_VIEW_LAST
    rts
.full:
    move.b  #PB_FULL_ON, PB_FULL(a6)
    move.w  #1, SHIM_VIEW_PLAY      ; a play list built (text.asm)
    moveq   #0, d0
    bra.s   .done
    endif                           ; (GRP_presentation)
