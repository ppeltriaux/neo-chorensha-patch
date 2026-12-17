; ==============================================================================
; MCDRV (trap #4): the resident music driver the game found at start-up (its detect
; stored the ID long; the game only tests its sign). d0.l = function, as v1.10 calls them
; (docs/notes/v110-inventory.md "MCDRV"): $01 set data (a0 = data, d1 = size), $02 play, $05
; stop, $14 fade (d1 = speed): recorded in the sound ring (shim.inc SND_PUT: source SND_SRC_MCDRV,
; a0 kept), which sound.asm's Snd_Drain sends to the Z80 (with hook group sound off it takes them
; and sends nothing). With the group on (v1.10 Plan 4 Task 6), fn $01's data must be one of the
; tunes (sound.asm Snd_TunePtrs, game.inc SND_TUNE_PTR_*: the drain could not name another), as
; v0.10's. $03 (set PCM data: its one caller, $3832, is on the tune loader's ADPCM-file branch,
; which the shipped CNF never takes; never called from power-on through a whole game in MAME:
; docs/notes/v110-sound.md "MCDRV fn $03") is answered 0 and records nothing. Another function, or
; fn $01 of no tune's data, is a call fault (FAULT_MCDRV + fn, arg d1, or a0 for fn $01). Returns
; d0 = 0 as x68k_hle does. Every other register is kept.
; ==============================================================================

Shim_MCDRV:
    PROF_ON PROF_TRAP
    movem.l d1-d7/a0-a6, -(sp)
    cmpi.l  #$01, d0
    beq.s   .set
    cmpi.l  #$02, d0
    beq.s   .record
    cmpi.l  #$03, d0
    beq.s   .answer
    cmpi.l  #$05, d0
    beq.s   .record
    cmpi.l  #$14, d0
    bne.s   .fault
    bra.s   .record
.set:
    ifd     GRP_sound
    lea     Snd_TunePtrs, a1
    moveq   #SND_TUNE_COUNT-1, d7
.tune:
    cmpa.l  (a1)+, a0
    dbeq    d7, .tune
    bne.s   .notune
    endif
.record:
    SND_PUT #SND_SRC_MCDRV, d0, a0, d3, a4
    move.w  #1, SHIM_SND_MUSIC      ; the next drain walks the ring (sound.asm)
.answer:
    movem.l (sp)+, d1-d7/a0-a6
    moveq   #0, d0
    PROF_OFF PROF_TRAP
    rte
    ifd     GRP_sound
.notune:
    move.l  a0, d1                  ; the data
    endif
.fault:
    move.l  d0, d7
    addi.l  #FAULT_MCDRV, d7
    movea.l 56+2(sp), a0            ; the stacked PC (after the trap), above the saved registers
    subq.l  #2, a0
    bra     Shim_CallFault
