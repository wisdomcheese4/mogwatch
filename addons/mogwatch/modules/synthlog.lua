-- MogWatch addon: Synth log (each synthesis result, materials lost, skill-ups).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.11.0', run = function(mw) setfenv(1, mw)
-- Reads the game's own result of each of your syntheses (packet 0x06F,
-- "Self Synth Result"): what was made and how many, the HQ tier, or a
-- break and which materials were lost, and any skill-ups. Each result
-- becomes an event in the frame's 'syn' part; the app keeps the log, the
-- success and HQ rates, and adds lost materials to the Counter. This only
-- reads; it sends nothing to the game.
--
--   0x06F  04 Result (0 success, 1 break, 2 interrupted, 3/4/6/7 cancelled,
--             5 break with the crystal lost)
--          05 Quality (on a success: 0 NQ, 1-3 the HQ tier)
--          06 Count   08 Item   0A Lost items (8 x item number)
--          1A four skill bytes (low 6 bits the skill)   1E four skill-up bytes (tenths)
--          22 Crystal

synth_log = (function()
    local KEEP = 10                -- events in the frame; the app keeps the history
    local session = os.time() * 1000 + math.random(0, 999)
    local events, seq = {}, 0
    local frozen, dirty = nil, true

    local function u16(data, at) local a, b = data:byte(at, at + 1); return (a or 0) + (b or 0) * 256 end

    local function name_of(id)
        local r = (game_commands and game_commands.item_res) and game_commands.item_res(id) or nil
        return r and (r.en or r.english) or nil
    end

    local function skill_id(v)
        if v >= 48 and v <= 57 then return v end
        if v >= 1 and v <= 9 then return v + 48 end       -- in case the game counts crafts from 1
        return nil
    end

    local function on_packet(data)
        if type(data) ~= 'string' or #data < 0x24 then return nil end
        local result = data:byte(5)
        local quality = data:byte(6)
        if quality and quality >= 128 then quality = quality - 256 end
        local count = data:byte(7) or 0
        local item = u16(data, 9)
        local crystal = #data >= 0x24 and u16(data, 0x23) or 0
        local e = { r = result, q = quality, n = count, at = os.time() }
        if result == 0 then
            e.it, e.name = item, name_of(item)
        end
        if result == 1 or result == 5 then
            local lost = {}
            for k = 0, 7 do
                local id = u16(data, 0x0B + k * 2)
                if id ~= 0 and id ~= 0xFFFF then
                    lost[#lost + 1] = { id = id, name = name_of(id) }
                end
            end
            e.lost = lost
            e.it, e.name = item ~= 0 and item or nil, item ~= 0 and name_of(item) or nil   -- what you were making, if the game says
        end
        local ups = {}
        for k = 0, 3 do
            local sk = skill_id((data:byte(0x1B + k) or 0) % 64)
            local up = data:byte(0x1F + k) or 0
            if sk and up > 0 then ups[#ups + 1] = { s = sk, v = up } end      -- v in tenths
        end
        if #ups > 0 then e.su = ups end
        if crystal ~= 0 then e.c, e.cn = crystal, name_of(crystal) end
        seq = seq + 1
        e.i = seq
        events[#events + 1] = e
        while #events > KEEP do table.remove(events, 1) end
        dirty = true
        if synth_log.on_result then pcall(synth_log.on_result, e) end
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
        if id == 0x06F then pcall(on_packet, data) end
    end)

    return { frame = frame, _on_packet = on_packet }
end)()

end }
