-- MogWatch addon: Inventory: every bag and free slots.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- ---------------------------------------------------------------------------
-- Shared bag reader (used by the Inventory tab and Counter)
-- ---------------------------------------------------------------------------
-- Reading a bag copies all its items out of game memory into Lua tables,
-- on the game's own thread, so reading every bag every second makes the
-- game hitch. Instead, once a second this re-reads your inventory (where
-- drops land) and the temporary items bag (small, and Counter waits on
-- it) plus the next few other bags in turn, so every bag is fresh
-- within a few seconds. A full read (every bag at once, which also gives
-- gil) happens at the start, after zoning and every 5 minutes; it used to
-- be every 30 seconds, but copying every bag in one go made the game hitch
-- (1.12.2). Gil in between comes from the game's own item packets.
bags = (function()
    local IDS = {
        { 0, 'inventory' }, { 1, 'safe' }, { 2, 'storage' }, { 3, 'temporary' }, { 4, 'locker' },
        { 5, 'satchel' }, { 6, 'sack' }, { 7, 'case' }, { 8, 'wardrobe' }, { 9, 'safe2' },
        { 10, 'wardrobe2' }, { 11, 'wardrobe3' }, { 12, 'wardrobe4' }, { 13, 'wardrobe5' },
        { 14, 'wardrobe6' }, { 15, 'wardrobe7' }, { 16, 'wardrobe8' },
    }
    local TEMPORARY = 4             -- IDS[4]: the temporary items bag
    local OTHERS_PER_TICK = 3
    local FULL_EVERY = 300
    local data, stamp = {}, {}
    local gil = nil
    local pos, sweeps = 1, 0
    local last_tick, last_full = -1e9, -1e9

    local function store(key, bag)
        data[key] = type(bag) == 'table' and bag or nil
        stamp[key] = (stamp[key] or 0) + 1
    end

    local function full_read()
        local ok, items = pcall(windower.ffxi.get_items)
        if not ok or type(items) ~= 'table' then return false end
        gil = tonumber(items.gil) or gil
        for _, b in ipairs(IDS) do store(b[2], items[b[2]]) end
        sweeps = sweeps + 1
        return true
    end

    local function read_one(b)
        local ok, bag = pcall(windower.ffxi.get_items, b[1])
        store(b[2], ok and bag or nil)
    end

    -- Call as often as you like; does its work at most once a second.
    local function tick()
        local now = os.clock()
        if now - last_tick < 1.0 and now >= last_tick then return end
        last_tick = now
        if now - last_full >= FULL_EVERY or now < last_full then
            last_full = now
            if full_read() then return end
        end
        read_one(IDS[1])
        read_one(IDS[TEMPORARY])
        for _ = 1, OTHERS_PER_TICK do
            pos = pos + 1
            if pos == TEMPORARY then pos = pos + 1 end
            if pos > #IDS then
                pos = 2
                sweeps = sweeps + 1
            end
            read_one(IDS[pos])
        end
    end

    windower.register_event('zone change', function() last_full, last_tick = -1e9, -1e9 end)
    -- Gil is item 65535 in your inventory's slot 0: the game sends it in an
    -- Item Assign (0x01F) or Item Update (0x020) whenever it changes.
    -- Only those with item 65535 are parsed (the item id is at 0x08 in
    -- 0x01F and at 0x0C in 0x020), as zoning brings hundreds of the rest.
    windower.register_event('incoming chunk', function(id, data)
        if (id ~= 0x01F and id ~= 0x020) or not packets or type(data) ~= 'string' then return end
        local at = (id == 0x01F) and 9 or 13
        if data:byte(at) ~= 0xFF or data:byte(at + 1) ~= 0xFF then return end
        local ok, p = pcall(packets.parse, 'incoming', data)
        if ok and type(p) == 'table' and p['Item'] == 65535 and p['Bag'] == 0 and tonumber(p['Count']) then
            gil = tonumber(p['Count'])
        end
    end)
    return {
        ids = IDS,
        tick = tick,
        get = function(key) return data[key] end,
        stamp = function(key) return stamp[key] or 0 end,
        gil = function() return gil end,
        sweeps = function() return sweeps end,
    }
end)()

-- ---------------------------------------------------------------------------
-- Inventory
-- ---------------------------------------------------------------------------
-- Every bag the game client knows about (inventory, Mog Safe, Storage,
-- Mog Locker, Satchel, Sack, Case, Wardrobes) with its items and free
-- slots. A whole inventory is too big for one status frame, so each frame
-- carries ONE bag: a bag that just changed goes first, otherwise the next
-- bag in turn, once a second. The app puts the bags back together.
inventory = (function()
    local BAGS = {
        { 'inventory', 'Inventory' }, { 'safe', 'Mog Safe' }, { 'safe2', 'Mog Safe 2' },
        { 'storage', 'Storage' }, { 'locker', 'Mog Locker' }, { 'satchel', 'Mog Satchel' },
        { 'sack', 'Mog Sack' }, { 'case', 'Mog Case' }, { 'wardrobe', 'Mog Wardrobe' },
        { 'wardrobe2', 'Mog Wardrobe 2' }, { 'wardrobe3', 'Mog Wardrobe 3' }, { 'wardrobe4', 'Mog Wardrobe 4' },
        { 'wardrobe5', 'Mog Wardrobe 5' }, { 'wardrobe6', 'Mog Wardrobe 6' }, { 'wardrobe7', 'Mog Wardrobe 7' },
        { 'wardrobe8', 'Mog Wardrobe 8' },
    }
    local built = {}         -- bag key -> encoded bag (sent as is, so unchanged frames stay identical)
    local sigs = {}          -- bag key -> signature, to notice changes
    local queue = {}         -- bag keys waiting to go out first (they changed)
    local turn = 0
    local current = nil      -- the bag riding the frames right now
    local last_scan, last_turn = -10, -10
    local gil, order = 0, {}

    local res_items
    local function item_res(id)
        if not res_items then
            local ok, r = pcall(require, 'resources')
            res_items = ok and r and r.items or {}
        end
        return res_items[id]
    end
    local function item_name(id, it)
        return it and (it.english or it.en or it.name) or ('Item #' .. tostring(id))
    end

    -- Close to the game's own sort: usable items (crystals, food, medicine,
    -- scrolls) first, then weapons (main, sub, ranged, ammo), then armor in
    -- the equipment screen's order (head to feet), then everything else;
    -- by item number within each group.
    local SLOT_ORDER = { [0] = 0, [1] = 1, [2] = 2, [3] = 3, [4] = 4, [9] = 5, [11] = 6, [12] = 7, [5] = 8,
                         [6] = 9, [13] = 10, [14] = 11, [15] = 12, [10] = 13, [7] = 14, [8] = 15 }
    local function sort_key(id, it)
        local group, sub = 4, 0
        if it and it.category == 'Usable' then
            group = 1
        elseif it and (it.category == 'Weapon' or it.category == 'Armor') then
            group = it.category == 'Weapon' and 2 or 3
            sub = 19
            for slot in pairs(game_commands.slot_set(it)) do
                local o = SLOT_ORDER[slot]
                if o and o < sub then sub = o end
            end
        end
        return (group * 20 + sub) * 100000 + id
    end
    inventory_sort_key = sort_key

    local seen = {}          -- bag key -> the reader's stamp when last looked at
    local bag_info, bag_info_at = nil, -1e9

    local function scan()
        bags.tick()
        local now = os.clock()
        if now - bag_info_at >= 30 or now < bag_info_at then
            bag_info_at = now
            local ok_info, info = pcall(windower.ffxi.get_bag_info)
            bag_info = ok_info and info or nil
        end
        local info = bag_info
        gil = bags.gil() or gil
        order = {}
        for _, b in ipairs(BAGS) do
            local key, label = b[1], b[2]
            local bag = bags.get(key)
            local binfo = info and info[key] or nil
            local enabled = type(bag) == 'table' and bag.enabled ~= false
            if binfo and binfo.enabled == false then enabled = false end
            if enabled and seen[key] == bags.stamp(key) and built[key] then
                order[#order + 1] = key      -- not re-read since last time: nothing to redo
            elseif enabled then
                seen[key] = bags.stamp(key)
                local max = tonumber(type(bag) == 'table' and bag.max) or (binfo and tonumber(binfo.max)) or 80
                local list, sig, used = {}, max, 0
                for i = 1, math.min(max, 80) do
                    local it = bag[i]
                    if type(it) == 'table' and it.id and it.id ~= 0 and it.id ~= 65535 then
                        used = used + 1
                        local n = tonumber(it.count) or 1
                        local r = item_res(it.id)
                        -- name, count, item number, what the app may offer
                        -- ('e' equip, 'u' use), the slots it goes in,
                        -- where it sits in the bag (for moving and tossing),
                        -- its bazaar price (0: not in your bazaar; bazaarcmd.lua)
                        -- and where it sorts
                        local acts = game_commands.item_actions(r)
                        local bz = tonumber(it.bazaar) or 0
                        list[#list + 1] = { item_name(it.id, r), n, it.id, acts,
                                            acts:find('e', 1, true) and game_commands.item_slots(r) or '',
                                            i, bz, k = sort_key(it.id, r) * 100 + i }
                        sig = (sig * 31 + it.id * 7 + n + i + bz % 1000003) % 2147483647
                    end
                end
                order[#order + 1] = key
                if sigs[key] ~= sig then
                    sigs[key] = sig
                    table.sort(list, function(a, b) return a.k < b.k end)
                    for _, entry in ipairs(list) do entry.k = nil end
                    -- encoded once, then reused as is while it rides the frames
                    built[key] = protocol_freeze({ b = key, n = label, max = max, used = used, it = list })
                    queue[#queue + 1] = key
                end
            else
                built[key], sigs[key], seen[key] = nil, nil, nil
            end
        end
    end

    -- The bag for this frame.
    local function frame()
        local now = os.clock()
        if now - last_scan >= 1.0 then
            last_scan = now
            pcall(scan)
        end
        if (now - last_turn >= 1.0 or not current) and #order > 0 then
            last_turn = now
            local key = table.remove(queue, 1)
            while key and not built[key] do key = table.remove(queue, 1) end
            if not key then
                turn = turn % #order + 1
                key = order[turn]
            end
            current = built[key]
        end
        if not current then return nil end
        return { bag = current, bags = order, gil = gil }
    end

    windower.register_event('zone change', function() last_scan = -10; bag_info_at = -1e9 end)
    return { frame = frame, _scan = scan }
end)()

end }
