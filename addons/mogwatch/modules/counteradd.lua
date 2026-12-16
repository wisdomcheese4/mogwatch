-- MogWatch addon: Counter adds from your inventory count (1.11.0).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.11.0', run = function(mw) setfenv(1, mw)
-- Counter used to add one for each drop message ("Brian obtains a Beastcoin.").
-- When a lot drops at once some of those lines never reach the addon, so
-- Counter missed counts. Now it watches how many of each tracked item are in
-- your inventory (and the temporary-items bag) and adds however much that
-- went up.
--
-- A rise isn't added when it comes from:
--   * buying: Auction House, NPC shop, a player's bazaar
--   * a trade with another player, or trading items to an NPC (what it
--     hands back or gives you)
--   * taking items out of the delivery box
--   * moving items in from the Mog Safe, Satchel, Sack, Case, Wardrobes or
--     any other bag, or from storage through the Porter Moogle
--   * synthesis (and desynthesis) results
-- These are told apart by the packets the game sends for them (the bag move
-- request names the item; the others mark a few seconds as "not a drop").
--
-- Where a rise counts comes from the messages: a party drop ("Brian obtains
-- a Beastcoin.") counts under Drops, an item you obtain (Obtained:, You
-- obtain, steals) under Personal, never both. Each message says what to
-- expect; the rise that matches it counts there. A rise with more than the
-- messages said (some of a burst's messages never arrived) counts where this
-- stay's last message for that item said; a rise no message ever explained
-- counts only if the item is on just one list. A rise waits a few seconds
-- for its message, and a message a few more for its rise.
--
-- Each item counts once, and never more than the inventory went up: only
-- what goes past the highest the count has been lately counts, message or
-- not (so a stack the game takes away and puts back -- merging stacks when
-- it sorts, an NPC handing back what you tried to trade -- isn't counted
-- again), and a message never counts more than it said. A lower count is
-- the new mark straight away when you just used, dropped, sold, traded or
-- moved items out (the game was asked to), or else once it has stayed lower
-- for DIP_HOLD seconds.
--
-- The drop messages still decide which items get added to the Counter's list
-- (only with Drop / Personal on, as before). Gil and key items still come
-- from the messages (they aren't in a bag), and so does anything that isn't
-- an item at all.
--
-- counter.lua calls counter_add.saw(...) each time it reads the bags and
-- counter_add.expect(name, list, n) for each drop message. This only reads:
-- it sends nothing to the game and writes nothing to the chat log.

counter_add = (function()
    local DROP_BAGS = { inventory = true, temporary = true }    -- where drops land
    local SKIP_FOR = 8            -- seconds after a buy / trade / delivery box / move packet
    local SYNTH_FOR = 30          -- from starting a synth until its result comes in
    local SETTLE_FOR = 15         -- after zoning or logging in, while the bags load
    local MSG_WAIT = 5            -- a rise waits this long for its message
    local EXPECT_FOR = 20         -- a message waits this long for its rise
    local DIP_HOLD = 5            -- a lower count is real once it lasts this long
    local GONE_FOR = 4            -- after a use / drop / sell / trade / move request

    local last = nil              -- raw item name -> count in the drop bags, last read
    local top = {}                -- raw item name -> the highest count lately (see DIP_HOLD)
    local low_since = {}          -- raw item name -> since when it's been below `top`
    local gone_until = -1e9       -- a lower count until then is real (items used, sold...)
    local settle_until = -1e9
    local skip_all_until = -1e9   -- buying, trading, delivery box, synthesis, Porter Moogle
    local skip_name_until = {}    -- raw item name -> until (moved in from another bag)
    local held = {}               -- name -> { key, n, at, single, keys }: rises waiting for a message
    local expect = {}             -- name -> { { list, n, at }, ... }: messages waiting for a rise
    local recent = {}             -- name -> list of this stay's last message for it
    local moogle = false          -- talking to the Porter Moogle (storage slips)
    local gain_fn = nil           -- counter.lua's gain(name, n, list)

    local function now() return os.clock() end

    local function raw_name(id)
        local r = id and res and res.items and res.items[id]
        return r and (r.name_log or r.name) or nil
    end

    local function skip_all(seconds, t)
        t = t or now()
        if t + seconds > skip_all_until then skip_all_until = t + seconds end
    end

    -- Counts in the drop bags from counter.lua's per-bag counts.
    local function drop_counts(per_bag)
        local out, any = {}, false
        for key in pairs(DROP_BAGS) do
            for name, n in pairs(per_bag[key] or {}) do
                out[name] = (out[name] or 0) + n
                any = true
            end
        end
        return out, any
    end

    local function give(name, n, list)
        if n > 0 and list and gain_fn then gain_fn(name, n, list) end
    end

    local function drop_held(h)
        for _, k in ipairs(h.keys) do
            if held[k] == h then held[k] = nil end
        end
    end

    -- `up` more of an item came in: what messages said to expect counts where
    -- they said; the rest waits for its message.
    -- `extra`: how much of it is past the highest the count has been
    -- lately: only that much can count.
    local function rose(key, up, t, single, names, extra)
        up = math.min(up, extra or up)
        if up <= 0 then return end
        for _, nm in ipairs(names) do
            local list = expect[nm]
            while list and up > 0 and #list > 0 do
                local e = list[1]
                local use = math.min(e.n, up)
                give(key, use, e.list)
                e.n, up = e.n - use, up - use
                if e.n <= 0 then table.remove(list, 1) end
            end
        end
        if up <= 0 then return end
        local h = held[key]
        if h then
            h.n, h.at = h.n + up, t
            return
        end
        h = { key = key, n = up, at = t, single = single, keys = {} }
        for _, nm in ipairs(names) do
            if not held[nm] then
                held[nm] = h
                h.keys[#h.keys + 1] = nm
            end
        end
    end

    local M = {}

    -- per_bag: bag key -> { raw name -> count }; tracked(raw) -> the name it's
    -- on the Counter under (or nil) and its list when it's on just one;
    -- gain(name, n, list) adds to that list; norm(raw) -> the name a message
    -- gives it ("Beastcoin" for "beastcoin").
    function M.saw(per_bag, tracked, gain, norm, t)
        t = t or now()
        gain_fn = gain
        local counts, any = drop_counts(per_bag or {})
        -- An empty inventory read is a bag that hasn't loaded (zoning): keep
        -- the last counts instead of taking everything as new later.
        if not any and last and next(last) then return end
        if last == nil or t < settle_until then
            last, top, low_since = counts, {}, {}
            for name, n in pairs(counts) do top[name] = n end
            return
        end
        local skipping = t < skip_all_until or moogle
        for name, n in pairs(counts) do
            local up = n - (last[name] or 0)
            local mark = math.max(top[name] or 0, last[name] or 0)
            if up > 0 and not skipping and not ((skip_name_until[name] or -1e9) > t) then
                local as, single = tracked(name)
                local other = norm and norm(name) or name
                local key = as or other
                local names = { key }
                if other ~= key then names[#names + 1] = other end
                if name ~= key and name ~= other then names[#names + 1] = name end
                rose(key, up, t, single, names, math.max(0, n - mark))
            end
        end
        -- The highest count lately: up at once, down only after DIP_HOLD.
        for name, n in pairs(counts) do
            if n >= (top[name] or 0) then
                top[name], low_since[name] = n, nil
            else
                low_since[name] = low_since[name] or t
                if t < gone_until or t - low_since[name] >= DIP_HOLD then top[name], low_since[name] = n, nil end
            end
        end
        for name in pairs(top) do
            if not counts[name] then
                low_since[name] = low_since[name] or t
                if t < gone_until or t - low_since[name] >= DIP_HOLD then top[name], low_since[name] = nil, nil end
            end
        end
        last = counts
        -- Rises no message came for: where this stay's last message for the
        -- item said, or its only list.
        for _, h in pairs(held) do
            if t - h.at > MSG_WAIT then
                local list = recent[h.key]
                if not list then
                    for _, k in ipairs(h.keys) do list = list or recent[k] end
                end
                give(h.key, h.n, list or h.single)
                drop_held(h)
            end
        end
        for nm, list in pairs(expect) do
            for i = #list, 1, -1 do
                if t - list[i].at > EXPECT_FOR then table.remove(list, i) end
            end
            if #list == 0 then expect[nm] = nil end
        end
        for name, u in pairs(skip_name_until) do
            if u <= t then skip_name_until[name] = nil end
        end
    end

    -- A drop message: `n` of `name` for `list` ('drop', 'personal', 'ammo').
    -- What already rose and is waiting counts now; the rest waits for its rise.
    function M.expect(name, list, n, t)
        t = t or now()
        n = n or 1
        recent[name] = list
        local h = held[name]
        if h then
            local use = math.min(h.n, n)
            give(h.key, use, list)
            h.n, n = h.n - use, n - use
            if h.n <= 0 then drop_held(h) end
        end
        if n > 0 then
            expect[name] = expect[name] or {}
            table.insert(expect[name], { list = list, n = n, at = t })
        end
    end

    -- True once the counts can be trusted (read at least once, not zoning).
    function M.ready(t)
        return last ~= nil and (t or now()) >= settle_until
    end

    function M.settle(t)
        settle_until = (t or now()) + SETTLE_FOR
        held, expect, recent = {}, {}, {}
    end

    -- For the tests and the packet handlers below.
    M.skip_all = skip_all
    function M.gone(t)
        gone_until = (t or now()) + GONE_FOR
    end
    function M.skip_name(raw, t)
        if raw then skip_name_until[raw] = (t or now()) + SKIP_FOR end
    end
    function M.set_moogle(on)
        local was = moogle
        moogle = on and true or false
        return was
    end
    function M.reset()
        last, settle_until, skip_all_until, skip_name_until = nil, -1e9, -1e9, {}
        top, low_since, gone_until = {}, {}, -1e9
        held, expect, recent, moogle = {}, {}, {}, false
    end
    M.raw_name = raw_name
    M.SKIP_FOR, M.SYNTH_FOR, M.SETTLE_FOR, M.MSG_WAIT, M.DIP_HOLD = SKIP_FOR, SYNTH_FOR, SETTLE_FOR, MSG_WAIT, DIP_HOLD
    return M
end)()

-- Packets that mean "this rise isn't a drop".
local SKIP_OUT = {
    [0x04D] = true,                                   -- delivery box
    [0x04E] = true,                                   -- Auction House
    [0x083] = true,                                   -- buying from an NPC shop
    [0x106] = true,                                   -- buying from a player's bazaar
    [0x032] = true, [0x033] = true, [0x034] = true,   -- trading with a player
    [0x036] = true,                                   -- trading items to an NPC
}
-- Packets that ask the game to take items away: a lower count after one is
-- real straight away (see DIP_HOLD).
local GONE_OUT = {
    [0x028] = true,                                   -- dropping (tossing) an item
    [0x029] = true,                                   -- moving an item to another bag
    [0x037] = true,                                   -- using an item
    [0x084] = true, [0x085] = true,                   -- selling to an NPC shop
    [0x04D] = true, [0x04E] = true,                   -- delivery box, Auction House
    [0x032] = true, [0x033] = true, [0x034] = true,   -- trading with a player
    [0x036] = true,                                   -- trading items to an NPC
    [0x096] = true,                                   -- synthesis uses its materials
}
local SKIP_IN = {
    [0x04B] = true,                                   -- delivery box
    [0x04C] = true,                                   -- Auction House
    [0x03F] = true,                                   -- NPC shop: bought
    [0x106] = true,                                   -- bazaar: bought
    [0x021] = true, [0x022] = true, [0x023] = true, [0x025] = true,   -- trading with a player
}

windower.register_event('outgoing chunk', function(id, data)
    if GONE_OUT[id] then counter_add.gone() end
    if SKIP_OUT[id] then
        counter_add.skip_all(counter_add.SKIP_FOR)
    elseif id == 0x096 then                           -- starting a synth (or desynth)
        counter_add.skip_all(counter_add.SYNTH_FOR)
    elseif id == 0x029 then                           -- moving an item between bags
        local bag, index = data:byte(9), data:byte(11)
        if bag and index then
            local ok, item = pcall(windower.ffxi.get_items, bag, index)
            if ok and type(item) == 'table' then
                counter_add.skip_name(counter_add.raw_name(item.id))
            end
        end
    end
end)

windower.register_event('incoming chunk', function(id, data)
    if id == 0x10A then counter_add.gone() end         -- someone bought from your bazaar
    if SKIP_IN[id] then
        counter_add.skip_all(counter_add.SKIP_FOR)
    elseif id == 0x06F then                           -- synth result: a few more seconds for the item
        counter_add.skip_all(counter_add.SKIP_FOR)
    elseif id == 0x032 or id == 0x034 then            -- talking to an NPC
        local a, b, c, d = data:byte(5, 8)
        local npc = (a or 0) + (b or 0) * 256 + (c or 0) * 65536 + (d or 0) * 16777216
        local ok, mob = pcall(windower.ffxi.get_mob_by_id, npc)
        if ok and type(mob) == 'table' and mob.name == 'Porter Moogle' then
            counter_add.set_moogle(true)
        end
    elseif id == 0x052 then                           -- the NPC let you go
        if counter_add.set_moogle(false) then          -- after the Porter Moogle: a few more seconds
            counter_add.skip_all(counter_add.SKIP_FOR)
        end
    end
end)

windower.register_event('zone change', function() counter_add.set_moogle(false); counter_add.settle() end)
windower.register_event('login', function() counter_add.settle() end)

-- Counter reads the bags only when its numbers are asked for; read them every
-- second here too, so counts keep coming while the app is closed.
local next_read = 0
windower.register_event('prerender', function()
    local t = os.clock()
    if t < next_read and t >= next_read - 2 then return end
    next_read = t + 1
    if counter_refresh_inventory then pcall(counter_refresh_inventory) end
end)

end }
