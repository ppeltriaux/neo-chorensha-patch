; ==============================================================================
; SPRITES: the XSP list drawn with Neo Geo sprites (Plan 3 Task 4).
;
; The game hands XSP its sprites through xsp_set / xobj_set (xsp.asm records them in the open
; list SHIM_SPR_WORK, an xobj's pieces one entry each) and closes each frame with xsp_out. As XSP
; does, the work is split in two:
;   xsp_out (the game's time): Spr_Build turns the open list into the list of XSP's write buffer
;     (shim.inc, PB_*: in one of two buffers of RAM, SHIM_XSP_BUF), ready for the VBlank: every
;     sprite's SCB words, in drawing order.
;   the VBlank: Spr_Upload writes the buffer on display (SHIM_XSP_D) into VRAM, before
;     Text_Flush, and only when it changed (the title's last list stays as it is).
;
; Spr_Build, for one list (graphics-recon section 1.1 and 10):
;  1. Order. The entries come chained by priority (INFO & $3F, the game's XSP buckets; below
;     $10 not shown; xsp.asm chains them as they are set), walked highest first, equal
;     priorities in set order -- the front-most first. (v1.10 Plan 2 Task 4: xobj_set expands
;     v1.10's composite table into the list as it is set, as v1.10's XSP does; v0.10's shim
;     expanded an xobj entry here.)
;  2. XSP MODE (SHIM_XSP_MODE: the game sets it from $221F4 through xsp_mode2, at start-up
;     ($50D8) only; read at every list): MODE 2 shows the first 256 of that order, MODE 3 all of
;     them, MODE 1 the first 384, 128 at a time in turns (step 5). The port runs in MODE
;     2 only: the start-up sets it and, since CONFIG lost its XSP MODE item (2026-10-28, link.py
;     TITLE_CODE), nothing sets another; MODE 1 and 3 stay, reached by the tests alone (the
;     heavy frames' headroom proofs, tests/neo/sprites.lua SP_XSP_MODE).
;  3. The guard, so the hardware's 96 sprites per line never drop one: on every line 32 go to
;     the background chains (two shown: v1.10 Plan 3 Task 8) and up to TEXT_SPR_ROW_MAX to the text
;     sprites (text.asm: field rows 14 and 16, lines 112-127 and 128-143); objects get the rest,
;     PB_LINE (SPR_LINE_OBJ, 64, or 59 while the overlay sprites may show: the background,
;     below) less the text sprites a row may show (its cells shown now or to be shown
;     by the text model), counted per 8-line band of the screen: a sprite takes a place in each
;     band it touches (2 or 3). Off the Neo Geo's 224 lines a sprite is not drawn and takes
;     nothing. At most SPR_OBJ_MAX (256) are kept (MODE 1: the bands only, since 128 show at
;     a time). Priorities are walked highest first, so the lowest priority goes first: a sprite
;     is only dropped where its bands are full of higher or equal priorities. In a priority
;     the list before dropped some of (Spr_Cut), those get their places first, so
;     while an overflow lasts the dropped take turns, as XSP's flicker does (only a band that
;     priority needs more than twice the places of can drop one in two lists running); the kept
;     stay in set order. (8-line bands, not 16: a 16-line band counts a sprite on 32 lines and
;     drops 6 boss pieces at the bonus stage's peak -- step 27550, MODE 2 and 3 -- that fit.
;     Priority cannot tell debris from boss parts: the game sets BRAWN and FRAGMENT pieces at
;     $34 like enemies and bosses.)
;     PB_AVAIL: per text row, the places the list leaves for text sprites; Spr_Upload copies
;     it to SHIM_SPR_AVAIL when it draws the list, and Text_Flush shows no more on a row than
;     the list in VRAM leaves (text printed after a list was built waits for a list with room:
;     a frame or two). The turns are exact only for a list unchanged (a sprite is known by its
;     number among its priority's candidates).
;  4. The words: tile SPR_TILE_BASE + pt; attribute = palette PAL_SPR_BASE (16: v1.10 Plan 3
;     Task 6) + colour block (INFO bits 11-8) + bit 13 x $20 (player 2's palettes, PAL_P2_BASE +
;     block: two-player Task 8; the X68000 ignores bits 13 and 12; v1.10's game sets both on an
;     explosion's parts, blocks 1, 5, 12, whose P2 palettes copy the plain ones, fed with
;     them: the co-op plan's Tasks 9 and 9b, tools/mkgfx.py P2_GAME_BLOCKS), H flip (bit 14) ->
;     bit 0, V flip (bit 15) -> bit 1 (ATTR); SCB3 =
;     (496 - screen y) << 7 | 1 tile, screen y = y - 16 - view; SCB4 = screen x << 7, screen x =
;     x - 16 + 32. Kept sprites fill the arrays from the top: the front-most gets the highest
;     object sprite number (SPR_OBJ_END - 1), the Neo Geo drawing higher numbers in front --
;     higher priority in front, and in one priority the earlier set (the X68000 order).
;  5. PB_IMG: what each VBlank phase draws. MODE 1 over 128 alternates as XSP's SP_TRANS
;     (graphics-recon section 10) by the VBlank count: n <= 256 kept: odd VBlanks the first 128,
;     even ones the first 256 - n and the 129th .. nth; n > 256: odd VBlanks the first 128,
;     count & 3 = 2 the 129th .. 256th, = 0 the first 384 - n after the 128th and the 257th ..
;     nth. Otherwise all of them, every VBlank.
;
; Spr_Upload (VBlank): SCB1 tiles and attributes (address step 64), SCB3 and SCB4 (step 1) of
; the phase's runs to consecutive sprite numbers ending at SPR_OBJ_END - 1; object sprites shown
; before and not now get SCB3 = 0 (hidden). SCB2 (full size) is set once (Sprites_Init).
;
; The background (Plan 3 Task 5; v1.10 Plan 3 Task 8, docs/notes/v110-graphics.md "The background on
; the Neo Geo"): the X68000's two graphic pages, 512 x 512 each, are four chains of BG_COLS (16)
; sprites of BG_ROWS (32) tiles -- a page's left half (x 0-255) and right half (256-511), one chain
; each: page 1's on sprites 1-16 and 17-32 (behind), page 0's on BG_P0_SPR .. +31 (66-97), the
; overlay sprites between them (SPR_BG_OVL_FIRST, 33-65), the objects and text in front. The game
; draws the pages with the cell routine $301F6 (32 x 32 cells, 4 x 4 chips): Shim_BgCell takes its
; place (link.py SHIM_ENTRIES BgCell) and queues the cell in the ring SHIM_BG_RING (cell.w = bank <<
; 8 | N, place.w = page << 8 | half << 7 | row << 3 | col); the VBlank's Bg_Flush writes up to
; BG_BUDGET of them into their chains, each cell 4 tiles (BG_CELLS: TL, BL, TR, BR -- a chain sprite's
; two tiles, then the next sprite's) at tile row 2 x row of sprites 2 x col and 2 x col + 1. A
; quarter drawn in two tiles (gfx.inc BG_OVL_FLAG on its base) gets its BG_OVL tile on an overlay
; sprite of one tile that follows its chain (Bg_Ovl). The heads (x 32, field x 0, height 32: 512
; lines, wrapping as the X68000's scroll does; the other 15 sticky) follow the X68000's registers as
; the blank routine $5A3A leaves them in the I/O shadow for the list shown (Bg_Heads, after it: from
; Pal_Blank): a chain is shown (height 32) while its page is on (_VPAGE: SHIM_VPAGE) and its half is
; the page's X scroll (R12 page 0, R16 page 1: 0 or $100, bit 8), else hidden (height 0); Y such
; that screen line 0 shows page line (R13 / R17 + view) mod 512, the view of the list in VRAM
; (SHIM_BG_VIEW). Two chains are shown at most, 32 sprites on every line, and up to SPR_LINE_OVL
; overlay sprites: the guard gives the objects and text the rest (PB_LINE: SPR_LINE_OBJ, 64, or
; SPR_LINE_OBJ_OVL, 59, while the list's X scroll is not 0 -- only then can a right half, the only
; place an overlay tile lies, show).
;
; Two layouts of the sprite numbers (FULL VIEW Task 1, docs/notes/v110-fullview.md). All of the above is
; LAYOUT_OFF, FULL VIEW OFF's. LAYOUT_ON is FULL VIEW ON's (Bg_Ask), for a squeezed page: a sprite
; of 32 tiles shrunk to 224 of 256 lines does not wrap, so each chain is two half chains of BG_HALF_SPR
; (16) sprites of BG_HALF_ROWS (16) tiles, the columns' tile rows 0-15 then 16-31, the bottom one's
; head BG_HALF_SPR after the top one's: page 1's 1-64, the overlay sprites 65-97, page 0's 98-161. A
; line still crosses one half chain of each shown page: 32. That leaves the objects 162-353, 192
; (SPR_OBJ_MAX_ON: Spr_Build's total; the hardware draws no sprite above 380).
; SHIM_BG_LAYOUT names the layout in VRAM; Bg_Ask asks for the other at _VPAGE(0) and Bg_Layout,
; in the VBlank, in the ring's turn, changes it.

; Costs, measured in MAME (tests/neo/sprites.lua prints them; SHIM_SPR_LINES, SHIM_VBL_LINES,
; SHIM_SPR_BLINES). v0.10's: docs/notes/shim.md, "Sprites" (the upload at most 26 lines: 321
; sprites, the background heads and a new list's colours). v1.10's (256 object sprites at most,
; MODE 2's cap; its lists set no colours): docs/notes/v110-graphics.md, "The VBlank's cost by part"
; (the upload at most 21 lines) and, per game step by part, "The slowdown" (make timing, the
; profile build's PROF_MARK parts).
; ==============================================================================


SPR_ON_MAGIC    EQU $53505254          ; "SPRT"
SHIM_SPR_ON     EQU SHIM_SPR_END       ; long: SPR_ON_MAGIC once Sprites_Init has run
SPR_B_SP        EQU SHIM_SPR_END+4     ; long: Spr_Build's sp during its walk (a stop returns to it)
SPR_B_CAP       EQU SHIM_SPR_END+8     ; word: XSP's cap of the list being built
SPR_B_DROP      EQU SHIM_SPR_END+10    ; word: its guard drops; bit 15: the total was reached
SPR_B_TOTAL     EQU SHIM_SPR_END+12    ; word: the most it keeps (SPR_OBJ_MAX, 256; LAYOUT_ON
                                       ; SPR_OBJ_MAX_ON, 192; MODE 1: SPR_CAP). A squeezed
                                       ; list's is less the ship's places until its priority
SPR_B_BKT       EQU SHIM_SPR_END+14    ; word: the walk's priority (x 4)
SPR_G_A3        EQU SHIM_SPR_END+16    ; long: the arrays' pointer when that priority began
SPR_G_CAP       EQU SHIM_SPR_END+20    ; word: XSP's cap left then (Spr_Cut3, MODE 3 only)
SPR_G_C         EQU SHIM_SPR_END+22    ; word: Spr_Cut's candidate number
SPR_G_PASS      EQU SHIM_SPR_END+24    ; word: Spr_Cut3's walk (1, 2, 3; MODE 3 only)
SPR_G_DROP      EQU SHIM_SPR_END+26    ; word: its drops
SPR_B_FREE      EQU SHIM_SPR_END+28    ; word: the fewest places a band has (Spr_Rooms)
SPR_B_SLOW      EQU SHIM_SPR_END+30    ; word: nonzero once the fast walk has ended (rooms charged)
SPR_B_ANYREC    EQU SHIM_SPR_END+32    ; word: nonzero when the list before recorded drops in some
                                       ; priority (latched at the build's start: Spr_Recorded's
                                       ; quick test; the build's own records come later)
SPR_VARS_END    EQU SHIM_SPR_END+34
    if SPR_VARS_END!=SHIM_SPR_AVAIL
    fail "the sprite state must end at SHIM_SPR_AVAIL (shim.inc SPR_VARS_BYTES)"
    endif
    if SPR_OBJ_END!=TEXT_SPR_FIRST
    fail "the object sprites must end where the text sprites begin"
    endif
    if SPR_OBJ_FIRST!=SPR_BG_FIRST+SPR_BG_COUNT+SPR_BG_OVL_COUNT
    fail "the object sprites must begin where the background's sprites end"
    endif
    if SPR_OBJ_MAX<SPR_MODE2_CAP
    fail "XSP MODE 2's 256 object sprites do not fit between the background's and the text's"
    endif
    if (SPR_LINE_BG+SPR_LINE_OVL+SPR_LINE_OBJ_OVL>SPR_LINE_MAX)|(SPR_LINE_BG+SPR_LINE_OBJ>SPR_LINE_MAX)
    fail "the background's, the overlay's and the objects' places on a line pass 96"
    endif
    if GAME_RAM_END>SHIM_EXT_LO
    fail "the game's RAM objects run into the shim extension (SHIM_EXT_LO)"
    endif

; the LSPC's line counter (REG_LSPCMODE >> 7) runs $0F8-$1FF; the VBlank interrupt comes at $1F0
; and the first line shown is $110 (measured in MAME: tests/neo/sprites.lua)
LSPC_LINE_SHOWN EQU $110
LSPC_LINE_VBL   EQU $1F0
LSPC_LINES      EQU 264

; ------------------------------------------------------------------------------
; Sprites_Init (the resume, interrupts masked, the shim's state zeroed): the object sprites full
; size, every sprite of the 512 hidden -- SCB3 0: height 0, not sticky (Bg_Init then sets up the
; background chains, Text_Init the text sprites). Nothing else draws on 0 or 381-511, but VRAM
; holds whatever the BIOS or the game before left there (a real board does not zero it, nor does
; a frontend resuming from another game; MAME does): those numbers are the highest, in front of
; everything (review I1; tests/neo/transitions.lua fills SCB3 with junk at every resume and checks
; them all hidden). No drop record. Uses d0-d1/a0.
; ------------------------------------------------------------------------------
SPR_ALL         EQU 512                    ; the LSPC's sprite numbers (SCB3 entries)

Sprites_Init:
    lea     REG_VRAMADDR, a0
    move.w  #1, 4(a0)
    move.w  #VRAM_SCB1+64*SPR_OBJ_FIRST+2, d1   ; the second tile of each: blank (squeezed, a
    move.w  #SPR_OBJ_MAX-1, d0      ; sprite's 16 lines end with two of it: FULL VIEW Task 3)
.second:
    move.w  d1, (a0)
    addi.w  #64, d1
    move.w  #0, 2(a0)
    nop
    move.w  #0, 2(a0)
    dbra    d0, .second
    move.w  #VRAM_SCB2+SPR_OBJ_FIRST, (a0)
    move.w  #SPR_OBJ_MAX-1, d0
.scb2:
    move.w  #$0FFF, 2(a0)
    dbra    d0, .scb2
    move.w  #VRAM_SCB3, (a0)
    move.w  #SPR_ALL-1, d0
.scb3:
    move.w  #0, 2(a0)
    dbra    d0, .scb3
    move.w  #SPR_OBJ_END, SHIM_SPR_LOW
    lea     SHIM_PUB+PB_AVAIL, a0   ; the buffers before their first list: nothing on display,
    move.w  #SPR_LINE_OBJ<<8|SPR_LINE_OBJ, d0   ; every place free for the text
    move.w  d0, (a0)
    move.w  d0, PB_SIZE(a0)
    if PB_COUNT!=2
    fail "Sprites_Init: PB_COUNT buffers to set"
    endif
    move.w  d0, SHIM_SPR_AVAIL      ; nothing in VRAM yet
    lea     SHIM_SPR_PREVSEQ, a0    ; no list has recorded drops (the first list's OUTS is 0)
    moveq   #-1, d0
    moveq   #16-1, d1
.noprev:
    move.l  d0, (a0)+
    dbra    d1, .noprev
    move.l  #SPR_ON_MAGIC, SHIM_SPR_ON
    rts

; ------------------------------------------------------------------------------
; Bg_Init (the resume, interrupts masked, after Sprites_Init): the background's sprites (the four
; chains and the overlay sprites) full size, blank (tile 0), every one hidden: the heads and the
; overlay sprites height 0, the chains' other sprites sticky; the heads at x 32. The ring, the
; overlay sprites' table and counts are the resume's clear (0: empty, free). Uses d0-d2/a0.
; ------------------------------------------------------------------------------
BG_P1_SPR       EQU SPR_BG_FIRST           ; page 1's chains: left 1-16, right 17-32 (behind)
BG_P0_SPR       EQU SPR_BG_OVL_FIRST+SPR_BG_OVL_COUNT  ; page 0's: left 66-81, right 82-97
BG_SPRITES      EQU BG_P0_SPR+32-SPR_BG_FIRST          ; 97: the background's sprites
; LAYOUT_ON's
BG_HALF_SPR     EQU 16                     ; a half chain's sprites
BG_HALF_ROWS    EQU 16                     ; ... its tiles each (BG_ROWS / 2: boot.asm checks it)
BG_CHAIN_ON     EQU 2*BG_HALF_SPR          ; a chain's sprites: its top half chain, then its bottom one
BG_P0_SPR_ON    EQU SPR_BG_OVL_ON+SPR_BG_OVL_COUNT     ; page 0's: left 98-129, right 130-161 (page 1's
                                           ; left 1-32, right 33-64: from BG_P1_SPR)
BG_ROWS_FULL    EQU 14                     ; a half chain's height squeezed: 14 x 16 = 224 screen lines
                                           ; (tools/fullview.py ROWS_FULL)
BG_X            EQU 32                     ; field x 0
    if (TEXT_SPR_FIRST+TEXT_SPR_COUNT-1>SPR_HW_LAST)|(SPR_OBJ_FIRST_ON!=BG_P0_SPR_ON+2*BG_CHAIN_ON)
    fail "sprites.asm: a sprite above 380 (never drawn), or LAYOUT_ON's numbers"
    endif
BG_BUDGET       EQU 8                      ; cells one VBlank writes at most (Bg_Flush)
    if SPR_BG_COUNT!=64
    fail "the background is four chains of 16 sprites"
    endif
    if BG_SPRITES!=SPR_BG_COUNT+SPR_BG_OVL_COUNT
    fail "sprites.asm: the background's sprite numbers"
    endif
    if (BG_RING_N&(BG_RING_N-1))|(BG_BUDGET>BG_RING_N)
    fail "sprites.asm: BG_RING_N a power of two, BG_BUDGET at most BG_RING_N"
    endif

Bg_Init:
    lea     REG_VRAMADDR, a0
    move.w  #1, 4(a0)
    move.w  #VRAM_SCB1+64*SPR_BG_FIRST, (a0)
    move.w  #64*BG_SPRITES-1, d0
    moveq   #0, d1
.scb1:
    move.w  d1, 2(a0)                       ; tile 0 (blank), attribute 0
    dbra    d0, .scb1
    move.w  #VRAM_SCB2+SPR_BG_FIRST, (a0)
    moveq   #BG_SPRITES-1, d0
.scb2:
    move.w  #$0FFF, 2(a0)
    dbra    d0, .scb2
    move.w  #VRAM_SCB3+SPR_BG_FIRST, (a0)
    bsr.s   .chains                         ; page 1's two
    moveq   #SPR_BG_OVL_COUNT-1, d0
.ovl:
    move.w  d1, 2(a0)                       ; the overlay sprites: hidden, not sticky
    dbra    d0, .ovl
    bsr.s   .chains                         ; page 0's two
    move.w  #16, 4(a0)                      ; the heads' x
    move.w  #VRAM_SCB4+BG_P1_SPR, (a0)
    move.w  #BG_X<<7, 2(a0)
    move.w  #BG_X<<7, 2(a0)
    move.w  #VRAM_SCB4+BG_P0_SPR, (a0)
    move.w  #BG_X<<7, 2(a0)
    move.w  #BG_X<<7, 2(a0)
    rts
; .chains: two chains' SCB3: the head hidden, 15 sticky (d1 = 0)
.chains:
    moveq   #2-1, d2
.chain:
    move.w  d1, 2(a0)
    moveq   #15-1, d0
.sticky:
    move.w  #$0040, 2(a0)
    dbra    d0, .sticky
    dbra    d2, .chain
    rts

; ------------------------------------------------------------------------------
; Shim_BgCell(pcg.l, cell.l, page.l, x.l, y.l) (the game's time: link.py SHIM_ENTRIES BgCell, the
; cell routine $301F6's place; the caller pops the 20 bytes): the cell queued for the VBlank, in
; place of the 32 x 32 pixels the original writes at $C00000 + page x $80000 + y x $400 + x x 2.
; pcg = GV_BG_PCG + bank x $2000 (the chips), cell = pcg + $4000 + N x 32 (link.py SHIM_VARS
; BG_PCG; the tables stay whole and $4000 apart: test_link.py test_bg_tables_distance), x = col x
; 32 + 0 or $100 (the half), y = row x 32 (tests/tools/test_link.py test_bg_x_only_0_or_100). A
; full ring waits for the VBlank to drain it (only a play-loop entry's 2 x 256 cells fill it). The
; callers read none of d0-d2/a0-a2 after it (test_bgcell_callers_ignore); d3-d7/a3-a6 kept.
; ------------------------------------------------------------------------------
Shim_BgCell:
    move.l  4(sp), d1               ; pcg
    move.l  8(sp), d0               ; cell
    sub.l   d1, d0
    subi.l  #$4000, d0
    lsr.l   #5, d0                  ; N
    subi.l  #GV_BG_PCG, d1
    lsr.l   #5, d1                  ; bank << 8 ($2000 >> 5)
    or.w    d1, d0                  ; d0: cell.w
    move.w  14(sp), d1              ; page
    lsl.w   #8, d1
    move.w  18(sp), d2              ; x: half (bit 8), col (bits 7-5)
    lsr.w   #1, d2
    andi.w  #$0080, d2
    or.w    d2, d1
    move.w  18(sp), d2
    lsr.w   #5, d2
    andi.w  #7, d2
    or.w    d2, d1
    move.w  22(sp), d2              ; y: row (bits 8-5)
    lsr.w   #2, d2
    andi.w  #$0078, d2
    or.w    d2, d1                  ; d1: place.w
    ; (on into Bg_Queue)

; Bg_Queue (the game's time: d0.w the entry's cell.w, d1.w its place.w): into the ring; a full ring
; waits for the VBlank to drain it (Shim_WaitVBlank; never with the interrupts masked: a call fault).
; Uses d2/a0.
Bg_Queue:
    move.w  SHIM_BG_HEAD, d2
    sub.w   SHIM_BG_TAIL, d2
    cmpi.w  #BG_RING_N, d2
    blo.s   .room
    bsr     Shim_WaitVBlank         ; (all registers kept)
    bra.s   Bg_Queue
.room:
    move.w  SHIM_BG_HEAD, d2
    lea     SHIM_BG_RING, a0
    andi.w  #BG_RING_N-1, d2
    add.w   d2, d2
    add.w   d2, d2
    adda.w  d2, a0
    move.w  d0, (a0)+
    move.w  d1, (a0)
    addq.w  #1, SHIM_BG_HEAD        ; in: the VBlank may take it from here
    rts

; ------------------------------------------------------------------------------
; The graphic IOCS calls (Task 8 fix round 1; iocs.asm's table): the name entry's screen ($132C)
; makes _APAGE(0), _WINDOW(0, 0, 511, 511), _FILL(0, 0, 511, 511, 1) -- page 0 graphic colour 1 --
; then _APAGE(1), _WINDOW(...), _WIPE -- page 1 cleared (measured on the original: a trap tap on
; the IOCS table, the deaths game; tests/tools/test_link.py test_name_entry_fill pins the calls).
; _FILL and _WIPE go through the ring as solid entries (cell.w = BG_SOLID | colour, place.w = page
; << 8 | half << 7 | chain sprite 0-15), one per 16-pixel column the box covers on the page _APAGE
; named; Bg_Flush draws each as 32 tiles, all the solid tile (colour 0: tile 0, transparent). The box's
; rows are the whole page's (the one caller's window and box). d0 = 0, as the IOCS returns.
; ------------------------------------------------------------------------------
BG_SOLID        EQU $8000                  ; cell.w: a solid column of the low byte's colour

Iocs_APAGE:
    moveq   #1, d0
    and.w   d1, d0
    move.w  d0, SHIM_BG_APAGE
    moveq   #0, d0
    rts

; Iocs_FILL (a1 = x1, y1, x2, y2, colour words)
Iocs_FILL:
    move.w  8(a1), d0
    move.w  (a1), d3
    move.w  4(a1), d4
    bra.s   Bg_Columns

; Iocs_WIPE: the active page cleared
Iocs_WIPE:
    moveq   #0, d0
    moveq   #0, d3
    move.w  #511, d4
    ; (on into Bg_Columns)

; Bg_Columns: d0 colour, d3 x1, d4 x2: the active page's columns x1 >> 4 .. x2 >> 4 queued solid.
; Uses d0-d4/a0.
Bg_Columns:
    andi.w  #$00FF, d0
    ori.w   #BG_SOLID, d0
    lsr.w   #4, d3
    andi.w  #31, d3
    lsr.w   #4, d4
    andi.w  #31, d4
.col:
    move.w  SHIM_BG_APAGE, d1
    lsl.w   #8, d1
    move.w  d3, d2
    andi.w  #$0010, d2              ; the half (column >> 4) -> bit 7
    lsl.w   #3, d2
    or.w    d2, d1
    move.w  d3, d2
    andi.w  #15, d2
    or.w    d2, d1
    bsr     Bg_Queue
    addq.w  #1, d3
    cmp.w   d4, d3
    bls.s   .col
    moveq   #0, d0
    rts

; ------------------------------------------------------------------------------
; Bg_Flush (VBlank, after Spr_Upload, before Text_Flush; resume.asm): up to BG_BUDGET queued entries
; into their chains, oldest first, each only while at least BG_CELL_ROOM lines are left before the
; display, BG_CELL_OVL with overlay sprites taken (the rest wait for the next VBlank: Task 8 fix
; rounds 1, 2). A cell: its 4 quarters' (tile,
; attribute) from BG_CELLS, the attribute's BG_OVL_FLAG cleared, into SCB1; then its overlay sprites
; (Bg_Ovl) when it has a flagged quarter or its chain has overlay sprites taken. A solid column: its
; chain sprite's 32 tiles; its overlay sprites freed (Bg_Free). Uses d0 (the VBlank handler's own).
; The worst entry, counted in cycles (68000 timings; 768 cycles a line at 12 MHz, 264 lines, 59.19
; Hz), fix round 2:
;   every entry: the head check, Text_Left (134), the decode to the chain's SCB1 word: about 330;
;   a solid column: its set-up 84, 32 tile pairs 32 x 26 = 832, its chain and key 170, Bg_Free over
;     the 33 overlay sprites 32 + 33 x 36 = 1,220 and, at worst, all 33 freed 33 x 162 = 5,346: about
;     8,030 -- 10.5 lines;
;   a cell: its 8 words about 400, Bg_Ovl's preamble 230, Bg_Free (a cell's 4 tiles freed at most:
;     1,220 + 4 x 162), a take for its one flagged quarter (gfx.inc BG_OVL_PER_CELL 1: BG_OVL's 9 x
;     34 = 306, a free sprite among 33 x 26 = 858, its words 350): about 4,500 -- 5.9 lines.
; Without overlay sprites taken (all of play) an entry is at most about 1,640 cycles (a cell's take
; finds a free sprite at once; a column frees none), 2.1 lines. Text_Left counts the line under way as
; a whole one: one line more. And the VBlank's work after the cells keeps its room -- Bg_Heads'
; (BG_HEADS_ROOM / BG_HEADS_OVL) and the palette's cycle words' (PAL_CW_ROOM, 6), so the name entry's
; fill after the ending starves neither (fix round 2):
;   no overlay sprite taken: 3 + 1 + 2 + 6 = 12;
;   some taken (the ending, its name entry): 10.5 + 1 + 8 + 6 = 26;
; and the blank routine's 3 lines, which run between the cells and the heads (Task 9 fix round 4:
; the sums above left them out, so a cell started with exactly 12 lines left brought fewer than
; PAL_CW_ROOM to the cycle words and they were left out): BG_CELL_ROOM 15, BG_CELL_OVL 29. (A
; palette request's copies, 10 lines more, are Text_Left's: TEXT_REQ_LINES.)
; ------------------------------------------------------------------------------
BG_CELL_ROOM    EQU 15                     ; lines an entry needs left before the display ...
BG_CELL_OVL     EQU 29                     ; ... with overlay sprites taken
BG_HEADS_ROOM   EQU 2                      ; lines Bg_Heads needs without overlay sprites (4 heads,
                                           ; Text_Left: about 600 cycles, and the line under way)
BG_HEADS_OVL    EQU 8                      ; ... with some taken: + the 33 sprites' SCB3, 132 cycles a
                                           ; taken one (Bg_Heads' loop): 33 x 132 = 4,356, 5.7 lines
; BG_QUARTER q: one quarter's (tile, attribute) from (a1)+ to the data port (a6), the attribute's
; BG_OVL_FLAG (bit 7) cleared and noted in d5 (bit q). Uses d0.
BG_QUARTER macro
    move.w  (a1)+, (a6)
    move.w  (a1)+, d0
    bclr    #7, d0
    beq.s   .\@n
    bset    #\1, d5
.\@n:
    move.w  d0, (a6)
    endm
; BG_CHAIN \1: the chain of place.w d2 in \1 (0-3: page 1 left, right, page 0 left, right)
BG_CHAIN macro
    move.w  d2, \1
    lsr.w   #7, \1
    andi.w  #3, \1
    eori.w  #2, \1
    endm

Bg_Flush:
    move.w  SHIM_BG_HEAD, d0        ; (the tests take this read as the cells' start)
    cmp.w   SHIM_BG_TAIL, d0
    bne.s   .some
    rts
.some:
    movem.l d1-d7/a0-a2/a5-a6, -(sp)
    move.w  SHIM_BG_TAIL, d7
    moveq   #BG_BUDGET-1, d6
    lea     REG_VRAMADDR, a5
    lea     2(a5), a6
    move.w  #1, 4(a5)               ; once a call: nothing below sets another step (Bg_Ovl sets 1 again).
                                    ; Per cell, its 16 cycles took menus' longest lap to 21 VBlanks
    tst.b   SHIM_BG_LAYOUT+1        ; (LAYOUT_ON has its own loop, .on: this one is per call, not per
    bne     .on                     ; cell -- a change ends the call)
.cell:
    cmp.w   SHIM_BG_HEAD, d7
    beq     .end
    moveq   #BG_CELL_ROOM, d3       ; the lines an entry needs: more with overlay sprites taken
    tst.w   SHIM_BG_OVLN
    beq.s   .need
    moveq   #BG_CELL_OVL, d3
.need:
    bsr     Text_Left
    cmp.w   d3, d0
    blt     .end                    ; too late for another: the rest at the next VBlank
    moveq   #BG_RING_N-1, d0
    and.w   d7, d0
    add.w   d0, d0
    add.w   d0, d0
    lea     SHIM_BG_RING, a0
    move.w  (a0,d0.w), d1           ; cell.w
    move.w  2(a0,d0.w), d2          ; place.w
    move.w  d2, d0                  ; the chain's first SCB1 word: page << 1 | half
    lsr.w   #6, d0
    andi.w  #6, d0
    lea     Bg_Base, a2
    move.w  (a2,d0.w), d4
    tst.w   d1
    bmi     .solid
    move.w  d1, d0
    lsl.w   #4, d0
    lea     BG_CELLS, a1
    adda.w  d0, a1                  ; its 4 quarters
    moveq   #7, d0                  ; + col x 2 sprites
    and.w   d2, d0
    lsl.w   #7, d0
    add.w   d0, d4
    move.w  d2, d0                  ; + row x 2 tiles
    andi.w  #$0078, d0
    lsr.w   #1, d0
    add.w   d0, d4
    moveq   #0, d5                  ; d5: the quarters with an overlay tile (bit q)
    move.w  d4, (a5)
    BG_QUARTER 0
    BG_QUARTER 1
    addi.w  #64, d4                 ; the next sprite: TR, BR
    move.w  d4, (a5)
    BG_QUARTER 2
    BG_QUARTER 3
    tst.w   d5
    bne.s   .ovl
    BG_CHAIN d0
    lea     SHIM_BG_OVLC, a0
    tst.b   (a0,d0.w)
    beq.s   .next                   ; no overlay sprite on its chain (every play cell)
.ovl:
    bsr     Bg_Ovl
.next:
    addq.w  #1, d7
    dbra    d6, .cell
.end:
    move.w  d7, SHIM_BG_TAIL        ; written (the tests: the cells' end)
    movem.l (sp)+, d1-d7/a0-a2/a5-a6
    rts
.solid:
    cmpi.w  #BG_LAYOUT_MARK, d1     ; (unsigned: a layout's mark, no column)
    bhs     .layout
    moveq   #15, d0                 ; + the chain sprite
    and.w   d2, d0
    lsl.w   #6, d0
    add.w   d0, d4
    move.w  d4, (a5)
    moveq   #0, d3                  ; colour 0: tile 0, transparent
    moveq   #0, d4
    tst.b   d1
    beq.s   .tiles
    move.w  #BG_SOLID_TILE, d3      ; the solid tile through PAL_SOLID (graphic colour
    move.w  #PAL_SOLID<<8, d4       ; BG_SOLID_COLOUR feeds its entry 1: gfx.inc)
.tiles:
    moveq   #BG_ROWS-1, d0
.tile:
    move.w  d3, (a6)
    move.w  d4, (a6)
    dbra    d0, .tile
    BG_CHAIN d0
    lea     SHIM_BG_OVLC, a0
    tst.b   (a0,d0.w)
    beq.s   .next
    lsl.w   #8, d0                  ; its overlay sprites freed: chain << 9 | column << 5
    add.w   d0, d0
    moveq   #15, d3
    and.w   d2, d3
    lsl.w   #5, d3
    or.w    d0, d3
    ori.w   #BG_SLOT_FREE, d3
    move.w  #BG_SLOT_COL, d4
    bsr     Bg_Free
    bra     .next
; .on: LAYOUT_ON's loop, as LAYOUT_OFF's but for the places and the floor, one line more (Bg_Heads'
; BG_HEADS_ON). A cell at tile row 2 x (row & 7) of its half chain's sprites, rows 8-15 on the bottom
; one; a column its two half chains' sprites, 16 tiles each
.on:
    cmp.w   SHIM_BG_HEAD, d7
    beq     .end
    moveq   #BG_CELL_ROOM+BG_HEADS_ON, d3
    tst.w   SHIM_BG_OVLN
    beq.s   .need_on
    moveq   #BG_CELL_OVL+BG_HEADS_ON, d3
.need_on:
    bsr     Text_Left
    cmp.w   d3, d0
    blt     .end
    moveq   #BG_RING_N-1, d0
    and.w   d7, d0
    add.w   d0, d0
    add.w   d0, d0
    lea     SHIM_BG_RING, a0
    move.w  (a0,d0.w), d1           ; cell.w
    move.w  2(a0,d0.w), d2          ; place.w
    move.w  d2, d0
    lsr.w   #6, d0
    andi.w  #6, d0
    lea     Bg_BaseOn, a2
    move.w  (a2,d0.w), d4
    tst.w   d1
    bmi  .solid_on
    move.w  d1, d0
    lsl.w   #4, d0
    lea     BG_CELLS, a1
    adda.w  d0, a1
    moveq   #7, d0                  ; + col x 2 sprites
    and.w   d2, d0
    lsl.w   #7, d0
    add.w   d0, d4
    move.w  d2, d0                  ; + (row & 7) x 2 tiles
    andi.w  #$0038, d0
    lsr.w   #1, d0
    add.w   d0, d4
    btst    #6, d2
    beq.s   .quarters_on
    addi.w  #64*BG_HALF_SPR, d4     ; the bottom half chain
.quarters_on:
    moveq   #0, d5
    move.w  d4, (a5)
    BG_QUARTER 0
    BG_QUARTER 1
    addi.w  #64, d4
    move.w  d4, (a5)
    BG_QUARTER 2
    BG_QUARTER 3
    tst.w   d5
    bne.s   .ovl_on
    BG_CHAIN d0
    lea     SHIM_BG_OVLC, a0
    tst.b   (a0,d0.w)
    beq.s   .next_on
.ovl_on:
    bsr     Bg_Ovl
.next_on:
    addq.w  #1, d7
    dbra    d6, .on
    bra     .end
.solid_on:
    cmpi.w  #BG_LAYOUT_MARK, d1
    bhs.s   .layout
    moveq   #15, d0
    and.w   d2, d0
    lsl.w   #6, d0
    add.w   d0, d4
    moveq   #0, d3
    moveq   #0, d5
    tst.b   d1
    beq.s   .halves
    move.w  #BG_SOLID_TILE, d3
    move.w  #PAL_SOLID<<8, d5
.halves:
    move.w  d4, (a5)                ; the top half chain's sprite,
    bsr.s   .column
    addi.w  #64*BG_HALF_SPR, d4     ; then the bottom one's
    move.w  d4, (a5)
    bsr.s   .column
    BG_CHAIN d0
    lea     SHIM_BG_OVLC, a0
    tst.b   (a0,d0.w)
    beq.s   .next_on
    lsl.w   #8, d0                  ; its overlay sprites freed, as above
    add.w   d0, d0
    moveq   #15, d3
    and.w   d2, d3
    lsl.w   #5, d3
    or.w    d0, d3
    ori.w   #BG_SLOT_FREE, d3
    move.w  #BG_SLOT_COL, d4
    bsr     Bg_Free
    bra.s   .next_on
.column:
    moveq   #BG_HALF_ROWS-1, d0
.tile_on:
    move.w  d3, (a6)
    move.w  d5, (a6)
    dbra    d0, .tile_on
    rts
; .layout: the mark Bg_Ask queued: everything before it is written, what follows is the new layout's.
; It ends this VBlank's cells (with too few lines left it waits: nothing passes it)
.layout:
    bsr     Text_Left
    cmpi.w  #BG_LAYOUT_ROOM, d0
    blt     .end
    bsr     Bg_Layout
    addq.w  #1, d7
    bra     .end
; Bg_Base: the chains' first SCB1 word by page << 1 | half: page 0 left, right, page 1 left, right
; (Bg_BaseOn: LAYOUT_ON's, their top half chain's)
Bg_Base:
    dc.w    64*BG_P0_SPR, 64*(BG_P0_SPR+16), 64*BG_P1_SPR, 64*(BG_P1_SPR+16)
Bg_BaseOn:
    dc.w    64*BG_P0_SPR_ON, 64*(BG_P0_SPR_ON+BG_CHAIN_ON), 64*BG_P1_SPR, 64*(BG_P1_SPR+BG_CHAIN_ON)

; ------------------------------------------------------------------------------
; Bg_Ask (the game's time: iocs.asm _VPAGE(0), both pages just turned off): the layout wanted, asked
; for in SHIM_BG_LAYOUT's high byte (its bit 0 alone: LAYOUT_NEW_BIT is Bg_Layout's and Bg_Heads', and
; stands while the pages of a change are still to draw), and a mark in the ring when the last asking was
; for the other. That one's mark may still be in the ring: this one goes behind it, and the last wins.
; Why there: the game turns the pages on again only after it has drawn both whole ($3960 .. $39F2 the
; play loop's entry, both halves of both pages, 512 cells; $1384 .. $13EC the name entry, _FILL and
; _WIPE; the title leaves them off until one of these), so no page picture is lost, and the mark goes through the
; ring in its turn: the cells before it into the old layout, those after it into the new.
; From the asking on, a list is built for the fewer objects of the two (Spr_Build: the word not 0;
; LAYOUT_MARK_BIT keeps it so when OFF is asked for with ON's mark still in the ring: that mark would
; put page 0's chains under a list of 256), and a play list squeezed exactly when bit 0 is set
; (view.asm View_Build). Keeps every register but d0. LAYOUT_ON for the setting (Task 2: KEEP_FULLVIEW,
; which the resume has made valid or its default).
; ------------------------------------------------------------------------------
BG_LAYOUT_MARK  EQU $C000                  ; cell.w: | the layout (BG_SOLID's bit 15 and bit 14)

Bg_Ask:
    moveq   #LAYOUT_OFF, d0
    ifd     GRP_autofire
    tst.b   SHIM_KEEP+KEEP_FULLVIEW
    beq.s   .setting
    moveq   #LAYOUT_ON, d0
.setting:
    endif
    tst.b   d0
    bne.s   .on
    bclr    #0, SHIM_BG_LAYOUT      ; (one instruction each: the VBlank changes the byte's bit 7)
    beq.s   .same
    bra.s   .mark
.on:
    bset    #0, SHIM_BG_LAYOUT
    bne.s   .same
.mark:
    bset    #LAYOUT_MARK_BIT, SHIM_BG_LAYOUT
    movem.l d1-d2/a0, -(sp)
    ori.w   #BG_LAYOUT_MARK, d0
    moveq   #0, d1
    bsr     Bg_Queue
    movem.l (sp)+, d1-d2/a0
.same:
    rts

; ------------------------------------------------------------------------------
; Bg_Layout (Bg_Flush, a mark's turn: d1 bit 0 the layout; the pages off since Bg_Ask; a5
; REG_VRAMADDR, a6 the data port): the sprites whose part differs between the layouts, 1-161, laid
; out for it, every one hidden -- the chains' SCB2 (full size), SCB3 (the heads height 0, the others
; sticky) and x, the overlay sprites' and LAYOUT_OFF's objects 98-161 height 0 -- and the overlay
; sprites all free (the pages are drawn whole after it: Bg_Flush takes them again). The chains' tiles
; are the cells' to come. The objects 162-353 and the text keep their numbers, words and picture; to
; LAYOUT_ON: a finished list of more than SPR_OBJ_MAX_ON (built before Bg_Ask) shows its front-most
; ones only, and the overlay sprites' second tile, shown when they are squeezed, is blank (they were
; chain sprites). Bg_Heads writes the heads again once the pages are drawn (LAYOUT_NEW_BIT).
; With a squeezed list in VRAM already (built after Bg_Ask, shown before the mark's turn) LAYOUT_ON's
; heads and overlay sprites are squeezed at once (Bg_Shrink: no Spr_Mode comes for the next list).
; Its cost (68000 timings): SCB2 161 x 18, SCB3 about 161 x 20, the overlay sprites 33 x 60, Bg_Shrink
; 900, the rest about 800: some 9,900 cycles, 12.9 lines. Its floor BG_LAYOUT_ROOM: 13, the line under
; way, the blank routine's 3, Bg_Heads' 3 and the cycle words' 6. Uses d0-d5/a0-a1.
; ------------------------------------------------------------------------------
BG_LAYOUT_ROOM  EQU 26

Bg_Layout:
    moveq   #1, d5
    and.w   d1, d5                          ; d5: the layout
    move.b  d5, SHIM_BG_LAYOUT+1
    bset    #LAYOUT_NEW_BIT, SHIM_BG_LAYOUT ; the heads hidden until the pages are drawn (Bg_Heads),
    bclr    #LAYOUT_MARK_BIT, SHIM_BG_LAYOUT ; which waits for any other mark of the ring too
    move.w  #1, 4(a5)
    move.w  #VRAM_SCB2+SPR_BG_FIRST, (a5)
    move.w  #SCB2_NORMAL, d1
    move.w  #SPR_OBJ_FIRST_ON-SPR_BG_FIRST-1, d0
.scb2:
    move.w  d1, (a6)
    dbra    d0, .scb2
    moveq   #0, d1
    moveq   #$40, d2
    move.w  #VRAM_SCB3+SPR_BG_FIRST, (a5)
    moveq   #2, d4                          ; page 1's chains of 16: 2, or 4 half chains
    lsl.w   d5, d4
    move.w  d4, d3
    bsr     .chains
    moveq   #SPR_BG_OVL_COUNT-1, d0
.ovl:
    move.w  d1, (a6)
    dbra    d0, .ovl
    move.w  d4, d3                          ; page 0's
    bsr     .chains
    tst.w   d5
    bne.s   .on
    moveq   #SPR_OBJ_FIRST_ON-SPR_OBJ_FIRST-1, d0
.obj:
    move.w  d1, (a6)                        ; LAYOUT_OFF's objects 98-161: hidden (no list shown
    dbra    d0, .obj                        ; has more than 192: SHIM_SPR_LOW is past them)
.heads:
    move.w  #BG_HALF_SPR, 4(a5)             ; the heads' x
    move.w  #BG_X<<7, d1
    move.w  #VRAM_SCB4+BG_P1_SPR, d2
    bsr     .x
    move.w  #VRAM_SCB4+BG_P0_SPR, d2
    lsl.w   #5, d5
    add.w   d5, d2                          ; (LAYOUT_ON: 32 on)
    if BG_P0_SPR_ON!=BG_P0_SPR+32
    fail "Bg_Layout: page 0's chains in the two layouts"
    endif
    bsr     .x
    move.w  #1, 4(a5)
    moveq   #0, d1
    lea     SHIM_BG_OVL, a0                 ; every overlay sprite free
    moveq   #SPR_BG_OVL_COUNT-1, d0
.free:
    move.w  d1, (a0)+
    dbra    d0, .free
    move.w  d1, SHIM_BG_OVLN
    move.l  d1, SHIM_BG_OVLC
    rts
.on:
    move.w  #64*SPR_BG_OVL_ON+2, d2         ; the overlay sprites' second tile
    moveq   #SPR_BG_OVL_COUNT-1, d0
.second:
    move.w  d2, (a5)
    addi.w  #64, d2
    move.w  d1, (a6)
    nop
    move.w  d1, (a6)
    dbra    d0, .second
    move.w  #SPR_OBJ_FIRST_ON, d0           ; the objects shown from 162 on at most
    cmp.w   SHIM_SPR_LOW, d0
    bls.s   .low
    move.w  d0, SHIM_SPR_LOW
.low:
    lea     SHIM_PUB, a0
    moveq   #PB_COUNT-1, d3
.list:
    cmpi.w  #SPR_OBJ_MAX_ON, PB_IMG+2(a0)   ; (MODE 2, 3: one run, the whole list, every phase;
    bls.s   .fits                           ; MODE 1 shows 128 at most)
    lea     PB_IMG(a0), a1
    moveq   #4-1, d0
.phase:
    move.l  #(SPR_CAP-SPR_OBJ_MAX_ON)<<16|SPR_OBJ_MAX_ON, (a1)+
    move.l  d1, (a1)+
    dbra    d0, .phase
.fits:
    lea     PB_SIZE(a0), a0
    dbra    d3, .list
    tst.b   SHIM_FULL
    beq     .heads
    move.w  #SCB2_FULL, d0
    bsr.s   Bg_Shrink
    bra     .heads
; .chains: d3 chains of 16: the head hidden (d1 0), 15 sticky (d2). .x: d4 heads' x (d1) from d2 on
.chains:
    subq.w  #1, d3
.chain:
    move.w  d1, (a6)
    moveq   #15-1, d0
.sticky:
    move.w  d2, (a6)
    dbra    d0, .sticky
    dbra    d3, .chain
    rts
.x:
    move.w  d2, (a5)
    move.w  d4, d0
    subq.w  #1, d0
.xs:
    move.w  d1, (a6)
    dbra    d0, .xs
    rts

; ------------------------------------------------------------------------------
; Bg_Shrink (Spr_Mode, Bg_Layout: d0 an SCB2 word; a5 REG_VRAMADDR, a6 the data port): LAYOUT_ON's eight
; heads (a sticky sprite takes its head's vertical shrink; its own horizontal $F is both words') and
; the overlay sprites, which lie between the pages' heads: 1, 17, 33, 49; 65-97 and 98; 114, 130, 146.
; LAYOUT_OFF's heads (1, 17, 66, 82) are among them, so its page is full size again too. 41 words, about
; 900 cycles. Uses d2 (the VRAM step left at 1).
; ------------------------------------------------------------------------------
    if (BG_HALF_SPR!=16)|(BG_P1_SPR+64!=SPR_BG_OVL_ON)|(SPR_BG_OVL_ON+SPR_BG_OVL_COUNT!=BG_P0_SPR_ON)
    fail "Bg_Shrink: LAYOUT_ON's sprite numbers"
    endif
    if (BG_P0_SPR<SPR_BG_OVL_ON)|(BG_P0_SPR+16>BG_P0_SPR_ON)
    fail "Bg_Shrink: LAYOUT_OFF's page 0 heads"
    endif

Bg_Shrink:
    move.w  #BG_HALF_SPR, 4(a5)
    move.w  #VRAM_SCB2+BG_P1_SPR, (a5)
    moveq   #4-1, d2
.page1:
    move.w  d0, (a6)
    dbra    d2, .page1
    move.w  #VRAM_SCB2+BG_P0_SPR_ON+BG_HALF_SPR, (a5)
    moveq   #3-1, d2
.page0:
    move.w  d0, (a6)
    dbra    d2, .page0
    move.w  #1, 4(a5)
    move.w  #VRAM_SCB2+SPR_BG_OVL_ON, (a5)
    moveq   #SPR_BG_OVL_COUNT+1-1, d2
.ovl:
    move.w  d0, (a6)
    dbra    d2, .ovl
    rts

; ------------------------------------------------------------------------------
; Bg_Free (Bg_Flush: d3 a key, d4 its mask; a5 REG_VRAMADDR, a6 the data port): every taken overlay
; sprite whose tile word & d4 is d3 freed and hidden (SCB3 0), SHIM_BG_OVLN and its chain's
; SHIM_BG_OVLC less one each. Uses d0-d1/a0-a2 (the VRAM step left at 1).
; ------------------------------------------------------------------------------
BG_SLOT_FREE    EQU $8000                  ; SHIM_BG_OVL word: bit 15 set while the sprite is taken
BG_SLOT_CELL    EQU $FFDE                  ; ... these bits: the chain, the cell's column and row
BG_SLOT_COL     EQU $FFE0                  ; ... these: the chain and the tile column

Bg_Free:
    move.w  #1, 4(a5)
    lea     VRAM_SCB3+SPR_BG_OVL_FIRST, a2  ; the overlay sprites' first SCB3 word, by the layout
    tst.b   SHIM_BG_LAYOUT+1
    beq.s   .first
    lea     VRAM_SCB3+SPR_BG_OVL_ON, a2
.first:
    lea     SHIM_BG_OVL, a0
    moveq   #SPR_BG_OVL_COUNT-1, d1
.slot:
    move.w  (a0)+, d0
    and.w   d4, d0
    cmp.w   d3, d0
    bne.s   .keep
    move.w  -2(a0), d0              ; its chain's count
    rol.w   #7, d0
    andi.w  #3, d0
    lea     SHIM_BG_OVLC, a1
    subq.b  #1, (a1,d0.w)
    clr.w   -2(a0)                  ; freed: hidden
    subq.w  #1, SHIM_BG_OVLN
    move.l  a0, d0
    subi.l  #SHIM_BG_OVL+2, d0
    lsr.w   #1, d0
    add.w   a2, d0
    move.w  d0, (a5)
    moveq   #0, d0
    move.w  d0, (a6)                ; (not clr: it reads the port first)
.keep:
    dbra    d1, .slot
    rts

; ------------------------------------------------------------------------------
; Bg_Ovl (Bg_Flush, the cell just written: d1 cell.w, d2 place.w, d5 its quarters with an overlay
; tile, bit q): the overlay sprites of the cell's tiles freed (hidden: Bg_Free, when its chain has
; any), then one taken for each flagged quarter, its BG_OVL tile (by key cell x 4 + quarter) in
; SCB1, x its column's in SCB4; its SCB3 is Bg_Heads' (after the blank routine, this VBlank). No
; sprite free: SHIM_BG_LOST + 1 (none measured; test_bg_overlay_bound's bound holds while the pages
; scroll together). Uses d0/d3-d4/a0-a2 (a5
; REG_VRAMADDR, a6 the data port: the address and step are set again by the caller per entry).
; ------------------------------------------------------------------------------
Bg_Ovl:
    move.w  d6, -(sp)               ; (Bg_Flush's count)
    ; the cell's tiles: chain << 9 | (col x 2) << 5 | row x 2
    BG_CHAIN d3
    move.w  d3, d6                  ; d6: the chain
    lsl.w   #8, d3
    add.w   d3, d3
    moveq   #7, d0
    and.w   d2, d0
    lsl.w   #6, d0                  ; (col x 2) << 5
    or.w    d0, d3
    move.w  d2, d0
    andi.w  #$0078, d0
    lsr.w   #2, d0                  ; row x 2
    or.w    d0, d3
    ori.w   #BG_SLOT_FREE, d3       ; d3: the cell's key in SHIM_BG_OVL (tile bits 5 and 0 clear)
    lea     SHIM_BG_OVLC, a0
    tst.b   (a0,d6.w)
    beq.s   .take                   ; none on its chain: nothing to free
    move.w  #BG_SLOT_CELL, d4
    move.w  d1, -(sp)
    bsr     Bg_Free
    move.w  (sp)+, d1
.take:
    moveq   #0, d4                  ; q
.q:
    btst    d4, d5
    beq     .nextq
    move.w  d1, d0                  ; the key: cell x 4 + q
    lsl.w   #2, d0
    or.w    d4, d0
    lea     BG_OVL, a1
    moveq   #BG_OVL_COUNT-1, d2
.find:
    cmp.w   (a1), d0
    beq.s   .found
    addq.l  #6, a1
    dbra    d2, .find
    bra     .nextq                  ; (none: mkgfx flags only the quarters BG_OVL lists)
.found:
    lea     SHIM_BG_OVL, a0
    moveq   #SPR_BG_OVL_COUNT-1, d2
.slot:
    tst.w   (a0)+
    beq.s   .got
    dbra    d2, .slot
    addq.w  #1, SHIM_BG_LOST        ; no sprite free (none measured)
    bra.s   .nextq
.got:
    move.w  d4, d0                  ; the tile: column + (q >> 1), row + (q & 1)
    lsr.w   #1, d0
    lsl.w   #5, d0
    or.w    d3, d0
    btst    #0, d4
    beq.s   .row
    addq.w  #1, d0
.row:
    move.w  d0, -2(a0)              ; taken
    addq.w  #1, SHIM_BG_OVLN
    lea     SHIM_BG_OVLC, a2
    addq.b  #1, (a2,d6.w)
    move.l  a0, d0                  ; its sprite number
    subi.l  #SHIM_BG_OVL+2, d0
    lsr.w   #1, d0
    addi.w  #SPR_BG_OVL_FIRST, d0
    tst.b   SHIM_BG_LAYOUT+1
    beq.s   .number
    addi.w  #SPR_BG_OVL_ON-SPR_BG_OVL_FIRST, d0
.number:
    move.w  d0, a2
    lsl.w   #6, d0
    move.w  #1, 4(a5)
    move.w  d0, (a5)                ; SCB1: the BG_OVL tile
    move.w  2(a1), (a6)
    move.w  4(a1), (a6)
    move.w  -2(a0), d0              ; SCB4: x 32 + 16 x the tile's column
    lsr.w   #5, d0
    andi.w  #15, d0
    lsl.w   #4, d0
    addi.w  #BG_X, d0
    lsl.w   #7, d0
    move.w  a2, d2
    addi.w  #VRAM_SCB4, d2
    move.w  d2, (a5)
    move.w  d0, (a6)
.nextq:
    addq.w  #1, d4
    cmpi.w  #4, d4
    blo     .q
    move.w  (sp)+, d6
    rts

; ------------------------------------------------------------------------------
; Bg_Heads (VBlank, after the blank routine set the shadow -- palette.asm Pal_Blank -- or, XSP off,
; from Shim_VBlank): the four heads' SCB3 and the taken overlay sprites' (the head's Y less 16 lines
; a tile row, height 1; 0 with the chain hidden) -- only with BG_HEADS_ROOM lines left before the
; display, BG_HEADS_OVL with overlay sprites taken (else the next VBlank's: Task 8 fix rounds 1, 2).
; All hidden in a flash's blank with FLASH_HIDE (Task 9: palette.asm Flash_Pre). Keeps every register.
; LAYOUT_ON (.on): the eight half chains' heads, a shown chain's two height 16, the bottom one's Y the
; top one's + 256 lines (tools/fullview.py head_y(scroll + view, half, False): the same picture); with a
; squeezed list in VRAM (SHIM_FULL, Task 3) .full: squeezed as its objects are (the SCB2 words are Spr_Mode's). From Text_Left's return about 730 cycles,
; .full about 960 (BG_FULLY 2 x 190): with the line under way 3 lines, one more than LAYOUT_OFF's 520 cycles
; need (BG_HEADS_ON). With all 33 overlay sprites taken .full's loop is 145 cycles each, 4,785, and its
; words' 280: about 6,100, 8 lines and the line under way: BG_HEADS_OVL + BG_HEADS_ON.
; ------------------------------------------------------------------------------
; BG_YWORD \1 (R13 / R17), \2: d-register = the page's head Y word: (496 + scroll + view) << 7
BG_YWORD macro
    move.w  \1, \2
    add.w   SHIM_BG_VIEW, \2
    addi.w  #SPR_Y_BASE, \2
    lsl.w   #7, \2
    endm
; BG_SHOW \1 (the shadow's X word, R12 / R16), \2 (_VPAGE's bit), \3 (the left chain's bit in d2)
BG_SHOW macro
    btst    #\2, SHIM_VPAGE+1
    beq.s   .\@off
    btst    #0, \1                  ; (bit 8: the word's high byte)
    beq.s   .\@left
    bset    #\3+1, d2
    bra.s   .\@off
.\@left:
    bset    #\3, d2
.\@off:
    endm
; BG_OVLY \1: chain \1's overlay Y word pushed (the page's Y word in \2 | height 1, or 0 hidden)
BG_OVLY macro
    moveq   #0, d4
    btst    #\1, d2
    beq.s   .\@h
    move.w  \2, d4
    addq.w  #1, d4
.\@h:
    move.w  d4, -(sp)
    endm
; BG_HEADW \1: the head of chain \1 (d2 bit \1: shown) from the Y word in \2
BG_HEADW macro
    move.w  \2, d4
    btst    #\1, d2
    beq.s   .\@hide
    ori.w   #BG_ROWS, d4
.\@hide:
    move.w  d4, (a6)
    endm
; BG_HEADON \1, \2, \3 (LAYOUT_ON): a half chain's head of chain \1 (d2 bit \1: shown) from the Y word in
; \2, height \3 when shown
BG_HEADON macro
    move.w  \2, d4
    btst    #\1, d2
    beq.s   .\@hide
    ori.w   #\3, d4
.\@hide:
    move.w  d4, (a6)
    endm
; BG_FULLY \1 (R13 / R17), \2, \3: d-registers = the page's top and bottom half chains' head Y words
; squeezed (tools/fullview.py head_y(scroll, half, True)): with p = the scroll mod 512, r = p mod 256,
; the squeezed page line on screen line 0 is pos = 224 x (p >> 8) + r - r >> 3 (000-lo.lo's shrink $DF
; drops each 8th line: 7 and 15 of 16), mod 448; the bottom half's top on the screen is 224 - pos, the
; top half's -pos (or 448 - pos from pos 224 on): Y = 496 - top. Uses d4.
BG_FULLY macro
    move.w  \1, \3
    andi.w  #$01FF, \3              ; p
    moveq   #0, d4
    move.b  \3, d4                  ; r
    move.w  d4, \2
    lsr.w   #3, \2
    sub.w   \2, d4                  ; r - r >> 3: the squeezed line in its half (0-224)
    btst    #8, \3
    beq.s   .\@pos
    addi.w  #224, d4                ; the bottom half's
    cmpi.w  #448, d4
    blo.s   .\@pos
    moveq   #0, d4                  ; (p 511: the squeeze's next line is the top half's line 0)
.\@pos:
    move.w  d4, \3
    addi.w  #496-224, \3            ; the bottom half: 496 - (224 - pos)
    lsl.w   #7, \3
    move.w  d4, \2
    addi.w  #496, \2                ; the top half: 496 + pos, ...
    cmpi.w  #224, d4
    blo.s   .\@y
    subi.w  #448, \2                ; ... or 496 - (448 - pos)
.\@y:
    lsl.w   #7, \2
    endm
BG_HEADS_ON     EQU 1                      ; the lines LAYOUT_ON's heads need more

Bg_Heads:
    movem.l d0-d5/a0/a5-a6, -(sp)
    moveq   #BG_HEADS_ROOM, d1      ; the lines it needs: more with overlay sprites taken
    tst.w   SHIM_BG_OVLN            ; (the tests take this read as Bg_Heads' start)
    beq.s   .room
    moveq   #BG_HEADS_OVL, d1
.room:
    tst.w   SHIM_BG_LAYOUT          ; 0: LAYOUT_OFF, nothing asked for, no change under way
    bne     .other
.off:
    bsr     Text_Left
    cmp.w   d1, d0
    blt     .done                   ; too late: the heads wait for the next VBlank
    BG_YWORD IOSH_E80022, d0        ; page 1 (chains 0, 1)
    BG_YWORD IOSH_E8001A, d1        ; page 0 (chains 2, 3)
    moveq   #0, d2
    BG_SHOW IOSH_E80020, 1, 0
    BG_SHOW IOSH_E80018, 0, 2
    btst    #1, SHIM_FLASH+1        ; (Plan 3 Task 9, palette.asm Flash_Pre's FLASH_HIDE: a lit flash
    beq.s   .shown                  ; over an all-black graphic buffer -- every page pixel the back:
    moveq   #0, d2                  ; the backdrop's -- the chains and their overlays hidden)
.shown:
    lea     REG_VRAMADDR, a5
    lea     2(a5), a6
    move.w  #16, 4(a5)
    move.w  #VRAM_SCB3+BG_P1_SPR, (a5)
    BG_HEADW 0, d0
    BG_HEADW 1, d0
    move.w  #VRAM_SCB3+BG_P0_SPR, (a5)
    BG_HEADW 2, d1
    BG_HEADW 3, d1
    tst.w   SHIM_BG_OVLN
    beq.s   .done
    ; the overlay sprites, all 33 in turn: a taken one its chain's Y word (height 1; 0 with the
    ; chain hidden) less 16 lines a tile row, a free one 0 -- the chains' words on the stack
    BG_OVLY 3, d1
    BG_OVLY 2, d1
    BG_OVLY 1, d0
    BG_OVLY 0, d0
    move.w  #1, 4(a5)
    move.w  #VRAM_SCB3+SPR_BG_OVL_FIRST, (a5)
.ovls:
    lea     SHIM_BG_OVL, a0
    moveq   #0, d3
    moveq   #SPR_BG_OVL_COUNT-1, d5
.ovl:
    move.w  (a0)+, d4
    bmi.s   .taken
    move.w  d3, (a6)                ; free: hidden
    dbra    d5, .ovl
    bra.s   .ovdone
.taken:
    move.w  d4, d0                  ; the chain: bits 10-9
    rol.w   #7, d0
    andi.w  #3, d0
    add.w   d0, d0
    move.w  (sp,d0.w), d1
    beq.s   .put                    ; its chain hidden: 0
    lsl.w   #8, d4                  ; - row x 16 lines: row << 11
    lsl.w   #3, d4
    sub.w   d4, d1
.put:
    move.w  d1, (a6)
    dbra    d5, .ovl
.ovdone:
    addq.l  #8, sp
.done:
    movem.l (sp)+, d0-d5/a0/a5-a6
    rts
; .other: a change just made (LAYOUT_NEW_BIT): the heads stay as Bg_Layout left them, hidden, until the
; pages are on and every cell queued before is written -- the game turns them on with up to a ring of
; cells still to come (the name entry: 3 frames), and what the chains hold until then are the other
; layout's tiles, out of place. (Without a change those frames show the page as it was, half drawn,
; as they always did.)
.other:
    btst    #LAYOUT_NEW_BIT, SHIM_BG_LAYOUT
    beq.s   .which
    tst.w   SHIM_VPAGE
    beq     .done
    move.w  SHIM_BG_HEAD, d0
    cmp.w   SHIM_BG_TAIL, d0
    bne     .done
    bclr    #LAYOUT_NEW_BIT, SHIM_BG_LAYOUT
.which:
    tst.b   SHIM_BG_LAYOUT+1
    beq     .off                    ; (LAYOUT_ON asked for, not in VRAM yet)
; LAYOUT_ON
    addq.w  #BG_HEADS_ON, d1
    bsr     Text_Left
    cmp.w   d1, d0
    blt     .done
    moveq   #0, d2
    BG_SHOW IOSH_E80020, 1, 0
    BG_SHOW IOSH_E80018, 0, 2
    btst    #1, SHIM_FLASH+1
    beq.s   .lit
    moveq   #0, d2
.lit:
    lea     REG_VRAMADDR, a5
    lea     2(a5), a6
    move.w  #BG_HALF_SPR, 4(a5)     ; a page's heads in turn: chain top, bottom, the next chain's
    tst.b   SHIM_FULL
    bne     .full
    BG_YWORD IOSH_E80022, d0        ; page 1
    BG_YWORD IOSH_E8001A, d1        ; page 0
    move.w  d0, d3                  ; the bottom half chains' Y words: 256 lines on
    eori.w  #$8000, d3
    move.w  d1, d5
    eori.w  #$8000, d5
    move.w  #VRAM_SCB3+BG_P1_SPR, (a5)
    BG_HEADON 0, d0, BG_HALF_ROWS
    BG_HEADON 0, d3, BG_HALF_ROWS
    BG_HEADON 1, d0, BG_HALF_ROWS
    BG_HEADON 1, d3, BG_HALF_ROWS
    move.w  #VRAM_SCB3+BG_P0_SPR_ON, (a5)
    BG_HEADON 2, d1, BG_HALF_ROWS
    BG_HEADON 2, d5, BG_HALF_ROWS
    BG_HEADON 3, d1, BG_HALF_ROWS
    BG_HEADON 3, d5, BG_HALF_ROWS
    tst.w   SHIM_BG_OVLN
    beq     .done
    BG_OVLY 3, d1
    BG_OVLY 2, d1
    BG_OVLY 1, d0
    BG_OVLY 0, d0
    move.w  #1, 4(a5)
    move.w  #VRAM_SCB3+SPR_BG_OVL_ON, (a5)
    bra     .ovls
; .full (the list in VRAM squeezed; its view is 0): the half chains squeezed, height BG_ROWS_FULL (14:
; 224 screen lines). An overlay sprite: its half chain's Y less 14 lines a row of it. The shrink drops
; lines 7 and 15 of every tile, whatever its row, so it shows the lines its base tile shows, and then two
; of its second tile, blank (Bg_Layout)
.full:
    BG_FULLY IOSH_E80022, d0, d3    ; page 1
    BG_FULLY IOSH_E8001A, d1, d5    ; page 0
    move.w  #VRAM_SCB3+BG_P1_SPR, (a5)
    BG_HEADON 0, d0, BG_ROWS_FULL
    BG_HEADON 0, d3, BG_ROWS_FULL
    BG_HEADON 1, d0, BG_ROWS_FULL
    BG_HEADON 1, d3, BG_ROWS_FULL
    move.w  #VRAM_SCB3+BG_P0_SPR_ON, (a5)
    BG_HEADON 2, d1, BG_ROWS_FULL
    BG_HEADON 2, d5, BG_ROWS_FULL
    BG_HEADON 3, d1, BG_ROWS_FULL
    BG_HEADON 3, d5, BG_ROWS_FULL
    tst.w   SHIM_BG_OVLN
    beq     .done
    BG_OVLY 3, d5                   ; the words by chain x 2 + half
    BG_OVLY 3, d1
    BG_OVLY 2, d5
    BG_OVLY 2, d1
    BG_OVLY 1, d3
    BG_OVLY 1, d0
    BG_OVLY 0, d3
    BG_OVLY 0, d0
    move.w  #1, 4(a5)
    move.w  #VRAM_SCB3+SPR_BG_OVL_ON, (a5)
    lea     SHIM_BG_OVL, a0
    moveq   #0, d3
    moveq   #SPR_BG_OVL_COUNT-1, d5
.fovl:
    move.w  (a0)+, d4
    bmi.s   .ftaken
    move.w  d3, (a6)                ; free: hidden
    dbra    d5, .fovl
    bra.s   .fdone
.ftaken:
    move.w  d4, d0                  ; the chain (bits 10-9) x 4
    rol.w   #7, d0
    andi.w  #3, d0
    add.w   d0, d0
    add.w   d0, d0
    btst    #4, d4                  ; + 2: tile rows 16-31, the bottom half chain
    beq.s   .ftop
    addq.w  #2, d0
.ftop:
    move.w  (sp,d0.w), d1
    beq.s   .fput                   ; its chain hidden: 0
    andi.w  #15, d4
    add.w   d4, d4
    sub.w   .frows(pc,d4.w), d1
.fput:
    move.w  d1, (a6)
    dbra    d5, .fovl
.fdone:
    lea     16(sp), sp
    bra     .done
.frows:                             ; a row's 14 screen lines, in SCB3's Y
ROWY set 0
    rept    BG_HALF_ROWS
    dc.w    ROWY
ROWY set ROWY+(BG_ROWS_FULL<<7)
    endr

; ------------------------------------------------------------------------------
; Spr_Line: d0.w = the LSPC's line counter now. Spr_Lines: d0.w = lines since the counter value
; d0 held (the counter wraps from $1FF to $0F8). Spr_Late: Z clear when the counter is on a line
; shown (the display has begun). All keep the other registers.
; ------------------------------------------------------------------------------
Spr_Line:
    move.w  REG_LSPCMODE, d0
    lsr.w   #7, d0
    rts

Spr_Lines:
    move.w  d1, -(sp)
    move.w  d0, d1
    bsr.s   Spr_Line
    sub.w   d1, d0
    bpl.s   .pos
    addi.w  #LSPC_LINES, d0
.pos:
    move.w  (sp)+, d1
    rts

Spr_Late:
    move.w  d0, -(sp)
    bsr.s   Spr_Line
    cmpi.w  #LSPC_LINE_SHOWN, d0
    blo.s   .early
    cmpi.w  #LSPC_LINE_VBL, d0
    bhs.s   .early
    move.w  (sp)+, d0
    andi.b  #$FB, ccr               ; Z clear: late
    rts
.early:
    move.w  (sp)+, d0
    ori.b   #$04, ccr               ; Z set
    rts

; ------------------------------------------------------------------------------
; Spr_Build (xsp_out): the open list SHIM_SPR_WORK -> the published buffer at a6. Uses every
; register but sp (the caller keeps what it needs).
;
; The walk goes through the priority chains (xsp.asm: $3F first, each in set order). Registers:
; d1/d2 x/y (pixels), d3 pt, d4 INFO, d5 XSP's cap left, d7 the total left, d0/d6 scratch; a1 the
; entry, a2 SPR_XTAB, a3 the arrays (tile words, from the top down), a4 the guard's rooms, a5
; the list's table of lines (SPR_YTAB; squeezed, SPR_YTAB_FULL: FULL VIEW Task 3), a0 its entries (the
; word before it), a6 the view. Each priority is walked once in set order, every
; sprite kept that has a place in its bands and the total, the others dropped and recorded for the
; list after (Spr_Drop, Spr_Record: Plan 3 Task 8; the same as walking it again from its beginning
; in set order, which Task 4 did); a priority that dropped some in the list before goes to Spr_Cut
; at once (those dropped then get their places first). The walk, twice:
; "fast" keeps sprites without looking at the bands while fewer are kept than any band holds (d7
; counts down from SPR_B_FREE: no band can fill, nothing is dropped); then Spr_Charge gives the
; kept ones their places and the "slow" walk checks every band (d7: the total left).
; A squeezed list has 64 places fewer than the option off's, and $3F-$3B alone can fill them: it keeps
; as many as the ship's priority has entries (SPR_SHIP_RES at most) out of the total until that priority
; (SPR_B_TOTAL below SPR_OBJ_MAX_ON; the priorities before it that find none left drop theirs in turns),
; and a cut there tries the ship, its first four at most, first (Ship_First).
; ------------------------------------------------------------------------------

; VIS: the sprite at y d2 on the screen's lines? d0 = (its field line less the view + 15) x 4 (the
; index in the list's table, a5, of a0 entries), else to \1. Counts it against XSP's cap first (d5;
; none left: to \2).
VIS macro
    subq.w  #1, d5
    bmi     \2
    move.w  d2, d0
    sub.w   \3, d0                  ; screen line + 16 (\3: the view)
    subq.w  #1, d0
    cmp.w   a0, d0
    bhs     \1                      ; above or below the 224 lines
    add.w   d0, d0
    add.w   d0, d0
    endm

; GUARD: a place in each band of the sprite at index d0 of the table at a5 (rooms: places left; a band
; with none goes below 0 and is put back), else to \1. Uses d6.
GUARD macro
    move.w  (a5,d0.w), d6           ; its first band's room (word offset); bit 15: three bands
    bmi.s   .\@three
    subq.w  #1, (a4,d6.w)
    bmi.s   .\@full1
    subq.w  #1, 2(a4,d6.w)
    bpl.s   .\@ok
    addq.w  #1, 2(a4,d6.w)
.\@full1:
    addq.w  #1, (a4,d6.w)
    bra     \1
.\@three:
    andi.w  #$7FFF, d6
    subq.w  #1, (a4,d6.w)
    bmi.s   .\@full1
    subq.w  #1, 2(a4,d6.w)
    bmi.s   .\@full2
    subq.w  #1, 4(a4,d6.w)
    bpl.s   .\@ok
    addq.w  #1, 4(a4,d6.w)
.\@full2:
    addq.w  #1, 2(a4,d6.w)
    bra.s   .\@full1
.\@ok:
    endm

; ATTR: d0 = the SCB1 attribute of INFO \1 (changed): palette = PAL_SPR_BASE + colour block
; (bits 11-8), + $20 with INFO bit 13 (player 2's: PAL_P2_BASE = PAL_SPR_BASE + $20, boot.asm),
; V/H flip (bits 15/14) -> bits 1/0
ATTR macro
    move.w  \1, d0
    andi.w  #$2F00, d0
    addi.w  #PAL_SPR_BASE<<8, d0
    rol.w   #2, \1
    andi.w  #3, \1
    or.w    \1, d0
    endm

; STORE1: a kept single sprite (pt d3, INFO d4; d0 its index in the table at a5). Uses d0/d6.
STORE1 macro
    addq.w  #SPR_TILE_BASE, d3
    move.w  d3, -(a3)
    move.w  2(a5,d0.w), 4*SPR_CAP(a3)
    move.w  d4, d6
    ATTR    d6
    move.w  d0, 2*SPR_CAP(a3)
    move.w  d1, d0
    add.w   d0, d0
    move.w  (a2,d0.w), 6*SPR_CAP(a3)
    endm

Spr_Build:
    PROF_MARK 2
    COST_START                      ; the cost measurement (test and profile builds)
    move.l  a6, -(sp)
    ; the header
    move.l  SHIM_XSP_OUTS, d0
    addq.l  #1, d0
    move.l  d0, PB_SEQ(a6)          ; this xsp_out's number (xsp.asm counts it after)
    move.w  SHIM_XSP_MODE, d0
    move.w  #SPR_CAP, d5            ; MODE 1: the first 384, 128 at a time ...
    move.w  #SPR_CAP, d7            ; ... (no total: the bands only)
    moveq   #1, d1
    cmpi.w  #1, d0
    beq.s   .mode
    move.w  #SPR_OBJ_MAX, d7
    tst.w   SHIM_BG_LAYOUT          ; LAYOUT_ON in VRAM or asked for: 192 objects at most
    beq.s   .most
    move.w  #SPR_OBJ_MAX_ON, d7
.most:
    moveq   #3, d1
    move.w  #$7FFF, d5              ; MODE 3 (and 4): all
    cmpi.w  #3, d0
    beq.s   .mode
    cmpi.w  #4, d0
    beq.s   .mode
    moveq   #2, d1
    move.w  #SPR_MODE2_CAP, d5      ; MODE 2 (the default): the first 256
.mode:
    move.w  d1, PB_MODE(a6)
    move.w  d5, SPR_B_CAP
    move.w  d7, SPR_B_TOTAL
    clr.w   SPR_B_DROP
    clr.w   SPR_B_SLOW
    clr.w   SPR_G_DROP
    ; the list before recorded drops in some priority? (latched now: this list's own records,
    ; written as its priorities are walked, must not hide the lower priorities' -- fix round 1)
    clr.w   SPR_B_ANYREC
    lea     SHIM_SPR_PREVSEQ, a0
    move.l  SHIM_XSP_OUTS, d0       ; (= this list's PB_SEQ - 1: the list before)
    moveq   #16-1, d1
.anyrec:
    cmp.l   (a0)+, d0
    dbeq    d1, .anyrec
    bne.s   .norec
    move.w  #1, SPR_B_ANYREC
.norec:
    ; a play list? (v1.10 Plan 3 Task 10: v1.10 has no xsp_wpoke; the graphic scroll comes with
    ; the list as xsp_out2's param, the block $5A3A shows with it -- and the play loop's $3D6A is
    ; xsp_out2's one caller, every other list is xsp_out's, param 0: test_play_list_is_xsp_out2's).
    ; PB_BG nonzero: a play list (the view follows the ship, view.asm; the last death's row 16)
    move.w  SHIM_XSP_W, d0
    add.w   d0, d0
    add.w   d0, d0
    lea     SHIM_XSP_PARAM, a0
    tst.l   (a0,d0.w)
    sne     d0
    andi.w  #1, d0
    move.w  d0, PB_BG(a6)
    ; the places a band has for objects and text: SPR_LINE_OBJ, less the overlay sprites' while
    ; the list's X scroll may show the pages' right halves (Task 8: the overlay tiles are there)
    moveq   #SPR_LINE_OBJ_OVL, d0
    tst.w   GV_BG_X                 ; the game's X scroll, as this list leaves it ...
    bne.s   .line
    btst    #0, IOSH_E80018         ; ... or the X scroll on the screen (page 0's R12, page 1's
    bne.s   .line                   ; R16: bit 8), while lists built before $D852 still show
    btst    #0, IOSH_E80020         ; (fix round 1)
    bne.s   .line
    move.w  #SPR_LINE_OBJ, d0
.line:
    move.w  d0, PB_LINE(a6)
    ; the list's view (view.asm: a play list's from the ship; the walk and the rooms use it)
    bsr     View_Build
    ; the guard's rooms (PB_TEXT)
    bsr     Spr_Rooms
    ; the open list's last run ends there
    lea     SHIM_SPR_WORK+4, a2
    move.w  SHIM_SPR_WORK, d0
    beq     .walk
    mulu    #SPR_SIZE, d0
    move.w  #-1, SPR_NEXT-SPR_SIZE(a2,d0.l)
.walk:
    PROF_MARK 3
    lea     SPR_XTAB, a2
    movea.l (sp), a3
    lea     SPR_YTAB, a5
    tst.b   PB_FULL(a3)             ; a squeezed list (View_Build): its lines' table
    beq.s   .lines
    lea     SPR_YTAB_FULL, a5
    cmpi.w  #SPR_OBJ_MAX_ON, SPR_B_TOTAL    ; (MODE 1: no total)
    bne.s   .lines
    move.w  SHIM_SPR_HEADS+4*SPR_SHIP_PRIO, d0      ; the ship's priority: its entries, 32 at most,
    bmi.s   .lines                  ; are kept out of the total
    moveq   #0, d1
.res_at:
    lea     SHIM_SPR_WORK+4, a1
    adda.w  d0, a1
.res:
    addq.w  #1, d1
    cmpi.w  #SPR_SHIP_RES, d1
    beq.s   .res_end
    move.w  SPR_NEXT(a1), d0
    bmi.s   .res_end
    bne.s   .res_at
    lea     SPR_SIZE(a1), a1
    bra.s   .res
.res_end:
    sub.w   d1, SPR_B_TOTAL
.lines:
    movea.w -2(a5), a0              ; its entries
    lea     PB_TILE+2*SPR_CAP(a3), a3       ; the arrays, from the top down
    lea     SHIM_SPR_ROOM, a4
    movea.w SHIM_VIEW_LAST, a6      ; the list's view (View_Build)
    move.l  sp, SPR_B_SP
    move.w  #$3F*4, SPR_B_BKT
    move.w  SPR_B_FREE, d7          ; the fast walk's budget
    bra     .f_bucket
.bucket_f:
    lea     SHIM_SPR_WORK+4, a1
    adda.w  d0, a1
    move.l  a3, SPR_G_A3            ; the priority's first slot (its candidates' numbers)
    bsr     Spr_Recorded
    beq     .f_direct
.f_entry:
    movem.w (a1), d1-d4             ; x, y, pt, INFO
    VIS     .f_next, .stop, a6
    subq.w  #1, d7
    bmi     .f_guard1
    STORE1
.f_next:
    move.w  SPR_NEXT(a1), d0
    beq     .f_follow
    bmi     .f_nextbucket
    lea     SHIM_SPR_WORK+4, a1
    adda.w  d0, a1
    bra     .f_entry
.f_follow:
    lea     SPR_SIZE(a1), a1
    bra     .f_entry
.f_nextbucket:
    subq.w  #4, SPR_B_BKT
    cmpi.w  #$10*4, SPR_B_BKT
    blo     .walked
.f_bucket:
    move.w  SPR_B_BKT, d0
    lea     SHIM_SPR_HEADS, a1
    move.w  (a1,d0.w), d0
    bmi     .f_nextbucket
    bra     .bucket_f
.f_guard1:
    bsr     Spr_Guard
    bra     .s_check1
.f_direct:                          ; dropped some in the list before: the slow walk, cut at once
    bsr     Spr_Guard
    bra     .cutnow
    ; --- the slow walk: every band checked ---
.s_bucket:
    move.w  SPR_B_BKT, d0
    lea     SHIM_SPR_HEADS, a1
    move.w  (a1,d0.w), d0
    bmi     .s_nextbucket
    cmpi.w  #4*SPR_SHIP_PRIO, SPR_B_BKT
    beq     .s_ship
.s_chain:
    lea     SHIM_SPR_WORK+4, a1
    adda.w  d0, a1
    move.l  a3, SPR_G_A3
    bsr     Spr_Recorded
    beq     .cutnow
.s_entry:
    movem.w (a1), d1-d4
    VIS     .s_next, .stop, a6
.s_check1:
    tst.w   d7
    beq     .s_drop1
    GUARD   .s_drop1
    subq.w  #1, d7
    STORE1
.s_next:
    move.w  SPR_NEXT(a1), d0
    beq     .s_follow
    bmi     .s_nextbucket
    lea     SHIM_SPR_WORK+4, a1
    adda.w  d0, a1
    bra     .s_entry
.s_follow:
    lea     SPR_SIZE(a1), a1
    bra     .s_entry
.s_drop1:
    bsr     Spr_Drop                ; no place (or the total kept): dropped
    bra     .s_next
.s_nextbucket:
    tst.w   SPR_G_DROP
    beq.s   .s_more
    bsr     Spr_Record              ; the priority dropped some: their record, for the list after
    clr.w   SPR_G_DROP
    tst.w   d7
    beq     .total                  ; the total is kept: the rest is dropped
.s_more:
    subq.w  #4, SPR_B_BKT
    cmpi.w  #$10*4, SPR_B_BKT
    bhs     .s_bucket
    bra     .walked
.cutnow:                            ; the list before dropped some of this priority
    PROF_MARK 5
    bsr     Spr_Cut
    movea.w -2(a5), a0              ; (its own use of a0 over)
    PROF_MARK 4
    clr.w   SPR_G_DROP              ; (recorded by Spr_Cut)
    tst.w   d5
    bmi     .walked                 ; XSP's cap reached in it
    tst.w   d7
    bne     .s_more                 ; on in the slow walk
.total:
    cmpi.w  #SPR_OBJ_MAX_ON, SPR_B_TOTAL    ; but for the ship's places: on to its priority
    blo     .s_more
    bset    #7, SPR_B_DROP          ; the total is kept: the rest is dropped
    bra     .walked
.s_ship:                            ; the ship's priority: the places kept for it
    move.w  #SPR_OBJ_MAX_ON, d1
    sub.w   SPR_B_TOTAL, d1
    bls     .s_chain
    add.w   d1, d7
    add.w   d1, SPR_B_TOTAL
    bra     .s_chain
.stop:                              ; XSP's cap reached: the walk ends here
    movea.l SPR_B_SP, sp
    tst.w   SPR_G_DROP
    beq.s   .walked
    bsr     Spr_Record              ; the priority it ends in dropped some
    clr.w   SPR_G_DROP
.walked:
    PROF_MARK 6
    movea.l (sp)+, a6
    lea     PB_TILE+2*SPR_CAP(a6), a0
    suba.l  a3, a0
    move.l  a0, d0
    lsr.w   #1, d0
    move.w  d0, PB_N(a6)
    move.w  SPR_B_CAP, d1
    tst.w   d5
    bpl.s   .req
    moveq   #0, d5
.req:
    sub.w   d5, d1
    move.w  d1, PB_REQ(a6)          ; sprites XSP's cap let through, as far as the walk went
    move.w  SPR_B_DROP, d1
    move.w  d1, PB_DROP(a6)
    andi.l  #$7FFF, d1
    add.l   d1, SHIM_SPR_DROPS
    bsr     Spr_Avail
    move.w  PB_N(a6), d0
    bsr     Spr_Images
    COST_END SHIM_SPR_BLINES
    ifd     SHIM_COST
    move.w  d0, PB_LINES(a6)
    endif
    rts

; ------------------------------------------------------------------------------
; Spr_Guard: the fast walk ends (it has kept SPR_B_FREE - d7 sprites; d7 below 0: all of them):
; the kept ones take their places in the rooms (none fills: no band holds fewer places than
; SPR_B_FREE), d7 = the total left. Spr_Charge: d1.w kept sprites from a3 take their places.
; Spr_Recorded: Z set when the priority SPR_B_BKT dropped some in the list before (its record in
; SHIM_SPR_PREV is this list's to use). All keep every register but d7 (Spr_Guard). An index worked
; out from an SCB3 word is the screen line's, so SPR_YTAB's whatever the list's table (Spr_Charge,
; Spr_Cut, CAND).
; ------------------------------------------------------------------------------
Spr_Guard:
    PROF_MARK 4
    move.w  #1, SPR_B_SLOW
    movem.l a0-a1, -(sp)            ; the rooms as before the list's first sprite (Spr_Avail,
    lea     SHIM_SPR_ROOM, a0       ; a cut back to a priority that began fast)
    lea     SHIM_SPR_ROOM0, a1
    rept    SPR_BANDS/2
    move.l  (a0)+, (a1)+
    endr
    movem.l (sp)+, a0-a1
    move.l  d1, -(sp)
    move.w  SPR_B_FREE, d1
    tst.w   d7
    bmi.s   .all
    sub.w   d7, d1
.all:
    bsr.s   Spr_Charge
    cmpi.w  #4*SPR_SHIP_PRIO, SPR_B_BKT
    bhi.s   .left
    cmpi.w  #SPR_OBJ_MAX_ON, SPR_B_TOTAL    ; at the ship's priority or past it: no place kept back
    bhs.s   .left
    move.w  #SPR_OBJ_MAX_ON, SPR_B_TOTAL
.left:
    move.w  SPR_B_TOTAL, d7
    sub.w   d1, d7
    move.l  (sp)+, d1
    rts

Spr_Charge:
    movem.l d0-d1/d6/a0/a5, -(sp)
    lea     SPR_YTAB, a5
    lea     4*SPR_CAP(a3), a0       ; their SCB3 words
    bra.s   .test
.kept:
    move.w  (a0)+, d0               ; (496 - line) << 7 | 1 = -(line + 16) << 7 | 1
    lsr.w   #7, d0
    neg.w   d0
    andi.w  #$1FF, d0               ; line + 16
    subq.w  #1, d0
    add.w   d0, d0
    add.w   d0, d0
    move.w  (a5,d0.w), d6
    bpl.s   .two
    andi.w  #$7FFF, d6
    subq.w  #1, 4(a4,d6.w)
.two:
    subq.w  #1, (a4,d6.w)
    subq.w  #1, 2(a4,d6.w)
.test:
    dbra    d1, .kept
    movem.l (sp)+, d0-d1/d6/a0/a5
    rts

Spr_Recorded:
    tst.w   SPR_B_ANYREC
    bne.s   .some
    andi.b  #$FB, ccr               ; Z clear: none
    rts
.some:
    movem.l d1-d2/a0, -(sp)
    move.w  SPR_B_BKT, d1
    subi.w  #$30*4, d1
    bcs.s   .none
    lea     SHIM_SPR_PREVSEQ, a0
    move.l  SHIM_XSP_OUTS, d2
    cmp.l   (a0,d1.w), d2
    bra.s   .out
.none:
    andi.b  #$FB, ccr               ; Z clear
.out:
    movem.l (sp)+, d1-d2/a0         ; (movem keeps the condition codes)
    rts

;------------------------------------------------------------------------------
; Spr_Drop: the walk drops a candidate of its priority (no place in one of its bands, or the total
; is kept): counted (SPR_G_DROP, SPR_B_DROP) and, in priorities $30-$3F, recorded for the list
; after by its number among the priority's candidates in set order (the kept so far, from
; SPR_G_A3, and the dropped so far) in SHIM_SPR_PREV, which its first drop clears. Spr_Record: the
; priority SPR_B_BKT dropped some: its record is this list's (SHIM_SPR_PREVSEQ). So a
; priority with no record from the list before is walked once in set order, keeping each sprite
; that has a place -- what Spr_Cut's walks give it without a record. Both keep every register.
; ------------------------------------------------------------------------------
Spr_Drop:
    movem.l d0-d1/a0, -(sp)
    move.l  SPR_G_A3, d0
    sub.l   a3, d0
    lsr.w   #1, d0                  ; kept so far in the priority
    add.w   SPR_G_DROP, d0          ; its number
    addq.w  #1, SPR_B_DROP
    addq.w  #1, SPR_G_DROP
    move.w  SPR_B_BKT, d1
    subi.w  #$30*4, d1
    bcs.s   .done                   ; no record below $30
    lsl.w   #SPR_PREV_SHIFT, d1     ; x SPR_PREV_BYTES / 4
    lea     SHIM_SPR_PREV, a0
    adda.w  d1, a0
    cmpi.w  #1, SPR_G_DROP
    bne.s   .set
    moveq   #SPR_PREV_BYTES/4-1, d1 ; the priority's first drop: its record empty
.clear:
    clr.l   (a0)+
    dbra    d1, .clear
    lea     -SPR_PREV_BYTES(a0), a0
.set:
    cmpi.w  #SPR_CAND_MAX, d0
    bhs.s   .done
    move.w  d0, d1
    lsr.w   #3, d1
    bset    d0, (a0,d1.w)
.done:
    movem.l (sp)+, d0-d1/a0
    rts

Spr_Record:
    movem.l d0-d1/a0, -(sp)
    move.w  SPR_B_BKT, d0
    subi.w  #$30*4, d0
    bcs.s   .done
    lea     SHIM_SPR_PREVSEQ, a0
    move.l  SHIM_XSP_OUTS, d1
    addq.l  #1, d1                  ; this list's PB_SEQ
    move.l  d1, (a0,d0.w)
.done:
    movem.l (sp)+, d0-d1/a0
    rts

; ------------------------------------------------------------------------------
; Spr_Cut: the priority SPR_B_BKT (x 4) the list before dropped some of (its record), as it
; begins (d5 XSP's cap left, d7 the total left, a3 and SPR_G_A3 the arrays, the rooms). Its
; candidates -- sprites on the screen's lines within XSP's cap -- are numbered c in set order.
; Walk 1 (Spr_PWalk) stores every candidate's words in the next slot of the arrays (c's at
; SPR_G_A3 - 2 - 2c: XSP's cap leaves room for all of them, MODE 1 and 2); walk 2 tries those the
; record holds, in set order (a place in every band, the total; each band found again from the
; slot's SCB3 word); walk 3 tries the others in set order and packs the kept in set order (the
; drawing order stays), recording the dropped for the list after. So while an overflow lasts
; the dropped take turns: one dropped now goes first next time (only a band that needs more than
; twice its places can drop one twice in a row). MODE 3 (no cap: the candidates may not fit the
; arrays) walks the priority three times instead (Spr_Cut3, the same result). Out: d5, d7, a3 and
; the rooms as after the priority; SPR_B_DROP counts its drops. Keeps a2 and a4-a6.
; ------------------------------------------------------------------------------
; SCB3_IDX: d0 = a slot's SCB3 word ((496 - line) << 7 | 1) -> its SPR_YTAB index (Spr_Charge's)
; (SCB3_LINE: the index / 4)
SCB3_LINE macro
    lsr.w   #7, d0
    neg.w   d0
    andi.w  #$1FF, d0
    subq.w  #1, d0
    endm
SCB3_IDX macro
    SCB3_LINE
    add.w   d0, d0
    add.w   d0, d0
    endm

    if SPR_CAP>SPR_CAND_MAX
    fail "Spr_Cut: a candidate past the bitmaps"
    endif
Spr_Cut:
    cmpi.w  #SPR_CAP, SPR_B_CAP
    bhi     Spr_Cut3                ; MODE 3: the three walks
    move.l  a6, -(sp)
    lea     SHIM_SPR_GWORK+SPR_PREV_BYTES, a6   ; kept bits before, dropped-before bits at 0
    lea     -SPR_PREV_BYTES(a6), a0
    moveq   #0, d0
    moveq   #2*SPR_PREV_BYTES/4-1, d1
.clear:
    move.l  d0, (a0)+               ; both bitmaps empty
    dbra    d1, .clear
    move.w  SPR_B_BKT, d0
    subi.w  #$30*4, d0
    bcs.s   .walk1                  ; no record below $30: set order alone
    lea     SHIM_SPR_PREVSEQ, a0
    move.l  SHIM_XSP_OUTS, d1       ; (= this list's PB_SEQ - 1: the list before)
    cmp.l   (a0,d0.w), d1
    bne.s   .walk1                  ; not written by the list before: none first
    lsl.w   #SPR_PREV_SHIFT, d0     ; x SPR_PREV_BYTES / 4
    lea     SHIM_SPR_PREV, a0
    adda.w  d0, a0
    movea.l a6, a1
    moveq   #SPR_PREV_BYTES/4-1, d1
.copy:
    move.l  (a0)+, (a1)+
    dbra    d1, .copy
.walk1:
    bsr     Ship_First
    bsr     Spr_PWalk               ; every candidate's words in its slot (no place taken yet)
    move.l  a5, d4                  ; (the indices below: from the SCB3 words)
    lea     SPR_YTAB, a5
    move.w  SPR_G_C, d3
    bsr     Ships_Keep
    ; walk 2: those the list before dropped, in set order: a place in each band and the total
    movea.l SPR_G_A3, a1
    lea     4*SPR_CAP(a1), a1       ; the slots' SCB3 words: candidate c's at -2 - 2c
    moveq   #0, d2                  ; c
    bra     .t2
.w2:
    tst.w   d7
    beq.s   .w3                     ; the total is kept
    move.w  d2, d1
    lsr.w   #3, d1
    btst    d2, (a6,d1.w)
    beq.s   .n2
    btst    d2, -SPR_PREV_BYTES(a6,d1.w)
    bne.s   .n2                     ; (Ships_Keep's: placed)
    move.w  d2, d0
    add.w   d0, d0
    neg.w   d0
    move.w  -2(a1,d0.w), d0
    SCB3_IDX
    GUARD   .n2
    subq.w  #1, d7
    bset    d2, -SPR_PREV_BYTES(a6,d1.w)    ; kept
.n2:
    addq.w  #1, d2
.t2:
    cmp.w   d3, d2
    blo     .w2
.w3:
    ; walk 3, in set order: the others a place in each band and the total; the kept packed (the
    ; drawing order stays), the dropped recorded in place of the record read (each bit read first)
    movea.l SPR_G_A3, a0            ; candidate c's slot (going down)
    movea.l a0, a1                  ; the next kept one's
    moveq   #0, d2                  ; c
    clr.w   SPR_G_DROP
    bra     .t3
.c3:
    subq.l  #2, a0
    move.w  d2, d1
    lsr.w   #3, d1
    btst    d2, (a6,d1.w)
    bne.s   .tried                  ; tried in walk 2
    tst.w   d7
    beq.s   .drop                   ; the total is kept
    move.w  4*SPR_CAP(a0), d0
    SCB3_IDX
    GUARD   .drop
    subq.w  #1, d7
    bra.s   .keep
.tried:
    btst    d2, -SPR_PREV_BYTES(a6,d1.w)
    beq.s   .drop
.keep:
    bclr    d2, (a6,d1.w)
    subq.l  #2, a1
    cmpa.l  a0, a1
    beq.s   .n3                     ; in its place
    move.w  (a0), (a1)
    move.w  2*SPR_CAP(a0), 2*SPR_CAP(a1)
    move.w  4*SPR_CAP(a0), 4*SPR_CAP(a1)
    move.w  6*SPR_CAP(a0), 6*SPR_CAP(a1)
    bra.s   .n3
.drop:
    bset    d2, (a6,d1.w)           ; dropped: first next time
    addq.w  #1, SPR_G_DROP
.n3:
    addq.w  #1, d2
.t3:
    cmp.w   d3, d2
    blo     .c3
    movea.l a1, a3
    ; the record's bits past the candidates: cleared
    move.w  d3, d1
    lsr.w   #3, d1
    moveq   #7, d0
    and.w   d3, d0
    moveq   #1, d2
    lsl.b   d0, d2
    subq.b  #1, d2
    and.b   d2, (a6,d1.w)
    bra.s   .ct
.cb:
    clr.b   (a6,d1.w)
.ct:
    addq.w  #1, d1
    cmpi.w  #SPR_PREV_BYTES, d1
    blo.s   .cb
    movea.l d4, a5
    move.w  SPR_G_DROP, d0
    add.w   d0, SPR_B_DROP
    bra     Cut_Record              ; the record, for the list after (Spr_Cut3's)

; Ship_First (Spr_Cut, Spr_Cut3; a6 = the dropped-before bits): in the ship's priority of a list in
; LAYOUT_ON its first four, the ship's two or four, are tried with those dropped before, in set order, so before any other:
; turns are for its shots
Ship_First:
    cmpi.w  #4*SPR_SHIP_PRIO, SPR_B_BKT
    bne.s   .end
    btst    #0, SHIM_BG_LAYOUT
    beq.s   .end
    ori.b   #(1<<SPR_SHIP_PIECES)-1, (a6)
.end:
    rts

; Ships_Keep (Spr_Cut, after its walk 1: d3 the candidates; a5 = SPR_YTAB, a6 = the dropped-before bits):
; in the ship's priority of a list in LAYOUT_ON every piece of either player's ship (by its tile, among the
; first SPR_SHIP_RES) takes its places before any other: with two players the second ship drawn comes after
; the first one's muzzle flashes, so past Ship_First's four. Marked kept, and tried (walk 3). Uses d0-d2/d6/a0,
; d7 less the kept.
Ships_Keep:
    cmpi.w  #4*SPR_SHIP_PRIO, SPR_B_BKT
    bne     .end
    btst    #0, SHIM_BG_LAYOUT
    beq     .end
    movea.l SPR_G_A3, a0            ; candidate c's slot (going down)
    moveq   #0, d2                  ; c
    bra.s   .t
.c:
    move.w  -(a0), d0
    subi.w  #SPR_TILE_BASE+SPR_SHIP_PT, d0
    cmpi.w  #SPR_SHIP_PTS, d0
    bhs.s   .n                      ; not a ship's
    tst.w   d7
    beq.s   .end                    ; the total is kept
    move.w  4*SPR_CAP(a0), d0
    SCB3_IDX
    GUARD   .n
    subq.w  #1, d7
    move.w  d2, d1
    lsr.w   #3, d1
    bset    d2, (a6,d1.w)
    bset    d2, -SPR_PREV_BYTES(a6,d1.w)
.n:
    addq.w  #1, d2
    cmpi.w  #SPR_SHIP_RES, d2
    bhs.s   .end
.t:
    cmp.w   d3, d2
    blo.s   .c
.end:
    rts

; CANDP: candidate SPR_G_C of Spr_PWalk (d0 its index in the table at a5): its words in its slot (\1:
; STORE1). Uses d0/d6.
CANDP macro
    addq.w  #1, SPR_G_C
    \1
    endm

; Spr_PWalk: walk 1 of Spr_Cut: the priority SPR_B_BKT from d5 of XSP's cap (d5 out: what is
; left); SPR_G_C: its candidates, each stored at -(a3) (SPR_G_A3 - 2 - 2c)
Spr_PWalk:
    movea.w -2(a5), a0
    clr.w   SPR_G_C
    move.w  SPR_B_BKT, d0
    lea     SHIM_SPR_HEADS, a1
    move.w  (a1,d0.w), d0
    bmi     .end
    lea     SHIM_SPR_WORK+4, a1
    adda.w  d0, a1
.entry:
    movem.w (a1), d1-d4
    VIS     .next, .end, SHIM_VIEW_LAST
    CANDP   STORE1
.next:
    move.w  SPR_NEXT(a1), d0
    beq.s   .follow
    bmi     .end
    lea     SHIM_SPR_WORK+4, a1
    adda.w  d0, a1
    bra     .entry
.follow:
    lea     SPR_SIZE(a1), a1
    bra     .entry
.end:
    rts

; ------------------------------------------------------------------------------
; Spr_Cut3: Spr_Cut in MODE 3: the priority SPR_B_BKT (x 4) as it began (d5 XSP's cap left, d7 the total left, a3,
; the rooms), when keeping all of it in set order would drop one. Its candidates -- sprites on
; the screen's lines within XSP's cap -- are numbered c in set order. Walk 1 tries those the
; list before dropped (SHIM_SPR_PREV of priorities $30-$3F, if written by that list), walk 2 the
; others, each in set order, a place in every band and the total, and marks the kept; walk 3
; stores the kept ones in set order (the drawing order stays) and records the dropped, for the
; next list. So while an overflow lasts the sprites dropped take turns: one dropped now goes
; first next time (only a band that needs more than twice its places can drop one twice in a
; row). Out: d5, d7, a3 and the rooms as after the priority; SPR_B_DROP counts its drops. Keeps
; a2 and a4-a6.
; ------------------------------------------------------------------------------
Spr_Cut3:
    move.l  a6, -(sp)
    move.w  d5, SPR_G_CAP
    lea     SHIM_SPR_GWORK+SPR_PREV_BYTES, a6   ; kept bits before, dropped-before bits at 0
    lea     -SPR_PREV_BYTES(a6), a0
    moveq   #0, d0
    moveq   #2*SPR_PREV_BYTES/4-1, d1
.clear:
    move.l  d0, (a0)+               ; both bitmaps empty
    dbra    d1, .clear
    move.w  SPR_B_BKT, d0
    subi.w  #$30*4, d0
    bcs.s   .walk1                  ; no record below $30: set order alone
    lea     SHIM_SPR_PREVSEQ, a0
    move.l  SHIM_XSP_OUTS, d1       ; (= this list's PB_SEQ - 1: the list before)
    cmp.l   (a0,d0.w), d1
    bne.s   .walk1                  ; not written by the list before: none first
    lsl.w   #SPR_PREV_SHIFT, d0     ; x SPR_PREV_BYTES / 4
    lea     SHIM_SPR_PREV, a0
    adda.w  d0, a0
    movea.l a6, a1
    moveq   #SPR_PREV_BYTES/4-1, d1
.copy:
    move.l  (a0)+, (a1)+
    dbra    d1, .copy
.walk1:
    bsr     Ship_First
    move.w  #1, SPR_G_PASS          ; numbers the candidates, tries those dropped before
    bsr     Spr_GWalk
    bsr     Spr_GRest               ; tries the others
    movea.l a6, a0                  ; the drops, written by walk 3
    moveq   #0, d0
    moveq   #SPR_PREV_BYTES/4-1, d1
.clear2:
    move.l  d0, (a0)+
    dbra    d1, .clear2
    clr.w   SPR_G_DROP
    move.w  #3, SPR_G_PASS
    bsr     Spr_GWalk
    move.w  SPR_G_DROP, d0
    add.w   d0, SPR_B_DROP
; Cut_Record (Spr_Cut, Spr_Cut3; a6 = the drops' bitmap, the caller's a6 on the stack): the
; record, for the list after (none when nothing was dropped)
Cut_Record:
    move.w  SPR_B_BKT, d0
    subi.w  #$30*4, d0
    bcs.s   .done
    lea     SHIM_SPR_PREVSEQ, a0
    moveq   #0, d1
    tst.w   SPR_G_DROP
    beq.s   .stamp
    move.l  SHIM_XSP_OUTS, d1
    addq.l  #1, d1                  ; this list's PB_SEQ
.stamp:
    move.l  d1, (a0,d0.w)
    lsl.w   #SPR_PREV_SHIFT, d0
    lea     SHIM_SPR_PREV, a1
    adda.w  d0, a1
    movea.l a6, a0
    moveq   #SPR_PREV_BYTES/4-1, d1
.save:
    move.l  (a0)+, (a1)+
    dbra    d1, .save
.done:
    movea.l (sp)+, a6
    rts

; GVIS: VIS for Spr_GWalk (the list's view, SHIM_VIEW_LAST; XSP's cap: the walk ends)
GVIS macro
    VIS     \1, .end, SHIM_VIEW_LAST
    endm

; Spr_GWalk: one walk of the priority SPR_B_BKT for Spr_Cut (SPR_G_PASS), from SPR_G_CAP of
; XSP's cap (d5 out: what is left). Candidates go to Spr_GSingle.
Spr_GWalk:
    movea.w -2(a5), a0
    move.w  SPR_G_CAP, d5
    clr.w   SPR_G_C
    move.w  SPR_B_BKT, d0
    lea     SHIM_SPR_HEADS, a1
    move.w  (a1,d0.w), d0
    bmi     .end
    lea     SHIM_SPR_WORK+4, a1
    adda.w  d0, a1
.entry:
    movem.w (a1), d1-d4
    GVIS    .next
    bsr     Spr_GSingle
.next:
    move.w  SPR_NEXT(a1), d0
    beq.s   .follow
    bmi     .end
    lea     SHIM_SPR_WORK+4, a1
    adda.w  d0, a1
    bra     .entry
.follow:
    lea     SPR_SIZE(a1), a1
    bra     .entry
.end:
    rts

; CAND: candidate number SPR_G_C (d0 its index in the table at a5) in walk SPR_G_PASS: walks 1 and 2
; try to keep it (walk 1 those dropped before, walk 2 the others: a place in each band, the
; total), walk 3 stores the kept (\1: STORE1) and marks the dropped. Uses d0/d6.
CAND macro
    move.w  SPR_G_C, d6
    addq.w  #1, SPR_G_C
    cmpi.w  #SPR_CAND_MAX, d6
    bhs     .over                   ; past the bitmaps: never kept
    move.w  d0, -(sp)
    cmpi.w  #3, SPR_G_PASS
    beq.s   .w3
    move.w  2(a5,d0.w), d0          ; walk 1: its SPR_YTAB index / 4, for Spr_GRest, from its
    SCB3_LINE                       ; SCB3 word (a byte: SPR_YTAB_FULL's own index may not be)
    lea     SHIM_SPR_CIDX, a3
    move.b  d0, (a3,d6.w)
    movea.l SPR_G_A3, a3            ; (walk 1 stores nothing: a3 is the priority's start)
.w3:
    move.w  d6, d0
    lsr.w   #3, d0
    cmpi.w  #2, SPR_G_PASS
    bhi     .walk3
    btst    d6, (a6,d0.w)           ; walk 1: dropped before?
    beq.s   .no
.try:
    move.w  (sp)+, d0
    tst.w   d7
    beq     .done                   ; the total is kept
    GUARD   .done
    subq.w  #1, d7
    move.w  SPR_G_C, d6
    subq.w  #1, d6
    move.w  d6, d0
    lsr.w   #3, d0
    bset    d6, -SPR_PREV_BYTES(a6,d0.w)    ; kept
    bra     .done
.no:
    addq.l  #2, sp
    bra     .done
.walk3:
    btst    d6, -SPR_PREV_BYTES(a6,d0.w)
    bne.s   .keep
    bset    d6, (a6,d0.w)           ; dropped: first next time
    addq.l  #2, sp
    addq.w  #1, SPR_G_DROP
    bra     .done
.over:
    cmpi.w  #3, SPR_G_PASS
    bne     .done
    addq.w  #1, SPR_G_DROP
    bra     .done
.keep:
    move.w  (sp)+, d0
    \1
    endm

Spr_GSingle:
    CAND    STORE1
.done:
    rts

; Spr_GRest: walk 2 of Spr_Cut without a walk: the candidates walk 1 numbered (SPR_G_C of them,
; their band indices in SHIM_SPR_CIDX) not dropped before, in set order: a place in each band,
; the total; kept: marked
Spr_GRest:
    move.w  SPR_G_C, d3
    cmpi.w  #SPR_CAND_MAX, d3
    bls.s   .n
    move.w  #SPR_CAND_MAX, d3
.n:
    moveq   #0, d2                  ; c
    move.l  a5, -(sp)
    lea     SPR_YTAB, a5
    lea     SHIM_SPR_CIDX, a1
    bra.s   .test
.c:
    tst.w   d7
    beq.s   .end                    ; the total is kept
    move.w  d2, d1
    lsr.w   #3, d1
    btst    d2, (a6,d1.w)
    bne.s   .next                   ; tried in walk 1
    moveq   #0, d0
    move.b  (a1,d2.w), d0
    add.w   d0, d0
    add.w   d0, d0
    GUARD   .next
    subq.w  #1, d7
    bset    d2, -SPR_PREV_BYTES(a6,d1.w)    ; kept
.next:
    addq.w  #1, d2
.test:
    cmp.w   d3, d2
    blo.s   .c
.end:
    movea.l (sp)+, a5
    rts

; ------------------------------------------------------------------------------
; Spr_Avail: PB_AVAIL of the buffer at a6 (as built): per text row (14: field lines 112-127,
; 16: 128-143, at the list's view) the places left for text sprites: PB_LINE less the most
; objects on one of its bands (the rooms before the list less after). A squeezed list (FULL VIEW Task 5):
; its two rows, lines 98-127, meet on lines 112-113, so both bytes are the fewest places of the two, one
; count for all the text sprites (text.asm Text_Flush). Uses d0-d3/a0-a1.
; ------------------------------------------------------------------------------
Spr_Avail:
    tst.w   SPR_B_SLOW              ; the fast walk never ended (the rooms are not charged):
    bne.s   .charged                ; no band holds more than the sprites kept (all of them
    move.w  PB_LINE(a6), d0         ; fewer than SPR_B_FREE)
    sub.w   PB_N(a6), d0
    move.b  d0, PB_AVAIL(a6)
    move.b  d0, PB_AVAIL+1(a6)
    rts
.charged:
    lea     SHIM_SPR_ROOM0, a0
    lea     SHIM_SPR_ROOM, a1
    tst.b   PB_FULL(a6)
    bne.s   .full
    move.w  #TEXT_SPR_LINE_TOP+16, d0
    sub.w   PB_VIEW(a6), d0
    bsr.s   .row
    move.b  d3, PB_AVAIL(a6)
    move.w  #TEXT_SPR_LINE_TOP+16+16, d0
    sub.w   PB_VIEW(a6), d0
    bsr.s   .row
    move.b  d3, PB_AVAIL+1(a6)
    rts
.full:
    move.w  #TEXT_FULL_TOP+16, d0
    move.w  #TEXT_FULL_END-1+16, d1
    bsr.s   .lines
    move.b  d3, PB_AVAIL(a6)
    move.b  d3, PB_AVAIL+1(a6)
    rts
; d0 = the row's first screen line + 16 -> d3 = its places (.lines: d1 the last line + 16)
.row:
    move.w  d0, d1
    addi.w  #15, d1
.lines:
    lsr.w   #3, d0
    lsr.w   #3, d1
    add.w   d0, d0
    add.w   d1, d1
    move.w  PB_LINE(a6), d3
.band:
    move.w  (a0,d0.w), d2
    sub.w   (a1,d0.w), d2           ; objects on the band
    neg.w   d2
    add.w   PB_LINE(a6), d2
    cmp.w   d2, d3
    bls.s   .most
    move.w  d2, d3
.most:
    addq.w  #2, d0
    cmp.w   d1, d0
    bls.s   .band
    rts

; SPR_XTAB: per x (pixels from the X68000's sprite origin, 0-$10F) the SCB4 word: screen x =
; x - 16 + 32
SPR_XTAB:
XP      set     0
    rept    $110
    dc.w    ((XP+32-16)&$1FF)<<7
XP      set     XP+1
    endr

; SPR_YTAB: per screen line + 15 (0-238: lines -15 to 223), the sprite's first 8-line band (the
; word offset of its room: SHIM_SPR_ROOM has 2 bands above the screen) | $8000 when it touches
; three (not on an 8-line boundary), and its SCB3 word. The word before a table: its entries
SPR_YLINE macro                     ; \1: the screen line + 16
    dc.w    (((\1)>>3)*2)|((((\1)&7)!=0)<<15), ((-(\1))&$1FF)<<7|1
    endm
    dc.w    239
SPR_YTAB:
YL      set     -15
    rept    239
    SPR_YLINE YL+16
YL      set     YL+1
    endr

; SPR_YTAB_FULL: the same per field line + 15 of a squeezed list (0-269: lines -15 to 254; 255 is a
; line the shrink drops): the words of the screen line tools/fullview.py squeeze gives it, line - line
; >> 3 (its 16 lines still take their places: two are the blank second tile's)
SPR_YFULL       EQU 270
    dc.w    SPR_YFULL
SPR_YTAB_FULL:
YL      set     1                          ; the field line + 16
    rept    SPR_YFULL
    SPR_YLINE YL-(YL>>3)+2
YL      set     YL+1
    endr

; ------------------------------------------------------------------------------
; Spr_Rooms: the guard's rooms for the list being built (a6 = its buffer, PB_LINE set: PB_TEXT,
; SPR_B_FREE), at its view (SHIM_VIEW_LAST). Every 8-line
; band of the screen: PB_LINE, less the text sprites of the text row it touches (most of
; the two if both); the 2 bands above and 4 below the screen never fill. A row's text sprites:
; those shown now (SHIM_TEXT_SPR_MASK) or whose cell holds a glyph in the text model (shown
; once Text_Flush draws it; the rule is text.asm's); row 16 all ten during the last ship's
; death (GAME OVER follows with no new list: Task 7). A squeezed list (PB_FULL; FULL VIEW Task 5): the two rows
; are lines 98-113 and 112-127, and lines 112-113 hold both: every band of the two keeps the places of both
; rows' text sprites together (one row is all that shows at a time in the game: nothing lost). Uses d0-d4/a0-a1.
; ------------------------------------------------------------------------------
Spr_Rooms:
    moveq   #0, d2                  ; row 14's
    moveq   #0, d3                  ; row 16's
    move.l  SHIM_TEXT_SPR_MASK, d1
    bne.s   .cells
    ; none shown: a glyph in the text model? Not while no cell of the two rows holds a character
    ; (SHIM_TEXT_USED, row 14's columns 8-24 and row 16's 11-20: the play screen's usual case)
    lea     SHIM_TEXT_USED+4*8, a0
    moveq   #0, d0
    moveq   #24-8, d4
.used:
    or.l    (a0)+, d0
    dbra    d4, .used
    andi.l  #(1<<14)|(1<<16), d0
    beq.s   .counted
.cells:
    lea     TEXT_SPR_CELLS, a0
    lea     SHIM_TEXT, a1
    moveq   #0, d4                  ; k
.k:
    btst    d4, d1
    bne.s   .shown
    move.w  (a0), d0                ; its cell
    move.b  (a1,d0.w), d0
    ble.s   .next                   ; 0 or $80 and up: no glyph
    cmpi.b  #' ', d0
    beq.s   .next
.shown:
    cmpi.w  #17, d4                 ; k 0-16: row 14, 17-26: row 16
    bhs.s   .r16
    addq.w  #1, d2
    bra.s   .next
.r16:
    addq.w  #1, d3
.next:
    lea     TSC_SIZE(a0), a0
    addq.w  #1, d4
    cmpi.w  #TEXT_SPR_COUNT, d4
    blo.s   .k
.counted:
    ; the last ship's death (a play list, no life left, the death timer running): row 16 keeps its
    ; places for GAME OVER, which the game over loop prints with no new list (the list it shows
    ; is the last one built here: Task 7's static screens); two players, only when no player is
    ; left after it (coop.asm Coop_NoneLeft: P1 out keeps lives 0 and its death timer at $5C).
    ; Hook group presentation's (the game's lives and death timer: game.inc GV_*); off, row 16
    ; keeps only the places its cells take
    ifd     GRP_presentation
    tst.w   PB_BG(a6)
    beq.s   .text
    tst.w   GV_LIVES
    bne.s   .text
    tst.w   GV_DEATH_TIMER
    beq.s   .text
    ifd     GRP_coop
    jsr     Coop_NoneLeft
    bne.s   .text
    endif
    moveq   #TEXT_SPR_COUNT-17, d3
    endif
.text:
    move.b  d2, PB_TEXT(a6)
    move.b  d3, PB_TEXT+1(a6)
    tst.b   PB_FULL(a6)
    beq.s   .rows
    add.w   d3, d2                  ; squeezed: both rows' on each
    move.w  d2, d3
.rows:
    move.w  d2, d0                  ; the fewest places a band has: SPR_LINE_OBJ less the
    cmp.w   d3, d0                  ; larger row's text sprites
    bhs.s   .max
    move.w  d3, d0
.max:
    neg.w   d0
    add.w   PB_LINE(a6), d0
    move.w  d0, SPR_B_FREE
    lea     SHIM_SPR_ROOM, a0
    move.w  #$7FFF, d0
    move.w  d0, (a0)+
    move.w  d0, (a0)+
    moveq   #SPR_BANDS-6-1, d1
    move.w  PB_LINE(a6), d4
.on:
    move.w  d4, (a0)+
    dbra    d1, .on
    move.w  d0, (a0)+
    move.w  d0, (a0)+
    move.w  d0, (a0)+
    move.w  d0, (a0)+
    move.w  SHIM_VIEW_LAST, d4      ; the list's view (View_Build)
    tst.b   PB_FULL(a6)
    beq.s   .normal
    move.w  #TEXT_FULL_TOP+16, d0
    move.w  d2, d1
    bsr.s   .row
    move.w  #TEXT_FULL_END-16+16, d0
    move.w  d3, d1
    bra.s   .row
.normal:
    move.w  #TEXT_SPR_LINE_TOP+16, d0       ; row 14's first line + 16 on the screen
    sub.w   d4, d0
    move.w  d2, d1
    bsr.s   .row
    move.w  #TEXT_SPR_LINE_TOP+16+16, d0    ; row 16's
    sub.w   d4, d0
    move.w  d3, d1
    bsr.s   .row
    rts
; .row: d0 = the row's first screen line + 16, d1 = its text sprites: each band of its 16 lines
; gets at most PB_LINE - d1 (rows lie inside the screen: field lines 112-143, view 0-32)
.row:
    tst.w   d1
    beq.s   .rdone
    neg.w   d1
    add.w   PB_LINE(a6), d1
    move.w  d0, d2
    addi.w  #15, d2
    lsr.w   #3, d0
    lsr.w   #3, d2
    add.w   d0, d0
    add.w   d2, d2
    lea     SHIM_SPR_ROOM, a1
.rb:
    cmp.w   (a1,d0.w), d1
    bhs.s   .keep
    move.w  d1, (a1,d0.w)
.keep:
    addq.w  #2, d0
    cmp.w   d2, d0
    bls.s   .rb
.rdone:
    rts

; ------------------------------------------------------------------------------
; Spr_Images: PB_IMG of the buffer at a6 for d0.w = n sprites kept. The arrays hold the i-th of
; the drawing order (0 = the front-most) at index SPR_CAP - 1 - i: the order's [a, b) is the run
; (SPR_CAP - b, b - a). Uses d0-d4/a0.
; ------------------------------------------------------------------------------
Spr_Images:
    lea     PB_IMG(a6), a0
    cmpi.w  #1, PB_MODE(a6)
    bne     .all
    cmpi.w  #128, d0
    bls     .all
    move.w  #SPR_CAP-128, d1        ; odd VBlanks: the first 128
    move.w  d1, 8(a0)
    move.w  #128, 10(a0)
    clr.l   12(a0)
    move.w  d1, 24(a0)
    move.w  #128, 26(a0)
    clr.l   28(a0)
    cmpi.w  #256, d0
    bhi.s   .over
    ; even VBlanks: [128, n) then [0, 256 - n)
    move.w  #SPR_CAP, d1
    sub.w   d0, d1
    move.w  d1, (a0)
    move.w  d0, d2
    subi.w  #128, d2
    move.w  d2, 2(a0)
    move.w  #256, d3
    sub.w   d0, d3                  ; 256 - n
    move.w  #SPR_CAP, d4
    sub.w   d3, d4
    move.w  d4, 4(a0)
    move.w  d3, 6(a0)
    move.l  (a0), 16(a0)
    move.l  4(a0), 20(a0)
    rts
.over:
    ; & 3 = 0: [256, n) then [128, 512 - n); & 3 = 2: [128, 256)
    move.w  #SPR_CAP, d1
    sub.w   d0, d1
    move.w  d1, (a0)
    move.w  d0, d2
    subi.w  #256, d2
    move.w  d2, 2(a0)
    move.w  #SPR_CAP-512, d3
    add.w   d0, d3                  ; SPR_CAP - (512 - n)
    move.w  d3, 4(a0)
    move.w  #384, d4
    sub.w   d0, d4                  ; (512 - n) - 128
    move.w  d4, 6(a0)
    move.w  #SPR_CAP-256, 16(a0)
    move.w  #128, 18(a0)
    clr.l   20(a0)
    rts
.all:
    move.w  #SPR_CAP, d1
    sub.w   d0, d1
    moveq   #4-1, d2
.phase:
    move.w  d1, (a0)+
    move.w  d0, (a0)+
    clr.l   (a0)+
    dbra    d2, .phase
    rts

; ------------------------------------------------------------------------------
; Spr_Upload (VBlank, before Text_Flush): the buffer on display (SHIM_XSP_D), the image of this
; VBlank's phase, into VRAM unless that is what the last upload drew, or the buffer no longer holds
; the list shown (a later list is built in it: VRAM keeps what it holds); the list's view taken
; for the background (SHIM_BG_VIEW; the heads are Bg_Heads', after the blank routine) and the text
; (SHIM_VIEW: Text_Flush), and its mode (PB_FULL -> SHIM_FULL: FULL VIEW Task 3): the VBlank that puts a
; list of the other mode into VRAM writes the objects' and the background's SCB2 before it (Spr_Mode). In LAYOUT_ON every list
; has SPR_OBJ_MAX_ON objects at most, and only there is one squeezed: 162-353 are all the objects that change.
; Keeps every register.
; ------------------------------------------------------------------------------
Spr_Upload:
    cmpi.l  #SPR_ON_MAGIC, SHIM_SPR_ON
    bne     .off
    movem.l d0-d3/a0-a2/a5-a6, -(sp)
    COST_START
    move.w  SHIM_XSP_D, d0          ; the list on display: its buffer (xsp.asm)
    add.w   d0, d0
    add.w   d0, d0
    lea     SHIM_XSP_BUF, a1
    movea.l (a1,d0.w), a1
    ; the buffer must hold the list shown, number OUTS - ((W - 1 - D) mod 3) (xsp.asm counts OUTS
    ; with W). While W = D + 2 the list being built takes the buffer of the list shown; under
    ; xsp_vwait(n > 1) a blank may keep that list on display: VRAM keeps what it holds (fix round 1:
    ; drawing it again showed the half-built list; the list two on is drawn in its turn)
    move.w  SHIM_XSP_W, d2
    subq.w  #1, d2
    sub.w   SHIM_XSP_D, d2
    bpl.s   .slot
    addq.w  #3, d2
.slot:
    ext.l   d2
    move.l  SHIM_XSP_OUTS, d1
    sub.l   d2, d1
    cmp.l   PB_SEQ(a1), d1
    bne     .keep
    move.l  SHIM_HEARTBEAT, d3
    moveq   #3, d0
    and.w   d3, d0
    lsl.w   #3, d0
    lea     PB_IMG(a1,d0.w), a2     ; this VBlank's image
    lea     SHIM_SPR_KEY, a0
    move.l  PB_SEQ(a1), d1
    cmp.l   (a0), d1
    bne.s   .new
    move.l  (a2), d0
    cmp.l   4(a0), d0
    bne.s   .new
    move.l  4(a2), d0
    cmp.l   8(a0), d0
    beq     .keep
.new:
    ; time enough before the display? Measured (v0.10): 321 sprites take 24 lines (13.4 a line;
    ; 25 with the views and the heads: half a line, inside the margin); a hidden one 18 cycles (42
    ; a line). Estimate shown * 5 / 64 + hidden / 32 + 3 lines (v0.10 added a new list's colour
    ; entries / 16, its per-list colours: v1.10's lists set none, the co-op plan's Task 2 removed
    ; them). v1.10 shows 256 object sprites at most (MODE 2's cap): the upload measured at most
    ; 21 lines (docs/notes/v110-graphics.md). A VBlank entered too late (the game masked it)
    ; keeps the picture as it is for a frame rather than tear it (the key stays: the next VBlank
    ; draws it; SHIM_SPR_AVAIL stays the list in VRAM's)
    move.w  2(a2), d0
    add.w   6(a2), d0               ; shown
    move.w  #SPR_OBJ_END, d2
    sub.w   d0, d2                  ; the first sprite number
    sub.w   SHIM_SPR_LOW, d2        ; hidden from now (if positive)
    bpl.s   .hid
    moveq   #0, d2
.hid:
    lsr.w   #5, d2
    mulu    #5, d0
    lsr.w   #6, d0
    add.w   d2, d0
    addq.w  #3, d0
    move.w  d0, d2
    bsr     Text_Left
    cmp.w   d2, d0
    blt     .keep                   ; too late: not this VBlank
    move.b  PB_FULL(a1), d0
    cmp.b   SHIM_FULL-SHIM_SPR_KEY(a0), d0
    beq.s   .moded
    bsr     Spr_Mode                ; squeezed after full size, or the other way
    blt     .keep                   ; no lines for it: not this VBlank
.moded:
    move.w  PB_AVAIL(a1), SHIM_SPR_AVAIL    ; the text gate follows the list in VRAM ...
    move.w  PB_VIEW(a1), d0
    move.w  d0, SHIM_BG_VIEW        ; ... and the background and the text its view
    move.w  d0, SHIM_VIEW
    move.l  d1, (a0)+
    move.l  (a2), (a0)+
    move.l  4(a2), (a0)
    move.l  d1, SHIM_SPR_SHOWN
    move.l  d3, SHIM_SPR_HB
    move.w  2(a2), d1
    add.w   6(a2), d1
    neg.w   d1
    addi.w  #SPR_OBJ_END, d1        ; the first sprite number
    lea     REG_VRAMADDR, a5
    lea     2(a5), a6
    move.w  #64, 4(a5)              ; SCB1: 64 words a sprite
    move.w  d1, d2
    lsl.w   #6, d2
    move.w  d2, (a5)
    lea     PB_TILE(a1), a0
    bsr.s   Spr_Runs
    addq.w  #1, d2
    move.w  d2, (a5)
    lea     PB_ATTR(a1), a0
    bsr.s   Spr_Runs
    move.w  #1, 4(a5)
    move.w  #VRAM_SCB3, d2
    add.w   d1, d2
    move.w  d2, (a5)
    lea     PB_SCB3(a1), a0
    bsr.s   Spr_Runs
    move.w  #VRAM_SCB4, d2
    add.w   d1, d2
    move.w  d2, (a5)
    lea     PB_SCB4(a1), a0
    bsr.s   Spr_Runs
    move.w  SHIM_SPR_LOW, d0        ; shown before and not now: hidden
    move.w  d1, SHIM_SPR_LOW
    sub.w   d0, d1
    ble.s   .shown
    addi.w  #VRAM_SCB3, d0
    move.w  d0, (a5)
    moveq   #0, d0
    subq.w  #1, d1
.hide:
    move.w  d0, (a6)
    dbra    d1, .hide
.shown:
    COST_END SHIM_SPR_LINES
    ifd     SHIM_COST
    bra.s   .done                   ; (past .keep's drop of COST_START's word)
    endif
.keep:
    ; the list in VRAM stays (the heads are Bg_Heads', after the blank routine, every VBlank)
    ifd     SHIM_COST
    addq.l  #2, sp
    endif
.done:
    movem.l (sp)+, d0-d3/a0-a2/a5-a6
.off:
    rts

; Spr_Runs: the image's two runs (a2: start, count, start, count) of the array at a0 to the VRAM
; port at a6. Spr_Copy: d0.w words from a0 to it. Both use d0/d3/a0.
Spr_Runs:
    move.l  a0, -(sp)
    move.w  (a2), d0
    add.w   d0, d0
    adda.w  d0, a0
    move.w  2(a2), d0
    bsr.s   Spr_Copy
    movea.l (sp)+, a0
    move.w  4(a2), d0
    add.w   d0, d0
    adda.w  d0, a0
    move.w  6(a2), d0
Spr_Copy:
    move.w  d0, d3
    lsr.w   #4, d3
    andi.w  #15, d0
    add.w   d0, d0
    neg.w   d0
    jmp     .end(pc,d0.w)
.loop:
    rept    16
    move.w  (a0)+, (a6)
    endr
.end:
    dbra    d3, .loop
    rts

; ------------------------------------------------------------------------------
; Spr_Mode (Spr_Upload: the list at a1 is of the other mode than the picture's): the SCB2 of the objects,
; 192 words of 18 cycles, and of the background's heads and overlay sprites (Bg_Shrink), 5.7 lines
; (SPR_MODE_LINES), and SHIM_FULL, if the upload (d2 lines) still fits after them, else nothing and lt.
; Uses d0/d2/a5-a6.
; ------------------------------------------------------------------------------
SPR_MODE_LINES  EQU 6

Spr_Mode:
    bsr     Text_Left
    subq.w  #SPR_MODE_LINES, d0
    cmp.w   d2, d0
    blt.s   .late
    lea     REG_VRAMADDR, a5
    lea     2(a5), a6
    move.w  #1, 4(a5)
    move.w  #VRAM_SCB2+SPR_OBJ_FIRST_ON, (a5)
    move.w  #SCB2_NORMAL, d0
    move.b  PB_FULL(a1), SHIM_FULL
    beq.s   .size
    move.w  #SCB2_FULL, d0
.size:
    move.w  #SPR_OBJ_MAX_ON-1, d2
.shrink:
    move.w  d0, (a6)
    dbra    d2, .shrink
    bsr     Bg_Shrink
    moveq   #0, d0                  ; (ge)
.late:
    rts
