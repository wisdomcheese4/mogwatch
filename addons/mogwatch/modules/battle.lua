-- MogWatch addon: Battle log, damage meter, recast timers and skillchains.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- ---------------------------------------------------------------------------
-- Battle: the battle log, damage meter numbers, debuffs on enemies, what
-- enemies are casting or readying, skillchain windows and recast timers.
--
-- Built from Windower's parsed 'action' event (packet 0x028), 'action
-- message' event (0x029) and the experience/limit/capacity packet (0x02D),
-- with battle text made from the message templates in Windower's resource
-- files. Written for MogWatch: the idea of a battle log, damage meter,
-- debuff list and skillchain helper was inspired by the battlemod,
-- scoreboard, Debuffed and skillchains addons (credited in the README),
-- but none of their code is used here.
--
-- Everything lives inside this one function so it doesn't add to the main
-- chunk's limit on local variables; build_status reads it through the
-- table it returns.
-- ---------------------------------------------------------------------------
battle_buffer_max = 400        -- battle lines kept between status frames
battle_debuff_grace = 30       -- seconds a timed debuff may run past its base duration before it's dropped
battle_doing_timeout = 15      -- seconds before "casting"/"readying" is forgotten without a finish
sc_open_delay = 3              -- seconds after a weapon skill before the skillchain window opens
sc_window_by_step = { 10, 9, 8, 7, 6 }  -- seconds until it closes, by chain step (opener = 1)
sc_max_step = 5                -- a chain can't continue past this many steps

battle = (function()
    local buffer = {}
    local mob_debuffs = {}     -- enemy id -> buff id -> {n, start, dur}
    local mob_doing = {}       -- enemy id -> {k = 'casting'|'readying', n, t}
    local sc_state = {}        -- enemy id -> {props, step, t, by, ws, result}

    local function clock() return os.clock() end

    -- Who is who ------------------------------------------------------------
    local group, group_at = {}, -10
    local pet_owner = {}       -- pet id -> its owner's name (the meter shows "Ifrit (Kaelynn)")
    local function group_of(id)
        if not id then return nil end
        local now = clock()
        if now - group_at > 1 then
            group, pet_owner = {}, {}
            local ok, party = pcall(windower.ffxi.get_party)
            if ok and type(party) == 'table' then
                for key, m in pairs(party) do
                    if type(m) == 'table' and m.mob and m.mob.id then
                        local g = (key == 'p0') and 'you' or (key:sub(1, 1) == 'p' and 'party' or 'alliance')
                        group[m.mob.id] = g
                        if m.mob.pet_index then
                            local pet = windower.ffxi.get_mob_by_index(m.mob.pet_index)
                            if pet and pet.id then group[pet.id] = g; pet_owner[pet.id] = m.name end
                        end
                    end
                end
            end
            local ok2, me = pcall(windower.ffxi.get_player)
            if ok2 and me and me.id then group[me.id] = 'you' end
            group_at = now
        end
        return group[id]
    end

    local function name_of(id)
        if not id then return '?' end
        local m = windower.ffxi.get_mob_by_id(id)
        return (m and m.name and m.name ~= '') and m.name or '?'
    end

    -- A pet's meter name carries its owner's, so two summoners' Ifrits stay apart.
    local function meter_name(id, name)
        group_of(id)
        local owner = pet_owner[id]
        return (owner and owner ~= '' and owner ~= name) and (name .. ' (' .. owner .. ')') or name
    end

    local function is_enemy(id)
        local m = id and windower.ffxi.get_mob_by_id(id)
        return m ~= nil and m.spawn_type == 16
    end

    -- Message templates -----------------------------------------------------
    local function template(msg)
        local m = res and res.action_messages and res.action_messages[msg]
        return m and m.en or nil, m and m.color or nil
    end

    local function roe_name(id)
        local o = id and res and res.roe_objectives and res.roe_objectives[id]
        return o and o.en or nil
    end

    local function item_name(id)
        local it = id and res and res.items and res.items[id]
        return it and it.en or ('item #' .. tostring(id))
    end

    local function buff_name(id)
        local b = res and res.buffs and res.buffs[id]
        return b and b.en or ('effect #' .. tostring(id))
    end

    -- Turns a template like "${actor} hits ${target} for ${number} points of
    -- damage." into text. Unknown fields become '?'.
    local function fill(tpl, f)
        local has1, has2 = tpl:find('${number}', 1, true), tpl:find('${number2}', 1, true)
        if tpl:find('chain #', 1, true) and has1 and has2 then
            -- "EXP chain #N" / "Capacity chain #N": the chain number is the
            -- second value and the points the first, whichever token each
            -- template happens to use for them.
            tpl = tpl:gsub('chain #%${number2?}', 'chain #' .. tostring(f.number2))
            tpl = tpl:gsub('%${number2?}', tostring(f.number))
        elseif has2 and not has1 and (f.number2 == nil or f.number2 == 0) then
            f.number2 = f.number    -- one number, under the second token
        end
        local text = tpl:gsub('%${([%w_]+)}', function(k)   -- names like weapon_skill have underscores
            if k == 'lb' then return ' ' end
            local v = f[k]
            if v == nil then return '?' end
            return tostring(v)
        end)
        return (text:gsub('%s+', ' '))
    end

    local function kind_of(tpl, color, category)
        if tpl:find('^Skillchain') then return 'sc' end
        if tpl:find('Magic Burst', 1, true) then return 'mb' end
        if tpl:find('defeats') or tpl:find('falls to the ground') or tpl:find('experience point')
            or tpl:find('limit point') or tpl:find('capacity point') or tpl:find('obtains')
            or tpl:find('awarded') then return 'defeat' end
        if color == 'M' or color == 'R' or tpl:find('misses') or tpl:find('dodges') or tpl:find('evades')
            or tpl:find('parries') or tpl:find('shadow') or tpl:find('resists') or tpl:find('anticipates')
            or tpl:find('no effect') then return 'miss' end
        if color == 'H' or tpl:find('recovers') or tpl:find('regains') or tpl:find('restores') then return 'heal' end
        if tpl:find('${status}', 1, true) or tpl:find('wears off') or tpl:find('is no longer') then return 'buff' end
        if category == 3 or category == 11 or category == 7 then return 'ws' end
        if category == 4 or category == 8 then return 'mag' end
        if category == 1 or category == 2 or category == 12 then return 'phys' end
        return 'other'
    end

    -- Which filter the line belongs under, from whose action it is and who it hit.
    local function source_of(actor_id, target_id)
        local ga = group_of(actor_id)
        if ga then return ga, false end
        local gt = group_of(target_id)
        if gt then return (gt == 'you') and 'enemy' or gt, true end   -- something done TO one of us
        return nil
    end

    local function color_key(kind, src, taken)
        if kind == 'sc' or kind == 'mb' or kind == 'defeat' or kind == 'miss' or kind == 'heal' or kind == 'buff' then
            return kind
        end
        if taken then return 'taken' end
        return src
    end

    local function push(line)
        line.t = os.time()
        buffer[#buffer + 1] = line
        if #buffer > battle_buffer_max then table.remove(buffer, 1) end
    end

    -- Names of the thing being done, by action category ----------------------
    local function action_name(category, param, actor_id)
        if not res or not param then return nil end
        if category == 3 then
            local ws = res.weapon_skills[param]
            if ws then return ws.en end
            local ja = res.job_abilities[param]
            return ja and ja.en or nil
        elseif category == 4 or category == 8 then
            local s = res.spells[param]; return s and s.en or nil
        elseif category == 5 or category == 9 then
            local it = res.items[param]; return it and it.en or nil
        elseif category == 6 or category == 13 or category == 14 or category == 15 then
            local ja = res.job_abilities[param]; return ja and ja.en or nil
        elseif category == 7 then
            if group_of(actor_id) and res.weapon_skills[param] and not is_enemy(actor_id) then
                return res.weapon_skills[param].en
            end
            local ma = res.monster_abilities[param]
            if ma then return ma.en end
            local ws = res.weapon_skills[param]; return ws and ws.en or nil
        elseif category == 11 then
            local ma = res.monster_abilities[param]; return ma and ma.en or nil
        end
        return nil
    end
    do
        -- Trusts' moves often come as a weapon skill or ability whose ID is
        -- really a monster ability (Apururu's Nott is monster ability 3502),
        -- so if the usual list doesn't have it, look in the others.
        local by_category = action_name
        action_name = function(category, param, actor_id)
            local n = by_category(category, param, actor_id)
            if n or not res or not param or category == 4 or category == 8
                or category == 5 or category == 9 then
                return n
            end
            for _, list in ipairs({ res.monster_abilities, res.weapon_skills, res.job_abilities }) do
                local e = list and list[param]
                if e and e.en then return e.en end
            end
            return nil
        end
    end

    local function base_duration(category, param)
        if not res then return nil end
        if category == 4 then local s = res.spells[param]; return s and s.duration or nil end
        if category == 6 then local ja = res.job_abilities[param]; return ja and ja.duration or nil end
        return nil
    end

    -- Skillchains --------------------------------------------------------------
    local SC_LEVEL = { Transfixion = 1, Compression = 1, Liquefaction = 1, Scission = 1, Reverberation = 1,
        Detonation = 1, Induration = 1, Impaction = 1, Gravitation = 2, Fragmentation = 2, Distortion = 2,
        Fusion = 2, Light = 3, Darkness = 3 }
    -- first property -> second property -> resulting skillchain (the game's rules)
    local SC_COMBO = {
        Transfixion = { Compression = 'Compression', Scission = 'Distortion', Reverberation = 'Reverberation' },
        Compression = { Transfixion = 'Transfixion', Detonation = 'Detonation' },
        Liquefaction = { Scission = 'Scission', Impaction = 'Fusion' },
        Scission = { Liquefaction = 'Liquefaction', Reverberation = 'Reverberation', Detonation = 'Detonation' },
        Reverberation = { Induration = 'Induration', Impaction = 'Impaction' },
        Detonation = { Compression = 'Gravitation', Scission = 'Scission' },
        Induration = { Compression = 'Compression', Reverberation = 'Fragmentation', Impaction = 'Impaction' },
        Impaction = { Liquefaction = 'Liquefaction', Detonation = 'Detonation' },
        Gravitation = { Distortion = 'Darkness', Fragmentation = 'Fragmentation' },
        Fragmentation = { Fusion = 'Light', Distortion = 'Distortion' },
        Fusion = { Gravitation = 'Gravitation', Fragmentation = 'Light' },
        Distortion = { Fusion = 'Fusion', Gravitation = 'Darkness' },
        Light = { Light = 'Light' },
        Darkness = { Darkness = 'Darkness' },
    }
    local function norm_prop(p)
        if p == 'Radiance' then return 'Light' end
        if p == 'Umbra' then return 'Darkness' end
        return p
    end
    local function ws_props(ws_id)
        local ws = res and res.weapon_skills and res.weapon_skills[ws_id]
        if not ws then return {} end
        local out = {}
        for _, key in ipairs({ 'skillchain_a', 'skillchain_b', 'skillchain_c' }) do
            local p = ws[key]
            if p and p ~= '' then out[#out + 1] = norm_prop(p) end
        end
        return out
    end
    -- Best skillchain the closer's properties make with the open ones:
    -- returns result, level (or nil).
    local function combine(open_props, closer_props)
        local best, best_lvl
        for _, a in ipairs(open_props) do
            for _, b in ipairs(closer_props) do
                local r = SC_COMBO[a] and SC_COMBO[a][b]
                if r then
                    local lvl = SC_LEVEL[r] or 1
                    if (r == 'Light' and a == 'Light') or (r == 'Darkness' and a == 'Darkness') then lvl = 4 end
                    if not best_lvl or lvl > best_lvl then best, best_lvl = r, lvl end
                end
            end
        end
        return best, best_lvl
    end
    local function sc_close_after(step)
        return sc_window_by_step[math.min(step, #sc_window_by_step)]
    end

    -- Trusts' and pets' skillchain properties aren't in the game data
    -- Windower provides, so MogWatch carries them here: skill ID ->
    -- {properties..., d = seconds before the chain window opens}.
    -- Data source: the skill table of the SkillChains addon by Ivaar,
    -- used under its BSD licence, whose notice follows. Only the data
    -- (IDs, properties, delays) is taken; nothing needs that addon
    -- installed.
    --   Copyright (c) 2017, Ivaar. All rights reserved.
    --   Redistribution and use in source and binary forms, with or without
    --   modification, are permitted provided that the following conditions
    --   are met: redistributions of source code must retain the above
    --   copyright notice, this list of conditions and the following
    --   disclaimer; redistributions in binary form must reproduce the above
    --   copyright notice, this list of conditions and the following
    --   disclaimer in the documentation and/or other materials provided
    --   with the distribution; neither the name of SkillChains nor the
    --   names of its contributors may be used to endorse or promote
    --   products derived from this software without specific prior
    --   written permission. THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT
    --   HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED
    --   WARRANTIES ARE DISCLAIMED. IN NO EVENT SHALL IVAAR BE LIABLE FOR
    --   ANY DAMAGES ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE.
    local skill_table = {
    monster_abilities = {
        [829]={"Fragmentation","Scission"}, [830]={"Light","Fusion"}, [838]={"Darkness","Distortion"},
        [839]={"Darkness","Distortion"}, [938]={"Reverberation","Impaction"}, [939]={"Gravitation"},
        [940]={"Scission"}, [941]={"Scission","Impaction"}, [943]={"Scission","Impaction"},
        [944]={"Reverberation","Scission"}, [945]={"Induration"}, [946]={"Induration","Detonation"},
        [947]={"Distortion","Reverberation"}, [948]={"Fusion","Compression"}, [951]={"Scission","Detonation"},
        [953]={"Light","Fusion"}, [956]={"Scission","Detonation"}, [968]={"Liquefaction","Detonation"},
        [969]={"Impaction"}, [970]={"Fragmentation","Scission"}, [973]={"Liquefaction","Detonation"},
        [975]={"Scission","Impaction"}, [979]={"Transfixion"}, [980]={"Induration","Detonation"},
        [981]={"Fragmentation","Distortion"}, [985]={"Darkness","Gravitation"},
        [986]={"Distortion","Reverberation"}, [987]={"Reverberation"}, [1027]={"Impaction"}, [1029]={"Compression"},
        [1030]={"Detonation"}, [1031]={"Liquefaction","Impaction"}, [1032]={"Transfixion","Impaction"},
        [1033]={"Fragmentation"}, [1034]={"Gravitation","Liquefaction"}, [1039]={"Scission","Detonation"},
        [1041]={"Light","Fusion"}, [1088]={"Fusion","Impaction"}, [1089]={"Liquefaction"}, [1090]={"Liquefaction"},
        [1188]={"Light","Fusion"}, [1189]={"Darkness","Gravitation"}, [1190]={"Light","Fusion"},
        [1191]={"Light","Fusion"}, [1192]={"Darkness","Gravitation"}, [1193]={"Light","Fusion"},
        [1194]={"Darkness","Gravitation"}, [1195]={"Light","Distortion"}, [1196]={"Darkness","Fragmentation"},
        [1197]={"Light","Fragmentation"}, [1198]={"Light","Fragmentation"}, [1199]={"Darkness","Distortion"},
        [1201]={"Darkness","Fragmentation"}, [1390]={"Transfixion","Scission"}, [1391]={"Scission","Detonation"},
        [1392]={"Induration","Detonation"}, [1393]={"Distortion","Reverberation"}, [1394]={"Fusion","Compression"},
        [1395]={"Darkness","Fragmentation"}, [1397]={"Light","Distortion"}, [1444]={"Scission","Impaction"},
        [1476]={"Liquefaction","Detonation"}, [1477]={"Impaction"}, [1478]={"Fragmentation","Scission"},
        [1481]={"Liquefaction","Detonation"}, [1483]={"Scission","Impaction"},
        [1489]={"Induration","Detonation","Impaction"}, [1490]={"Light","Fragmentation"},
        [1508]={"Light","Fusion",d=7}, [1510]={"Fusion","Transfixion",d=6}, [1517]={"Fusion","Impaction"},
        [1520]={"Darkness","Distortion"}, [1586]={"Transfixion"}, [1618]={"Liquefaction"},
        [1737]={"Scission","Impaction"}, [1854]={"Darkness","Gravitation"}, [1914]={"Fragmentation","Scission"},
        [1936]={"Darkness","Gravitation"}, [1940]={"Induration","Detonation"}, [1941]={"Scission","Impaction"},
        [1942]={"Liquefaction","Transfixion"}, [1943]={"Reverberation","Impaction"},
        [1982]={"Induration","Detonation","Impaction"}, [1983]={"Light","Fragmentation"}, [1998]={"Transfixion"},
        [2001]={"Reverberation","Impaction"}, [2065]={"Compression","Reverberation"}, [2066]={"Transfixion"},
        [2067]={"Scission","Detonation"}, [2088]={"Light","Distortion"}, [2089]={"Light","Fusion"},
        [2090]={"Light","Fragmentation"}, [2091]={"Darkness","Fragmentation"}, [2092]={"Darkness","Distortion"},
        [2134]={"Light","Distortion"}, [2135]={"Light","Fusion"}, [2136]={"Light","Fragmentation"},
        [2137]={"Darkness","Fragmentation"}, [2138]={"Darkness","Distortion"},
        [2140]={"Distortion","Reverberation"}, [2272]={"Reverberation","Impaction"},
        [2273]={"Light","Fragmentation"}, [2274]={"Distortion","Detonation"}, [2278]={"Light","Fusion"},
        [2280]={"Light","Fragmentation",d=7}, [2299]={"Fragmentation"}, [2300]={"Gravitation"}, [2301]={"Fusion"},
        [2386]={"Fragmentation","Distortion"}, [2444]={"Fragmentation","Scission"},
        [2445]={"Distortion","Reverberation"}, [2468]={"Fragmentation","Distortion"}, [2469]={"Scission"},
        [2470]={"Scission","Detonation"}, [2472]={"Reverberation","Impaction"}, [2476]={"Fragmentation"},
        [2477]={"Gravitation","Induration"}, [2478]={"Light","Distortion"}, [2479]={"Reverberation","Impaction"},
        [2486]={"Darkness"}, [2487]={"Darkness"}, [2588]={"Scission","Detonation"},
        [2589]={"Light","Fragmentation"}, [2590]={"Gravitation","Reverberation"}, [2594]={"Darkness","Gravitation"},
        [2743]={"Distortion","Scission"}, [2744]={"Fusion","Impaction"}, [2891]={"Reverberation","Transfixion"},
        [2892]={"Fusion","Impaction"}, [2893]={"Fusion","Compression"}, [2894]={"Light","Distortion"},
        [2895]={"Fusion","Compression"}, [2896]={"Fragmentation","Distortion"}, [2897]={"Darkness","Gravitation"},
        [2898]={"Light","Fusion"}, [2899]={"Liquefaction","Transfixion"},
        [2900]={"Liquefaction","Scission","Impaction"}, [2901]={"Fusion","Transfixion"},
        [2902]={"Gravitation","Reverberation",d=7}, [3161]={"Detonation","Impaction"},
        [3162]={"Fusion","Impaction"}, [3163]={"Fragmentation","Compression"}, [3164]={"Light","Distortion"},
        [3168]={"Liquefaction","Transfixion"}, [3169]={"Fragmentation","Compression",d=6},
        [3170]={"Fusion","Transfixion"}, [3171]={"Gravitation","Reverberation"}, [3172]={"Light","Fragmentation"},
        [3176]={"Light","Distortion"}, [3179]={"Light","Distortion"}, [3185]={"Darkness","Fragmentation"},
        [3188]={"Light","Distortion"}, [3189]={"Fragmentation","Distortion"}, [3190]={"Liquefaction","Detonation"},
        [3192]={"Scission","Impaction"}, [3197]={"Fragmentation","Distortion"},
        [3198]={"Reverberation","Transfixion"}, [3199]={"Fusion","Impaction"}, [3200]={"Fusion","Compression"},
        [3201]={"Light","Distortion"}, [3202]={"Light","Fragmentation"}, [3203]={"Darkness","Distortion"},
        [3204]={"Darkness","Fragmentation"}, [3213]={"Distortion","Reverberation"}, [3214]={"Light","Fusion"},
        [3215]={"Distortion","Reverberation"}, [3216]={"Liquefaction","Detonation"},
        [3217]={"Fragmentation","Scission"}, [3231]={"Scission","Detonation"}, [3232]={"Light","Fragmentation"},
        [3233]={"Gravitation","Reverberation"}, [3234]={"Induration","Detonation","Impaction"},
        [3235]={"Light","Fragmentation"}, [3236]={"Fusion","Compression"}, [3237]={"Light","Distortion"},
        [3238]={"Light","Fusion"}, [3239]={"Light","Fragmentation"}, [3240]={"Darkness","Fragmentation"},
        [3243]={"Fragmentation","Distortion"}, [3244]={"Darkness","Gravitation"}, [3245]={"Light","Fusion"},
        [3252]={"Scission","Detonation"}, [3253]={"Gravitation","Transfixion"}, [3254]={"Compression",d=5},
        [3255]={"Darkness","Distortion"}, [3256]={"Transfixion"}, [3257]={"Darkness","Gravitation"},
        [3259]={"Reverberation","Impaction"}, [3261]={"Liquefaction"}, [3262]={"Fusion","Impaction"},
        [3263]={"Reverberation","Impaction"}, [3264]={"Darkness"}, [3283]={"Gravitation","Transfixion"},
        [3284]={"Detonation","Impaction"}, [3285]={"Darkness","Distortion"}, [3286]={"Fusion","Reverberation"},
        [3292]={"Fragmentation"}, [3293]={"Gravitation","Induration"}, [3294]={"Light","Distortion"},
        [3295]={"Reverberation","Impaction"}, [3296]={"Reverberation","Impaction"},
        [3297]={"Fragmentation","Distortion"}, [3303]={"Gravitation","Transfixion"},
        [3305]={"Fusion","Compression",d=7}, [3306]={"Gravitation","Induration"}, [3307]={"Darkness","Gravitation"},
        [3310]={"Fragmentation","Scission"}, [3311]={"Distortion","Reverberation"},
        [3314]={"Detonation","Impaction"}, [3315]={"Fusion"}, [3322]={"Fusion","Impaction"},
        [3323]={"Light","Fusion"}, [3336]={"Darkness","Distortion"}, [3337]={"Gravitation","Transfixion"},
        [3351]={"Transfixion"}, [3356]={"Liquefaction"}, [3381]={"Fragmentation","Transfixion"},
        [3382]={"Gravitation","Scission"}, [3383]={"Fusion","Compression"}, [3385]={"Darkness","Distortion"},
        [3411]={"Transfixion"}, [3412]={"Induration","Detonation"}, [3413]={"Impaction"}, [3414]={"Compression"},
        [3415]={"Transfixion","Impaction"}, [3416]={"Fragmentation"}, [3417]={"Gravitation","Liquefaction"},
        [3418]={"Transfixion","Scission"}, [3419]={"Scission","Detonation"}, [3420]={"Induration","Detonation"},
        [3421]={"Distortion","Reverberation"}, [3422]={"Fusion","Compression"}, [3423]={"Scission"},
        [3424]={"Scission","Detonation"}, [3425]={"Impaction"}, [3431]={"Scission"},
        [3432]={"Fragmentation","Scission"}, [3434]={"Gravitation","Scission"},
        [3435]={"Light","Fragmentation",d=7}, [3436]={"Transfixion","Impaction"}, [3437]={"Fusion","Compression"},
        [3438]={"Light","Fusion"}, [3439]={"Scission","Detonation"}, [3445]={"Detonation","Impaction"},
        [3448]={"Liquefaction"}, [3454]={"Light","Fusion",d=7}, [3466]={"Induration",d=6},
        [3467]={"Liquefaction","Detonation",d=6}, [3468]={"Gravitation","Induration",d=6},
        [3469]={"Light","Fusion",d=8}, [3470]={"Fragmentation","Scission"}, [3471]={"Light","Fusion"},
        [3472]={"Distortion","Reverberation"}, [3473]={"Darkness","Gravitation"},
        [3487]={"Reverberation","Transfixion","Detonation"}, [3488]={"Fusion"}, [3489]={"Darkness","Gravitation"},
        [3490]={"Fragmentation","Distortion"}, [3491]={"Reverberation","Transfixion"},
        [3492]={"Fusion","Impaction"}, [3493]={"Fusion","Compression"}, [3494]={"Light","Distortion"},
        [3495]={"Fragmentation","Distortion"}, [3496]={"Light","Fragmentation"}, [3497]={"Darkness","Distortion"},
        [3498]={"Darkness","Distortion"}, [3499]={"Light","Fragmentation"}, [3500]={"Light","Fragmentation"},
        [3501]={"Light","Distortion"}, [3503]={"Darkness","Gravitation",d=5}, [3536]={"Distortion","Detonation"},
        [3537]={"Darkness","Gravitation"}, [3538]={"Fusion","Compression"}, [3542]={"Light","Distortion"},
        [3543]={"Fusion","Compression"}, [3544]={"Distortion","Reverberation"},
        [3551]={"Gravitation","Transfixion"}, [3556]={"Impaction",d=6}, [3557]={"Induration",d=7},
        [3558]={"Reverberation","Impaction"}, [3559]={"Liquefaction"}, [3560]={"Light","Fragmentation",d=7},
        [3561]={"Fusion",d=6}, [3579]={"Distortion","Scission"}, [3580]={"Fusion","Reverberation"},
        [3581]={"Fragmentation","Compression"}, [3582]={"Gravitation","Liquefaction"},
        [3585]={"Light","Fusion",d=7}, [3591]={"Compression","Scission"}, [3592]={"Fusion","Transfixion"},
        [3593]={"Distortion","Detonation"}, [3594]={"Gravitation","Scission"},
        [3595]={"Fragmentation","Scission",d=6}, [3596]={"Light","Distortion",d=7}, [3611]={"Light","Fusion"},
        [3617]={"Gravitation","Transfixion"}, [3618]={"Fusion","Compression",d=7},
        [3619]={"Gravitation","Induration"}, [3620]={"Darkness","Gravitation"}, [3621]={"Light","Fusion",d=7},
        [3623]={"Fusion","Transfixion",d=6}, [3632]={"Fragmentation","Transfixion"},
        [3633]={"Gravitation","Scission"}, [3634]={"Fusion","Compression"}, [3636]={"Darkness","Distortion"},
        [3637]={"Liquefaction","Transfixion"}, [3638]={"Liquefaction","Scission","Impaction"},
        [3639]={"Fusion","Transfixion"}, [3640]={"Gravitation","Reverberation",d=7}, [3645]={"Light","Fusion"},
        [3647]={"Detonation","Impaction"}, [3653]={"Compression","Scission"}, [3654]={"Fusion","Transfixion"},
        [3655]={"Distortion","Detonation"}, [3656]={"Gravitation","Scission"},
        [3657]={"Fragmentation","Scission",d=6}, [3658]={"Light","Distortion",d=7},
        [3677]={"Detonation","Impaction"}, [3678]={"Fusion","Impaction"}, [3679]={"Fragmentation","Compression"},
        [3680]={"Light","Distortion"}, [3684]={"Liquefaction","Transfixion"},
        [3685]={"Fragmentation","Compression",d=6}, [3686]={"Fusion","Transfixion"},
        [3687]={"Gravitation","Reverberation"}, [3688]={"Light","Fragmentation"}, [3691]={"Fusion"},
        [3699]={"Distortion","Scission"}, [3700]={"Fusion","Reverberation"}, [3701]={"Fragmentation","Compression"},
        [3702]={"Gravitation","Liquefaction"}, [3705]={"Light","Fusion",d=7}, [3707]={"Reverberation","Impaction"},
        [3708]={"Gravitation"}, [3709]={"Light","Distortion"}, [3711]={"Scission","Impaction"},
        [3713]={"Light","Distortion"}, [3715]={"Scission"}, [3716]={"Scission","Impaction"},
        [3718]={"Darkness","Fragmentation"}, [3719]={"Reverberation","Scission"}, [3721]={"Induration"},
        [3722]={"Induration","Detonation"}, [3723]={"Distortion","Reverberation"}, [3725]={"Fusion","Compression"},
        [3726]={"Light","Distortion"}, [3732]={"Impaction",d=6}, [3733]={"Induration",d=7},
        [3734]={"Reverberation","Impaction"}, [3735]={"Liquefaction"}, [3736]={"Light","Fragmentation",d=7},
        [3737]={"Fusion",d=6}, [3740]={"Light","Fusion"}, [3741]={"Darkness","Gravitation"},
        [3742]={"Fragmentation","Transfixion"}, [3743]={"Distortion","Scission"}, [3840]={"Reverberation"},
        [3842]={"Impaction"}, [3843]={"Detonation"}, [3845]={"Transfixion"}, [3846]={"Scission"},
        [3849]={"Impaction"}, [3850]={"Scission"}, [3851]={"Impaction"}, [3853]={"Reverberation"},
        [3854]={"Liquefaction"}, [3857]={"Impaction"}, [3859]={"Reverberation"}, [3863]={"Scission"},
        [3866]={"Transfixion"}, [3867]={"Darkness","Fragmentation"}, [3868]={"Compression"},
        [3875]={"Reverberation"}, [3877]={"Detonation"}, [3885]={"Detonation"}, [3891]={"Impaction"},
        [3892]={"Impaction"}, [3894]={"Liquefaction"}, [3895]={"Reverberation"}, [3897]={"Impaction"},
        [3900]={"Compression"}, [3904]={"Impaction"}, [3905]={"Scission"}, [3909]={"Liquefaction"},
        [3910]={"Induration"}, [3911]={"Darkness","Gravitation"}, [3915]={"Reverberation"}, [3919]={"Liquefaction"},
        [3922]={"Gravitation","Liquefaction"}, [3923]={"Scission"}, [3925]={"Transfixion"}, [3927]={"Scission"},
        [3928]={"Distortion","Detonation"}, [3930]={"Fusion","Reverberation"}, [3931]={"Induration"},
        [3933]={"Light","Distortion"}, [3934]={"Impaction"}, [3938]={"Compression"}, [3941]={"Transfixion"},
        [3942]={"Transfixion"}, [3953]={"Gravitation","Scission"}, [4050]={"Transfixion"}, [4124]={"Liquefaction"},
        [4158]={"Darkness","Fragmentation"}, [4211]={"Gravitation","Transfixion"},
        [4212]={"Detonation","Impaction"}, [4213]={"Darkness","Distortion"}, [4214]={"Fusion","Reverberation"},
    },
    job_abilities = {
        [513]={"Transfixion"}, [521]={"Scission"}, [528]={"Compression"}, [529]={"Transfixion"},
        [534]={"Gravitation","Scission"}, [544]={"Liquefaction"}, [546]={"Impaction"}, [547]={"Compression"},
        [550]={"Fusion","Reverberation"}, [560]={"Scission"}, [562]={"Reverberation"}, [563]={"Induration"},
        [566]={"Gravitation","Induration"}, [570]={"Gravitation","Scission"}, [576]={"Reverberation"},
        [578]={"Detonation"}, [582]={"Distortion","Detonation"}, [592]={"Detonation"},
        [598]={"Fragmentation","Scission"}, [608]={"Induration"}, [612]={"Scission"},
        [614]={"Distortion","Scission"}, [624]={"Impaction"}, [630]={"Fragmentation","Transfixion"},
        [634]={"Fragmentation","Scission"}, [656]={"Compression"}, [667]={"Gravitation","Transfixion"},
        [672]={"Reverberation"}, [674]={"Impaction"}, [675]={"Detonation"}, [677]={"Transfixion"},
        [678]={"Scission"}, [681]={"Impaction"}, [682]={"Scission"}, [683]={"Impaction"}, [685]={"Reverberation"},
        [686]={"Liquefaction"}, [689]={"Impaction"}, [691]={"Reverberation"}, [695]={"Scission"},
        [698]={"Transfixion"}, [699]={"Darkness","Fragmentation"}, [700]={"Compression"}, [707]={"Reverberation"},
        [709]={"Detonation"}, [717]={"Detonation"}, [723]={"Impaction"}, [724]={"Impaction"},
        [726]={"Liquefaction"}, [727]={"Reverberation"}, [728]={"Impaction"}, [732]={"Compression"},
        [736]={"Impaction"}, [737]={"Scission"}, [743]={"Liquefaction"}, [744]={"Induration"},
        [745]={"Darkness","Gravitation"}, [749]={"Reverberation"}, [753]={"Liquefaction"},
        [756]={"Gravitation","Liquefaction"}, [757]={"Scission"}, [759]={"Transfixion"}, [761]={"Scission"},
        [762]={"Distortion","Detonation"}, [764]={"Fusion","Reverberation"}, [765]={"Induration"},
        [767]={"Light","Distortion"}, [768]={"Impaction"}, [772]={"Compression"}, [776]={"Transfixion"},
        [777]={"Transfixion"}, [780]={"Distortion","Detonation"}, [961]={"Scission"}, [964]={"Detonation"},
        [970]={"Fragmentation","Transfixion"},
    },
    }

    -- Skillchain properties and window delay for a skill, by the kind of
    -- action it is ('weapon_skills', 'monster_abilities' for trusts and
    -- monsters, 'job_abilities' for pet abilities) and its ID.
    local function skill_info(kind, id)
        local entry = type(skill_table[kind]) == 'table' and skill_table[kind][id]
        local delay = type(entry) == 'table' and tonumber(entry.d) or nil
        if kind == 'weapon_skills' then
            return ws_props(id), delay
        end
        local props = {}
        if type(entry) == 'table' then
            for _, p in ipairs(entry) do
                if type(p) == 'string' and p ~= '' then props[#props + 1] = norm_prop(p) end
            end
        end
        return props, delay
    end

    -- When a chain's window closes, measured from the skill that made it.
    local function sc_closes_at(st)
        return (st.delay or sc_open_delay) + sc_close_after(st.step) - sc_open_delay
    end

    local function note_ws(actor_id, target_id, ws_id, action, kind)
        if not is_enemy(target_id) then return end
        local now = clock()
        local msg = action.add_effect_message
        local add_tpl = action.has_add_effect and msg and msg > 0 and template(msg) or nil
        local formed = add_tpl and add_tpl:match('^Skillchain: (%a+)')
        local prev = sc_state[target_id]
        if prev and now - prev.t > sc_closes_at(prev) then prev = nil end
        local is_player_ws = kind == 'weapon_skills'
        local ws_name = is_player_ws and action_name(3, ws_id)
            or (kind == 'job_abilities' and action_name(13, ws_id)) or action_name(11, ws_id)
        local props, delay = skill_info(kind, ws_id)
        if formed then
            local step = (prev and prev.step or 1) + 1
            local level = SC_LEVEL[norm_prop(formed)] or 1
            if formed == 'Radiance' or formed == 'Umbra' then level = 4 end
            if prev and (formed == 'Light' or formed == 'Darkness') then
                for _, p in ipairs(prev.props) do
                    if p == formed then level = 4 end   -- Light + Light, Darkness + Darkness
                end
            end
            sc_state[target_id] = { props = { norm_prop(formed) }, step = step, t = now, by = name_of(actor_id),
                                    ws = ws_name, result = formed, level = level, delay = delay,
                                    -- nothing can continue a level-4 chain or one at the last step
                                    closed = level >= 4 or step > sc_max_step }
        elseif #props == 0 then
            return   -- no known skillchain properties: it can't open a chain we can show
        else
            sc_state[target_id] = { props = props, step = 1, t = now, by = name_of(actor_id),
                                    ws = ws_name, delay = delay }
        end
    end

    -- Debuffs on enemies and what they're doing ----------------------------------
    local function note_status(target_id, buff_id, dur, removed)
        if not target_id or not buff_id then return end
        if removed then
            if mob_debuffs[target_id] then mob_debuffs[target_id][buff_id] = nil end
            return
        end
        if not is_enemy(target_id) then return end
        mob_debuffs[target_id] = mob_debuffs[target_id] or {}
        local n = buff_name(buff_id)
        n = n:sub(1, 1):upper() .. n:sub(2)   -- "slow" (as in "is slow") -> "Slow"
        mob_debuffs[target_id][buff_id] = { n = n, start = clock(), dur = dur }
    end

    local function forget_mob(id)
        mob_debuffs[id], mob_doing[id], sc_state[id] = nil, nil, nil
    end

    -- Handlers -----------------------------------------------------------------
    local function on_action(act)
        if type(act) ~= 'table' or not act.targets then return end
        local cat, actor_id = act.category, act.actor_id
        -- Enemy starting or stopping a spell / TP move (for target info).
        if (cat == 7 or cat == 8) and is_enemy(actor_id) then
            local first = act.targets[1] and act.targets[1].actions and act.targets[1].actions[1]
            if act.param == 28787 then
                mob_doing[actor_id] = nil
            elseif first then
                local name = action_name(cat, first.param, actor_id)
                if name then
                    mob_doing[actor_id] = { k = (cat == 8) and 'casting' or 'readying', n = name, t = clock() }
                end
            end
        elseif (cat == 3 or cat == 4 or cat == 11 or cat == 6) and mob_doing[actor_id] then
            mob_doing[actor_id] = nil
        end

        local actor_name = name_of(actor_id)
        local what = action_name(cat, (cat == 7 or cat == 8 or cat == 9 or cat == 12)
            and (act.targets[1] and act.targets[1].actions and act.targets[1].actions[1]
                 and act.targets[1].actions[1].param) or act.param, actor_id)
        if (cat == 7 or cat == 8) and act.param == 28787 then return end   -- interrupted: nothing to log

        for _, target in ipairs(act.targets) do
            local src, taken = source_of(actor_id, target.id)
            local target_name = name_of(target.id)
            for _, a in ipairs(target.actions or {}) do
                local tpl, color = template(a.message)
                if tpl then
                    local f = { actor = actor_name, target = target_name, number = a.param,
                                spell = what, ability = what, weapon_skill = what, item = what }
                    if tpl:find('${status}', 1, true) then f.status = buff_name(a.param) end
                    -- "uses a Old Case. X obtains a ${item2}": the item found is the value.
                    if tpl:find('${item2}', 1, true) and not tpl:find('${number}', 1, true) then
                        f.item2 = item_name(a.param)
                    end
                    -- Debuffs landing on (or wearing off) enemies.
                    if f.status and not tpl:find('no longer') and not tpl:find('wears off') then
                        note_status(target.id, a.param, base_duration(cat, act.param))
                    elseif f.status then
                        note_status(target.id, a.param, nil, true)
                    end
                    if src then
                        local kind = kind_of(tpl, color, cat)
                        local line = { text = fill(tpl, f), k = kind, s = src, col = color_key(kind, src, taken) }
                        if cat == 7 or cat == 8 then line.col = 'cast' end   -- "readies" / "starts casting"
                        -- Damage meter data, for damage dealt by one of us to an enemy.
                        if not taken and is_enemy(target.id) then
                            line.a = meter_name(actor_id, actor_name)
                            line.ti, line.tn = target.id, target_name     -- which enemy: saved fights (fights.lua)
                            if fight_log then fight_log.watch(target.id) end
                            local dmg = (color == 'D' and tpl:find('points of damage')) and tonumber(a.param) or nil
                            local hit_cat = (cat == 1) and 'melee' or (cat == 2) and 'ranged' or (cat == 3) and 'ws'
                                or (cat == 4) and 'spell' or (cat == 6 or cat == 14 or cat == 15) and 'ja'
                                or (cat == 13) and 'pet' or (cat == 11) and 'ws' or 'other'
                            line.m = hit_cat
                            if dmg then line.d = dmg end
                            if hit_cat == 'melee' or hit_cat == 'ranged' or hit_cat == 'ws' then
                                line.h = (kind == 'miss') and 0 or 1
                            end
                            if a.message == 67 or a.message == 353 then line.cr = 1 end
                            if hit_cat == 'ws' then line.w = what end
                            -- the spell or ability: Helix and Kaustra estimates (mogwatch_dotest.py)
                            if (hit_cat == 'spell' or hit_cat == 'ja') and what then line.sp = what end
                        end
                        push(line)
                    end
                    -- Weapon skills (3), trust/monster moves (11) and pet abilities (13) by one of us.
                    if (cat == 3 or cat == 11 or cat == 13) and group_of(actor_id) and color ~= 'M' then
                        note_ws(actor_id, target.id, act.param, a,
                                (cat == 3) and 'weapon_skills' or (cat == 13) and 'job_abilities' or 'monster_abilities')
                    end
                end
                -- Additional effects (skillchains, enspells, ...) and spikes.
                for _, extra in ipairs({ { a.has_add_effect, a.add_effect_message, a.add_effect_param },
                                         { a.has_spike_effect, a.spike_effect_message, a.spike_effect_param } }) do
                    local has, msg, param = extra[1], extra[2], extra[3]
                    local etpl, ecolor = template(msg)
                    if has and msg and msg > 0 and etpl and src then
                        local f = { actor = actor_name, target = target_name, number = param, status = buff_name(param) }
                        local kind = kind_of(etpl, ecolor, cat)
                        local line = { text = fill(etpl, f), k = kind, s = src, col = color_key(kind, src, taken) }
                        if not taken and is_enemy(target.id) and ecolor == 'D' and etpl:find('points of damage') then
                            line.a, line.d = meter_name(actor_id, actor_name), tonumber(param)
                            line.ti, line.tn = target.id, target_name
                            line.m = (kind == 'sc') and 'sc' or 'add'
                        end
                        push(line)
                    end
                end
            end
        end
    end

    local function on_action_message(actor_id, target_id, _ai, _ti, message_id, p1, p2)
        local tpl, color = template(message_id)
        if not tpl then return end
        if tpl:find('${status}', 1, true) and (tpl:find('no longer') or tpl:find('wears off')) then
            note_status(target_id, p1, nil, true)
        end
        if tpl:find('defeats') or tpl:find('falls to the ground') then
            forget_mob(target_id)
        end
        local src, taken = source_of(actor_id, target_id)
        if not src then return end
        local f = { actor = name_of(actor_id), target = name_of(target_id), number = p1, number2 = p2,
                    status = buff_name(p1) }
        if tpl:find('${regime}', 1, true) then
            f.regime = roe_name(p1) or roe_name(p2) or ('objective #' .. tostring(p1))
        end
        if tpl:find('${item}', 1, true) then f.item = item_name(p1) end
        if tpl:find('${item2}', 1, true) then
            f.item2 = item_name(tpl:find('${item}', 1, true) and p2 or p1)
        end
        local kind = kind_of(tpl, color, 0)
        push({ text = fill(tpl, f), k = kind, s = src, col = color_key(kind, src, taken) })
    end

    local function on_reward_packet(packet)
        local msg = packet['Message']
        local tpl, color = template(msg)
        if not tpl then return end
        local src = group_of(packet['Player'])
        if not src then return end
        local p1, p2 = packet['Param 1'], packet['Param 2']
        local f = { actor = name_of(packet['Player']), target = name_of(packet['Target']),
                    number = p1, number2 = p2 }
        -- Records of Eminence lines name the objective (${regime}): its ID
        -- is the first value (the "Progress: x/y" line that follows uses
        -- both values for the count). Looked up in Windower's own list of
        -- objectives.
        if tpl:find('${regime}', 1, true) then
            f.regime = roe_name(p1) or roe_name(p2) or ('objective #' .. tostring(p1))
        end
        -- Reward lines name an item (${item}) by its ID, with the count second.
        if tpl:find('${item}', 1, true) then
            f.item = item_name(p1)
        end
        local kind = kind_of(tpl, color, 0)
        push({ text = fill(tpl, f), k = kind, s = src, col = color_key(kind, src, false) })
    end

    -- What build_status sends -------------------------------------------------------
    local function take_lines()
        if #buffer == 0 then return nil end
        local out = buffer
        buffer = {}
        return out
    end

    local function target_info(target_id)
        if not target_id then return nil end
        local now = clock()
        local list = {}
        for buff_id, d in pairs(mob_debuffs[target_id] or {}) do
            local left = d.dur and (d.dur - (now - d.start)) or nil
            if left and left < -battle_debuff_grace then
                mob_debuffs[target_id][buff_id] = nil
            else
                list[#list + 1] = { n = d.n, left = left and math.floor(left + 0.5) or nil,
                                    ago = math.floor(now - d.start) }
            end
        end
        table.sort(list, function(a, b) return a.n < b.n end)
        local doing = mob_doing[target_id]
        if doing and now - doing.t > battle_doing_timeout then
            mob_doing[target_id], doing = nil, nil
        end
        if #list == 0 and not doing then return nil end
        return { debuffs = list, doing = doing and { k = doing.k, n = doing.n, s = round1(now - doing.t) } or nil }
    end

    local function sc_window(target_id)
        local st = target_id and sc_state[target_id]
        if not st then return nil end
        local age = clock() - st.t
        local closes = sc_closes_at(st)
        if age > closes then sc_state[target_id] = nil; return nil end
        local closers = {}
        local ok, abilities = pcall(windower.ffxi.get_abilities)
        for _, ws_id in ipairs((not st.closed) and ok and abilities and abilities.weapon_skills or {}) do
            local r, lvl = combine(st.props, ws_props(ws_id))
            if r then closers[#closers + 1] = { n = action_name(3, ws_id) or ('#' .. ws_id), r = r, l = lvl } end
        end
        table.sort(closers, function(a, b) if a.l ~= b.l then return a.l > b.l end return a.n < b.n end)
        return { props = st.props, step = st.step, age = round1(age), opens = st.delay or sc_open_delay, closes = closes,
                 by = st.by, ws = st.ws, result = st.result, level = st.level, closed = st.closed or nil,
                 closers = closers }
    end

    local function recasts()
        local out = {}
        local ok, ja = pcall(windower.ffxi.get_ability_recasts)
        if ok and type(ja) == 'table' then
            for id, secs in pairs(ja) do
                if type(secs) == 'number' and secs > 0 then
                    local r = res and res.ability_recasts and res.ability_recasts[id]
                    local line = { n = r and r.en or ('Ability recast #' .. id), s = round1(secs), k = 'ja' }
                    if line.n == 'Stratagems' then
                        -- The game gives one timer: until every charge is back.
                        -- Show charges ready and the time to the next one.
                        local okp, me = pcall(windower.ffxi.get_player)
                        local lvl, main = 0, false
                        if okp and me then
                            if me.main_job == 'SCH' then lvl, main = me.main_job_level or 0, true
                            elseif me.sub_job == 'SCH' then lvl = me.sub_job_level or 0 end
                        end
                        local max = (lvl >= 90 and 5) or (lvl >= 70 and 4) or (lvl >= 50 and 3) or (lvl >= 30 and 2) or 1
                        local per = 240 / max
                        local jp = main and me.job_points and me.job_points.sch
                        if jp and (jp.jp_spent or 0) >= 550 then per = 33 end   -- job point gift
                        if secs > max * per then per = secs / max end           -- never less than the game says
                        local used = math.ceil(secs / per - 1e-6)
                        line.s = round1(secs - (used - 1) * per)
                        line.c, line.m, line.p = max - used, max, round1(per)
                    end
                    out[#out + 1] = line
                end
            end
        end
        local ok2, ma = pcall(windower.ffxi.get_spell_recasts)
        if ok2 and type(ma) == 'table' then
            for id, ticks in pairs(ma) do
                if type(ticks) == 'number' and ticks > 0 then
                    local s = res and res.spells and res.spells[id]
                    if s then out[#out + 1] = { n = s.en, s = round1(ticks / 60), k = 'ma' } end
                end
            end
        end
        table.sort(out, function(a, b) return a.s < b.s end)
        return out
    end

    windower.register_event('action', function(act)
        local ok, err = pcall(on_action, act)
        if not ok and battle_debug then print('MogWatch battle error: ' .. tostring(err)) end
    end)
    windower.register_event('action message', function(...)
        local ok, err = pcall(on_action_message, ...)
        if not ok and battle_debug then print('MogWatch battle error: ' .. tostring(err)) end
    end)
    windower.register_event('incoming chunk', function(id, original)
        if id ~= 0x02D or not packets then return end
        local ok, packet = pcall(packets.parse, 'incoming', original)
        if ok and packet then pcall(on_reward_packet, packet) end
    end)
    windower.register_event('zone change', function()
        mob_debuffs, mob_doing, sc_state = {}, {}, {}
    end)

    return { take_lines = take_lines, target_info = target_info, sc_window = sc_window, recasts = recasts,
             -- for tests
             _on_action = on_action, _on_action_message = on_action_message, _on_reward = on_reward_packet,
             _combine = combine, _ws_props = ws_props }
end)()

-- Forward declaration: build_counter_status (Counter integration) is
-- defined much further down, alongside the rest of Counter's ported
-- state/functions, but build_status() below needs to call it on every
-- status frame.
build_counter_status = nil

end }
