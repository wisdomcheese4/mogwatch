-- MogWatch addon: Live hits (your own damage, hit by hit, and heal alerts).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.11.0', run = function(mw) setfenv(1, mw)
-- ---------------------------------------------------------------------------
-- Live hits: every result of YOUR actions (and your pet's) on an enemy, as
-- it happens: melee and ranged swings, weapon skills, spells, abilities,
-- additional effects (enspells) and skillchains. The app draws them as a
-- live bar chart (Menu > Live hits on the PC, the Damage meter tab on a
-- phone) with the biggest hit and hit rate on the current enemy.
--
-- When the game says the ENEMY recovers HP from one of your actions (it
-- absorbs that element, e.g. "Cloud of Darkness recovers 812 HP." from a Fire IV),
-- the event is marked as a heal and the app shows a clear alert, so you
-- know to stop using that.
--
-- Each event: n = number (the app reads each once), k = kind ('m' melee,
-- 'r' ranged, 'w' weapon skill, 's' spell, 'a' ability, 'e' additional
-- effect, 'c' skillchain), v = the number, h = 1 heal (enemy recovered
-- HP), x = 1 miss, cr = 1 critical hit, p = 1 your pet's, ti / tn = the
-- enemy's ID and name, w = the weapon skill, spell or ability.
--
-- Read from Windower's parsed 'action' event (packet 0x028) and the
-- message templates in Windower's resource files. This only reads; it
-- sends nothing to the game and prints nothing in the chat log.
--
-- The idea of a live chart of your swings, with heals in their own color,
-- comes from the AAEV addon ("Auto Attacks Easily Visualized", by
-- darkwaffle); asked for by macy85 on FFXIAH. The code is MogWatch's own.
-- ---------------------------------------------------------------------------
live_hits = (function()
    local KEEP = 60                -- events in the frame; the app keeps its own history
    local session = os.time() * 1000 + math.random(0, 999)
    local events, seq = {}, 0
    local frozen, dirty = nil, true
    local me_at, me_id, pet_id = -10, nil, nil

    -- Enemies (and NPCs) have IDs from 0x01000000 up; players are below.
    local function is_mob(id)
        return type(id) == 'number' and id >= 0x01000000 and id < 0x02000000
    end

    -- Pets of your party and alliance (looked up at most once a second), and
    -- of every player in view (only when a heal needs it, at most every 5 s).
    local pets = { party_at = -10, party = {}, all_at = -10, all = {} }
    local function party_pets()
        local now = os.clock()
        if now - pets.party_at > 1 or now < pets.party_at then
            pets.party_at, pets.party = now, {}
            local ok, party = pcall(windower.ffxi.get_party)
            if ok and type(party) == 'table' then
                for _, m in pairs(party) do
                    if type(m) == 'table' and type(m.mob) == 'table' and m.mob.pet_index then
                        pets.party[m.mob.pet_index] = true
                    end
                end
            end
        end
        return pets.party
    end
    local function anyones_pets()
        local now = os.clock()
        if now - pets.all_at > 5 or now < pets.all_at then
            pets.all_at, pets.all = now, {}
            local ok, arr = pcall(windower.ffxi.get_mob_array)
            if ok and type(arr) == 'table' then
                for _, m in pairs(arr) do
                    if type(m) == 'table' and m.spawn_type ~= 16 and m.pet_index then pets.all[m.pet_index] = true end
                end
            end
        end
        return pets.all
    end

    -- An enemy: a monster (spawn type 16) that isn't in your party or
    -- alliance, isn't charmed and isn't anyone's pet. Players (1, 9, 13),
    -- trusts (14) and NPCs (2, 34) never are, so curing a trust, a party
    -- member or a pet never counts as healing the enemy (1.10.0).
    -- heal: also rule out pets of players outside your party.
    local function is_enemy(m, heal)
        if type(m) ~= 'table' or not is_mob(m.id) or m.spawn_type ~= 16 then return false end
        if m.in_party or m.in_alliance or m.charmed then return false end
        if m.index and party_pets()[m.index] then return false end
        if heal and m.index and anyones_pets()[m.index] then return false end
        return true
    end

    -- You and your pet (looked up at most once a second).
    local function whose(actor_id)
        local now = os.clock()
        if now - me_at > 1 then
            me_at, me_id, pet_id = now, nil, nil
            local ok, p = pcall(windower.ffxi.get_player)
            if ok and p and p.id then
                me_id = p.id
                local ok2, m = pcall(windower.ffxi.get_mob_by_id, p.id)
                if ok2 and m and m.pet_index then
                    local ok3, pet = pcall(windower.ffxi.get_mob_by_index, m.pet_index)
                    if ok3 and pet and pet.id then pet_id = pet.id end
                end
            end
        end
        if actor_id == nil then return nil end
        if actor_id == me_id then return 'me' end
        if actor_id == pet_id then return 'pet' end
        return nil
    end

    local function template(msg)
        local m = type(msg) == 'number' and msg > 0 and res and res.action_messages and res.action_messages[msg]
        return m and type(m.en) == 'string' and m.en or nil
    end

    -- What the game's message says happened to the enemy.
    --   'heal'  the enemy recovers HP ("${target} recovers ${number} HP" / "hit points")
    --   'dmg'   points of damage
    --   'miss'  missed, dodged, evaded, parried, resisted with no damage
    --   nil     anything else (shadows took it, a debuff landed, ...)
    local function result_of(tpl)
        if tpl:find('${target} recovers ${number} HP', 1, true)
            or tpl:find('${target} recovers ${number} hit points', 1, true) then
            return 'heal'
        end
        if tpl:find('points of damage', 1, true) then return 'dmg' end
        if tpl:find('shadow', 1, true) then return nil end       -- shadows: not a swing at the enemy
        if tpl:find('misses', 1, true) or tpl:find('dodges', 1, true) or tpl:find('evades', 1, true)
            or tpl:find('parries', 1, true) or tpl:find('fails to hit', 1, true) then
            return 'miss'
        end
        return nil
    end

    local KIND = { [1] = 'm', [2] = 'r', [3] = 'w', [4] = 's', [6] = 'a', [11] = 'w', [13] = 'a',
                   [14] = 'a', [15] = 'a' }

    local function name_of_action(cat, param)
        if not res or type(param) ~= 'number' then return nil end
        local t
        if cat == 3 then t = res.weapon_skills[param] or res.job_abilities[param]
        elseif cat == 4 then t = res.spells[param]
        elseif cat == 6 or cat == 13 or cat == 14 or cat == 15 then t = res.job_abilities[param]
        elseif cat == 11 then t = res.monster_abilities[param]
        end
        return t and t.en or nil
    end

    local function add(e)
        seq = seq + 1
        e.n = seq
        events[#events + 1] = e
        if #events > KEEP then table.remove(events, 1) end
        dirty = true
    end

    local function on_action(act)
        if type(act) ~= 'table' or type(act.targets) ~= 'table' then return 0 end
        local kind = KIND[act.category]
        if not kind then return 0 end
        local who = whose(act.actor_id)
        if not who then return 0 end
        local what = (kind ~= 'm' and kind ~= 'r') and name_of_action(act.category, act.param) or nil
        local added = 0
        for _, target in ipairs(act.targets) do
            local ok, m = false, nil
            if is_mob(target.id) then ok, m = pcall(windower.ffxi.get_mob_by_id, target.id) end
            if ok and is_enemy(m, false) then
                local tn = (m.name and m.name ~= '') and m.name or '?'
                for _, a in ipairs(target.actions or {}) do
                    local tpl = template(a.message)
                    local r = tpl and result_of(tpl)
                    if r == 'heal' and not is_enemy(m, true) then r = nil end
                    if r then
                        local e = { k = kind, v = (r ~= 'miss') and (tonumber(a.param) or 0) or 0,
                                    ti = target.id, tn = tn, w = what, t = os.time() }
                        if r == 'heal' then e.h = 1 end
                        if r == 'miss' then e.x = 1 end
                        if a.message == 67 or a.message == 353 then e.cr = 1 end
                        if who == 'pet' then e.p = 1 end
                        add(e); added = added + 1
                    end
                    -- Additional effects (enspells, skillchains): damage or a heal.
                    if a.has_add_effect and a.add_effect_message and a.add_effect_message > 0 then
                        local etpl = template(a.add_effect_message)
                        local er = etpl and result_of(etpl)
                        if er == 'heal' and not is_enemy(m, true) then er = nil end
                        if er == 'dmg' or er == 'heal' then
                            local sc = etpl:find('^Skillchain') ~= nil
                            local e = { k = sc and 'c' or 'e', v = tonumber(a.add_effect_param) or 0,
                                        ti = target.id, tn = tn, w = sc and etpl:match('^Skillchain: (%a+)') or what,
                                        t = os.time() }
                            if er == 'heal' then e.h = 1 end
                            if who == 'pet' then e.p = 1 end
                            add(e); added = added + 1
                        end
                    end
                end
            end
        end
        return added
    end

    local function frame()
        if dirty then
            dirty = false
            frozen = (#events > 0) and protocol_freeze({ s = session, e = events }) or nil
        end
        return frozen
    end

    windower.register_event('action', function(act) pcall(on_action, act) end)

    return { frame = frame, _on_action = on_action, _events = function() return events end }
end)()

end }
