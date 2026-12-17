#!/usr/bin/env python3
"""Build the sound data (v1.10 Plan 4 Task 4): the 16 MB V-ROM, the Z80 driver's tables and the
68k's equates and tables, from make sound-rec's recordings and the disk's effects.

  .venv/bin/python -I tools/mksound.py --rec build/snd/rec --orig build/orig \\
      --preinit build/preinit --out build/snd                                   (make sound)
  .venv/bin/python -I tools/mksound.py --budget --rec build/snd/rec --orig build/orig
      v1.10's V-ROM budget (Plan 4 Task 3: budget, pick_rate): per tune its seconds and bytes at
      22 kHz, the effects, the totals at the candidate rates, the rate for adpcm.VROM_SIZE; exit 1
      when none fits (below RATE_FLOOR, the user's 18.5 kHz)

Writes to --out, all derived from the user's dump (build/ only, never git):
  vrom.bin      adpcm.VROM_SIZE (16 MB): the 35 effects (ADPCM-A, 18,518.5 Hz) from 0, none
                crossing a 1 MB boundary, then the 13 tunes (ADPCM-B, about 22 kHz) in v110.TUNES'
                order, a looped tune's intro then its loop, an ending tune one piece, contiguous;
                zeros after
  sound.inc     z80asm: the command bytes, TIMER_B_VALUE, the driver's output levels, sfx_table,
                music_table (an ending tune's loop words $FFFF), fade_ticks (written last: it
                stands for all of them)
  sound68k.inc  vasm: the same command bytes (SND_CMD_*), the fade speeds, SND_TUNE_<i> (the BGM
                numbers), SND_FX_INDEX (cue -> effect index, $FF = no sample), SND_FX_CUE (effect
                index -> its lowest cue) and SND_FX_FRAMES (effect index -> the game steps the
                original's _ADPCMSNS answers busy after it starts: fx_frames, a word each). Holds
                tables: include it where data may sit (as gfx.inc)
  sound.json    what was built and why (rows, rates, gain, levels) for the tests and Plan 4's checks
The values that need the P-ROM layout (SND_TUNE_PTR_<i>, SND_CUE_TABLE) are tools/link.py's, in
build/link/game.inc; link.py's SOUND holds the tables' places and the tunes (group sound,
Task 6: keep the two equal).

Effects. v1.10's cue table (v110.SOUND: the start-up snapshot's 256 x 16 B, +0 STAT, +2 length, +6
sample, +A PR) has 62 cues with a sample, 33 files: a file is loaded once and two cues of one file
differ only in their STAT, so **an effect is a (sample, STAT) pair**: 35 (v110.EFFECTS, each by its
lowest cue; e_trans1.pcm and e_fire1.pcm play at $403 and at $303). Each cue maps to the effect of
its own (sample, STAT); a lookup by the sample alone would play the wrong one. Each effect is its
PCM_DAT file (checked equal to the snapshot's sample block), decoded as the X68000 plays it
(tools/msm6258.py, from the floor the chip idles at) at its STAT's rate (STAT_HZ: 15,625 Hz for
$403, 10,416.7 Hz for $303: the same bytes 1.5 times as long, a fifth lower) and put at MAME's level
beside the music (x 0.5, the MSM6258's route). Its silence is that floor, so the floor is taken out
(the effect starts at 0, as effects.wav), then the DC high-pass (below), and the last FX_TAPER_S
fall to 0 so the stop leaves no step. Resampled to 18,518.5 Hz between zero pads (fx_pad: the first
and last samples are 0). Busy: fx_frames, the bytes at the STAT's rate in the original's frames.

Tunes. tune_<nn>.wav (48 kHz stereo, from the play call) folded to mono (the chip plays one channel
to both sides), its silence before the first key-on taken as zero (the median: the ending tunes sit
about +390 above the MSM6258's hold), the DC high-pass.
- A looped tune (intro + 2 loops recorded): the loop is k whole 512-sample blocks: rate r = k x 512
  / loop_s, k = round(loop_s x RATE_B_NOMINAL / 512), with loop_s meta.json's measured ticks x tick.
  The loop is one pass of the recording from t, y[t:t + loop], all recorded (the passes are not
  sample-identical: MAME's OPM state runs on, so a loop pieced from two passes would carry a seam of
  its own). Its one seam is the repeat, and the ADPCM-B repeat restarts the decoder (ymfm
  load_start: accumulator 0, minimum step), so the loop is encoded from that state and t is the
  quietest point of the 512 samples after the intro's end (loop_start): the restart then costs no
  click, and the intro (whole blocks too) gives up d < 512 samples of the silence before the first
  key-on to end there. The intro ends where the loop starts in the music, contiguous in the V-ROM,
  and its last 1-2 ms (LANDINGS) ease to silence so that its encoding ends in that same start state
  (land_intro: the minimum step, |accumulator| <= 15): the chip may run on from the intro into the
  loop or restart at the loop's start, and the loop decodes the same either way (to within 15 of
  32,768). intro_ticks = the intro's length at the chip's rate less INTRO_MARGIN_S, in Z80 Timer B
  ticks, floored (v1.10 Plan 5 Task 3 fix round 0): the END write always lands before the intro's
  end, so the chip runs on into the loop whatever Timer B's phase at the key-on.
- An ending tune (TMP, END: no loop; Task 2 records it to end_s, 50 ms after its last sound): one
  piece at RATE_B_NOMINAL from the play call (nothing dropped), whole blocks that cover end_s, the
  recording's last END_TAPER_S easing to 0 and silence after it (ending_pcm); its music_table loop
  words are $FFFF and its intro_ticks its whole length: the driver plays it once and lets it end.

Levels: one gain for all. In MAME x68000 the effects (0.5 x decode) mix beside the OPM music at the
levels recorded; the Neo Geo must keep that ratio. ymfm's YM2610 outputs, per decoded sample unit,
ADPCM-A at total level T and channel level L: mul / 2^(5 + vol >> 3), vol = (L & $1F ^ $1F) +
(T ^ $3F), mul = 15 - (vol & 7) (adpcm_a_out); ADPCM-B at level V: V / 512 (V >> 8, then the
YM2610's >> 1; adpcm_b_out). At the driver's levels (ADPCMA_TOTAL $3F, ADPCMA_LEVEL $DF,
ADPCMB_LEVEL $EA, as neo-r-type) that is 15/32 and 234/512, so the effects are encoded at FX_SCALE
= (234/512) / (15/32) = 0.975 of the music's gain. The gain puts the loudest of all (the music, and
the effects x FX_SCALE) at PEAK = 30,000. Measured in MAME 0.289 for v0.10 (its V-ROM in the cart,
the YM2610 driven at these levels): ADPCM-A / ADPCM-B = -0.07 dB, against +0.22 dB from the formulas
(ADPCM-A's held samples lose a little treble).

DC: a one-pole high-pass at HP_HZ from a zero state, on signals that start at their silence: they
start at 0 and their DC goes, so the chip's 0 before a start and after a stop meets them without a
step, and the loop (taken long after the start) is periodic.

The Z80's tables hold 16-bit words (word): V-ROM blocks of 256 bytes reach 16 MB ($FFFF), and an
intro's Timer B ticks stay far below $FFFF (END, the longest piece, is about 4,240).
"""
import argparse
import json
import math
import os
import struct
import sys
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adpcm  # noqa: E402
import msm6258  # noqa: E402
import v110  # noqa: E402

# --- the one table of the sound interface (sound.inc and sound68k.inc are written from it) -----
# (name, byte, meaning); the 68k writes them to REG_SOUND, the Z80 echoes cmd | ECHO
COMMANDS = (
    ("MUSIC_STOP", 0x04, "stop the music"),
    ("FX_STOP", 0x05, "stop the effect"),
    ("FADE", 0x08, "+ s: fade the music out at FADE_SPEEDS[s], then stop it"),
    ("PLAY", 0x10, "+ t: play tune t (TUNES[t]) from its intro"),
    ("FX", 0x40, "+ i: play effect i (stops the one playing)"),
    ("ECHO", 0x80, "the Z80's reply: the command | ECHO"),
)
# MCDRV fn $14 speeds bgm_fade's callers push ($0C, $10, $18, $20); others -> the nearest
FADE_SPEEDS = tuple(v110.SOUND["fade_speeds"])
TUNES = tuple(v110.TUNES)              # (the lowest BGM number that names the file, its stem)
S = v110.SOUND                         # the tables' places: base-0, in the start-up snapshot
CUE_TABLE, CUE_SIZE, CUE_COUNT = S["cue_table"], S["cue_size"], S["cue_count"]
TUNE_TABLE, TUNE_SIZE, TUNE_COUNT = S["tune_table"], S["tune_size"], S["tune_count"]
NO_LOOP = 0xFFFF                       # an ending tune's loop words in music_table
# The original's game frame (MAME x68000, SCREEN 0: the start-up's CRTC mode 8, the one normal play
# uses): 13.5238 ms = 73.94 Hz (v1.10 Plan 4 Task 1, make sound-probe; docs/notes/v110-sound.md
# "The original's frame")
ORIG_FRAME_S = v110.ORIG_FRAME_S
# _ADPCMSNS answers busy until a few ms after a sample's length. v1.10 Plan 4 Task 7's calibration
# (tools/busycal.py over the stage1, muteki and deaths records, 100,920 answers): tails 0.14-0.26
# frames leave every disagreement at a boundary, 253 of them (v0.10's 0.3 left 2 off a boundary);
# the middle of that range. (bom6, 310.7006 frames, is 311 steps here, 312 at 0.3.)
BUSY_TAIL_FRAMES = 0.2

# --- the chips -------------------------------------------------------------------------------
TIMER_B_VALUE = 198                    # the driver's Timer B (neo-r-type's), about 59.9 Hz
Z80_TICK_HZ = adpcm.YM_CLOCK / (2304 * (256 - TIMER_B_VALUE))   # Timer B: 16 FM samples x 144
ADPCMA_TOTAL, ADPCMA_LEVEL, ADPCMB_LEVEL = 0x3F, 0xDF, 0xEA     # the driver's output levels
# A looped tune's hand-over (v1.10 Plan 5 Task 3 fix round 0; docs/notes/v110-sound.md "The intro's
# hand-over"): the driver writes END = the loop's end intro_ticks Timer B ticks after the key-on,
# counted from the first tick, which comes 0-1 tick after it (Timer B runs free). That write must
# land before the intro's end on the chip, so the chip always runs on into the loop (MAME's restart
# at START comes 3 nibbles early: the loop 0.136 ms off, which soundcheck's one lag cannot take):
# intro_ticks = floor((the intro's chip length - INTRO_MARGIN_S) x Z80_TICK_HZ), the margin the Z80's
# IRQ-to-write latency and MAME's slow ADPCM-B timeline. A tune that ends keeps round(): its count
# clears cur_tune at its end.
INTRO_MARGIN_S = 0.001
# The tunes' rate (v1.10 Plan 4 Task 3, the user's rule of 2026-11-30): about 22 kHz as v0.10; if the
# V-ROM cannot hold that, lower for all tunes alike, never below RATE_FLOOR, never a tune trimmed.
# RATE_B_NOMINAL is pick_rate's answer for the recordings in the stand-in set's adpcm.VROM_SIZE
# (make sound-rec, then mksound.py --budget; tests/tools/test_mksound.py test_rate_is_picked)
RATE_TARGET = 22000
RATE_FLOOR = 18500
RATE_B_NOMINAL = 22000
BLOCK = 512                            # samples in a 256-byte block
MB = 1 << 20
MSM_RATE = 15625                       # the MSM6258 at 8 MHz / 512 (STAT $403)
# IOCS _ADPCMOUT's d1 (STAT) >> 8 -> the MSM6258's rate: the two v1.10's cues use, $403 8 MHz / 512
# and $303 8 MHz / 768
STAT_HZ = {0x04: 15625.0, 0x03: 8_000_000 / 768}
MSM_FLOOR = msm6258.SIGNAL_MIN * 16    # where the X68000's MSM6258 idles: an effect's silence
MSM_MIX = 0.5                          # MAME x68000 mixes the MSM6258 at 0.5 beside the OPM
REC_RATE = 48000

# --- processing ------------------------------------------------------------------------------
PEAK = 30000
HP_HZ = 10
FX_TAPER_S = 0.003
END_TAPER_S = 0.002                    # an ending tune's last sound eases to silence
LOOP_SCORE_SPAN = 4                    # samples at the loop's start the restart must reach
RESAMPLE_EDGE = 33                     # samples at a resampled end the sinc saw only partly
# the intro's landing (samples at the tune's rate), shortest first: (fade, silence after it)
LANDINGS = [(f, h) for h in (8, 12, 16, 24, 32, 48, 64, 96, 128) for f in (16, 24, 32, 48, 64)
            if h <= f]
LAND_SCORE = 32                        # the landing window loop_start keeps quiet


def adpcm_a_out(total, channel):
    """YM2610 ADPCM-A output per decoded unit (adpcm.decode_a's acc x 16) at these levels (ymfm)."""
    vol = ((channel & 0x1F) ^ 0x1F) + (total ^ 0x3F)
    if vol >= 63:
        return 0
    return (15 - (vol & 7)) / 2 ** (5 + (vol >> 3))


def adpcm_b_out(level):
    """YM2610 ADPCM-B output per decoded unit at this level (ymfm: x level >> 8, then >> 1)."""
    return level / 512


FX_SCALE = adpcm_b_out(ADPCMB_LEVEL) / adpcm_a_out(ADPCMA_TOTAL, ADPCMA_LEVEL)


def command_bytes(n_fx, n_tunes):
    """Every byte the 68k may send. ValueError when the play range meets the effects' or the
    effects' meet the echo bit."""
    c = {n: v for n, v, _ in COMMANDS}
    if c["PLAY"] + n_tunes > c["FX"] or c["FX"] + n_fx > c["ECHO"]:
        raise ValueError("%d tunes and %d effects do not fit the command bytes" % (n_tunes, n_fx))
    return ([c["MUSIC_STOP"], c["FX_STOP"]] + [c["FADE"] + s for s in range(len(FADE_SPEEDS))]
            + [c["PLAY"] + t for t in range(n_tunes)] + [c["FX"] + i for i in range(n_fx)])


def intro_ticks(chip_s, looped):
    """The Timer B ticks the driver counts from a tune's key-on (music_table): a looped tune's intro
    (chip_s: its length at the chip's rate) less INTRO_MARGIN_S, floored, so END = the loop's end is
    written before the intro ends whatever Timer B's phase; an ending tune's whole length, rounded."""
    if looped:
        return math.floor((chip_s - INTRO_MARGIN_S) * Z80_TICK_HZ)
    return round(chip_s * Z80_TICK_HZ)


def chip_rate(dn):
    """The rate the YM2610 plays ADPCM-B at for delta-N dn."""
    return dn * adpcm.RATE_B_BASE / 65536


def fade_ticks(tick_s):
    """MCDRV's fade (64 x speed music ticks) in Timer B ticks, per FADE_SPEEDS."""
    return [round(64 * s * tick_s * Z80_TICK_HZ) for s in FADE_SPEEDS]


def fx_index(effect_of):
    """{cue: effect index} -> the 256-byte table cue -> effect index, $FF = no sample."""
    t = [0xFF] * CUE_COUNT
    for c, i in effect_of.items():
        if not 0 <= c < CUE_COUNT or not 0 <= i < 0xFF:
            raise ValueError("cue $%X -> effect %d" % (c, i))
        t[c] = i
    return t


def fx_frames(length, stat, frame_s=ORIG_FRAME_S):
    """Game steps the original's _ADPCMSNS answers busy after an _ADPCMOUT of `length` bytes at
    `stat` (busy while fewer have passed): ceil(length x 2 / STAT_HZ[stat >> 8] s, in the
    original's frames, + the tail). The shim's busy model counts them (SND_FX_FRAMES, words: the
    longest effect, bom6, is 311 steps)."""
    return math.ceil(length * 2 / STAT_HZ[stat >> 8] / frame_s + BUSY_TAIL_FRAMES)


def loop_rate(loop_s, nominal=RATE_B_NOMINAL):
    """(k, rate): the loop is k whole 512-sample blocks at rate, about nominal."""
    k = max(1, round(loop_s * nominal / BLOCK))
    return k, k * BLOCK / loop_s


def word(v):
    """v as one of the Z80 tables' 16-bit words; a ValueError when it does not fit."""
    if not 0 <= v <= 0xFFFF:
        raise ValueError("%d does not fit a 16-bit word" % v)
    return v


def loop_words(t):
    """A tune's music_table loop words: (NO_LOOP, NO_LOOP) for a tune that ends (loop None), else
    its loop's start and end blocks -- a ValueError when either is NO_LOOP (v1.10 Plan 4 Task 6,
    Task 5 review M3: the driver takes a loop word NO_LOOP for a tune that ends and would never
    loop it)."""
    if t["loop"] is None:
        return NO_LOOP, NO_LOOP
    lo, hi = word(t["loop"][0]), word(t["loop"][1])
    if NO_LOOP in (lo, hi):
        raise ValueError("tune %s: a looped tune's loop word is NO_LOOP ($%04X)" % (
            t.get("title", "?"), NO_LOOP))
    return lo, hi


# --- the V-ROM budget (v1.10 Plan 4 Task 3) ----------------------------------------------------

def fx_seconds(length, stat):
    """An effect's real length: its bytes (two 4-bit samples each) at its STAT's rate."""
    return length * 2 / STAT_HZ[stat >> 8]


def fx_pad(stat):
    """The zero pad on each side of an effect before its resampling (samples at its STAT's rate):
    the resampler's half-window at RATE_A, + 1."""
    return math.ceil(32 * STAT_HZ[stat >> 8] / adpcm.RATE_A) + 1


def fx_bytes(length, stat):
    """The V-ROM bytes of an effect of `length` MSM6258 bytes played at `stat`, as fx_pcm makes it:
    resampled to RATE_A between the resampler's zero pads, 4 bits a sample, whole 256-byte blocks."""
    src = STAT_HZ[stat >> 8]
    samples = int((length * 2 + 2 * fx_pad(stat)) * adpcm.RATE_A / src)
    return len(adpcm.pack_blocks(bytes((samples + 1) // 2)))


def pack_fx(sizes):
    """(starts, end): effects of these byte sizes laid from 0 in order, as adpcm.VRom does (an
    ADPCM-A sample never crosses a 1 MB boundary: one that would starts at the next)."""
    starts, at = [], 0
    for n in sizes:
        if n > MB:
            raise ValueError("an effect of %d bytes, over 1 MB" % n)
        if at >> 20 != (at + n - 1) >> 20:
            at = ((at >> 20) + 1) << 20
        starts.append(at)
        at += n
    return starts, at


def tune_bytes(t, rate):
    """A tune's V-ROM bytes at `rate` (t: its meta.json entry): a looped tune's intro and one loop,
    each whole 512-sample blocks, the loop k blocks at its own rate about `rate` (loop_rate), the
    intro at that rate rounded up; an ending tune whole, rounded up. Nothing is trimmed."""
    if t["loop_s"] is None:
        return math.ceil(t["end_s"] * rate / BLOCK) * BLOCK // 2
    k, r = loop_rate(t["loop_s"], rate)
    return (math.ceil(t["intro_s"] * r / BLOCK) + k) * BLOCK // 2


def tune_seconds(t):
    """A tune's length: intro + loop, or the whole of an ending tune."""
    return t["end_s"] if t["loop_s"] is None else t["intro_s"] + t["loop_s"]


def budget(meta, game_dir, rate):
    """What the V-ROM holds at `rate`: {"effects": bytes (v110.EFFECTS, each from its PCM_DAT file's
    real length at its STAT, laid from 0 with the 1 MB rule's gaps), "tunes": {NN: bytes},
    "total": bytes, "seconds": {NN: the tune's length}} (meta: Task 2's meta.json)."""
    sizes = [fx_bytes(os.path.getsize(os.path.join(game_dir, "PCM_DAT", name)), stat)
             for _, name, stat in v110.EFFECTS]
    _, effects = pack_fx(sizes)
    tunes = {nn: tune_bytes(t, rate) for nn, t in meta["tunes"].items()}
    return {"effects": effects, "tunes": tunes, "total": effects + sum(tunes.values()),
            "seconds": {nn: tune_seconds(t) for nn, t in meta["tunes"].items()}}


def pick_rate(meta, game_dir, vrom_size):
    """The tunes' rate: RATE_TARGET when everything fits `vrom_size`; else the highest multiple of
    100 Hz that fits, for all tunes alike; below RATE_FLOOR a ValueError (to the user)."""
    if budget(meta, game_dir, RATE_TARGET)["total"] <= vrom_size:
        return RATE_TARGET
    for rate in range((RATE_TARGET - 1) // 100 * 100, RATE_FLOOR - 1, -100):
        if budget(meta, game_dir, rate)["total"] <= vrom_size:
            return rate
    raise ValueError("below the user's floor 18.5 kHz")


def print_budget(meta, game_dir, vrom_size):
    """--budget: per tune its seconds and bytes at RATE_TARGET, the effects, the totals at the
    candidate rates and the rate pick_rate takes for `vrom_size`. 0, or 1 when none fits."""
    b = budget(meta, game_dir, RATE_TARGET)
    stems = {"%02X" % n: stem for n, stem in v110.TUNES}
    print("budget at %d Hz (bytes, whole 256-byte blocks):" % RATE_TARGET)
    for nn in sorted(b["tunes"]):
        t = meta["tunes"][nn]
        print("  tune $%s %-8s %8.3f s %10d   %s" % (
            nn, stems.get(nn, "?"), b["seconds"][nn], b["tunes"][nn],
            "ends" if t["loop_s"] is None else "intro %.3f + loop %.3f" % (t["intro_s"], t["loop_s"])))
    print("  music %d tunes   %8.3f s %10d" % (len(b["tunes"]), sum(b["seconds"].values()),
                                              sum(b["tunes"].values())))
    secs = sum(fx_seconds(os.path.getsize(os.path.join(game_dir, "PCM_DAT", n)), s)
               for _, n, s in v110.EFFECTS)
    print("  effects %d       %8.3f s %10d   (ADPCM-A, %.1f Hz)" % (
        len(v110.EFFECTS), secs, b["effects"], adpcm.RATE_A))
    print("  total                       %10d   (%.3f MB)" % (b["total"], b["total"] / MB))
    for rate in (22000, 21000, 20000, 19000, RATE_FLOOR):
        t = budget(meta, game_dir, rate)["total"]
        print("total at %5d Hz: %10d bytes (%.3f MB)" % (rate, t, t / MB))
    try:
        print("rate for %d MB: %d Hz" % (vrom_size // MB, pick_rate(meta, game_dir, vrom_size)))
    except ValueError as e:
        print("rate for %d MB: none (%s)" % (vrom_size // MB, e))
        return 1
    return 0


# --- the signals -----------------------------------------------------------------------------

def highpass(x, fs, hz=HP_HZ):
    """One-pole DC blocker y[n] = x[n] - x[n-1] + R y[n-1] from a zero state."""
    r = math.exp(-2 * math.pi * hz / fs)
    out, px, py = [], 0.0, 0.0
    for v in np.asarray(x, dtype=np.float64).tolist():
        py = v - px + r * py
        px = v
        out.append(py)
    return np.array(out)


def taper_out(n):
    """The raised-cosine weights of an n-sample ease to 0 (the last weight 0)."""
    return 0.5 + 0.5 * np.cos(np.pi * np.arange(1, n + 1) / n)


def fx_signal(data, stat):
    """One MSM6258 file as the X68000 plays it at `stat`: decoded from the idle floor, at MAME's
    level beside the music, the floor (its silence) as 0, the DC high-pass (at the STAT's rate)."""
    e = MSM_MIX * (msm6258.decode(data).astype(np.float64) - MSM_FLOOR)
    return highpass(e, STAT_HZ[stat >> 8])


def fx_pcm(data, stat, gain):
    """One MSM6258 file played at `stat` -> PCM at RATE_A for encode_a: fx_signal, a taper to 0 at
    the end, the gain; resampled from the STAT's rate between zero pads, so it starts and ends at
    0."""
    src = STAT_HZ[stat >> 8]
    e = fx_signal(data, stat)
    n = min(len(e), max(1, round(FX_TAPER_S * src)))
    e[len(e) - n:] *= taper_out(n)
    pad = np.zeros(fx_pad(stat))
    return adpcm.resample(np.concatenate([pad, e * gain, pad]), src, adpcm.RATE_A)


def fx_level(data, stat):
    """An effect's processed peak at gain 1 (before resampling)."""
    return float(np.abs(fx_signal(data, stat)).max())


def read_wav(path):
    with wave.open(path) as w:
        if w.getframerate() != REC_RATE or w.getsampwidth() != 2 or w.getnchannels() != 2:
            raise ValueError("%s: expected 16-bit stereo %d Hz" % (path, REC_RATE))
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    return x.reshape(-1, 2).astype(np.float64)


def tune_pcm(stereo, first_keyon_s):
    """A tune's recording -> mono at 48 kHz, the silence before its first key-on as 0 (its median),
    the DC high-pass."""
    m = stereo.mean(axis=1)
    quiet = int(first_keyon_s * REC_RATE) - REC_RATE // 1000
    if quiet < REC_RATE // 1000:
        raise ValueError("no silence before the first key-on")
    return highpass(m - np.median(m[:quiet]), REC_RATE)


def ending_pcm(y, end_s, rate):
    """An ending tune at `rate` (y, from the play call) -> its one piece: whole blocks that cover
    end_s, the recording's last END_TAPER_S (before the piece's end, or before the recording's own
    end) easing to 0, silence after it. ValueError when y stops before end_s."""
    n = math.ceil(end_s * rate / BLOCK) * BLOCK
    if len(y) < int(end_s * rate):
        raise ValueError("the recording (%d samples) stops before its end (%.6f s)" % (len(y), end_s))
    m = min(len(y), n)
    z = np.zeros(n)
    z[:m] = y[:m]
    k = min(m, round(END_TAPER_S * rate))
    z[m - k:m] *= taper_out(k)
    return z


def loop_start(y, intro, period, dmax, land=LAND_SCORE):
    """(d, t): the loop starts at sample t (y's rate) and the intro is y[d:t], whole blocks.
    The loop is y[t:t + period]. t is searched over the block after the intro's end (intro, in
    samples) for the quietest seams: twice the restart's (the loop's last sample, which the
    restart cuts to 0, and its first LOOP_SCORE_SPAN, which the decoder climbs to from 0: their
    peak; it comes at every repeat) plus the landing's (the intro's last `land` samples: their
    mean; once per play); d = t mod 512 must leave the music (d <= dmax)."""
    t0 = math.ceil(intro)
    best = None
    for t in range(t0, t0 + BLOCK):
        d = t % BLOCK
        if d > dmax:
            continue
        restart = max(abs(y[t + period - 1]), np.abs(y[t:t + LOOP_SCORE_SPAN]).max())
        score = 2 * restart + np.abs(y[t - land:t]).mean()
        if best is None or score < best[0]:
            best = (score, d, t)
    return best[1], best[2]


def b_end_state(data):
    """ADPCM-B decoder state (accumulator, step) after `data`, from the chip's start state."""
    acc, step = 0, adpcm.B_STEP_MIN
    for n in adpcm._bytes_to_nibbles(data):
        d = (2 * (n & 7) + 1) * step // 8
        acc = max(-32768, min(32767, acc + (-d if n & 8 else d)))
        step = max(adpcm.B_STEP_MIN, min(adpcm.B_STEP_MAX, step * adpcm.B_SCALE[n & 7] // 64))
    return acc, step


def land_intro(intro, rate):
    """(bytes, delta_n, (fade, hold)): the intro encoded so that it ends in the decoder's start
    state: its last `fade` samples before `hold` samples of silence ease out, the shortest of
    LANDINGS after which the encoding ends on the minimum step within one smallest step (15) of 0.
    The head before the longest landing is encoded once (adpcm.encode_b_state); each try encodes
    only the tail from that state."""
    n = len(intro)
    longest = max(f + h for f, h in LANDINGS)
    head = max(0, n - longest)
    head = head - head % 2                      # whole bytes: the tail starts on a high nibble
    z0 = np.asarray(intro, dtype=np.float64)
    nib_head, state = adpcm.encode_b_state(z0[:head])
    for fade, hold in sorted(LANDINGS, key=lambda fh: (fh[0] + fh[1], fh[1])):
        z = z0[head:].copy()
        m = len(z)
        z[m - hold - fade:m - hold] *= taper_out(fade)
        z[m - hold:] = 0
        nib_tail, (acc, step) = adpcm.encode_b_state(z, state)
        if step == adpcm.B_STEP_MIN and abs(acc) <= adpcm.B_STEP_MIN // 8:
            data = adpcm._nibbles_to_bytes(nib_head + nib_tail)
            return data, round(rate / adpcm.RATE_B_BASE * 65536), (fade, hold)
    raise ValueError("the intro does not land in %d samples" % longest)


# --- the tables and the build ------------------------------------------------------------------

def read_tables(mem):
    """(cues, tunes) from the start-up snapshot (base-0, at v110.SOUND's places): {cue: (stat,
    length, sample, pr)} for the cues with a sample, {entry: (data, size)} for the tune entries
    with a file."""
    cues = {}
    for c in range(CUE_COUNT):
        stat, length, ptr, pr = struct.unpack_from(">HIIH", mem, CUE_TABLE + CUE_SIZE * c)
        if length:
            cues[c] = (stat, length, ptr, pr)
    tunes = {}
    for e in range(TUNE_COUNT):
        ptr, size = struct.unpack_from(">II", mem, TUNE_TABLE + TUNE_SIZE * e)
        if size:
            tunes[e] = (ptr, size)
    return cues, tunes


def effects_of(cues, mem, game_dir):
    """The 35 effects, v110.EFFECTS' order: [{"cue" (the lowest), "cues", "file", "stat", "pr",
    "data"}], each cue in the effect of its own (sample, STAT); every file equal to its sample
    block in the snapshot and to every cue's length. ValueError on any difference."""
    groups = {}
    for c in sorted(cues):
        stat, length, ptr, pr = cues[c]
        groups.setdefault((ptr, stat), []).append(c)
    lowest = {cs[0]: key for key, cs in groups.items()}
    if sorted(lowest) != sorted(c for c, _, _ in v110.EFFECTS):
        raise ValueError("the cue table's (sample, STAT) pairs, by lowest cue %s, are not "
                         "v110.EFFECTS'" % ["$%02X" % c for c in sorted(lowest)])
    fx = []
    for cue, name, stat in v110.EFFECTS:
        ptr, t_stat = lowest[cue]
        with open(os.path.join(game_dir, "PCM_DAT", name), "rb") as f:
            data = f.read()
        members = groups[(ptr, t_stat)]
        if t_stat != stat or {cues[c][1] for c in members} != {len(data)} \
                or mem[ptr:ptr + len(data)] != data:
            raise ValueError("cue $%02X: STAT $%X, lengths %s, %s %d bytes (its sample block %s)" % (
                cue, t_stat, sorted({cues[c][1] for c in members}), name, len(data),
                "equal" if mem[ptr:ptr + len(data)] == data else "differs"))
        fx.append({"cue": cue, "cues": members, "file": name, "stat": stat, "pr": cues[cue][3],
                   "data": data})
    return fx


def check_tunes(tunes):
    """The tune table's entries with a file name 13 data blocks; v110.TUNES' entries are each the
    lowest entry of one."""
    lowest = {}
    for e in sorted(tunes):
        lowest.setdefault(tunes[e][0], e)
    if sorted(lowest.values()) != sorted(e for e, _ in TUNES):
        raise ValueError("the tune table's lowest entries %s, expected %s" % (
            ["$%02X" % e for e in sorted(lowest.values())], ["$%02X" % e for e, _ in TUNES]))


def build(rec_dir, game_dir, mem):
    with open(os.path.join(rec_dir, "meta.json")) as f:
        meta = json.load(f)
    cues, tunes = read_tables(mem)
    check_tunes(tunes)
    fx = effects_of(cues, mem, game_dir)
    rec = meta["effects"]["cues"]
    for e in fx:
        r = rec.get("%02X" % e["cue"])
        if r is None or (r["file"], r["stat"], r["length"]) != (e["file"], e["stat"], len(e["data"])):
            raise ValueError("cue $%02X: the recording's %s, the table's %s" % (
                e["cue"], r, (e["file"], e["stat"], len(e["data"]))))
    effect_of = {c: i for i, e in enumerate(fx) for c in e["cues"]}

    mus = []
    for entry, stem in TUNES:
        m = meta["tunes"]["%02X" % entry]
        if m["stem"] != stem:
            raise ValueError("tune $%02X: recorded %s, expected %s" % (entry, m["stem"], stem))
        pcm = tune_pcm(read_wav(os.path.join(rec_dir, m["file"])), m["first_keyon_s"])
        mus.append({"entry": entry, "stem": stem, "title": stem[4:] if stem.startswith("SZ2_") else stem,
                    "meta": m, "pcm": pcm})

    peak_music = max(float(np.abs(t["pcm"]).max()) for t in mus)
    peak_fx = max(fx_level(e["data"], e["stat"]) for e in fx)
    gain = PEAK / max(peak_music, peak_fx * FX_SCALE)

    vrom = adpcm.VRom()
    peak_enc = 0.0
    for i, e in enumerate(fx):
        y = fx_pcm(e["data"], e["stat"], gain * FX_SCALE)
        peak_enc = max(peak_enc, float(np.abs(y).max()))
        e["start"], e["end"] = vrom.add_a("fx%d" % i, adpcm.encode_a(y))
        e["samples"] = len(y)
        e["pad"] = fx_pad(e["stat"])
    for t in mus:
        m = t["meta"]
        if m["loop_s"] is None:
            r = float(RATE_B_NOMINAL)
            y = adpcm.resample(t["pcm"] * gain, REC_RATE, r)
            z = ending_pcm(y, m["end_s"], r)
            peak_enc = max(peak_enc, float(np.abs(z).max()))
            enc, dn = adpcm.encode_b(z, r)
            if len(enc) % 256:
                raise ValueError("%s: not whole blocks" % t["stem"])
            t.update(rate=r, blocks=len(z) // BLOCK, delta_n=dn, trim=0, loop_at=None, landing=None,
                     intro=vrom.add_b("tune%02X" % t["entry"], enc), loop=None,
                     intro_ticks=round(len(z) / r * Z80_TICK_HZ), fade_ticks=fade_ticks(m["tick_s"]))
            continue
        k, r = loop_rate(m["loop_s"])
        y = adpcm.resample(t["pcm"] * gain, REC_RATE, r)
        period = k * BLOCK
        d, at = loop_start(y, m["intro_s"] * r, period, int(m["first_keyon_s"] * r) - 8)
        if at + period + RESAMPLE_EDGE > len(y):
            raise ValueError("%s: the recording ends inside the loop" % t["stem"])
        intro, loop = y[d:at], y[at:at + period]
        peak_enc = max(peak_enc, float(np.abs(intro).max()), float(np.abs(loop).max()))
        enc_i, dn, landing = land_intro(intro, r)
        enc_l, _ = adpcm.encode_b(loop, r)
        if len(enc_i) % 256 or len(enc_l) != k * 256:
            raise ValueError("%s: intro/loop not whole blocks" % t["stem"])
        t.update(rate=r, blocks=k, delta_n=dn, trim=d, loop_at=at, landing=landing,
                 intro=vrom.add_b("intro%02X" % t["entry"], enc_i),
                 loop=vrom.add_b("loop%02X" % t["entry"], enc_l),
                 intro_ticks=intro_ticks(len(intro) / chip_rate(dn), looped=True),
                 fade_ticks=fade_ticks(m["tick_s"]))
    if peak_enc >= 32768:
        raise ValueError("encoded peak %.0f: lower PEAK" % peak_enc)
    return {"vrom": vrom.image(), "vrom_used": len(vrom.data), "fx": fx, "tunes": mus,
            "gain": gain, "peak_music": peak_music, "peak_fx": peak_fx, "peak_encoded": peak_enc,
            "fx_index": fx_index(effect_of), "fx_cue": [e["cue"] for e in fx],
            "fx_frames": [fx_frames(len(e["data"]), e["stat"]) for e in fx]}


# ------------------------------------------------------------------------------------ output

HEADER = "generated by tools/mksound.py from the original's dump - do not edit or commit (build/ only)"


def render_z80(res):
    L = ["; " + HEADER, "; the Z80 driver's sound data (z80asm); the 68k's side is sound68k.inc", "",
         "; commands (68k -> Z80 on port $00; the reply on port $0C is the command | CMD_ECHO)"]
    for name, v, what in COMMANDS:
        L.append("%-20s equ $%02X        ; %s" % ("CMD_" + name + ":", v, what))
    L += ["", "; Timer B: Z80_TICK_HZ = %d / (2304 x (256 - TIMER_B_VALUE)) = %.9f Hz" % (
        adpcm.YM_CLOCK, Z80_TICK_HZ),
          "%-20s equ %d" % ("TIMER_B_VALUE:", TIMER_B_VALUE),
          "%-20s equ %d        ; Z80_TICK_HZ x 1000, rounded" % (
              "Z80_TICK_MILLIHZ:", round(Z80_TICK_HZ * 1000)),
          "", "; output levels the gain was derived for (tools/mksound.py: keep them)",
          "%-20s equ $%02X        ; ADPCM-A total level" % ("ADPCMA_TOTAL:", ADPCMA_TOTAL),
          "%-20s equ $%02X        ; ADPCM-A channel: both sides, level $1F" % (
              "ADPCMA_LEVEL:", ADPCMA_LEVEL),
          "%-20s equ $%02X        ; ADPCM-B level" % ("ADPCMB_LEVEL:", ADPCMB_LEVEL),
          "", "%-20s equ %d" % ("SFX_COUNT:", len(res["fx"])),
          "%-20s equ %d" % ("MUSIC_COUNT:", len(res["tunes"])),
          "%-20s equ %d" % ("FADE_SPEEDS:", len(FADE_SPEEDS)),
          "%-20s equ 4          ; bytes per sfx_table row" % "SFX_ROW:",
          "%-20s equ 12         ; bytes per music_table row" % "MUSIC_ROW:",
          "%-20s equ %d          ; bytes per fade_ticks row" % ("FADE_ROW:", 2 * len(FADE_SPEEDS)),
          "%-20s equ $%04X      ; music_table's loop words for a tune that ends (no loop)" % (
              "NO_LOOP:", NO_LOOP),
          "", "; effects (ADPCM-A, 18,518.5 Hz) by effect index: start, end (256-byte units, end",
          "; inclusive); an effect is a (sample, STAT) pair: its lowest cue, file, STAT",
          "sfx_table:"]
    for i, e in enumerate(res["fx"]):
        L.append("    dw      $%04X, $%04X    ; %2d: cue $%02X %s $%03X, %.3f s" % (
            word(e["start"]), word(e["end"]), i, e["cue"], e["file"], e["stat"],
            e["samples"] / adpcm.RATE_A))
    L += ["", "; tunes (ADPCM-B) by tune index: intro start, intro end, loop start, loop end (256-byte",
          "; units, end inclusive; the loop follows the intro), delta-N, intro_ticks (the intro's",
          "; length in Timer B ticks). A tune that ends is one piece: its loop words NO_LOOP, its",
          "; intro_ticks its whole length", "music_table:"]
    for i, t in enumerate(res["tunes"]):
        loop = loop_words(t)
        L.append("    dw      $%04X, $%04X, $%04X, $%04X, $%04X, %d    ; %d: tune $%02X %s, %.2f Hz%s" % (
            word(t["intro"][0]), word(t["intro"][1]), loop[0], loop[1],
            word(t["delta_n"]), word(t["intro_ticks"]), i, t["entry"], t["title"], t["rate"],
            "" if t["loop"] else ", ends"))
    L += ["", "; fade lengths in Timer B ticks by tune index, then speed index (speeds %s):" % (
        " ".join("$%02X" % s for s in FADE_SPEEDS)), "; 64 x speed x the tune's music tick",
          "fade_ticks:"]
    for i, t in enumerate(res["tunes"]):
        L.append("    dw      %s    ; %d: %s, tick %.6f s" % (
            ", ".join("%d" % word(n) for n in t["fade_ticks"]), i, t["title"], t["meta"]["tick_s"]))
    return "\n".join(L) + "\n"


def render_68k(res):
    L = ["; " + HEADER,
         "; the 68k's sound numbers (vasm); the Z80's side is sound.inc. SND_FX_INDEX, SND_FX_CUE",
         "; and SND_FX_FRAMES are tables: include this file where data may sit. The P-ROM",
         "; addresses (SND_TUNE_PTR_*, SND_CUE_TABLE) are in game.inc (tools/link.py).", "",
         "; commands written to REG_SOUND; the Z80 replies the command | SND_CMD_ECHO"]
    for name, v, what in COMMANDS:
        L.append("%-24s EQU $%02X   ; %s" % ("SND_CMD_" + name, v, what))
    L += ["", "; MCDRV fade speeds by speed index (SND_CMD_FADE + index)"]
    for i, s in enumerate(FADE_SPEEDS):
        L.append("%-24s EQU $%02X" % ("SND_FADE_SPEED_%d" % i, s))
    L += ["%-24s EQU %d" % ("SND_FADE_SPEEDS", len(FADE_SPEEDS)), "",
          "; tunes by tune index (SND_CMD_PLAY + index): the BGM number (the lowest that names it)"]
    for i, t in enumerate(res["tunes"]):
        L.append("%-24s EQU $%02X   ; %s%s" % ("SND_TUNE_%d" % i, t["entry"], t["stem"],
                                               "" if t["loop"] else ", ends"))
    L += ["%-24s EQU %d" % ("SND_TUNE_COUNT", len(res["tunes"])),
          "%-24s EQU %d" % ("SND_FX_COUNT", len(res["fx"])), "",
          "; cue (0-$%02X) -> effect index (SND_CMD_FX + index), $FF = the cue has no sample; an" % (
              CUE_COUNT - 1),
          "; effect is a (sample, STAT) pair", "SND_FX_INDEX:"]
    t = res["fx_index"]
    for k in range(0, len(t), 16):
        L.append("    dc.b    %s   ; cues $%02X-$%02X" % (
            ",".join("$%02X" % v for v in t[k:k + 16]), k, k + 15))
    L += ["", "; effect index -> its lowest cue", "SND_FX_CUE:"]
    c = res["fx_cue"]
    for k in range(0, len(c), 16):
        L.append("    dc.b    %s   ; effects %d-%d" % (
            ",".join("$%02X" % v for v in c[k:k + 16]), k, min(k + 16, len(c)) - 1))
    L += ["", "; effect index -> the game steps _ADPCMSNS answers busy after its _ADPCMOUT (the",
          "; original's frames, the bytes at the effect's STAT rate: tools/mksound.py fx_frames), a word",
          "; each", "    even", "SND_FX_FRAMES:"]
    f = res["fx_frames"]
    for k in range(0, len(f), 16):
        L.append("    dc.w    %s   ; effects %d-%d" % (
            ",".join("%d" % word(v) for v in f[k:k + 16]), k, min(k + 16, len(f)) - 1))
    return "\n".join(L) + "\n"


def summary(res):
    return {
        "note": HEADER,
        "rate_a": adpcm.RATE_A, "z80_tick_hz": Z80_TICK_HZ, "timer_b": TIMER_B_VALUE,
        "levels": {"adpcma_total": ADPCMA_TOTAL, "adpcma_level": ADPCMA_LEVEL,
                   "adpcmb_level": ADPCMB_LEVEL, "a_out": adpcm_a_out(ADPCMA_TOTAL, ADPCMA_LEVEL),
                   "b_out": adpcm_b_out(ADPCMB_LEVEL), "fx_scale": FX_SCALE},
        "gain": res["gain"], "peak_music": res["peak_music"], "peak_fx": res["peak_fx"],
        "peak_encoded": res["peak_encoded"], "msm_mix": MSM_MIX, "hp_hz": HP_HZ,
        "vrom_size": adpcm.VROM_SIZE, "vrom_used": res["vrom_used"], "fx_index": res["fx_index"],
        "orig_frame_s": ORIG_FRAME_S, "busy_tail_frames": BUSY_TAIL_FRAMES,
        "effects": [{"index": i, "cue": e["cue"], "cues": e["cues"], "file": e["file"],
                     "stat": e["stat"], "pr": e["pr"], "start": e["start"], "end": e["end"],
                     "samples": e["samples"], "pad": e["pad"], "length": len(e["data"]),
                     "busy_frames": f}
                    for i, (e, f) in enumerate(zip(res["fx"], res["fx_frames"]))],
        "tunes": [{"index": i, "entry": t["entry"], "stem": t["stem"], "title": t["title"],
                   "rate": t["rate"], "blocks": t["blocks"], "delta_n": t["delta_n"],
                   "intro": t["intro"], "loop": t["loop"], "end_s": t["meta"]["end_s"],
                   "intro_ticks": t["intro_ticks"], "trim": t["trim"], "loop_at": t["loop_at"],
                   "landing": t["landing"], "fade_ticks": t["fade_ticks"]}
                  for i, t in enumerate(res["tunes"])],
    }


def write(res, out):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "vrom.bin"), "wb") as f:
        f.write(res["vrom"])
    with open(os.path.join(out, "sound68k.inc"), "w") as f:
        f.write(render_68k(res))
    with open(os.path.join(out, "sound.json"), "w") as f:
        json.dump(summary(res), f, indent=1)
    with open(os.path.join(out, "sound.inc"), "w") as f:
        f.write(render_z80(res))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rec", default="build/snd/rec")
    ap.add_argument("--orig", default="build/orig")
    ap.add_argument("--preinit", default="build/preinit")
    ap.add_argument("--out", default="build/snd")
    ap.add_argument("--budget", action="store_true",
                    help="print the V-ROM budget (v1.10's tunes and effects) and the rate, then stop")
    a = ap.parse_args(argv)
    game_dir = os.path.join(a.orig, "disk", "CRS68K")
    if a.budget:
        with open(os.path.join(a.rec, "meta.json")) as f:
            meta = json.load(f)
        return print_budget(meta, game_dir, adpcm.VROM_SIZE)
    with open(os.path.join(a.preinit, "memory.bin"), "rb") as f:
        mem = f.read()
    try:
        res = build(a.rec, game_dir, mem)
    except ValueError as e:
        sys.exit("mksound: %s" % e)
    write(res, a.out)
    fx_bytes_used = (res["fx"][-1]["end"] + 1) * 256
    print("mksound: V-ROM %d KB used of %d MB: %d effects %d KB, %d tunes %d KB; gain %.4f "
          "(effects x %.4f)" % (res["vrom_used"] // 1024, adpcm.VROM_SIZE // MB, len(res["fx"]),
                                fx_bytes_used // 1024, len(res["tunes"]),
                                (res["vrom_used"] - fx_bytes_used) // 1024, res["gain"], FX_SCALE))
    for t in res["tunes"]:
        if t["loop"] is None:
            print("mksound: tune $%02X %-4s %.2f Hz (delta-N %d), ends: %.3f s (%d ticks, %d blocks)" % (
                t["entry"], t["title"], t["rate"], t["delta_n"], t["blocks"] * BLOCK / t["rate"],
                t["intro_ticks"], t["blocks"]))
            continue
        print("mksound: tune $%02X %-4s %.2f Hz (delta-N %d), intro %.3f s (%d ticks, %d samples "
              "of lead-in dropped), loop %d blocks" % (
                  t["entry"], t["title"], t["rate"], t["delta_n"],
                  (t["loop_at"] - t["trim"]) / t["rate"], t["intro_ticks"], t["trim"], t["blocks"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
