; ==============================================================================
; XSP: v1.10's 19 entries (tools/v110.py XSP_ENTRIES; docs/notes/v110-inventory.md "XSP's entry
; points"), reached through link.py's jump table. v1.10 calls the register (assembly) entries of
; the four set functions and the stack (C) entries of the rest (one long per argument, shorts in the
; low word). Each returns what v1.10's XSP returns; the registers below.
;
; The set entries (d0-d3 = x, y, pt, INFO in 1/64 px; the _st ones a0 = {x, y, pt, INFO}) append
; to the open sprite list SHIM_SPR_WORK (x >> 6, y >> 6, pt, INFO, next: shim.inc), chained by
; priority (Spr_NewRun); sprites.asm draws it. As v1.10's XSP ($2C9FE-$2CBB7):
;   xsp_set(_st)   x or y >= $4400 (unsigned): off the screen, d0 = 0, nothing set. Else one
;                  entry; d0 = XSP's: x:y >> 6 swapped (the low word x >> 6, the high word
;                  (x & $3F) << 10 | y >> 6). xsp_set_st: a0 past the structure as XSP leaves it
;                  (+8 when set, +4 when not).
;   xobj_set(_st)  the composite pt of the table xsp_objdat_set gave (SHIM_XSP_REF: pt x 8 ->
;                  count.w, then a pointer to count pieces of dx.w, dy.w, pt.w, INFO.w):
;                  from (x >> 6, y >> 6) each piece moves x and y by its dx, dy (subtracted under
;                  the object's H / V flip, INFO bits 14 / 15), is culled at x or y >= $110
;                  (unsigned), else set with INFO = its INFO ^ the object's. As many pieces as
;                  XSP's buffer has room for: a wild count stops there. d0/d1 = x / y moved by
;                  every piece walked (XSP's; the raw x / y when none is), d2 / d4 as XSP leaves
;                  them (its last piece set: pt << 16 | INFO; d4 the high word of XSP's buffer
;                  end, $0005, over the count run out), d3 the object's INFO (xobj_set_st loads
;                  d0-d3 sign-extended, as movem.w does).
;   XSP's buffer: XSP_ENTRIES (512) entries, the shim's list SPR_MAX (384). The entries XSP sets
;   past SPR_MAX are counted, not stored, in the list's second word (SHIM_SPR_WORK + 2: the
;   entries lost), so the count XSP keeps is the list's two words' sum: every call returns XSP's
;   registers whatever the list holds (fix round 1, ruling R6). With XSP_ENTRIES counted, the
;   buffer is full: nothing set, d0 as XSP leaves it at its end mark (xsp_set: the caller's;
;   xsp_set_st: y:x; xobj_set: the raw x).
;   Every other register is the caller's. XSP leaves its buffer pointer in a0 (xsp_set), a1
;   (xsp_set_st) and a0-a2 (xobj_set): tests/tools/test_xsp_regs.py runs both on the same inputs
;   and shows no call site reads those after the call.
;
; The frame queue (XSP's ring of 3 frames: $5939E + n x $16C): SHIM_XSP_W the frame being written,
; SHIM_XSP_D the one shown, SHIM_XSP_QUEUED the frames given to xsp_out not yet shown:
;   xsp_out / xsp_out2(param)  -1 unless XSP is on (XSP: on, and its patterns set: the
;                  start-up's xsp_pcgdat_set sets them before the resume point, XSPI_*, and
;                  nothing clears them, so the same). Waits while the frame to write is the one
;                  shown (the ring full); notes param (xsp_out: 0) with the frame; builds it
;                  (sprites.asm Spr_Build: one of the two published buffers, the one of its
;                  number's parity, SHIM_XSP_BUF); moves W on, queued + 1; d0 = the entries XSP
;                  counted (the list's and the lost; MODE 1: at most 384, XSP's cap there).
;   the VBlank (resume.asm Shim_VBlank, XSP's V-DISP handler $2E0CA-$2E210): the blank count
;                  SHIM_VSYNC + 1; every SHIM_XSP_VWAIT blanks (the countdown SHIM_XSP_VCOUNT) the
;                  next frame is shown if it is complete (D + 1 != W: queued - 1); then the routine
;                  xsp_vproc_set gave (SHIM_XSP_PROC; 0: none) is called with the param of the frame
;                  shown, every blank.
;   xsp_queue_wait(n)  waits while more than n frames are queued: 1 if it waited, else 0; -1 when
;                  XSP is off.
;   xsp_vwait(n)   the frames' pace (0 -> 1); xsp_vsync(n) waits until n blanks are counted, returns
;                  the count and clears it (-1 when off).
;   xsp_pcgdat_set records its arguments and waits 3 blanks as XSP does; xsp_objdat_set(ref),
;   xsp_mode2(mode) (0 or above 3 -> 3), xsp_vertical(flag), xsp_on / xsp_off, xsp_vproc_set(proc)
;   / xsp_vproc_off record; xsp_adjust(flag) and xsp_band_h(h) (the X68000's raster band adjuster:
;   nothing on the Neo Geo) return what XSP does (xsp_band_h: h clamped to 24-32) and keep nothing.
; Xsp_Init sets the state the start-up left (link.py's XSPI_* equates).
; ==============================================================================

XSP_ENTRIES     EQU 512             ; XSP's sprite buffer ($597EA-$5A7EA, 8 bytes an entry)
XSP_MODE1_CAP   EQU 384             ; xsp_out's count in MODE 1 ($2D15E: $C00 bytes)
    ifnd    XSPI_xsp_pcgdat_set_pcg
    fail    "xsp.asm: the start-up's xsp_pcgdat_set (XSPI_*) missing: xsp_out's -1 test assumes it"
    endif
    if SPR_MAX>XSP_ENTRIES
    fail    "xsp.asm: the open list (SPR_MAX) holds more than XSP's buffer"
    endif

; ROOM: d4.w = the entries XSP's buffer has room for (XSP_ENTRIES less the list's and the lost)
ROOM macro
    move.w  #XSP_ENTRIES, d4
    sub.w   SHIM_SPR_WORK, d4
    sub.w   SHIM_SPR_WORK+2, d4
    endm

Xsp_Init:
    ifd     XSPI_xsp_on
    move.w  #XSPI_xsp_on, SHIM_XSP_ON
    endif
    ifd     XSPI_xsp_mode2_mode
    move.w  #XSPI_xsp_mode2_mode, SHIM_XSP_MODE
    endif
    ifd     XSPI_xsp_vertical_flag
    move.w  #XSPI_xsp_vertical_flag, SHIM_XSP_VERT
    endif
    ifd     XSPI_xsp_objdat_set_ref
    move.l  #XSPI_xsp_objdat_set_ref, SHIM_XSP_REF
    endif
    ifd     XSPI_xsp_pcgdat_set_pcg
    move.l  #XSPI_xsp_pcgdat_set_pcg, SHIM_XSP_PCG
    move.l  #XSPI_xsp_pcgdat_set_alt, SHIM_XSP_ALT
    move.l  #XSPI_xsp_pcgdat_set_size, SHIM_XSP_ALTSZ
    endif
    ifd     XSPI_xsp_vproc_set_proc
    move.l  #XSPI_xsp_vproc_set_proc, SHIM_XSP_PROC
    endif
    ; (XSPI_xsp_adjust_flag, XSPI_xsp_band_h_h: the band adjuster's, nothing to keep)
    ifd     XSPI_xsp_vwait_n
    move.w  #XSPI_xsp_vwait_n, SHIM_XSP_VWAIT
    else
    move.w  #1, SHIM_XSP_VWAIT      ; XSP's own: its variable's value in the program ($2F02E)
    endif
    move.w  #1, SHIM_XSP_VCOUNT     ; (its countdown's, $2F030)
    clr.w   SHIM_XSP_QUEUED
    clr.w   SHIM_XSP_W              ; the frame written: 0; the one shown the one before (XSP's
    move.w  #2, SHIM_XSP_D          ; xsp_on: written $5950A, shown $5939E)
    move.l  #SHIM_PUB, SHIM_XSP_BUF+4*2     ; frame 2 (shown, no list yet): buffer 0, the one
                                    ; the first list (PB_SEQ 1: buffer 1) does not take
    bra     Spr_ListInit

Shim_xsp_on:
    PROF_ON PROF_CALL
    move.w  #1, SHIM_XSP_ON
    PROF_OFF PROF_CALL
    rts

Shim_xsp_off:
    PROF_ON PROF_CALL
    clr.w   SHIM_XSP_ON
    PROF_OFF PROF_CALL
    rts

Shim_xsp_objdat_set:                ; (ref)
    PROF_ON PROF_CALL
    move.l  4(sp), SHIM_XSP_REF
    PROF_OFF PROF_CALL
    rts

Shim_xsp_mode2:                     ; (mode): 0 or above 3 -> 3; d0.w the mode set
    PROF_ON PROF_CALL
    move.w  6(sp), d0
    bne.s   .some
    moveq   #3, d0
.some:
    cmpi.w  #3, d0
    bls.s   .set
    moveq   #3, d0
.set:
    move.w  d0, SHIM_XSP_MODE
    PROF_OFF PROF_CALL
    rts

Shim_xsp_vertical:                  ; (flag)
    PROF_ON PROF_CALL
    move.w  6(sp), SHIM_XSP_VERT
    PROF_OFF PROF_CALL
    rts

Shim_xsp_vproc_set:                 ; (proc): called by the VBlank with the shown frame's param
    PROF_ON PROF_CALL
    move.l  4(sp), SHIM_XSP_PROC
    PROF_OFF PROF_CALL
    rts

Shim_xsp_vproc_off:                 ; (): no routine (XSP: an rts); every register kept
    PROF_ON PROF_CALL
    clr.l   SHIM_XSP_PROC
    PROF_OFF PROF_CALL
    rts

Shim_xsp_adjust:                    ; (flag): the band adjuster on / off (nothing here; d0 kept)
    rts

Shim_xsp_band_h:                    ; (h): d0.w = h clamped to 24-32 (signed, as XSP)
    PROF_ON PROF_CALL
    move.w  6(sp), d0
    cmpi.w  #24, d0
    bge.s   .low
    moveq   #24, d0
.low:
    cmpi.w  #32, d0
    ble.s   .high
    moveq   #32, d0
.high:
    PROF_OFF PROF_CALL
    rts

Shim_xsp_vwait:                     ; (n): the frames shown every n blanks (0 -> 1); d0 = n
    PROF_ON PROF_CALL
    move.w  6(sp), d0
    bne.s   .set
    moveq   #1, d0
.set:
    move.w  d0, SHIM_XSP_VWAIT
    PROF_OFF PROF_CALL
    rts

; xsp_vsync(n): waits until n blanks are counted (unsigned), d0.w = the count (cleared); -1 when
; XSP is off. (XSP's count wraps after 65,536 blanks; the VBlank stops it at $FFFF instead.)
Shim_xsp_vsync:
    PROF_ON PROF_CALL
    move.w  6(sp), d0
    tst.w   SHIM_XSP_ON
    bne.s   .wait
    moveq   #-1, d0
    PROF_OFF PROF_CALL
    rts
.wait:
    cmp.w   SHIM_VSYNC, d0
    bls.s   .done                   ; n <= the count
    bsr     Shim_WaitVBlank
    bra.s   .wait
.done:
    SE_TICK                         ; the name entry's wait ($1646): a step for the busy model
    move.w  sr, -(sp)
    ori.w   #$0700, sr
    move.w  SHIM_VSYNC, d0
    clr.w   SHIM_VSYNC
    move.w  (sp)+, sr
    PROF_OFF PROF_CALL
    rts

; xsp_queue_wait(n): waits while more than n frames are queued; d0 = 1 if it waited, else 0; -1
; when XSP is off (d1.w = n, as XSP leaves it). v1.10's play loop paces itself with it (its one
; call, $3CF8, once a step): each return with XSP on is a game step for _ADPCMSNS's busy model
; (SE_TICK, v1.10 Plan 4 Task 6; docs/notes/v110-sound.md "The busy model's tick")
Shim_xsp_queue_wait:
    PROF_ON PROF_CALL
    moveq   #0, d0
    tst.w   SHIM_XSP_ON
    bne.s   .on
    moveq   #-1, d0
    PROF_OFF PROF_CALL
    rts
.on:
    move.w  6(sp), d1
.test:
    cmp.w   SHIM_XSP_QUEUED, d1
    bhs.s   .done                   ; n >= queued (unsigned, as XSP)
    moveq   #1, d0
    bsr     Shim_WaitVBlank
    bra.s   .test
.done:
    SE_TICK                         ; a game step for _ADPCMSNS's busy model (shim.inc)
    PROF_OFF PROF_CALL
    rts

; xsp_pcgdat_set(pcg, alt, size): records; waits 3 blanks as XSP does before it changes its PCG
; tables (its xsp_vsync(3): nothing when XSP is off)
Shim_xsp_pcgdat_set:
    PROF_ON PROF_CALL
    move.l  4(sp), SHIM_XSP_PCG
    move.l  8(sp), SHIM_XSP_ALT
    move.l  12(sp), SHIM_XSP_ALTSZ
    tst.w   SHIM_XSP_ON
    beq.s   .done
    clr.w   SHIM_VSYNC
.wait:
    cmpi.w  #3, SHIM_VSYNC
    bhs.s   .over
    bsr     Shim_WaitVBlank
    bra.s   .wait
.over:
    clr.w   SHIM_VSYNC
.done:
    PROF_OFF PROF_CALL
    rts

; APPEND x, y, pt, INFO: one entry (words in pixels; the list not full) at SHIM_SPR_PTR, chained
; by priority (Spr_NewRun when INFO & $3F differs from the entry before's). pt's bit 15 is not
; kept (the tile number). Uses d4/a1 (no register of the four may be one of them).
APPEND macro
    addq.w  #1, SHIM_SPR_WORK
    movea.l SHIM_SPR_PTR, a1
    move.w  \1, (a1)+
    move.w  \2, (a1)+
    move.w  \3, (a1)
    andi.w  #$7FFF, (a1)+
    move.w  \4, (a1)+
    clr.w   (a1)                    ; next: the entry after it (a run goes on)
    moveq   #$3F, d4
    and.w   \4, d4
    add.w   d4, d4
    add.w   d4, d4
    cmp.w   SHIM_SPR_RUN, d4
    beq.s   .\@same
    bsr     Spr_NewRun
.\@same:
    addq.l  #2, a1
    move.l  a1, SHIM_SPR_PTR
    endm

; Spr_NewRun: the entry whose next word is at a1 begins a run of priority d4 (x 4): the run
; before it ends (its last entry: next = -1 until a later run of its priority links there; it
; becomes its priority's last closed run, SHIM_SPR_HEADS + 2), and this one is linked after the
; last closed run of its priority, or is its first. Every register kept.
Spr_NewRun:
    movem.l d0/d2/a0/a2, -(sp)
    move.w  SHIM_SPR_RUN, d0        ; the run that ends with the entry before
    move.w  d4, SHIM_SPR_RUN
    lea     SHIM_SPR_HEADS, a0
    cmpi.w  #$10*4, d0
    blt.s   .open                   ; none, or not shown
    lea     -SPR_SIZE(a1), a2       ; its last entry's next word
    move.w  #-1, (a2)
    move.l  a2, d2
    subi.l  #SHIM_SPR_WORK+4+SPR_NEXT, d2   ; that entry's offset
    move.w  d2, 2(a0,d0.w)
.open:
    cmpi.w  #$10*4, d4
    blt.s   .done                   ; not shown: not chained
    move.l  a1, d2
    subi.l  #SHIM_SPR_WORK+4+SPR_NEXT, d2   ; this entry's offset
    move.w  2(a0,d4.w), d0          ; the last closed run's last entry of its priority
    bmi.s   .first
    lea     SHIM_SPR_WORK+4+SPR_NEXT, a2
    move.w  d2, (a2,d0.w)           ; its next: this run
    bra.s   .done
.first:
    move.w  d2, (a0,d4.w)
.done:
    movem.l (sp)+, d0/d2/a0/a2
    rts

; Spr_ListInit: the open list empty (Xsp_Init, and xsp_out once it is built). Uses d0-d1/a0.
Spr_ListInit:
    clr.l   SHIM_SPR_WORK
    move.l  #SHIM_SPR_WORK+4, SHIM_SPR_PTR
    move.w  #-4, SHIM_SPR_RUN
    lea     SHIM_SPR_HEADS, a0      ; no first entry, no closed run
    moveq   #-1, d0
    moveq   #64-1, d1
.heads:
    move.l  d0, (a0)+
    dbra    d1, .heads
    rts

; Spr_Full (xsp_set, xsp_set_st, xobj_set): XSP sets an entry of INFO d4 and the open list is full
; (SPR_MAX of XSP's XSP_ENTRIES). In MODE 2 (Spr_Build's: neither 1 nor 3-4) only the first
; SPR_MODE2_CAP of XSP's priority order are ever shown, and an entry set later only moves the
; others down that order, never up: so, when the new entry is shown (priority $10 or more), the list
; keeps the first SPR_MODE2_CAP of its own order, in set order, and counts the rest as lost (the
; count XSP keeps, the list's and the lost, stays the same: every call returns what it did); the new
; entry then has room, and may rank among them (Plan 3 Task 6: step 155119 sets 394, and 8 of the
; 10 a list of 384 lost were among the 256 XSP shows). The marks are pt's bit 15 (APPEND never
; keeps it); the kept are appended again, chained as they were. MODE 1 (its 384 is SPR_MAX) and 3
; count the new entry as lost. Z set when room was made. Keeps every register but d4.
    if SPR_MODE2_CAP>=SPR_MAX
    fail "Spr_Full: MODE 2's cap must leave room in the open list"
    endif
Spr_Full:
    andi.w  #$3F, d4
    cmpi.w  #$10, d4
    blo     .none                   ; never shown: lost
    move.w  SHIM_XSP_MODE, d4
    cmpi.w  #1, d4
    beq     .none
    cmpi.w  #3, d4
    beq     .none
    cmpi.w  #4, d4
    beq     .none
    movem.l d0-d3/d5-d7/a0-a2, -(sp)
    lea     SHIM_SPR_WORK+4, a0
    move.w  SHIM_SPR_WORK, d5
    move.w  d5, d0
    mulu    #SPR_SIZE, d0
    move.w  #-1, SPR_NEXT-SPR_SIZE(a0,d0.l)     ; the open run ends at the last entry
    ; mark the first SPR_MODE2_CAP of the list's priority order ($3F first, each in set order)
    lea     SHIM_SPR_HEADS+$3F*4, a1
    move.w  #SPR_MODE2_CAP-1, d7
    moveq   #$3F-$10, d6
.prio:
    move.w  (a1), d0                ; the priority's first entry, or -1
    bmi.s   .nextp
.mark:
    bset    #7, 4(a0,d0.w)          ; pt's bit 15
    subq.w  #1, d7
    bmi.s   .marked
    move.w  SPR_NEXT(a0,d0.w), d1
    beq.s   .follow
    bmi.s   .nextp
    move.w  d1, d0
    bra.s   .mark
.follow:
    addi.w  #SPR_SIZE, d0
    bra.s   .mark
.nextp:
    subq.l  #4, a1
    dbra    d6, .prio
.marked:
    ; the list again, with the marked only (each moves down or stays: what APPEND and Spr_NewRun
    ; write lies below the entry read)
    clr.w   SHIM_SPR_WORK
    move.l  a0, SHIM_SPR_PTR
    move.w  #-4, SHIM_SPR_RUN
    lea     SHIM_SPR_HEADS, a1
    moveq   #-1, d0
    moveq   #64-1, d1
.heads:
    move.l  d0, (a1)+
    dbra    d1, .heads
    movea.l a0, a2
    subq.w  #1, d5
.copy:
    movem.w (a2)+, d0-d3            ; x, y, pt, INFO
    addq.l  #2, a2                  ; (next)
    bclr    #15, d2
    beq.s   .drop
    APPEND  d0, d1, d2, d3
    bra.s   .copied
.drop:
    addq.w  #1, SHIM_SPR_WORK+2     ; counted as lost
.copied:
    dbra    d5, .copy
    movem.l (sp)+, d0-d3/d5-d7/a0-a2
    ori.b   #$04, ccr               ; Z set: room
    rts
.none:
    andi.b  #$FB, ccr               ; Z clear
    rts

; (xsp_set, xsp_set_st) a sprite off the screen: not set, d0 = 0
Xsp_Off:
    moveq   #0, d0
    PROF_OFF PROF_CALL
    rts

Shim_xsp_set:                       ; d0-d3 = x, y, pt, INFO
    PROF_ON PROF_CALL
    cmpi.w  #$4400, d0
    bhs.s   Xsp_Off
    cmpi.w  #$4400, d1
    bhs.s   Xsp_Off
    movem.l d1/d4/a1, -(sp)
    ROOM
    ble.s   .out                    ; XSP's end mark: nothing set, d0 left as it was
    swap    d0
    move.w  d1, d0
    lsr.l   #6, d0
    swap    d0                      ; XSP's d0: x >> 6, the high word (x & $3F) << 10 | y >> 6
    lsr.w   #6, d1                  ; y >> 6
    cmpi.w  #SPR_MAX, SHIM_SPR_WORK
    bhs.s   .listfull
.set:
    APPEND  d0, d1, d2, d3
    bra.s   .out
.listfull:
    move.w  d3, d4
    bsr     Spr_Full                ; room made for it (MODE 2)?
    beq.s   .set
    addq.w  #1, SHIM_SPR_WORK+2     ; set by XSP, past the list: counted
.out:
    movem.l (sp)+, d1/d4/a1
    PROF_OFF PROF_CALL
    rts

Shim_xsp_set_st:                    ; a0 = {x, y, pt, INFO}
    PROF_ON PROF_CALL
    move.l  (a0)+, d0               ; x:y
    cmpi.l  #$44000000, d0
    bhs     Xsp_Off
    cmpi.w  #$4400, d0
    bhs     Xsp_Off
    movem.l d1-d4/a1, -(sp)
    ROOM
    ble.s   .full
    move.w  d0, d1
    lsr.w   #6, d1                  ; y >> 6
    lsr.l   #6, d0
    swap    d0                      ; XSP's d0, as xsp_set's
    move.w  (a0)+, d2
    move.w  (a0)+, d3
    cmpi.w  #SPR_MAX, SHIM_SPR_WORK
    bhs.s   .listfull
.set:
    APPEND  d0, d1, d2, d3
    bra.s   .out
.listfull:
    move.w  d3, d4
    bsr     Spr_Full                ; room made for it (MODE 2)?
    beq.s   .set
    addq.w  #1, SHIM_SPR_WORK+2     ; set by XSP, past the list: counted
.out:
    movem.l (sp)+, d1-d4/a1
    PROF_OFF PROF_CALL
    rts
.full:
    swap    d0                      ; XSP's end mark: y:x, a0 past x:y
    bra.s   .out

Shim_xobj_set_st:                   ; a0 = {x, y, pt, INFO}: loaded as XSP does, then xobj_set
    movem.w (a0), d0-d3
Shim_xobj_set:                      ; d0-d3 = x, y, pt, INFO
    PROF_ON PROF_CALL
    movem.l d5-d7/a0-a2, -(sp)
    lsl.w   #3, d2                  ; pt x 8: XSP's d2 until it sets a piece
    movea.l SHIM_XSP_REF, a2
    adda.w  d2, a2                  ; the table's entry (sign-extended, as XSP's adda.w)
    ROOM                            ; XSP's room (its buffer's free entries)
    cmp.w   (a2)+, d4
    ble.s   .walk
    move.w  -2(a2), d4              ; the count (below the room)
.walk:
    move.w  d4, d6
    subq.w  #1, d6
    bmi     .none                   ; no piece walked: d0, d1 raw
    movea.l (a2), a2                ; the pieces: dx.w, dy.w, pt.w, INFO.w
    asr.w   #6, d0
    asr.w   #6, d1
    move.w  d3, d2
    add.w   d2, d2                  ; XSP's d2 until it sets a piece: INFO x 2
.piece:
    move.w  (a2)+, d5               ; dx
    btst    #14, d3
    beq.s   .dx
    neg.w   d5                      ; H flip
.dx:
    add.w   d5, d0
    move.w  (a2)+, d5               ; dy
    tst.w   d3
    bpl.s   .dy
    neg.w   d5                      ; V flip
.dy:
    add.w   d5, d1
    cmpi.w  #$110, d0
    bhs.s   .cull
    cmpi.w  #$110, d1
    bhs.s   .cull
    move.l  (a2)+, d2               ; pt:INFO (XSP's d2)
    eor.w   d3, d2                  ; the piece's INFO ^ the object's
    cmpi.w  #SPR_MAX, SHIM_SPR_WORK
    bhs.s   .listfull
.set:
    move.l  d2, d7
    swap    d7
    APPEND  d0, d1, d7, d2
    dbra    d6, .piece
    bra.s   .done
.listfull:
    move.w  d2, d4
    bsr     Spr_Full                ; room made for it (MODE 2)?
    beq.s   .set
    addq.w  #1, SHIM_SPR_WORK+2     ; set by XSP, past the list: counted
    dbra    d6, .piece
    bra.s   .done
.cull:
    addq.l  #4, a2
    dbra    d6, .piece
.done:
    move.l  #$0005FFFF, d4          ; XSP's d4: its buffer end's high word, the count run out
    movem.l (sp)+, d5-d7/a0-a2
    PROF_OFF PROF_CALL
    rts
.none:
    move.w  d6, d4                  ; XSP's d4: $0005, then the count less 1 (none: $FFFF)
    swap    d4
    move.w  #$0005, d4
    swap    d4
    movem.l (sp)+, d5-d7/a0-a2
    PROF_OFF PROF_CALL
    rts

; xsp_out2(param) / xsp_out(): the frame's sprites (param noted with the frame; xsp_out: 0);
; d0.l = the entries in it, -1 if XSP is off
Shim_xsp_out2:
    movea.l 4(sp), a1
    bra.s   Xsp_Out
Shim_xsp_out:
    suba.l  a1, a1
XSP_OUT_RET     EQU 14*4            ; the game's return address above .on's movem (d1-d7/a0-a6)
Xsp_Out:
    PROF_ON PROF_CALL
    tst.w   SHIM_XSP_ON
    bne.s   .on
    moveq   #-1, d0
    PROF_OFF PROF_CALL
    rts
.on:
    movem.l d1-d7/a0-a6, -(sp)
    PROF_MARK 1
    ; the frame to write may not be the one shown (the ring full: XSP waits for its V-DISP to
    ; show the next). The VBlank moves the display only onto a frame other than W, so once W is
    ; not shown it stays so.
.wait:
    move.w  SHIM_XSP_W, d0
    cmp.w   SHIM_XSP_D, d0
    bne.s   .free
    bsr     Shim_WaitVBlank
    bra.s   .wait
.free:
    add.w   d0, d0
    add.w   d0, d0
    lea     SHIM_XSP_PARAM, a0
    move.l  a1, (a0,d0.w)           ; the frame's param (the VBlank's routine gets it)
    ; its list in the buffer of its number's parity (PB_SEQ = SHIM_XSP_OUTS + 1). The ring's other
    ; frames: the one shown (D), whose words a later VBlank may draw (MODE 1's turns, an upload
    ; skipped by a late VBlank), and, while W = D + 2, the one waiting (D + 1, the other buffer).
    ; While W = D + 2 this list takes the buffer of the list shown, which stays on display for
    ; blanks to come under xsp_vwait(n > 1): Spr_Upload then draws a buffer only while it holds the
    ; list shown (its PB_SEQ, which Spr_Build writes first, is that list's number), and keeps VRAM
    ; as it is otherwise -- so xsp_out waits only as XSP's does, for a full ring (v1.10 Plan 3
    ; Task 6 fix round 1, tests/neo/sprites.lua)
    lea     SHIM_PUB, a6
    btst    #0, SHIM_XSP_OUTS+3
    bne.s   .buf0                   ; OUTS odd: PB_SEQ even, buffer 0
    lea     PB_SIZE(a6), a6
.buf0:
    lea     SHIM_XSP_BUF, a0
    move.l  a6, (a0,d0.w)           ; frame W's list: here (the VBlank reads only frame D's)
    ; the fixed screen's view (fix-v110-menu-nameentry; view.asm View_Fixed): from the game's call,
    ; its return address above the registers saved at .on; View_Build takes it for a list that is
    ; not a play list
    move.l  XSP_OUT_RET(sp), d0
    bsr     View_Fixed
    move.w  d0, PB_HUDF(a6)         ; (bit 15: the HUD follows the view)
    andi.w  #$8000, PB_HUDF(a6)
    andi.w  #$7FFF, d0
    move.w  d0, PB_VIEW(a6)
    bsr     Spr_Build
    PROF_MARK 7
    move.w  SHIM_XSP_W, d1          ; the next frame to write
    addq.w  #1, d1
    cmpi.w  #3, d1
    blo.s   .ring
    moveq   #0, d1
.ring:
    move.w  sr, -(sp)
    ori.w   #$0700, sr
    move.w  d1, SHIM_XSP_W          ; the one just built may be shown from the next VBlank on
    addq.w  #1, SHIM_XSP_QUEUED
    addq.l  #1, SHIM_XSP_OUTS       ; its number counted with it (Spr_Upload's list shown: OUTS
    move.w  (sp)+, sr               ; - ((W - 1 - D) mod 3))
    moveq   #0, d0
    move.w  SHIM_SPR_WORK, d0       ; the return value: XSP's count (the list's and the lost) ...
    add.w   SHIM_SPR_WORK+2, d0
    cmpi.w  #1, SHIM_XSP_MODE
    bne.s   .count
    cmpi.w  #XSP_MODE1_CAP, d0
    bls.s   .count
    move.w  #XSP_MODE1_CAP, d0      ; ... MODE 1's at most 384
.count:
    move.l  d0, -(sp)
    bsr     Spr_ListInit
    move.l  (sp)+, d0
    PROF_MARK 0
    movem.l (sp)+, d1-d7/a0-a6
    PROF_OFF PROF_CALL
    rts
