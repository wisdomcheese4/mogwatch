-- MogWatch addon: Treasure pool.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.10.0', run = function(mw) setfenv(1, mw)
-- ---------------------------------------------------------------------------
-- Treasure pool
-- ---------------------------------------------------------------------------
-- What's in the pool, who has lotted or passed on each item, and how long
-- until it drops. Built from two server packets:
--   0x0D2  an item came into the pool (slot, item, count, when it dropped)
--   0x0D3  someone lotted or passed on a slot, or the item left the pool
--          (given to the highest lotter, or lost to the floor)
-- Items stay in the pool for 5 minutes (sooner when it fills up).
treasure = (function()
    local POOL_SECONDS = 300
    local pool = {}       -- slot -> {item, name, count, ts, lots = {name -> lot (-1 = pass)}, order = {names}, hi, hilot}
    local recent = {}     -- {name, count, winner, lot, at} items that just left the pool

    local res_items
    local function item_name(id)
        if not res_items then
            local ok, r = pcall(require, 'resources')
            res_items = ok and r and r.items or {}
        end
        local it = res_items[id]
        return it and (it.english or it.name) or ('Item #' .. tostring(id))
    end

    local function clean(name)
        if type(name) ~= 'string' then return nil end
        name = name:gsub('%z.*$', '')
        return name ~= '' and name or nil
    end

    local function on_found(p)
        local slot, item = p['Index'], p['Item']
        if not slot or not item or item == 0 then return end
        local ts = tonumber(p['Timestamp']) or 0
        local now = os.time()
        -- The drop time comes from the server's clock; if it's far off from
        -- this PC's, count from when the item showed up instead.
        if ts <= 0 or ts > now + 60 or ts < now - POOL_SECONDS - 60 then ts = now end
        local old = pool[slot]
        if old and old.item == item and math.abs(old.ts - ts) < 5 then return end
        pool[slot] = { item = item, name = item_name(item), count = math.max(1, tonumber(p['Count']) or 1),
                       ts = ts, lots = {}, order = {} }
    end

    local function on_lot(p)
        local slot = p['Index']
        local e = slot and pool[slot]
        local who = clean(p['Current Lotter Name'])
        local lot = tonumber(p['Current Lot'])
        if e and who and lot then
            if not e.lots[who] then e.order[#e.order + 1] = who end
            e.lots[who] = (lot == 0xFFFF) and -1 or lot
        end
        local hi, hilot = clean(p['Highest Lotter Name']), tonumber(p['Highest Lot'])
        if e and hi and hilot and hilot > 0 and hilot ~= 0xFFFF then
            e.hi, e.hilot = hi, hilot
            if not e.lots[hi] then e.order[#e.order + 1] = hi; e.lots[hi] = hilot end
        end
        local drop = tonumber(p['Drop']) or 0
        if drop ~= 0 and e then
            local winner = (drop == 1) and (hi or e.hi or who) or nil
            table.insert(recent, 1, { name = e.name, count = e.count, winner = winner,
                                      lot = winner and (hilot ~= 0xFFFF and hilot or e.hilot) or nil, at = os.time() })
            while #recent > 8 do table.remove(recent) end
            pool[slot] = nil
        end
    end

    local function status()
        local now = os.time()
        local items = {}
        for slot, e in pairs(pool) do
            local left = e.ts + POOL_SECONDS - now
            if left < -30 then
                pool[slot] = nil      -- missed its drop message
            else
                local lots = {}
                for _, who in ipairs(e.order) do
                    local lot = e.lots[who]
                    lots[#lots + 1] = (lot == -1) and { n = who, pass = true } or { n = who, lot = lot }
                end
                items[#items + 1] = { slot = slot, item = e.item, name = e.name, count = e.count,
                                      left = math.max(0, left), lots = lots,
                                      hi = e.hi, hilot = e.hilot }
            end
        end
        table.sort(items, function(a, b) return a.left < b.left end)
        local done = {}
        for _, r in ipairs(recent) do
            if now - r.at <= 60 then
                done[#done + 1] = { name = r.name, count = r.count, winner = r.winner, lot = r.lot, ago = now - r.at }
            end
        end
        return { pool = items, recent = done }
    end

    windower.register_event('incoming chunk', function(id, original)
        if (id ~= 0x0D2 and id ~= 0x0D3) or not packets then return end
        local ok, packet = pcall(packets.parse, 'incoming', original)
        if not ok or not packet then return end
        if id == 0x0D2 then pcall(on_found, packet) else pcall(on_lot, packet) end
    end)
    windower.register_event('zone change', function()
        pool = {}       -- the game sends the pool again after zoning
    end)

    return { status = status, _found = on_found, _lot = on_lot,
             _reset = function() pool, recent = {}, {} end }
end)()

end }
