-- MogWatch addon: EXP tracker (experience, limit, merit, capacity and job points).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.3', run = function(mw) setfenv(1, mw)
-- What you've gained since the addon loaded, read from the game's own
-- reward messages (packet 0x02D, the "Kaelynn gains 312 experience points."
-- lines). The app keeps its own start time and Reset, works out the
-- per-hour rates, and carries the totals over an addon reload.
--
--   message  8, 105, 253     experience points (253: EXP chain)
--            371, 372        limit points (372: limit chain)
--            50, 368         a merit point earned (with the new total)
--            719             a job point earned (with the new total)
--
-- Capacity points (718, 735) are read by modules/capacity.lua and exemplar
-- points by modules/exemplar.lua; both add to the totals here.
--
-- Only your own gains count (the message names you as the one who gained).
-- This reads messages the game shows anyway; it sends nothing to the game.

exp_tracker = (function()
    -- Which number in the packet is the amount: param 1 or param 2.
    local EXP = { [8] = 1, [105] = 2, [253] = 1 }
    local LIMIT = { [371] = 1, [372] = 1 }
    local MERIT = { [50] = true, [368] = true }
    local JOB_POINT = { [719] = true }
    local CHAIN = { [253] = 2, [372] = 2 }   -- which param is the chain number

    -- This load of the addon: the app adds totals from earlier loads.
    local session = os.time() * 1000 + math.random(0, 999)
    local t = { exp = 0, lp = 0, merits = 0, cp = 0, jp = 0, ep = 0 }
    local merit_total, jp_total, chain, last_gain, gains = nil, nil, nil, nil, 0
    local frozen, dirty = nil, true

    local function my_id()
        local p = windower.ffxi.get_player()
        return p and p.id or nil
    end

    local function param(data, which)
        local at = which == 2 and 0x15 or 0x11
        local b1, b2, b3, b4 = data:byte(at, at + 3)
        if not b4 then return 0 end
        return ((b4 * 256 + b3) * 256 + b2) * 256 + b1
    end

    -- One 0x02D packet (the raw bytes, as Windower hands them over).
    local function on_packet(data, me)
        if type(data) ~= 'string' or #data < 0x1A then return false end
        local m1, m2 = data:byte(0x19, 0x1A)
        local msg = m1 + m2 * 256
        if not (EXP[msg] or LIMIT[msg] or MERIT[msg] or JOB_POINT[msg]) then return false end
        local a1, a2, a3, a4 = data:byte(5, 8)
        local actor = ((a4 * 256 + a3) * 256 + a2) * 256 + a1
        me = me or my_id()
        if not me or actor ~= me then return false end
        local now = os.time()
        if EXP[msg] then
            -- 105 has one number; which of the two fields holds it isn't the same everywhere
            t.exp = t.exp + (msg == 105 and math.max(param(data, 1), param(data, 2)) or param(data, EXP[msg]))
        elseif LIMIT[msg] then
            t.lp = t.lp + param(data, LIMIT[msg])
        elseif MERIT[msg] then
            t.merits = t.merits + 1
            merit_total = param(data, 1)
        elseif JOB_POINT[msg] then
            t.jp = t.jp + 1
            jp_total = param(data, 1)
        end
        chain = CHAIN[msg] and param(data, CHAIN[msg]) or (EXP[msg] or LIMIT[msg]) and 0 or chain
        last_gain = now
        gains = gains + 1
        dirty = true
        return true
    end

    -- For the status frame: changes only when something was gained.
    local function frame()
        if dirty then
            dirty = false
            frozen = protocol_freeze({ s = session, exp = t.exp, lp = t.lp, merits = t.merits, cp = t.cp, jp = t.jp, ep = t.ep,
                                       meritTotal = merit_total, jpTotal = jp_total, chain = chain,
                                       last = last_gain, n = gains })
        end
        return frozen
    end

    windower.register_event('incoming chunk', function(id, data)
        if id == 0x02D then pcall(on_packet, data) end
    end)

    -- Points another module reads (modules/capacity.lua, modules/exemplar.lua).
    -- key is a field of t; chain_n, if given, is the current chain.
    local function gain(key, amount, chain_n)
        if t[key] == nil or type(amount) ~= 'number' or amount < 0 then return false end
        t[key] = t[key] + amount
        if chain_n ~= nil then chain = chain_n end
        last_gain = os.time()
        gains = gains + 1
        dirty = true
        return true
    end

    return { frame = frame, gain = gain, _on_packet = on_packet }
end)()

end }
