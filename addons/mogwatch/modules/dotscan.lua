-- MogWatch addon: Map dots, read a few entities at a time (1.9.1).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- Until 1.9.0 the map dots came from one get_mob_array() call every 0.4 s.
-- That call copies every entity in the zone out of game memory in one go,
-- on the game's own thread, so in a crowded town or on a slower PC it held
-- the game up for 40 ms or more each time (reported by Shiva.Paulu on FFXIAH).
--
-- Now the entity list is read a slice at a time: each frame reads entities
-- by index until a small time budget is used up, then carries on from there
-- next frame. No frame does more than about a millisecond and a half of
-- this, however crowded the zone. On top of that:
--   * each index keeps one small table that is updated in place, so the
--     reading makes almost no garbage for Lua to clean up later;
--   * an index that was well out of range last time is read only every
--     fourth pass (someone that far away can't reach the edge of the map's
--     range between two reads), an empty or hidden one every third pass,
--     an NPC or object (they don't walk about) every fifth, and another
--     player or a mob more than 60 y away every other pass, so a big zone
--     costs less (1.12.2: each read makes a new table in Windower, and all
--     those tables kept Lua's garbage collector busy enough to make the
--     game hitch; mobs within 60 y and your party are still read every
--     pass);
--   * your own id and your party's ids come from what the status frame
--     already read, instead of calling get_player() and get_party() again;
--   * only the nearest dots (at most map_dots_max_count) become tables for
--     the app, not every entity in range.
-- The list the app gets is the same as before: same fields, nearest first.
--
-- Everything nearby worth a dot on the viewer's map, keyed with single
-- letters to keep frames small.
--   t = kind:  'mob' | 'npc' (NPCs and clickable objects: ???, home points,
--              doors) | 'pc' (other players) | 'party' (party/alliance/trusts)
--   c = claim (mobs only): 1 = by you/your party, 2 = by someone else
-- Kinds come from spawn_type, using the same mapping as Windower's
-- InfoBar addon: 16 mob, 2/34 NPC/object, 1 player, 9/13 party/alliance,
-- 14 trust.
map_dots_max_range = 100
map_dots_max_count = 150
map_dots_interval = 0.4         -- how often the app gets a new list (it glides the dots in between)

dot_scan = {
    budget = 0.0015,            -- seconds of reading per frame, at most
    last_index = 0x8FF,         -- entity indexes run 0..2303: NPCs and mobs, players, then pets and trusts
    far_every = 4,              -- indexes well out of range: read every this many passes
    empty_every = 3,            -- empty or hidden indexes: every this many passes (a mob that pops shows within about a second)
    npc_every = 5,              -- NPCs and objects in range: they stay put
    pc_every = 2,               -- other players in range (the app glides their dots in between)
    mid_every = 2,              -- mobs more than 60 y away: every other pass (nearer ones every pass)
    party = nil,                -- the last get_party() the status frame made (payload.lua sets it)
}

function round1(v)
    return math.floor(v * 10 + 0.5) / 10
end

local seen = {}                 -- index -> what was last read there (one table per index, reused)
local skip = {}                 -- index -> pass number before which it isn't read again
local cursor, pass, scan_zone = 0, 0, nil
local pass_started, wanted_until = -1e9, -1e9
local scanning = false
local clock = os.clock

-- Reads one index into its table. Returns nothing; seen[i] is nil when
-- there's nothing there worth a dot.
local function read_index(get, i, px, py, max_sq)
    local mob = get(i)
    if not mob or not mob.valid_target or not mob.x or not mob.y or not mob.name or mob.name == '' then
        seen[i] = nil
        skip[i] = pass + dot_scan.empty_every
        return
    end
    local e = seen[i]
    if not e then
        e = {}
        seen[i] = e
    end
    e.id, e.n, e.x, e.y, e.z = mob.id, mob.name, mob.x, mob.y, mob.z
    e.st, e.npc, e.hpp = mob.spawn_type, mob.is_npc, mob.hpp
    e.ours = mob.in_party or mob.in_alliance
    e.claim = tonumber(mob.claim_id) or 0
    local dx, dy = mob.x - px, mob.y - py
    if dx * dx + dy * dy > max_sq * 1.44 then          -- well out of range (120 y): look again later
        skip[i] = pass + dot_scan.far_every
    elseif mob.is_npc and mob.spawn_type ~= 16 and not e.ours then   -- an NPC or object: it stays put
        skip[i] = pass + dot_scan.npc_every
    elseif not mob.is_npc and not e.ours then                        -- another player
        skip[i] = pass + dot_scan.pc_every
    elseif not e.ours and dx * dx + dy * dy > max_sq * 0.36 then     -- a mob more than 60 y away
        skip[i] = pass + dot_scan.mid_every
    else
        skip[i] = nil
    end
end

-- One frame's share of the reading. Called from the prerender handler
-- (mainloop.lua); does nothing unless status frames have asked for dots in
-- the last two seconds (so not before login or the warm-up delay).
function dot_scan.step()
    local now = clock()
    if now > wanted_until or not dot_scan.px then
        return
    end
    if not scanning then
        if (now - pass_started) < map_dots_interval then
            return
        end
        scanning, pass_started, cursor = true, now, 0
        pass = pass + 1
    end
    local get = windower.ffxi.get_mob_by_index
    local px, py = dot_scan.px, dot_scan.py
    local max_sq = map_dots_max_range * map_dots_max_range
    local stop = now + dot_scan.budget
    local last = dot_scan.last_index
    local i, n = cursor, 0
    while i <= last do
        local s = skip[i]
        if not s or s <= pass then
            read_index(get, i, px, py, max_sq)
            n = n + 1
            if n % 8 == 0 and clock() >= stop then
                i = i + 1
                break
            end
        end
        i = i + 1
    end
    cursor = i
    if i > last then
        scanning = false
    end
end

-- Starts over in a new zone: nothing read in the old one counts.
local function reset(zone_id)
    seen, skip = {}, {}
    cursor, scanning, pass_started, scan_zone = 0, false, -1e9, zone_id
end

-- The dots from what's been read so far, nearest first, at most
-- map_dots_max_count of them.
function build_map_dots(player_x, player_y, self_id)
    if not player_x or not player_y then
        return {}
    end
    -- Ids of you + your party/alliance, to tell "claimed by us" apart
    -- from "claimed by someone else".
    local our_ids = {}
    if self_id then
        our_ids[self_id] = true
    end
    if type(dot_scan.party) == 'table' then
        for _, member in pairs(dot_scan.party) do
            if type(member) == 'table' and member.mob and member.mob.id then
                our_ids[member.mob.id] = true
            end
        end
    end
    local max_sq = map_dots_max_range * map_dots_max_range
    local near = {}
    for i, e in pairs(seen) do
        if e.id ~= self_id then
            local dx, dy = e.x - player_x, e.y - player_y
            local d2 = dx * dx + dy * dy
            if d2 <= max_sq then
                e.i, e.d2 = i, d2
                near[#near + 1] = e
            end
        end
    end
    table.sort(near, function(a, b) return a.d2 < b.d2 end)
    local result = {}
    for k = 1, math.min(#near, map_dots_max_count) do
        local e = near[k]
        local st, kind = e.st, nil
        if st == 16 then
            kind = 'mob'
        elseif e.ours or st == 9 or st == 13 or st == 14 then
            kind = 'party'
        elseif st == 1 or not e.npc then
            kind = 'pc'
        else
            kind = 'npc'
        end
        local dot = { i = e.i, id = e.id, n = e.n, x = round1(e.x), y = round1(e.y),
                      z = e.z and round1(e.z) or nil, t = kind }
        if kind == 'mob' then
            dot.h = e.hpp
            if e.claim ~= 0 then
                dot.c = our_ids[e.claim] and 1 or 2
            end
        end
        result[k] = dot
    end
    return result
end

local dots_cache, dots_cache_at = nil, 0

-- The status frame's mapDots: a new list every map_dots_interval seconds,
-- the last one in between. Also tells the reader where you are, so it
-- knows what's far away.
function map_dots_for_frame(player_x, player_y, zone_id, self_id)
    local now = clock()
    wanted_until = now + 2
    dot_scan.px, dot_scan.py = player_x, player_y
    if zone_id ~= scan_zone then
        reset(zone_id)
        dots_cache = nil
    end
    if dots_cache and (now - dots_cache_at) < map_dots_interval and now >= dots_cache_at then
        return dots_cache
    end
    dots_cache = protocol_freeze(build_map_dots(player_x, player_y, self_id))
    dots_cache_at = now
    if npc_debug_enabled then
        print(('MogWatch NPCDEBUG: %d map dots, built in %.1f ms.'):format(#dots_cache, (clock() - now) * 1000))
    end
    return dots_cache
end

end }
