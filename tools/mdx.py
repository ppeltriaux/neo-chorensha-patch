"""Read an MDX file (MXDRV's music format): its title, its PDX bank, and its length in ticks.

usage: mdx.py FILE.MDX ...   (prints each file's figures)

The game plays the MDC files (MCDRV's compiled form) of the same tunes; the MDX files are their
sources, beside them on the disk (BGM_DAT/original). v1.10 Plan 4 Task 1 reads them for each
tune's loop or end and its length; the figures are an estimate until Task 2's recordings check
them (tests/tools/test_record_sound.py test_loop_points).

The container and the command lengths: MXDRV's MDX format as its published descriptions give it
(the vgmrips wiki's "MDX File Format", MDX Tools; not in the repo and not fetched by this task:
the lengths are those v0.10's walker docs/notes/sound-recon-scripts/mdx.py used). The check that
the walk stays aligned: every track of the 14 tunes reaches its $F1 on a tick a multiple of 12
from the others (the echo tracks' delay), and v0.10's figures for S1, S2 and B1 come out again
(intros 6336 / 3072 / 576 on track A, loops 7680 / 6912 / 5856, the mid-song $FF ticks).
- the title (Shift-JIS) up to CR LF EOF ($0D $0A $1A); the PDX file name up to a NUL;
- the data block, at the byte after the NUL: a word, the voice data's offset, then one word per
  channel, its track's offset; every offset is from the data block's start. The channels are
  (first track's offset - 2) / 2: 9 (FM A-H, ADPCM P) or 16 (with PCM8's Q-W).
- A track is a byte stream:
  $00-$7F          rest of n + 1 ticks
  $80-$DF nn       note (pitch n - $80) of nn + 1 ticks
  $E7 $01 nn       fade out (another sub-command: ValueError)                $E8      PCM8 mode         $E9 nn   LFO delay
  $EA/$EB/$EC $80 | $81                  LFO off / on (MH, MA, MP)
  $EA/$EB/$EC n1-n5                       LFO set (5 bytes)
  $ED nn           noise / ADPCM rate      $EE      wait for sync     $EF nn   send sync
  $F0 nn           key-on delay
  $F1 $00          end of the track        $F1 ww   loop: back to the address after the 3
                                           bytes + ww (signed, negative)
  $F2 ww portamento  $F3 ww detune
  $F4 ww           repeat escape: on the last pass, to the address after the 3 bytes + ww
  $F5 ww           repeat end: back to the body (the address after the 3 bytes + ww is the
                   repeat start's counter byte or the byte after it)
  $F6 nn $00       repeat start: the body runs nn times
  $F7 legato  $F8 nn gate time  $F9 volume up  $FA volume down  $FB nn volume  $FC nn pan
  $FD nn voice  $FE rr dd OPM register  $FF nn tempo (OPM Timer B value)

read() walks every track from its start to its $F1: the tick it reaches there is the track's
length, the tick at the loop's target its intro. A tune loops when its tracks loop;
"loop_ticks" is the loop body's length, None when the tune ends. Tracks with no length (empty)
are left out. The $FF tempo values are the MDX's: v0.10 found MCDRV playing its MDC at one tempo
where the MDX has mid-song $FF commands (docs/notes/sound-recon.md "MDX vs MDC").
"""
import struct
import sys

OPERANDS = {0xE8: 0, 0xE9: 1, 0xED: 1, 0xEE: 0, 0xEF: 1, 0xF0: 1, 0xF2: 2, 0xF3: 2, 0xF7: 0,
            0xF8: 1, 0xF9: 0, 0xFA: 0, 0xFB: 1, 0xFC: 1, 0xFD: 1, 0xFE: 2, 0xFF: 1}
LFO = (0xEA, 0xEB, 0xEC)
MAX_STEPS = 1_000_000


def _s16(d, i):
    return struct.unpack_from(">h", d, i)[0]


def container(data):
    """(title, pdx, base, voice offset, [track offsets]) of an MDX file's bytes."""
    t = data.find(b"\r\n\x1a")
    if t < 0:
        raise ValueError("no title end (CR LF EOF)")
    title = data[:t].decode("shift_jis", "replace").strip()
    e = data.index(b"\0", t + 3)
    pdx = data[t + 3:e].decode("shift_jis", "replace")
    base = e + 1
    voices, first = struct.unpack_from(">HH", data, base)
    if first < 4 or first % 2:
        raise ValueError("bad first track offset $%X" % first)
    n = (first - 2) // 2
    tracks = list(struct.unpack_from(">%dH" % n, data, base + 2))
    return title, pdx, base, voices, tracks


def track(data, start):
    """Walk one track from start: {"end": tick at $F1, "loop": tick at the loop target or None,
    "tempos": [(tick, value)], "notes": n}."""
    pos, tick, notes = start, 0, 0
    reps = []                    # [left, body start, start's address]
    first = {}                   # address -> tick at its first visit outside any repeat
    tempos = []
    for _ in range(MAX_STEPS):
        if not reps:
            first.setdefault(pos, tick)
        c = data[pos]
        if c < 0x80:
            tick += c + 1
            pos += 1
        elif c < 0xE0:
            tick += data[pos + 1] + 1
            notes += 1
            pos += 2
        elif c in LFO:
            pos += 2 if data[pos + 1] in (0x80, 0x81) else 6
        elif c == 0xE7:
            if data[pos + 1] != 0x01:
                raise ValueError("unknown $E7 sub-command $%02X at +$%X" % (data[pos + 1], pos - start))
            pos += 3
        elif c == 0xF6:
            reps.append([data[pos + 1], pos + 3, pos])
            pos += 3
        elif c == 0xF5:
            after = pos + 3
            to = after + _s16(data, pos + 1)
            if not reps or not reps[-1][2] + 1 <= to <= reps[-1][1]:
                raise ValueError("$F5 at +$%X: no repeat start at +$%X" % (pos - start, to - start))
            reps[-1][0] -= 1
            if reps[-1][0] > 0:
                pos = reps[-1][1]
            else:
                reps.pop()
                pos = after
        elif c == 0xF4:
            after = pos + 3
            if not reps:
                raise ValueError("$F4 at +$%X outside a repeat" % (pos - start))
            if reps[-1][0] == 1:
                reps.pop()
                pos = after + _s16(data, pos + 1)
            else:
                pos = after
        elif c == 0xF1:
            if data[pos + 1] == 0:
                return {"end": tick, "loop": None, "tempos": tempos, "notes": notes}
            to = pos + 3 + _s16(data, pos + 1)
            if to not in first:
                raise ValueError("$F1 at +$%X: loop target +$%X not reached outside a repeat"
                                 % (pos - start, to - start))
            return {"end": tick, "loop": first[to], "tempos": tempos, "notes": notes}
        elif c in OPERANDS:
            if c == 0xFF:
                tempos.append((tick, data[pos + 1]))
            pos += 1 + OPERANDS[c]
        else:
            raise ValueError("unknown command $%02X at +$%X" % (c, pos - start))
    raise ValueError("track at $%X runs away" % start)


def read(path):
    """{"title", "pdx", "ticks", "loop_ticks" (None: the tune ends), "tempos", "tempo_events"}.

    A track may start late (a 12-tick echo track): its intro is longer, its loop body the same.
    "ticks" is the longest track's (the tune repeats once every track is in its loop), the loop
    body is the tracks' common one; tracks whose bodies differ, or a tune with some tracks looping
    and some ending, are a ValueError. "tempo_events": every $FF met on the walk (intro + one
    loop) as (tick, track, value), by tick then track (several tracks often write different values
    at one tick); "tempos": their values in that order, a value equal to the one before left out
    (it loses the tick and the track: use tempo_events for where a change falls)."""
    with open(path, "rb") as f:
        data = f.read()
    title, pdx, base, _, offsets = container(data)
    runs = [track(data, base + o) for o in offsets]
    live = [r for r in runs if r["end"] > 0]
    if not live:
        raise ValueError("%s: no track has a length" % path)
    loops = {None if r["loop"] is None else r["end"] - r["loop"] for r in live}
    if len(loops) != 1:
        raise ValueError("%s: the tracks disagree: loop bodies %s" % (path, sorted(loops, key=str)))
    events = sorted((t, i, v) for i, r in enumerate(runs) for t, v in r["tempos"])
    tempos = []
    for _, _, v in events:
        if not tempos or tempos[-1] != v:
            tempos.append(v)
    return {"title": title, "pdx": pdx, "ticks": max(r["end"] for r in live),
            "loop_ticks": loops.pop(), "tempos": tempos, "tempo_events": events}


def main(argv):
    for path in argv:
        r = read(path)
        loop = "ends" if r["loop_ticks"] is None else "loop %d ticks (intro %d)" % (
            r["loop_ticks"], r["ticks"] - r["loop_ticks"])
        print("%s: %r pdx %r, %d ticks, %s, tempos %s" % (path, r["title"], r["pdx"], r["ticks"],
                                                        loop, r["tempos"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
