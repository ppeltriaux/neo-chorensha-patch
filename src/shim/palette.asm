; ==============================================================================
; PALETTES: the static colours at the resume (Pal_Init), and v1.10's colours as its blank routine
; uploads them (Pal_Blank, v1.10 Plan 3 Task 7), with the text colours _TPALET2 sets
; (Iocs_TPALET2) and the XC library's palette write (Shim_GPalet). Palette RAM is written only by
; Pal_Init (the resume) and Pal_Blank (the VBlank, never once the display has begun).
;
; Static: palettes.bin (tools/mkgfx.py's) is the whole palette RAM image: black but the side strips'
; colours (palettes 10 and 11, entries 2-15) and the backdrop (palette 255 entry 15, black). Pal_Init
; selects bank 0 and copies it in at every resume (PAL_DATA puts it in P-ROM after the game).
;
; v1.10's colours (docs/notes/v110-graphics.md "Palettes on the Neo Geo"): the game keeps its
; palettes in two buffers and asks the blank routine $5A3A (xsp_vproc_set's, called by the VBlank:
; resume.asm Xsp_Proc) to upload them: when the word $4A11A is set, the 256 graphic colours from
; $4A11C; when $4B51C is set, sprite blocks 1-15 (text/sprite colours 272-511) from $4B53E; the
; routine clears each word it took. Its block copies are register-based ($5A9E, $5AF8: lea $E82000
; / $E82220) and land in unmapped space on the Neo Geo, unpatched. Then, every blank, 15 colours it
; writes with absolute operands, which the link folds into the I/O shadow: colour 1 of sprite
; blocks 1-9 (a ramp of the step counter $4A0CA & $1F), colour 1 of blocks 10 and 11 and graphic
; colours $91, $A1, $D1, $E1 (the low word of $48990, which the routine moves every blank: the
; pulse). Text colour 0 and VC R1 (the flash) are the shadow's too: Flash_Pre / Pal_Flash below
; (Plan 3 Task 9). The text
; colours 1-15 come from _TPALET2, whose one caller ($5204, at each title) passes the words of
; $4B760 (tests/tools/test_link.py test_tpalet2_caller).
;
; Pal_Blank (the VBlank, after the text: resume.asm) latches the two request words before the
; routine runs (it clears them: the game reads them back 0, as on the original), then writes what
; they asked for from the game's own buffers (GV_PAL_GR, GV_PAL_SP, GV_TEXT_PAL: link.py SHIM_VARS),
; in the original's order: the graphic block, the text colours, the sprite block, then the 15 cycle
; words from the shadow. A colour goes to every Neo Geo entry it feeds (gfx.inc PAL_XMAP /
; PAL_XLIST, the art's merged palettes: up to PAL_XMAX entries) as NEO_CHI[w >> 8] |
; NEO_CLO[w & $FF].
;
; The spread. A full upload is too long for one VBlank (PAL_XTOTAL 1,465 graphic entries, 225 sprite
; ones): a request starts a lap (SHIM_PAL_PEND: the blocks asked for, PAL_LAP colours left) that
; visits every X68000 colour once from SHIM_PAL_POS on -- graphic 0-255, text 256-271, sprite
; 272-511 -- writing those of the blocks asked for. Each VBlank's part takes the lines left: at
; least PAL_FLOOR colours whenever PAL_FLOOR_ROOM lines are left (a lap progresses whenever at least
; PAL_FLOOR_ROOM lines are left), then on
; until PAL_STOP (PAL_ROOM lines before the display: the cycle words' room), the line counter read
; every PAL_CHECK colours; it carries on at the next VBlank. A request during a lap renews it
; (PAL_LAP again, from where it stands), so every colour is written from the buffer at least once
; after the last request. A colour of several entries whose first entry already holds its Neo colour
; is skipped (a colour's entries are always written together). The cycle words are written every
; blank after the lap's part, but when fewer than PAL_CW_ROOM lines are left before the display (a
; late VBlank): they are written again from the shadow at the next. So a request's colours reach
; the screen over the VBlanks of one lap where the original shows them at once: during a fade (a
; request a step) the Neo Geo's background colours trail the original's by at most a lap (the
; declared difference: docs/notes/v110-graphics.md).
;
; Entry 0 (transparent on the Neo Geo) is never fed: mkgfx refuses a map that would.
;
; v0.10's per-list colours (PB_PAL: Pal_Build, Pal_Take) are gone (the co-op plan's Task 2: their
; bytes are the co-op's block's): v1.10's lists set none.
; ==============================================================================

X68K_PAL        EQU $00E82000       ; the X68000 palette: graphic 256 words, then text/sprite 256

PAL_PEND_GR     EQU $8000           ; SHIM_PAL_PEND: the graphic block is in the lap under way
PAL_PEND_SP     EQU $4000           ; the sprite block is
PAL_PEND_TX     EQU $2000           ; the text colours 1-15 are (Iocs_TPALET2)
PAL_PEND_BLOCKS EQU PAL_PEND_GR|PAL_PEND_SP|PAL_PEND_TX
PAL_PEND_LEFT   EQU $03FF           ; the lap's colours left to visit
PAL_LAP         EQU 512             ; a lap: every X68000 colour once, from SHIM_PAL_POS on
PAL_GR_END      EQU 256             ; graphic colours 0-255: the graphic block ($4A11C)
PAL_SP_FIRST    EQU 256+16          ; text colours 256-271 ($4B760: 257-271), then sprite colours
                                    ; 272-511: the sprite block ($4B53E)
PAL_CHECK       EQU 4               ; the lap reads the line counter every this many fed colours
PAL_FLOOR       EQU 4               ; fed colours a VBlank's part visits before its first check ...
PAL_FLOOR_ROOM  EQU 7+PAL_CW_ROOM    ; ... when at least this many lines are left before the display
                                    ; (PAL_FLOOR colours, at most 29 entries each, take up to 6
                                    ; lines -- measured, fix round 4: the menus run's frame 1012
                                    ; went from 11 lines left to 5 -- and the line under way, then
                                    ; the cycle words' room: 9 before Task 9 fix round 3 and 11 in
                                    ; it, which left the cycle words out at a stage's first VBlanks)
PAL_ROOM        EQU 10              ; the lap stops this many lines before the display: the
                                    ; cycle words' 5, and PAL_CHECK colours' overrun
PAL_STOP        EQU LSPC_LINE_SHOWN-PAL_ROOM
FLASH_LAP_ROOM  EQU 14              ; (Task 9 fix round 1) on a blank whose flash walk is due
                                    ; (FLASH_PASS) the lap keeps this many more lines for it: a
                                    ; whole walk, 181 entries, takes 13-14 (only on those blanks)
PAL_CW_ROOM     EQU 6               ; the cycle words (up to 5 lines) need this many lines left
PAL_LINES       EQU 36              ; the most raster lines one VBlank's palette work may take, from
                                    ; the blank routine's end (the lap's part takes what Text_Flush
                                    ; left of the 40; tests/tools/test_neo_run.py
                                    ; test_palette_upload_lines)
PAL_UNROLL      EQU 31              ; Pal_Blank's unrolled writes after a colour's first entry
                                    ; (PAL_XMAX - 1 at most: boot.asm)
; The flash (Plan 3 Task 9): SHIM_FLASH's bits (shim.inc)
FLASH_LIT       EQU $0001           ; text colour 0 lit this blank (Flash_Early's, then the shadow's)
FLASH_HIDE      EQU $0002           ; ... with the graphic buffer all black: the chains hidden
FLASH_PASS      EQU $0004           ; a pass ran this blank (lit, or entries to give back)
FLASH_BACKED    EQU $0008           ; the black graphic colours' entries may hold the back
FLASH_MAP       EQU $0010           ; the flash runs unlit, nothing to give back: Flash_Map this blank
FLASH_RLIT      EQU $0020           ; the resume point (the high byte) belongs to a lit pass
FLASH_DONE      EQU $0040           ; the lit pass for this back is whole
FLASH_RUNS      EQU $E000           ; (fix round 3) bits 13-15: the VBlanks running FLASH_WAIT set,
                                    ; for a lit walk or a give-back alike (counted below FLASH_RUN_MAX)
FLASH_RUN_MAX   EQU 2               ; ... at most for lit walks: the next lit one's cells and text
                                    ; are drawn (a give-back at the cap still has its VBlank)
FLASH_WAIT      EQU $0080           ; (fix rounds 2, 3) a walk due: the cells and the text wait
                                    ; this VBlank (Shim_VBlank) -- the flash first (the user's ruling
                                    ; of 2026-11-19: the HUD up to 4 frames late next to a flash)
FLASH_BD_ROOM   EQU 2               ; lines the backdrop's one write needs

; PAL_CW shadow, colour: one cycle word (Pal_Cycle: a0 PALRAM, a3/a4 NEO_CHI/NEO_CLO, a5
; PAL_XLIST, d5.l the word last converted, d2 its Neo Geo colour): the shadow's word into every Neo
; entry X68000 colour `colour` feeds (none: nothing). Uses d0/d1/d6/a6.
PAL_CW macro
    moveq   #0, d0
    move.w  \1, d0
    move.w  PAL_XMAP+2*(\2), d1    ; its list in PAL_XLIST (0: it feeds no entry)
    beq.s   .n\@
    cmp.l   d0, d5
    beq.s   .c\@
    move.l  d0, d5
    bsr     Pal_Conv
.c\@:
    lea     (a5,d1.w), a6
    move.w  (a6)+, d1
    subq.w  #1, d1
.e\@:
    move.w  (a6)+, d0
    move.w  d2, (a0,d0.w)
    dbra    d1, .e\@
.n\@:
    endm

; ------------------------------------------------------------------------------
; Pal_Init (the resume, interrupts masked): palette bank 0, palettes.bin into it. Uses d0-d2/a0-a1.
; ------------------------------------------------------------------------------
Pal_Init:
    move.b  d0, REG_PALBANK0
    lea     PAL_IMAGE, a0
    lea     PALRAM, a1
    move.l  #PALRAM_SIZE, d0
    bra     Shim_Copy

; ------------------------------------------------------------------------------
; Pal_Blank (Shim_VBlank, XSP on with a blank routine: after Text_Flush): the routine's requests
; latched, the routine (Xsp_Proc), the background's heads from the scroll it set (sprites.asm
; Bg_Heads, Task 8: with its lines left), then the lap's part, gpalet's colour and the cycle words
; (Pal_Cycle). Keeps every
; register. The tests (tests/neo/frames.lua) take the read of SHIM_PAL_PEND right after the routine
; as the blank's end, the write of SHIM_PAL_POS (last) as the palette work's.
; ------------------------------------------------------------------------------
Pal_Blank:
    movem.l d0-d7/a0-a6, -(sp)
    moveq   #0, d7
    tst.w   GV_PAL_REQ_GR           ; the routine tests the words so ($5A96, $5AF0)
    beq.s   .nogr
    move.w  #PAL_PEND_GR, d7
    clr.w   SHIM_GPAL_N             ; a graphic upload: gpalet's colour gives way to the buffer's
.nogr:                              ; (as the original's upload overwrites it: fix round 2)
    tst.w   GV_PAL_REQ_SP
    beq.s   .nosp
    ori.w   #PAL_PEND_SP, d7
.nosp:
    bsr     Xsp_Proc                ; XSP's blank routine: it clears the words it took
    bsr     Flash_Pre               ; the flash's state checked against the shadow (Task 9)
    bsr     Bg_Heads                ; the background's heads from the scroll it left in the shadow
                                    ; (sprites.asm, Task 8: with BG_HEADS_ROOM lines left; hidden
                                    ; for a lit flash over a black buffer: FLASH_HIDE)
    move.w  SHIM_PAL_PEND, d5
    tst.w   d7
    beq.s   .latched
    andi.w  #PAL_PEND_BLOCKS, d5
    or.w    d7, d5
    ori.w   #PAL_LAP, d5            ; a lap from where it stands: every colour once
    move.w  d5, SHIM_PAL_PEND
.latched:
    move.w  SHIM_PAL_POS, d4
    lea     PALRAM, a0
    lea     NEO_CHI, a3
    lea     NEO_CLO, a4
    lea     PAL_XLIST, a5
    move.w  d5, d7
    andi.w  #PAL_PEND_BLOCKS, d7    ; d7: the blocks of the lap
    andi.w  #PAL_PEND_LEFT, d5      ; d5: its colours left
    beq     Pal_Cycle
    bsr     Text_Left
    btst    #2, SHIM_FLASH+1        ; (FLASH_PASS: the flash's walk due, Flash_Early -- the lap only
    beq.s   .floor                  ; in the lines beyond FLASH_LAP_ROOM, its own .check)
    subi.w  #FLASH_LAP_ROOM, d0
.floor:
    cmpi.w  #PAL_FLOOR_ROOM, d0
    blt     Pal_Cycle               ; too late for this VBlank: the lap waits
    moveq   #PAL_FLOOR+1, d6        ; d6: fed colours until the next look at the line counter
.region:
    cmpi.w  #PAL_LAP, d4
    blo.s   .inlap
    moveq   #0, d4
.inlap:
    cmpi.w  #PAL_GR_END, d4
    bhs.s   .notgr
    move.w  #PAL_GR_END, d3         ; the graphic block's colours
    lea     GV_PAL_GR, a1
    tst.w   d7                      ; (PAL_PEND_GR: bit 15)
    bmi.s   .run
    bra.s   .skip
.notgr:
    cmpi.w  #PAL_SP_FIRST, d4
    bhs.s   .sprite
    move.w  #PAL_SP_FIRST, d3       ; the text colours: 257-271 from GV_TEXT_PAL; 256 (text colour
    lea     GV_TEXT_PAL-2*(PAL_GR_END+1), a1   ; 0, the flash's back) feeds no entry, so its
                                    ; word (GV_TEXT_PAL - 2, not the game's) is never read: mkgfx's
                                    ; PAL_XFEED_T0 is 0 (boot.asm fails the build otherwise); the
                                    ; backdrop takes it from the shadow (Pal_Flash, Task 9)
    btst    #13, d7                 ; (PAL_PEND_TX)
    bne.s   .run
    bra.s   .skip
.sprite:
    move.w  #PAL_LAP, d3            ; the sprite block's
    lea     GV_PAL_SP-2*PAL_SP_FIRST, a1
    btst    #14, d7                 ; (PAL_PEND_SP)
    bne.s   .run
.skip:
    sub.w   d4, d3                  ; to the region's end, or the lap's
    cmp.w   d5, d3
    bls.s   .skipn
    move.w  d5, d3
.skipn:
    add.w   d3, d4
    sub.w   d3, d5
    bne.s   .region
    bra     .lapdone
.run:
    sub.w   d4, d3                  ; d3: the run's colours, to the region's end or the lap's
    cmp.w   d5, d3
    bls.s   .runn
    move.w  d5, d3
.runn:
    sub.w   d3, d5                  ; (those not visited go back: .stop)
    move.w  d4, d0
    add.w   d0, d0
    adda.w  d0, a1                  ; a1: the buffer's word of colour d4
    lea     PAL_XMAP, a2
    adda.w  d0, a2                  ; a2: its list (and the cursor: d4 from a2 at the run's end)
    subq.w  #1, d3
.colour:
    move.w  (a2)+, d1               ; the colour's list in PAL_XLIST (0: it feeds no entry)
    beq     .none
    subq.w  #1, d6
    beq.s   .check
.go:
    moveq   #0, d0
    move.b  (a1)+, d0               ; the colour's high byte
    add.w   d0, d0
    move.w  (a3,d0.w), d2
    moveq   #0, d0
    move.b  (a1)+, d0               ; its low byte
    add.w   d0, d0
    or.w    (a4,d0.w), d2           ; d2: the Neo Geo colour
    cmpi.w  #$8000, d2              ; (word 0: while the flash is lit, a graphic colour takes the
    beq.s   .black                  ; back: Task 9 fix round 1)
.colnow:
    lea     (a5,d1.w), a6
    move.w  (a6)+, d1               ; its entries (1 .. PAL_XMAX)
    move.w  (a6)+, d0               ; the first's palette RAM offset
    subq.w  #1, d1
    bne.s   .many
    move.w  d2, (a0,d0.w)           ; one entry: written, no compare (it would cost as much)
    dbra    d3, .colour
    bra.w   .runend
.black:
    bsr     Lap_Black               ; (word 0: while lit, the back -- fix round 2, review C1)
    bra.s   .colnow
.check:
    moveq   #PAL_CHECK, d6
    move.w  REG_LSPCMODE, d0        ; the line counter (bits 15-7)
    btst    #2, SHIM_FLASH+1        ; (FLASH_PASS: FLASH_LAP_ROOM more lines kept for the walk)
    beq.s   .plain
    cmpi.w  #(PAL_STOP-FLASH_LAP_ROOM)<<7, d0
    blo.s   .go
    cmpi.w  #LSPC_LINE_VBL<<7, d0
    bhs.s   .go
    bra     .stop
.plain:
    cmpi.w  #PAL_STOP<<7, d0
    blo.s   .go                     ; $0F8 .. PAL_STOP - 1: the blank's second part
    cmpi.w  #LSPC_LINE_VBL<<7, d0
    bhs.s   .go                     ; $1F0 ..: its first part
    bra     .stop                   ; PAL_STOP ..: the rest at the next VBlank
.none:
    addq.l  #2, a1
    dbra    d3, .colour
    bra.w   .runend
.many:
    cmp.w   (a0,d0.w), d2
    beq.w   .next                   ; already that colour: all its entries are
    move.w  d2, (a0,d0.w)
    moveq   #PAL_UNROLL, d0         ; the rest, unrolled: PAL_UNROLL - (n - 1) writes skipped
    sub.w   d1, d0
    add.w   d0, d0
    move.w  d0, d1
    add.w   d0, d0
    add.w   d1, d0                  ; x 6, the bytes of a write
    jmp     .writes(pc,d0.w)
.writes:
    rept    PAL_UNROLL
    move.w  (a6)+, d0
    move.w  d2, (a0,d0.w)
    endr
.writes_end:
    if .writes_end-.writes!=PAL_UNROLL*6
    fail "palette.asm Pal_Blank: an unrolled write is not 6 bytes"
    endif
.next:
    dbra    d3, .colour
.runend:
    move.l  a2, d4
    subi.l  #PAL_XMAP, d4
    lsr.w   #1, d4                  ; the colour after the run's last
    tst.w   d5
    bne     .region
.lapdone:
    moveq   #0, d7                  ; every block asked for written since its request
    bra.s   .store
.stop:
    subq.l  #2, a2                  ; the colour not visited
    move.l  a2, d4
    subi.l  #PAL_XMAP, d4
    lsr.w   #1, d4
    addq.w  #1, d3                  ; the run's colours not visited, colour d4 the first,
    add.w   d3, d5                  ; back to the lap
.store:
    or.w    d7, d5
    move.w  d5, SHIM_PAL_PEND
    ; (falls into Pal_Cycle)

; Pal_Cycle (Pal_Blank's end: d4 the lap's cursor): the 15 cycle words, every blank, from the shadow
; (the routine's: colour 1 of sprite blocks 1-9, the ramp; of blocks 10 and 11 and graphic colours
; $91, $A1, $D1, $E1, the pulse; text colour 0 at IOSH_E82200 is the flash's: Task 9) -- but not
; once fewer than PAL_CW_ROOM lines are left before the display; then SHIM_PAL_POS and return.
Pal_Cycle:
    bsr     Pal_Back                ; the backdrop from the shadow's text colour 0 (Task 9 fix round
                                    ; 1: before the late check, with FLASH_BD_ROOM lines)
    bsr     Text_Left
    cmpi.w  #PAL_CW_ROOM, d0
    blt     .late                   ; a late VBlank: the shadow's words again at the next
    move.w  SHIM_GPAL_N, d1         ; gpalet's colour (Shim_GPalet): into the entries it feeds,
    bpl.s   .nogp                   ; every blank after the lap's part until a graphic request is
    andi.w  #$00FF, d1              ; latched -- so a lap in flight never leaves the buffer's word
                                    ; over it, as on the original, where gpalet comes after the
                                    ; upload (Task 8 fix rounds 1, 2: graphic colour 1, the name
                                    ; entry's solid page)
    add.w   d1, d1
    lea     PAL_XMAP, a6
    move.w  (a6,d1.w), d1
    beq.s   .nogp
    moveq   #0, d0
    move.w  SHIM_GPAL_C, d0
    bsr     Pal_Conv
    lea     (a5,d1.w), a6
    move.w  (a6)+, d1
    subq.w  #1, d1
.gpe:
    move.w  (a6)+, d0
    move.w  d2, (a0,d0.w)
    dbra    d1, .gpe
.nogp:
    move.l  #$10000, d5             ; the word last converted (none yet)
    PAL_CW  IOSH_E82222, 256+16*1+1
    PAL_CW  IOSH_E82242, 256+16*2+1
    PAL_CW  IOSH_E82262, 256+16*3+1
    PAL_CW  IOSH_E82282, 256+16*4+1
    PAL_CW  IOSH_E822A2, 256+16*5+1
    PAL_CW  IOSH_E822C2, 256+16*6+1
    PAL_CW  IOSH_E822E2, 256+16*7+1
    PAL_CW  IOSH_E82302, 256+16*8+1
    PAL_CW  IOSH_E82322, 256+16*9+1
    PAL_CW  IOSH_E82342, 256+16*10+1
    PAL_CW  IOSH_E82362, 256+16*11+1
    PAL_CW  IOSH_E82122, $91
    PAL_CW  IOSH_E82142, $A1
    PAL_CW  IOSH_E821A2, $D1
    PAL_CW  IOSH_E821C2, $E1
    bsr     Pal_Flash               ; the flash's pulse colours and a cut pass's rest (Task 9: after
                                    ; the lap and the cycle words, which would cover them)
.late:
    move.w  d4, SHIM_PAL_POS        ; the palette work's end (the tests)
    btst    #4, SHIM_FLASH+1        ; (FLASH_MAP: the flash's map, ahead of its lit blanks -- no
    beq.s   .nomap                  ; VRAM, no palette RAM: after the palette work, into the
    bsr     Flash_Map               ; display if it must)
.nomap:
    movem.l (sp)+, d0-d7/a0-a6
    rts

; Lap_Black (Pal_Blank's lap, a colour of word 0: a1 past its word, d2 $8000, a0 PALRAM): d2 = the
; back when the flash is lit, the chains not hidden, and the colour is a graphic one in
; SHIM_FLASH_MAP (black when the map was made: the walk's colours, which the give-back restores);
; else d2 as it is. Uses d0/a6.
Lap_Black:
    move.b  SHIM_FLASH+1, d0        ; lit, the chains not hidden (FLASH_HIDE: nothing takes the back,
    andi.b  #FLASH_LIT|FLASH_HIDE, d0   ; nothing is given back -- fix round 2, review C1)
    cmpi.b  #FLASH_LIT, d0
    bne.s   .keep
    cmpa.l  #GV_PAL_GR, a1          ; (a graphic colour: a1 past its word in GV_PAL_GR)
    bls.s   .keep
    cmpa.l  #GV_PAL_GR+2*PAL_GR_END, a1
    bhi.s   .keep
    move.l  a1, d0                  ; its index: in the map (black when the map was made: the
    subi.l  #GV_PAL_GR+2, d0        ; walk's colours, given back with them) -- else black stays
    lsr.w   #1, d0                  ; black, as the walk leaves it
    move.w  d0, -(sp)
    lsr.w   #3, d0
    lea     SHIM_FLASH_MAP, a6
    adda.w  d0, a6
    move.w  (sp)+, d0
    btst    d0, (a6)                ; (bit index & 7 of byte index >> 3)
    beq.s   .keep
    move.w  PAL_BACKDROP*32+30(a0), d2   ; the back (Flash_Early wrote the backdrop this blank)
.keep:
    rts

; Pal_Back (Pal_Cycle): the backdrop = the shadow's text colour 0 converted, with FLASH_BD_ROOM lines
; left (Flash_Early wrote it ahead from the counter; this is the routine's own word). Uses d0/d2/d6.
Pal_Back:
    bsr     Text_Left
    cmpi.w  #FLASH_BD_ROOM, d0
    blt.s   .late
    moveq   #0, d0
    move.w  IOSH_E82200, d0
    bsr     Pal_Conv
    move.w  d2, PAL_BACKDROP*32+30(a0)
.late:
    rts

; Pal_Conv: d2.w = the Neo Geo colour of X68000 colour d0.w (NEO_CHI[w >> 8] | NEO_CLO[w & $FF];
; a3 NEO_CHI, a4 NEO_CLO). Uses d0/d6.
Pal_Conv:
    move.w  d0, d6
    lsr.w   #8, d6
    add.w   d6, d6
    move.w  (a3,d6.w), d2
    andi.w  #$FF, d0
    add.w   d0, d0
    or.w    (a4,d0.w), d2
    rts

; ------------------------------------------------------------------------------
; The screen flash (Plan 3 Task 9). While the flash counter $4A0BE runs 1-10 the blank routine
; writes VC R1 (its low byte | $1200 or $0600) and text colour 0 ($E82200: black, or $D6BE / $52BE
; at the counter's 3, 4, 8, 9) from its table, a blank each; both land in the I/O shadow. What the
; original shows for a lit text colour 0 (the reference renderer, tools/x68k_render.py, checked
; against MAME's screen): the back, text colour 0, where nothing is drawn and where a graphic
; page's pixel has a black colour (word 0); the sprites in front of the text ($06xx). On the Neo
; Geo the backdrop (palette PAL_BACKDROP entry 15) is the back, black ($8000, palettes.bin's) when
; text colour 0 is, and while lit every entry a black graphic colour feeds takes the back (given
; back, the colour's own word converted, at the first blank unlit); with the whole graphic buffer
; black (the ending's switch, $D7E4) the chains are hidden instead (FLASH_HIDE: Bg_Heads; their
; 1,457 entries would not fit a blank). The layer order has no Neo Geo counterpart: the fix layer
; and the text sprites stay in front of the sprites (the user's ruling of 2026-11-18: declared).
; Fix round 1 (the user's ruling B): the pass has first claim on the VBlank after the sprite upload
; (Flash_Early decides it right after Spr_Upload -- the routine's text colour 0 for this blank is
; known ahead from the counter and its table, GV_FLASH / GV_FLASH_TBL -- and sets FLASH_PASS: the
; cells and the text wait, the lap keeps FLASH_LAP_ROOM lines for it; Pal_Flash walks right after
; the cycle words, so the pulse's and the text colours' words are never late); a pass cut by the display
; goes on from where it stopped (SHIM_FLASH's high byte: the map's byte) while its target holds
; (the same back, or the give-back); while lit the lap writes the back for a black graphic colour
; (Pal_Blank's .black), so it never undoes the pass. Which colours are black is found ahead
; (SHIM_FLASH_MAP, Flash_Map): at every blank the flash runs unlit (the counter, read after the
; blank routine moved it, not 0) and nothing is to give back, the bitmap of the fed graphic
; colours of word 0 (the pulse's four left out: their word is the shadow's) -- a scan of the buffer
; that touches no VRAM or palette RAM, so it runs after the rest of the blank's work.
; ------------------------------------------------------------------------------
; Flash_Early (Shim_VBlank, after Spr_Upload, before Bg_Flush; only when the blank routine will
; run): this blank's text colour 0 as the routine will leave it -- the counter's table entry while
; the counter runs, else the shadow's -- then SHIM_FLASH's flags for the blank, the backdrop (with
; FLASH_BD_ROOM lines left) and FLASH_PASS when a walk is due (Pal_Flash walks). Keeps every
; register.
Flash_Early:
    tst.w   GV_FLASH                ; no flash and nothing left of one: nothing to do (fix round 2)
    bne.s   .run
    tst.w   SHIM_FLASH
    bne.s   .run
    rts
.run:
    movem.l d0-d7/a0-a6, -(sp)
    move.w  GV_FLASH, d0            ; the counter the routine will use
    beq.s   .shadow
    cmpi.w  #10, d0
    bhi.s   .shadow
    add.w   d0, d0
    add.w   d0, d0
    lea     GV_FLASH_TBL, a0
    move.w  2(a0,d0.w), d1          ; text colour 0 of its entry
    bra.s   .have
.shadow:
    move.w  IOSH_E82200, d1         ; (no flash: the routine leaves it)
.have:
    lea     PALRAM, a0
    lea     NEO_CHI, a3
    lea     NEO_CLO, a4
    lea     PAL_XLIST, a5
    moveq   #0, d0
    move.w  d1, d0
    bsr     Pal_Conv                ; d2: the back (black: $8000)
    move.w  PAL_BACKDROP*32+30(a0), d3   ; the backdrop as it stands (last blank's)
    bsr     Text_Left
    cmpi.w  #FLASH_BD_ROOM, d0
    blt.s   .nobd
    move.w  d2, PAL_BACKDROP*32+30(a0)
.nobd:
    move.w  SHIM_FLASH, d7
    andi.w  #$FF00|FLASH_BACKED|FLASH_RLIT|FLASH_DONE, d7
    tst.w   d1
    beq.s   .unlit
    ori.w   #FLASH_LIT, d7
    lea     GV_PAL_GR, a1           ; the graphic buffer all black? (the first non-zero long ends it)
    move.w  #PAL_GR_END/2-1, d0
.zero:
    tst.l   (a1)+
    dbne    d0, .zero
    bne.s   .some
    ori.w   #FLASH_HIDE, d7         ; all black: the chains hidden, no pass, nothing to give back
    bra     .nopass
.some:
    ori.w   #FLASH_BACKED, d7       ; (the entries may hold the back from here)
    btst    #5, d7                  ; (FLASH_RLIT) the resume point a lit pass's with this back?
    beq.s   .relit
    cmp.w   d3, d2
    bne.s   .relit
    btst    #6, d7                  ; (FLASH_DONE) already whole
    bne     .nopass
    bra.s   .pass
.relit:
    andi.w  #FLASH_RUNS|$00FF&~FLASH_DONE, d7  ; from the map's start, for this back
    ori.w   #FLASH_RLIT, d7
    bra.s   .pass
.unlit:
    btst    #3, d7                  ; (FLASH_BACKED) entries to give back?
    bne.s   .giveb
    moveq   #0, d7                  ; none: nothing kept (the next lit blank starts a walk afresh;
    bra.s   .store                  ; with the counter at 0 the fast exit from the next blank on)
.giveb:
    btst    #5, d7
    beq.s   .give                   ; (the resume point a give-back's already)
    andi.w  #FLASH_RUNS|$00FF&~(FLASH_RLIT|FLASH_DONE), d7
.give:
.pass:
    ori.w   #FLASH_PASS, d7         ; a walk due: the cells and the text wait (FLASH_WAIT) unless
    move.w  d7, d0                  ; they waited FLASH_RUN_MAX VBlanks running (FLASH_RUNS: the
    andi.w  #FLASH_RUNS, d0         ; count, of lit walks and give-backs) -- then a lit blank leaves
    cmpi.w  #FLASH_RUN_MAX<<13, d0  ; them this one and the count starts again (fix round 3, the
    blo.s   .wait                   ; user's ruling of 2026-11-19) -- but a give-back always has the
    btst    #0, d7                  ; VBlank (rule B: it ends on the first unlit frame). So up to
    bne.s   .runout                 ; FLASH_RUN_MAX + 1 VBlanks wait in a row (2 lit and the
                                    ; give-back), and what queued up meanwhile then drains at the
                                    ; text's rate: no bound on the HUD's lag follows from the cap
                                    ; alone (measured: test_text_lag)
    bra.s   .waitn
.wait:
    addi.w  #1<<13, d7
.waitn:
    ori.w   #FLASH_WAIT, d7
    bra.s   .store
.runout:
    andi.w  #~FLASH_RUNS&$FFFF, d7
    bra.s   .store
.nopass:
    andi.w  #~FLASH_RUNS&$FFFF, d7  ; (no walk: the count starts again)
    ; the walk due: the lap keeps FLASH_LAP_ROOM lines for it
                                    ; (Pal_Blank); Pal_Flash walks right after the cycle words, which
                                    ; the routine's words feed (the pulse never late), to 2 lines
                                    ; before the display (fix round 1, the user's ruling B); the
                                    ; cells and the text wait (FLASH_WAIT: fix round 3, the user's
                                    ; ruling on review I3 -- the flash first)
.store:
    move.w  d7, SHIM_FLASH
    movem.l (sp)+, d0-d7/a0-a6
    rts

; Flash_Pre (Pal_Blank, right after the blank routine, before Bg_Heads): FLASH_MAP for this blank --
; the flash runs (its counter, moved by the routine, not 0), unlit, with nothing to give back -- and
; the flags checked against the shadow the routine left (they agree: the routine's entry is the one
; Flash_Early read; FLASH_LIT follows the shadow if not). Keeps every register.
Flash_Pre:
    move.l  d0, -(sp)
    move.w  SHIM_FLASH, d0
    andi.w  #~(FLASH_MAP|FLASH_LIT), d0
    tst.w   IOSH_E82200
    beq.s   .unlit
    ori.w   #FLASH_LIT, d0
    bra.s   .store
.unlit:
    andi.w  #~FLASH_HIDE, d0
    btst    #3, d0                  ; (FLASH_BACKED)
    bne.s   .store
    tst.w   GV_FLASH
    beq.s   .store
    ori.w   #FLASH_MAP, d0
.store:
    move.w  d0, SHIM_FLASH
    move.l  (sp)+, d0
    rts

; Pal_Flash (Pal_Cycle, after the cycle words: a0 PALRAM, a3/a4 NEO_CHI/NEO_CLO, a5 PAL_XLIST): while
; lit, the pulse's four colours whose shadow word is 0 take the back (after Pal_Cycle's write); the
; walk Flash_Early found due (FLASH_PASS) runs from its resume point (Flash_Walk) to 2 lines before
; the display. Uses d0-d3/d5-d7/a1/a6 (d4
; kept).
FLASH_PW macro
    tst.w   \1
    bne.s   .n\@
    move.w  PAL_XMAP+2*(\2), d1
    bsr     Flash_Entries
    bne     .cut
.n\@:
    endm

Pal_Flash:
    move.w  SHIM_FLASH, d7
    btst    #1, d7                  ; (FLASH_HIDE: nothing drawn of the pages)
    bne     .done
    move.w  PAL_BACKDROP*32+30(a0), d5   ; the back (the backdrop, this blank's)
    btst    #0, d7                  ; (FLASH_LIT)
    beq.s   .unlit
    move.w  d5, d2
    FLASH_PW IOSH_E82122, $91
    FLASH_PW IOSH_E82142, $A1
    FLASH_PW IOSH_E821A2, $D1
    FLASH_PW IOSH_E821C2, $E1
    btst    #6, d7                  ; (FLASH_DONE)
    bne.s   .done
    bra.s   .walk
.unlit:
    btst    #3, d7                  ; (FLASH_BACKED: a give-back not finished)
    beq.s   .done
.walk:
    bsr     Flash_Walk
    move.w  d7, SHIM_FLASH
.done:
.cut:
    rts

; Flash_Walk (Flash_Early, Pal_Flash: d7 SHIM_FLASH's word, d5 the back; a0 PALRAM, a3/a4, a5): the
; map from its byte in d7's high byte on: each colour takes the back while lit (FLASH_LIT) if its
; word is still 0, else its own word converted (the give-back), as far as the lines allow. Cut:
; d7's high byte the byte to go on from. Whole: the high byte 0 and FLASH_DONE (lit), or FLASH_BACKED
; cleared (the give-back). Uses d0-d3/d6/a1-a2/a6.
Flash_Walk:
    move.w  d7, d3
    lsr.w   #8, d3                  ; the map's byte to begin with
    andi.w  #$1F, d3                ; (bits 13-15: FLASH_RUNS)
    lea     SHIM_FLASH_MAP, a1
    adda.w  d3, a1
    lea     GV_PAL_GR, a2
    move.w  d3, d0
    lsl.w   #4, d0                  ; (8 colours' words a byte)
    adda.w  d0, a2
    subi.w  #PAL_GR_END/8-1, d3
    neg.w   d3                      ; the bytes left - 1
.byte:
    moveq   #0, d6
    move.b  (a1)+, d6
    bne.s   .bits
.nextbyte:
    lea     16(a2), a2              ; (8 colours' words)
    dbra    d3, .byte
    andi.w  #FLASH_RUNS|$00FF, d7   ; whole: from the start next time
    btst    #0, d7
    beq.s   .given
    ori.w   #FLASH_DONE, d7
    rts
.given:
    andi.w  #~(FLASH_BACKED|FLASH_DONE), d7
    rts
.cut:
    move.w  #PAL_GR_END/8-1, d0     ; the byte to go on from: this one
    sub.w   d3, d0
    lsl.w   #8, d0
    andi.w  #FLASH_RUNS|$00FF, d7
    or.w    d0, d7
    rts
.bits:
    lea     TEXT_LOWBIT, a6
    move.b  (a6,d6.w), d0           ; the byte's lowest colour
    bclr    d0, d6
    ext.w   d0
    add.w   d0, d0                  ; x 2: its word in the buffer (a2: the byte's first colour's)
    move.w  (a2,d0.w), d1           ; its word now
    btst    #0, d7
    beq.s   .give
    tst.w   d1                      ; lit: the back while its word is 0
    bne.s   .nextbit
    move.w  d5, d2
    bra.s   .write
.give:
    move.w  #$8000, d2              ; given back: its word converted -- still 0 (the usual case):
    tst.w   d1                      ; black, $8000 (NEO_CHI[0] | NEO_CLO[0])
    beq.s   .write
    movem.l d0/d6, -(sp)            ; (Pal_Conv uses d0/d6)
    moveq   #0, d0
    move.w  d1, d0
    bsr     Pal_Conv
    movem.l (sp)+, d0/d6
.write:
    move.l  a2, d1                  ; its list: PAL_XMAP + its index x 2
    subi.l  #GV_PAL_GR, d1
    add.w   d0, d1
    lea     PAL_XMAP, a6
    move.w  (a6,d1.w), d1
    bsr     Flash_Entries
    bne.s   .cut
.nextbit:
    tst.b   d6
    bne     .bits
    bra     .nextbyte

; Flash_Map (Pal_Cycle's end, a blank the flash runs unlit with nothing to give back: FLASH_MAP):
; SHIM_FLASH_MAP = the fed graphic colours (PAL_XMAP not 0) of word 0 in the buffer, the pulse's four
; left out; left as it is when the whole buffer is black (FLASH_HIDE's case: no pass reads it).
; Touches no VRAM or palette RAM: no line guard (about 4,600 cycles of scan, after the palette work).
; Uses d0-d1/d3/d6/a1-a2/a6.
Flash_Map:
    lea     GV_PAL_GR, a1           ; all black: no map (the lit blanks hide the chains)
    move.w  #PAL_GR_END/2-1, d3
.zero:
    tst.l   (a1)+
    dbne    d3, .zero
    beq.s   .end
    lea     SHIM_FLASH_MAP, a6
    moveq   #PAL_GR_END/32-1, d0
.clr:
    clr.l   (a6)+
    dbra    d0, .clr
    lea     GV_PAL_GR, a1
    lea     PAL_XMAP, a2
    move.w  #PAL_GR_END-1, d3
.scan:
    tst.w   (a1)+
    dbeq    d3, .scan               ; to the next colour of word 0, or the end
    bne.s   .end
    move.l  a1, d1
    subi.l  #GV_PAL_GR+2, d1        ; its index x 2
    tst.w   (a2,d1.w)
    beq.s   .next                   ; it feeds no entry
    cmpi.w  #2*$91, d1              ; the pulse's colours: the shadow's word (Pal_Flash)
    beq.s   .next
    cmpi.w  #2*$A1, d1
    beq.s   .next
    cmpi.w  #2*$D1, d1
    beq.s   .next
    cmpi.w  #2*$E1, d1
    beq.s   .next
    lsr.w   #1, d1                  ; the colour: byte c >> 3, bit c & 7 (TEXT_LOWBIT's order)
    move.w  d1, d6
    lsr.w   #3, d6
    lea     SHIM_FLASH_MAP, a6
    bset    d1, (a6,d6.w)           ; (bset on memory: the bit number mod 8)
.next:
    dbra    d3, .scan
.end:
    rts

; Flash_Entries (Pal_Flash): d2 into the entries of list d1 (0: none; a0 PALRAM, a5 PAL_XLIST), the
; line counter first: Z clear (bne) when fewer than FLASH_COLOUR_LINES lines are left before the
; display (a colour's entries, PAL_XMAX at most, about 700 cycles, fit in the line after the one
; under way), nothing written. Uses d0-d1/a6.
FLASH_COLOUR_LINES EQU 2
Flash_Entries:
    move.w  REG_LSPCMODE, d0
    cmpi.w  #(LSPC_LINE_SHOWN-FLASH_COLOUR_LINES)<<7, d0
    blo.s   .ok
    cmpi.w  #LSPC_LINE_VBL<<7, d0
    blo     .late
.ok:
    tst.w   d1
    beq     .none
    lea     (a5,d1.w), a6
    move.w  (a6)+, d1
    move.w  (a6)+, d0               ; the first
    move.w  d2, (a0,d0.w)
    subq.w  #1, d1
    beq     .none
    moveq   #PAL_UNROLL, d0         ; the rest, unrolled (as Pal_Blank's)
    sub.w   d1, d0
    add.w   d0, d0
    move.w  d0, d1
    add.w   d0, d0
    add.w   d1, d0                  ; x 6
    jmp     .writes(pc,d0.w)
.writes:
    rept    PAL_UNROLL
    move.w  (a6)+, d0
    move.w  d2, (a0,d0.w)
    endr
.none:
    moveq   #0, d0                  ; Z set: go on
    rts
.late:
    moveq   #1, d0                  ; Z clear
    rts

; ------------------------------------------------------------------------------
; Shim_GPalet (link.py SHIM_ENTRIES GPalet: the XC library's palette write $39788, called by
; $39764(n, colour)'s _SUPER wrapper with d1 = n, d2 = colour): d0 = 0 and a0 = $E82000 + 2n, as
; the original's write path leaves them (n above 255: d0 = -1, as in its 256-colour modes). The
; colour goes to palette RAM at every blank from the next (SHIM_GPAL_N / SHIM_GPAL_C, Pal_Cycle,
; after the lap's part) until a graphic request is latched (Pal_Blank); interrupts masked while
; the two change. Its three callers pass colour 1 (0 or $FFFF, never -1 for a read:
; test_link.py test_gpalet_never_reads), which since Task 8 fix round 1 feeds the name entry's solid
; page (gfx.inc PAL_SOLID entry 1; boot.asm checks PAL_XFEED_G1). The VC R0 mode check ($3978E) is
; left out: colour 1 passes it in every mode but the 65,536-colour one, which v1.10 never sets.
; Keeps d1-d7/a1-a6.
; ------------------------------------------------------------------------------
Shim_GPalet:
    lea     X68K_PAL, a0
    cmpi.w  #255, d1
    bhi.s   .range
    moveq   #0, d0
    move.w  d1, d0
    add.w   d0, d0
    adda.l  d0, a0
    move.w  sr, -(sp)
    ori.w   #$0700, sr
    move.w  d2, SHIM_GPAL_C
    move.w  d1, SHIM_GPAL_N
    ori.w   #$8000, SHIM_GPAL_N
    move.w  (sp)+, sr
    moveq   #0, d0
    rts
.range:
    moveq   #-1, d0
    rts

; ------------------------------------------------------------------------------
; Iocs_TPALET2 (IOCS $14: d1 = text colour 0-15, d2 = its colour, -1 to read it): the text colours
; go to palette RAM in the VBlank. Its one caller ($5204, at each title) sets colours 1-15 from the
; words of $4B760 (test_link.py test_tpalet2_caller), so the call asks Pal_Blank's lap for the text
; colours (PAL_PEND_TX, the lap renewed) and the lap writes 257-271 from GV_TEXT_PAL: PAL_TEXT
; entries 2-4 and 6-15 (0, the flash's back, is Task 9's; 1 and 5, which the font never uses, are
; player 2's HUD: fed by no colour). Interrupts masked while SHIM_PAL_PEND changes (the VBlank
; rewrites it). d0 = 0, as before (the read, which no caller asks for, reads nothing).
; ------------------------------------------------------------------------------
Iocs_TPALET2:
    cmpi.l  #-1, d2
    beq.s   .read
    move.w  sr, d1
    ori.w   #$0700, sr
    move.w  SHIM_PAL_PEND, d0
    andi.w  #PAL_PEND_BLOCKS, d0
    ori.w   #PAL_PEND_TX|PAL_LAP, d0
    move.w  d0, SHIM_PAL_PEND
    move.w  d1, sr
.read:
    moveq   #0, d0
    rts

Pal_TPalet2_End:                    ; (tests/neo/frames.lua: _TPALET2's code ends here)
; (v0.10's Pal_Build and Pal_Take, the per-list colours -- PB_PAL, which a list built and the VBlank
; wrote with it -- were here: v0.10's ramps came through xsp_wpoke, which v1.10's XSP does not have,
; its blank routine $5A3A writes the palette, Pal_Blank above. The co-op plan's Task 2 removed them.)

; ------------------------------------------------------------------------------
; PAL_DATA (boot.asm, after game.asm): palettes.bin in P-ROM above the game's pieces.
; ------------------------------------------------------------------------------
PAL_DATA macro
    org     (LINKDATA_END+15)&$FFFFF0
PAL_IMAGE:
    incbin  "palettes.bin"
PAL_IMAGE_END:
    if PAL_IMAGE_END-PAL_IMAGE!=PALRAM_SIZE
    fail "palettes.bin is not a whole palette bank (8 KB)"
    endif
    if PAL_IMAGE_END>$100000
    fail "palettes.bin does not fit in the 1 MB P-ROM"
    endif
    endm
; (v0.10 also checked PAL_MAX >= PAL_XMAX * 13, the ramp words a list could set. v1.10's lists set
; none (PB_PAL is gone). v1.10's colours go through Pal_Blank: its unrolled writes take
; PAL_XMAX - 1 at most, which boot.asm checks.)
