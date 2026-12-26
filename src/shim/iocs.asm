; ==============================================================================
; IOCS (trap #15, d0.b = function): what the X68000's IOCS ROM gives the game, on the Neo
; Geo. Arguments in registers as on the X68000; the result in d0; every other register is
; kept. Behaviour matches tools/x68k_hle.py where the start-up already used a call. A
; function not listed below stops the machine: vector 0, number FAULT_IOCS + fn.
;
; Pad map (_JOYGET, X68000 joystick byte, active low):
;   bit 0 up, 1 down, 2 left, 3 right  <- Neo Geo stick (REG_P1CNT bits 0-3)
;   bit 5 trigger A                    <- Neo Geo A (bit 4)
;   bit 6 trigger B                    <- Neo Geo B (bit 5)
;   bits 4 and 7 read 1 (no such inputs). C, D and Start are not mapped (P1's START reaches the
;   game's own pause through _BITSNS on the AES: Iocs_BITSNS, v1.10 Plan 5 Task 9). Port 0 = P1,
;   port 1 = P2 (REG_P2CNT); XC stick(1)/strig(1) ask for port 0. Auto-fire (Plan 5 Task 5: hook
;   group autofire): in play, the shot button held pulses (Iocs_JOYGET).
; Keyboard (_BITSNS): no key is down (the Neo Geo has no keyboard), but ESC for the game's own
;   pause on the AES (Iocs_BITSNS: P1's START). (v0.10's kakushi key, group $A's bit 3 while P1
;   held A+B+C+D, went with v1.10 Plan 5 Task 4: v1.10's gate reads no key group $A; the code is
;   title.asm's.)
; The functions v1.10 calls (docs/notes/v110-inventory.md "IOCS calls"; v1.10 Plan 2 Task 4): $04,
; $10, $14, $20, $22, $3B, $60, $66, $67, $7D, $7F, $81, $90, $AE, $AF, $B1-$B5, $BA. Of these
; _CRTMOD $10, _ADPCMMOD $67 (the PCM8A probe's) and _ONTIME $7F are start-up calls the game makes
; before the resume point: served cheaply, never relied on. _TPALET2 $14 writes the text colour's
; Neo Geo entries (palette.asm Iocs_TPALET2, v1.10 Plan 3 Task 7). The graphic calls: _APAGE $B1,
; _WIPE $B5 and _FILL $BA draw the name entry's page 0 colour 1 and clear page 1 through the
; background's ring (sprites.asm Iocs_APAGE, Iocs_WIPE, Iocs_FILL: Plan 3 Task 8 fix round 1);
; _HOME $B3 and _WINDOW $B4 draw nothing; all return the X68000's success value (their XC
; wrappers' callers ignore it).
; ==============================================================================

Shim_IOCS:
    PROF_ON PROF_TRAP
    addq.l  #1, SHIM_IOCS_COUNT
    cmpi.b  #$60, d0
    bhs.s   .high                   ; _ADPCMOUT, _ADPCMMOD: recorded at once (Iocs_Snd)
    cmpi.b  #$04, d0
    beq     Iocs_BITSNS             ; _BITSNS: answered at once, every step of play (Plan 5 Task 5)
.call:
    movem.l d1-d7/a0-a6, -(sp)      ; 56 bytes; the frame (SR, PC after the trap) above
    moveq   #0, d6
    move.b  d0, d6                  ; the function
    move.w  d6, d7
    add.w   d7, d7
    add.w   d7, d7
    lea     IocsTable, a6
    movea.l (a6,d7.w), a6           ; its handler (IocsTable; Iocs_Fault for the others)
    jsr     (a6)                    ; caller's d0-d5/a0-a5 in place, d6 = function
    movem.l (sp)+, d1-d7/a0-a6
    PROF_OFF PROF_TRAP
    rte
.high:
    beq.s   Iocs_Snd                ; ($60)
    cmpi.b  #$67, d0
    beq.s   Iocs_Snd
    bra.s   .call

; ADPCM: _ADPCMOUT ($60: d1 = mode/rate, d2 = length, a1 = sample) and _ADPCMMOD ($67: d1 = 0
; stop, 1 pause, 2 resume) are recorded in the sound ring (shim.inc SND_PUT), which sound.asm's
; Snd_Drain sends to the Z80 (the sample a1 named by its cue's effect index), straight from the
; trap: every se_play makes both (the shots: most frames of play), so they skip the dispatcher's
; save of every register (shim.inc SND_PUT's steps and entry layout, inlined: change both; d0 the
; work register). They also drive
; _ADPCMSNS's busy model (shim.inc SHIM_SE_BUSY; docs/notes/shim.md "Sound"): _ADPCMOUT sets the
; game steps its effect reads busy (SND_FX_FRAMES of the effect whose sample is a1 and whose STAT
; is d1.w -- one sample may be two effects, at two rates -- through the one-entry cache SHIM_SE_SMP
; / SHIM_SE_STAT, which keys on both: sound.asm Snd_Frames; 0 for no effect's), and _ADPCMMOD(0)
; clears them. d0 = 0, every other register kept.
Iocs_Snd:
    move.l  a0, -(sp)
    move.b  d0, -(sp)               ; the function
    move.l  SHIM_SND_COUNT, d0
    andi.w  #SND_ENTRIES-1, d0
    lsl.w   #4, d0
    lea     SHIM_SND, a0
    adda.w  d0, a0
    move.b  #SND_SRC_IOCS, (a0)+
    move.b  (sp)+, (a0)+
    clr.w   (a0)+
    move.l  d1, (a0)+
    move.l  d2, (a0)+
    move.l  a1, (a0)
    addq.l  #1, SHIM_SND_COUNT      ; (in for the drain)
    lsr.w   #4, d0
    addq.w  #1, d0
    andi.w  #SND_ENTRIES-1, d0
    move.w  d0, SHIM_SND_HEAD
    cmpi.b  #$60, -11(a0)           ; (the entry's function)
    beq.s   .out
    tst.l   d1                      ; _ADPCMMOD: 0 stops the sample
    bne.s   .done
    clr.w   SHIM_SE_BUSY
    bra.s   .done
.out:
    cmpa.l  SHIM_SE_SMP, a1         ; _ADPCMOUT: its effect's steps (the cache: the same sample ...
    bne.s   .find
    cmp.w   SHIM_SE_STAT, d1        ; ... at the same rate)
    bne.s   .find
    move.w  SHIM_SE_SMPF, SHIM_SE_BUSY
    bra.s   .done
.find:
    bsr     Snd_Frames
    move.w  d0, SHIM_SE_BUSY
.done:
    movea.l (sp)+, a0
    moveq   #0, d0
    PROF_OFF PROF_TRAP
    rte

; IocsTable: the functions served, a handler per function number (0-255; Iocs_Fault for the
; others): Shim_IOCS's dispatch (Plan 3 Task 8: it replaced a list searched entry by entry).
IocsTable:
IOCS_N  set     0
    rept    256
IOCS_D  set     0
    if IOCS_N==$04
    dc.l    Iocs_Fault              ; _BITSNS: Shim_IOCS sends it to Iocs_BITSNS first
IOCS_D  set     1
    endif
    if IOCS_N==$10
    dc.l    Iocs_Zero               ; _CRTMOD: XC screen() ($39EF8): the start-up's mode, and the
IOCS_D  set     1                   ; exit's (whose _EXIT2 resumes the snapshot); the screen is
    endif                           ; the shim's
    if IOCS_N==$14
    dc.l    Iocs_TPALET2            ; _TPALET2: the text palette (palette.asm: PAL_TEXT)
IOCS_D  set     1
    endif
    if IOCS_N==$20
    dc.l    Iocs_Zero               ; _B_PUTC: console text, not shown
IOCS_D  set     1
    endif
    if IOCS_N==$22
    dc.l    Iocs_Zero               ; _B_COLOR
IOCS_D  set     1
    endif
    if IOCS_N==$3B
    dc.l    Iocs_JOYGET
IOCS_D  set     1
    endif
    if (IOCS_N==$60)|(IOCS_N==$67)
    dc.l    Iocs_Fault              ; _ADPCMOUT, _ADPCMMOD: Shim_IOCS sends them to Iocs_Snd first
IOCS_D  set     1
    endif
    if IOCS_N==$66
    dc.l    Iocs_ADPCMSNS
IOCS_D  set     1
    endif
    if IOCS_N==$7D
    dc.l    Iocs_Zero               ; _SKEY_MOD: software keyboard off (previous mode: off)
IOCS_D  set     1
    endif
    if IOCS_N==$7F
    dc.l    Iocs_ONTIME
IOCS_D  set     1
    endif
    if IOCS_N==$81
    dc.l    Iocs_B_SUPER
IOCS_D  set     1
    endif
    if IOCS_N==$90
    dc.l    Iocs_Zero               ; _G_CLR_ON: graphic screen clear -- reached only on the
                                    ; exit path (XC screen()), where the resume rebuilds VRAM
IOCS_D  set     1
    endif
    if IOCS_N==$AE
    dc.l    Iocs_Zero               ; _OS_CURON: text cursor
IOCS_D  set     1
    endif
    if IOCS_N==$AF
    dc.l    Iocs_Zero               ; _OS_CUROF
IOCS_D  set     1
    endif
    if IOCS_N==$B1
    dc.l    Iocs_APAGE              ; _APAGE: the graphic page drawn on (sprites.asm)
IOCS_D  set     1
    endif
    if IOCS_N==$B2
    dc.l    Iocs_VPAGE              ; _VPAGE: graphic pages shown (the background chains)
IOCS_D  set     1
    endif
    if (IOCS_N>=$B3)&(IOCS_N<=$B4)
    dc.l    Iocs_Zero               ; _HOME, _WINDOW (the one window: the whole page)
IOCS_D  set     1
    endif
    if IOCS_N==$B5
    dc.l    Iocs_WIPE               ; _WIPE: the active page cleared (sprites.asm)
IOCS_D  set     1
    endif
    if IOCS_N==$BA
    dc.l    Iocs_FILL               ; _FILL: a box of the active page filled (sprites.asm)
IOCS_D  set     1
    endif
    if IOCS_D==0
    dc.l    Iocs_Fault              ; not served: vector 0, number FAULT_IOCS + fn
    endif
IOCS_N  set     IOCS_N+1
    endr

; a handler's own fault: the call's number (FAULT_IOCS + fn), at its trap, d1 as the caller's
Iocs_Fault:
    move.l  d6, d7
    addi.l  #FAULT_IOCS, d7
    movea.l 4+56+2(sp), a0          ; the stacked PC (after the trap), above the dispatcher's
    subq.l  #2, a0                  ; return address and the 56 bytes of saved registers
    bra     Shim_CallFault

Iocs_Zero:
    moveq   #0, d0
    rts

; _BITSNS(d1 = key group): d0 = the group's keys down: none, for every group, but one case. v1.10
; reads group 0 in START's helper $45E8 (ESC, its bit 1: START when the pad's Left+Right is not
; down), group 2 in SELECT ($461E: bit 0), 7 and $E in the stick and trigger helpers: all 0 on the
; Neo Geo, as no keyboard is there. The case (v1.10 Plan 5 Task 9: the pause on the AES's START):
; the game's own pause (v110.PAUSE) reads START through the helper once a step at $3B86 (return
; $3B8C) and, paused, in its busy wait while START is held ($3BB0: no blank in that loop, so START
; is read live), its wait for a press and its wait for the release ($3BB6, $3BCE, $3BE6). On the
; AES (BIOS_MVS_FLAG 0) in title mode (SHIM_BIOS_MODE USER_REQ_TITLE: never the demo's), a group-0
; read made by the helper (its `jsr $39DAC.l` returns to PAUSE_AT_BITSNS, on top of the game's
; stack at this trap) for one of those four reads (its caller's return PAUSE_READ_DEPTH bytes above
; it: all four, and no other call of the helper, lie in PAUSE_READ_LO-PAUSE_READ_HI) answers ESC
; down while P1's START (REG_STATUS_B bit 0, active low) is: the game pauses, waits and resumes by
; its own code, as the original with ESC. The menus' START reads (the title, CONFIGURE, CREDITS,
; kakushi) come from elsewhere and read nothing, as on the MVS (START starts a game there) and in
; the demo. No REG_P1CNT read. The other groups pay one test; group 0 on the MVS one flag test.
; With group coop (the v1.10 co-op plan's Task 7, the spec's START rules): the step's read ($3B8C)
; answers ESC for P1's START alone in a one-player game (as above: P2's START joins, coop.asm
; Coop_Start); with two players (SHIM_COOP_2P) for the START of a player in play (REG_STATUS_B bit 0
; P1, bit 2 P2; SHIM_COOP_IN) not held since its join (COOP_KEY_HELD<n>, set by Coop_Join, cleared
; here once that START is up): a player out's START joins or buys in instead. Inside the pause
; ($3BB6, $3BCE, $3BE6) either START is the pause's, so it only ends it (Coop_Start refuses joins
; while the game's own "pause" is up: coop.asm Coop_Paused). Nothing is written in a one-player
; game, and its paths take the cycles they took without the group (Task 7's fix round 1).
; (v0.10's kakushi key, group $A's bit 3 while P1 held A+B+C+D, went with v1.10 Plan 5 Task 4: no
; key opens kakushi; title.asm's Title_Hook judges the code from the pad.) Straight from the trap
; (Shim_IOCS), as Iocs_Snd: it runs every step of play, so it skips the dispatcher's save of every
; register (d0 alone changes).
PAUSE_AT_BITSNS EQU GAME_ROM+$4610  ; START's helper's _BITSNS call's return (its `jsr $39DAC.l`)
PAUSE_READ_LO   EQU GAME_ROM+$3B8C  ; the pause's START reads (v110.PAUSE reads: $3B8C, $3BB6,
PAUSE_READ_HI   EQU GAME_ROM+$3BE6  ; $3BCE, $3BE6), read_depth bytes above the helper's call
PAUSE_READ_DEPTH EQU 8              ; (the helper's pushes: its argument)
Iocs_BITSNS:
    moveq   #0, d0
    tst.l   d1
    beq.s   .start                  ; group 0: START's helper (ESC)
.done:
    PROF_OFF PROF_TRAP
    rte
.start:
    tst.b   BIOS_MVS_FLAG
    bne.s   .done                   ; the MVS: nothing (START starts a game there)
    cmpi.w  #USER_REQ_TITLE, SHIM_BIOS_MODE
    bne.s   .done                   ; the demo (and the resume's settling): nothing
    cmpi.l  #PAUSE_AT_BITSNS, 6(sp) ; above the trap's SR and PC: START's helper's call ...
    bne.s   .done
    ifnd    GRP_coop
    cmpi.l  #PAUSE_READ_LO, 6+PAUSE_READ_DEPTH(sp)  ; ... for one of the pause's reads
    blo.s   .done
    cmpi.l  #PAUSE_READ_HI, 6+PAUSE_READ_DEPTH(sp)
    bhi.s   .done
    btst    #0, REG_STATUS_B        ; P1's START (active low), live
    bne.s   .done
    moveq   #2, d0                  ; ESC down: START pressed
    bra.s   .done
    else
; (group coop: every path below takes the cycles the one above takes -- each 68000 count in the
; margin, from the AT test's bne.s on: below 34, above 66, a read in range 94 with START up and 106
; with it down -- so a one-player game's steps and its pause's wait reads fall as without the group:
; make cabinet's one-player cycle. The return's low word alone is compared: every call of the helper
; is in the game's first 64 KB, P-ROM's PAUSE_PAGE, tests/tools/test_coop_recon.py.)
    move.w  6+PAUSE_READ_DEPTH+2(sp), d0    ; 12  ... for one of the pause's reads
    cmpi.w  #PAUSE_READ_LO&$FFFF, d0        ;  8
    blo.s   .zero                           ; 10 / 8
    beq.s   .step                           ; 10 / 8
    cmpi.w  #PAUSE_READ_HI&$FFFF, d0        ;  8
    bhi.s   .above                          ; 10 / 8
    moveq   #5, d0                          ; inside the pause: either START (bits 0, 2, active low)
    and.b   REG_STATUS_B, d0                ; 16
    subq.b  #5, d0
    nop                                     ;  8: the long form's two compares' (here: the wait
    nop                                     ;     reads' count as the long form's, measured)
    beq.s   .left                           ; neither down: d0 0
    moveq   #2, d0                          ; ESC down: it only ends the pause (a join refused
    bra.s   .done                           ; meanwhile: coop.asm Coop_Start, Coop_Paused)
.left:
    PROF_OFF PROF_TRAP
    rte
.step:
    tst.b   SHIM_COOP_2P                    ; 16
    bne.s   .two                            ;  8
    btst    #0, REG_STATUS_B                ; 20  P1's START, a one-player game: the pause (P2's
    beq.s   .press                          ;     START joins: Coop_Start)
    moveq   #0, d0
    PROF_OFF PROF_TRAP
    rte
.press:
    moveq   #2, d0                          ; ESC down
    bra.s   .done
.above:
    nop                                     ;  8: the long form's second compare
    nop
.zero:
    moveq   #0, d0
    PROF_OFF PROF_TRAP
    rte
.two:
    move.l  d1, -(sp)               ; (the stack's offsets 4 more from here)
    moveq   #0, d1                  ; the players whose START is down (SHIM_COOP_IN's bits)
    btst    #0, REG_STATUS_B
    bne.s   .p2
    moveq   #1, d1
.p2:
    btst    #2, REG_STATUS_B
    bne.s   .held
    addq.b  #2, d1
.held:
    move.b  d1, d0
    ori.b   #~3, d0
    and.b   d0, SHIM_COOP_P2KEY     ; COOP_KEY_HELD<n> kept only while that START stays down
    and.b   SHIM_COOP_IN, d1        ; down, in play
    move.b  SHIM_COOP_P2KEY, d0
    not.b   d0
    and.b   d0, d1                  ; and not held since its join
    moveq   #0, d0
    tst.b   d1
    beq.s   .none
    moveq   #2, d0                  ; ESC down: the pause
.none:
    move.l  (sp)+, d1
    bra     .done
PAUSE_PAGE      EQU GAME_ROM>>16
    if (GAME_ROM&$FFFF)|((PAUSE_READ_LO>>16)!=PAUSE_PAGE)|((PAUSE_READ_HI>>16)!=PAUSE_PAGE)|((PAUSE_AT_BITSNS>>16)!=PAUSE_PAGE)
    fail "iocs.asm: the pause's reads are not in the game's first 64 KB (Iocs_BITSNS compares low words)"
    endif
    endif

; _VPAGE(d1.b = the graphic pages shown: bit 0 page 0, bit 1 page 1 in the game's 256-colour
; mode): kept in SHIM_VPAGE, which shows or hides the background chains (sprites.asm Bg_Heads).
; The game calls it with 0 at the title ($2A3C) and before the game-start builder ($405E), with
; 3 after it ($4070). d0 = 0, as Plan 2's stand-in returned (the lock-step's).
; (v1.10's three calls with 0: the title $2DDE, the play loop's entry $3960, the name entry $1384; its
; two with 3, $39F2 and $13EC, each after both pages are drawn whole: so 0 is where the sprite layout
; may change -- sprites.asm Bg_Ask, FULL VIEW Task 1.)
Iocs_VPAGE:
    moveq   #3, d0
    and.w   d1, d0
    move.w  d0, SHIM_VPAGE
    bne.s   .shown
    bsr     Bg_Ask                  ; the pages off: the layout wanted, if it is not the last asked for
.shown:
    moveq   #0, d0
    rts

; _ONTIME: d0 = the time since the hand-over in 1/100 s (the VBlank count x 27 / 16: 59.19 Hz,
; about 1.689 per frame), d1 = 0 days. v1.10's only caller is XC's clock() start at start-up
; ($3B848, before the resume point): never relied on.
Iocs_ONTIME:
    move.l  SHIM_HEARTBEAT, d0
    move.l  d0, d1
    lsl.l   #5, d0                  ; x 32
    sub.l   d1, d0
    sub.l   d1, d0
    sub.l   d1, d0
    sub.l   d1, d0
    sub.l   d1, d0                  ; x 27
    lsr.l   #4, d0
    moveq   #0, d1
    rts

; _JOYGET(d1 = port): the joystick byte (see the pad map above). In the demo (USER request 2) P1 is
; never the player's pad: it reads nothing pressed (demo.asm Demo_Pad; v1.10 Plan 5 Task 6: the
; demo's game takes its input from DEMO.REP through its own playback). (The game reads P1 alone.)
; While player 2's context is in the game's globals (two-player, coop.asm Coop_Exchange) port 0 is
; REG_P2CNT: P2's pass reads P2's pad through the game's own reads. Both cases are SHIM_COOP_PAD's
; (one byte test: the demo's bit set by Bios_Resume, P2's by Coop_Exchange).
; With their hook groups off (v1.10 Plan 2) port 0 is REG_P1CNT as it is: no demo's pad (demo),
; no player 2's pass (coop), no auto-fire (autofire).
; Auto-fire (v0.10 Plan 5 Task 5; v1.10 Plan 5 Task 3, group autofire: CONFIGURE's AUTO FIRE and the
; coin-op title's, the preserved block's KEEP_AUTOFIRE, config.asm, title.asm), on the player's read
; alone (so never in the demo: its playback reads no pad, $1048's other half) and only for the play
; loop's fire read: the fire routine $6470 calls the recorder's buttons half $1048, which reads them
; through the menus' trigger helper $45AE (v110.FIRE read_ret: its `jsr $45AE.l` returns to
; GAME_ROM + $105A), whose call of XC's strig leaves FIRE_AT_STRIG ($45BE, every trigger read's) on
; top of the game's stack at this trap and GAME_FIRE_READ FIRE_READ_DEPTH (16) bytes above it (v0.10's
; fire read sat at depth 0). The title, CONFIGURE, kakushi, CREDITS, the game over's countdown and
; the name entry read through the same helper, from other places: they read as they are. While the
; shot button is held -- Neo A, or Neo B with the swap on (GV_SWAP, $4A10C: the game swaps the
; triggers after this read, at $105C) -- it reads released in every step whose number (the game's
; step counter GV_FRAME, $4A0CA) is 7 modulo 8, so the game sees a press edge every 8 steps. Its fire
; logic ($6470) queues a burst on a press edge and runs it 12 steps (v110.FIRE burst_steps: the
; counter $90496 0-11), a press inside a burst queued: any 12 steps in a row hold an edge, so the
; bursts run back to back, one every 12 steps, the fastest rate tapping gives (any period of 2-12
; steps gives that rate). A power of two (v0.10's fix round 1, review M1): a mask, not a divide, and
; no odd gap where the 16-bit counter wraps. Keyed to the step, not the frame or the call: every read
; of a step gets the same, however many frames the step takes. AUTO FIRE off costs one byte test.
    ifd     GRP_demo
JOY_ALT         set 1               ; port 0 elsewhere at times: the demo's (nothing pressed) ...
    endif
    ifd     GRP_coop
JOY_ALT         set 1               ; ... or player 2's pass (SHIM_COOP_PAD)
    endif
    ifd     GRP_autofire
FIRE_AT_STRIG   EQU GAME_ROM+$45BE  ; the trigger helper's call of XC's strig (on top at the trap)
GAME_FIRE_READ  EQU GAME_ROM+$105A  ; the fire read's: the recorder's call of the helper (v110.FIRE
FIRE_READ_DEPTH EQU 16              ; read_ret), read_depth bytes above it (the helper's pushes)
AUTOFIRE_PERIOD EQU 8               ; a press edge every 8 steps (a power of two: the mask below)
    if (AUTOFIRE_PERIOD&(AUTOFIRE_PERIOD-1))|(AUTOFIRE_PERIOD>12)|(AUTOFIRE_PERIOD<2)
    fail "iocs.asm: AUTOFIRE_PERIOD must be a power of two of 2-12 steps (inside the 12-step burst)"
    endif
    endif
Iocs_JOYGET:
    ifd     SHIM_TEST_RETURN
    tst.w   SHIM_TEST_RET
    bne     Test_Return             ; (bios.asm: a test's Bios_Return from the game's code)
    endif
    addq.l  #1, SHIM_JOY_COUNT
    tst.l   d1
    bne.w   .p2
    ifd     JOY_ALT
    tst.b   SHIM_COOP_PAD           ; the demo's pad, or player 2's pass (a byte: 4 cycles less
    bne.s   .alt                    ; than the demo's mode compare it replaced)
    endif
.pad:
    move.b  REG_P1CNT, d2           ; the player's pad
    ifd     GRP_title
    tst.w   SHIM_TITLE_ON
    bne.s   .title                  ; the title waits (title.asm): its reads (below)
.titled:
    endif
.fire:
    ifd     GRP_autofire
    tst.b   SHIM_KEEP+KEEP_AUTOFIRE
    beq.w   .read                   ; AUTO FIRE off (the demo's pad, .demo, never comes this way)
    cmpi.l  #GAME_FIRE_READ, 4+56+6+FIRE_READ_DEPTH(sp) ; above the dispatcher's return address,
    bne.w   .read                   ; the 56 bytes it saved and the trap's SR and PC: strig's caller,
    cmpi.l  #FIRE_AT_STRIG, 4+56+6(sp)  ; and 16 bytes on, the helper's: the fire read
    bne.w   .read
    moveq   #4, d3                  ; the shot: Neo A (REG_P1CNT bit 4) ...
    tst.w   GV_SWAP
    beq.s   .shot
    moveq   #5, d3                  ; ... or Neo B with the swap on
.shot:
    btst    d3, d2
    bne.w   .read                   ; not held (active low)
    moveq   #AUTOFIRE_PERIOD-1, d0
    and.w   GV_FRAME, d0            ; the step modulo 8
    subq.w  #AUTOFIRE_PERIOD-1, d0
    bne.w   .read
    bset    d3, d2                  ; read released in this step: a press edge in the next
    endif
    bra.w   .read
    ifd     JOY_ALT
.alt:
    ifd     GRP_coop
    btst    #COOP_PAD_P2_BIT, SHIM_COOP_PAD
    beq.s   .demo
    move.b  REG_P2CNT, d2           ; player 2's pass (coop.asm): its pad, AUTO FIRE as player 1's
    bra.s   .fire
    endif
.demo:
    ifd     GRP_demo
    bsr     Demo_Pad                ; the demo's: nothing pressed (demo.asm)
    bra.w   .read
    else
    bra.s   .pad                    ; (no demo: the player's pad -- d2 read, never left unset:
    endif                           ; the v1.10 co-op plan's Task 2, the gate's carried fix)
    endif
    ifd     GRP_title
; The title waiting (SHIM_TITLE_ON, v1.10 Plan 5 Task 2: title.asm) where credits are counted (the
; MVS without Free Play): the menus' SELECT and START reads answer 0 -- the pad's Up+Down (SELECT,
; $461E: read as Down by the title) and Left+Right (START, $45E8: or'ed into the triggers) read as
; nothing (a real stick presses neither; a keyboard-mapped pad could) -- and on the CREDITS page
; (SHIM_TITLE_STATE TITLE_PAGE: the title still waiting, the countdown running) a start PLAYER_START
; accepted (SHIM_START_REQ) is given to the page's trigger read (its `jsr (a4)`, $45AE, whose call
; of XC's strig leaves TITLE_AT_STRIG on top of the game's stack at this trap and TITLE_AT_PAGE 16
; bytes above it) as one press edge: A and B released in one read (TITLE_PAGE_EDGE), A pressed in
; the next. The page then leaves (its own `rts`: cue $40, no credit), and the title's next pass
; chooses START for the start the BIOS took the credit for. Elsewhere, as it is.
.title:
    bsr     Bios_Credits
    tst.w   d0
    bmi.w   .titled                 ; no credit counted (the AES, Free Play): every read as it is
    moveq   #3, d0                  ; Up+Down (active low: both 0): SELECT, read as nothing
    and.b   d2, d0
    bne.s   .nosel
    ori.b   #3, d2
.nosel:
    moveq   #$C, d0                 ; Left+Right: START, read as nothing
    and.b   d2, d0
    bne.s   .nostart
    ori.b   #$C, d2
.nostart:
    cmpi.w  #TITLE_PAGE, SHIM_TITLE_STATE
    blo.w   .titled
    tst.w   SHIM_START_REQ
    beq.w   .titled
    cmpi.l  #TITLE_AT_STRIG, 4+56+6(sp) ; above the dispatcher's return address, the 56 bytes it
    bne.w   .titled                     ; saved and the trap's SR and PC: the strig's caller,
    cmpi.l  #TITLE_AT_PAGE, 4+56+6+16(sp)   ; and 16 bytes on, the trigger helper's: the page's
    bne.w   .titled
    ori.b   #$30, d2                ; the release: A and B up
    cmpi.w  #TITLE_PAGE, SHIM_TITLE_STATE
    bne.s   .press
    move.w  #TITLE_PAGE_EDGE, SHIM_TITLE_STATE
    bra.w   .titled
.press:
    bclr    #4, d2                  ; then A down: the page's press edge
    bra.w   .titled
    endif
.p2:
    cmpi.l  #1, d1
    bne.s   .none
    move.b  REG_P2CNT, d2
    bra.s   .read
.none:
    moveq   #-1, d0                 ; no such port
    rts
.read:
    moveq   #0, d0
    move.b  d2, d0
    ori.b   #$F0, d0                ; stick in bits 0-3, nothing else down
    btst    #4, d2
    bne.s   .nob
    bclr    #5, d0                  ; A -> trigger A
.nob:
    btst    #5, d2
    bne.s   .done
    bclr    #6, d0                  ; B -> trigger B
.done:
    rts

; _B_SUPER(a1): a1 = 0 enters supervisor mode (returns the old SSP, or -1 if already there),
; anything else goes back to user mode. The CPU stays in supervisor mode throughout (one
; stack, as on the X68000 where both keep the C stack): the mode is virtual (x68k_hle).
; (v0.10's V-blank wait began with _B_SUPER(0) and gave the busy model its tick outside play here;
; v1.10's blank wait $2FF62 has no trap: resume.asm Shim_BlankWait ticks, v1.10 Plan 4 Task 6.)
Iocs_B_SUPER:
    move.l  a1, d0
    bne.s   .user
    tst.w   SHIM_SUPER
    bne.s   .already
    move.w  #1, SHIM_SUPER
    move.l  #SSP_VALUE, d0
    rts
.already:
    moveq   #-1, d0
    rts
.user:
    clr.w   SHIM_SUPER
    moveq   #0, d0
    rts

; _ADPCMSNS: 2 while the busy model holds game steps (SHIM_SE_BUSY: the effect channel plays, in
; the original's time), else 0 (the original's two answers; se_play tests only for zero).
; (_ADPCMOUT and _ADPCMMOD: Iocs_Snd, above.)
Iocs_ADPCMSNS:
    moveq   #0, d0
    tst.w   SHIM_SE_BUSY
    beq.s   .idle
    moveq   #2, d0
.idle:
    rts
