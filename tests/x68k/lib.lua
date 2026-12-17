-- Helpers for scripts running the original game in MAME x68000.
-- Env: SZ2_SIG (hex of the first 64 text bytes, '??' = masked), X68K_FRAMES, X68K_SNAP_DIR.
-- Loaded once per MAME run: a second dofile returns the same table (one frame counter,
-- one frame_done hook), so a script and a module it loads (autoplay.lua) can share it.
if X68K_LIB then return X68K_LIB end
local lib = {}

-- Where Human68k loads v1.10's SZ2.X in MAME x68000 (absolute): tools/v110.py's BASE.
lib.BASE = 0x065AE0

-- Game-relative offsets (base-0 image offsets; add lib.base()) of v1.10's globals: tools/v110.py's G,
-- name for name (tests/tools/test_v110.py); evidence in docs/notes/v110-recon.md "The globals".
-- All words unless noted.
lib.G = {
  game_over     = 0x4A0C4, -- set 1 when out of lives; cleared at play-loop entry
  kakushi_stage = 0x4A0E0, -- kakushi STAGE (low nibble) and loop (>> 4); the CONTINUE block's stage
  game          = 0x4A0EA, -- the current game's 14-byte block (the stage at +4)
  stage         = 0x4A0EE, -- low nibble the stage (1-7), bit 4 the second loop
  muteki        = 0x4A104, -- non-zero skips the player hit test
  boss_only     = 0x4A10A, -- kakushi BOSS_ONLY
  debug         = 0x4A110, -- kakushi DEBUG_MODE
  player_x      = 0x4CC9E,
  player_y      = 0x4CCA0,
  free_stack    = 0x4CD1E, -- the free-slot pointer stack (383 longs)
  list_head     = 0x4D33C, -- long: the active object list's head (+$1E next, +$24 handler)
  pool          = 0x4D39E, -- the object pool, 383 slots x $80
  list_tail     = 0x5931E, -- long: the active object list's tail
  free_count    = 0x59322, -- free slots
  death_timer   = 0x59398, -- 0 alive; 1 on the hit, counts up; respawn at $50, game over at $68
  invuln        = 0x5939A, -- $100 frames at (re)spawn
  lives         = 0x5939C, -- spare ships, 2 at start
  replay        = 0x61FFC, -- the input recorder's buffer ($61FFC-$81FFB)
  str_start     = 0x3C793, -- the title menu's "START" (data), read when the menu is drawn
}

-- The fire routine and the player's shot array: tools/v110.py's FIRE, name for name
-- (tests/tools/test_v110.py; docs/notes/v110-gate.md "The player's shots").
lib.FIRE = {
  routine     = 0x6470,  -- the fire routine (once a play frame)
  routine_end = 0x6BA6,  -- the next function
  buttons     = 0x9049A, -- this frame's buttons: the routine's first read (at $6478)
  exit_store  = 0x6768,  -- move.w d3,shots_free: its last store
  shots       = 0x4BD1E, -- the shot array, 30 entries x $80 (y = 0: free)
  shots_last  = 0x4CB9E, -- its last entry
  shots_free  = 0x9048C, -- the entries free
  obj_free    = 0x410E,  -- FREE, the pool's free routine
  read_ret    = 0x105A,  -- the fire read's return address, read_depth bytes above strig's
  read_depth  = 16,
  burst       = 0x90496, -- the burst's step counter (-1 idle)
  queue       = 0x90498, -- the presses queued
  burst_steps = 12,      -- a burst's steps (counter 0-11)
}
lib.SHOT_SLOTS = 30

local machine = manager.machine
local cpu = machine.devices[":maincpu"]
local mem = cpu.spaces["program"]
local frame = 0
local handlers = {}
local timers = {}      -- {at=frame, fn=fn}
local base = nil

lib.frame = function() return frame end

local function sig_bytes()
  local hex = os.getenv("SZ2_SIG")
  assert(hex and #hex == 128, "SZ2_SIG missing")
  local t = {}
  for i = 1, 64 do
    local h = hex:sub(2 * i - 1, 2 * i)
    t[i] = (h ~= "??") and tonumber(h, 16) or false
  end
  return t
end

-- The game text at lib.BASE, else the first place a scan of RAM finds it; returns the base address
-- or nil (cached once found). Before the program is loaded the scan can match a disk buffer holding
-- SZ2.X's first sector (v1.10's $0151B6): scripts that know the program is loaded take lib.BASE.
function lib.find_program(force)
  if base and not force then return base end
  if force then base = nil end
  if lib.try_program(lib.BASE) then return base end
  local sig = sig_bytes()
  local first
  for i = 1, 64 do if sig[i] then first = i break end end
  for a = 0x6800, 0xBFFFC0, 2 do
    local ok = true
    -- cheap reject on the first unmasked byte
    if mem:read_u8(a + first - 1) ~= sig[first] then ok = false end
    if ok then
      for i = 1, 64 do
        if sig[i] and mem:read_u8(a + i - 1) ~= sig[i] then ok = false break end
      end
    end
    if ok then base = a return a end
  end
  return nil
end

-- Check for the game text at one address (cheap); sets the base when it matches.
function lib.try_program(addr)
  local sig = sig_bytes()
  for i = 1, 64 do
    if sig[i] and mem:read_u8(addr + i - 1) ~= sig[i] then return nil end
  end
  base = addr
  return addr
end

function lib.base() return base end
function lib.u8(off)  assert(base, "program not located") return mem:read_u8(base + off) end
function lib.u16(off) assert(base, "program not located") return mem:read_u16(base + off) end
function lib.u32(off) assert(base, "program not located") return mem:read_u32(base + off) end
function lib.w16(off, v) assert(base, "program not located") mem:write_u16(base + off, v) end

-- Memory taps on game-relative words. fn(value, pc) gets the written/read word and the
-- game-relative pc (pc is the cpu PC when the access happens, i.e. just past the opcode);
-- a write tap may return a value to replace the one written. Handles are kept here so
-- they are not garbage-collected (which would remove the tap).
local taps = {}
local function tap(kind, off, name, fn)
  assert(base, "program not located")
  local a = base + off
  local install = (kind == "w") and mem.install_write_tap or mem.install_read_tap
  taps[#taps + 1] = install(mem, a, a + 1, name, function(o, d, m)
    local pc = cpu.state["PC"].value - base
    return fn(d, pc, m)
  end)
end
function lib.write_tap(off, name, fn) tap("w", off, name, fn) end
function lib.read_tap(off, name, fn) tap("r", off, name, fn) end

local function joy(name)
  for tag, port in pairs(machine.ioport.ports) do
    if tag:find("joy1") then
      local f = port.fields[name]
      if f then return f end
    end
  end
  error("no joystick field " .. name)
end
function lib.field(name) return joy(name) end

function lib.hold(field)    if type(field) == "string" then field = joy(field) end field:set_value(1) end
function lib.release(field) if type(field) == "string" then field = joy(field) end field:set_value(0) end
function lib.press(field, frames)
  if type(field) == "string" then field = joy(field) end
  field:set_value(1)
  timers[#timers + 1] = { at = frame + (frames or 4), fn = function() field:set_value(0) end }
end

function lib.on_frame(fn) handlers[#handlers + 1] = fn end

-- Fraction of non-black pixels in the field, excluding the left drive-LED strip.
function lib.nonblack_fraction()
  local scr = machine.screens[":screen"]
  local w, h = scr.width, scr.height
  local px = scr:pixels()
  local x0 = 16
  local n, tot = 0, 0
  for y = 0, h - 1, 2 do
    local row = y * w * 4
    for x = x0, w - 1, 2 do
      local o = row + x * 4 + 1
      local b, g, r = px:byte(o, o + 2)
      tot = tot + 1
      if (b | g | r) ~= 0 then n = n + 1 end
    end
  end
  return n / tot
end

function lib.snapshot() machine.video:snapshot() end

function lib.pass()
  print("RESULT PASS")
  machine:exit()
end
function lib.fail(msg)
  print("RESULT FAIL " .. tostring(msg))
  machine:exit()
end

emu.register_frame_done(function()
  frame = frame + 1
  for i = #timers, 1, -1 do
    if frame >= timers[i].at then local t = table.remove(timers, i) t.fn() end
  end
  for _, h in ipairs(handlers) do h(frame) end
  local maxf = tonumber(os.getenv("X68K_FRAMES") or "0")
  if maxf > 0 and frame > maxf + 600 then lib.fail("frame budget exceeded") end
end)

X68K_LIB = lib
return lib
