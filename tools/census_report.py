"""Merge v1.10's per-byte RAM census scenarios (tests/x68k/ramcensus.lua output) into
data/census.json and docs/notes/ram-census.md (Plan 1 Task 7).

  .venv/bin/python -I tools/census_report.py --game-dir build/orig/disk/CRS68K --orig-dir build/orig \\
      --preinit build/preinit --out data/census.json --md docs/notes/ram-census.md \\
      build/census/scen_*.json

Each scenario JSON has regions (base-0 start, size, kind) with four bitmaps, base64, bit j of byte k
= byte start+8k+j: written / read before and after the resume (main's first call of the title menu,
tools/v110.py RESUME, where build/preinit/'s snapshot stops; the census switches at that menu's first
read), plus per-writer-class bitmaps of the live bytes. The merge ORs them. Per region: live = written
after the resume; ROM candidate = read after it and never written after it; init only = touched only
before it; untouched = the rest.

PASS needs every one of REQUIRED_EVENTS seen in some scenario (the code paths a port would otherwise
place in ROM untested: both loops, the ending, deaths, CONTINUE, the name entry, CONFIGURE, GAME LEVEL
impossible); else INCOMPLETE and the command exits 1. The 64 KB budget is Task 9's (tools/gate_v110.py).

Heap blocks (the XC malloc arena: every file the start-up loads and the unpacked assets.tgz) are named
from the snapshot (--preinit: build/preinit/snapshot.json's heap list and XSP calls) and classed by
the census: "rom" (read after the resume, never written: ROM on the Neo Geo), "ram" (written after the
resume), "stdio" (free at the resume, then malloc'd by stdio for the floppy writes: the score table's
and DEMO.REP's saves), "free" (free at the resume, never used after), "untouched" (neither read nor
written), "later" (made after the resume inside a block that was free then: listed, not a region).
The regions are the chain as it was at the resume, with any gap between its blocks.

Footprint: memory split into objects at every relocation target (sz2.bin + sz2.json from --orig-dir),
heap blocks into their 12-byte header and their data; an object counts whole when any byte of it is
live. Owners: "xsp" (XSP's text variables and bss, the PCG_ALT work table, the PCG_DAT patterns that
CONFIGURE's XSP rotation option turns in place: the shim's and the C-ROM's), "drop" (the recorder's buffer,
malloc headers, stdio buffers) or "counted" (the game's state). v1.10 reads no file after the
resume, so live bytes equal to a file's are listed (file_data) but stay counted. Task 8 decides the layout; these are the census's first reading.

The census is written frozen (freeze: every bitmap as runs of set bits, no original bytes; read back
by load). With the end-of-run memory dumps, text and data objects that the program wrote are listed.
"""
import argparse
import base64
import bisect
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v110  # noqa: E402

REQUIRED_EVENTS = (["stage_cleared_%d" % n for n in range(1, 8)]
                   + ["loop2_stage_cleared_%d" % n for n in range(1, 8)]
                   + ["ending", "player_died", "bomb_used", "game_over", "continue_taken",
                      "name_entered", "config_visited", "level_impossible_played"])
STACK_RESERVE = 2048         # the port's stack (the plan's Global Constraints), for reference
STACK_PAIRS = {"min_written_after_init": "min_written_any_pc",
               "min_written_by_program": "min_written_by_program_pc"}
BITMAPS = ["written_during_init", "read_during_init", "written_after_init", "read_after_init"]
WRITER_CLASSES = ["xsp", "game", "miniz", "lib", "other"]
HEAP_HEADER = 12             # XC malloc block header: prev, end, next
XSP_RANGES = [v110.XSP_TEXT, v110.XSP_BSS]
DROP_RANGES = [v110.REPLAY]
CODE_CLASSES = [(v110.XSP_TEXT[0], v110.XSP_TEXT[1], "xsp"), (v110.MINIZ[0], v110.MINIZ[1], "miniz"),
                (v110.XC_LIB[0], v110.XC_LIB[1], "lib")]
OWNERS = ["counted", "xsp", "drop"]
HEAP_CLASSES = ["rom", "ram", "stdio", "free", "untouched", "later"]
HEAP_KINDS = ("heap", "heap_free", "heap_gap")
XSP_HEAP_LABELS = ("PCG_ALT", "PCG_DAT")   # XSP's work table and its pattern source (C-ROM on
                                          # the Neo Geo: XSP's rotation option turns the latter in place)
STDIO_HEAP_LABEL = "stdio buffer"

# Known objects (base-0), to label live runs. Sources: docs/notes/v110-recon.md, v110-inventory.md
# and the disassembly (tools/v110.py).
KNOWN = [
    (v110.POOL[0], v110.POOL[1] - v110.POOL[0], "object pool, 383 x $80 (the pool patch builds 256)"),
    (v110.FREE_STACK[0], v110.FREE_STACK[1] - v110.FREE_STACK[0], "free-slot pointer stack"),
    (v110.REPLAY[0], v110.REPLAY[1] - v110.REPLAY[0], "replay recorder: stick RLE up from $61FFC, "
                                                       "buttons down from $81FFB, its stick state $81FFC"),
    (v110.RECORDER_VARS[0], v110.RECORDER_VARS[1] - v110.RECORDER_VARS[0],
     "replay recorder: first-frame flag $82000, button frames $82002"),
    (v110.RECORDER_PTRS[0], v110.RECORDER_PTRS[1] - v110.RECORDER_PTRS[0], "replay recorder's pointers"),
    (v110.SCORE_TABLE[0], v110.SCORE_TABLE[1] - v110.SCORE_TABLE[0], "the ranking's table, 10 x $18"),
    (0x4A0CE, 0x2A, "game blocks: $4A0CE, the CONTINUE block $4A0DC, the current game $4A0EA"),
    (0x4A0F8, 0x22, "CONFIGURE and kakushi settings"),
    (v110.XSP_BSS[0], v110.XSP_BSS[1] - v110.XSP_BSS[0], "XSP bss"),
    (0x2EFD6, v110.XSP_TEXT[1] - 0x2EFD6, "XSP work variables inside its text"),
    (0x345E0, 0x802, "2,050-byte text span after the random routine"),
    (v110.MISC_BSS[0], v110.MISC_BSS[1] - v110.MISC_BSS[0], "the assembly modules' and XC's variables"),
    (v110.XC_BSS[0], v110.XC_BSS[1] - v110.XC_BSS[0], "XC library bss (stdio, the startup's variables)"),
    (v110.POOL_PATCH["cap_cmp"], 2, "the pool patch's cap (the census's write, not the game's)"),
    (v110.POOL_PATCH["cap_move"], 2, "the pool patch's cap (the census's write, not the game's)"),
    (v110.POOL_PATCH["debris"], 6, "the pool patch's jmp to its stub (the census's write)"),
    (v110.POOL_PATCH["stub"], 32, "the pool patch's stub (the census's write, in a slot the cap leaves out)"),
]

# How the scenarios reach each event (tests/x68k/autoplay.lua; addresses in tools/v110.py AUTOPLAY,
# CONFIG_ITEMS, KAKUSHI_ITEMS). Rendered as is.
HOW = [
    "**By play, no pokes.** Every event comes from the game's own code driven through the pad; "
    "the harness writes nothing of the game's state (the pool patch aside).",
    "**Kakushi on a pad.** With CONFIGURE's SELECT option on (the default), SELECT is Up+Down "
    "on a pad ($461E), and the stick routine ($39E16) reads Up+Down+Right as direction 6. Holding "
    "the three on the title menu moves the cursor from CONTINUE to CONFIGURE (SELECT acts as Down) "
    "and A then opens kakushi instead of CONFIGURE ($3050). MUTEKI there is the muteki and "
    "impossible scenarios' invincibility: the game's own write ($2C10).",
    "**Menu inputs** are paced by the menus' own input polls: the title, CONFIGURE, kakushi and "
    "CREDITS read the SELECT option ($4A10E) in both input helpers ($45E8, $461E) on every pass; a press "
    "holds for 4 polls and releases for 4 (CONFIGURE reprints every line each pass, the floppy "
    "writes stop it for seconds; fixed timings lost presses).",
    "**CONFIGURE** (menus): every item changed and set back, each written by CONFIGURE's code "
    "($238C-$2949): GAME LEVEL, SCREEN (3 modes), XSP MODE (3), the XSP and the stick rotation options, the "
    "shot/bomb swap, the SELECT option, MUTE SE, MUTE BGM, SE TEST (1 played, 0 played), MUSIC TEST (tune "
    "3 played, faded with B), the score reset (resets and saves the table, clears the CONTINUE "
    "block's first long), exit; config_visited when all 12 were written. XSP's rotation option turns every "
    "pattern of the PCG_DAT heap block in place ($50D0 calls $2FD6A for each of the $84240 patterns) "
    "and back: that is why the 232 KB block is written after the resume (its writers below).",
    "**Kakushi** (menus): VWAIT, MUTEKI, STAGE, the loop, TD_SPEED, JK_SPEED, BOSS_ONLY and "
    "DEBUG_MODE changed and set back, SAVE DEMO.REP (a floppy write), exit; kakushi_visited when all "
    "7 variables were written by its code ($29B8-$2DAB).",
    "**The attract demo** (menus): the title left idle for 384 frames shows the score table, then "
    "main plays DEMO.REP back ($4028 sets the demo flag $4A0A4): the input recorder's playback path. "
    "Nothing counts during the demo but demo_played.",
    "**Stages and the ending** (muteki): the stage word $4A0EE (low nibble the stage, bit 4 the "
    "second loop, bit 5 GAME LEVEL impossible) moves on at each stage's end; stage_cleared_n when it "
    "leaves n for n+1 (7 for $11 after loop 1); loop2_stage_cleared_7 when the stage's phase $59328 "
    "is set to $300 at $DE28, the ending's start (loop 2's stage 7 only); ending at the next title, "
    "once the ending and its name entry have run.",
    "**Deaths, game overs, CONTINUE** (deaths, menus): player_died when the death timer $59398 "
    "leaves 0; game_over when $4A0C4 is set ($6152); continue_taken when main copies the level for "
    "a CONTINUE ($3FBA; START copies it at $3F60); bomb_used when a bomb starts ($6960).",
    "**Name entry**: the ranking's screen after a game over or the ending draws its letters "
    "($3C3B0, at $156C); A every 24 frames enters 12 letters (each a write to the table at $199A); "
    "name_entered at the next title when letters were stored.",
    "**GAME LEVEL impossible** (impossible): CONFIGURE's first item set, then START: main puts the "
    "level in the stage word's bit 5 ($3FEC); level_impossible_played when stage 1 is cleared with it.",
]

NOTES = [
    "Layout (tools/v110.py CENSUS_REGIONS): text $0-$3C103 (XSP $2C802-$2F05F, miniz $34E60-$38CA9, "
    "the XC library $38CAA-$3C103), data $3C104-$49FB3, bss $49FB4-$92C09. Every relocation into "
    "$5939E-$61E7F comes from XSP's text; into $921C4-$92C09 from the XC library; $61E80-$61FFB "
    "holds the assembly modules' and the XC library's variables; the recorder's buffer is $61FFC-$81FFF.",
    "The C stack is not in bss: the XC startup ($398FC) runs on sp = bss end until it moves sp to its "
    "own area above the program (bss end + $400 + 64 KB), then puts the malloc arena after it. The "
    "start-up grows its Human68k block to all of RAM and mallocs every file and the unpacked "
    "assets.tgz there (12-byte headers: prev, end with $FE in the top byte when free, next).",
    "The stack depth includes IOCS/DOS frames (the game runs in supervisor mode, so trap #15, "
    "F-line calls and interrupts push on the C stack); the program-only depth counts pushes by code "
    "in the image.",
    "The pool patch (256 slots, debris refused below 80 free) is in RAM from the first title frame, "
    "as everywhere v1.10 runs for the port; its own writes are not counted (they are the port's "
    "patch: the build loop's immediates, the debris spawner's jmp, the stub in a slot the cap "
    "leaves out).",
    "One sample per scenario: a path the scenarios did not take leaves its bytes untouched or "
    "read-only here.",
]


def decode_bitmap(b64, size):
    """Bitmap string -> int, bit i = byte offset i."""
    raw = base64.b64decode(b64) if b64 else b""
    v = int.from_bytes(raw, "little")
    return v & ((1 << size) - 1)


def encode_bitmap(bits, size):
    return base64.b64encode(bits.to_bytes((size + 7) // 8, "little")).decode()


def bit_runs(bits):
    """Set bits -> [[start, length], ...] in offset order (bit i = byte offset i)."""
    runs = []
    i = 0
    while bits >> i:
        rest = bits >> i
        i += (rest & -rest).bit_length() - 1         # the next set bit
        x = bits >> i
        n = (x ^ (x + 1)).bit_length() - 1         # the ones from there
        runs.append([i, n])
        i += n
    return runs


def _region_bitmaps(r):
    """The keys of region `r` that hold a bitmap: (dict, key) pairs."""
    keys = [(r, k) for k in BITMAPS + ["file_data"] if k in r]
    return keys + [(r["writers"], c) for c in r.get("writers", {})]


def freeze(census):
    """The census as data/census.json holds it: every region bitmap as runs [[start, length], ...]
    of set bits, offsets within the region (numbers, no bytes of the original)."""
    out = json.loads(json.dumps(census))
    for r in out.get("regions", []):
        for d, k in _region_bitmaps(r):
            if isinstance(d[k], str):
                d[k] = bit_runs(decode_bitmap(d[k], r["size"]))
    return out


def thaw(frozen):
    """freeze's inverse: runs back to base64 bitmaps (a census already in base64 passes as is)."""
    out = json.loads(json.dumps(frozen))
    for r in out.get("regions", []):
        for d, k in _region_bitmaps(r):
            if isinstance(d[k], list):
                d[k] = encode_bitmap(sum(((1 << n) - 1) << i for i, n in d[k]), r["size"])
    return out


def load(path):
    """A census file (data/census.json, frozen, or a base64 one) as the readers take it."""
    with open(path) as f:
        return thaw(json.load(f))


def write(path, census):
    with open(path, "w") as f:
        json.dump(freeze(census), f, indent=1)


def popcount(v):
    return bin(v).count("1")


def live_runs(bits, size, gap=16):
    """Runs of set bits, merging runs separated by fewer than `gap` clear bytes:
    [(offset, span, set_bytes)] in offset order."""
    runs = []
    cur = None
    for i, n in bit_runs(bits):
        if cur and i - cur[1] < gap:
            cur[1] = i + n
            cur[2] += n
        else:
            if cur:
                runs.append((cur[0], cur[1] - cur[0], cur[2]))
            cur = [i, i + n, n]
    if cur:
        runs.append((cur[0], cur[1] - cur[0], cur[2]))
    return runs


def code_class(addr):
    """The writer class of code at `addr` (base-0): xsp, miniz, lib, game; None outside the text."""
    for a, b, name in CODE_CLASSES:
        if a <= addr < b:
            return name
    return "game" if 0 <= addr < v110.TEXT_END else None


def _region_bits(r):
    size = r["size"]
    out = {k: decode_bitmap(r.get(k, ""), size) for k in BITMAPS}
    out["writers"] = {c: decode_bitmap(b, size) for c, b in r.get("writers", {}).items()}
    return out


def merge(scens):
    """OR the scenarios' bitmaps region by region; sum their event counts and writer pcs."""
    if not scens:
        raise ValueError("no scenarios")
    regions = {}
    order = []
    for s in scens:
        for r in s["regions"]:
            key = r["name"]
            if key in regions:
                m = regions[key]
                if {m["kind"], r["kind"]} == {"heap", "heap_free"}:
                    m["kind"] = "heap"        # a block used in one scenario, free in another
                if (m["start"], m["size"]) != (r["start"], r["size"]) or \
                        (m["kind"] != r["kind"] and not {m["kind"], r["kind"]} <= {"heap", "heap_free"}):
                    raise ValueError("region %s differs between scenarios: %s/%s vs %s/%s" % (
                        key, hex(m["start"]), m["size"], hex(r["start"]), r["size"]))
                b = _region_bits(r)
                for k in BITMAPS:
                    m["_bits"][k] |= b[k]
                for c, v in b["writers"].items():
                    m["_bits"]["writers"][c] = m["_bits"]["writers"].get(c, 0) | v
            else:
                m = {k: v for k, v in r.items() if k not in BITMAPS and k != "writers"}
                m["_bits"] = _region_bits(r)
                regions[key] = m
                order.append(key)
    out_regions = []
    for key in sorted(order, key=lambda k: (regions[k]["start"], k)):
        m = regions[key]
        b = m.pop("_bits")
        for k in BITMAPS:
            m[k] = encode_bitmap(b[k], m["size"])
        m["writers"] = {c: encode_bitmap(v, m["size"]) for c, v in sorted(b["writers"].items()) if v}
        out_regions.append(m)

    events = {}
    for s in scens:
        for k, v in s.get("events_seen", {}).items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                events[k] = events.get(k, 0) + v
    blocks = {}
    for s in scens:
        for hb in s.get("heap_blocks", []):
            k = (hb["start"], hb["size"])
            e = blocks.setdefault(k, dict(hb, scenarios=[]))
            e["scenarios"].append(s.get("scenario", "?"))
            e["used"] = bool(e.get("used")) or bool(hb.get("used"))
            e["at_resume"] = bool(e.get("at_resume")) or bool(hb.get("at_resume"))
            if "used_at_resume" in hb:
                e["used_at_resume"] = bool(e.get("used_at_resume")) or bool(hb["used_at_resume"])
            for f in ("first_frame",):
                if f in hb:
                    e[f] = min(e.get(f, hb[f]), hb[f])
            for f in ("last_frame",):
                if f in hb:
                    e[f] = max(e.get(f, hb[f]), hb[f])
    stack = {}
    paired = set(STACK_PAIRS.values())
    for s in scens:
        st = s.get("stack") or {}
        for k, v in st.items():
            if v is None or k in paired:
                continue
            if k.startswith("min"):
                if k not in stack or v < stack[k]:
                    stack[k] = v
                    if k in STACK_PAIRS:      # the pc that wrote this minimum comes with it
                        stack[STACK_PAIRS[k]] = st.get(STACK_PAIRS[k])
            else:
                stack.setdefault(k, v)
    watched = {}
    for s in scens:
        for name, pcs in (s.get("watched_writers") or {}).items():
            d = watched.setdefault(name, {})
            for pc, n in pcs.items():
                d[pc] = d.get(pc, 0) + n
    heap_w = {}
    for s in scens:
        for start, pcs in (s.get("heap_writers") or {}).items():
            e = heap_w.setdefault(start, {"pcs": {}, "scenarios": []})
            for pc, n in pcs.items():
                e["pcs"][pc] = e["pcs"].get(pc, 0) + n
            if pcs:
                e["scenarios"].append(s.get("scenario", "?"))
    pool = {}
    for s in scens:
        for k, v in (s.get("pool_patch") or {}).items():
            pool[k] = pool.get(k, 0) + v
    bases = sorted({s.get("program_base") for s in scens})
    out = {
        "program_base": bases[0] if len(bases) == 1 else bases,
        "scenarios": [s.get("scenario", "?") for s in scens],
        "scenario_info": [{k: s.get(k) for k in ("scenario", "status", "frames", "init_end_frame",
                                                   "options", "events_seen", "first_frames", "stack",
                                                   "stray", "config_seen", "kakushi_seen", "pool_patch",
                                                   "log")} for s in scens],
        "regions": out_regions,
        "heap_blocks": [blocks[k] for k in sorted(blocks)],
        "events_seen": events,
        "stack": stack,
        "watched_writers": watched,
        "heap_writers": heap_w,
        "pool_patch": pool,
    }
    if any("pokes" in s for s in scens):
        out["pokes"] = {s.get("scenario", "?"): s.get("pokes", []) for s in scens}
    return out


def _label(start, span):
    return "; ".join(n for a, size, n in KNOWN if a < start + span and start < a + size)


def reloc_targets(image, relocs):
    """The addresses (base-0) held by the relocated longwords: where objects start."""
    return sorted({int.from_bytes(image[o:o + 4], "big") for o in relocs})


def segment(start, size, targets):
    """Split [start, start + size) at every target strictly inside it: [(start, size)]."""
    i = bisect.bisect_right(targets, start)
    j = bisect.bisect_left(targets, start + size)
    cuts = [start] + list(targets[i:j]) + [start + size]
    return [(a, b - a) for a, b in zip(cuts, cuts[1:]) if b > a]


def region_objects(r, targets):
    """Objects of a region: heap blocks = malloc header + data; others split at the targets
    (no targets known: the whole region is one object)."""
    start, size = r["start"], r["size"]
    if r["kind"] in ("heap", "heap_free") and size > HEAP_HEADER and r["name"] != "heap_head":
        return [(start, HEAP_HEADER), (start + HEAP_HEADER, size - HEAP_HEADER)]
    if targets is None:
        return [(start, size)]
    return segment(start, size, targets)


def _owner(r, start, live, fd):
    """Who keeps a live object on the Neo Geo (see OWNERS and the module doc)."""
    content = r.get("content") or ""
    if r["kind"] in ("heap_free", "heap_gap"):
        return "drop"                          # stdio's buffers, malloc headers: file I/O goes
    if r["kind"] == "heap":
        if start == r["start"]:
            return "drop"                      # malloc header (and the arena's head)
        if any(x in content for x in XSP_HEAP_LABELS):
            return "xsp"
        if STDIO_HEAP_LABEL in content:
            return "drop"
    if any(a <= start < b for a, b in XSP_RANGES):
        return "xsp"
    if any(a <= start < b for a, b in DROP_RANGES):
        return "drop"
    return "counted"                           # (v1.10 reads no file after the resume: file data
                                               # in live bytes is a table moved, not a reload)


def footprint(census):
    """Live objects (any byte written after the resume) and the totals per owner."""
    targets = census.get("reloc_targets")
    objects = []
    by_region = []
    for r in census["regions"]:
        if r["kind"] == "stack":
            continue
        size = r["size"]
        b = _region_bits(r)
        wa = b["written_after_init"]
        fd = decode_bitmap(r["file_data"], size) if r.get("file_data") else 0
        row = {"name": r["name"], "kind": r["kind"], "start": r["start"], "live": popcount(wa),
               "objects": 0, "bytes": 0}
        row.update({o: 0 for o in OWNERS})
        if wa:
            for start, n in region_objects(r, targets):
                m = ((1 << n) - 1) << (start - r["start"])
                live = wa & m
                if not live:
                    continue
                owner = _owner(r, start, live, fd & m)
                ws = {c: popcount(v & m) for c, v in b["writers"].items()}
                header = r["kind"] in ("heap", "heap_free") and start == r["start"] and r["name"] != "heap_head"
                objects.append({"region": r["name"], "start": start, "size": n, "live": popcount(live),
                                "owner": owner, "writers": {c: k for c, k in ws.items() if k},
                                "label": "XC malloc header" if header else
                                         (_label(start, n) or (r.get("content") or ""))})
                row["objects"] += 1
                row["bytes"] += n
                row[owner] += n
        by_region.append(row)
    tot = {o: sum(x["size"] for x in objects if x["owner"] == o) for o in OWNERS}
    return dict(tot, kept=sum(tot.values()), objects=objects, by_region=by_region,
                targets=targets is not None)


def changed_since_load(mem, image, relocs, base):
    """Bitmap over the image of the bytes of `mem` (the image's memory, loaded at `base`) that
    differ from the base-0 `image` once the relocated longwords are moved back to base 0."""
    m = bytearray(mem[:len(image)])
    for o in relocs:
        v = (int.from_bytes(m[o:o + 4], "big") - base) & 0xFFFFFFFF
        m[o:o + 4] = v.to_bytes(4, "big")
    out = 0
    for i, (x, y) in enumerate(zip(m, image)):
        if x != y:
            out |= 1 << i
    return out


def text_data_writes(census, changed):
    """Text and data objects the program writes: written after the resume ("live") or changed by the
    start-up and never written after it ("init_changed", from `changed`, a bitmap over the image)."""
    targets = census.get("reloc_targets")
    rows = []
    for r in census["regions"]:
        if r["kind"] not in ("text", "data"):
            continue
        wa = decode_bitmap(r.get("written_after_init", ""), r["size"])
        ch = (changed >> r["start"]) & ((1 << r["size"]) - 1)
        for start, n in region_objects(r, targets):
            m = ((1 << n) - 1) << (start - r["start"])
            live, init = popcount(wa & m), popcount(ch & ~wa & m)
            if live or init:
                rows.append({"region": r["name"], "start": start, "size": n, "live": live,
                             "init_changed": init,
                             "owner": (code_class(start) if r["kind"] == "text" else None) or r["kind"],
                             "label": _label(start, n)})
    return rows


def classify_heap(census):
    """Each heap block with its class (HEAP_CLASSES) from its region's bitmaps."""
    rmap = {r["start"]: r for r in census["regions"] if r["kind"] in ("heap", "heap_free")
            and r["name"] != "heap_head"}
    out = []
    for hb in census.get("heap_blocks", []):
        r = rmap.get(hb["start"]) if hb.get("at_resume", True) else None
        b = _region_bits(r) if r else {k: 0 for k in BITMAPS}
        head = (1 << HEAP_HEADER) - 1                # the malloc header: relinked when a neighbour
        wa, ra = b["written_after_init"] & ~head, b["read_after_init"] & ~head   # is malloc'd or freed
        hw_bytes = popcount(b["written_after_init"] & head)
        used0 = hb.get("used_at_resume", hb.get("used"))
        if not r:
            cls = "later"
        elif not used0:
            cls = "stdio" if wa else "free"
        elif wa:
            cls = "ram"
        elif ra:
            cls = "rom"
        else:
            cls = "untouched"
        hw = (census.get("heap_writers") or {}).get(str(hb["start"])) if r else None
        out.append({"start": hb["start"], "size": hb["size"], "class": cls, "live": popcount(wa),
                    "header_written": bool(hw_bytes), "header_live": hw_bytes,
                    "writers": sorted(((int(pc, 16), n) for pc, n in (hw or {}).get("pcs", {}).items()),
                                      key=lambda x: (-x[1], x[0])),
                    "write_scenarios": (hw or {}).get("scenarios", []),
                    "read": popcount(ra & ~wa), "used": bool(hb.get("used")),
                    "at_resume": bool(hb.get("at_resume", True)),
                    "content": hb.get("content") or ("-" if used0 else "free")})
    return out


def analyze(census):
    regions = []
    live_total = 0
    stack_depth = None
    runs = []
    rom_runs = []
    for r in census["regions"]:
        size = r["size"]
        b = _region_bits(r)
        wa, ra = b["written_after_init"], b["read_after_init"]
        early = b["written_during_init"] | b["read_during_init"]
        live = popcount(wa)
        rom = popcount(ra & ~wa)
        init_only = popcount(early & ~wa & ~ra)
        fd = decode_bitmap(r["file_data"], size) if r.get("file_data") else 0
        row = {"name": r["name"], "kind": r["kind"], "start": r["start"], "size": size,
               "live": live, "file_data_live": popcount(wa & fd), "rom_candidate": rom,
               "init_only": init_only, "untouched": size - live - rom - init_only,
               "writers": {c: popcount(v) for c, v in b["writers"].items() if popcount(v)},
               "content": r.get("content")}
        regions.append(row)
        if r["kind"] == "stack":
            low = (wa & -wa).bit_length() - 1 if wa else size
            stack_depth = size - low
            continue
        live_total += live
        for off, span, n in live_runs(wa, size, gap=64):
            ws = {c: popcount(v >> off & ((1 << span) - 1)) for c, v in b["writers"].items()}
            runs.append({"region": r["name"], "start": r["start"] + off, "span": span, "live": n,
                         "writers": {c: k for c, k in ws.items() if k},
                         "label": _label(r["start"] + off, span) or (r.get("content") or "")})
        if r["kind"] not in ("text",) + HEAP_KINDS:   # text is ROM anyway; heap: see Heap blocks
            for off, span, n in live_runs(ra & ~wa, size):
                rom_runs.append({"region": r["name"], "start": r["start"] + off, "span": span,
                                 "bytes": n, "label": _label(r["start"] + off, span)})
    runs.sort(key=lambda x: (-x["live"], x["start"]))
    rom_runs.sort(key=lambda x: (-x["bytes"], x["start"]))
    ev = census.get("events_seen", {})
    missing = [k for k in REQUIRED_EVENTS if not (isinstance(ev.get(k), (int, float)) and ev.get(k) > 0)]
    return {"regions": regions, "live_total": live_total,
            "verdict": "INCOMPLETE" if missing else "PASS",
            "file_data_live_total": sum(r["file_data_live"] for r in regions if r["kind"] != "stack"),
            "footprint": footprint(census), "heap": classify_heap(census),
            "missing_events": missing, "stack_depth": stack_depth, "runs": runs, "rom_runs": rom_runs}


def file_data_mask(mem, live, files, chunk=32, step=4):
    """Live bytes of `mem` (a region's content at the end of a run) that equal a contiguous piece
    of one of `files`: seeds of `chunk` live bytes (tried every `step` bytes) with at least 4
    distinct values found verbatim in a file, extended byte by byte while live and equal.
    Returns (mask, hits), hits = [(region offset, length, file name, file offset)]."""
    mask = 0
    hits = []
    n = len(mem)
    named = sorted(files.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    i = 0
    while i + chunk <= n:
        seed = mem[i:i + chunk]
        full = (1 << chunk) - 1
        if (live >> i) & full != full or (mask >> i) & full or len(set(seed)) < 4:
            i += step
            continue
        for name, content in named:
            j = content.find(seed)
            if j < 0:
                continue
            a, b = i, i + chunk
            while a > 0 and j - (i - a) > 0 and live >> (a - 1) & 1 and not mask >> (a - 1) & 1 \
                    and mem[a - 1] == content[j - (i - a) - 1]:
                a -= 1
            while b < n and j + (b - i) < len(content) and live >> b & 1 and mem[b] == content[j + (b - i)]:
                b += 1
            mask |= ((1 << (b - a)) - 1) << a
            hits.append((a, b - a, name, j - (i - a)))
            i = b
            break
        else:
            i += step
    return mask, hits


def mark_file_data(census, scens, files):
    """region["file_data"] = live bytes that hold a verbatim piece of a game file at the end of
    every scenario in which they are live (memory dumps of the image, [0, bss end))."""
    out = []
    for r in census["regions"]:
        if r["kind"] not in ("text", "data", "bss", "gap"):
            continue
        size = r["size"]
        got, bad = 0, 0
        hits = {}
        for s in scens:
            path = s.get("memory_dump")
            sr = next((x for x in s["regions"] if x["name"] == r["name"]), None)
            if not path or not os.path.exists(path) or sr is None:
                continue
            with open(path, "rb") as f:
                f.seek(r["start"])
                mem = f.read(size)
            if len(mem) < size:
                continue
            live = decode_bitmap(sr["written_after_init"], size)
            if not live:
                continue
            mask, h = file_data_mask(mem, live, files)
            got |= mask
            bad |= live & ~mask
            for off, n, name, foff in h:
                hits.setdefault(name, []).append((off, n, foff))
        fd = got & ~bad
        if not fd:
            continue
        r["file_data"] = encode_bitmap(fd, size)
        for off, span, n in live_runs(fd, size, gap=1):
            names = sorted({name for name, hs in hits.items()
                            for o, k, _ in hs if o < off + span and off < o + k})
            out.append({"region": r["name"], "start": r["start"] + off, "size": n, "files": names})
    census["file_data"] = out


def label_heap(census, snapshot):
    """Name the heap blocks from the start-up snapshot (build/preinit/snapshot.json): the files
    each holds, and XSP's tables (xsp_pcgdat_set's patterns and work table, xsp_objdat_set's
    composite sprites). A block the snapshot does not have was made after the resume."""
    snap = {h["start"]: h for h in snapshot.get("heap", [])}
    roles = {}
    for c in snapshot.get("xsp_calls", []):
        a = c.get("args") or {}
        if c.get("name") == "xsp_pcgdat_set":
            roles[a.get("pcg")] = "PCG_DAT: the patterns (xsp_pcgdat_set)"
            roles[a.get("alt")] = "PCG_ALT: XSP's work table (xsp_pcgdat_set)"
        elif c.get("name") == "xsp_objdat_set":
            roles[a.get("ref")] = "the composite sprite table (xsp_objdat_set)"
    names = {}
    for hb in census.get("heap_blocks", []):
        h = snap.get(hb["start"])
        hb["in_snapshot"] = bool(h and h["size"] == hb["size"] and hb.get("at_resume", True))
        if not hb["in_snapshot"]:
            label = "made after the resume (%s)" % ("used" if hb.get("used") else "free")
        else:
            parts = []
            role = roles.get(hb["start"] + HEAP_HEADER)
            if role:
                parts.append(role)
            files = [f.split(":", 1)[-1] for f in h.get("files") or ([h["file"]] if h.get("file") else [])]
            if files:
                shown = ", ".join(files[:4]) + (" + %d more" % (len(files) - 4) if len(files) > 4 else "")
                parts.append(("assets.tgz: " if any(f.startswith("assets.tgz:") for f in h.get("files") or [])
                              else "") + shown)
            if not h.get("used"):
                parts.append("free at the resume")
            elif not parts:
                parts.append("built by the start-up (no file in it verbatim)")
            label = "; ".join(parts)
        hb["content"] = label
        names[hb["start"]] = label
    for r in census["regions"]:
        if r["kind"] in ("heap", "heap_free") and r["start"] in names and r["name"] != "heap_head":
            r["content"] = names[r["start"]]


def load_game_files(game_dir):
    """The game's data files (but the programs, *.X: their data section's tables, copied into
    bss at run time, are not reloaded files)."""
    files = {}
    for path in glob.glob(os.path.join(game_dir, "**", "*"), recursive=True):
        if os.path.isfile(path) and not path.upper().endswith(".X"):
            with open(path, "rb") as f:
                files[os.path.relpath(path, game_dir)] = f.read()
    return files


def _h(v):
    return "$%X" % v


def _pc(v):
    """Game-relative pc; outside the image (IOCS/DOS) as such."""
    if v is None:
        return "?"
    return _h(v) if 0 <= v < v110.BSS_END else "outside ($%X from the base)" % v


def _writers(ws):
    return ", ".join("%s %d" % (c, ws[c]) for c in WRITER_CLASSES if ws.get(c)) or "-"


def render_md(a, census):
    ev = census.get("events_seen", {})
    L = []
    L.append("# The per-byte RAM census of v1.10")
    L.append("")
    L.append("Generated by `make census` (`tests/x68k/ramcensus.lua` in MAME x68000 while "
             "`tests/x68k/autoplay.lua` plays each scenario, merged by `tools/census_report.py`; "
             "Plan 1 Task 7). Offsets are base-0 image offsets (the program loaded at $065AE0). Sizes "
             "in bytes. **Live** = written after the resume (main's first call of the title menu, "
             "where `build/preinit/`'s snapshot stops): such a byte needs RAM on the Neo Geo. "
             "**ROM candidate** = read after the resume, never written after it. **Init only** = "
             "touched only before it. **Untouched** = never accessed while the census ran. Writers = "
             "the class of the code that first wrote each live word after the resume (XSP "
             "$2C802-$2F05F, miniz $34E60-$38CA9, XC library $38CAA-$3C103, game = the rest of the "
             "text, other = outside the program: IOCS/DOS/interrupt code).")
    L.append("")
    L.append("## Verdict")
    L.append("")
    if a["missing_events"]:
        L.append("**INCOMPLETE**: never seen: %s." % ", ".join(a["missing_events"]))
    else:
        L.append("**PASS**: every required event was seen (%s)." % ", ".join(REQUIRED_EVENTS))
    L.append("")
    L.append("%d bytes are written after the resume (the stack excluded); the C stack's deepest "
             "write after it is %s bytes (the port's stack: %d). The RAM budget is Task 9's." % (
                 a["live_total"], a["stack_depth"] if a["stack_depth"] is not None else "?", STACK_RESERVE))
    pokes = census.get("pokes")
    if pokes is not None:
        n = sum(len(v) for v in pokes.values())
        L.append("")
        if n == 0:
            L.append("Pokes: none. Every event was reached by play: the menus are the game's own "
                     "(kakushi opened on the pad), nothing of the game's state was written by the "
                     "harness.")
        else:
            L.append("Pokes (state the harness wrote; their bytes count as written): " + "; ".join(
                "%s: %s" % (s, ", ".join("%s=%X at frame %d" % (_h(p["addr"]), p["value"], p["frame"])
                                         for p in v)) for s, v in sorted(pokes.items()) if v) + ".")
    L.append("")

    info = census.get("scenario_info", [])
    if info:
        L.append("## Scenarios")
        L.append("")
        L.append("| Scenario | Status | Frames | Resume frame | Events (first frame) |")
        L.append("|---|---|---|---|---|")
        for s in info:
            ff = s.get("first_frames") or {}
            evs = s.get("events_seen") or {}
            shown = ["%s %s (%s)" % (k, evs.get(k), ff.get(k, "?")) for k in REQUIRED_EVENTS + sorted(
                k for k in evs if k not in REQUIRED_EVENTS) if evs.get(k)]
            L.append("| %s | %s | %s | %s | %s |" % (s.get("scenario"), s.get("status"), s.get("frames"),
                                                     s.get("init_end_frame"), ", ".join(shown)))
        L.append("")
        for s in info:
            log = s.get("log") or []
            if not log:
                continue
            L.append("%s's run (the menu visits and the events, bombs and deaths left out):" % s.get("scenario"))
            L.append("")
            for f, text in log:
                L.append("- %s: %s" % (f, text))
            L.append("")

    L.append("## Events")
    L.append("")
    L.append("Counts, summed over the scenarios (all reached by play).")
    L.append("")
    L.append("| Event | Count | Required |")
    L.append("|---|---|---|")
    for k in REQUIRED_EVENTS + sorted(k for k in ev if k not in REQUIRED_EVENTS):
        L.append("| %s | %s | %s |" % (k, ev.get(k, 0), "yes" if k in REQUIRED_EVENTS else ""))
    L.append("")
    seen = {}
    for s in info:
        for t in ("config_seen", "kakushi_seen"):
            for k in (s.get(t) or {}):
                seen.setdefault(t, set()).add(k)
    if seen:
        L.append("Menu items written by the menu's own code: CONFIGURE %s; kakushi %s." % (
            ", ".join(sorted(seen.get("config_seen", []))) or "-",
            ", ".join(sorted(seen.get("kakushi_seen", []))) or "-"))
        L.append("")
    pp = census.get("pool_patch") or {}
    if pp:
        L.append("The pool patch: %d failed allocations, %d debris pieces refused (all scenarios)." % (
            pp.get("failed_allocations", 0), pp.get("debris_refused", 0)))
        L.append("")

    L.append("## Regions")
    L.append("")
    L.append("| Region | Kind | Start | Size | Live | of which file data | ROM cand. | Init only | Untouched | Live writers |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    groups = {}
    for r in a["regions"]:
        if r["kind"] in HEAP_KINDS and r["name"] != "heap_head":
            g = groups.setdefault(r["kind"], {"n": 0, "size": 0, "live": 0, "rom": 0, "init": 0, "untouched": 0})
            g["n"] += 1
            g["size"] += r["size"]
            g["live"] += r["live"]
            g["rom"] += r["rom_candidate"]
            g["init"] += r["init_only"]
            g["untouched"] += r["untouched"]
            continue
        L.append("| %s | %s | %s | %d | %d | %d | %d | %d | %d | %s |" % (
            r["name"], r["kind"], _h(r["start"]), r["size"], r["live"], r.get("file_data_live", 0),
            r["rom_candidate"], r["init_only"], r["untouched"], _writers(r["writers"])))
    for key in sorted(groups):
        g = groups[key]
        L.append("| %d %s (see Heap blocks) | %s | - | %d | %d | 0 | %d | %d | %d | - |" % (
            g["n"], {"heap": "heap blocks used at the resume", "heap_free": "heap blocks free at the resume",
                     "heap_gap": "gaps in the chain"}[key], key, g["size"], g["live"], g["rom"],
            g["init"], g["untouched"]))
    L.append("| **total written after the resume (stack excluded)** | | | | **%d** | %d | | | | |" % (
        a["live_total"], a.get("file_data_live_total", 0)))
    L.append("")
    wt = {}
    for r in a["regions"]:
        if r["kind"] != "stack":
            for c, n in r["writers"].items():
                wt[c] = wt.get(c, 0) + n
    L.append("Live by first writer: " + _writers(wt) + ".")
    L.append("")

    L.append("## Heap blocks")
    L.append("")
    L.append("The XC malloc chain (sizes with the 12-byte header). Named from `build/preinit/snapshot.json` "
             "(the files each block holds, XSP's tables). Class: **rom** = read after the resume, "
             "never written (ROM on the Neo Geo); **ram** = written after the resume; **stdio** = free "
             "at the resume, then malloc'd by stdio for a floppy write (the score table's or "
             "DEMO.REP's save: no file I/O on the Neo Geo); **free** = free at the resume and never "
             "used; **untouched** = neither read nor written after the resume; **later** = made after "
             "the resume inside a block free then (listed, its bytes counted in that block). The class "
             "goes by the block's data: its 12-byte header is rewritten by malloc whenever a "
             "neighbour is malloc'd or freed (shown apart).")
    L.append("")
    L.append("| Start | Size | Class | Live (data, header) | Read only | Content | Writers after the resume (pc count; scenarios) |")
    L.append("|---|---|---|---|---|---|---|")
    for h in a["heap"]:
        ws = ", ".join("%s %d" % (_h(pc), n) for pc, n in h["writers"][:6])
        if len(h["writers"]) > 6:
            ws += " + %d more" % (len(h["writers"]) - 6)
        if ws:
            ws += "; " + ", ".join(h["write_scenarios"])
        live = "%d (header %d)" % (h["live"], h["header_live"]) if h["header_live"] else str(h["live"])
        L.append("| %s | %d | %s | %s | %d | %s | %s |" % (_h(h["start"]), h["size"], h["class"], live,
                                                         h["read"], h["content"], ws or "-"))
    tot = {}
    for h in a["heap"]:
        t = tot.setdefault(h["class"], [0, 0])
        t[0] += 1
        t[1] += h["size"]
    L.append("")
    L.append("By class: " + ", ".join("%s %d blocks (%d bytes)" % (c, tot[c][0], tot[c][1])
                                      for c in HEAP_CLASSES if c in tot) + ".")
    L.append("")

    fp = a["footprint"]
    L.append("## Footprint")
    L.append("")
    L.append("Objects: the memory split at every relocation target, each heap block into its header "
             "and its data; an object counts whole when any byte of it is live. A first reading for "
             "Task 8 (the layout decides).")
    L.append("")
    L.append("| Owner | Object bytes | What |")
    L.append("|---|---|---|")
    L.append("| counted | %d | the game's state (game, XC library, data, heap data written after the resume) |" % fp["counted"])
    L.append("| xsp | %d | XSP's text variables and bss, the PCG_ALT work table, the PCG_DAT patterns "
             "(written only by XSP's rotation option: C-ROM on the Neo Geo, where it cannot rotate): "
             "the shim's |" % fp["xsp"])
    L.append("| drop | %d | the recorder's buffer, malloc headers, stdio buffers |" % fp["drop"])
    L.append("")
    L.append("| Region | Written bytes | Live objects | Object bytes | Counted | XSP | Dropped |")
    L.append("|---|---|---|---|---|---|---|")
    for r in fp["by_region"]:
        if r["objects"]:
            L.append("| %s | %d | %d | %d | %d | %d | %d |" % (
                r["name"], r["live"], r["objects"], r["bytes"], r["counted"], r["xsp"], r["drop"]))
    L.append("")
    L.append("## Biggest live objects")
    L.append("")
    L.append("| Region | Start | End | Size | Live | Writers | Owner | Known as |")
    L.append("|---|---|---|---|---|---|---|---|")
    for x in sorted(fp["objects"], key=lambda o: (-o["size"], o["start"]))[:30]:
        L.append("| %s | %s | %s | %d | %d | %s | %s | %s |" % (
            x["region"], _h(x["start"]), _h(x["start"] + x["size"] - 1), x["size"], x["live"],
            _writers(x["writers"]), x["owner"], x["label"]))
    L.append("")

    ww = census.get("watched_writers") or {}
    if ww:
        L.append("## The input recorder's writers")
        L.append("")
        L.append("Every pc that wrote the input recorder's memory after the resume (MAME's pc at the "
                 "access: from the instruction's second word to 2 past its end), with the count over "
                 "all scenarios: in play the "
                 "recorder stores each frame's input, in the attract demo it reads `DEMO.REP` back "
                 "and moves the same pointers. Dropping the buffer means patching out every one of "
                 "them (Task 8).")
        L.append("")
        L.append("| Memory | Writer pc | Writes |")
        L.append("|---|---|---|")
        for name in sorted(ww):
            for pc, n in sorted(ww[name].items(), key=lambda kv: int(kv[0], 16)):
                L.append("| %s | %s | %d |" % (name, _h(int(pc, 16)), n))
        L.append("")

    fdl = census.get("file_data") or []
    if fdl:
        L.append("## Live bytes that are file data")
        L.append("")
        L.append("Live bytes equal to a piece of a game file at the end of every scenario that wrote "
                 "them. v1.10 reads no file after the resume (it only writes SCORE.DAT and DEMO.REP), "
                 "so these are tables loaded at start-up and moved since (the score table, shifted by "
                 "the name entry); they stay game state.")
        L.append("")
        L.append("| Region | Start | Bytes | Files |")
        L.append("|---|---|---|---|")
        for x in fdl:
            L.append("| %s | %s | %d | %s |" % (x["region"], _h(x["start"]), x["size"], ", ".join(x["files"])))
        L.append("")
    tdw = census.get("text_data_writes")
    if tdw is not None:
        L.append("## Text and data written by the program")
        L.append("")
        L.append("Text and data objects (split at relocation targets) written after the resume (live), "
                 "or changed by the start-up and never written after it (the end-of-run memory "
                 "differs from `sz2.bin` once relocation is undone: their value comes from the "
                 "snapshot, not from `sz2.bin`).")
        L.append("")
        L.append("| Region | Start | Size | Code | Written after the resume | Changed by the start-up only | Known as |")
        L.append("|---|---|---|---|---|---|---|")
        for x in tdw:
            L.append("| %s | %s | %d | %s | %d | %d | %s |" % (
                x["region"], _h(x["start"]), x["size"], x["owner"], x["live"], x["init_changed"], x["label"]))
        L.append("")
    L.append("## ROM candidates")
    L.append("")
    L.append("Read after the resume, never written after it (text is ROM anyway and not listed; heap "
             "blocks: see Heap blocks). Each depends on the paths the census ran.")
    L.append("")
    for r in a["regions"]:
        if r["rom_candidate"] and r["kind"] not in ("text",) + HEAP_KINDS:
            L.append("- %s (%s, %s): %d" % (r["name"], _h(r["start"]), r["kind"], r["rom_candidate"]))
    L.append("")
    L.append("| Region | Start | Span | Bytes | Known as |")
    L.append("|---|---|---|---|---|")
    for x in a["rom_runs"][:20]:
        L.append("| %s | %s | %d | %d | %s |" % (x["region"], _h(x["start"]), x["span"], x["bytes"], x["label"]))
    L.append("")
    L.append("## Stack")
    L.append("")
    st = census.get("stack", {})
    if st:
        hi = st.get("hi")

        def depth(k):
            return (hi - st[k]) if st.get(k) is not None and hi is not None else "?"
        L.append("- C stack (the XC startup's): %s-%s (%d bytes reserved by the original)." % (
            _h(st.get("lo", 0)), _h(hi or 0), (hi or 0) - st.get("lo", 0)))
        L.append("- Deepest byte written after the resume: %s bytes below the top (pc %s); before it: "
                 "%s; lowest sp sampled at frame ends: %s." % (
                     depth("min_written_after_init"), _pc(st.get("min_written_any_pc")),
                     depth("min_written_during_init"), depth("min_sp_sampled")))
        if st.get("min_written_by_program") is not None:
            L.append("- Deepest byte written after the resume by code in the image: %s bytes (pc %s)." % (
                depth("min_written_by_program"), _pc(st.get("min_written_by_program_pc"))))
    L.append("")
    L.append("## How the scenarios get there")
    L.append("")
    for n in HOW:
        L.append("- " + n)
    L.append("")
    L.append("## Notes")
    L.append("")
    for n in NOTES:
        L.append("- " + n)
    L.append("")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("scenarios", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--md")
    ap.add_argument("--game-dir")
    ap.add_argument("--orig-dir", help="build/orig: sz2.bin + sz2.json (relocation targets = objects)")
    ap.add_argument("--preinit", help="build/preinit: snapshot.json names the heap blocks")
    a = ap.parse_args(argv)
    scens = []
    for p in a.scenarios:
        with open(p) as f:
            s = json.load(f)
        if s.get("memory_dump"):
            s["memory_dump"] = os.path.join(os.path.dirname(os.path.abspath(p)), s["memory_dump"])
        scens.append(s)
    census = merge(scens)
    if a.preinit:
        with open(os.path.join(a.preinit, "snapshot.json")) as f:
            label_heap(census, json.load(f))
    if a.game_dir:
        mark_file_data(census, scens, load_game_files(a.game_dir))
    if a.orig_dir:
        with open(os.path.join(a.orig_dir, "sz2.bin"), "rb") as f:
            image = f.read()
        with open(os.path.join(a.orig_dir, "sz2.json")) as f:
            relocs = json.load(f)["relocs"]
        census["reloc_targets"] = reloc_targets(image, relocs)
        changed, seen = 0, 0
        for s in scens:
            path = s.get("memory_dump")
            if path and os.path.exists(path) and isinstance(s.get("program_base"), int):
                with open(path, "rb") as f:
                    mem = f.read(len(image))
                if len(mem) == len(image):
                    changed |= changed_since_load(mem, image, relocs, s["program_base"])
                    seen += 1
        if seen:
            census["text_data_writes"] = text_data_writes(census, changed)
    res = analyze(census)
    census["verdict"] = {k: res[k] for k in ("verdict", "live_total", "missing_events", "stack_depth")}
    census["heap"] = res["heap"]
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    write(a.out, census)
    if a.md:
        with open(a.md, "w") as f:
            f.write(render_md(analyze(load(a.out)), load(a.out)))
    by_region = ", ".join("%s %d" % (r["name"], r["live"]) for r in res["regions"]
                          if r["live"] and r["kind"] != "stack" and not r["name"].startswith("heap_"))
    print("census: %d scenarios, %d bytes written after the resume (%s; heap %d), stack depth %s -> %s%s" % (
        len(scens), res["live_total"], by_region,
        sum(r["live"] for r in res["regions"] if r["name"].startswith("heap_")), res["stack_depth"],
        res["verdict"], (" (missing: %s)" % ", ".join(res["missing_events"])) if res["missing_events"] else ""))
    return 1 if res["missing_events"] else 0


if __name__ == "__main__":
    sys.exit(main())
