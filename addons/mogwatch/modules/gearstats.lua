-- MogWatch addon: Player stats: totals from the game and from your gear.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- --- Player stats (the Player panel's Stats section) ----------------------
--
-- Exact totals come from the game itself: STR-CHR from packet 0x061, and
-- Accuracy, Attack, Evasion and Defense from the game's own /checkparam
-- reply (gear, traits, merits, food and buffs all counted). MogWatch asks
-- for it quietly whenever your gear, job or buffs change, and keeps the
-- reply out of your chat log. Stats the game never totals (Double Attack,
-- Haste, Store TP...) are added up from the descriptions and augments of
-- the gear you have on. The idea of reading gear text came from the
-- Checkparam addon (from20020516 and Kigen); the code below is MogWatch's own.
gearstats = (function()
    local M = {}
    local ext_ok, extdata = pcall(require, 'extdata')
    local STAT_NAMES = {'STR', 'DEX', 'VIT', 'AGI', 'INT', 'MND', 'CHR'}
    local SLOTS = {'main', 'sub', 'range', 'ammo', 'head', 'neck', 'left_ear', 'right_ear', 'body', 'hands',
                   'left_ring', 'right_ring', 'back', 'waist', 'legs', 'feet'}
    -- /checkparam reply lines: message id -> the two numbers it carries.
    local CHECK_MSG = {
        [712] = {'acc', 'att'}, [713] = {'acc2', 'att2'}, [714] = {'racc', 'ratt'},
        [715] = {'eva', 'def'}, [731] = {'ilvl'},
    }
    local CHECK_TEXT = {
        {'Primary Accuracy:%s*(%d+)%s*/%s*Primary Attack:%s*(%d+)', 'acc', 'att'},
        {'Auxiliary Accuracy:%s*(%d+)%s*/%s*Auxiliary Attack:%s*(%d+)', 'acc2', 'att2'},
        {'Ranged Accuracy:%s*(%d+)%s*/%s*Ranged Attack:%s*(%d+)', 'racc', 'ratt'},
        {'Evasion:%s*(%d+)%s*/%s*Defense:%s*(%d+)', 'eva', 'def'},
        {'Average item level:%s*(%d+)', 'ilvl'},
    }
    -- Gear wording -> stat. Keys are lower case with spaces and quotes
    -- removed. false means "a different stat that only looks similar", so
    -- e.g. Rng. Acc. is never counted as Accuracy.
    local GEAR_KEYS = {
        ['accuracy'] = 'acc', ['acc.'] = 'acc',
        ['rng.acc.'] = false, ['rangedaccuracy'] = false, ['rng.accuracy'] = false,
        ['weaponskillaccuracy'] = false, ['weaponskillacc.'] = false, ['magicaccuracyskill'] = false,
        ['attack'] = false, ['atk.'] = false,
        ['magicaccuracy'] = 'macc', ['mag.acc.'] = 'macc', ['magicacc.'] = 'macc', ['m.acc.'] = 'macc',
        ['evasion'] = 'eva', ['eva.'] = 'eva',
        ['magicevasion'] = 'meva', ['mag.evasion'] = 'meva', ['mag.eva.'] = 'meva', ['magiceva.'] = 'meva',
        ['m.eva.'] = 'meva',
        ['magicattackbonus'] = 'mab', ['magicatk.bonus'] = 'mab', ['mag.atk.bns.'] = 'mab',
        ['magicatk.bns.'] = 'mab', ['m.atk.b.'] = 'mab', ['m.atk.bonus'] = 'mab', ['mag.atk.bonus'] = 'mab',
        ['m.accuracy'] = 'macc', ['r.accuracy'] = false, ['m.evasion'] = 'meva',
        ['haste'] = 'haste',
        ['doubleattack'] = 'da', ['dbl.atk.'] = 'da', ['doubleatk.'] = 'da',
        ['tripleattack'] = 'ta', ['tripleatk.'] = 'ta',
        ['quadrupleattack'] = 'qa', ['quad.atk.'] = 'qa', ['quadrupleatk.'] = 'qa', ['quadattack'] = 'qa',
        ['storetp'] = 'stp',
        ['dualwield'] = 'dw',
        ['criticalhitrate'] = 'crit', ['crit.hitrate'] = 'crit', ['crit.rate'] = 'crit',
        ['criticalhitdamage'] = 'critdmg', ['crit.hitdamage'] = 'critdmg', ['crit.hitdmg.'] = 'critdmg',
        ['criticalhitdmg.'] = 'critdmg', ['crit.dmg.'] = 'critdmg',
        ['weaponskilldamage'] = 'wsd', ['weaponskilldmg.'] = 'wsd',
        ['damagetaken'] = 'dt', ['dmg.taken'] = 'dt',
        ['physicaldamagetaken'] = 'pdt', ['phys.dmg.taken'] = 'pdt', ['physicaldmg.taken'] = 'pdt',
        ['phys.damagetaken'] = 'pdt',
        ['magicdamagetaken'] = 'mdt', ['magicdmg.taken'] = 'mdt', ['mag.dmg.taken'] = 'mdt',
        ['breathdamagetaken'] = false, ['breathdmg.taken'] = false,
        -- The II versions are separate stats with their own caps.
        ['damagetakenii'] = 'dt2', ['dmg.takenii'] = 'dt2',
        ['physicaldamagetakenii'] = 'pdt2', ['phys.dmg.takenii'] = 'pdt2', ['physicaldmg.takenii'] = 'pdt2',
        ['phys.damagetakenii'] = 'pdt2',
        ['magicdamagetakenii'] = 'mdt2', ['magicdmg.takenii'] = 'mdt2', ['mag.dmg.takenii'] = 'mdt2',
        ['breathdamagetakenii'] = false,
        ['fastcast'] = 'fc',
        ['curepotency'] = 'cure', ['curepotencyii'] = 'cure2',
        ['potencyofcureeffectreceived'] = 'curercv', ['potencyofcureeffectsreceived'] = 'curercv',
        ['curepotencyreceived'] = 'curercv',
        ['subtleblow'] = 'sb', ['subtleblowii'] = 'sb2',
        ['tpbonus'] = 'tpb',
        ['skillchainbonus'] = 'scb', ['skillchaindamage'] = 'scb', ['skillchaindmg.'] = 'scb',
        ['regain'] = 'regain',
        ['counter'] = 'counter', ['counterrate'] = false, ['counterdamage'] = false,
        ['counterattack'] = false,
        ['kickattacks'] = 'kick', ['kickattacksattack'] = false, ['kicksattack'] = false,
        ['martialarts'] = 'ma',
        ['magicburstdamage'] = 'mbd', ['magicburstdmg.'] = 'mbd',
        ['magicburstdamageii'] = 'mbd2', ['magicburstdmg.ii'] = 'mbd2',
        ['magicburstaccuracy'] = false,
        ['magicdamage'] = 'mdmg', ['magicdmg.'] = 'mdmg', ['mag.dmg.'] = 'mdmg',
        ['magicdef.bonus'] = 'mdb', ['magicdefbonus'] = 'mdb', ['magic.def.bonus'] = 'mdb',
        ['magicdefensebonus'] = 'mdb', ['magicdefense'] = 'mdb', ['mag.def.bns.'] = 'mdb',
        ['magicdef.bns.'] = 'mdb', ['mag.def.bonus'] = 'mdb', ['mag.def.bon.'] = 'mdb',
        ['m.def.bonus'] = 'mdb', ['m.def.b.'] = 'mdb',
        ['shielddef.bonus'] = false,
        ['conservemp'] = 'cmp',
        ['snapshot'] = 'snap',
        ['rapidshot'] = 'rapid',
        ['physicaldamagelimit'] = 'pdl', ['phys.dmg.limit'] = 'pdl', ['physicaldmg.limit'] = 'pdl',
        ['phys.damagelimit'] = 'pdl',
        ['enmity'] = 'enmity',
        ['refresh'] = 'refresh',
        ['regen'] = 'regen',
        ['treasurehunter'] = 'th',
    }
    -- When the stat words come after other words, these words right before
    -- them make it a different stat ("Magic critical hit rate", "Enemy
    -- critical hit rate", "Synergy damage taken", "Annuls damage taken"...),
    -- so it isn't counted. Other words there are just the end of the text
    -- before ("...effect", a full stop, a name in quotes) and are skipped.
    local NOT_SAME_STAT = {}
    for _, w in ipairs({'magic', 'mag.', 'm.', 'r.', 'enemy', 'synergy', 'critical', 'crit.', 'counter',
                        'absorbs', 'annuls', 'elemental', 'elem.', 'step', 'flourish', 'barrage', 'burst',
                        'attack', 'attacks', 'blood', 'pact', 'ranged', 'rng.', 'pet', 'breath', 'shield'}) do
        NOT_SAME_STAT[w] = true
    end
    -- Anything after one of these only applies sometimes (set bonuses,
    -- latents, pets, day/weather, certain areas...), so it isn't counted.
    local CUT = {'set:', 'latent effect', 'unity ranking', 'pet:', 'avatar:', 'automaton:', 'wyvern:',
                 'luopan:', 'enchantment:', 'aftermath', 'additional effect', 'occasionally', 'daytime',
                 'nighttime', 'weather', 'dynamis', 'reives', 'campaign', 'assault', 'salvage', 'besieged',
                 'odyssey', 'dispense', 'vs.', ' day:', 'when ', 'while ', 'during', 'outside', 'depending',
                 'trust:', 'in areas', 'if ', 'against '}

    local base, added, game_att, game_def = nil, nil, nil, nil
    local check = {}
    local check_subject = nil
    local gear, gear_sig = {}, nil
    local seen_sig = nil            -- gear at the last look (GearSwap can change it many times a second)
    local next_scan = 0
    local want_check_at, last_check_sent, quiet_until = nil, -100, 0
    local watch_sig = nil
    -- Item descriptions: only the English text, as plain strings (Windower's
    -- full item_descriptions table is large and slows Lua's garbage
    -- collector for as long as it's loaded). Read a slice at a time, at
    -- most DESC_BUDGET seconds of it per status frame (1.12.2: it was 400
    -- lines a frame, which took long enough to make the game hitch for the
    -- first seconds after loading), so loading it never stalls the game.
    local descs, desc_loader = nil, nil
    local DESC_BUDGET = 0.002

    local function unescape(s)
        return (s:gsub('\\(.)', function(c)
            if c == 'n' then return '\n' end
            return c
        end))
    end

    -- step: yield every this many lines; budget: or after this many seconds
    -- (checked every 25 lines). Neither: read it all at once.
    function M.load_descriptions(path, step, budget)
        local out = {}
        local f = io.open(path, 'r')
        if not f then return out end
        local n = 0
        local t0 = budget and os.clock()
        for line in f:lines() do
            local id, en = line:match('^%s*%[(%d+)%] = {id=%d+,en="(.-)",ja="')
            if id then out[tonumber(id)] = unescape(en) end
            n = n + 1
            if step and n % step == 0 then coroutine.yield() end
            if budget and n % 25 == 0 and os.clock() - t0 >= budget then
                coroutine.yield()
                t0 = os.clock()
            end
        end
        f:close()
        return out
    end

    local function descriptions_ready()
        if descs then return true end
        if not desc_loader then
            local path = (windower.windower_path or '') .. 'res/item_descriptions.lua'
            desc_loader = coroutine.create(function() return M.load_descriptions(path, nil, DESC_BUDGET) end)
        end
        local ok, result = coroutine.resume(desc_loader)
        if not ok then
            descs = {}            -- couldn't read it: gear stats stay empty, nothing else breaks
        elseif coroutine.status(desc_loader) == 'dead' then
            descs = result or {}
        end
        if descs then desc_loader = nil end
        return descs ~= nil
    end

    local function s16(data, off)
        local v = read_u16_le(data, off)
        if v and v >= 32768 then v = v - 65536 end
        return v
    end

    function M.add_text(t, text)
        if type(text) ~= 'string' then return end
        local low = text:lower():gsub('[\r\n]', ' ')
        local cut = #low + 1
        for _, m in ipairs(CUT) do
            local p = low:find(m, 1, true)
            if p and p < cut then cut = p end
        end
        low = low:sub(1, cut - 1):gsub('"', '')
        for name, sign, num in low:gmatch("([%a][%a%.%s']-)%s*([%+%-])%s*(%d+)") do
            local words = {}
            for w in name:gmatch('%S+') do words[#words + 1] = w end
            -- Longest match first: "magic damage taken" before "damage taken".
            for i = 1, #words do
                local stat = GEAR_KEYS[table.concat(words, '', i)]
                if stat ~= nil then
                    if stat and i > 1 and NOT_SAME_STAT[words[i - 1]] then stat = false end
                    if stat then
                        t[stat] = (t[stat] or 0) + (sign == '-' and -1 or 1) * tonumber(num)
                    end
                    break
                end
            end
        end
    end

    local function add_item(t, it)
        M.add_text(t, descs and descs[it.id])
        if ext_ok and type(it.extdata) == 'string' and #it.extdata == 24 then
            local ok, dec = pcall(extdata.decode, it)
            if ok and type(dec) == 'table' and type(dec.augments) == 'table' then
                for _, a in ipairs(dec.augments) do M.add_text(t, a) end
            end
        end
    end

    local function scan_gear()
        local ok, eq = pcall(windower.ffxi.get_items, 'equipment')
        if not ok or type(eq) ~= 'table' then return end
        local parts, items = {}, {}
        for _, slot in ipairs(SLOTS) do
            local idx, bag = eq[slot] or 0, eq[slot .. '_bag'] or 0
            if idx > 0 then
                local okI, it = pcall(windower.ffxi.get_items, bag, idx)
                if okI and type(it) == 'table' and (it.id or 0) > 0 then
                    parts[#parts + 1] = slot .. ':' .. it.id .. ':' .. (it.extdata or '')
                    items[#items + 1] = it
                end
            end
        end
        local sig = table.concat(parts, ';')
        -- Only add it up once the gear has stayed the same for a whole look
        -- (GearSwap swaps sets for every action; no need to follow each one).
        local settled = sig == seen_sig
        seen_sig = sig
        if sig == gear_sig or not settled then return end
        gear_sig = sig
        local t = {}
        for _, it in ipairs(items) do add_item(t, it) end
        for k, v in pairs(t) do if v == 0 then t[k] = nil end end
        gear = t
    end

    -- Ask the game for fresh totals once things have been still for 2 s
    -- (each new change pushes it back, so a burst of swaps asks only once).
    function M.ask()
        want_check_at = os.clock() + 2
    end

    function M.tick(player)
        local now = os.clock()
        if not descs then
            descriptions_ready()
        end
        if now >= next_scan and descs then
            next_scan = now + 1
            pcall(scan_gear)
            local buffs = type(player.buffs) == 'table' and table.concat(player.buffs, ',') or ''
            local s = table.concat({player.main_job_id or 0, player.sub_job_id or 0, player.main_job_level or 0,
                                    player.sub_job_level or 0, buffs, gear_sig or ''}, '|')
            if s ~= watch_sig then
                watch_sig = s
                M.ask()
            end
        end
        if want_check_at and now >= want_check_at and now - last_check_sent >= 10 then
            local st = player.status
            -- Only while idle, fighting, resting or riding (not in a cutscene or menu event).
            if st == 0 or st == 1 or st == 5 or st == 33 or st == 85 then
                want_check_at = nil
                last_check_sent = now
                quiet_until = now + 4
                check_subject = nil
                windower.send_command('input /checkparam <me>')
            end
        end
    end

    function M.frame()
        local out = {gear = gear}
        if base then
            out.base, out.added = base, added
        end
        out.attack, out.defense = game_att, game_def
        if next(check) then out.check = check end
        return out
    end

    windower.register_event('incoming chunk', function(id, data)
        if id == 0x061 and #data >= 0x34 then
            local b, a = {}, {}
            for i, n in ipairs(STAT_NAMES) do
                b[n] = read_u16_le(data, 0x14 + (i - 1) * 2)
                a[n] = s16(data, 0x22 + (i - 1) * 2)
            end
            base, added = b, a
            game_att = read_u16_le(data, 0x30)
            game_def = read_u16_le(data, 0x32)
        elseif id == 0x029 and #data >= 0x1A then
            local msg = read_u16_le(data, 0x18)
            if msg ~= 733 and not CHECK_MSG[msg] then return end
            local me = windower.ffxi.get_player()
            local my_id = me and me.id
            local target = read_u32_le(data, 0x08)
            if msg == 733 then
                check_subject = target
            else
                local who = (target and target ~= 0) and target or check_subject
                if who == my_id then
                    local keys = CHECK_MSG[msg]
                    check[keys[1]] = read_u32_le(data, 0x0C)
                    if keys[2] then check[keys[2]] = read_u32_le(data, 0x10) end
                    check.at = os.time()
                end
            end
            if os.clock() < quiet_until then return true end
        end
    end)

    -- In case the reply arrives as plain text instead.
    windower.register_event('incoming text', function(original)
        if os.clock() >= quiet_until or type(original) ~= 'string' then return end
        local text = original:gsub('[%z\1-\31\127]', '')
        for _, p in ipairs(CHECK_TEXT) do
            local x, y = text:match(p[1])
            if x then
                check[p[2]] = tonumber(x)
                if p[3] then check[p[3]] = tonumber(y) end
                check.at = os.time()
                return true
            end
        end
        local me = windower.ffxi.get_player()
        if me and me.name and text:match('^%s*' .. me.name .. ':%s*$') then return true end
    end)

    return M
end)()

end }
