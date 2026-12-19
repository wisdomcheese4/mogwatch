-- MogWatch addon: what the Checklist needs from the game (1.12.0).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.1', run = function(mw) setfenv(1, mw)
-- The app's Checklist (mogwatch_checklist.py) shows quests, missions, key
-- items, spells and trusts as done / in progress / not started, or owned /
-- learned / missing. This sends it the game's own records, as they are:
--
--   quest and mission log   the game sends these when you zone in (packet
--                           0x056, one per log: San d'Oria quests in
--                           progress, completed, current missions...). Each
--                           is 32 bytes of bit flags or mission numbers; kept
--                           here as hex, by the log's number, and decoded by
--                           the app. Read only; nothing is asked of the game.
--   key items you have      windower.ffxi.get_key_items(), as bit flags by
--                           key item number (4096 bits).
--   spells you've learned   windower.ffxi.get_spells(), as bit flags by spell
--                           number (1024 bits): every job's spells and trusts.
--
-- Key items and spells are read again when the game sends its key item or
-- spell list (on zoning, or when one changes) and every 30 seconds. All of
-- it goes to the app when something changes, and again every 15 seconds,
-- so a newly opened app gets it soon. Nothing is sent to the game.

checklist = (function()
    local KI_BITS, SPELL_BITS = 4096, 1024
    local READ_EVERY, SEND_EVERY = 30, 15
    local logs = {}             -- log number -> hex of its 32 bytes
    local ki_hex, sp_hex = nil, nil
    local rev, frozen, sent_rev, sent_at = 0, nil, -1, -1e9
    local read_at = -1e9

    local function hex(s)
        return (s:gsub('.', function(c) return string.format('%02x', c:byte()) end))
    end

    local function bits(ids, size)
        local bytes = {}
        for i = 1, size / 8 do bytes[i] = 0 end
        for _, id in ipairs(ids) do
            if type(id) == 'number' and id >= 0 and id < size then
                local b = math.floor(id / 8) + 1
                bytes[b] = bit.bor(bytes[b], bit.lshift(1, id % 8))
            end
        end
        local parts = {}
        for i = 1, #bytes do parts[i] = string.format('%02x', bytes[i]) end
        return table.concat(parts)
    end

    local function read()
        read_at = os.clock()
        local ok, kis = pcall(windower.ffxi.get_key_items)
        if ok and type(kis) == 'table' then
            local h = bits(kis, KI_BITS)
            if h ~= ki_hex then ki_hex = h; rev = rev + 1 end
        end
        local ok2, spells = pcall(windower.ffxi.get_spells)
        if ok2 and type(spells) == 'table' then
            local ids = {}
            for id, have in pairs(spells) do
                if have and type(id) == 'number' then ids[#ids + 1] = id end
            end
            local h = bits(ids, SPELL_BITS)
            if h ~= sp_hex then sp_hex = h; rev = rev + 1 end
        end
    end

    local function on_packet(id, data)
        if id == 0x056 and #data >= 0x26 then
            local kind = data:byte(0x25) + data:byte(0x26) * 256
            local h = hex(data:sub(5, 0x24))           -- bytes 0x04-0x23
            if logs[kind] ~= h then logs[kind] = h; rev = rev + 1 end
        elseif id == 0x055 or id == 0x0AA then         -- key item log, spell list: read them soon
            read_at = os.clock() - READ_EVERY + 1
        end
    end

    local function frame()
        local now = os.clock()
        if now - read_at >= READ_EVERY then pcall(read) end
        if rev == sent_rev and now - sent_at < SEND_EVERY then return nil end
        if rev ~= sent_rev or not frozen then
            local q = {}
            for k, v in pairs(logs) do q[tostring(k)] = v end
            frozen = protocol_freeze({ r = rev, q = q, k = ki_hex, s = sp_hex })
        end
        sent_rev, sent_at = rev, now
        return frozen
    end

    windower.register_event('incoming chunk', function(id, data) if id == 0x056 or id == 0x055 or id == 0x0AA then pcall(on_packet, id, data) end end)

    return { frame = frame, _on_packet = on_packet, _read = read }
end)()

end }
