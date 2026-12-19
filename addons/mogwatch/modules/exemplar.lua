-- MogWatch addon: exemplar points for the EXP tracker.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.1', run = function(mw) setfenv(1, mw)
-- Exemplar points (Master Levels) come in the same reward packet as the
-- other points (0x02D):
--
--   message  809    "Kaelynn gains 840 exemplar points."
--            810    the same with a master chain number
--
-- Windower's res/action_messages.lua doesn't list these two yet. For 810
-- the packet carries both the points and the chain number; a master chain
-- stops at #50 and the points are almost always larger, so the larger of
-- the two is taken as the points.
--
-- Only your own gains count (the message names you). The running total
-- goes to the EXP tracker (modules/exptrack.lua), which sends it with the
-- others as 'ep'. This reads messages the game shows anyway; it sends
-- nothing to the game.

exemplar = (function()
    local MSG = { [809] = true, [810] = true }

    local function u32(data, at)
        local b1, b2, b3, b4 = data:byte(at, at + 3)
        if not b4 then return 0 end
        return ((b4 * 256 + b3) * 256 + b2) * 256 + b1
    end

    -- One 0x02D packet (the raw bytes). Returns points, chain (or nil).
    local function on_packet(data, me)
        if type(data) ~= 'string' or #data < 0x1A then return nil end
        local m1, m2 = data:byte(0x19, 0x1A)
        local msg = m1 + m2 * 256
        if not MSG[msg] then return nil end
        if not me then
            local p = windower.ffxi.get_player()
            me = p and p.id
        end
        if not me or u32(data, 5) ~= me then return nil end
        local p1, p2 = u32(data, 0x11), u32(data, 0x15)
        local points, chain = p1, 0
        if msg == 810 then
            points, chain = math.max(p1, p2), math.min(p1, p2)
        end
        exp_tracker.gain('ep', points, chain)
        return points, chain
    end

    windower.register_event('incoming chunk', function(id, data)
        if id == 0x02D then pcall(on_packet, data) end
    end)

    return { _on_packet = on_packet }
end)()

end }
