-- Sound recorder (v1.10 Plan 4 Task 2, driven by tools/record_sound.py; MAME's -wavwrite holds the
-- audio). The title (autoplay.lua's menu inputs, paced by the menus' own polls) -> CONFIGURE (Down
-- Down A) -> SE TEST (Down x9, REC_MODE=effects) or MUSIC TEST (Down x10, REC_MODE=tunes): the
-- triggers Task 1's probe used (tests/x68k/snd_probe.lua, docs/notes/v110-sound.md "Recon"), then
-- the plan. It logs, one event per line, "<emulated s> <kind> ...":
--   base <hex> frame <n>                  the program was found (the taps on the game go in)
--   t0 frame <n>                          the test's row is reached (the menu inputs are done)
--   action <a> frame <n>                  a plan action was taken
--   mcdrv <fn> <site> <a0> <d1>           MCDRV's trap #4 handler read its dispatch table for fn
--                                         (handler + $10 + fn x 4); site: the trap's address (the
--                                         exception frame's PC - 2), a game offset or abs:<hex>
--   iocs <fn> <site> <a1> <d1> <d2>       the IOCS dispatcher stored an ADPCM call ($60-$67) in $A0E
--   se <cue>                              se_play stored the cue's priority (its _ADPCMOUT follows)
--   opm <reg> <val>                       an OPM write to register $08 (key on/off), $10-$12 (timers)
--                                         or $14 (the first TIMER_ACKS after a timer value: MCDRV
--                                         acknowledges Timer A there, each tick)
--   msm <addr> <val>                      a write to the MSM6258 ($E92001/$E92003; REC_MODE=tunes only)
--   tap <name> <count>                    at the end (Q): how often each tap's callback logged
-- Taps go in from the first frame on: MAME 0.289 drops those installed before the machine boots,
-- and cpu.state's stack pointer is "SP" (no "A7").
-- REC_MODE=boot ends the run once the program is found (tools/record_sound.py's SRAM run).
-- Env: REC_LOG (the log file), REC_MODE, REC_SITES (the game's addresses, from tools/v110.py:
-- play_trap, adpcmout, se_priority, se_prio_store, se_test, music_test), REC_PLAN =
-- "sec:action,..." with times in seconds after t0; actions tNN (music_test = NN hex, then A:
-- bgm_stop + bgm_play), pNN (se_test = NN hex, then A: se_clear + se_play), Q (the tap counts,
-- close the log, RESULT PASS).
local lib = dofile(os.getenv("X68K_DIR") .. "/lib.lua")
local m = manager.machine
local cpu = m.devices[":maincpu"]
local mem = cpu.spaces["program"]
local mode = os.getenv("REC_MODE")
if mode ~= "tunes" and mode ~= "effects" and mode ~= "boot" then
  error("REC_MODE must be tunes, effects or boot")
end
local log = assert(io.open(assert(os.getenv("REC_LOG"), "REC_LOG missing"), "w"))
local function now() return m.time:as_double() end
local function emit(fmt, ...) log:write(string.format("%.9f " .. fmt .. "\n", now(), ...)) end

if mode == "boot" then
  -- v1.10 Plan 2 Task 7 (the lock-step's SRAM run): v1.10's program at lib.BASE ends the run
  lib.on_frame(function(f)
    if not lib.base() and lib.try_program(lib.BASE) then
      emit("base %06X frame %d", lib.base(), f)
      log:close()
      lib.pass()
    end
  end)
  return
end

local AP = dofile(os.getenv("X68K_DIR") .. "/autoplay.lua")
AP.PLANS.rec_none = {}                   -- no menu script of autoplay's own: the title, then ours
local ap = AP.new { plan = "rec_none" }

local S = {}
for k, v in (assert(os.getenv("REC_SITES"), "REC_SITES missing")):gmatch("(%w[%w_]*)=(%x+)") do
  S[k] = tonumber(v, 16)
end
for _, k in ipairs({ "play_trap", "adpcmout", "se_priority", "se_prio_store", "se_test", "music_test" }) do
  assert(S[k], "REC_SITES lacks " .. k)
end

local plan = {}
for item in (os.getenv("REC_PLAN") or ""):gmatch("[^,]+") do
  local t, a = item:match("^([%d%.]+):(%w+)$")
  assert(t, "bad REC_PLAN item " .. item)
  plan[#plan + 1] = { t = tonumber(t), a = a }
end

local BSS_END = 0x92C0A                  -- the image's end (tools/v110.py BSS_END): game_off's bound
local PRESS_FRAMES = 10                  -- A held this long (CONFIGURE acts on its edge)
local TIMER_ACKS = 12                    -- $14 writes logged after a timer value written
local ROWS = (mode == "tunes") and 10 or 9   -- CONFIGURE's MUSIC TEST row, SE TEST row

local taps, count = {}, {}               -- the taps kept from the garbage collector; their counts
local function bump(k) count[k] = (count[k] or 0) + 1 end
local function rtap(lo, hi, name, fn) taps[#taps + 1] = mem:install_read_tap(lo, hi, name, fn) end
local function wtap(lo, hi, name, fn) taps[#taps + 1] = mem:install_write_tap(lo, hi, name, fn) end
local function reg(n) return cpu.state[n].value end
local function game_off(a)               -- an absolute address -> "XXXX" in the game, or "abs:XXXXXX"
  local b = lib.base()
  if b and a >= b and a < b + BSS_END then return string.format("%X", a - b) end
  return string.format("abs:%06X", a)
end

-- MCDRV (vector $90) and the IOCS (vector $BC): their handlers, watched each frame
local mcdrv_h, iocs_h
local function watch()
  local mh = mem:read_u32(0x90) & 0xFFFFFF
  if mh ~= mcdrv_h then
    mcdrv_h = mh
    local h = mh                         -- each tap's own handler (its closure keeps it)
    if h >= 0x2000 and mem:read_u32(h - 12) == 0x2D4D4344 then       -- "-MCD"(RV0-)
      rtap(h + 0x10, h + 0x10 + 0xFF, "rec_mcdrv", function(o)
        local pc = reg("PC") & 0xFFFFFF
        local i = o - (h + 0x10)
        if pc < h + 4 or pc > h + 8 or i % 4 ~= 0 then return end    -- the long's first word
        bump("mcdrv")
        local site = (mem:read_u32(reg("SP") + 2) - 2) & 0xFFFFFF
        emit("mcdrv %02X %s %08X %08X", i // 4, game_off(site), reg("A0"), reg("D1"))
      end)
    end
  end
  local ih = mem:read_u32(0xBC) & 0xFFFFFF
  if ih ~= iocs_h then
    iocs_h = ih
    local h = ih
    wtap(0xA0E, 0xA0F, "rec_iocs", function(o, d)
      local pc = reg("PC") & 0xFFFFFF
      if pc < h or pc > h + 0x30 then return end
      local fn = d & 0xFF
      if fn >= 0x60 and fn <= 0x67 then                              -- a0 pushed, then SR and PC
        bump("iocs")
        local site = (mem:read_u32(reg("SP") + 6) - 2) & 0xFFFFFF
        emit("iocs %02X %s %08X %08X %08X", fn, game_off(site), reg("A1"), reg("D1"), reg("D2"))
      end
    end)
  end
end

-- the game (once found) and the sound chips
local function arm()
  local b = lib.base()
  wtap(b + S.se_priority, b + S.se_priority + 1, "rec_se", function()
    local pc = (reg("PC") & 0xFFFFFF) - b
    if pc >= S.se_prio_store and pc <= S.se_prio_store + 10 then
      bump("se")
      emit("se %02X", (reg("D3") >> 4) & 0xFF)
    end
  end)
  -- OPM (YM2151): register number at $E90001, data at $E90003 (byte writes)
  -- (and the first TIMER_ACKS writes of $14, the timers' control, after each timer value written:
  -- MCDRV's Timer A interrupt acknowledges in it, so they give the tick grid)
  local r, acks = 0, 0
  wtap(0xE90000, 0xE90003, "rec_opm", function(o, d)
    if o <= 0xE90001 then r = d & 0xFF
    elseif r == 0x08 or (r >= 0x10 and r <= 0x12) or (r == 0x14 and acks > 0) then
      bump("opm")
      emit("opm %02X %02X", r, d & 0xFF)
      if r == 0x14 then acks = acks - 1 elseif r ~= 0x08 then acks = TIMER_ACKS end
    end
  end)
  if mode == "tunes" then
    wtap(0xE92000, 0xE92003, "rec_msm", function(o, d)
      bump("msm")
      emit("msm %06X %04X", o, d & 0xFFFF)
    end)
  end
end

-- the title -> CONFIGURE -> the test's row (autoplay's poll-paced steps), then op t0
local function nav_steps(cur)
  local s = { { op = "release", a = {} } }
  local function press(btn) s[#s + 1] = { op = "press", a = btn } end
  while cur < 2 do press("P1 Down") cur = cur + 1 end
  while cur > 2 do press("P1 Up") cur = cur - 1 end
  press("P1 A")
  for _ = 1, ROWS do press("P1 Down") end
  s[#s + 1] = { op = "t0" }
  return s
end

local armed, injected, t0, next_i = false, false, nil, 1
lib.on_frame(function(f)
  watch()
  ap:step(f)
  if not armed and lib.base() then
    armed = true
    local ok, err = pcall(arm)
    if not ok then return lib.fail("arm: " .. tostring(err)) end
    emit("base %06X frame %d", lib.base(), f)
  end
  if ap.error then return lib.fail(ap.error) end
  if not injected then
    if ap:done() and ap.state == "title" then
      injected = true
      ap.steps, ap.step_i = nav_steps(lib.u16(AP.K.menu_flag) ~= 0 and 1 or 0), 1
    end
    return
  end
  if not ap.steps then return lib.fail("the title was entered again") end
  if not t0 then
    local st = ap.steps[ap.step_i]
    if st and st.op == "t0" then t0 = now() emit("t0 frame %d", f) end
    return
  end
  local p = plan[next_i]
  if not p or now() - t0 < p.t then return end
  next_i = next_i + 1
  emit("action %s frame %d", p.a, f)
  local kind, num = p.a:sub(1, 1), tonumber(p.a:sub(2), 16)
  if kind == "t" and mode == "tunes" then lib.w16(S.music_test, num) lib.press("P1 A", PRESS_FRAMES)
  elseif kind == "p" and mode == "effects" then lib.w16(S.se_test, num) lib.press("P1 A", PRESS_FRAMES)
  elseif p.a == "Q" then
    local names = {}
    for k in pairs(count) do names[#names + 1] = k end
    table.sort(names)
    for _, k in ipairs(names) do emit("tap %s %d", k, count[k]) end
    log:close()
    lib.pass()
  else lib.fail("unknown action " .. p.a .. " in mode " .. mode) end
end)
