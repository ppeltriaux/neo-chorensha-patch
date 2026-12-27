; ==============================================================================
; TEXT: the original's text plane on the Neo Geo (v0.10 Plan 3 Task 3; v1.10 Plan 3 Task 9).
;
; v1.10 draws text only through two routines, which link.py sends here (SHIM_ENTRIES, group core):
;   $2F06A (x, y, ch)  8x8 character ch at cell (x & $7F, y & $7F)     -> Shim_Text8
;   $2F2AA ()          clears all of text VRAM                          -> Shim_TextClear
; ($2F176, a 16x16 pattern, has no caller; $2F30A, the text scroll, is passed 0, 0 by its one
; caller; the font is $2F060's: tests/tools/test_text_regs.py.) Each keeps the original's stack
; arguments, the registers its callers read (d0 and d1 as $2F06A leaves them: $3138 and $3272 read
; their low bytes; a0 and a1, its font and text VRAM pointers, are read by no caller; d2-d7/a2-a6
; kept) and its game variable ($2F2AA's saved R21 at $2F3CA, compared state: GV_TEXT_R21);
; tests/tools/test_text_regs.py runs both side by side and proves the callers' reads.
;
; Instead of text VRAM they write the cell model SHIM_TEXT (shim.inc): one byte per 8x8 cell of
; the 32 x 32 field, a dirty bit per cell and a "used" bit per nonzero cell. The VBlank's
; Text_Flush draws at most TEXT_BUDGET dirty cells a frame (the rest wait for the next VBlank)
; where TEXT_PLACE puts them:
;   * the HUD's cells -> fixed places on the fix layer at (x + 4, y + 2), whatever the view: the
;     score ("SC" + 8 digits, text row 0 x 1-11) and the high score ("HI" + 8, x 20-30), the lives
;     (row 1 x 1-31: character 4, or 0) and the bombs (rows 2-3 x 1-5: 6 over 7, or 0) -- and, hook
;     group coop on, the join prompt's (row 3 x 20-30: coop.asm Coop_Prompt); in the text
;     font (palette 0, colour 0 transparent: in front of every sprite). They never set
;     SHIM_TEXT_FIXON (a moving view never blanks them) and Text_NewRow draws them again after its
;     blank (TEXT_FIXMASK). The side strips' fix columns 0-3 and 36-39 hold only the strips
;     (gfx.inc's STRIP_MAP, palettes 10/11 entries 2-15, opaque; Text_Init draws them, nothing
;     else writes those columns);
;   * stage-card and GAME OVER cells (row 14 x 8-24, row 16 x 11-20) -> the text sprites
;     (TEXT_SPR_FIRST + k), which take the view into account every frame: they stay on their field
;     line, never drifting;
;   * every other cell -> the fix layer at (x + 4, y + 2 - view/8): exact with the view on a multiple
;     of 8 (the bonus tally play prints at each stage's end is such a cell; v1.10 Plan 3 Task 10
;     measured the view at 7 while it shows -- tests/neo/frames.lua TALLYVIEW -- the user's gate). When
;     view/8 changes and the field's fix map holds a glyph (SHIM_TEXT_FIXON), that part of the fix
;     map is blanked and the set cells are drawn again (Text_NewRow); with nothing on it only the
;     row the cells are drawn for moves.
; With a squeezed picture on the screen (SHIM_FULL: FULL VIEW, its Task 5) the text sprites, full size
; still, start at their field line's place in the squeeze (TEXT_SPR_CELLS_FULL), and the field cells are
; drawn at fix row y + 2 - FULL_TEXT_ROWS: the view / 8 of Text_VRow is that constant, so a change of
; mode is a change of row like any other. The HUD stays where it is.
; v0.10's bomb places (fix rows 27-28, SHIM_BOMB_BITS), its title lift and player 2's corner are
; v0.10's HUD's: no v1.10 cell has a bomb place (TEXT_BOMB_ROW is past the field's rows the HUD
; uses), the lift is gone (v1.10 Plan 3 Task 10 took its counter: SHIM_TEXT_FIELDN) and player 2's
; font is group coop's (its join prompt's cells: the fixed places above).
;
; Text_Init (the resume) blanks the fix map, draws the side strips and sets up the text sprites
; (hidden).
;
; VBlank cost (v1.10 Plan 3 Task 9 fix round 4; SHIM_TEXT_LINES keeps the most raster lines one
; Text_Flush took, in the test builds). Text_Flush returns at once when no column has a dirty cell,
; no text sprite is shown or due and the view's row stands (about 270 cycles). Otherwise the columns
; with dirty cells are found from SHIM_TEXT_COLS (bit x: column x), never by a walk of the 32
; columns' longs, and the work is counted in units of 128 cycles (TEXT_UNITS_LINE 6 a line of 768),
; cycle-counted from the 68000's timings:
;   the HUD's walk (the first): a column with a dirty HUD cell about 270 cycles (TU_HCOL 2), each of
;     its cells 114 (TU_HCELL 1), a column with none 122 (TU_HSKIP 1);
;   the second walk (every cell left): a column about 264 and up to 150 for its empty bytes of 8
;     rows (TU_COL 3), a field cell with a glyph 226, a blank 208, a text sprite's cell 224
;     (TU_CELL 2: TEXT_CELLS_LINE 3 a line), a column found clean about 150 (TU_STALE 1).
; A score step's 3 digits (3 columns, a cell each) take 9 units, a line and a half. TEXT_BUDGET
; (48) cells' units at most a VBlank (16 lines) while a palette lap is in flight, else what the
; lines left allow. The text sprites' pass (27 SCB3 words: 8 lines
; measured) runs only when a text sprite's cell changed, one was held back, or one is shown and the
; list or the view changed. A view row change with fix text set blanks 1,024 fix words instead (about
; 23 lines; that VBlank draws no cells: TEXT_BLANK_COST).
; v0.10 stopped the cells TEXT_PLAY_SPARE (9) lines early in play: its plans' budget of 31 of the
; blank's 40 lines for the sprite upload and the text of real play (two-player Task 7: a heavy list
; with a score step and the join prompt's blink, 34 lines before). v1.10 keeps the lines of what
; follows the text by name (TEXT_TAIL_LINES), so the spare guards nothing here: it is gone (fix round
; 4), and the HUD's wait in play is bounded by the lines the tail leaves -- the join prompt's blink
; (the v1.10 co-op plan's Task 3: 10 HUD cells in 10 columns, once in 32 steps) among them.
; Worst case, a screen change: the clear marks every cell that was set, the new screen prints
; its own -- at most 1,024 cells; the real ones are smaller (the title after a game over about 140).
; ==============================================================================

    ifnd    IOSH_E8002A
    fail    "IOSH_E8002A (CRTC R21) not in the I/O shadow: Shim_TextClear keeps it as $2F2AA does"
    endif
    if TEXT_SPR_FIRST+TEXT_SPR_COUNT-1!=380
    fail    "the text sprites must end at sprite 380"
    endif

TEXT_FIX_WORD   EQU (PAL_TEXT<<12)+FONT_FIX_BASE   ; fix map word of character 0 (+ ch)
TEXT_BOMB_ROW   EQU 30                             ; the bombs' cells: field rows 30-31, cols 0-31
TEXT_BOMB_FIX   EQU 27                             ; (P1's 0-15, P2's 16-31), on fix rows 27-28
TEXT_BOMB_BLANK EQU 4                              ; (TP_OF); characters 0-3: the blank glyph 0
TEXT_P2_COL     EQU 19                             ; player 2's corner: rows 1-2 from this column,
TEXT_P2_FONT    EQU P2_FONT_BASE-FONT_FIX_BASE     ; the bombs' from 16, drawn in P2's font copy
                                                   ; (tile + this: gfx.inc; two-player Task 8)
TEXT_HUD_ROWS   EQU 4                              ; the HUD's cells: text rows 0-3 (TP_OF, checked at
                                                   ; TEXT_HUDROWS): a change on them sets
                                                   ; SHIM_TEXT_HUDANY
TEXT_BOMB_PLACES EQU 0                             ; v0.10's bomb places on fix rows 27-28: none in
                                                   ; v1.10 (no cell's TEXT_PLACE is one), so a
                                                   ; cell's path leaves their two tests out
                                                   ; (Text_Flush .row, .fixed: fix round 4)
TEXT_P2_HUD     EQU 0                              ; v0.10's player 2's HUD cells (two-player
                                                   ; Task 7: TP_OF; coop.asm's Coop_Text8 /
                                                   ; Coop_Text16): none in v1.10 (group coop off)
    if TEXT_P2_HUD
    fail    "Text_Flush's first walk draws the HUD's cells in the text font (no P2 copy)"
    endif
    if (VRAM_FIX>>5)&7
    fail    "Text_Flush .hcell: the column's bit from its fix address (VRAM_FIX a multiple of 256)"
    endif
    if (TEXT_BOMB_ROW&$18)!=((TEXT_BOMB_ROW+1)&$18)
    fail    "the bombs' two rows must share one byte of a dirty long (Text_Flush's .bomb)"
    endif
    if (((62-TEXT_BOMB_FIX)&31)<1)||(((62-TEXT_BOMB_FIX)&31)>8)
    fail    "TEXT_BOMB_FIX: .onbomb's bit offset must fit an addq (1-8)"
    endif
TEXT_LIFT_ROW   EQU 32                             ; v0.10's title lift: gone in v1.10 (no such row;
                                                   ; its counter is SHIM_TEXT_FIELDN since Plan 3
                                                   ; Task 10; coop.asm still names the row)
TEXT_SPR_ATTR   EQU PAL_TEXT<<8                    ; SCB1 attribute: palette, no flip
TVRAM           EQU $E00000                        ; the X68000's text VRAM (4 planes)
TVRAM_PLANE     EQU $20000

; The two entries are group core's (link.py SHIM_ENTRIES: v1.10 Plan 3 Task 9); Text_Put,
; Text_Wipe, Text_Init and Text_Flush are always assembled.
; ------------------------------------------------------------------------------
; Shim_Text8(x, y, ch): $2F06A. The cell (x & $7F, y & $7F) = ch (a long whose low byte the model
; keeps: every caller passes a character below 128, test_text_codes_below_128); cells past the
; field's 32 x 32 are not shown (Text_Put). The registers as $2F06A leaves them where a caller reads
; them: d0 = $20000 (its last plane step), d1's low word the glyph's quadrant offset in its font
; pattern (0, $10, 1, $11 for ch & 3 = 0-3: TL BL TR BR), d1's high word the caller's; d2-d7/a2-a6
; kept; a0 and a1 (the original's font and text VRAM pointers) are not set: no caller reads them
; (test_text_callers_ignore). The condition codes: no caller reads them (test_text_callers_ignore_flags).
; ------------------------------------------------------------------------------
Shim_Text8:
    PROF_ON PROF_CALL
    move.l  d2, -(sp)
    move.w  4+6(sp), d0
    andi.w  #$7F, d0
    move.w  4+10(sp), d1
    andi.w  #$7F, d1
    move.b  4+15(sp), d2
    ifd     GRP_coop
    tst.b   SHIM_COOP_2P            ; a two-player game: the HUDs' cells (coop.asm Coop_Text8: P2's
    beq.s   .p1                     ; context's to its HUD, P1's lives clipped)
    jsr     Coop_Text8
    bra.s   .put
.p1:
    endif
    bsr     Text_Put
.put:
    move.l  (sp)+, d2
    move.w  14(sp), d1              ; ch's low word (the stack as at the entry): the quadrant offset
    andi.w  #3, d1
    lsl.w   #4, d1
    cmpi.w  #$20, d1
    blt.s   .quadrant
    subi.w  #$1F, d1                ; 0, $10, 1, $11
.quadrant:
    move.l  #TVRAM_PLANE, d0
    PROF_OFF PROF_CALL
    rts

; ------------------------------------------------------------------------------
; Shim_TextClear(): $2F2AA. The original saves CRTC R21 at $2F3CA (GV_TEXT_R21), sets simultaneous
; access to all four planes ($1F0), clears them with d1-d7/a0-a5 = 0, restores R21 and d3-d7/a3-a6;
; d0.w is left $FFFF (its dbra), d1, d2, a0-a2 0, the condition codes those of R21's restore. Here
; the model is cleared (Text_Wipe); R21 in the I/O shadow is left as it was, as the original's
; restore leaves it.
; ------------------------------------------------------------------------------
Shim_TextClear:
    PROF_ON PROF_CALL
    ifd     GRP_title
    bsr     Keep_Screen             ; a screen change: the preserved block saved (resume.asm)
    endif
    ifd     GRP_coop
    tst.b   SHIM_COOP_PROMPT        ; a join prompt showing (coop.asm): none left, and drawn
    beq.s   .noprompt               ; again at the next step's Coop_Pass if still due (its
    clr.b   SHIM_COOP_PROMPT        ; request: Coop_Blink sees none without the cells)
    bset    #COOP_NEW_PROMPT, SHIM_COOP_NEW
.noprompt:
    endif
    movem.l d3-d7/a3-a6, -(sp)
    move.w  IOSH_E8002A, GV_TEXT_R21
    move.w  sr, -(sp)               ; the original changes no X flag: keep the caller's
    bsr     Text_Wipe
    move.l  d0, -(sp)               ; (fix-v110-menu-nameentry) the clear's caller: CONFIGURE's
    move.l  9*4+2+4(sp), d0         ; opening, the title's redraw -- their views (view.asm); d0's
    bsr     View_Relist             ; high word kept, as the original keeps it
    move.l  (sp)+, d0
    move.w  (sp)+, ccr
    move.w  #$FFFF, d0
    moveq   #0, d1
    moveq   #0, d2
    suba.l  a0, a0
    suba.l  a1, a1
    suba.l  a2, a2
    move.w  GV_TEXT_R21, IOSH_E8002A ; (the original's last move: R21 back, its flags)
    movem.l (sp)+, d3-d7/a3-a6
    PROF_OFF PROF_CALL
    rts

; ------------------------------------------------------------------------------
; Text_Put: cell (d0.w x, d1.w y) = d2.b. Cells past the field's 32 x 32 are not shown and are
; ignored; an unchanged cell is left alone. Keeps every register. The model byte is written
; before the dirty bit (a single bset, as the VBlank sees it), so a VBlank in between only
; draws the cell one frame later; the column's bit in SHIM_TEXT_COLS after the dirty bit, for the
; same reason. SHIM_TEXT_FIELDN counts the field cells (TEXT_PLACE 0: neither the HUD's nor a text
; sprite's) holding a glyph -- not 0, not a space (v1.10 Plan 3 Task 10: view.asm snaps the view to
; a multiple of 8 while it is not 0; the word was v0.10's title lift's count).
; ------------------------------------------------------------------------------
Text_Put:
    cmpi.w  #TEXT_COLS, d0
    bhs     .out
    cmpi.w  #TEXT_ROWS, d1
    bhs     .out
    movem.l d0/d3-d4/a0, -(sp)
    move.w  d0, d3
    lsl.w   #5, d3
    add.w   d1, d3                  ; x * 32 + y
    lea     SHIM_TEXT, a0
    cmp.b   (a0,d3.w), d2
    beq     .same
    ; (v1.10 Plan 3 Task 10) a field cell's glyph coming or going: SHIM_TEXT_FIELDN (a glyph: not 0,
    ; not a space -- the tally's lines are cleared with spaces)
    moveq   #0, d4
    move.b  (a0,d3.w), d4           ; the old character
    beq.s   .gnew
    cmpi.b  #' ', d4
    beq.s   .gold0
    moveq   #-1, d4                 ; a glyph goes
    bra.s   .gnew
.gold0:
    moveq   #0, d4
.gnew:
    tst.b   d2
    beq.s   .gsum
    cmpi.b  #' ', d2
    beq.s   .gsum
    addq.w  #1, d4                  ; a glyph comes
.gsum:
    tst.w   d4
    beq.s   .gdone
    lea     TEXT_PLACE, a0
    add.w   d3, d3
    tst.w   (a0,d3.w)               ; 0: a field cell
    bne.s   .gnot
    add.w   d4, SHIM_TEXT_FIELDN
.gnot:
    lsr.w   #1, d3
    lea     SHIM_TEXT, a0
.gdone:
    move.b  d2, (a0,d3.w)
    beq.s   .nowipe
    tst.b   SHIM_TEXT_WIPED         ; a text clear's cells still being drawn blank, and a glyph
    beq.s   .nowipe                 ; again: on a field cell (TEXT_PLACE 0) the fix map's flag
    lea     TEXT_PLACE, a0          ; stands; a HUD cell or a text sprite's is never on the field's
    add.w   d3, d3                  ; fix map (fix round 4, review Minor 1)
    tst.w   (a0,d3.w)
    bne.s   .nowipe
    sf      SHIM_TEXT_WIPED
.nowipe:
    move.w  d1, d3                  ; column x's long, bit y: byte x * 4 + 3 - y / 8, bit y & 7
    lsr.w   #3, d3
    neg.w   d3
    addq.w  #3, d3
    add.w   d0, d0
    add.w   d0, d0
    add.w   d0, d3
    lea     SHIM_TEXT_USED, a0
    tst.b   d2
    beq.s   .unused
    bset    d1, (a0,d3.w)
    bra.s   .dirty
.unused:
    bclr    d1, (a0,d3.w)
.dirty:
    lea     SHIM_TEXT_DIRTY, a0
    bset    d1, (a0,d3.w)
    lsr.w   #5, d0                  ; (d0 = 4 x) the column's bit, after the cell's: bit x of the
    neg.w   d0                      ; long SHIM_TEXT_COLS -- its byte 3 - x / 8, bit x & 7 (fix
    lea     SHIM_TEXT_COLS+3, a0    ; round 4: Text_Flush visits only the columns it names)
    move.w  2(sp), d3               ; x (the saved d0's low word)
    bset    d3, (a0,d0.w)
    cmpi.w  #TEXT_HUD_ROWS, d1      ; a row with HUD cells: Text_Flush's HUD walk is due (after
    bhs.s   .same                   ; both bits)
    st      SHIM_TEXT_HUDANY
.same:
    movem.l (sp)+, d0/d3-d4/a0
.out:
    rts

; ------------------------------------------------------------------------------
; Text_Wipe: every cell 0. Only the columns with set cells change: their cells become dirty
; (the VBlank blanks what was drawn) after the model is cleared, then the column's bit in
; SHIM_TEXT_COLS. With a glyph on the field's fix map (SHIM_TEXT_FIXON) it then sets
; SHIM_TEXT_WIPED -- after the dirty marks (fix round 4, review Minor 2: a VBlank in between must
; not find the mark with an empty map and call the fix map blank): the cells are drawn blank as any
; cell, the HUD's first, and once none is left dirty Text_Flush clears FIXON.
; Uses d3-d6/a3-a5.
; ------------------------------------------------------------------------------
Text_Wipe:
    lea     SHIM_TEXT, a3
    lea     SHIM_TEXT_USED, a4
    lea     SHIM_TEXT_DIRTY, a5
    clr.w   SHIM_TEXT_FIELDN        ; no cell holds a character from here
    moveq   #1, d6                  ; column x's bit
    moveq   #TEXT_COLS-1, d5
.col:
    move.l  (a4), d3
    beq.s   .next
    moveq   #0, d4
    move.l  d4, (a3)
    move.l  d4, 4(a3)
    move.l  d4, 8(a3)
    move.l  d4, 12(a3)
    move.l  d4, 16(a3)
    move.l  d4, 20(a3)
    move.l  d4, 24(a3)
    move.l  d4, 28(a3)
    or.l    d3, (a5)                ; one instruction: the VBlank sees all of it or none
    or.l    d6, SHIM_TEXT_COLS      ; (after the bits)
    clr.l   (a4)
.next:
    add.l   d6, d6
    lea     TEXT_ROWS(a3), a3
    addq.l  #4, a4
    addq.l  #4, a5
    dbra    d5, .col
    st      SHIM_TEXT_HUDANY        ; (the HUD's cells among them)
    tst.w   SHIM_TEXT_FIXON
    beq.s   .done
    st      SHIM_TEXT_WIPED
.done:
    rts

; ------------------------------------------------------------------------------
; Text_Init (the resume, interrupts masked, the text state zeroed): the fix map blank but for the
; side strips (Presentation Task 5), drawn here once -- columns 0-3 and 36-39, rows 2-29 (the 224
; lines) from STRIP_MAP (gfx.inc, mkgfx: the art's tiles in palettes 10/11), those columns' rows
; 0-1 and 30-31 blank; no bomb glyph on it; the text sprites full size, at their cells' X,
; hidden. Nothing else writes the strips' columns (TP_OF: every fixed place in columns 4-35;
; Text_NewRow blanks columns 4-35 only). Once a resume, outside the VBlank: the fix map's 1,280 words.
; Uses d0-d2/a0.
; ------------------------------------------------------------------------------
    if VRAM_FIX_SIZE!=40*32
    fail "the fix map is 40 columns of 32 rows"
    endif
Text_Init:
    move.w  #1, REG_VRAMMOD
    move.w  #VRAM_FIX, REG_VRAMADDR
    lea     STRIP_MAP, a0
    bsr     .strip                  ; columns 0-3: the left strip
    move.w  #32*32-1, d0            ; columns 4-35: the field
    move.w  #TEXT_FIX_WORD, d1
.fix:
    move.w  d1, REG_VRAMRW
    dbra    d0, .fix
    bsr     .strip                  ; columns 36-39: the right strip (a0 at its words)
    move.w  #VRAM_SCB2+TEXT_SPR_FIRST, REG_VRAMADDR
    moveq   #TEXT_SPR_COUNT-1, d0
.scb2:
    move.w  #$0FFF, REG_VRAMRW
    dbra    d0, .scb2
    move.w  #VRAM_SCB3+TEXT_SPR_FIRST, REG_VRAMADDR
    moveq   #TEXT_SPR_COUNT-1, d0
.scb3:
    move.w  #0, REG_VRAMRW
    dbra    d0, .scb3
    move.w  #VRAM_SCB4+TEXT_SPR_FIRST, REG_VRAMADDR
    lea     TEXT_SPR_CELLS+4, a0
    moveq   #TEXT_SPR_COUNT-1, d0
.scb4:
    move.w  (a0), REG_VRAMRW
    lea     TSC_SIZE(a0), a0
    dbra    d0, .scb4
    clr.w   SHIM_TEXT_VROW          ; the view (0 at the resume) / 8, no lift
    clr.w   SHIM_TEXT_SVIEW
    clr.w   SHIM_TEXT_FIELDN
    clr.w   SHIM_TEXT_FIXON         ; the field's fix map blank
    clr.l   SHIM_BOMB_BITS          ; no bomb glyph on it
    clr.l   SHIM_BOMB_BITS2
    moveq   #-1, d0                 ; (whatever the dirty map holds: every column visited once)
    move.l  d0, SHIM_TEXT_COLS
    st      SHIM_TEXT_HUDANY
    move.l  #TEXT_ON_MAGIC, SHIM_TEXT_ON
    rts

; the next STRIP_COLS (4) columns from the fix map address set: rows 0-1 blank, rows 2-29 the
; words at a0 (a0 past them), rows 30-31 blank (boot.asm checks gfx.inc's STRIP_* against this)
.strip:
    moveq   #4-1, d2
    move.w  #TEXT_FIX_WORD, d1
.col:
    move.w  d1, REG_VRAMRW          ; rows 0-1: off the screen
    move.w  d1, REG_VRAMRW
    moveq   #28-1, d0
.row:
    move.w  (a0)+, REG_VRAMRW       ; rows 2-29
    dbra    d0, .row
    move.w  d1, REG_VRAMRW          ; rows 30-31: off the screen
    move.w  d1, REG_VRAMRW
    dbra    d2, .col
    rts

; ------------------------------------------------------------------------------
; Text_Flush (VBlank, after the sprite upload): the view's row, the dirty cells the lines left
; allow, the text sprites' Y -- all before the display begins (the controller's ruling: the sprites
; first, then the text, done by LSPC_LINE_SHOWN). The view is the one on the screen (SHIM_VIEW:
; the list in VRAM's, view.asm).
; Nothing to do -- no column with a dirty cell (SHIM_TEXT_COLS 0), no text sprite shown or due, no
; text clear's mark, the view's row as drawn -- returns at once, before any register is saved (fix
; round 4, F). Else the lines left then (Text_Room) set what it does: it starts only with the
; VBlank's tail and TEXT_SCAN_LINES left; a view row or lift change with a glyph on the field's fix
; map (Text_NewRow's blank, about 23 lines) waits for a VBlank with TEXT_NEWROW_LINES left -- until
; then the field's cells are drawn for the row the fix map holds (SHIM_TEXT_VROW); with nothing on
; the field's fix map (play) only that row moves.
; The cells: TEXT_UNITS_LINE units of 128 cycles a line left (less the tail and TEXT_WALK_LINES for
; the flush's own work), TEXT_BUDGET cells' units at most while a palette lap is in flight (the
; lap has the lines the text leaves), spent by two walks over the columns
; SHIM_TEXT_COLS names (fix round 4, A: bit x = column x has dirty cells -- set by every writer
; after its cells' bits, cleared here when the column is clean; no walk of the 32 longs):
;   1. only while SHIM_TEXT_HUDANY says a HUD cell may be dirty (set by the writers with a cell on
;      text rows 0-3, cleared when this walk ends with none left):
;      the HUD's cells (TEXT_HUDROWS: text rows 0-3 of a column, a byte), each at its fixed place
;      (fix column x + 4, row y + 2: TEXT_PLACE's word, computed) in the text font -- so a full
;      screen's redraw or the bonus tally never holds the HUD back (fix round 2, review I3);
;   2. every dirty cell left, where TEXT_PLACE puts it (the field's fix map, a text sprite; a HUD
;      cell only on v0.10's paths, which the first walk leaves nothing for).
; A walk ends when the units are spent: the cells left stay dirty, their columns named. The text
; sprites' pass comes after, with its own lines (TEXT_PASS_LINES) and the tail, else at the next
; VBlank. Keeps every register. Runs once Text_Init has (SHIM_TEXT_ON).
; ------------------------------------------------------------------------------
TEXT_TAIL_LINES   EQU 12            ; (v1.10 Plan 3 Task 9) left after the text: the blank routine
                                    ; (3 lines measured without a request; a request's copies are
                                    ; Text_Left's TEXT_REQ_LINES), Flash_Pre and the line under way
                                    ; (1), Bg_Heads (BG_HEADS_ROOM 2) and the cycle words
                                    ; (PAL_CW_ROOM 6): 3 + 1 + 2 + 6 (fix round 2: the comment
                                    ; summed; the text sprites' pass keeps the tail: .sprites)
TEXT_WALK_LINES   EQU 2             ; (fix round 4) the flush's own work after the budget is set, out
                                    ; of it: the two walks' scans of the mask's 4 bytes (8 x about
                                    ; 45 cycles), their set-up (100), the text sprites' check (60 to
                                    ; 250), the exit (150): 700 to 900 cycles, and the line under way
TEXT_SCAN_LINES   EQU TEXT_WALK_LINES+1 ; Text_Flush starts with these and the tail left: a line of
                                    ; cells at least
TEXT_NEWROW_LINES EQU 25+TEXT_TAIL_LINES ; Text_NewRow's blank (23-25 lines) and the tail
TEXT_UNITS_LINE   EQU 6             ; the budget's unit: 128 cycles (768 a line)
TEXT_CELLS_LINE   EQU 3             ; (fix round 4, C: 2 before) a cell of the second walk, counted
TU_CELL           EQU TEXT_UNITS_LINE/TEXT_CELLS_LINE ; in cycles (.byte to .drawn's branch): a field
                                    ; cell with a glyph 226, a blank 208, a text sprite's 224 -- 2
                                    ; units (256)
TU_COL            EQU 3             ; a column of the second walk: 264 from .gagain to .byte and
                                    ; back, and its empty bytes of 8 rows (52 each, 3 at most)
TU_STALE          EQU 1             ; ... found clean (its bit cleared): about 150
TU_HCOL           EQU 2             ; a column of the HUD's walk with a dirty HUD cell: 178 to its
                                    ; first cell, 92 after its last
TU_HCELL          EQU 1             ; ... each of its cells: 114
TU_HSKIP          EQU 1             ; ... a column with none: 122
TEXT_PASS_LINES   EQU 9             ; the text sprites' pass (27 sprites: 8 lines measured, fix
                                    ; round 1 -- 3 before, so the pass ran into the tail and the
                                    ; cycle words waited in 116 VBlanks of the menus run)
    if TEXT_CELLS_LINE*TU_CELL!=TEXT_UNITS_LINE
    fail    "TEXT_CELLS_LINE divides TEXT_UNITS_LINE"
    endif

; Text_Left: d0.w = lines from now to the display's first line (negative: it has begun), less
; TEXT_REQ_LINES while a palette request word is set (the blank routine, still to come in this
; VBlank, then copies its 992 bytes: 13 lines measured with a request, 3 without -- Task 9 fix round
; 1, review Minor 2: what runs before the routine leaves it room; after it the words are 0 again)
TEXT_REQ_LINES  EQU 10
; Text_Room (Text_Flush): d0.w = Text_Left less the VBlank's tail (TEXT_TAIL_LINES), and less
; BG_HEADS_OVL - BG_HEADS_ROOM more while overlay sprites are taken (Bg_Heads' 8 lines then: fix
; round 3, the cycle words left out at a stage's first VBlanks); and FLASH_LAP_ROOM more on a
; blank whose flash walk is due (FLASH_PASS: Text_Flush runs on one only when the cap let it)
Text_Room:
    bsr     Text_Left
    subi.w  #TEXT_TAIL_LINES, d0
    btst    #2, SHIM_FLASH+1        ; (FLASH_PASS with the text running: a lit blank the cap gave
    beq.s   .nowalk                 ; the cells and the text -- palette.asm .runout) the flash's walk
    subi.w  #FLASH_LAP_ROOM, d0     ; keeps its lines, as the lap leaves them (fix round 5, Minor 2)
.nowalk:
    tst.w   SHIM_BG_OVLN
    beq.s   .done
    subi.w  #BG_HEADS_OVL-BG_HEADS_ROOM, d0
.done:
    tst.w   d0
    rts

; ------------------------------------------------------------------------------
; Text_Follow (VBlank, right after Spr_Upload: v1.10 Plan 3 Task 10): the text sprites shown follow
; the view on the screen in the VBlank that brought it. A new list brings its view (Spr_Upload); the
; text sprites' pass (Text_Flush .sprites, 8 lines) waits for a VBlank with its lines, and Text_Flush
; does not run at all on a flash walk's blank -- so without this the stage card or GAME OVER would
; show a frame or more at the last view's place while the field moved (measured: GAME OVER 32
; lines off the field when the game over's first list of view 0 came, tests/neo/view.lua). Here only
; the shown sprites' SCB3 words are written (their Y for the view, height 1), about 70 cycles each, 27
; at most: TEXT_FOLLOW_LINES with the line under way; SHIM_TEXT_SVIEW then holds the view. The pass
; still runs when due (a cell changed, a sprite held back, another list on display: its places).
; With fewer lines than that before the display nothing is written (VRAM only in the VBlank): the
; pass, due as before, catches up. Keeps every register.
; ------------------------------------------------------------------------------
TEXT_FOLLOW_LINES EQU 4
Text_Follow:
    cmpi.l  #TEXT_ON_MAGIC, SHIM_TEXT_ON
    bne.s   .out
    tst.l   SHIM_TEXT_SPR_MASK
    beq.s   .out
    movem.l d0-d3/a0-a1, -(sp)
    bsr     Text_SView
    cmp.w   SHIM_TEXT_SVIEW, d0
    beq.s   .done
    bsr     Text_Left
    cmpi.w  #TEXT_FOLLOW_LINES, d0
    blt.s   .done                   ; (not before the display: the pass catches up)
    bsr     Text_SView              ; d0, and a1 the cells' table
    lea     REG_VRAMADDR, a0
    move.l  SHIM_TEXT_SPR_MASK, d1
    addq.l  #2, a1                  ; (SPR_Y_BASE - each one's field line)
    moveq   #0, d2                  ; k
.k:
    btst    d2, d1
    beq.s   .next
    move.w  #VRAM_SCB3+TEXT_SPR_FIRST, d3
    add.w   d2, d3
    move.w  d3, (a0)
    move.w  (a1), d3
    add.w   d0, d3                  ; screen line = field line - view
    lsl.w   #7, d3
    addq.w  #1, d3                  ; one tile high
    move.w  d3, 2(a0)
.next:
    lea     TSC_SIZE(a1), a1
    addq.w  #1, d2
    cmpi.w  #TEXT_SPR_COUNT, d2
    blo.s   .k
    move.w  d0, SHIM_TEXT_SVIEW
.done:
    movem.l (sp)+, d0-d3/a0-a1
.out:
    rts

; Text_SView: what the text sprites' Y is set for (SHIM_TEXT_SVIEW): d0.w = the view on the screen, a1 =
; TEXT_SPR_CELLS; a squeezed picture's (SHIM_FULL): TEXT_SVIEW_FULL (its view, 0, and a bit that the Y's
; shift to its SCB3 place drops), TEXT_SPR_CELLS_FULL. Uses d0/a1.
TEXT_SVIEW_FULL EQU $4000
Text_SView:
    move.w  SHIM_VIEW, d0
    lea     TEXT_SPR_CELLS, a1
    tst.b   SHIM_FULL
    beq.s   .done
    move.w  #TEXT_SVIEW_FULL, d0
    lea     TEXT_SPR_CELLS_FULL, a1
.done:
    rts

Text_Left:
    bsr     Spr_Line
    cmpi.w  #LSPC_LINE_VBL, d0
    blo.s   .before
    subi.w  #$200+LSPC_LINE_SHOWN-$0F8, d0      ; to the counter's top ($1FF), then $0F8 up
    neg.w   d0                                  ; to the first line shown
    bra.s   .req
.before:
    subi.w  #LSPC_LINE_SHOWN, d0
    neg.w   d0
.req:
    tst.w   GV_PAL_REQ_GR
    bne.s   .copies
    tst.w   GV_PAL_REQ_SP
    beq.s   .done
.copies:
    subi.w  #TEXT_REQ_LINES, d0
.done:
    rts

Text_Flush:
    cmpi.l  #TEXT_ON_MAGIC, SHIM_TEXT_ON
    bne     .off
    tst.l   SHIM_TEXT_COLS          ; (fix round 4, F) nothing dirty, no text sprite shown or due,
    bne.s   .work                   ; no text clear's mark, the view's row as drawn: nothing to do
    tst.w   SHIM_TEXT_SPRDIRTY
    bne.s   .work
    tst.l   SHIM_TEXT_SPR_MASK
    bne.s   .work
    tst.b   SHIM_TEXT_WIPED
    bne.s   .work
    tst.w   SHIM_TEXT_FIXON         ; (v1.10 Plan 3 Task 10) the flag stands with no field cell
    beq.s   .nofix                  ; holding a character: .alldrawn clears it (view.asm's snap
    tst.w   SHIM_TEXT_FIELDN        ; holds the view while it stands)
    beq.s   .work
.nofix:
    movem.l d0/a0, -(sp)
    bsr     Text_VRow
    cmp.w   SHIM_TEXT_VROW, d0
    movem.l (sp)+, d0/a0            ; (movem: the flags kept)
    beq     .off
.work:
    move.l  d0, -(sp)               ; (Task 9 fix round 1) fewer lines than the tail and the flush's
    bsr     Text_Room               ; own: the text waits for the next VBlank
    cmpi.w  #TEXT_SCAN_LINES, d0
    movem.l (sp)+, d0               ; (movem: the flags kept)
    blt     .off
    movem.l d0-d7/a0-a6, -(sp)
    COST_START                      ; the raster line now (the cost: test builds)
    lea     REG_VRAMADDR, a5
    move.w  #1, 4(a5)               ; REG_VRAMMOD
    move.w  #TEXT_BUDGET*TU_CELL, d6
    bsr     Text_VRow
    move.w  d0, d7                  ; the view's row of 8 lines, and whether the HUD follows it
    cmp.w   SHIM_TEXT_VROW, d7
    beq.s   .rows
    move.w  SHIM_TEXT_VROW, d0      ; the HUD following the view before or after
    cmpi.w  #TEXT_VROW_STAGE, d0    ; (fix-v110-menu-nameentry): a staged blank under way
    bhs.s   .staged
    or.w    d7, d0                  ; with a HUD glyph on the fix map (a cell of text rows 0-3 set,
    andi.w  #TEXT_VROW_HUD, d0      ; or cleared and its blank still to draw) the map is blanked in
    beq.s   .nohud                  ; quarters and drawn again (Text_Stage): its glyphs move
    bsr     Text_HudClean
    bne.s   .staged
.nohud:
    tst.w   SHIM_TEXT_FIXON
    beq.s   .moved                  ; nothing on the field's fix map: only the row moves
.newrow:
    btst    #7, SHIM_FLASH+1        ; (FLASH_WAIT: the lines a flash's walk leaves the HUD, resume.asm
    bne.s   .stay                   ; Shim_VBlank: not for the blank of the map)
    bsr     Text_Left
    cmpi.w  #TEXT_NEWROW_LINES, d0
    bge.s   .whole
    tst.w   SHIM_VIEW_PLAY          ; not this VBlank: in play the row change waits; on a fixed
    beq.s   .staged                 ; screen (its text printed at once) the blank in quarters
    bra.s   .stay
.whole:
    bsr     Text_NewRow             ; (a blank of the field's fix map costs TEXT_BLANK_COST)
    bra.s   .rows
.stay:
    move.w  SHIM_TEXT_VROW, d7      ; the field's cells drawn for the row the fix map holds
    bra.s   .rows
.staged:
    bsr     Text_Left               ; a quarter of the field's fix map blanked a VBlank (the name
    cmpi.w  #TEXT_STAGE_LINES, d0   ; entry's VBlanks never leave Text_NewRow's lines)
    bge.s   .stage
    cmpi.w  #TEXT_VROW_STAGE, SHIM_TEXT_VROW
    blo.s   .stay                   ; not begun: the cells drawn for the row the map holds
    bra     .sprites                ; begun: no cell drawn until the map is blank
.stage:
    bsr     Text_Stage
    bra     .sprites
.moved:
    move.w  d7, SHIM_TEXT_VROW
.rows:
    tst.w   d6
    ble     .sprites                ; (Text_NewRow's blank took this VBlank's cells)
    bsr     Text_Room               ; the units the lines left allow (to the display, less the
    subq.w  #TEXT_WALK_LINES, d0    ; VBlank's tail and the flush's own work; the sprites' pass
                                    ; comes after the cells, with its own lines and the tail, else
                                    ; at the next VBlank)
    ble     .sprites                ; no cells this time
    mulu    #TEXT_UNITS_LINE, d0
    move.w  SHIM_PAL_PEND, d1       ; a palette lap in flight, or its request about to be taken
    andi.w  #PAL_PEND_LEFT, d1      ; (the blank routine, after the text): TEXT_BUDGET cells' units
    or.w    GV_PAL_REQ_GR, d1       ; at most, the lap has the lines the text leaves; none (fix
    or.w    GV_PAL_REQ_SP, d1       ; round 4): every unit the lines allow -- the bonus tally's
    beq.s   .all                    ; 140 cells cleared at once took 5 VBlanks at the cap, 3 so
    cmp.w   d0, d6
    ble.s   .budget
.all:
    move.w  d0, d6
.budget:
    tst.l   SHIM_TEXT_COLS
    beq     .alldrawn               ; no column with a dirty cell
    suba.l  a2, a2                  ; a2 0: the HUD's cells at their fixed places; not 0: on a fixed
    bclr    #TEXT_VROW_HUDB, d7     ; screen at a view not 0 they follow it as field cells do, drawn
    beq.s   .hudfix                 ; by the second walk (Text_VRow)
    addq.w  #1, a2
.hudfix:
    ext.w   d7                      ; (the view row: 0-4)
    neg.w   d7
    addq.w  #2, d7                  ; fix row of a field cell = y + 2 - view/8 (- the lift)
    lea     TEXT_LOWBIT, a1
    moveq   #0, d5                  ; (its high word: the second walk's bomb cells' count)
    cmpa.w  #0, a2                  ; the HUD following the view: no HUD walk
    bne     .general
    tst.b   SHIM_TEXT_HUDANY        ; no HUD cell dirty: no HUD walk (a screen's redraw paid a
    beq     .general                ; visit of every dirty column for it at each VBlank)
    ; The first walk: the HUD's cells. The mask's bytes from its last (columns 0-7) to its first
    ; (24-31): a6 at the byte, d5.w its first column (d5's high word 0: the second walk's bomb
    ; cells' count), d2 its columns still to visit. A column: d1 its dirty HUD rows (the byte of
    ; rows 0-7 at a0), a3 its cells, d4 the fix address of its row 0's place.
    lea     TEXT_HUDROWS, a4
    lea     SHIM_TEXT_COLS+4, a6
.hbyte:
    moveq   #0, d2
    move.b  -(a6), d2
    bne.s   .hcol
.hnext:
    addq.w  #8, d5
    cmpi.w  #TEXT_COLS, d5
    blo.s   .hbyte
    sf      SHIM_TEXT_HUDANY        ; every named column seen, the units not spent: none left
    bra     .general
.hcol:
    moveq   #0, d3
    move.b  (a1,d2.w), d3           ; the lowest of them
    bclr    d3, d2
    add.w   d5, d3                  ; x
    move.w  d3, d0
    add.w   d0, d0
    add.w   d0, d0
    lea     SHIM_TEXT_DIRTY+3, a0
    adda.w  d0, a0                  ; column x's dirty bits, rows 0-7
    move.b  (a0), d1
    and.b   (a4,d3.w), d1           ; the HUD's
    bne.s   .hsome
    subq.w  #TU_HSKIP, d6
    bgt.s   .hmore
    bra     .sprites
.hsome:
    subq.w  #TU_HCOL, d6
    ble     .sprites                ; (none taken: they wait)
    eor.b   d1, (a0)                ; its HUD bits taken
    move.w  d3, d4
    lsl.w   #5, d4                  ; x * 32
    lea     SHIM_TEXT, a3
    adda.w  d4, a3
    addi.w  #VRAM_FIX+4*32+2, d4    ; cell (x, 0)'s fixed place: fix column x + 4, row 2
.hcell:
    moveq   #0, d3
    move.b  d1, d3
    move.b  (a1,d3.w), d3           ; y
    bclr    d3, d1
    move.w  d4, d0
    add.w   d3, d0
    move.w  d0, (a5)
    moveq   #0, d0
    move.b  (a3,d3.w), d0           ; the character, in the text font (a blank: the font's)
    addi.w  #TEXT_FIX_WORD, d0
    move.w  d0, 2(a5)
    subq.w  #TU_HCELL, d6
    ble.s   .hout
    tst.b   d1
    bne.s   .hcell
    subq.l  #3, a0                  ; the column's long: no dirty cell left in it?
    tst.l   (a0)
    bne.s   .hmore
    lsr.w   #5, d4                  ; its bit cleared: x & 7 = (fix column + 4) & 7 (VRAM_FIX's
    addq.w  #4, d4                  ; column bits 0: checked above)
    bclr    d4, (a6)
.hmore:
    tst.b   d2
    bne.s   .hcol
    bra     .hnext
.hout:
    or.b    d1, (a0)                ; the units spent: the column's HUD cells left wait
    bra     .sprites
    ; The second walk: every dirty cell left, column by column; in a column a byte of the dirty
    ; long (8 rows) at a time, its lowest set bit from TEXT_LOWBIT. The mask itself is the walk's
    ; state: a column is drawn whole and its bit cleared, or the units are spent and the walk ends
    ; (.spent). a6 at the mask's byte, d5.w = 31 - x (v0.10's bomb places count the columns so).
.general:
    tst.w   SHIM_TEXT_FIELDN        ; (v1.10 Plan 3 Task 10) a field glyph in the model and the view
    beq.s   .galigned               ; off a multiple of 8 (view.asm's snap is on its way): the second
    moveq   #VIEW_ALIGN-1, d0       ; walk waits a VBlank or two, so field text on the fix layer is
    and.w   SHIM_VIEW, d0           ; drawn only where it lines up with the field (the HUD's walk
    bne     .sprites                ; above has run; the columns stay named)
.galigned:
    lea     SHIM_TEXT_COLS+4, a6
    moveq   #-8, d4
.gbyte:
    addq.w  #8, d4                  ; the byte's first column
    cmpi.w  #TEXT_COLS, d4
    bhs     .alldrawn
    moveq   #0, d0
    move.b  -(a6), d0
    beq.s   .gbyte
.gcol:
    moveq   #0, d3
    move.b  (a1,d0.w), d3
    add.w   d3, d4                  ; x
    move.w  #TEXT_COLS-1, d5
    sub.w   d4, d5
    move.w  d4, d0
    add.w   d0, d0
    add.w   d0, d0
    lea     SHIM_TEXT_DIRTY, a0
    adda.w  d0, a0
    move.l  (a0)+, d1               ; (a0 past column x's long from here)
    bne.s   .cells
    move.w  d5, d3                  ; no dirty cell in it (the first walk drew its last, or a
    not.w   d3                      ; writer named it for nothing): its bit cleared
    bclr    d3, (a6)
    subq.w  #TU_STALE, d6
    bgt     .gagain
    bra     .sprites
.cells:
    subq.w  #TU_COL, d6
    ble     .sprites                ; (none taken: the column waits)
    clr.l   -4(a0)                  ; its bits taken
    lsl.w   #5, d4                  ; x * 32
    lea     SHIM_TEXT, a3
    adda.w  d4, a3                  ; column x's cells
    lea     TEXT_PLACE, a4
    adda.w  d4, a4
    adda.w  d4, a4                  ; its TEXT_PLACE words
    addi.w  #VRAM_FIX+4*32, d4      ; the fix column of field column x
    moveq   #0, d2                  ; the row of the byte's bit 0
.byte:
    tst.b   d1
    beq     .nextbyte
    moveq   #0, d3
    move.b  d1, d3
    move.b  (a1,d3.w), d3           ; its lowest set bit
    bclr    d3, d1
    add.w   d2, d3                  ; y
    move.w  d3, d0
    add.w   d0, d0
    move.w  (a4,d0.w), d0           ; the cell's TEXT_PLACE word
    bmi     .sprite
    bne.s   .fixed                  ; a fixed place (the HUD)
    move.w  d3, d0                  ; a field cell: its fix row, if on the fix map
.row:
    add.w   d7, d0
    cmpi.w  #31, d0
    bhi.s   .drawn
    if TEXT_BOMB_PLACES
    cmpi.w  #TEXT_BOMB_FIX, d0
    bhs     .onbomb                 ; fix rows 27-31: maybe a bomb's place
    endif
.field:
    add.w   d4, d0
    move.w  d0, (a5)
    moveq   #0, d0
    move.b  (a3,d3.w), d0           ; the character
    beq.s   .fixw
    cmpi.b  #' ', d0                ; (v1.10 Plan 3 Task 10) a space: the font's blank (its glyph is
    bne.s   .fglyph                 ; blank), so no glyph is left on the field's fix map once
    moveq   #0, d0                  ; SHIM_TEXT_FIELDN is 0 (the tally's lines end in spaces)
    bra.s   .fixw
.fglyph:
    move.w  d0, SHIM_TEXT_FIXON     ; a glyph on the field's fix map
.fixw:
    addi.w  #TEXT_FIX_WORD, d0
    move.w  d0, 2(a5)
.drawn:
    subq.w  #TU_CELL, d6
    bgt.s   .byte
    bra     .spent

.fixed:
    cmpa.w  #0, a2                  ; (a HUD cell on a fixed screen at a view not 0: a field cell's
    beq.s   .hudplace               ; place, y + 2 - view/8; off the fix map's rows: not drawn)
    move.w  d3, d0
    bra     .row
.hudplace:
    move.w  d0, (a5)                ; its place
    if TEXT_BOMB_PLACES
    cmpi.w  #TEXT_BOMB_ROW, d3
    bhs.s   .bomb
    endif
    moveq   #0, d0
    move.b  (a3,d3.w), d0           ; the character, in the text font (as a field cell's)
    beq.s   .fixw                   ; (a blank: the font's, either corner)
    if TEXT_P2_HUD
    cmpi.w  #31-TEXT_P2_COL, d5     ; (x = 31 - d5)
    bhi.s   .fixw                   ; the score and lives (never SHIM_TEXT_FIXON)
    else
    bra.s   .fixw                   ; (v1.10: the HUD's places in the text font, never FIXON)
    endif
.p2font:
    addi.w  #TEXT_P2_FONT, d0       ; player 2's corner: the font's P2 copy
    bra.s   .fixw
.bomb:
    ; a bomb cell, TEXT_BOMB_CAP a flush at most (d5's high word counts them: 0 from the walk's
    ; moveq, dbra leaves it; at the cap the walk ends, as at the budget's end). Its place's bit,
    ; 2 x + fix row - TEXT_BOMB_FIX (x = 31 - d5, fix row y - TEXT_BOMB_ROW + TEXT_BOMB_FIX:
    ; 2 x + y - 30 = y - 2 d5, as bset / bclr take it, mod 32, whatever TEXT_BOMB_FIX), in
    ; SHIM_BOMB_BITS for x 0-15, SHIM_BOMB_BITS2 for x 16-31 (d5 0-15: the same bit number mod
    ; 32), is set by a bomb glyph; the blank glyph is
    ; drawn only while it is set (over this bomb's own glyph), else left out: the place keeps the
    ; field cell drawn there, or nothing. (d2, the row of d1's byte -- rows 24-31's for both
    ; bomb rows -- is free until it is set again.)
    swap    d5
    cmpi.w  #TEXT_BOMB_CAP, d5
    bhs.s   .bcap                   ; the cap reached
    addq.w  #1, d5
    swap    d5
    move.w  d3, d0
    sub.w   d5, d0
    sub.w   d5, d0
    cmpi.w  #16, d5
    blo.s   .bomb2
    move.l  SHIM_BOMB_BITS, d2
    cmpi.b  #TEXT_BOMB_BLANK, (a3,d3.w)
    bhs.s   .bglyph
    bclr    d0, d2
    beq.s   .bleave                 ; no bomb glyph there: leave the place as it is
    move.l  d2, SHIM_BOMB_BITS
    bra.s   .bput
.bglyph:
    bset    d0, d2
    move.l  d2, SHIM_BOMB_BITS
.bput:
    moveq   #TEXT_BOMB_ROW&$18, d2
    moveq   #0, d0
    move.b  (a3,d3.w), d0
    bra     .fixw
.bomb2:                             ; (player 2's half, as above: a glyph in P2's font)
    move.l  SHIM_BOMB_BITS2, d2
    cmpi.b  #TEXT_BOMB_BLANK, (a3,d3.w)
    bhs.s   .bglyph2
    bclr    d0, d2
    beq.s   .bleave
    move.l  d2, SHIM_BOMB_BITS2
    bra.s   .bput
.bglyph2:
    bset    d0, d2
    move.l  d2, SHIM_BOMB_BITS2
    moveq   #TEXT_BOMB_ROW&$18, d2
    moveq   #0, d0
    move.b  (a3,d3.w), d0
    bra.s   .p2font
.bleave:
    ; (the place's address went to REG_VRAMADDR in .fixed, before the bit was known; no data
    ; follows it, so VRAM is untouched -- moving the write past the test would cost more than it
    ; saves. The cell still counts against the budget.)
    moveq   #TEXT_BOMB_ROW&$18, d2
    bra     .drawn
.bcap:
    swap    d5                      ; the cap reached: the walk ends here, as a spent budget's (the
    move.w  d3, d0                  ; cells left wait for the next VBlank: a capped cell's own
    sub.w   d2, d0                  ; walk would cost the lines the cap saves): this cell's bit back
    bset    d0, d1                  ; in d1's byte (d2 its row: 24), the column's rest with it
    bra     .spent
.onbomb:
    ; a field cell on fix row 27 or 28 (columns 4-35: x 0-31, each a bomb's place) takes a
    ; bomb's place: its bit cleared (2 x + row - TEXT_BOMB_FIX: row + 62 - TEXT_BOMB_FIX - 2 d5,
    ; mod 32, in x's long), no bomb glyph there from now.
    ; (d2, the row of d1's byte, is d3 & $18: free until it is set again.)
    cmpi.w  #TEXT_BOMB_FIX+1, d0
    bhi     .field
    move.w  d0, -(sp)
    sub.w   d5, d0
    sub.w   d5, d0
    addq.w  #(62-TEXT_BOMB_FIX)&31, d0
    cmpi.w  #16, d5
    blo.s   .onbomb2
    move.l  SHIM_BOMB_BITS, d2
    bclr    d0, d2
    move.l  d2, SHIM_BOMB_BITS
    bra.s   .onbombed
.onbomb2:
    move.l  SHIM_BOMB_BITS2, d2
    bclr    d0, d2
    move.l  d2, SHIM_BOMB_BITS2
.onbombed:
    move.w  d3, d2
    andi.w  #$18, d2
    move.w  (sp)+, d0
    bra     .field
.sprite:
    andi.w  #$7FFF, d0              ; k
    addi.w  #TEXT_SPR_FIRST, d0
    lsl.w   #6, d0                  ; its SCB1: tile, then attribute
    move.w  d0, (a5)
    moveq   #0, d0
    move.b  (a3,d3.w), d0
    addi.w  #FONT_SPR_BASE, d0
    move.w  d0, 2(a5)
    move.w  #TEXT_SPR_ATTR, 2(a5)
    move.w  #1, SHIM_TEXT_SPRDIRTY  ; its height may change: the pass below
    bra     .drawn
.nextbyte:
    addq.w  #8, d2
    lsr.l   #8, d1
    bne     .byte
.nextcol:
    move.w  d5, d3                  ; every dirty cell of the column drawn: its bit cleared
    not.w   d3                      ; (x & 7 = ~(31 - x) & 7, in the mask's byte at a6)
    bclr    d3, (a6)
.gagain:
    move.w  d5, d4                  ; the byte's first column again (x & $18), and its bits left
    eori.w  #TEXT_COLS-1, d4
    andi.w  #$18, d4
    moveq   #0, d0
    move.b  (a6), d0
    bne     .gcol
    bra     .gbyte
.spent:
    lsl.l   d2, d1                  ; the rest of this column waits for the next VBlank (its bit
    or.l    d1, -4(a0)              ; in the mask stands)
    bra.s   .sprites
.alldrawn:
    tst.w   SHIM_TEXT_FIELDN        ; (v1.10 Plan 3 Task 10) no dirty cell left and no field cell
    bne.s   .stillon                ; holding a character: no glyph on the field's fix map (the
    clr.w   SHIM_TEXT_FIXON         ; tally's last cells cleared one by one, not by a text clear)
.stillon:
    tst.b   SHIM_TEXT_WIPED         ; no dirty cell left after a text clear: the fix map is blank
    beq.s   .sprites                ; (fix round 3)
    sf      SHIM_TEXT_WIPED
    clr.w   SHIM_TEXT_FIXON
.sprites:
    ; the text sprites' SCB3 (height, Y for the view), again when a cell changed, a sprite was
    ; held back, or one is shown and the view moved or another list is on display. A row shows no
    ; more text sprites than the list in VRAM left places on its bands (SHIM_SPR_AVAIL, its
    ; PB_AVAIL: the 96 per line hold whenever the text came after that list was built); the others
    ; are held back (hidden, retried at every VBlank), in k order.
    ; With fewer than the pass's lines and the tail before the display nothing is written (v1.10
    ; Plan 3 Task 9: VRAM only in the VBlank; fix round 1: the tail's cycle words): the pass at the
    ; next VBlank, marked due only when it is due here and a text sprite is shown (fix round 4,
    ; review I-1: the mark made on every such VBlank ran the pass's 8 lines every second VBlank of
    ; play with no text sprite shown and none changed).
    tst.w   SHIM_TEXT_SPRDIRTY
    bne.s   .sprdue
    move.w  SHIM_VIEW, d0
    tst.l   SHIM_TEXT_SPR_MASK
    beq.s   .noshown
    bsr     Text_SView
    move.l  SHIM_SPR_SHOWN, d1
    cmp.l   SHIM_TEXT_SPRSEQ, d1
    bne.s   .sprdue                 ; another list on display
    cmp.w   SHIM_TEXT_SVIEW, d0
    bne.s   .sprdue
    bra     .sprdone
.noshown:
    move.w  d0, SHIM_TEXT_SVIEW     ; the view moved, but no text sprite is shown: nothing to move
    bra     .sprdone
.sprdue:
    bsr     Text_Room
    cmpi.w  #TEXT_PASS_LINES, d0
    bge.s   .sproom
    tst.l   SHIM_TEXT_SPR_MASK      ; not this VBlank
    beq     .sprdone                ; (none shown: SHIM_TEXT_SPRDIRTY as it stands)
    move.w  #1, SHIM_TEXT_SPRDIRTY
    bra     .sprdone
.sproom:
    bsr     Text_SView              ; d0, and a1 the cells' table
.sprall:
    clr.w   SHIM_TEXT_WAIT          ; (a sprite held back for want of places is no wait for lines)
    clr.w   SHIM_TEXT_SPRDIRTY
    move.w  d0, SHIM_TEXT_SVIEW
    move.l  SHIM_SPR_SHOWN, SHIM_TEXT_SPRSEQ
    moveq   #0, d1                  ; the places the list in VRAM left (sprites.asm Spr_Upload)
    move.b  SHIM_SPR_AVAIL+1, d1
    movea.w d1, a4                  ; row 16's
    move.b  SHIM_SPR_AVAIL, d1
    movea.w d1, a2                  ; row 14's
    movea.w #17, a6                 ; k 0-16: row 14, 17-26: row 16
    tst.b   SHIM_FULL
    beq.s   .tworows
    movea.w #TEXT_SPR_COUNT, a6     ; squeezed, the two rows share two lines: all take row 14's places
.tworows:                           ; (PB_AVAIL's two are one count then: sprites.asm Spr_Avail)
    move.w  #VRAM_SCB3+TEXT_SPR_FIRST, (a5)
    lea     SHIM_TEXT, a3
    lea     SHIM_TEXT_DIRTY, a0
    move.l  SHIM_TEXT_SPR_MASK, d6  ; shown until now (bit k)
    moveq   #0, d7                  ; shown from now
    moveq   #0, d5                  ; how many
    moveq   #0, d2                  ; k
.spr:
    moveq   #0, d4                  ; height 0: hidden
    move.w  6(a1), d3
    move.b  (a0,d3.w), d3
    move.w  8(a1), d1
    btst    d1, d3
    beq.s   .clean
    btst    d2, d6                  ; a pending cell: its sprite still holds the old glyph,
    beq.s   .hide                   ; shown or hidden as it was (only its Y follows the view)
    bra.s   .show
.clean:
    move.w  (a1), d3                ; drawn: shown when the character has a glyph (not 0,
    move.b  (a3,d3.w), d3           ; not a space, below $80)
    ble.s   .hide
    cmpi.b  #' ', d3
    beq.s   .hide
.show:
    cmp.w   a6, d2                  ; which row's places
    bhs.s   .r16
    move.w  a2, d1
    beq.s   .held
    subq.w  #1, a2
    bra.s   .room
.r16:
    move.w  a4, d1
    beq.s   .held
    subq.w  #1, a4
.room:
    move.w  2(a1), d1               ; SPR_Y_BASE - its field line
    add.w   d0, d1                  ; screen line = field line - view
    lsl.w   #7, d1
    addq.w  #1, d1                  ; one tile high
    move.w  d1, d4
    addq.w  #1, d5
    bset    d2, d7
    bra.s   .hide
.held:
    move.w  #1, SHIM_TEXT_SPRDIRTY  ; no place on the list on display: again at the next VBlank
.hide:
    move.w  d4, 2(a5)
    lea     TSC_SIZE(a1), a1
    addq.w  #1, d2
    cmpi.w  #TEXT_SPR_COUNT, d2
    blo.s   .spr
    move.l  d7, SHIM_TEXT_SPR_MASK
    move.w  d5, SHIM_TEXT_SPR_N
.sprdone:
    COST_END SHIM_TEXT_LINES        ; lines taken (Spr_Lines: the counter runs $0F8-$1FF)
    movem.l (sp)+, d0-d7/a0-a6
.off:
    rts

; ------------------------------------------------------------------------------
; Text_VRow (Text_Flush): d0.w = the state the fix map's field cells are drawn for (SHIM_TEXT_VROW's):
; the view on the screen / 8 (SHIM_VIEW), with TEXT_VROW_HUD when the list on display has PB_HUDF
; set -- the name entry's screen (view.asm View_Fixed; fix-v110-menu-nameentry), where the HUD's
; cells (TEXT_PLACE's fixed places: text rows 0-3) follow
; the view as field cells -- the ranking's title on row 1 goes off the top with the field (the user's
; ruling of 2026-11-30) instead of standing on the table's header (row 4: fix row 2 at view 32).
; Every other screen keeps the HUD fixed (the title's SC / HI, at view 0 since Plan 5 Task 5). A change of the bit is a
; row change that blanks the fix map and draws the cells again (Text_NewRow) while a HUD glyph may
; be on it (Text_HudClean), whatever SHIM_TEXT_FIXON: the HUD's glyphs move. Uses d0/a0.
; ------------------------------------------------------------------------------
; Text_HudClean: Z set when no cell of text rows 0-3 is set or dirty (no HUD glyph on the fix map
; and none to come from the model as it stands). Uses d0/a0.
Text_HudClean:
    move.l  d1, -(sp)
    lea     SHIM_TEXT_USED, a0
    moveq   #TEXT_COLS-1, d1
.col:
    move.l  (a0)+, d0
    or.l    SHIM_TEXT_DIRTY-SHIM_TEXT_USED-4(a0), d0
    andi.w  #(1<<TEXT_HUD_ROWS)-1, d0
    dbne    d1, .col
    movem.l (sp)+, d1               ; (movem: the flags kept)
    rts

; Text_Stage (Text_Flush, d7 = the state wanted, a5 = REG_VRAMADDR, VRAMMOD 1): Text_NewRow's blank
; in quarters, one a VBlank (fix-v110-menu-nameentry: a change of the HUD's placement -- the name
; entry's screen coming or going -- needs the map blanked, and the name entry's VBlanks never leave
; TEXT_NEWROW_LINES; a quarter takes about 5 lines, TEXT_STAGE_LINES with the tail). SHIM_TEXT_VROW's
; bits 8-9 count the quarters blanked (TEXT_VROW_STAGE up: under way; no cell is drawn meanwhile);
; after the fourth, Text_NewMarks: the state wanted, every set cell marked to be drawn again.
; Uses d0-d2/a0-a2.
TEXT_VROW_STAGE  EQU $0100
TEXT_STAGE_LINES EQU 7+TEXT_TAIL_LINES
Text_Stage:
    move.w  SHIM_TEXT_VROW, d0
    lsr.w   #8, d0
    andi.w  #3, d0                  ; the quarters blanked so far
    move.w  d0, d1
    lsl.w   #8, d1                  ; quarter q: fix columns 4 + 8q .. 11 + 8q (256 words)
    addi.w  #VRAM_FIX+4*32, d1
    move.w  d1, (a5)
    move.w  #TEXT_FIX_WORD, d1
    moveq   #256/8-1, d2
.blank:
    rept    8
    move.w  d1, 2(a5)
    endr
    dbra    d2, .blank
    addq.w  #1, d0
    cmpi.w  #4, d0
    beq     Text_NewMarks           ; the map blank: the state wanted, the cells drawn again
    lsl.w   #8, d0
    move.w  SHIM_TEXT_VROW, d1
    andi.w  #$00FF, d1
    or.w    d0, d1
    move.w  d1, SHIM_TEXT_VROW
    rts

TEXT_VROW_HUDB  EQU 4
TEXT_VROW_HUD   EQU 1<<TEXT_VROW_HUDB
Text_VRow:
    move.w  SHIM_VIEW, d0
    lsr.w   #3, d0
    tst.w   SHIM_VIEW_PLAY          ; a play list built last (play: the fast path, every VBlank's
    bne.s   .play                   ; cost as before): the HUD fixed on the screen
    move.l  d0, -(sp)
    move.w  SHIM_XSP_D, d0          ; else the list on display's PB_HUDF (the review's M2: the
    add.w   d0, d0                  ; screen shown)
    add.w   d0, d0
    lea     SHIM_XSP_BUF, a0
    movea.l (a0,d0.w), a0
    move.l  (sp)+, d0
    cmpa.w  #0, a0                  ; (no list yet)
    beq.s   .done
    tst.w   PB_HUDF(a0)
    beq.s   .done                   ; the HUD fixed on the screen
    ori.w   #TEXT_VROW_HUD, d0
.done:
    rts
.play:
    tst.b   SHIM_FULL               ; squeezed: the one row offset of its field text
    beq.s   .done
    moveq   #FULL_TEXT_ROWS, d0
    rts

; ------------------------------------------------------------------------------
; Text_NewRow: the view moved to another row of 8 lines, or the title lift came or went (d7 = the
; new SHIM_TEXT_VROW, a5 = REG_VRAMADDR) while the field's fix map holds a glyph: field cells on
; the fix layer move to other rows. The field's part of the fix map (columns 4-35, the HUD's
; places with it) is blanked and the set cells on it, the HUD's too, are drawn again (marked
; dirty: TEXT_FIXMASK); no bomb glyph is on it until they are. Uses d0-d2/a0-a2; d6 (the cells
; left) drops by TEXT_BLANK_COST.
; ------------------------------------------------------------------------------
Text_NewRow:
    subi.w  #TEXT_BLANK_COST*TU_CELL, d6    ; the blank's time comes out of this VBlank's cells
    move.w  #VRAM_FIX+4*32, (a5)
    move.w  #TEXT_FIX_WORD, d1
    move.w  #TEXT_COLS*32/8-1, d0
.blank:
    rept    8
    move.w  d1, 2(a5)
    endr
    dbra    d0, .blank
Text_NewMarks:                      ; (Text_Stage's end too: the map blank)
    move.w  d7, SHIM_TEXT_VROW
    clr.w   SHIM_TEXT_FIXON         ; blank from here: the cells drawn again set it
    clr.l   SHIM_BOMB_BITS          ; (and the bombs' glyphs drawn again set theirs)
    clr.l   SHIM_BOMB_BITS2
    lea     SHIM_TEXT_USED, a0
    lea     SHIM_TEXT_DIRTY, a1
    lea     TEXT_FIXMASK, a2
    moveq   #TEXT_COLS-1, d0
.mark:
    move.l  (a0)+, d2
    and.l   (a2)+, d2
    or.l    d2, (a1)+
    dbra    d0, .mark
    moveq   #-1, d2                 ; (every column visited: a clean one's bit is cleared there)
    move.l  d2, SHIM_TEXT_COLS
    st      SHIM_TEXT_HUDANY
    rts

; ------------------------------------------------------------------------------
; TEXT_PLACE: one word per cell, column-major (cell (x, y) at word x * 32 + y):
;   TP_FIELD        the fix layer at (x + 4, y + 2 - view/8)
;   TP_SPRITE + k   text sprite k (TEXT_SPR_CELLS[k])
;   else            the fix map address of its fixed place (the HUD), in the field's columns 4-35
; v1.10's HUD (Plan 3 Task 9; tools/framecheck.py HUD) at the original's places, fixed on the
; screen (fix row = text row + 2: Plan 3 Task 10's ruling keeps them there):
;   "SC" + the score's 8 digits, text row 0 x 1-11     -> fix row 2, cols 5-15
;   "HI" + the high score's 8, row 0 x 20-30           -> fix row 2, cols 24-34
;   the lives (character 4 / 0), row 1 x 1-31          -> fix row 3, cols 5-35
;   the bombs (characters 6 over 7 / 0), rows 2-3 x 1-5 -> fix rows 4-5, cols 5-9
; and, with hook group coop, the join prompt's cells (the v1.10 co-op plan's Task 3, coop.asm
; Coop_Prompt; shim.inc COOP_PROMPT_X / _Y / _LEN): row 3 x 20-30 -> fix row 5, cols 24-34; player
; 1's corner's (the plan's final fix wave; COOP_PROMPT1_X): row 3 x 1-11 -> fix row 5, cols 5-15
; (x 1-5 the bombs' already; x 6-11 blank in every one-player screen's reference, as x 20-30). No
; screen of the original prints there but CONFIGURE, whose header ends on (20, 3) at view 0, where
; the fixed place is the field's own (kakushi's header at (10, 2) ends on row 2's x 21,
; at view 16: hence row 3); and player 2's HUD's (the co-op plan's Task 8, coop.asm Coop_Text8 /
; Coop_Score2; docs/notes/v110-graphics.md row 23): its bombs rows 2-3 x 27-31 -> fix rows 4-5, cols
; 31-35, its score row 3 x 15-25 -> fix row 5, cols 19-29 (x 20-25 the prompt's too); its lives on
; row 1, the HUD's row. No one-player screen prints on them in play (CONFIGURE's header at view 0).
; Stage cards ("STAGE n" at (12, 14); the ending's two lines at (9, 14)) and the game over's at
; (11, 16): row 14 cols 8-24 = sprites 0-16, row 16 cols 11-20 = sprites 17-26.
; ------------------------------------------------------------------------------
TP_OF   macro                       ; TPV = the TEXT_PLACE word of cell (TX, TY)
TPV     set     TP_FIELD
    if ((TY=0)&&(((TX>=1)&&(TX<=11))||((TX>=20)&&(TX<=30))))||((TY=1)&&(TX>=1))||(((TY=2)||(TY=3))&&(TX>=1)&&(TX<=5))
TPV     set     VRAM_FIX+(TX+4)*32+TY+2
    endif
    ifd     GRP_coop                ; the join prompts' cells (coop.asm Coop_Prompt*) fixed too:
    if (TY=COOP_PROMPT_Y)&&(TX>=COOP_PROMPT_X)&&(TX<COOP_PROMPT_X+COOP_PROMPT_LEN)
TPV     set     VRAM_FIX+(TX+4)*32+TY+2 ; player 2's corner's,
    endif
    if (TY=COOP_PROMPT_Y)&&(TX>=COOP_PROMPT1_X)&&(TX<COOP_PROMPT1_X+COOP_PROMPT_LEN)
TPV     set     VRAM_FIX+(TX+4)*32+TY+2 ; player 1's (x 1-5 its bombs' already)
    endif                           ; and player 2's HUD's (coop.asm Coop_Text8 / Coop_Score2): its
    if (((TY=2)||(TY=3))&&(TX>=COOP_HUD_EDGE-5)&&(TX<=31))||((TY=COOP_SCORE_Y)&&(TX>=COOP_SCORE_X)&&(TX<=COOP_SCORE_X+10))
TPV     set     VRAM_FIX+(TX+4)*32+TY+2 ; bombs (rows 2-3 x 27-31) and its score (row 3 x 15-25); its
    endif                           ; lives on row 1, the HUD's row already
    endif
    if (TY=14)&&(TX>=8)&&(TX<=24)
TPV     set     TP_SPRITE+TX-8
    endif
    if (TY=16)&&(TX>=11)&&(TX<=20)
TPV     set     TP_SPRITE+17+TX-11
    endif
    if (TPV!=TP_FIELD)&&(TPV<TP_SPRITE)&&((TPV<VRAM_FIX+4*32)||(TPV>=VRAM_FIX+36*32))
    fail    "TEXT_PLACE: a fixed place outside the field's fix columns 4-35"
    endif
    endm

    even
TEXT_PLACE:
TX      set     0
    rept    TEXT_COLS
TY      set     0
    rept    TEXT_ROWS
    TP_OF
    dc.w    TPV
TY      set     TY+1
    endr
TX      set     TX+1
    endr

; Player 2's HUD (two-player plan; coop.asm Coop_Text8 / Coop_Text16) is written only when every
; one of its cells has a fixed place: on the field's fix map it would move with the view (checked
; with hook group coop on: its HUD's columns are coop.asm's)
    ifd     GRP_coop
    if TEXT_P2_HUD
TY      set     1
    rept    2
TX      set     1+COOP_HUD8_DX
    rept    12-2*(TY-1)             ; (row 1: the score's 12, row 2: the lives' 10)
    TP_OF
    if TPV==TP_FIELD
    fail    "TEXT_P2_HUD: a cell of player 2's score or lives has no place (TP_OF)"
    endif
TX      set     TX+1
    endr
TY      set     TY+1
    endr
TY      set     TEXT_BOMB_ROW
    rept    2
TX      set     2*COOP_HUD16_DX
    rept    16
    TP_OF
    if TPV==TP_FIELD
    fail    "TEXT_P2_HUD: a cell of player 2's bombs has no place (TP_OF)"
    endif
TX      set     TX+1
    endr
TY      set     TY+1
    endr
    endif
    endif                           ; (GRP_coop)

; TEXT_FIXMASK: per column x, bit y set when cell (x, y) is on the fix map (TP_FIELD or a fixed
; place: Text_NewRow draws it again after its blank), not on a text sprite
TEXT_FIXMASK:
TX      set     0
    rept    TEXT_COLS
TM      set     0
TY      set     0
    rept    TEXT_ROWS
    TP_OF
    if TPV<TP_SPRITE
TM      set     TM|(1<<TY)
    endif
TY      set     TY+1
    endr
    dc.l    TM
TX      set     TX+1
    endr

; TEXT_HUDROWS (Task 9 fix round 2, review I3; fix round 4: a byte): per column x, bit y set when
; cell (x, y) has a fixed place (the HUD: text rows 0-3): Text_Flush's first walk draws those
TEXT_HUDROWS:
TX      set     0
    rept    TEXT_COLS
TM      set     0
TY      set     0
    rept    TEXT_ROWS
    TP_OF
    if TPV<TP_SPRITE
    if TPV>TP_FIELD
    if TPV!=VRAM_FIX+(TX+4)*32+TY+2
    fail    "TEXT_HUDROWS: a HUD cell's fixed place is fix column x + 4, row y + 2 (Text_Flush .hcell)"
    endif
TM      set     TM|(1<<TY)
    endif
    endif
TY      set     TY+1
    endr
    if TM>=(1<<TEXT_HUD_ROWS)
    fail    "TEXT_HUDROWS: the HUD's cells are on text rows below TEXT_HUD_ROWS (SHIM_TEXT_HUDANY)"
    endif
    dc.b    TM
TX      set     TX+1
    endr
    even

; TEXT_LOWBIT: the number of the lowest set bit of a nonzero byte
TEXT_LOWBIT:
TB      set     0
    rept    256
TL      set     0
    if (TB&$0F)=0
TL      set     TL+4
    endif
    if ((TB>>TL)&3)=0
TL      set     TL+2
    endif
    if ((TB>>TL)&1)=0
TL      set     TL+1
    endif
    dc.b    TL&7
TB      set     TB+1
    endr

    even
; TEXT_SPR_CELLS: per text sprite k: its cell (x * 32 + y), SPR_Y_BASE - its field line, SCB4,
; its dirty bit (byte offset in SHIM_TEXT_DIRTY: x * 4 + 3 - y / 8, bit y & 7)
TSC_SIZE EQU    10
TEXT_SPR_CELLS:
TX      set     8
    rept    17
    dc.w    TX*32+14, SPR_Y_BASE-14*8, (32+8*TX)<<7, TX*4+3-14/8, 14&7
TX      set     TX+1
    endr
TX      set     11
    rept    10
    dc.w    TX*32+16, SPR_Y_BASE-16*8, (32+8*TX)<<7, TX*4+3-16/8, 16&7
TX      set     TX+1
    endr
    if (*-TEXT_SPR_CELLS)!=TEXT_SPR_COUNT*TSC_SIZE
    fail    "TEXT_SPR_CELLS: one entry per text sprite"
    endif
; TEXT_SPR_CELLS_FULL: the same for a squeezed picture: SPR_Y_BASE - its field line's place there, line -
; line / 8 (tools/fullview.py squeeze): row 14 on lines 98-113, row 16 on 112-127
TEXT_SPR_CELLS_FULL:
TX      set     8
    rept    17
    dc.w    TX*32+14, SPR_Y_BASE-14*7, (32+8*TX)<<7, TX*4+3-14/8, 14&7
TX      set     TX+1
    endr
TX      set     11
    rept    10
    dc.w    TX*32+16, SPR_Y_BASE-16*7, (32+8*TX)<<7, TX*4+3-16/8, 16&7
TX      set     TX+1
    endr
