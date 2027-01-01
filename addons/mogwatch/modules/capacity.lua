-- MogWatch addon: capacity points for the EXP tracker.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.3', run = function(mw) setfenv(1, mw)
-- Capacity points come in the same reward packet as the other points (0x02D):
--
--   message  718    "Kaelynn gains 1500 capacity points."
--            735    "Capacity chain #4! Kaelynn gains 800 capacity points."
--
-- For 735 the packet has the points first and the chain number second. (The
-- text in Windower's res/action_messages.lua names them the other way round,
-- so until 1.12.3 a chain added its number instead of its points.) The
-- larger of the two is taken as the points, as for exemplar points.
--
-- After a gain the game also sends every job's totals (0x063, type 5):
-- capacity points, job points held and job points spent. What your main job
-- went up by there, beyond what the messages said, is counted too, so a gain
-- that comes without one of these messages isn't missed.
--
-- Only your own gains count. The running total goes to the EXP tracker
-- (modules/exptrack.lua) as 'cp'. This reads what the game sends anyway; it
-- sends nothing to the game.

capacity = (function()
    local MSG = { [718] = true, [735] = true }
    local PER_JOB_POINT = 30000
    local JOBS = 24
    local EARLY = 5             -- seconds a message may come after the total it belongs to

    local owner = nil           -- whose totals these are
    local totals = nil          -- job id -> capacity points ever earned, from the last 0x063
    local told = 0              -- points from messages since then
    local early, early_at = 0, 0    -- points counted from a total, still without a message

    local function u16(data, at)
        local b1, b2 = data:byte(at, at + 1)
        return b2 and b2 * 256 + b1 or 0
    end

    local function u32(data, at)
        return u16(data, at + 2) * 65536 + u16(data, at)
    end

    local function own(player)
        if player.id ~= owner then      -- another character: start over
            owner, totals, told, early = player.id, nil, 0, 0
        end
    end

    -- One 0x02D packet (the raw bytes). Returns points, chain (or nil).
    local function on_message(data, player)
        if type(data) ~= 'string' or #data < 0x1A then return nil end
        local msg = u16(data, 0x19)
        if not MSG[msg] then return nil end
        player = player or windower.ffxi.get_player()
        if not player or not player.id or u32(data, 5) ~= player.id then return nil end
        own(player)
        local p1, p2 = u32(data, 0x11), u32(data, 0x15)
        local points, chain = p1, 0
        if msg == 735 then points, chain = math.max(p1, p2), math.min(p1, p2) end
        local add = points
        if early > 0 and os.clock() - early_at <= EARLY then
            -- its total came first and was counted already
            local used = math.min(early, points)
            add, early = points - used, early - used
        else
            early = 0
            told = told + points
        end
        exp_tracker.gain('cp', add, chain)
        return points, chain
    end

    -- One 0x063 packet of type 5. Returns the points it added (or nil).
    local function on_totals(data, player)
        if type(data) ~= 'string' or #data < 0x0C + JOBS * 6 or u16(data, 5) ~= 5 then return nil end
        player = player or windower.ffxi.get_player()
        if not player or not player.id then return nil end
        own(player)
        local now = {}
        for job = 0, JOBS - 1 do
            local at = 0x0D + job * 6
            now[job] = u16(data, at) + (u16(data, at + 2) + u16(data, at + 4)) * PER_JOB_POINT
        end
        local job, added = player.main_job_id, nil
        if totals and job and now[job] then
            local missed = now[job] - totals[job] - told
            if missed > 0 and missed < PER_JOB_POINT * 2 then
                exp_tracker.gain('cp', missed)
                early, early_at, added = missed, os.clock(), missed
            end
        end
        totals, told = now, 0
        return added
    end

    windower.register_event('incoming chunk', function(id, data)
        if id == 0x02D then
            pcall(on_message, data)
        elseif id == 0x063 then
            pcall(on_totals, data)
        end
    end)

    return { _on_message = on_message, _on_totals = on_totals }
end)()

end }
