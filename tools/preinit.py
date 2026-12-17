"""Build-time start-up: run v1.10's init once in the X68000 stand-in and snapshot it.

  .venv/bin/python -I tools/preinit.py --orig build/orig --out build/preinit      (make preinit)

The program (build/orig/sz2.bin) runs from its entry in tools/x68k_hle.py until main ($3E60)
reaches its first call of the title menu (`jsr (a4)` at $3F3E, a4 = $2DAC: tools/v110.py RESUME,
TITLE), at two load bases. On the way it unpacks assets.tgz (miniz, run as 68000 code), reads
XSP_MEM.CNF, SCORE.DAT, DEMO.REP, the sound lists and the tunes. Everything the stand-in sets up (PSP,
environment, stack, heap, RAM end) moves with the base, so the two memories differ exactly at the
words that hold addresses: those are the snapshot's pointers.

Writes build/preinit/:
  snapshot.json  resume point (pc, registers, sp, stack), layout, heap blocks, pointers, and every
                 call and I/O write the start-up made; all addresses base-0 (program at 0).
  memory.bin     base-0 memory [0, end of the last heap block): text, data, bss, the gap, the
                 C stack (live frames from sp up; the dead part below sp zeroed), the
                 environment copy and the malloc arena (the unpacked assets), pointers made base-0.
  below_base.bin [base-$2B904, base): the command line, environment and PSP the stand-in made
                 (pointers base-0; some snapshot pointers target them: pointer_targets_outside).

snapshot.json keys beyond the plan's: pointer_regs (registers holding addresses: their value in
regs is base-0), pointers_below_base, pointer_tags (tagged addresses: top byte kept, low 24 bits
moved), pointer_targets_outside (pointers to the PSP, environment, command line or RAM end),
relocs_not_pointers (relocated words init overwrote with a non-address), supervisor, sr,
xsp_entries, mcdrv_calls, float_calls, io_reads / io_reads_unwritten / system_reads (what was
read and from where), console (what the start-up printed), system (FLOAT2, clock, MCDRV, SSP),
pointer_regs_outside (pointer registers whose target is outside memory.bin), io_final /
io_final_text_vram (I/O state at the resume point: every register written with its last value;
text VRAM as runs of equal bytes), after_resume (static reachability from the resume point: every
FLOAT/DOS F-line reachable), files_opened, assets (assets.tgz's members: not on the floppy, so the
stand-in hides the import's unpacked copies from _OPEN).
Every logged event carries "seq" (one counter over the run): merge by seq for the true order.
io_writes entries carry the writing instruction's pc (Unicorn reports it exactly except, at
times, for the first access after control enters a block of code, where it gives the block's
start) and "via" for the writes the stand-in makes on behalf of an IOCS call.

make preinit-check compares build/preinit with MAME x68000 at the same point (compare_with_mame;
tests/x68k/preinit_dump.lua): every byte and register that differs must fall under one of
EXPECTED_MAME_MISMATCHES, each with its reason.
"""
import argparse
import json
import os
import re
import struct
import sys
import tarfile

from capstone import Cs, CS_ARCH_M68K, CS_MODE_BIG_ENDIAN, CS_MODE_M68K_000

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v110  # noqa: E402
import x68k_hle  # noqa: E402
import x68k_names  # noqa: E402

BASE_A = v110.BASE          # where MAME x68000 loads SZ2.X ($065AE0)
BASE_B = BASE_A + 0x41230   # 16-byte aligned; low 16 bits non-zero: an address kept in a word shows
RESUME = v110.RESUME        # main ($3E60): jsr (a4), a4 = TITLE (the title menu)
TITLE = v110.TITLE
PLAY_LOOP = v110.PLAY_LOOP
XSP_TEXT = v110.XSP_TEXT    # XSP's code and work variables (Task 5)

# XC library variables (the startup $398FC: `movea.l $92602,a7`, the heap header at $92612's value)
XC_STACK_LO, XC_STACK_HI = v110.XC_STACK_VARS   # C stack bottom / top (64 KB)
XC_HEAP_HEAD = v110.XC_HEAP_HEAD                # malloc arena head

_md = Cs(CS_ARCH_M68K, CS_MODE_BIG_ENDIAN | CS_MODE_M68K_000)


def insn_text(image, at):
    """(text, size) of the instruction at `at` as capstone prints it ("jsr $2a14.l"), or
    (None, 0). Code is checked by its decoded form: no original bytes in the repository."""
    for i in _md.disasm(bytes(image[at:at + 10]), at):
        return ("%s %s" % (i.mnemonic, i.op_str)).strip(), i.size
    return None, 0


MAX_HEAP_BLOCKS = 4096

# PSP fields the stand-in fills (x68k_hle._load): the XC startup and Human68k's _GETPDB read these
PSP_MODELLED = [(0x08, 4), (0x10, 4), (0x20, 4), (0x30, 8), (0x80, 0x44), (0xC4, 0x3C)]

# make preinit-check: where build/preinit may differ from MAME x68000 at the resume point, and why
# (name, reason). The ranges (base-0, [from, to)) come from expected_mame_ranges(snapshot); every
# byte that differs must fall in one, every one must be used. Registers: EXPECTED_MAME_REGS.
EXPECTED_MAME_MISMATCHES = [
    ("below_base_other_blocks",
     "below the PSP, outside the command line, the environment and the PSP: Human68k's other memory "
     "blocks, not the program's (COMMAND.X's buffers with old command lines, block headers, "
     "MCDRV068crs.x resident: its code, work and -B128 buffer); the stand-in leaves them zero"),
    ("psp_unmodelled",
     "PSP fields the program never reads (snapshot psp_reads): the memory-block links, the exit/"
     "break/error vectors, the parent's stack and registers, the trap vectors Human68k saves; the "
     "stand-in leaves them zero"),
    ("xsp_work_variables",
     "XSP's work variables at the end of its text ($2EFD6-$2F05F: saved vectors, MFP bytes, the "
     "blank counter, queue pointers): XSP's code is not run (the shim replaces it)"),
    ("xsp_bss",
     "XSP's bss (tools/v110.py XSP_BSS): written by XSP's own code (xsp_pcgdat_set's tables, the "
     "V-DISP and raster handlers), not run"),
    ("per_blank_routine",
     "the game's per-blank routine $5A3A, which XSP's V-DISP handler calls every vertical blank once "
     "$2CE6C installs it ($5350), ran 38 times in MAME before the title (its frame counter $4A0CC "
     "reads $26): the palette-flash oscillator $4898C/$48990 stepped, the palette requests $4A11A/"
     "$4B51C were uploaded and cleared. Interrupts are not run in the stand-in"),
    ("dead_stack",
     "the C stack below sp: dead (zero in the snapshot); MAME's holds what earlier calls and the "
     "interrupt handlers left, and the title menu's 44 bytes (return address, subq, movem) of the "
     "dump's three instructions"),
    ("main_saved_regs",
     "main's saved d3/d4 (its movem at $3E60, the first 8 bytes above sp): what Human68k's exec "
     "left in d3/d4 at the program's entry ($FFFFFF00, $3A696 in MAME; 0 in the stand-in), "
     "restored only when main returns (exit)"),
    ("stdout_count",
     "stdout's FILE count ($921EE): one character more here, the CPU power printed as 100% against "
     "MAME's 99% (x68k_hle.GPIP_LOOPS: the stand-in's display period is under 1% longer than "
     "MAME's); same XSP mode (2)"),
]
EXPECTED_MAME_REGS = {
    "d0": "_PRIORITY's return, the last call before the resume point: MAME's IOCS gives the previous "
          "video controller R1 ($06E4, as _CRTMOD 10 set it), the stand-in 0 (R1 not modelled for "
          "_CRTMOD); main ignores it, the title menu sets d0 before it reads it",
    "d3": "Human68k's exec leaves $FFFFFF00 at the entry (the stand-in 0): main keeps it (saved, "
          "restored at exit)",
    "d7": "Human68k's exec leaves 5 at the entry (the stand-in 0), never set by the program",
    "a6": "Human68k's exec leaves $6734 at the entry (the stand-in 0), never set by the program",
    "a1": "loaded by the IOCS wrapper $2FFE2 for _PRIORITY ($5162) from a stack slot its caller never "
          "pushed (dead stack: $3A696 in MAME, 0 here); not read after",
}


def expected_mame_ranges(snap):
    """{name: [(from, to)]} base-0 for EXPECTED_MAME_MISMATCHES, from the snapshot's layout."""
    lay = snap["layout"]
    lo = lay["below_base_bin"][0]
    cmd, env, psp = lay["cmdline"], lay["env"], lay["psp"]
    env_end = env[0] + x68k_hle.ENV_SIZE      # the size long counts itself (Human68k's block)
    modelled_psp = [(psp[0] + o, psp[0] + o + n) for o, n in PSP_MODELLED]
    psp_gaps, at = [], psp[0]
    for a, b in modelled_psp:
        if at < a:
            psp_gaps.append((at, a))
        at = b
    if at < 0:
        psp_gaps.append((at, 0))
    sp, stack_lo = snap["sp"], lay["stack_area"][0]
    out = {
        "below_base_other_blocks": [(lo, cmd[0]), (cmd[0] + cmd[1], env[0]), (env_end, psp[0])],
        "psp_unmodelled": psp_gaps,
        "xsp_work_variables": [(0x2EFD6, XSP_TEXT[1])],
        "xsp_bss": [v110.XSP_BSS],
        "per_blank_routine": [(0x4898C, 0x48994), (0x4A0BE, 0x4A0C0), (0x4A0CC, 0x4A0CE),
                              (0x4A11A, 0x4A11C), (0x4B51C, 0x4B51E)],
        "dead_stack": [(stack_lo, sp)],
        "main_saved_regs": [(sp, sp + 8)],
        "stdout_count": [(0x921EE, 0x921F2)],
    }
    return {k: [(x, y) for x, y in v if x < y] for k, v in out.items()}


def mame_dump_env(out):
    """The environment tests/x68k/preinit_dump.lua takes (tests/x68k/run.py --env K=V)."""
    probe, probe_end = v110.TITLE_PROBE
    return {"DUMP_DIR": os.path.abspath(out), "TITLE": "%X" % TITLE, "PROBE": "%X" % probe,
            "PROBE_END": "%X" % probe_end}


def compare_with_mame(preinit_dir, dump_dir):
    """build/preinit against MAME's memory and registers at the resume point (dump_dir: mem.bin,
    regs.txt from tests/x68k/preinit_dump.lua). The snapshot is placed at MAME's base (pointers
    moved), compared byte for byte over [base + below_base, base + memory.bin), and every byte that
    differs is put under one of EXPECTED_MAME_MISMATCHES; registers likewise (EXPECTED_MAME_REGS)."""
    with open(os.path.join(preinit_dir, "snapshot.json")) as f:
        snap = json.load(f)
    with open(os.path.join(preinit_dir, "memory.bin"), "rb") as f:
        mem = bytearray(f.read())
    with open(os.path.join(preinit_dir, "below_base.bin"), "rb") as f:
        below = bytearray(f.read())
    with open(os.path.join(dump_dir, "mem.bin"), "rb") as f:
        mame = f.read()
    regs = {}
    with open(os.path.join(dump_dir, "regs.txt")) as f:
        for line in f:
            k, _, v = line.strip().partition(" ")
            regs.setdefault(k, v)
    base = int(regs["base"], 16)
    lay = snap["layout"]
    lo = lay["below_base_bin"][0]
    tags = {int(k): v for k, v in snap["pointer_tags"].items()}

    def place(buf, at, w):
        v, = struct.unpack_from(">I", buf, at)
        v = (v & 0xFF000000 | (v + base) & 0xFFFFFF) if w in tags else (v + base) & 0xFFFFFFFF
        struct.pack_into(">I", buf, at, v)
    for w in snap["pointers"]:
        place(mem, w, w)
    for w in snap["pointers_below_base"]:
        place(below, w - lo, w)
    want = bytes(below) + bytes(mem)
    got = mame[base + lo:base + len(mem)]
    ranges = expected_mame_ranges(snap)
    names = [n for n, _ in EXPECTED_MAME_MISMATCHES]
    seen = {n: 0 for n in names}
    unexplained = []
    for i in range(len(want)):
        if want[i] == got[i]:
            continue
        a = i + lo
        n = next((n for n in names if any(x <= a < y for x, y in ranges[n])), None)
        if n is None:
            unexplained.append({"addr": a, "snapshot": want[i], "mame": got[i]})
        else:
            seen[n] += 1
    # registers: d0-d7/a0-a6 at the resume point (the dump is 3 instructions into the call that
    # leave them as they are), sp 44 above MAME's (return address, subq #4, 9 registers)
    regs_diff, regs_unexplained = {}, {}
    for n in x68k_hle.REG_NAMES:
        v = snap["regs"][n]
        v = (v + base) & 0xFFFFFFFF if n in snap["pointer_regs"] else v & 0xFFFFFFFF
        m = int(regs[n.upper()], 16)
        if v != m:
            regs_diff[n] = {"snapshot": v, "mame": m}
            if n not in EXPECTED_MAME_REGS:
                regs_unexplained[n] = regs_diff[n]
    sp_mame = int(regs["SP"], 16) + 44
    if sp_mame != base + snap["sp"]:
        regs_unexplained["sp"] = {"snapshot": base + snap["sp"], "mame": sp_mame}
    sr_mame = int(regs["SR"], 16)
    if sr_mame & 0x2000 != snap["sr"] & 0x2000:
        regs_unexplained["sr"] = {"snapshot": snap["sr"], "mame": sr_mame}
    return {
        "base": base, "frame": int(regs["frame"]), "bytes_compared": len(want),
        "bytes_differing": sum(seen.values()) + len(unexplained),
        "explained": [{"name": n, "bytes": seen[n], "ranges": ranges[n], "reason": r}
                      for n, r in EXPECTED_MAME_MISMATCHES],
        "unexplained_count": len(unexplained), "unexplained": unexplained[:200],
        "reasons_unused": [n for n in names if not seen[n]] +
                          [n for n in EXPECTED_MAME_REGS if n not in regs_diff],
        "regs_differing": regs_diff, "regs_unexplained": regs_unexplained,
    }


def find_pointers(a, b, delta):
    """Offsets of the 32-bit words (even offsets) where `b` - `a` = `delta`, covering every byte
    that differs; ValueError on a difference no such word explains."""
    out = []
    covered = -1
    n = len(a)
    for d in range(n):
        if a[d] == b[d] or d <= covered:
            continue
        for s in range(max(0, (d - 3) & ~1), d + 1, 2):
            if s <= covered or s + 4 > n:
                continue
            wa, = struct.unpack_from(">I", a, s)
            wb, = struct.unpack_from(">I", b, s)
            if (wb - wa) & 0xFFFFFFFF == delta:
                out.append(s)
                covered = s + 3
                break
        else:
            raise ValueError("unexplained difference at $%X" % d)
    return out


def xsp_entries(inv):
    """XSP's entry points {offset: (name, convention)} from Task 5's inventory (xsp_entries; its
    bounds xsp_text), checked against tools/v110.py's XSP_ENTRIES and XSP_TEXT. The stand-in stops
    on any other address of XSP_TEXT that runs."""
    if tuple(inv["xsp_text"]) != XSP_TEXT:
        raise ValueError("inventory xsp_text %r is not tools/v110.py's %r" % (inv["xsp_text"], XSP_TEXT))
    ent = {e["at"]: (e["name"], e["conv"]) for e in inv["xsp_entries"]}
    want = {off: (name, conv) for off, (name, conv, _) in v110.XSP_ENTRIES.items()}
    if ent != want:
        raise ValueError("inventory xsp_entries differ from tools/v110.py's XSP_ENTRIES")
    named = {name: off for off, (name, _) in ent.items() if name}
    if named != inv["xsp"]:
        raise ValueError("inventory xsp differs from its xsp_entries")
    return ent


def assets(game_dir):
    """assets.tgz's members (files), as the import unpacked them beside the disk's own files: the
    floppy holds only the archive."""
    with tarfile.open(os.path.join(game_dir, "assets.tgz"), "r:gz") as t:
        return sorted(m.name for m in t.getmembers() if m.isfile())


def walk_heap(m):
    """The XC malloc chain: [(start, size, used)] in base-0 offsets (12-byte headers: prev, end
    with $FE in the top byte when free, next; size = up to the next block)."""
    b = m.base
    head = m.r32(b + XC_HEAP_HEAD)
    out = []
    blk = m.r32(head + 8)
    prev = head
    while blk:
        if not prev < blk < m.ram_end or len(out) >= MAX_HEAP_BLOCKS:
            raise RuntimeError("XC heap chain broken at $%X (after $%X)" % (blk - b, prev - b))
        prev = blk
        end, nxt = m.r32(blk + 4), m.r32(blk + 8)
        used = end >> 24 != 0xFE
        stop = nxt if nxt else ((end & 0xFFFFFF) + 1) & ~1
        out.append((blk - b, stop - blk, used))
        blk = nxt
    return head - b, out


def find_ci(root, *parts):
    """Path under `root` with each part matched case-insensitively (the disk is Human68k's)."""
    cur = root
    for p in parts:
        hit = [n for n in os.listdir(cur) if n.upper() == p.upper()]
        if not hit:
            raise FileNotFoundError(os.path.join(cur, p))
        cur = os.path.join(cur, hit[0])
    return cur


def reachable_after_resume(image, meta, inv, roots, xsp_text=XSP_TEXT):
    """Code reachable once main resumes: a recursive descent over the text from `roots`,
    following branches, calls, the switch tables (inventory) and every reference to a known
    function start in reachable code (`lea`/`pea`/`move.l #f`: handlers stored at run time).
    XSP's code (`xsp_text`) is not entered (the shim replaces it). Returns (instruction addresses,
    {F-line word: [sites]})."""
    text = meta["text"]
    md = Cs(CS_ARCH_M68K, CS_MODE_BIG_ENDIAN | CS_MODE_M68K_000)
    funcs = set(inv["functions"]) | {int(k) for k in inv["pointers"]}
    tables = {t["at"]: t for t in inv["tables"]}
    no_return = {0xFF00, 0xFF31, 0xFF4C}               # _EXIT, _KEEPPR, _EXIT2
    seen, fline = set(), {}
    work = list(roots)
    while work:
        pc = work.pop()
        while 0 <= pc < text and not xsp_text[0] <= pc < xsp_text[1] and pc not in seen:
            w, = struct.unpack_from(">H", image, pc)
            seen.add(pc)
            if w & 0xF000 == 0xF000:
                fline.setdefault(w, []).append(pc)
                if w in no_return:
                    break
                pc += 2
                continue
            ins = next(md.disasm(image[pc:pc + 10], pc), None)
            if ins is None:
                break
            m, ops = ins.mnemonic, ins.op_str
            if pc in tables:
                t = tables[pc]
                work += [t["base"] + struct.unpack_from(">h", image, t["base"] + 2 * i)[0]
                         for i in range(t["cases"])]
            for h in re.findall(r"\$([0-9a-f]+)", ops):
                v = int(h, 16)
                if v in funcs:
                    work.append(v)
            flow = m.startswith(("b", "db", "jmp", "jsr")) and \
                not m.startswith(("btst", "bset", "bclr", "bchg"))
            tgt = re.match(r"^\$([0-9a-f]+)(\.[lw])?$", ops)
            if flow and tgt:
                work.append(int(tgt.group(1), 16))
            if m.startswith(("bra", "jmp")) or m in ("rts", "rte", "rtr"):
                break
            pc += ins.size
    return seen, fline


def _where(layout, t):
    """The layout range a base-0 address falls in (memory_bin aside), or "ram_end"."""
    return next((k for k, v in layout.items() if isinstance(v, list) and k != "memory_bin"
                 and v[0] <= t < v[0] + v[1]), "ram_end" if t == layout["ram_end"] else None)


def _run(image, meta, base, game_dir, ent, float2, hidden):
    m = x68k_hle.X68k(image, meta, base, game_dir, ent, RESUME, xsp_text=XSP_TEXT, float2=float2,
                      hidden=hidden)
    m.run()
    a4 = m.reg(x68k_hle.UC_M68K_REG_A4)
    if a4 != base + TITLE:
        raise RuntimeError("at the resume point a4 = $%X, not the title menu $%X" % (a4 - base, TITLE))
    return m


def _logs(m):
    return {"dos_calls": m.dos_calls, "iocs_calls": m.iocs_calls, "xsp_calls": m.xsp_calls,
            "mcdrv_calls": m.mcdrv_calls, "float_calls": m.float_calls, "io_writes": m.io_writes,
            "interrupts": m.interrupts, "system_calls": m.system_calls,
            "console": b"".join(m.console).hex(),
            "io_reads": m.io_reads, "io_reads_unwritten": m.io_reads_unwritten,
            "low_reads": m.low_reads, "psp_reads": m.psp_reads}


def _files_in(data, contents):
    hits = []
    for name, c in contents.items():
        if len(c) >= 32:
            i = data.find(c)
            if i >= 0:
                hits.append((i, name))
    return [n for _, n in sorted(hits)]


def run(orig_dir, game_dir, float2=None):
    with open(os.path.join(orig_dir, "sz2.bin"), "rb") as f:
        image = f.read()
    with open(os.path.join(orig_dir, "sz2.json")) as f:
        meta = json.load(f)
    with open(os.path.join(orig_dir, "inventory.json")) as f:
        inv = json.load(f)
    if float2 is None:
        float2 = find_ci(os.path.dirname(os.path.abspath(game_dir)), "SYS", "FLOAT2.X")
    if insn_text(image, RESUME) != ("jsr (a4)", 2):
        raise ValueError("$%X is not main's jsr (a4)" % RESUME)
    ent = xsp_entries(inv)
    hidden = assets(game_dir)
    ma = _run(image, meta, BASE_A, game_dir, ent, float2, hidden)
    mb = _run(image, meta, BASE_B, game_dir, ent, float2, hidden)
    delta = BASE_B - BASE_A

    head, heap = walk_heap(ma)
    head_b, heap_b = walk_heap(mb)
    if (head, heap) != (head_b, heap_b):
        raise RuntimeError("the heap differs between the two bases")
    top = max(s + n for s, n, _ in heap) if heap else ma.prog_end
    lo = x68k_hle.BELOW_BASE
    sp_a, sp_b = ma.reg(x68k_hle.UC_M68K_REG_A7), mb.reg(x68k_hle.UC_M68K_REG_A7)
    if sp_b - sp_a != delta:
        raise RuntimeError("sp does not move with the base")
    sp = sp_a - BASE_A
    stack_lo = ma.r32(BASE_A + XC_STACK_LO) - BASE_A
    stack_hi = ma.r32(BASE_A + XC_STACK_HI) - BASE_A
    # The C stack below sp is dead (whatever the start-up's calls left there): zero in the
    # snapshot, at both bases, so it holds no stale pointers. The live frames (sp up) stay.
    mem_a = bytearray(ma.mu.mem_read(BASE_A + lo, top - lo))
    mem_b = bytearray(mb.mu.mem_read(BASE_B + lo, top - lo))
    for m_ in (mem_a, mem_b):
        m_[stack_lo - lo:sp - lo] = bytes(sp - stack_lo)
    mem_a, mem_b = bytes(mem_a), bytes(mem_b)
    words = [w + lo for w in find_pointers(mem_a, mem_b, delta)]
    # Everything outside the snapshot window (vectors, the fake MCDRV, FLOAT2, the free RAM up to
    # the RAM end) must be the same at both bases: nothing the program keeps lies outside it.
    ram = []
    for m, base in ((ma, BASE_A), (mb, BASE_B)):
        r = bytearray(m.mu.mem_read(0, x68k_hle.MEM_TOP))
        r[base + lo:base + top] = bytes(top - lo)
        ram.append(r)
    if ram[0] != ram[1]:
        at = next(i for i in range(len(ram[0])) if ram[0][i] != ram[1][i])
        raise RuntimeError("memory outside the snapshot window differs between the bases at $%X" % at)
    del ram

    # registers and sp at the resume point
    ra, rb = ma.regs(), mb.regs()
    pointer_regs, regs = [], {}
    for n in x68k_hle.REG_NAMES:
        d = (rb[n] - ra[n]) & 0xFFFFFFFF
        if d == delta:
            pointer_regs.append(n)
            regs[n] = x68k_hle.s32(ra[n] - BASE_A)
        elif d == 0:
            regs[n] = ra[n]
        else:
            raise RuntimeError("register %s differs between the bases by $%X" % (n, d))

    # memory.bin: base-0 [0, top), every pointer word made base-0. A word with a non-zero top
    # byte is a tagged address (XC malloc marks a free block's end with $FE): the 68000 uses
    # the low 24 bits, so those move and the tag stays (listed in pointer_tags).
    mem = bytearray(mem_a[-lo:])
    below = bytearray(mem_a[:-lo])
    tags = {}
    targets = {}
    for w in words:
        buf, at = (mem, w) if w >= 0 else (below, w - lo)
        v, = struct.unpack_from(">I", buf, at)
        tag, t = v >> 24, (v & 0xFFFFFF) - BASE_A
        if tag:
            tags[w] = tag
            struct.pack_into(">I", buf, at, tag << 24 | t & 0xFFFFFF)
        else:
            struct.pack_into(">I", buf, at, t & 0xFFFFFFFF)
        targets[w] = t

    layout = {
        "program": [0, ma.prog_end],
        "text": [0, meta["text"]], "data": [meta["text"], meta["data"]],
        "bss": [meta["text"] + meta["data"], meta["bss"]],
        "post_bss": [ma.prog_end, stack_lo - ma.prog_end],
        "stack_area": [stack_lo, stack_hi - stack_lo],
        "pre_heap": [stack_hi, head - stack_hi],
        "heap_head": [head, 16],
        "heap": [head + 16, top - head - 16],
        "psp": [x68k_hle.PSP_OFF, 0x100],
        "env": [x68k_hle.ENV_OFF, 4 + x68k_hle.ENV_SIZE],
        "cmdline": [x68k_hle.CMDLINE_OFF, 2],
        "memory_bin": [0, top],
        "below_base_bin": [lo, -lo],
        "ram_end": x68k_hle.RAM_END_OFF,
    }
    reg_outside = {}
    for n in pointer_regs:
        t = regs[n]
        if not 0 <= t <= top:
            reg_outside[n] = {"target": t, "in": _where(layout, t)}
    outside = []
    for w in words:
        t = targets[w]
        if not 0 <= t <= top:
            outside.append({"addr": w, "target": t, "in": _where(layout, t)})

    contents = {}
    for c in ma.dos_calls:
        if c["call"] == "_OPEN" and c.get("file") and c["file"] not in contents:
            with open(os.path.join(game_dir, c["file"]), "rb") as f:
                contents[c["file"]] = f.read()
    for name in hidden:                 # the import's copies of what the game unpacks in memory
        with open(os.path.join(game_dir, *name.split("/")), "rb") as f:
            contents["assets.tgz:" + name] = f.read()
    heap_out = []
    for s, n, used in heap:
        files = _files_in(bytes(mem[s + 12:s + n]), contents) if used else []
        heap_out.append({"start": s, "size": n, "used": used,
                         "file": files[0] if len(files) == 1 else None, "files": files})

    # what runs after the resume point: main's continuation, the title menu, the play loop, the
    # handlers the game has installed, and every code address held in data, bss, heap or stack
    def code_addr(t):
        return 0 <= t < meta["text"] and not XSP_TEXT[0] <= t < XSP_TEXT[1]
    roots = {RESUME + 2, TITLE, PLAY_LOOP}
    roots |= {i["handler"] for i in ma.interrupts if code_addr(i["handler"])}
    relocs = set(meta["relocs"])
    for w in words:
        if w >= meta["text"] or (w >= 0 and w not in relocs):
            if code_addr(targets[w]):
                roots.add(targets[w])
    code, fline = reachable_after_resume(image, meta, inv, sorted(roots))
    after = {
        "roots": len(roots), "instructions": len(code),
        "float_calls": [{"fn": "$%04X" % f, "name": x68k_names.FEFUNC.get(f, "?"), "sites": sites}
                        for f, sites in sorted(fline.items()) if 0xFE00 <= f < 0xFF00],
        "dos_calls": [{"fn": "$%04X" % f, "name": x68k_names.DOS.get(f, "?"), "sites": sites}
                      for f, sites in sorted(fline.items()) if f >= 0xFF00],
    }

    # the I/O state at the resume point: every register written, and text VRAM as runs
    io_final, seen_regs = [], set()
    for w in ma.io_writes:
        a = w["addr"]
        if not 0xE00000 <= a < 0xE80000 and (a, w["size"]) not in seen_regs:
            seen_regs.add((a, w["size"]))
    for a, n in sorted(seen_regs):
        off = a - x68k_hle.IO_LO
        io_final.append({"addr": a, "size": n, "value": int.from_bytes(ma.io[off:off + n], "big")})
    tvram, run_ = [], None
    for off in range(0, 0x80000):
        if ma.io_written[off]:
            v = ma.io[off]
            if run_ and run_["start"] + run_["size"] == 0xE00000 + off and run_["value"] == v:
                run_["size"] += 1
            else:
                run_ = {"start": 0xE00000 + off, "size": 1, "value": v}
                tvram.append(run_)

    # the logs at both bases, pointers base-0, must be equal; io_writes' pc aside (where Unicorn
    # gives the block's start, the blocks can split differently at the two bases)
    la, lb = _logs(ma), _logs(mb)
    for logs in (la, lb):
        logs["io_writes"] = [{k: v for k, v in w.items() if k != "pc"} for w in logs["io_writes"]]
    diff = [k for k in la if json.dumps(la[k], sort_keys=True) != json.dumps(lb[k], sort_keys=True)]

    snap = {
        "resume_pc": RESUME,
        "regs": regs, "pointer_regs": pointer_regs,
        "sp": sp,
        # the stand-in's CPU runs in supervisor mode throughout; the original's mode at the
        # resume point is the virtual one (_SUPER/_B_SUPER): sr as the original has it
        "sr": ma.reg(x68k_hle.UC_M68K_REG_SR) & (0xFFFF if ma.super else 0xDFFF),
        "supervisor": ma.super,
        "stack": [sp, stack_hi - sp],
        "layout": layout,
        "heap": heap_out,
        "pointers": [w for w in words if w >= 0],
        "pointers_below_base": [w for w in words if w < 0],
        "pointer_regs_outside": reg_outside,
        "pointer_tags": {str(w): t for w, t in sorted(tags.items())},
        "pointer_targets_outside": outside,
        "relocs_not_pointers": sorted(set(meta["relocs"]) - set(words)),
        "xsp_entries": {"$%X" % off: {"name": name, "conv": conv}
                        for off, (name, conv) in sorted(ent.items())},
        "xsp_calls": ma.xsp_calls, "iocs_calls": ma.iocs_calls, "dos_calls": ma.dos_calls,
        "mcdrv_calls": ma.mcdrv_calls, "float_calls": ma.float_calls,
        "io_writes": ma.io_writes, "interrupts": ma.interrupts,
        "io_final": io_final, "io_final_text_vram": tvram,
        "after_resume": after,
        "io_reads": ma.io_reads, "io_reads_unwritten": ma.io_reads_unwritten,
        "system_reads": ma.low_reads,
        "psp_reads": ma.psp_reads,
        "gvram_peak": getattr(ma, "gvram_peak", 0),
        "console": b"".join(ma.console).decode("cp932", "replace"),
        "system": {"float2": ma.float2, "float2_init_calls": ma.system_calls,
                   "clock": {"date": x68k_hle.CLOCK_DATE, "time": x68k_hle.CLOCK_TIME},
                   "mcdrv": {"vector": x68k_hle.MCDRV_ENTRY, "id": ma.mcdrv_id.hex()},
                   "ssp": x68k_hle.SSP_VALUE},
        "files_opened": sorted({c["file"] for c in ma.dos_calls
                                if c["call"] == "_OPEN" and c.get("file")}),
        "assets": hidden,
        "bases": [BASE_A, BASE_B],
    }
    return {"snapshot": snap, "memory": bytes(mem), "below_base": bytes(below),
            "mem_a": mem_a, "mem_b": mem_b, "mem_lo": lo, "delta": delta,
            "base_a": BASE_A, "base_b": BASE_B, "regs_a": ra, "regs_b": rb,
            "sp_a": sp_a, "sp_b": sp_b, "logs_equal": not diff, "logs_diff": diff}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--orig", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    game = os.path.join(a.orig, "disk", x68k_hle.GAME_DIR)
    res = run(a.orig, game)
    if not res["logs_equal"]:
        raise SystemExit("preinit: call logs differ between the two bases: %s" % res["logs_diff"])
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "snapshot.json"), "w") as f:
        json.dump(res["snapshot"], f, indent=1)
    with open(os.path.join(a.out, "memory.bin"), "wb") as f:
        f.write(res["memory"])
    with open(os.path.join(a.out, "below_base.bin"), "wb") as f:
        f.write(res["below_base"])
    s = res["snapshot"]
    print("preinit: resume $%X sp $%X (stack %d B), %d pointers (+%d below the base), %d heap blocks, "
          "%d DOS / %d IOCS / %d XSP / %d MCDRV calls, %d I/O writes; memory.bin %d B" % (
              s["resume_pc"], s["sp"], s["stack"][1], len(s["pointers"]), len(s["pointers_below_base"]),
              len(s["heap"]), len(s["dos_calls"]), len(s["iocs_calls"]), len(s["xsp_calls"]),
              len(s["mcdrv_calls"]), len(s["io_writes"]), len(res["memory"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
