-- Autoplay for v1.10 in MAME x68000 (Plan 1 Task 7): plays one census scenario through the title
-- menus, the game, the name entry and the ending, and counts what happened. Every address is
-- tools/v110.py's (lib.G, and M.K / M.CONFIG / M.KAKUSHI below: tests/tools/test_census_report.py
-- keeps them equal); the evidence is in docs/notes/ram-census.md ("How the scenarios get there").
--
-- Module only (tests/x68k/ramcensus.lua loads it):
--   local AP = dofile(os.getenv("X68K_DIR") .. "/autoplay.lua")
--   local ap = AP.new{ plan = "muteki", verbose = true, on_event = function(name, frame, ap) end }
--   lib.on_frame(function(f) ap:step(f) end)
-- Plans (M.PLANS): each visit of the title menu runs the plan's next scripts of menu inputs; a
-- visit with no script left ends the plan (ap.finished = its frame).
--   muteki:     kakushi MUTEKI on, START; the blind bot plays both loops and the ending; the name
--               entry; the title.
--   deaths:     START without muteki: deaths and a game over, the name entry; CONTINUE, a second
--               game over and name entry; the title.
--   menus:      the attract demo first (the title left idle); then every kakushi item changed and
--               set back (SAVE DEMO.REP too), every CONFIGURE item changed and set back (SE TEST and
--               MUSIC TEST played, the score reset), CREDITS; START without muteki to a game over and
--               the name entry; the title.
--   impossible: kakushi MUTEKI on, CONFIGURE's GAME LEVEL to impossible, START; done 300 frames
--               after stage 1 is cleared.
-- Everything is reached by play: the menus are the game's own (kakushi opens on a pad: with
-- the SELECT option on, the default, SELECT is Up+Down, and Up+Down+Right reads as direction 6, $39E16),
-- and no game state is poked. The menu inputs are paced by the menu's own input polls (see POLLS).
-- The blind bot (coarse_census.lua's and pool_peak.lua's input): fire every 8 frames, a bomb every
-- 560, a left/right weave in 45-frame thirds. The name entry: A every 24 frames (12 letters, or out
-- at once when the score did not rank).
-- ap.state: "boot" | "title" | "play" | "demo" | "gameover" | "name"
-- ap.events: counts of M.EVENTS (stage_cleared_n: loop 1's stage n done, the stage word moving on;
-- loop2_stage_cleared_n the same in loop 2, the 7th when the ending starts; ending: the title after
-- the ending; level_impossible_played: stage 1 cleared at GAME LEVEL impossible; config_visited:
-- every CONFIGURE item written by CONFIGURE's code; kakushi_visited: every kakushi item written by
-- kakushi's code; name_entered: the title after a name entry that stored letters). The attract
-- demo's play counts nothing but demo_played.
-- ap.config_seen / ap.kakushi_seen: the items written by the menu's own code (frame of the first).
-- ap.error: set when a plan's precondition fails at a game's start (muteki, the level) or a menu input
-- is not taken (STALL).

local lib = dofile(os.getenv("X68K_DIR") .. "/lib.lua")
local G = lib.G
local M = {}
M.__index = M

M.EVENTS = {
  "stage_cleared_1", "stage_cleared_2", "stage_cleared_3", "stage_cleared_4", "stage_cleared_5",
  "stage_cleared_6", "stage_cleared_7",
  "loop2_stage_cleared_1", "loop2_stage_cleared_2", "loop2_stage_cleared_3", "loop2_stage_cleared_4",
  "loop2_stage_cleared_5", "loop2_stage_cleared_6", "loop2_stage_cleared_7",
  "ending", "player_died", "bomb_used", "game_over", "continue_taken", "name_entered",
  "config_visited", "level_impossible_played",
  "title", "game_started", "demo_played", "name_screen", "kakushi_visited", "credits_visited",
  "ending_reached",
}

-- tools/v110.py AUTOPLAY
M.K = {
  menu_flag = 0x82018, title_pc_lo = 0x2DB2, title_pc_hi = 0x2DBA,
  poll_pc_lo = 0x45E8, poll_pc_hi = 0x4654,
  play_pc_lo = 0x38B0, play_pc_hi = 0x38B8,
  demo = 0x4A0A4, demo_pc_lo = 0x4028, demo_pc_hi = 0x4032,
  game_level = 0x4A0F0, start_pc_lo = 0x3F60, start_pc_hi = 0x3F6C,
  continue_pc_lo = 0x3FBA, continue_pc_hi = 0x3FC6,
  bomb = 0x59390, bomb_pc_lo = 0x6960, bomb_pc_hi = 0x696A,
  phase = 0x59328, ending_pc_lo = 0xDE28, ending_pc_hi = 0xDE32, ending_phase = 0x300,
  score_table = 0x49FB4, score_table_end = 0x4A0A4,
  name_pc_lo = 0x199A, name_pc_hi = 0x19A6,
  str_grid = 0x3C3B0,
  str_configure = 0x3C4F0, str_kakushi = 0x3C684, str_credits = 0x3C5A0,
  config_lo = 0x238C, config_hi = 0x294A,
  kakushi_lo = 0x29B8, kakushi_hi = 0x2DAC,
}
-- tools/v110.py CONFIG_ITEMS, KAKUSHI_ITEMS
M.CONFIG = {
  level = 0x4A0F8, screen = 0x4A0FA, xsp_mode = 0x4A100, xsp_vertical = 0x4A112,
  stk_vertical = 0x4A114, swap = 0x4A10C, start_select = 0x4A10E,
  mute_se = 0x4A116, mute_bgm = 0x4A118, se_test = 0x4A0FC, music_test = 0x4A0FE,
  init_score = 0x4A0DC,
}
M.KAKUSHI = {
  vwait = 0x4A102, muteki = 0x4A104, stage = 0x4A0E0, td_speed = 0x4A106,
  jk_speed = 0x4A108, boss_only = 0x4A10A, debug = 0x4A110,
}
local K = M.K

-- Menu inputs are paced by the menu itself: the title, CONFIGURE, kakushi and CREDITS read
-- the SELECT option ($4A10E) once in each of their input helpers ($45E8, $461E) on every pass of their loop
-- (a "poll", K.poll_pc). A press holds its button for POLLS polls (and at least MIN_FRAMES frames),
-- then releases it for as long: the menus act on edges, a pass can take several frames (CONFIGURE
-- reprints every line each pass) and the floppy writes stop them for seconds.
local POLLS, MIN_FRAMES = 4, 3
local STALL = 3000                -- a step that has not completed after this many frames: ap.error

-- Menu scripts. A builder: b.cur is the title cursor (0 START .. 4 exit); b.steps the inputs.
local B = {}
B.__index = B
local function builder(cur) return setmetatable({ cur = cur, steps = { { op = "release", a = {} } } }, B) end
function B:at(op, a) self.steps[#self.steps + 1] = { op = op, a = a } end
function B:press(btn) self:at("press", btn) end
function B:wait(n) self:at("wait", n) end
function B:move(to)
  while self.cur < to do self:press("P1 Down") self.cur = self.cur + 1 end
  while self.cur > to do self:press("P1 Up") self.cur = self.cur - 1 end
end
function B:kakushi_open()
  self:move(1)                                       -- CONTINUE; SELECT moves it to CONFIGURE
  self:at("hold", { "P1 Up", "P1 Down", "P1 Right" })
  self:press("P1 A")
  self:at("release", { "P1 Up", "P1 Down", "P1 Right" })
  self.cur = 2
end
local S = {}
function S.kakushi_muteki(b)
  b:kakushi_open()
  b:press("P1 Down") b:press("P1 Right")             -- MUTEKI 0 -> 1
  b:press("P1 Up") b:press("P1 Up") b:press("P1 A")  -- up to VWAIT, up to exit, A
end
function S.kakushi_all(b)
  b:kakushi_open()
  b:press("P1 Right") b:press("P1 Left")             -- VWAIT 1 -> 2 -> 1 (the cursor stays on row 0)
  b:press("P1 Down") b:press("P1 Right") b:press("P1 Right")   -- MUTEKI on, off
  for _ = 1, 5 do                                    -- STAGE, loop, TD_SPEED, JK_SPEED, BOSS_ONLY
    b:press("P1 Down") b:press("P1 Right") b:press("P1 Left")  -- (BOSS_ONLY: either side toggles)
  end
  b:press("P1 Down") b:press("P1 Right") b:press("P1 Left")    -- DEBUG_MODE: 0, 1, 0
  b:press("P1 Down") b:press("P1 A")                 -- SAVE DEMO.REP (a floppy write)
  b:press("P1 Down") b:press("P1 A")                 -- exit
end
function S.configure_all(b)
  b:move(2) b:press("P1 A")
  b:press("P1 A") b:press("P1 A")                    -- GAME LEVEL impossible, normal
  b:press("P1 Down") for _ = 1, 3 do b:press("P1 Right") end   -- SCREEN 0 -> 1 -> 2 -> 0
  b:press("P1 Down") for _ = 1, 3 do b:press("P1 Right") end   -- XSP MODE 2 -> 3 -> 1 -> 2
  for _ = 1, 6 do                                    -- the XSP and stick rotations, the shot/bomb
    b:press("P1 Down") b:press("P1 A") b:press("P1 A")         -- swap, the SELECT option, MUTE SE,
  end                                                -- MUTE BGM: on and off
  b:press("P1 Down") b:press("P1 Right") b:press("P1 A")       -- SE TEST 1 played
  b:wait(60) b:press("P1 Left") b:press("P1 A")      -- and 0
  b:press("P1 Down") for _ = 1, 3 do b:press("P1 Right") end   -- MUSIC TEST 3
  b:press("P1 A") b:wait(240) b:press("P1 B")        -- played, faded out
  b:wait(60) for _ = 1, 3 do b:press("P1 Left") end  -- back to 0
  b:press("P1 Down") b:press("P1 A")                 -- the score reset (a floppy write)
  b:press("P1 Down") b:press("P1 A")                 -- exit
end
function S.configure_level(b)
  b:move(2) b:press("P1 A")
  b:press("P1 A")                                    -- GAME LEVEL impossible
  b:press("P1 Up") b:press("P1 A")                   -- up from the first row: exit
end
function S.credits(b) b:move(3) b:press("P1 A") b:wait(120) b:press("P1 A") end
function S.start(b) b:move(0) b:press("P1 A") end
function S.continue(b) b:move(1) b:press("P1 A") end
function S.idle(b) end                               -- the attract demo starts after 384 idle frames

M.PLANS = {
  muteki = { { "kakushi_muteki", "start" } },
  deaths = { { "start" }, { "continue" } },
  menus = { { "idle" }, { "kakushi_all", "configure_all", "credits", "start" } },
  impossible = { { "kakushi_muteki", "configure_level", "start" } },
}
M.MUTEKI = { muteki = true, impossible = true }      -- plans that turn kakushi MUTEKI on

function M.new(opts)
  local self = setmetatable({}, M)
  self.plan = opts.plan or "muteki"
  self.visits = assert(M.PLANS[self.plan], "unknown plan " .. tostring(self.plan))
  self.verbose = opts.verbose
  self.on_event = opts.on_event
  self.state = "boot"
  self.events = {}
  for _, k in ipairs(M.EVENTS) do self.events[k] = 0 end
  self.visit = 0
  self.config_seen, self.kakushi_seen = {}, {}
  self.name_chars = 0
  self.polls = 0
  self.prev = {}
  self.log = {}               -- {frame, text}: the menu inputs and the events, for the notes
  return self
end

function M:note(s)
  local f = lib.frame()
  self.log[#self.log + 1] = { f, s }
  if self.verbose then print(string.format("AP f=%d %s", f, s)) end
  if self.on_note then self.on_note(f, s) end
end

function M:count(name, info)
  self.events[name] = self.events[name] + 1
  self:note("event " .. name .. (info and (" " .. info) or ""))
  if self.on_event then self.on_event(name, lib.frame(), self) end
end

local function within(pc, lo, hi) return pc >= lo and pc <= hi end
local function all_seen(t, seen)
  for k in pairs(t) do if not seen[k] then return false end end
  return true
end

function M:title_entered()
  local f = lib.frame()
  self:count("title")
  if self.ending_at and not self.ending_done then self.ending_done = f self:count("ending") end
  if self.name_chars > 0 then self:count("name_entered", self.name_chars .. " writes") self.name_chars = 0 end
  if self.demo_at then self.demo_at = nil self:count("demo_played") end
  self.state = "title"
  self.title_at = f
  self.in_credits = false
  self.visit = self.visit + 1
  local scripts = self.visits[self.visit]
  self.steps, self.step_i = nil, 1
  if not scripts then
    if not self.finished then self.finished = f self:note("plan done") end
    return
  end
  local cur = lib.u16(K.menu_flag) ~= 0 and 1 or 0
  local b = builder(cur)
  for _, s in ipairs(scripts) do S[s](b) end
  self.steps = b.steps
  self:note(string.format("visit %d: %s (cursor %d)", self.visit, table.concat(scripts, ", "), cur))
end

function M:arm()
  -- every tap does nothing while ap.muted (the census reading memory for its dump)
  local function rtap(a, name, fn) lib.read_tap(a, name, function(...) if not self.muted then return fn(...) end end) end
  local function wtap(a, name, fn) lib.write_tap(a, name, function(...) if not self.muted then return fn(...) end end) end
  rtap(K.menu_flag, "ap_title", function(_, pc)
    if within(pc, K.title_pc_lo, K.title_pc_hi) then self.title_pending = true end
  end)
  rtap(M.CONFIG.start_select, "ap_poll", function(_, pc)
    if within(pc, K.poll_pc_lo, K.poll_pc_hi) then self.polls = self.polls + 1 end
  end)
  wtap(K.game_level, "ap_level", function(v, pc)
    if within(pc, K.start_pc_lo, K.start_pc_hi) then self.start_kind = "start"
    elseif within(pc, K.continue_pc_lo, K.continue_pc_hi) then self.start_kind = "continue" end
  end)
  wtap(K.demo, "ap_demo", function(v, pc)
    if v ~= 0 and within(pc, K.demo_pc_lo, K.demo_pc_hi) then self.start_kind = "demo" end
  end)
  wtap(G.game_over, "ap_game_over", function(v, pc)
    if v == 0 and within(pc, K.play_pc_lo, K.play_pc_hi) then
      self.play_pending = true
    elseif v ~= 0 and self.state == "play" then
      self.state = "gameover"
      self:count("game_over", string.format("stage=%X", lib.u16(G.stage)))
    end
  end)
  wtap(K.bomb, "ap_bomb", function(v, pc)
    if v == 1 and self.state == "play" and within(pc, K.bomb_pc_lo, K.bomb_pc_hi) then self:count("bomb_used") end
  end)
  wtap(K.phase, "ap_phase", function(v, pc)
    if v == K.ending_phase and within(pc, K.ending_pc_lo, K.ending_pc_hi) and self.state == "play" then
      self.ending_at = lib.frame()
      self:count("ending_reached")
      self:count("loop2_stage_cleared_7")
    end
  end)
  rtap(K.str_grid, "ap_grid", function()
    if self.state ~= "name" and self.state ~= "demo" then self.state = "name" self:count("name_screen") end
  end)
  rtap(K.str_credits, "ap_credits", function()
    if not self.in_credits then self.in_credits = true self:count("credits_visited") end
  end)
  local cpu = manager.machine.devices[":maincpu"]
  local mem, pcst = cpu.spaces["program"], cpu.state["PC"]
  local b = lib.base()
  self.taps = { mem:install_write_tap(b + K.score_table, b + K.score_table_end - 1, "ap_names", function()
    if not self.muted and within(pcst.value - b, K.name_pc_lo, K.name_pc_hi) then self.name_chars = self.name_chars + 1 end
  end) }
  for name, a in pairs(M.CONFIG) do
    wtap(a, "ap_cfg_" .. name, function(v, pc)
      if within(pc, K.config_lo, K.config_hi - 1) and not self.config_seen[name] then
        self.config_seen[name] = lib.frame()
        if all_seen(M.CONFIG, self.config_seen) then self:count("config_visited") end
      end
    end)
  end
  for name, a in pairs(M.KAKUSHI) do
    wtap(a, "ap_kak_" .. name, function(v, pc)
      if within(pc, K.kakushi_lo, K.kakushi_hi - 1) and not self.kakushi_seen[name] then
        self.kakushi_seen[name] = lib.frame()
        if all_seen(M.KAKUSHI, self.kakushi_seen) then self:count("kakushi_visited") end
      end
    end)
  end
end

local HELD = { "P1 Up", "P1 Down", "P1 Left", "P1 Right" }
function M:release_all() for _, k in ipairs(HELD) do lib.release(k) end end

function M:play_started()
  local f = lib.frame()
  self.play_pending = false
  self.prev = {}
  if self.start_kind == "demo" or lib.u16(K.demo) ~= 0 then
    self.state, self.demo_at = "demo", f
    self:note("the attract demo plays")
  else
    self.state, self.play_start = "play", f
    if self.start_kind == "continue" then self:count("continue_taken") else self:count("game_started") end
    local mut = lib.u16(G.muteki)
    if M.MUTEKI[self.plan] and mut == 0 then self.error = "kakushi MUTEKI is not on at the game's start" end
    if not M.MUTEKI[self.plan] and mut ~= 0 then self.error = "MUTEKI is on in a plan without it" end
    if self.plan == "impossible" and lib.u16(K.game_level) & 1 == 0 then self.error = "GAME LEVEL is not impossible" end
    self:note(string.format("play: %s, stage word %X, muteki %d, level %d", tostring(self.start_kind),
      lib.u16(G.stage), mut, lib.u16(K.game_level)))
  end
  self.start_kind = nil
end

function M:watch()
  local p = self.prev
  local w = lib.u16(G.stage)
  local s = w & 0x1F
  if p.s and s ~= p.s then
    if p.s >= 1 and p.s <= 7 and (s == p.s + 1 or (p.s == 7 and (s == 8 or s == 0x11))) then
      self:count("stage_cleared_" .. p.s, string.format("word %X", w))
      if p.s == 1 and w & 0x20 ~= 0 then
        self:count("level_impossible_played")
        self.impossible_at = lib.frame()
      end
    elseif p.s >= 0x11 and p.s <= 0x16 and s == p.s + 1 then
      self:count("loop2_stage_cleared_" .. (p.s - 0x10), string.format("word %X", w))
    end
  end
  local death = lib.u16(G.death_timer)
  if p.death == 0 and death ~= 0 then self:count("player_died", string.format("lives=%d", lib.u16(G.lives))) end
  p.s, p.death = s, death
end

local DIRS = { "P1 Left", "P1 Right" }
function M:blind(f)
  local t = f - self.play_start
  if t % 8 == 0 then lib.press("P1 A", 4) end
  if t % 560 == 300 then lib.press("P1 B", 6) end
  local d = (t // 45) % 3
  for i, n in ipairs(DIRS) do if d == i then lib.hold(n) else lib.release(n) end end
end

-- One frame of the visit's menu inputs (see POLLS).
function M:menu_step(f)
  local st = self.steps[self.step_i]
  if not st then return end
  if not st.started then
    st.started, st.f0, st.p0 = f, f, self.polls
    if st.op == "press" then lib.hold(st.a)
    elseif st.op == "hold" then for _, k in ipairs(st.a) do lib.hold(k) end
    elseif st.op == "release" then for _, k in ipairs(st.a) do lib.release(k) end end
  end
  local settled = self.polls - st.p0 >= POLLS and f - st.f0 >= MIN_FRAMES
  local done = false
  if st.op == "wait" then done = f - st.f0 >= st.a
  elseif st.op == "press" then
    if not st.up and settled then
      lib.release(st.a)
      st.up, st.f0, st.p0 = true, f, self.polls
    elseif st.up and settled then done = true end
  else done = settled end
  if done then
    self.step_i = self.step_i + 1
  elseif f - st.started > STALL then
    self.error = string.format("menu input %d (%s %s) not taken in %d frames", self.step_i, st.op,
      type(st.a) == "table" and table.concat(st.a, "+") or tostring(st.a), STALL)
  end
end

function M:step(f)
  if not lib.base() then
    if f % 10 == 0 then lib.try_program(lib.BASE) end
    if not lib.base() then return end
    self:note(string.format("program at %06X", lib.base()))
    self:arm()
  end
  if self.title_pending then
    self.title_pending = false
    self:release_all()
    self:title_entered()
  end
  if self.play_pending then self:play_started() end
  if self.state == "play" then
    self:watch()
    self:blind(f)
    if self.plan == "impossible" and self.impossible_at and f - self.impossible_at >= 300 and not self.finished then
      self.finished = f
      self:note("plan done")
    end
  elseif self.state == "title" and self.steps then
    self:menu_step(f)
  elseif self.state == "name" then
    self:release_all()
    self.name_at = self.name_at or f
    if (f - self.name_at) % 24 == 0 then lib.press("P1 A", 5) end
  else
    self:release_all()
  end
  if self.state ~= "name" then self.name_at = nil end
end

function M:done() return self.finished ~= nil end

function M:summary()
  local parts = { string.format("plan=%s state=%s f=%d visit=%d", self.plan, self.state, lib.frame(), self.visit) }
  for _, k in ipairs(M.EVENTS) do
    if self.events[k] > 0 then parts[#parts + 1] = string.format("%s=%d", k, self.events[k]) end
  end
  if lib.base() then
    parts[#parts + 1] = string.format("stage=%X lives=%d muteki=%d", lib.u16(G.stage), lib.u16(G.lives),
      lib.u16(G.muteki))
  end
  return table.concat(parts, " ")
end

return M
