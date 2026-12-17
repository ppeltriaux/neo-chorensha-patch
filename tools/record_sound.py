"""Record v1.10's 13 tunes and 35 effects from MAME x68000, with the loop points (v1.10 Plan 4 Task 2).

  .venv/bin/python -I tools/record_sound.py --orig build/orig --out build/snd/rec

MAME runs (tests/x68k/run.py + rec_sound.lua, MAME's -wavwrite), at most RUNS_MAX side by side:
  tunes_<n>  CONFIGURE's MUSIC TEST: music_test = the BGM number, A (bgm_stop, bgm_play), one slot
             per tune (plan_tunes: runs of at most RUN_MAX_S emulated seconds)
  effects    CONFIGURE's SE TEST: se_test = the cue, A (se_clear, se_play), one cue every FX_GAP_S
The game's own sound tests, as Task 1's probe triggered every tune and effect
(docs/notes/v110-sound.md "Recon"). The menu sounds of the navigation end long before the first
action (FIRST_ACTION_S after t0), and no effect plays in a tunes run (its MSM6258 writes are logged).

The tunes (TUNES, from tools/v110.py's TUNES and the MDX files, tools/mdx.py): a looped tune's slot
is its intro + 2 loop passes + 10 s, an ending tune's its whole length + 5 s, at the tempo of the
MDX's first $FF (tick_estimate: MCDRV's own tick, set at the play, is within 1% of it).

Writes, all derived from the user's disk image (build/ only, never git):
  tune_<NN>.wav  (NN the BGM number, hex) stereo 48 kHz int16 (channels 0-1 of MAME's 6-channel WAV:
      the stereo speaker; the other four are the floppy drives), from the MCDRV fn $02 (play)
      dispatch: a looped tune's intro + 2 loop passes, an ending tune's whole length (to end_s),
      each with its mean taken out
  effects.wav   the 35 effects FX_GAP_S apart, the MSM6258's hold level removed
  meta.json     tunes[NN] = {file, stem, play_s, first_keyon_s, tick_s, intro_s, loop_s | null,
                end_s | null, loop_ticks | null, ...}; effects = {file, cues[CC] = {file, stat,
                start}, ...}: start is the sample of the cue's _ADPCMOUT in effects.wav
  raw.json      the SHA-1 of the raw runs' WAVs and logs (the patch plan pins them)
  <run>.log, <run>.mame.txt  the runs' event logs (rec_sound.lua) and consoles

The play call: MCDRV's trap #4 handler reads its dispatch table (handler + $10) with d0 = fn x 4;
a read tap on the table, with the exception frame's PC giving the trap site (v110.SOUND's
play_trap for fn $02). The effects: the IOCS dispatcher's store of the call number in $A0E
(_ADPCMOUT is $60; site v110.SOUND's adpcmout; d1 the STAT) and se_play's store of the cue's
priority (v110.SOUND_SITES' se_prio_store, the cue in d3 >> 4). Taps go in from the first frame on
(MAME 0.289 drops those installed before the boot), and every tap must have fired (check_taps: a
callback that errors fails silently).

Loop points: MCDRV's music tick is OPM Timer A (registers $10/$11, set at the play; none written
while the tune's key-ons run). Every key-on (OPM register $08 with a slot bit set) is logged; the
loop length is the period at which the key-ons repeat, searched around the tune's loop in ticks
(the MDX's loop body) and refined to the median spacing of the repeated key-ons (find_loop). The
intro is the longest track's (mdx.read's ticks - loop_ticks: echo tracks start 12-24 ticks late),
placed on MCDRV's tick grid: the Timer A interrupts after the play, each acknowledged in OPM
register $14 (tick_grid; MCDRV plays tick 0 at the play itself, off the grid). Every key-on from
the intro on must recur one loop later (within REPEAT_TOL_S, 1.5 ms: MCDRV's serial key-ons). An
ending tune ends 50 ms after its last sound above 100 that follows its last key-on (find_end).
Times are emulated seconds from the play call; the WAV's sample n is emulated time n / 48000.

Checks: MAME must be 0.289 (mame -version). The recordings repeat run to run only with the
X68000's clock fixed (RTC) and an SRAM file present at the boot: each run gets a fresh MAME state
folder (cfg/nvram/snap: <out>/mame-state/<run>) holding the SRAM a first short run leaves
(REC_MODE=boot). --expect compares raw.json's and the written files' SHA-1s with a file of them
(the patch plan's; make sound-rec gives none).

DC: MAME's MSM6258 output holds its 10-bit floor after its first sample, and nothing writes the
MSM6258 during the tunes, so the level is constant there: each tune has its own mean taken out
(the OPM's music sits about 390 above that hold level; an ending tune's end is found against the
hold, measured in the quiet at its slot's end). In effects.wav the hold level, measured in
the quiet before the first cue, is taken out (each effect keeps its own drift: it starts from that
floor).
"""
import argparse
import bisect
import collections
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdx  # noqa: E402
import v110  # noqa: E402
from x68k_roms import IPLROM_SHA1  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RUN = os.path.join(ROOT, "tests", "x68k", "run.py")
LUA = os.path.join(ROOT, "tests", "x68k", "rec_sound.lua")
BGM = os.path.join(ROOT, "build", "orig", "disk", "CRS68K", "BGM_DAT", "original")
RATE = 48000
REQUIRED_MAME = "0.289"
# the MAME builds the recordings were checked on: MAME 0.289 built for another system may record
# the music slightly differently (its sound path is floating point)
TESTED_MAME = "MAME 0.289 from Homebrew on macOS on Apple silicon"
# The X68000's clock at the runs' start (MAME -rtc, local time): MAME otherwise sets it from the
# host's clock, and the boot's timing, so the recordings' samples, follow it (v0.10's value; the
# lock-step's records use it too: tools/x68k_state.py).
RTC = "20261023073437"
OPM_HZ = 4_000_000
STAT_HZ = {0x403: 15625.0, 0x303: 8e6 / 768}    # the MSM6258's rate by _ADPCMOUT's d1 (8 MHz / 512, / 768)

FX_GAP_S = 6                            # one effect at a time: the longest ($EF bom6.pcm) is 4.2 s
LOOP_MARGIN_S, END_MARGIN_S = 10, 5     # a looped tune's slot: intro + 2 loops + 10 s; an ending one's: + 5 s
RUN_MAX_S, RUNS_MAX = 600, 4            # a tunes run's plan (emulated s), runs side by side
FIRST_ACTION_S = 2                      # after t0: the navigation's menu sound (cur_move, 0.5 s) is over
T0_S = 120                              # boot + title + CONFIGURE: the title came at 94 s in the probe
FRAME_BUDGET_HZ = 75                    # the original's frame is 13.52 ms (73.94 Hz)
# a key-on recurs one loop later within this: MCDRV keys a tick's channels on one after the other
# (1.5-2.5 ms each), and the work before a late channel varies a little from pass to pass (B3's
# channel H at its loop's first tick: 1.41 ms later in pass 2, where pass 1 entered the loop without
# the jump; every other key-on of the 11 looped tunes within 0.95 ms)
REPEAT_TOL_S = 0.0015
END_GUARD_S = 2.5                       # an ending tune's last key-on comes this long before its slot's end
TIMEOUT_S = 3600                        # a run's wall-clock limit


class RecordError(Exception):
    pass


def tick_estimate(r):
    """The tick (s) of the tempo an MDX (mdx.read) sets at tick 0, on its lowest track: Timer B's
    period 1024 x (256 - value) / 4 MHz. MCDRV turns it into a Timer A value at the play: its tick
    is within 1% of this (docs/notes/v110-sound.md "The tempo commands")."""
    at0 = [v for t, _, v in r["tempo_events"] if t == 0]
    if not at0:
        raise RecordError("%s: no tempo at tick 0" % r["title"])
    return 1024 * (256 - at0[0]) / OPM_HZ


def read_mdx(stem, bgm=BGM):
    return mdx.read(os.path.join(bgm, stem + ".MDX"))


def build_tunes(bgm=BGM):
    """{BGM number: (stem, loop_ticks or None, slot_s)} for v110.TUNES."""
    tunes = {}
    for num, stem in v110.TUNES:
        r = read_mdx(stem, bgm)
        tick, loop = tick_estimate(r), r["loop_ticks"]
        if loop is None:
            slot = r["ticks"] * tick + END_MARGIN_S
        else:
            slot = (r["ticks"] - loop + 2 * loop) * tick + LOOP_MARGIN_S
        tunes[num] = (stem, loop, round(slot, 3))
    return tunes


try:
    TUNES = build_tunes()
except OSError:                         # no disk image unpacked: plan_tunes says so
    TUNES = {}


def plan_tunes():
    """The tunes runs: [{"name", "mode", "actions": [(t, "tNN")], "end_s"}], each slot whole, a
    run's end (from t0) at most RUN_MAX_S, at most RUNS_MAX runs (first fit, longest first)."""
    if not TUNES:
        raise RecordError("no tunes: the MDX files are not in %s (make unpack)" % BGM)
    runs = []
    for num in sorted(TUNES, key=lambda n: (-TUNES[n][2], n)):
        slot = TUNES[num][2]
        for r in runs:
            if r["end_s"] + slot <= RUN_MAX_S:
                break
        else:
            r = {"mode": "tunes", "actions": [], "end_s": FIRST_ACTION_S}
            runs.append(r)
        r["actions"].append((round(r["end_s"], 3), "t%02X" % num))
        r["end_s"] = round(r["end_s"] + slot, 3)
    if len(runs) > RUNS_MAX or any(r["end_s"] > RUN_MAX_S for r in runs):
        raise RecordError("the tunes do not fit %d runs of %d s" % (RUNS_MAX, RUN_MAX_S))
    for i, r in enumerate(runs):
        r["name"] = "tunes_%d" % (i + 1)
    return runs


def plan_effects():
    """The effects run: one cue per effect (v110.EFFECTS' order), FX_GAP_S apart."""
    actions = [(FIRST_ACTION_S + FX_GAP_S * i, "p%02X" % c) for i, (c, _, _) in enumerate(v110.EFFECTS)]
    return {"name": "effects", "mode": "effects", "actions": actions,
            "end_s": FIRST_ACTION_S + FX_GAP_S * len(actions)}


def spec(plan):
    """A plan as rec_sound.lua's REC_PLAN: "t:action,...,end:Q" (seconds after t0)."""
    return ",".join(["%g:%s" % (t, a) for t, a in plan["actions"]] + ["%g:Q" % plan["end_s"]])


def sites_env():
    """rec_sound.lua's game addresses (REC_SITES), from tools/v110.py."""
    sites = {"play_trap": v110.SOUND["play_trap"], "adpcmout": v110.SOUND["adpcmout"],
             "se_priority": v110.SOUND["se_priority"],
             "se_prio_store": v110.SOUND_SITES["se_prio_store"],
             "se_test": v110.CONFIG_ITEMS["se_test"], "music_test": v110.CONFIG_ITEMS["music_test"]}
    return ",".join("%s=%X" % kv for kv in sites.items())


def mame_version(mame):
    """The first token of `mame -version` (0.289 (mame0289), 0.289 (unknown) from Homebrew)."""
    try:
        r = subprocess.run([mame, "-version"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        raise RecordError("cannot run MAME %s: %s" % (mame, e))
    words = r.stdout.split()
    if r.returncode != 0 or not words:
        raise RecordError("cannot run MAME %s: -version gave %r (exit %d)" % (mame, r.stdout[:80], r.returncode))
    return words[0]


def mame_path(mame):
    """MAME as run.py can run it from ROOT: a path (./mame) made absolute; a bare name stays, for PATH."""
    if os.sep in mame or (os.altsep and os.altsep in mame):
        return os.path.abspath(mame)
    return mame


def sha1_file(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def pinned_sha1(path):
    """A file's SHA1; for meta.json, the SHA1 of the bytes record() writes with wall_s (the MAME runs'
    wall-clock time, different on every run) set to None."""
    if os.path.basename(path) != "meta.json":
        return sha1_file(path)
    with open(path) as f:
        meta = json.load(f)
    meta["wall_s"] = None
    return hashlib.sha1(json.dumps(meta, indent=1).encode()).hexdigest()


def pins(out):
    """What data/recordings.json holds: MAME's version, raw.json, and the written files' pinned SHA1s."""
    with open(os.path.join(out, "raw.json")) as f:
        raw = json.load(f)
    names = ["tune_%02X.wav" % n for n, _ in v110.TUNES] + ["effects.wav", "meta.json"]
    return {"mame": REQUIRED_MAME, "raw": raw,
            "files": {n: pinned_sha1(os.path.join(out, n)) for n in names}}


def check(out, expect, group):
    """The names in expect[group] whose file in out is missing or has another (pinned) SHA1."""
    return [n for n, sha in expect[group].items()
            if not os.path.isfile(os.path.join(out, n)) or pinned_sha1(os.path.join(out, n)) != sha]


def state_dir(out, mode, nvram=None):
    """<out>/mame-state/<mode>, emptied; with nvram, the boot run's SRAM file copied in."""
    state = os.path.join(out, "mame-state", mode)
    shutil.rmtree(state, ignore_errors=True)
    os.makedirs(state)
    if nvram:
        shutil.copytree(nvram, os.path.join(state, "nv"))
    return state


def run_files(out, name):
    """(log, raw wav, console) of the run name."""
    return tuple(os.path.join(out, name + ext) for ext in (".log", ".raw.wav", ".mame.txt"))


def start_run(mode, plan, plan_s, out, mame, nvram=None, name=None):
    """Start one MAME run (tests/x68k/run.py) with a fresh state folder; returns (process, log, wav,
    console). name (default: mode) names its files and state folder."""
    name = name or mode
    log, wav, console = run_files(out, name)
    env = dict(os.environ, MAME=mame, X68K_STATE=state_dir(out, name, nvram), X68K_RTC=RTC)
    frames = int((T0_S + plan_s + 10) * FRAME_BUDGET_HZ)
    cmd = [sys.executable, "-I", "-B", RUN, LUA, "--frames", str(frames), "--timeout", str(TIMEOUT_S),
           "--env", "REC_MODE=" + mode, "--env", "REC_LOG=" + log, "--env", "REC_PLAN=" + plan,
           "--env", "REC_SITES=" + sites_env()]
    if mode != "boot":
        cmd += ["--wav", wav]
    with open(console, "w") as f:
        return subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=ROOT, env=env), log, wav, console


def boot_sram(out, mame):
    """The X68000's SRAM as its IPL leaves it (REC_MODE=boot: a run to the game's start). Without an
    SRAM file the IPL initialises it during the boot, which shifts the recordings' timing: the
    runs start from this file."""
    p, _, _, console = start_run("boot", "", 0, out, mame)
    nvram = os.path.join(out, "mame-state", "boot", "nv")
    if p.wait() != 0:
        with open(console) as f:
            sys.stderr.write("".join(f.readlines()[-5:]))
        raise RecordError("MAME's boot run failed (see %s)" % console)
    if not any(files for _, _, files in os.walk(nvram)):
        raise RecordError("MAME's boot run left no SRAM file in %s (see %s): the recordings need one"
                          % (nvram, console))
    return nvram


def run_all(plans, out, mame, nvram):
    """Every plan's run, at most RUNS_MAX side by side; raises RecordError naming the failed ones."""
    waiting, live, failed = list(plans), {}, []
    while waiting or live:
        while waiting and len(live) < RUNS_MAX:
            p = waiting.pop(0)
            live[p["name"]] = start_run(p["mode"], spec(p), p["end_s"], out, mame, nvram, p["name"])[0]
        for name, proc in list(live.items()):
            if proc.poll() is not None:
                del live[name]
                if proc.returncode != 0:
                    failed.append(name)
                    with open(run_files(out, name)[2]) as f:
                        sys.stderr.write("".join(f.readlines()[-5:]))
        time.sleep(1)
    if failed:
        raise RecordError("MAME run(s) failed: %s (see %s/*.mame.txt)" % (failed, out))


def parse_log(path):
    """rec_sound.lua's log -> {"mcdrv": [(t, fn, site, a0, d1)], "iocs": [(t, fn, site, a1, d1, d2)],
    "se": [(t, cue)], "opm": [(t, reg, val)], "msm": [t], "action": [(t, a)], "t0": [t],
    "tap": {name: count}}."""
    ev = collections.defaultdict(list)
    ev["tap"] = {}
    with open(path) as f:
        for line in f:
            p = line.split()
            t, kind = float(p[0]), p[1]
            if kind == "mcdrv":
                ev["mcdrv"].append((t, int(p[2], 16), p[3], int(p[4], 16), int(p[5], 16)))
            elif kind == "iocs":
                ev["iocs"].append((t, int(p[2], 16), p[3], int(p[4], 16), int(p[5], 16), int(p[6], 16)))
            elif kind == "se":
                ev["se"].append((t, int(p[2], 16)))
            elif kind == "opm":
                ev["opm"].append((t, int(p[2], 16), int(p[3], 16)))
            elif kind == "msm":
                ev["msm"].append(t)
            elif kind == "action":
                ev["action"].append((t, p[2]))
            elif kind == "t0":
                ev["t0"].append(t)
            elif kind == "tap":
                ev["tap"][p[2]] = int(p[3])
    return ev


def check_taps(ev, kinds, name):
    """Every tap of kinds fired in the run (MAME 0.289: a tap callback that errors fails silently)."""
    dead = [k for k in kinds if ev["tap"].get(k, 0) == 0]
    if dead:
        raise RecordError("%s: tap(s) %s never fired (%s)" % (name, ", ".join(dead), ev["tap"]))


def read_wav(path):
    """A 16-bit PCM WAV -> (rate, int16 array of shape (samples, channels))."""
    with wave.open(path) as w:
        assert w.getsampwidth() == 2, path
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
        return w.getframerate(), x.reshape(-1, w.getnchannels())


def write_wav(path, x):
    with wave.open(path, "wb") as w:
        w.setnchannels(x.shape[1])
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.ascontiguousarray(x, dtype="<i2").tobytes())


def timer_a_tick(ev, play, keyons):
    """The OPM Timer A period (s) the tune runs at: NA = reg $10 << 2 | reg $11 & 3, as last written
    before its first key-on (MCDRV sets it at play); no timer ($10-$12) may be written while its
    key-ons run."""
    first, last = keyons[0][0], keyons[-1][0]
    writes = [(t, r, v) for t, r, v in ev["opm"] if 0x10 <= r <= 0x12 and play <= t <= last]
    hi = [v for t, r, v in writes if r == 0x10 and t < first]
    lo = [v & 3 for t, r, v in writes if r == 0x11 and t < first]
    if not hi or not lo or any(t > first for t, _, _ in writes):
        raise ValueError("Timer A not set once at play (%.3f s): %s" % (play, writes))
    na = hi[-1] << 2 | lo[-1]
    return na, 64 * (1024 - na) / OPM_HZ


def find_loop(keyons, end_s, loop_ticks, tick_s, window=0.05, tol=0.004, tight=0.001):
    """Key-ons [(t, value)] (s from the play call, up to end_s) -> (intro_s, loop_s, run_s).

    The period is searched in loop_ticks x tick_s +- window (0.5 ms steps) for the most key-ons
    that recur one period later (within tol), then refined to the median spacing of those pairs.
    The intro ends at the first key-on of the run that recurs (within tight) up to the last
    key-on that can; run_s is that run's length. Raises ValueError when the run is shorter than
    the period less a second (the key-ons do not repeat at it).
    """
    by = collections.defaultdict(list)
    for t, v in keyons:
        by[v].append(t)
    for times in by.values():
        times.sort()

    def partner(t, v, period, within):
        times = by[v]
        i = bisect.bisect_left(times, t + period - within)
        return times[i] if i < len(times) and abs(times[i] - (t + period)) <= within else None

    def testable(period):
        return [(t, v) for t, v in keyons if t + period < end_s - window]

    def score(period):
        return sum(partner(t, v, period, tol) is not None for t, v in testable(period))

    guess = loop_ticks * tick_s
    cands = [guess + d * 5e-4 for d in range(-round(window / 5e-4), round(window / 5e-4) + 1)]
    scores = [score(p) for p in cands]
    best = max(scores)
    coarse = float(np.mean([p for p, s in zip(cands, scores) if s == best]))
    spacing = [partner(t, v, coarse, tol) - t for t, v in testable(coarse) if partner(t, v, coarse, tol)]
    loop_s = float(np.median(spacing))
    ok = [(t, partner(t, v, loop_s, tight) is not None) for t, v in sorted(testable(loop_s))]
    k = len(ok)
    while k > 0 and ok[k - 1][1]:
        k -= 1
    if k == len(ok):
        raise ValueError("no key-on recurs %.4f s later" % loop_s)
    intro_s, run_s = ok[k][0], ok[-1][0] - ok[k][0]
    if run_s < loop_s - 1:
        raise ValueError("key-ons repeat at %.4f s only from %.3f to %.3f s" % (loop_s, intro_s, ok[-1][0]))
    return intro_s, loop_s, run_s


def find_end(x, keyons, rate=RATE):
    """An ending tune's end: seconds from the play call (x's first sample) to 50 ms after the last
    sample above 100 (either channel; x without its DC) that follows the last key-on. Key-ons that
    run on to within END_GUARD_S of x's end (the slot's) are a tune that repeats, not one that
    ends: RecordError."""
    x = np.asarray(x)
    level = np.abs(x).max(axis=1) if x.ndim == 2 else np.abs(x)
    slot_s, last = len(level) / rate, keyons[-1][0]
    if last > slot_s - END_GUARD_S:
        raise RecordError("key-ons run to %.3f s of a %.3f s slot: the tune does not end" % (last, slot_s))
    a = round(last * rate)
    loud = np.flatnonzero(level[a:] > 100)
    if not len(loud):
        raise RecordError("no sound after the last key-on at %.3f s" % last)
    return (a + loud[-1] + 1) / rate + 0.05


def tick_grid(acks, tick_s):
    """Tick 0's time on MCDRV's tick grid (s from the play call), from its Timer A interrupts: acks,
    the OPM register $14 writes after the play's tempo, each at an interrupt's start (tick 1, 2,
    ...). The first can come late (the CPU still busy with tick 0, which MCDRV plays at the play
    itself, off the grid: about 2-5 ms early); from the second on they come every tick_s, within
    the interrupt's latency. Tick 0 = the median of ack_k - k x tick_s over k >= 2; those must agree
    within 1 ms (ValueError)."""
    est = [t - k * tick_s for k, t in enumerate(acks, 1) if k >= 2]
    if len(est) < 3:
        raise ValueError("%d Timer A acknowledges after the tempo" % len(acks))
    if max(est) - min(est) > 0.001:
        raise ValueError("Timer A's acknowledges are not tick_s apart: %s"
                         % [round(t * 1e3, 3) for t in acks])
    return float(np.median(est))


def measure_tune(x, keyons, loop_ticks, tick_s, intro_ticks=None, origin=None, rate=RATE):
    """A tune's points, in seconds from the play call (x's first sample, its slot's whole audio;
    key-ons [(t, value)] up to the slot's end): {"intro_s", "loop_s", "end_s", ...}.

    An ending tune (loop_ticks None): end_s by find_end, loop_s None, intro_s = end_s (the whole
    tune, no loop body). A looped one: loop_s by find_loop; intro_s the longest track's loop start
    (intro_ticks) on the tick grid whose tick 0 is origin (tick_grid; without origin, where the
    key-ons start repeating). A tune whose loop starts at tick 0 starts its first pass at the play,
    off the grid: its intro is the first tick from which the key-ons repeat ("intro_tick"). Every
    key-on from the intro on recurs one loop later (within REPEAT_TOL_S), else ValueError."""
    if loop_ticks is None:
        end = find_end(x, keyons, rate)
        return {"intro_s": end, "loop_s": None, "end_s": end}
    end_s = len(x) / rate
    intro_k, loop_s, run = find_loop(keyons, end_s, loop_ticks, tick_s)
    m = {"loop_s": loop_s, "end_s": None, "keyon_intro_s": intro_k, "repeat_run_s": run}
    if origin is None:
        m["intro_s"] = intro_k
        return m
    by = collections.defaultdict(list)
    for t, v in keyons:
        by[v].append(t)

    def lost(intro):
        return [(round(t, 4), v) for t, v in keyons if intro - 0.0005 <= t < end_s - loop_s - 0.05
                and not any(abs(u - t - loop_s) <= REPEAT_TOL_S for u in by[v])]
    k = intro_ticks
    if intro_ticks == 0:                   # pass 1's tick 0 is the play's, off the grid
        k = max(1, int(np.floor((intro_k - origin) / tick_s + 1e-6)))
    intro = origin + k * tick_s
    bad = lost(intro)
    if bad:
        raise ValueError("%d key-on(s) after the intro (tick %d, %.4f s) do not recur %.4f s later: %s"
                         % (len(bad), k, intro, loop_s, bad[:5]))
    m.update(intro_s=intro, origin_s=origin, intro_tick=k)
    return m


def quiet_level(x, a, b, what):
    """Per-channel median of x[a:b], which must be quiet (the hold level)."""
    seg = x[a:b].astype(np.float64)
    if np.ptp(seg, axis=0).max() > 64:
        raise ValueError("%s: not quiet (peak-to-peak %s)" % (what, np.ptp(seg, axis=0)))
    return np.median(seg, axis=0)


def to_int16(x):
    return np.clip(np.round(x), -32768, 32767).astype(np.int16)


def stereo(wav):
    rate, raw = read_wav(wav)
    if rate != RATE or raw.shape[1] < 2:
        raise ValueError("%s: %d Hz, %d channels" % (wav, rate, raw.shape[1]))
    return raw[:, :2]


def record_tunes(ev, wav, out, plan):
    """One tunes run's tunes -> {NN: meta}, their WAVs written."""
    raw = stereo(wav)
    name = plan["name"]
    check_taps(ev, ("opm", "mcdrv", "msm"), name)
    actions = [(t, a) for t, a in ev["action"] if a[0] == "t"]
    if [a for _, a in actions] != [a for _, a in plan["actions"]]:
        raise ValueError("%s played %s" % (name, [a for _, a in actions]))
    quit_s = [t for t, a in ev["action"] if a == "Q"][0]
    play_site = "%X" % v110.SOUND["play_trap"]
    plays = []
    for i, (t, act) in enumerate(actions):
        nxt = actions[i + 1][0] if i + 1 < len(actions) else quit_s
        calls = [c for c in ev["mcdrv"] if t <= c[0] < nxt]
        p = [c[0] for c in calls if c[1] == 2 and c[2] == play_site]
        if len(p) != 1:
            raise ValueError("%s %s: %d MCDRV fn $02 from $%s (calls %s)" % (name, act, len(p), play_site,
                             [("%02X" % c[1], c[2]) for c in calls]))
        plays.append((p[0], ["%02X" % c[1] for c in calls if c[0] <= p[0]]))
    msm = [t for t in ev["msm"] if t >= actions[0][0]]
    if msm:
        raise ValueError("%s: the MSM6258 was written at %.3f s, after the first action" % (name, msm[0]))
    tunes = {}
    for i, (t, act) in enumerate(actions):
        num = int(act[1:], 16)
        stem, loop_ticks, _ = TUNES[num]
        r = read_mdx(stem)
        play, fns = plays[i]
        end = plays[i + 1][0] if i + 1 < len(plays) else quit_s
        keyons = [(u - play, v) for u, rg, v in ev["opm"] if rg == 0x08 and v & 0x78 and play <= u < end]
        na, tick = timer_a_tick(ev, play, [(u + play, v) for u, v in keyons])
        tempo = max(u for u, rg, _ in ev["opm"] if rg == 0x10 and play <= u < play + keyons[0][0])
        nxt = min([u for u, rg, _ in ev["opm"] if 0x10 <= rg <= 0x12 and u > tempo] + [end])
        acks = [u - play for u, rg, _ in ev["opm"] if rg == 0x14 and tempo < u < nxt]
        a, b = round(play * RATE), round(end * RATE)
        seg = raw[a:b].astype(np.float64)
        if loop_ticks is None:
            hold = quiet_level(raw, b - 2 * RATE, b, "tune $%02X's slot end" % num)
            m = measure_tune(seg - hold, keyons, None, tick)       # the end against the silence
            n = round(m["end_s"] * RATE)
            dc = seg[:n].mean(axis=0)              # the OPM's music sits about 390 above the hold
            out_x = seg[:n] - dc
        else:
            m = measure_tune(seg, keyons, loop_ticks, tick, r["ticks"] - loop_ticks, tick_grid(acks, tick))
            n = round(m["intro_s"] * RATE) + 2 * round(m["loop_s"] * RATE)   # the intro, two passes
            if n > len(seg):
                raise ValueError("tune $%02X: intro + 2 loops do not fit its %.1f s slot" % (num, end - play))
            dc = seg[:n].mean(axis=0)
            out_x = seg[:n] - dc
        write_wav(os.path.join(out, "tune_%02X.wav" % num), to_int16(out_x))
        rnd = {k: (None if v is None else round(v, 6)) for k, v in m.items()}
        tunes["%02X" % num] = {
            "file": "tune_%02X.wav" % num, "stem": stem, "title": r["title"],
            "play_s": round(play, 6),
            "play_how": "emulated time of MCDRV's dispatch of fn $02 (play) from the trap at game "
                        "offset $%s (a read tap on its dispatch table, rec_sound.lua); the WAV starts "
                        "at sample round(play_s x %d)" % (play_site, RATE),
            "first_keyon_s": round(keyons[0][0], 6), "tick_s": round(tick, 9), "timer_a": na,
            "intro_s": rnd["intro_s"], "loop_s": rnd["loop_s"], "end_s": rnd["end_s"],
            "loop_ticks": loop_ticks, "intro_ticks": None if loop_ticks is None else r["ticks"] - loop_ticks,
            "intro_tick": m.get("intro_tick"),
            "keyon_intro_s": rnd.get("keyon_intro_s"), "origin_s": rnd.get("origin_s"),
            "repeat_run_s": rnd.get("repeat_run_s"), "samples": n, "slot_end_s": round(end - play, 6),
            "log": os.path.basename(run_files(out, name)[0]), "mcdrv": " ".join(fns),
            "dc": [round(float(v), 1) for v in dc],
        }
    return tunes


def record_effects(ev, wav, out, plan):
    raw = stereo(wav)
    check_taps(ev, ("iocs", "se"), plan["name"])
    actions = [(t, a) for t, a in ev["action"] if a[0] == "p"]
    end = [t for t, a in ev["action"] if a == "Q"][0]
    if [a for _, a in actions] != [a for _, a in plan["actions"]]:
        raise ValueError("effects run played %s" % [a for _, a in actions])
    first = actions[0][0]
    hold = quiet_level(raw, round((first - 0.5) * RATE), round(first * RATE), "before the first cue")
    a = round((first - 0.5) * RATE)
    seg = raw[a:round(end * RATE)].astype(np.float64) - hold
    write_wav(os.path.join(out, "effects.wav"), to_int16(seg))
    site = "%X" % v110.SOUND["adpcmout"]
    fx = {c: (f, stat) for c, f, stat in v110.EFFECTS}
    meta = {}
    for i, (t, act) in enumerate(actions):
        nxt = actions[i + 1][0] if i + 1 < len(actions) else end
        cue = int(act[1:], 16)
        f, stat = fx[cue]
        calls = [c for c in ev["iocs"] if t <= c[0] < nxt]
        outs = [c for c in calls if c[1] == 0x60 and c[2] == site]
        ses = [c for t2, c in ev["se"] if t <= t2 < nxt]
        if len(outs) != 1 or len(calls) != 1 or ses != [cue]:
            raise ValueError("cue %s: _ADPCMOUT %d, IOCS ADPCM calls %s, se_play %s"
                             % (act, len(outs), [("%02X" % c[1], c[2]) for c in calls], ses))
        if outs[0][4] & 0xFFFF != stat:
            raise ValueError("cue %s: _ADPCMOUT's d1 $%X, not the effect's STAT $%X"
                             % (act, outs[0][4], stat))
        meta["%02X" % cue] = {"file": f, "stat": stat, "start": round(outs[0][0] * RATE) - a,
                              "length": outs[0][5]}
    return {"file": "effects.wav", "gap_s": FX_GAP_S, "start_s": round(first - 0.5, 6),
            "start_how": "the sample of the cue's IOCS _ADPCMOUT (the dispatcher's store of $60 in $A0E, "
                         "called from game offset $%s); its sound follows about 0.4 ms later" % site,
            "hold": [round(float(v), 1) for v in hold], "cues": meta}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--orig", default=os.path.join(ROOT, "build", "orig"))
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "snd", "rec"))
    ap.add_argument("--mame", default=os.environ.get("MAME") or shutil.which("mame"))
    ap.add_argument("--expect", help="SHA1s to check raw.json and the files against (the patch plan's)")
    ap.add_argument("--pins", help="no MAME run: write the pins of the recordings in --out to this file")
    ap.add_argument("--reprocess", action="store_true",
                    help="no MAME run: process the raw runs already in --out")
    a = ap.parse_args(argv)
    if a.pins:
        with open(a.pins, "w") as f:
            json.dump(pins(a.out), f, indent=1, sort_keys=True)
            f.write("\n")
        return
    try:
        record(a)
    except RecordError as e:
        raise SystemExit("record_sound: %s" % e)


def record(a):
    if not a.mame:
        raise RecordError("MAME not found (--mame, $MAME or mame on PATH)")
    a.mame = mame_path(a.mame)
    found = mame_version(a.mame)
    if found != REQUIRED_MAME:
        raise RecordError("MAME %s is required (found %s, %s): the music is recorded against its X68000"
                          % (REQUIRED_MAME, found, a.mame))
    expect = None
    if a.expect:
        with open(a.expect) as f:
            expect = json.load(f)
    plans = plan_tunes() + [plan_effects()]
    os.makedirs(a.out, exist_ok=True)
    t_start = time.time()
    if not a.reprocess:
        nvram = boot_sram(a.out, a.mame)
        run_all(plans, a.out, a.mame, nvram)
    wall_s = None if a.reprocess else round(time.time() - t_start, 1)   # the MAME runs' wall time
    raw = {}
    for p in plans:
        log, wav, _ = run_files(a.out, p["name"])
        raw[os.path.basename(wav)] = sha1_file(wav)
        raw[os.path.basename(log)] = sha1_file(log)
    with open(os.path.join(a.out, "raw.json"), "w") as f:
        json.dump(raw, f, indent=1, sort_keys=True)
    bad = check(a.out, expect, "raw") if expect else []
    if bad:
        raise RecordError(
            "MAME's x68000 recorded the original's music differently from the tested build (%s). The "
            "build was tested with %s and iplrom.dat SHA1 %s. MAME builds for other systems may record "
            "the music slightly differently; the build then cannot guarantee the tested game, so it "
            "stops here. Please open an issue on the repository with this message."
            % (", ".join("%s SHA1 %s" % (n, raw.get(n, "(none)")) for n in bad), TESTED_MAME, IPLROM_SHA1))
    tunes, effects, runs = {}, None, {}
    for p in plans:
        log, wav, _ = run_files(a.out, p["name"])
        ev = parse_log(log)
        runs[p["name"]] = {"plan": spec(p), "t0_s": ev["t0"][0] if ev["t0"] else None, "taps": ev["tap"]}
        try:
            if p["mode"] == "tunes":
                tunes.update(record_tunes(ev, wav, a.out, p))
            else:
                effects = record_effects(ev, wav, a.out, p)
        except ValueError as e:
            raise RecordError("%s: %s" % (p["name"], e))
    meta = {"rate": RATE, "source": "MAME x68000 -wavwrite, channels 0-1 (tools/record_sound.py)",
            "runs": runs, "wall_s": wall_s, "tunes": dict(sorted(tunes.items())), "effects": effects}
    with open(os.path.join(a.out, "meta.json"), "w") as f:
        json.dump(meta, f, indent=1)
    for p in plans:
        os.remove(run_files(a.out, p["name"])[1])     # the 6-channel WAVs: hundreds of MB, all kept above
    if expect:
        bad = check(a.out, expect, "files")
        if bad:
            raise RecordError("the music recorded matches but its processing differs (%s): use the "
                              "Python packages of requirements.txt" % ", ".join(bad))
    for num, t in meta["tunes"].items():
        if t["loop_s"] is None:
            print("tune $%s %-8s play %.3f s  ends %.3f s  tick %.4f ms" % (
                num, t["stem"], t["play_s"], t["end_s"], t["tick_s"] * 1e3))
        else:
            print("tune $%s %-8s play %.3f s  intro %.3f s  loop %.3f s  tick %.4f ms" % (
                num, t["stem"], t["play_s"], t["intro_s"], t["loop_s"], t["tick_s"] * 1e3))
    print("effects: %d cues in effects.wav; MAME runs %s s wall" % (len(effects["cues"]), wall_s))


if __name__ == "__main__":
    main()
