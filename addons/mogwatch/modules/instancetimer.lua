-- MogWatch addon: Instance timer (1.11.0). Time left in Dynamis, Sortie, Odyssey and Ambuscade.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- The app shows a big countdown of the time left in an instance. It comes
-- first from the game's own on-screen timer: the packet (0x075) that starts,
-- changes or ends it carries when it started and how long it runs, so this
-- shows the same time the game does, extensions included (Dynamis -
-- Divergence statues, Odyssey...). Where the game shows no timer (e.g.
-- regular Dynamis), the game's own time messages in the chat log set it:
--
--   You will be expelled from Dynamis in 10 minutes.
--   Your stay in Dynamis has been extended by 20 minutes.
--   Time remaining: 30 minutes (Earth time).
--   The time limit for this battle is 30 minutes.
--
-- Each one sets the clock (an "extended by" adds to it); between messages it
-- counts down on its own. While the game's timer is up, messages don't
-- change it. A zone change ends it. Players' chat is never
-- read. It only reads; nothing is sent to the game or printed in it.

instance_timer = {}

local KINDS = {}
for _, z in ipairs({ 39, 40, 41, 42, 134, 135, 185, 186, 187, 188, 294, 295, 296, 297 }) do KINDS[z] = 'Dynamis' end
for _, z in ipairs({ 133, 189, 275 }) do KINDS[z] = 'Sortie' end
for _, z in ipairs({ 279, 298 }) do KINDS[z] = 'Odyssey' end

local KEEP_ENDED = 30       -- seconds 0:00 stays up after time runs out
local ends_at, kind, seq = nil, nil, 0
local from_game = false     -- true while the game's own timer (0x075) sets the clock
local VANA_EPOCH = 1009810800   -- the game's timestamps count from 2001-12-31 15:00 UTC
local frozen, frozen_sig = nil, nil

-- Players' chat (say, shout, tells, party, linkshells, unity...): never read.
local function players_chat(mode)
    return (mode >= 1 and mode <= 15) or (mode >= 211 and mode <= 222) or mode == 135
end

local function seconds_in(text)
    local n, unit = text:match('(%d+)%s*(minutes?)')
    if not n then n, unit = text:match('(%d+)%s*(seconds?)') end
    if not n then return nil end
    n = tonumber(n)
    return unit:sub(1, 1) == 'm' and n * 60 or n
end

-- What a line means for the clock: ('set', seconds), ('add', seconds), or
-- nil. In the instance zones above, any "N minutes left/remaining" counts;
-- anywhere else (Ambuscade is in several zones) only the game's own
-- wording: time remaining, time left, time limit, expelled.
function instance_timer.read(text, zone_id)
    if type(text) ~= 'string' then return nil end
    local low = text:gsub('\30.', ''):gsub('\31.', ''):gsub('[\127-\255]', ' '):lower()
    local secs = seconds_in(low)
    if not secs or low:find('record', 1, true) then return nil end     -- not timed Records of Eminence
    if low:find('extended by', 1, true) then return 'add', secs end
    if low:find('time remaining', 1, true) or low:find('time left', 1, true)
        or low:find('time limit', 1, true) or low:find('expelled', 1, true) then
        return 'set', secs
    end
    if KINDS[zone_id] and (low:find('remaining', 1, true) or low:find('left', 1, true)) then
        return 'set', secs
    end
    return nil
end

local function zone_id()
    local ok, info = pcall(windower.ffxi.get_info)
    return ok and type(info) == 'table' and info.zone or nil
end

local function set_kind(zid)
    local ok, z = pcall(function() return res and res.zones and res.zones[zid] end)
    kind = KINDS[zid] or (ok and z and z.en) or 'Time left'
end

-- The game's timer packet: started at `start` (game time) for `dur` seconds;
-- `on` false when the packet ends the timer. Returns true when it set it.
-- The start is checked: if it gives a time left that can't be right (the
-- PC's clock is off, or the start isn't what we think), the timer counts
-- its full length from now, as the game does when it first shows it.
function instance_timer.game_timer(on, start, dur, zid, now)
    now = now or os.time()
    if not on then
        if from_game then ends_at, from_game, frozen, frozen_sig = nil, false, nil, nil; seq = seq + 1 end
        return false
    end
    if type(dur) ~= 'number' or dur <= 0 or dur > 6 * 3600 then return false end
    local left = (type(start) == 'number' and start > 0) and (start + dur) - (now - VANA_EPOCH) or nil
    if not left or left < 0 or left > dur + 60 then left = dur end
    ends_at, from_game = now + left, true
    set_kind(zid)
    seq = seq + 1
    return true
end

function instance_timer.feed(text, zid, now)
    if from_game then return false end      -- the game's own timer wins
    local what, secs = instance_timer.read(text, zid)
    if not what then return false end
    now = now or os.time()
    if what == 'add' then
        if not ends_at then return false end
        ends_at = math.max(ends_at, now) + secs
    else
        ends_at = now + secs
    end
    set_kind(zid)
    seq = seq + 1
    return true
end

-- For the status frame: { l = seconds left, k = 'Dynamis', s = n } or nil.
function instance_timer.frame(now)
    if not ends_at then return nil end
    now = now or os.time()
    local left = ends_at - now
    if left < -KEEP_ENDED then
        ends_at, frozen, frozen_sig = nil, nil, nil
        return nil
    end
    left = math.max(left, 0)
    local sig = left .. '|' .. seq
    if sig ~= frozen_sig then
        frozen_sig = sig
        frozen = protocol_freeze({ l = left, k = kind, s = seq, g = from_game and 1 or nil })
    end
    return frozen
end

function instance_timer.clear()
    ends_at, kind, frozen, frozen_sig, from_game = nil, nil, nil, nil, false
end

-- 0x075: the game's on-screen timer. Bytes (1-based, as data:byte):
-- 5-8 designation (0 = remove the timer), 9-12 start (game time),
-- 13-16 duration in seconds, 37 type (bit 1 = a timer; bit 2 = progress
-- bars only, which leave the clock alone).
windower.register_event('incoming chunk', function(id, data)
    if id ~= 0x075 or type(data) ~= 'string' or #data < 37 then return end
    pcall(function()
        local function u32(at) local a, b, c, d = data:byte(at, at + 3); return a + b * 256 + c * 65536 + d * 16777216 end
        local designation = u32(5)
        local start, dur = u32(9), u32(13)
        if designation == 0 then
            instance_timer.game_timer(false)                -- the game took its timer down
        elseif data:byte(37) % 2 == 1 then                  -- a timer (not just Odyssey's progress bars)
            instance_timer.game_timer(true, start, dur, zone_id())
        end
    end)
end)

windower.register_event('incoming text', function(original, _modified, mode)
    if type(mode) ~= 'number' or players_chat(mode) then return end
    pcall(instance_timer.feed, original, zone_id())
end)
windower.register_event('zone change', function() instance_timer.clear() end)

end }
