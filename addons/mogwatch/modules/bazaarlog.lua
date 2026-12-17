-- MogWatch addon: Bazaar sales log (what sold from your bazaar, to whom, for how much).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.11.1', run = function(mw) setfenv(1, mw)
-- When someone buys from your bazaar the game tells you with packet 0x10A
-- ("Bazaar Seller Info"): how many, the item and the buyer's name. It
-- doesn't repeat the price, so this remembers the prices you set: from the
-- request the game sends when you price an item (outgoing 0x10A: the
-- inventory slot and the price) and from the bazaar price Windower shows on
-- each inventory item, read every few seconds. Each sale becomes an event
-- in the frame's 'baz' part. This only reads; it sends nothing.

bazaar_log = (function()
    local KEEP = 10
    local session = os.time() * 1000 + math.random(0, 999)
    local events, seq = {}, 0
    local prices = {}              -- item id -> price each (last one seen)
    local frozen, dirty = nil, true

    local function u16(data, at) local a, b = data:byte(at, at + 1); return (a or 0) + (b or 0) * 256 end
    local function u32(data, at)
        local a, b, c, d = data:byte(at, at + 3)
        return (a or 0) + (b or 0) * 256 + (c or 0) * 65536 + (d or 0) * 16777216
    end
    local function name_of(id)
        local r = (game_commands and game_commands.item_res) and game_commands.item_res(id) or nil
        return r and (r.en or r.english) or nil
    end

    local function read_prices()
        local ok, inv = pcall(windower.ffxi.get_items, 0)
        if not ok or type(inv) ~= 'table' then return end
        for i = 1, math.min(tonumber(inv.max) or 80, 80) do
            local it = inv[i]
            if type(it) == 'table' and it.id and it.id ~= 0 and (tonumber(it.bazaar) or 0) > 0 then
                prices[it.id] = tonumber(it.bazaar)
            end
        end
    end

    -- You priced an item: outgoing 0x10A (04 inventory slot, 08 price).
    local function on_price(data)
        if type(data) ~= 'string' or #data < 12 then return end
        local slot, price = data:byte(5), u32(data, 9)
        local ok, inv = pcall(windower.ffxi.get_items, 0)
        local it = ok and type(inv) == 'table' and inv[slot] or nil
        if type(it) == 'table' and it.id and it.id ~= 0 and price > 0 then prices[it.id] = price end
    end

    -- Someone bought: incoming 0x10A (04 quantity, 08 item, 0A buyer's name).
    local function on_sale(data)
        if type(data) ~= 'string' or #data < 0x1A then return nil end
        local n, item = u32(data, 5), u16(data, 9)
        local buyer = data:sub(11, 26):match('^[^%z]*') or ''
        if item == 0 or n == 0 then return nil end
        local price = prices[item]
        seq = seq + 1
        local e = { i = seq, at = os.time(), it = item, name = name_of(item), n = n, by = buyer,
                    p = price, total = price and price * n or nil }
        events[#events + 1] = e
        while #events > KEEP do table.remove(events, 1) end
        dirty = true
        return e
    end

    local function frame()
        if seq == 0 then return nil end
        if dirty then
            dirty = false
            frozen = protocol_freeze({ s = session, e = events })
        end
        return frozen
    end

    windower.register_event('incoming chunk', function(id, data)
        if id == 0x10A then pcall(on_sale, data) end
    end)
    windower.register_event('outgoing chunk', function(id, data)
        if id == 0x10A then pcall(on_price, data) end
    end)
    local next_read = 0
    windower.register_event('prerender', function()
        local now = os.clock()
        if now < next_read then return end
        next_read = now + 5
        pcall(read_prices)
    end)

    return { frame = frame, _on_sale = on_sale, _on_price = on_price, _prices = prices }
end)()

end }
