-- MogWatch addon: Craft skills (each craft's level, rank and cap).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.1', run = function(mw) setfenv(1, mw)
-- The game sends every skill in packet 0x062 ("Skills Update") when you log
-- in, zone and level a skill. The crafts are ten two-byte entries from
-- offset 0xE0, in skill order (48 Fishing, 49 Woodworking ... 56 Cooking,
-- 57 Synergy): bits 0-4 the guild rank, bits 5-14 the level, bit 15 set
-- when the skill is capped for your rank. The frame's 'csk' part carries
-- them; the app adds the skill-ups from the synth log (synthlog.lua) to
-- show progress to the next level. This only reads.

craft_skills = (function()
    local skills = nil             -- skill id -> { lv =, rk =, cap = }
    local stamp, frozen = 0, nil

    local function on_packet(data)
        if type(data) ~= 'string' or #data < 0xE0 + 20 then return false end
        local out = {}
        for k = 0, 9 do
            local a, b = data:byte(0xE1 + k * 2, 0xE2 + k * 2)
            local v = (a or 0) + (b or 0) * 256
            out[48 + k] = { lv = math.floor(v / 32) % 1024, rk = v % 32, cap = math.floor(v / 32768) % 2 == 1 }
        end
        skills = out
        stamp = stamp + 1
        frozen = nil
        return true
    end

    -- Until a 0x062 arrives (the addon was reloaded), the levels the game
    -- client already knows, if Windower has them.
    local NAMES = { [48] = 'fishing', [49] = 'woodworking', [50] = 'smithing', [51] = 'goldsmithing',
                    [52] = 'clothcraft', [53] = 'leathercraft', [54] = 'bonecraft', [55] = 'alchemy',
                    [56] = 'cooking', [57] = 'synergy' }
    local function from_player()
        local ok, p = pcall(windower.ffxi.get_player)
        local sk = ok and type(p) == 'table' and type(p.skills) == 'table' and p.skills or nil
        if not sk then return false end
        local out, any = {}, false
        for id, key in pairs(NAMES) do
            local lv = tonumber(sk[key])
            if lv then out[id] = { lv = lv }; any = true end
        end
        if not any then return false end
        skills = out
        stamp = stamp + 1
        frozen = nil
        return true
    end

    local next_try = 0
    local function frame()
        if not skills then
            if os.clock() < next_try then return nil end
            next_try = os.clock() + 10
            local _ok = windower.packets and windower.packets.last_incoming
                and pcall(function() return on_packet(windower.packets.last_incoming(0x062)) end)
            if not skills then from_player() end
            if not skills then return nil end
        end
        if not frozen then
            local list = {}
            for id = 48, 57 do
                local s = skills[id]
                if s then list[#list + 1] = { id = id, lv = s.lv, rk = s.rk, cap = s.cap } end
            end
            frozen = protocol_freeze({ s = stamp, k = list })
        end
        return frozen
    end

    windower.register_event('incoming chunk', function(id, data)
        if id == 0x062 then pcall(on_packet, data) end
    end)

    return { frame = frame, _on_packet = on_packet }
end)()

end }
