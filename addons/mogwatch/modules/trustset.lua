-- MogWatch addon: Trust sets (1.11.0). Call a saved lineup of trusts with one tap.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- The app keeps named lineups of trusts for each character (Sortie, Dyna...).
-- A tap on Call sends the trusts' spell numbers here, and each one is called
-- once, in order, with the normal /ma "<trust>" <me>, like typing it:
--
--   * the first right away; each next one a second after the one before
--     it has finished casting (a trust takes a few seconds to cast, and the
--     game won't start another spell until then), or after STUCK seconds
--     if the game never starts casting it;
--   * trusts already in your party, unknown or still on recast are left
--     out, and it stops when the party is full;
--   * only the party leader (or someone alone) can call trusts.
--
-- It runs only when the player taps Call, goes through the list once and
-- stops. Nothing repeats. Like every game command, it goes through the PIN
-- and local-network checks in gamecmd.lua. Nothing is printed in game.

local G = game_commands
local AFTER_CAST = 1        -- seconds after a trust has been called before the next
local STUCK = 9             -- seconds to wait for a cast that never starts or ends
local MAX_TRUSTS = 5

local run = nil             -- { list = {spell...}, i = n, token = n, casting = spell id }
local token = 0

-- The trusts this character knows, for the app's Trust sets editor:
-- { {spell id, name}, ... } in name order. Read and sent once every 5
-- seconds (the app keeps the last list), so it doesn't ride every frame.
local known_cache, known_at, known_sig = nil, -1e9, nil
local known_ids = {}        -- spell ids of the trusts you know (from the last read)
function G.trust_frame()
    local now = os.clock()
    if now - known_at < 5 then return nil end
    known_at = now
    if not res or not res.spells then return known_cache end
    local ok, spells = pcall(windower.ffxi.get_spells)
    if not ok or type(spells) ~= 'table' then return known_cache end
    local out = {}
    for id, have in pairs(spells) do
        if have and type(id) == 'number' and id >= 890 and id < 1100 then
            local s = res.spells[id]
            if s and s.type == 'Trust' and s.en then out[#out + 1] = { id, s.en } end
        end
    end
    table.sort(out, function(a, b) return a[2] < b[2] end)
    local parts = {}
    for _, t in ipairs(out) do parts[#parts + 1] = t[1] end
    local sig = table.concat(parts, ',')
    known_ids = parts
    if sig ~= known_sig then
        known_sig = sig
        known_cache = protocol_freeze and protocol_freeze(out) or out
    end
    return known_cache
end

-- The trusts you have out now, in party order, as spell ids: { 1019, 955 }
-- (for "Use trusts out now" in the app's Trust sets editor). Each one is
-- matched by its model, or by its party name when only one trust you know
-- has that name (Zeid and Zeid II are both "Zeid"; then the newer one).
-- Read once every 2 seconds; nil when none are out.
local out_cache, out_at, out_sig = nil, -1e9, nil
local function trust_of(mob, name)
    local by_name
    for _, id in ipairs(known_ids) do
        local s = res.spells[id]
        if s then
            if s.model and type(mob.models) == 'table' and mob.models[1] == s.model then return id end
            if (s.party_name or s.en or ''):lower() == name and (not by_name or id > by_name) then by_name = id end
        end
    end
    return by_name
end
function G.trust_out_frame()
    local now = os.clock()
    if now - out_at < 2 then return out_cache end
    out_at = now
    local ok, p = pcall(windower.ffxi.get_party)
    if not ok or type(p) ~= 'table' or not res or not res.spells then out_cache, out_sig = nil, nil; return nil end
    local ids = {}
    for _, key in ipairs({ 'p1', 'p2', 'p3', 'p4', 'p5' }) do
        local m = p[key]
        local mob = type(m) == 'table' and m.mob
        if type(mob) == 'table' and mob.spawn_type == 14 and m.name then
            local id = trust_of(mob, m.name:lower())
            if id then ids[#ids + 1] = id end
        end
    end
    local sig = table.concat(ids, ',')
    if sig ~= out_sig then
        out_sig = sig
        out_cache = #ids > 0 and (protocol_freeze and protocol_freeze(ids) or ids) or nil
    end
    return out_cache
end

-- Who is in your party now: { names = {lowercase name = true}, count = n,
-- leader = true/false }.
local function party_now()
    local ok, p = pcall(windower.ffxi.get_party)
    local okP, me = pcall(windower.ffxi.get_player)
    local out = { names = {}, count = 1, leader = true }
    if not ok or type(p) ~= 'table' then return out end
    local n = 0
    for _, key in ipairs({ 'p0', 'p1', 'p2', 'p3', 'p4', 'p5' }) do
        local m = p[key]
        if type(m) == 'table' and m.name then
            n = n + 1
            out.names[m.name:lower()] = true
        end
    end
    out.count = math.max(n, 1)
    local leader = p.party1_leader
    if n > 1 and leader and okP and type(me) == 'table' and me.id and leader ~= me.id then
        out.leader = false
    end
    return out
end

local function trust_name(s)
    return s and (s.party_name or s.en) or ''
end

local function in_party(s, party)
    local a, b = (s.party_name or ''):lower(), (s.en or ''):lower()
    return (a ~= '' and party.names[a]) or (b ~= '' and party.names[b]) or false
end

local function send(id)
    local s = res.spells[id]
    local line = ('/ma "%s" <me>'):format(s.en)
    if text_encoding then line = text_encoding.utf8_to_shiftjis(line) end
    pcall(windower.chat.input, line)
end

local next_trust

-- After the trust being called is out (or failed), go on to the next one.
local function move_on(my_token, delay)
    coroutine.schedule(function()
        if run and run.token == my_token then next_trust() end
    end, delay)
end

next_trust = function()
    if not run then return end
    run.i = run.i + 1
    local id = run.list[run.i]
    if not id then
        run = nil
        return
    end
    local party = party_now()
    if party.count >= 6 then
        G.late(true, 'The party is full: ' .. (run.called > 0 and 'called ' .. run.called .. '.' or 'no trusts called.'))
        run = nil
        return
    end
    token = token + 1
    run.token, run.casting, run.started = token, id, false
    run.called = run.called + 1
    send(id)
    -- Wait for this cast; if it never starts (or never ends), go on anyway.
    local my_token = token
    coroutine.schedule(function()
        if run and run.token == my_token and not run.started then move_on(my_token, 0) end
    end, 3)
    coroutine.schedule(function()
        if run and run.token == my_token then move_on(my_token, 0) end
    end, STUCK)
end

windower.register_event('action', function(act)
    if not run or type(act) ~= 'table' then return end
    local okP, me = pcall(windower.ffxi.get_player)
    if not okP or type(me) ~= 'table' or act.actor_id ~= me.id then return end
    if act.category == 8 then
        local first = act.targets and act.targets[1] and act.targets[1].actions and act.targets[1].actions[1]
        if act.param == 28787 then                  -- casting was interrupted
            run.token = run.token + 0.5
            move_on(run.token, AFTER_CAST)
        elseif first and first.param == run.casting then
            run.started = true
        end
    elseif act.category == 4 and act.param == run.casting then
        run.token = run.token + 0.5
        move_on(run.token, AFTER_CAST)
    end
end)
windower.register_event('zone change', function() run = nil end)

-- ids: the trusts' spell numbers, in the order to call them, separated by
-- spaces.
function G.actions.trusts(ids)
    if run then return nil, 'still calling the last trust set; wait for it to finish.' end
    if not res or not res.spells then return nil, 'the game\'s spell list is not available' end
    local list = {}
    for v in tostring(ids or ''):gmatch('%S+') do list[#list + 1] = tonumber(v) end
    if #list == 0 then return nil, 'that trust set is empty' end
    if #list > MAX_TRUSTS then return nil, 'a trust set has at most ' .. MAX_TRUSTS .. ' trusts' end
    local party = party_now()
    if not party.leader then return nil, 'only the party leader can call trusts' end
    local okS, known = pcall(windower.ffxi.get_spells)
    local okR, recasts = pcall(windower.ffxi.get_spell_recasts)
    known = okS and type(known) == 'table' and known or {}
    recasts = okR and type(recasts) == 'table' and recasts or {}
    local go, skipped, seen = {}, {}, {}
    for _, id in ipairs(list) do
        local s = id and res.spells[id]
        if not s or s.type ~= 'Trust' then return nil, 'that is not a trust (#' .. tostring(id) .. ')' end
        if seen[id] then
            -- listed twice: once is enough
        elseif not known[id] then
            skipped[#skipped + 1] = s.en .. ' (not learned)'
        elseif in_party(s, party) then
            skipped[#skipped + 1] = trust_name(s) .. ' (already in your party)'
        elseif (tonumber(recasts[s.recast_id or id]) or 0) > 0 then
            skipped[#skipped + 1] = s.en .. ' (recast)'
        else
            go[#go + 1] = id
        end
        seen[id] = true
    end
    local room = 6 - party.count
    if #go == 0 then
        return nil, #skipped > 0 and ('nothing to call: ' .. table.concat(skipped, ', ')) or 'nothing to call'
    end
    if room <= 0 then return nil, 'your party is full' end
    while #go > room do skipped[#skipped + 1] = res.spells[table.remove(go)].en .. ' (no room)' end
    local names = {}
    for _, id in ipairs(go) do names[#names + 1] = res.spells[id].en end
    local what = 'calling ' .. table.concat(names, ', ')
    if #skipped > 0 then what = what .. '; left out ' .. table.concat(skipped, ', ') end
    -- One step: start the lineup. The rest follow the casts (see next_trust).
    return { steps = { function()
        run = { list = go, i = 0, token = 0, called = 0 }
        next_trust()
        return true
    end }, what = what }
end

-- For tests.
G._trust_run = function() return run end

end }
