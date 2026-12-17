#!/usr/bin/env python3
"""The shim's assembler equates, read from the sources (src/shim/shim.inc and the other
includes): `NAME EQU expr` with $hex, decimal, and expressions of names defined before it
(+ - * / & | << >>, parentheses), as tests/neo/lib.lua's lib.equates reads them for the Lua
checkers. One reader for the Python side: tools/neo_sprites.py and tools/framecheck.py take the
sprite numbers, the line limits and the text rows from shim.inc through it (review M7: no second
copy of them), and tests/tools/test_shim_map.py checks the port reserve's map with it.

read(path) -> {name: int}; read_all() -> every equate of src/shim/*.inc and *.asm in the order
boot.asm includes them (names it cannot evaluate, e.g. those of build/link/game.inc, left out).
"""
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SHIM = os.path.join(ROOT, "src", "shim")
SHIM_INC = os.path.join(SHIM, "shim.inc")
# boot.asm's include order (neogeo.inc, shim.inc, then the services)
ORDER = ("neogeo.inc", "shim.inc", "header.asm", "boot.asm", "resume.asm", "bios.asm", "title.asm",
         "dos.asm", "iocs.asm", "mcdrv.asm", "xsp.asm", "sprites.asm", "view.asm", "text.asm",
         "palette.asm", "sound.asm")

_EQU = re.compile(r"^(\w+)\s+EQU\s+([^;]*?)\s*(?:;.*)?$")
_SAFE = re.compile(r"^[\d\s+\-*/()&|<>]+$")


def evaluate(expr, known):
    """The value of an equate's expression, or None (a name not known, or not an expression)."""
    x = re.sub(r"\$([0-9A-Fa-f]+)", lambda m: str(int(m.group(1), 16)), expr)
    missing = []

    def name(m):
        w = m.group(0)
        if w not in known:
            missing.append(w)
            return w
        return str(known[w])
    x = re.sub(r"[A-Za-z_]\w*", name, x)
    if missing or not _SAFE.match(x):
        return None
    try:
        return int(eval(x.replace("/", "//"), {"__builtins__": {}}))   # digits and operators only
    except (SyntaxError, ZeroDivisionError, TypeError):
        return None


def read(path, known=None, where=None):
    """Equates of one file, added to `known` (a dict, returned). `where` (a dict) gets
    name -> (file, line) for each."""
    known = {} if known is None else known
    with open(path) as f:
        for i, line in enumerate(f, 1):
            m = _EQU.match(line.rstrip("\n"))
            if not m:
                continue
            v = evaluate(m.group(2), known)
            if v is not None:
                known[m.group(1)] = v
                if isinstance(where, dict):
                    where[m.group(1)] = (os.path.basename(path), i)
    return known


def read_all(where=None):
    known = {}
    for name in ORDER:
        read(os.path.join(SHIM, name), known, where)
    return known
