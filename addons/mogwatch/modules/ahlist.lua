-- MogWatch addon: Auction House listings (what you've put up, and whether it sold).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.10.0', run = function(mw) setfenv(1, mw)
-- The game describes each of your (up to seven) auction listings in packet
-- 0x04C when you put an item up and when you open "Sales status" at an
-- Auction House counter (types 0x0A, 0x0B and 0x0D):
--     05 slot   14 status (3 on auction, 10 sold, 11 not sold)
--     28 item   2A how many   2C price   38 when it was listed (for a sold
--     slot the game sends another time, it seems when it sold; the app keeps
--     the listing's own time)
-- The delivery box (packet 0x04B) is read too: what arrives, from whom,
-- so the app can match gil from a sale, or an unsold item coming back, to a
-- listing. Everything goes in the frame's 'ahl' part; the app keeps the
-- history for each character. This only reads; it sends nothing.

ah_listings = (function()
    local STATUS = { [0x02] = 'placing', [0x03] = 'on', [0x0A] = 'sold', [0x0B] = 'unsold', [0x10] = 'checking' }
    local slots = {}               -- slot (0-6) -> listing
    local empty = {}               -- slot (0-6) -> true once the game shows it empty (taken down or collected)
    local box, box_seq = {}, 0     -- recent delivery box arrivals
    local stamp, frozen = 0, nil

    local function u16(data, at) local a, b = data:byte(at, at + 1); return (a or 0) + (b or 0) * 256 end
    local function u32(data, at)
        local a, b, c, d = data:byte(at, at + 3)
        return (a or 0) + (b or 0) * 256 + (c or 0) * 65536 + (d or 0) * 16777216
    end
    local function name_of(id)
        if id == 0xFFFF then return 'Gil' end
        local r = (game_commands and game_commands.item_res) and game_commands.item_res(id) or nil
        return r and (r.en or r.english) or nil
    end
    local function changed() stamp = stamp + 1; frozen = nil end

    local function on_ah(data)
        if type(data) ~= 'string' or #data < 0x3C then return nil end
        local kind = data:byte(5)
        if kind ~= 0x0A and kind ~= 0x0B and kind ~= 0x0D then return nil end
        local slot = data:byte(6)
        if not slot or slot > 6 then return nil end
        local status = STATUS[data:byte(0x15)]
        local item = u16(data, 0x29)
        if item == 0 or not status then
            if slots[slot] or not empty[slot] then slots[slot] = nil; empty[slot] = true; changed() end   -- an empty slot
            return nil
        end
        local l = { s = slot, st = status, it = item, name = name_of(item), n = data:byte(0x2B) or 1,
                    p = u32(data, 0x2D), t = u32(data, 0x39), seen = os.time() }
        empty[slot] = nil                -- filled again (the change below is sent)
        local old = slots[slot]
        if not old or old.st ~= l.st or old.it ~= l.it or old.p ~= l.p or old.t ~= l.t or old.n ~= l.n then
            slots[slot] = l
            changed()
        end
        return l
    end

    -- Delivery box: types 0x01 (slot info) and 0x06 (a new item) carry the
    -- sender (0x14), the item (0x30) and how many (0x38).
    local function on_box(data)
        if type(data) ~= 'string' or #data < 0x3C then return nil end
        local kind = data:byte(5)
        if kind ~= 0x01 and kind ~= 0x06 then return nil end
        local item = u16(data, 0x31)
        if item == 0 then return nil end
        local from = data:sub(0x15, 0x24):match('^[^%z]*') or ''
        local e = { it = item, name = name_of(item), n = u16(data, 0x39), v = u32(data, 0x35), from = from,
                    t = u32(data, 0x29), at = os.time() }
        for _, b in ipairs(box) do
            if b.it == e.it and b.t == e.t and b.from == e.from and b.n == e.n then return nil end    -- seen it
        end
        box_seq = box_seq + 1
        e.i = box_seq
        box[#box + 1] = e
        while #box > 20 do table.remove(box, 1) end
        changed()
        return e
    end

    local function frame()
        if stamp == 0 then return nil end
        if not frozen then
            local list = {}
            local gone = {}
            for s = 0, 6 do
                if slots[s] then list[#list + 1] = slots[s] elseif empty[s] then gone[#gone + 1] = s end
            end
            frozen = protocol_freeze({ s = stamp, l = list, d = box, x = gone })
        end
        return frozen
    end

    windower.register_event('incoming chunk', function(id, data)
        if id == 0x04C then pcall(on_ah, data)
        elseif id == 0x04B then pcall(on_box, data) end
    end)

    return { frame = frame, _on_ah = on_ah, _on_box = on_box }
end)()

end }
