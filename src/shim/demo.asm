; ==============================================================================
; THE ATTRACT DEMO (v0.10 Plan 5 Task 4; v1.10 Plan 5 Task 6: docs/notes/v110-cabinet.md, group
; demo). The BIOS's USER request 2 resumes the game in demo mode (bios.asm), from the start-up's
; snapshot: a demo never restores the preserved block (resume.asm), so its settings are the
; snapshot's, and its pad is never the player's (iocs.asm Iocs_JOYGET: port 0 reads nothing pressed
; here, Demo_Pad; no auto-fire). The demo is the game's own: its idle cycle runs untouched -- its
; title (the title hook draws the cabinet's text, title.asm, and chooses nothing: no input), past
; CABINET idle_limit passes its ranking, then main sets its demo flag ($4028) and the play loop
; plays the original's DEMO.REP through the recorder's playback halves (v110.RECORDER_PLAYBACK).
; On the Neo Geo the recording's two runs lie end to end in P-ROM (the replay buffer's gap
; dropped), so the playback past the stick's last byte would read the buttons' run where the
; original reads its gap's zeros (the Task 1 review's ruling I2): the demo ends there. Back to the
; BIOS (Bios_Return: the sound stopped, the BIOS's next USER) at the first of:
;   * the recording's end: the stick pointer past the stick's last byte, or the buttons pointer at
;     their lowest (GV_DEMO_STICK > [GV_DEMO_STICK_END], GV_DEMO_BUTTONS <= [GV_DEMO_BUTTONS_LO]:
;     the stick's comes first, v110.DEMO_STEPS stick_out) -- Demo_Frame, in the VBlank;
;   * the title's loop entered again after the demo's game (its game over: main's demo flag still
;     1, GV_DEMO_ON; START clears it, $3F9A) -- Demo_Title, the title hook's pass;
;   * the backstop (bios.asm SHIM_DEMO_LEFT, BIOS_DEMO_FRAMES after the resume).
; A coin: the BIOS ends it (DEMO_END, then SYSTEM_RETURN), or Bios_Title where the BIOS does not;
; START: the title through a fresh title resume (bios.asm).
; ==============================================================================

; ------------------------------------------------------------------------------
; Demo_Title (Title_Hook, a pass of the demo's title loop): the loop entered again after the
; demo's game (main's demo flag set) ends the demo; else nothing (the loop runs as the game's own:
; no input, its idle count goes on to its ranking and DEMO.REP). Every register kept.
; ------------------------------------------------------------------------------
Demo_Title:
    tst.w   GV_DEMO_ON
    bne     Bios_Return             ; the title again after its game: the demo is over
    rts

; ------------------------------------------------------------------------------
; Demo_Pad (Iocs_JOYGET, P1 in the demo): d2.b = the REG_P1CNT byte this read returns: nothing
; pressed ($FF). The game's own playback gives its demo's game its input.
; ------------------------------------------------------------------------------
Demo_Pad:
    moveq   #-1, d2
    rts

; ------------------------------------------------------------------------------
; Demo_Frame (Bios_Frame, the demo's VBlank, after SYSTEM_IO): the recording played out (either
; pointer past its run's bound) -> Bios_Return. d0 used (the VBlank's own). Before the demo's game
; the pointers hold the snapshot's (its start: init_stick $F06, init_buttons $1036), inside both
; bounds.
; ------------------------------------------------------------------------------
Demo_Frame:
    move.l  GV_DEMO_STICK, d0
    cmp.l   GV_DEMO_STICK_END, d0
    bhi     Bios_Return             ; the stick past its last byte
    move.l  GV_DEMO_BUTTONS, d0
    cmp.l   GV_DEMO_BUTTONS_LO, d0
    bls     Bios_Return             ; the buttons at their lowest
    rts
