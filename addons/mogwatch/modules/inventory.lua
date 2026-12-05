-- MogWatch addon: Inventory: every bag and free slots.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.4.0', run = function(mw) setfenv(1, mw)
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
    local function item_name(id)
        if not res_items then
            local ok, r = pcall(require, 'resources')
            res_items = ok and r and r.items or {}
        end
        local it = res_items[id]
        return it and (it.english or it.name) or ('Item #' .. tostring(id))
    end

    local function scan()
        local ok, items = pcall(windower.ffxi.get_items)
        if not ok or type(items) ~= 'table' then return end
        local ok_info, info = pcall(windower.ffxi.get_bag_info)
        if not ok_info then info = nil end
        gil = tonumber(items.gil) or gil
        order = {}
        for _, b in ipairs(BAGS) do
            local key, label = b[1], b[2]
            local bag = items[key]
            local binfo = info and info[key] or nil
            local enabled = type(bag) == 'table' and bag.enabled ~= false
            if binfo and binfo.enabled == false then enabled = false end
            if enabled then
                local max = tonumber(type(bag) == 'table' and bag.max) or (binfo and tonumber(binfo.max)) or 80
                local list, sig, used = {}, max, 0
                for i = 1, math.min(max, 80) do
                    local it = bag[i]
                    if type(it) == 'table' and it.id and it.id ~= 0 and it.id ~= 65535 then
                        used = used + 1
                        local n = tonumber(it.count) or 1
                        list[#list + 1] = { item_name(it.id), n }
                        sig = (sig * 31 + it.id * 7 + n + i) % 2147483647
                    end
                end
                order[#order + 1] = key
                if sigs[key] ~= sig then
                    sigs[key] = sig
                    built[key] = { b = key, n = label, max = max, used = used, it = list }
                    queue[#queue + 1] = key
                end
            else
                built[key], sigs[key] = nil, nil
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

    windower.register_event('zone change', function() last_scan = -10 end)
    return { frame = frame, _scan = scan }
end)()

end }
