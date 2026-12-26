; ==============================================================================
; CONFIGURE ON THE PORT (v0.10 Plan 5 Task 5; v1.10 Plan 5 Task 3: docs/notes/v110-cabinet.md "The
; hook plan", the spec docs/superpowers/specs/2026-12-02-v110-plan5-cabinet-design.md). v1.10's
; CONFIGURE ($238C-$294A) runs as it is, less five of its thirteen lines: SCREEN, XSP MODE, the XSP
; and the stick rotation options and the SELECT option go (the port stays in the start-up's XSP
; MODE, screen and SELECT option: their variables the snapshot's), AUTO FIRE takes SCREEN's place,
; FULL VIEW XSP MODE's (the FULL VIEW plan's Task 2, docs/notes/v110-fullview.md), and the lines
; below close up in the original's order: GAME LEVEL, AUTO FIRE, FULL VIEW, the swap, MUTE SE, MUTE
; BGM, SE TEST, MUSIC TEST, the score reset, exit (link.py config_port_rows: game.inc
; CONFIG_ROW_<NAME>, rows 6-24).
; link.py's TITLE_CODE renumbers the menu: the cursor's three limits at 9 and the dispatch's entries
; 3-9 the kept handlers', so the cursor (d3) is the port's line on its row, (d3 + 3) x 2, and the
; other handlers are never reached; the five's value prints are nops, the values that move print on
; their port rows (CONFIG_ROWS). TITLE_HOOKS calls Config_Hook from four sites, told apart by the
; return address:
;   * the labels' print ($23E2, `pea $8.w`: the x of the game's one string of labels, printed every
;     pass): 8 is pushed, the game's printer gets an empty string, and the hook prints the string's
;     kept lines itself, each on its port row (CFG_ROWS), and the two labels that are ours;
;   * SCREEN's value ($240E, `pea $4.w`: its hex print's digit count; that print, $2422, is a nop, as
;     XSP MODE's, $243C): 4 is pushed, and OFF or ON drawn at CFG_AF_X on AUTO FIRE's and FULL VIEW's
;     rows, every pass, as the loop prints the other values;
;   * SCREEN's handler ($2632, `cmp.w #6,d0`; `bra.w $2624`, the loop, follows: link.py TITLE_CODE
;     $2636): Right, Left or A (d0 6, 4, 1) toggle AUTO FIRE; B (2) and A+B (3) leave it, as the
;     other items' handlers ignore them. SCREEN's $4A0FA is never written and its CRTC set-up
;     ($4676) never called;
;   * XSP MODE's handler ($2678, the same instruction; `bra.w $2624` at $267C): the same for FULL
;     VIEW. $4A100 is never written and xsp_mode never called.
; AUTO FIRE's only home is the preserved block (shim.inc KEEP_AUTOFIRE: 0 OFF, 1 ON), FULL VIEW's too
; (KEEP_FULLVIEW), so a toggle seals the block again (resume.asm Keep_Seal) and the setting survives a
; return to the BIOS; the power-on default is the soft DIP's on an MVS, OFF elsewhere (header.asm
; SOFT_DIP_AUTOFIRE, SOFT_DIP_FULLVIEW; resume.asm Keep_Save, Keep_FullDefault: read only where
; BIOS_MVS_FLAG is set, v1.10 Plan 5 Task 4). What AUTO FIRE does in play: iocs.asm Iocs_JOYGET. What
; FULL VIEW does: sprites.asm Bg_Ask reads it when the game turns the pages off, so a toggle changes
; nothing on the screen here. CONFIGURE (and kakushi) is reached only where no credit is
; counted (the AES, the MVS on Free Play): on the MVS with credits counted the title's own line 2,
; in CONFIGURE's place, is AUTO FIRE OFF / ON and its line 3 FULL VIEW OFF / ON, toggling the same bytes
; (title.asm), and the other settings keep their defaults. All text goes through the text model
; (Text_Put): rows 6-24, clear of the screen's last 8 lines.
; ==============================================================================
CFG_AT_LABELS   EQU GAME_ROM+$23E6  ; Config_Hook's return addresses (link.py TITLE_HOOKS)
CFG_AT_VALUE    EQU GAME_ROM+$2412
CFG_AT_HANDLER  EQU GAME_ROM+$2636
CFG_AT_FULLVIEW EQU GAME_ROM+$267C
CFG_LABEL_X     EQU 8               ; the labels' x (the push $23E2 replaces: pea $8.w)
CFG_LABEL_Y     EQU 6               ; the string's first row (pushed at $23DE: pea $6.w)
CFG_AF_X        EQU 18              ; AUTO FIRE's and FULL VIEW's values: after their labels (9
                                    ; characters each) and a space
CFG_AF_DIGITS   EQU 4               ; the push the value's site replaces ($240E: pea $4.w)
CFG_LINES       EQU 25              ; the string's rows: 6-30 (13 lines and the empty ones between)
    if (CONFIG_ROW_AUTOFIRE!=CFG_LABEL_Y+2)||(CONFIG_ROW_FULLVIEW!=CFG_LABEL_Y+4)||(CONFIG_ROW_EXIT>26)||(CFG_AF_X+3>32)||(CFG_AF_X<CFG_LABEL_X+10)
    fail "config.asm: AUTO FIRE, FULL VIEW on lines 1, 2, exit on row 26 at most, the values after the labels"
    endif

; ------------------------------------------------------------------------------
; Config_Hook (link.py TITLE_HOOKS: jsr HOOKJT_Config_Hook.w from CONFIGURE's $23E2, $240E, $2632,
; $2678). The pushes' sites leave the long pushed; every register and the stack below it kept. The
; condition codes are not: the code after each site sets them before it tests them.
; ------------------------------------------------------------------------------
Config_Hook:
    cmpi.l  #CFG_AT_HANDLER, (sp)
    beq     Config_Toggle           ; (the handlers' sites replaced no push)
    cmpi.l  #CFG_AT_FULLVIEW, (sp)
    beq     Config_Toggle
    move.l  (sp), -(sp)             ; a push replaced: the return address, the pushed long below it
    cmpi.l  #CFG_AT_LABELS, (sp)
    bne.s   .value
    move.l  #CFG_LABEL_X, 4(sp)     ; the labels' x (above it the y, then the string)
    movem.l d0-d3/a0-a1, -(sp)
    movea.l 24+12(sp), a0           ; the game's string of labels (pushed at $23D8) ...
    move.l  #CFG_STR_EMPTY, 24+12(sp)   ; ... and its printer prints nothing
    bsr.s   Config_Labels
    movem.l (sp)+, d0-d3/a0-a1
    rts
.value:
    move.l  #CFG_AF_DIGITS, 4(sp)   ; SCREEN's digits (its print is a nop)
    movem.l d0-d2/a0, -(sp)
    move.b  SHIM_KEEP+KEEP_AUTOFIRE, d0
    moveq   #CONFIG_ROW_AUTOFIRE, d1
    bsr.s   .onoff
    move.b  SHIM_KEEP+KEEP_FULLVIEW, d0
    moveq   #CONFIG_ROW_FULLVIEW, d1
    bsr.s   .onoff
    movem.l (sp)+, d0-d2/a0
    rts
; d0.b's OFF (0) or ON at the values' x on row d1
.onoff:
    lea     CFG_STR_OFF, a0
    tst.b   d0
    beq.s   .show
    lea     CFG_STR_ON, a0
.show:
    moveq   #CFG_AF_X, d0
    bra     Title_Puts

; Config_Labels: the game's string of labels at a0 ("\n" the next row at the same x, from row
; CFG_LABEL_Y), its kept lines on their port rows (CFG_ROWS), then the port's own two labels. Uses
; d0-d3/a0-a1.
Config_Labels:
    lea     CFG_ROWS, a1
    moveq   #CFG_LABEL_X, d0
    moveq   #0, d3                  ; the string's row - CFG_LABEL_Y
.line:
    moveq   #0, d1
    move.b  (a1,d3.w), d1           ; this line's port row (0: none)
.char:
    move.b  (a0)+, d2
    beq.s   .end
    cmpi.b  #10, d2
    bne.s   .put
    addq.w  #1, d3                  ; "\n": the next row, at the labels' x
    moveq   #CFG_LABEL_X, d0
    cmpi.w  #CFG_LINES, d3
    blo.s   .line
    bra.s   .end
.put:
    tst.b   d1
    beq.s   .skip                   ; a line the port drops (or an empty one)
    bsr     Text_Put
.skip:
    addq.w  #1, d0
    bra.s   .char
.end:
    lea     CFG_STR_AF, a0
    moveq   #CFG_LABEL_X, d0
    moveq   #CONFIG_ROW_AUTOFIRE, d1
    bsr     Title_Puts
    lea     CFG_STR_FV, a0
    moveq   #CFG_LABEL_X, d0
    moveq   #CONFIG_ROW_FULLVIEW, d1
    bra     Title_Puts

; Config_Toggle: d0 = the loop's action (6 Right, 4 Left, 1 A, 2 B, 3 both): Right, Left and A
; toggle the line's byte of the preserved block, by the return address AUTO FIRE's or FULL VIEW's, and
; seal it. Every register kept.
Config_Toggle:
    cmpi.w  #6, d0
    beq.s   .flip
    cmpi.w  #4, d0
    beq.s   .flip
    cmpi.w  #1, d0
    bne.s   .out
.flip:
    movem.l d0-d1/a0, -(sp)
    moveq   #KEEP_AUTOFIRE, d0
    cmpi.l  #CFG_AT_HANDLER, 12(sp)
    beq.s   .line
    moveq   #KEEP_FULLVIEW, d0
.line:
    lea     SHIM_KEEP, a0
    eori.b  #1, (a0,d0.w)
    bsr     Keep_Seal               ; the block valid with it (resume.asm)
    movem.l (sp)+, d0-d1/a0
.out:
    rts

; CFG_ROWS: the port row of each row of the game's string of labels (row CFG_LABEL_Y + n: item k on
; row 6 + 2k, v110.CONFIG_MENU's order, exit on row 30; the rows between are empty): 0 for a line
; the port drops and for the two whose places are the port's own lines' (their labels: Config_Labels)
CFG_ROWS:
    dc.b    CONFIG_ROW_LEVEL, 0         ; GAME LEVEL
    dc.b    0, 0                        ; SCREEN: AUTO FIRE
    dc.b    0, 0                        ; XSP MODE: FULL VIEW
    dc.b    0, 0                        ; XSP's rotation
    dc.b    0, 0                        ; the stick's rotation
    dc.b    CONFIG_ROW_SWAP, 0          ; the swap (no label: its value is its line)
    dc.b    0, 0                        ; the SELECT option
    dc.b    CONFIG_ROW_MUTE_SE, 0
    dc.b    CONFIG_ROW_MUTE_BGM, 0
    dc.b    CONFIG_ROW_SE_TEST, 0
    dc.b    CONFIG_ROW_MUSIC_TEST, 0
    dc.b    CONFIG_ROW_INIT_SCORE, 0
    dc.b    CONFIG_ROW_EXIT             ; exit
    if *-CFG_ROWS!=CFG_LINES
    fail "config.asm: CFG_ROWS needs one byte per row of the labels' string"
    endif
CFG_STR_AF:
    dc.b    "AUTO FIRE", 0
CFG_STR_FV:
    dc.b    "FULL VIEW", 0
CFG_STR_ON:
    dc.b    "ON ", 0
CFG_STR_OFF:
    dc.b    "OFF", 0
CFG_STR_EMPTY:
    dc.b    0
    even
