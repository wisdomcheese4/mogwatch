-- MogWatch addon: saved fights for the damage meter (mob levels and defeats).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.1', run = function(mw) setfenv(1, mw)
-- The app saves each fight by mob: the damage meter lines (battle.lua)
-- carry the enemy's ID and name, and this adds what the lines don't have:
--
--   level    from the game's answer to /check (packet 0x029, messages
--            170-178: the first value is the enemy's level). Only known
--            when you've checked the enemy.
--   defeat   when an enemy is defeated (any message the game words
--            "defeats" or "falls to the ground", or a watched enemy the
--            game marks dead).
--   despawn  an enemy you were fighting is gone from the game while it
--            was near you (not just out of range), and no defeat came
--            within 3 seconds. A fight ends only on
--            a defeat, a despawn or leaving the zone (the app sees that).
--   HP       each watched enemy's HP percent and whether it's engaged,
--            so the app can check its Helix and Kaustra estimates
--            against what the enemy really lost.
--   wear-off Helix (status 186) or Kaustra (status 23) wearing off or
--            dispelled on an enemy.
--
-- Events are numbered so the app reads each once. This only reads; it
-- sends nothing to the game. The idea of keeping fights by mob comes from
-- Flippant's parse addon and the old kparser; the code here is MogWatch's own.

fight_log = (function()
    local KEEP = 20                -- events in the frame; the app keeps the fights
    local WATCH_MAX = 32           -- enemies watched at once
    local NEAR = 40 * 40           -- gone while closer than 40 yalms (squared): despawned, not out of range
    local GRACE = 3                -- seconds gone, with no defeat, before it counts as despawned
    local DOTS = { [186] = true, [23] = true }      -- Helix, Kaustra
    local session = os.time() * 1000 + math.random(0, 999)
    local events, seq = {}, 0
    local watched, order = {}, {}  -- id -> {d = last distance squared}
    local hp_text = ''
    local frozen, dirty = nil, true

    -- Enemies (and NPCs) have IDs from 0x01000000 up; players are below.
    local function is_mob(id)
        return type(id) == 'number' and id >= 0x01000000 and id < 0x02000000
    end

    local function add(e)
        seq = seq + 1
        e.n = seq
        events[#events + 1] = e
        if #events > KEEP then table.remove(events, 1) end
        dirty = true
    end

    local function template(msg)
        local m = res and res.action_messages and res.action_messages[msg]
        return m and type(m.en) == 'string' and m.en or nil
    end

    local function defeat_text(msg)
        local tpl = template(msg)
        return tpl and (tpl:find('defeats', 1, true) or tpl:find('falls to the ground', 1, true))
    end

    -- "... is no longer ${status}", "... ${status} effect wears off / disappears!"
    local function removal_text(msg)
        local tpl = template(msg)
        return tpl and tpl:find('${status}', 1, true)
            and (tpl:find('no longer', 1, true) or tpl:find('wears off', 1, true) or tpl:find('disappears', 1, true))
    end

    local function watch(id)
        if not is_mob(id) or watched[id] then return end
        watched[id] = { d = nil }
        order[#order + 1] = id
        while #order > WATCH_MAX do watched[table.remove(order, 1)] = nil end
    end

    local function unwatch(id)
        watched[id] = nil
        for i = #order, 1, -1 do if order[i] == id then table.remove(order, i) end end
    end

    local function on_message(actor_id, target_id, _ai, _ti, msg, p1)
        if type(msg) ~= 'number' then return false end
        if msg >= 170 and msg <= 178 then
            local mob = is_mob(target_id) and target_id or (is_mob(actor_id) and actor_id) or nil
            if mob and type(p1) == 'number' and p1 >= 1 and p1 <= 255 then
                add({ k = 'l', id = mob, lv = p1 })
                return true
            end
            return false
        end
        if is_mob(target_id) and defeat_text(msg) then
            unwatch(target_id)     -- over; its despawn after this isn't news
            add({ k = 'd', id = target_id })
            return true
        end
        if is_mob(target_id) and DOTS[p1] and removal_text(msg) then
            add({ k = 'o', id = target_id, b = p1 })
            return true
        end
        return false
    end

    -- Dispels and the like come inside actions (e.g. "casts Dispel. ... effect disappears!").
    local function on_action(act)
        if type(act) ~= 'table' or not act.targets then return false end
        local found = false
        for _, target in ipairs(act.targets) do
            if is_mob(target.id) then
                for _, a in ipairs(target.actions or {}) do
                    if DOTS[a.param] and removal_text(a.message) then
                        add({ k = 'o', id = target.id, b = a.param })
                        found = true
                    end
                end
            end
        end
        return found
    end

    -- The watched enemies' HP, the ones defeated, and the ones that despawned near you.
    -- When an enemy dies the game marks it dead (and no longer targetable) a moment
    -- before the "defeats" message comes, so a dead one is a defeat, and one that's
    -- gone only counts as despawned after GRACE seconds with no defeat.
    local function poll()
        local parts = {}
        local now = os.clock()
        for i = #order, 1, -1 do
            local id = order[i]
            local w = watched[id]
            local ok, m = pcall(windower.ffxi.get_mob_by_id, id)
            m = ok and m or nil
            if m and (m.status == 2 or m.status == 3) then         -- dead
                add({ k = 'd', id = id })
                unwatch(id)
            elseif m and m.valid_target ~= false and type(m.hpp) == 'number' then
                w.d, w.gone = m.distance, nil
                parts[#parts + 1] = id .. ':' .. m.hpp .. ':' .. (m.status or 0)
            elseif not w.gone then
                w.gone = now
            elseif now - w.gone >= GRACE then
                if w.d and w.d < NEAR then add({ k = 'x', id = id }) end
                unwatch(id)
            end
        end
        local text = table.concat(parts, ' ')
        if text ~= hp_text then hp_text = text; dirty = true end
    end

    local function frame()
        pcall(poll)
        if dirty then
            dirty = false
            frozen = (#events > 0 or hp_text ~= '') and protocol_freeze({ s = session, e = events, hp = hp_text }) or nil
        end
        return frozen
    end

    windower.register_event('action message', function(...) pcall(on_message, ...) end)
    windower.register_event('action', function(act) pcall(on_action, act) end)
    windower.register_event('zone change', function() watched, order = {}, {}; hp_text = ''; dirty = true end)

    return { frame = frame, watch = watch, _on_message = on_message, _on_action = on_action, _poll = poll }
end)()

end }
