-- MogWatch addon: Widescan results and tracking.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- Widescan. Two kinds of server packets:
--   0x0F4  one per entity found by a scan, sent as a burst (bracketed by
--          0x0F6 start/end marks). Positions are a short-int pair
--          documented only as "offset on the map"; server implementations
--          send them relative to the player, but rather than trust that,
--          every scanned entity that's ALSO in live range (where we know
--          its true position) votes on which interpretation fits, and the
--          best fit is used. Shown on the map as static, aging markers.
--   0x0F5  live position of the one entity you're tracking via widescan,
--          at any distance (exact world floats). Status 1 = update,
--          2/3 = tracking reset (zone / new scan).
widescan_max_entries = 250
widescan_max_age = 150  -- seconds after a scan before its results are removed
widescan_erase_range = 45  -- yalms: come this close to a scanned spot and its marker is erased
widescan_erase_delay = 2   -- seconds after a scan before markers start being erased

local widescan = {
    entries = {},      -- list of {i, n, l, k, ox, oy}
    scan_clock = nil,  -- os.clock() of the scan
    scan_x = nil, scan_y = nil,
    votes = {},        -- interpretation -> {err = sum, n = count}
    track = nil,       -- {i, n, x, y, z, clock}
}

-- Candidate readings of the 0x0F4 offset pair.
local WIDESCAN_MODES = {
    rel  = function(ox, oy, px, py) return px + ox, py + oy end,
    relf = function(ox, oy, px, py) return px + ox, py - oy end,
    abs  = function(ox, oy) return ox, oy end,
    absf = function(ox, oy) return ox, -oy end,
}

local function widescan_reset_scan()
    widescan.entries = {}
    widescan.votes = {}
    widescan.scan_clock = os.clock()
    local me = windower.ffxi.get_mob_by_target('me')
    widescan.scan_x = me and me.x or nil
    widescan.scan_y = me and me.y or nil
end

local function widescan_best_mode()
    local best, best_err = 'rel', nil  -- default when nothing to compare
    for mode, v in pairs(widescan.votes) do
        local avg = v.err / v.n
        if best_err == nil or avg < best_err then
            best, best_err = mode, avg
        end
    end
    return best, best_err
end

-- Real name for an entity by its zone index, even far out of live range.
-- The widescan packet's own Name field is only a shortened "slug" (and
-- is meant to be used only for Type 0), so ask the client by full entity
-- id instead -- same approach as the widescantool addon.
local function widescan_name(index, packet_name)
    local info = windower.ffxi.get_info()
    if info and info.zone and windower.ffxi.get_mob_name then
        local ok, name = pcall(windower.ffxi.get_mob_name, 0x01000000 + 4096 * info.zone + index)
        if ok and type(name) == 'string' and name ~= '' then
            return name
        end
    end
    local live = windower.ffxi.get_mob_by_index(index)
    if live and live.name and live.name ~= '' then
        return live.name
    end
    if type(packet_name) == 'string' then
        packet_name = packet_name:gsub('%z.*', ''):gsub('_', ' ')
        if packet_name ~= '' then
            return packet_name
        end
    end
    return nil
end

local function widescan_add(packet)
    if #widescan.entries >= widescan_max_entries then
        return
    end
    local index = packet['Index']
    local ox, oy = packet['X Offset'], packet['Y Offset']
    if not index or not ox or not oy then
        return
    end
    if not widescan.scan_clock then
        widescan_reset_scan()
    end
    local name = widescan_name(index, packet['Name'])
    local live = windower.ffxi.get_mob_by_index(index)
    table.insert(widescan.entries, {
        i = index, n = name or '?', l = packet['Level'], k = packet['Type'],
        ox = ox, oy = oy,
    })
    -- Vote on the offset interpretation using entities we can see live.
    if live and live.valid_target and live.x and live.y and widescan.scan_x then
        for mode, fn in pairs(WIDESCAN_MODES) do
            local x, y = fn(ox, oy, widescan.scan_x, widescan.scan_y)
            local err = math.sqrt((x - live.x) ^ 2 + (y - live.y) ^ 2)
            local v = widescan.votes[mode] or { err = 0, n = 0 }
            v.err, v.n = v.err + err, v.n + 1
            widescan.votes[mode] = v
        end
    end
end

windower.register_event('incoming chunk', function(id, original)
    if not packets or (id ~= 0x0F4 and id ~= 0x0F5 and id ~= 0x0F6) then
        return
    end
    local ok, packet = pcall(packets.parse, 'incoming', original)
    if not ok or not packet then
        return
    end
    if id == 0x0F6 then
        if packet['Type'] == 1 then  -- scan start
            widescan_reset_scan()
        end
    elseif id == 0x0F4 then
        widescan_add(packet)
    elseif id == 0x0F5 then
        if packet['Status'] == 1 and packet['X'] and packet['Y'] then
            local index = packet['Index']
            local name = widescan.track and widescan.track.i == index and widescan.track.n or nil
            if not name then
                name = widescan_name(index, nil)
                if not name then
                    for _, e in ipairs(widescan.entries) do
                        if e.i == index then name = e.n break end
                    end
                end
            end
            -- Windower labels this packet's floats X, Z, Y with Z as
            -- height, same as its mob tables.
            widescan.track = {
                i = index, n = name or '?',
                x = packet['X'], y = packet['Y'], z = packet['Z'],
                clock = os.clock(),
            }
        else
            widescan.track = nil
        end
    end
end)

windower.register_event('zone change', function()
    widescan.entries = {}
    widescan.votes = {}
    widescan.scan_clock = nil
    widescan.track = nil
end)

function build_widescan()
    if not widescan.scan_clock or #widescan.entries == 0 then
        return nil
    end
    -- Results older than this are dropped entirely (the viewer hides them
    -- at the same age); no point sending stale positions 5x a second.
    if os.clock() - widescan.scan_clock > widescan_max_age then
        widescan.entries = {}
        return nil
    end
    local mode = widescan_best_mode()
    local fn = WIDESCAN_MODES[mode]
    -- Once you've been within live range of a scanned spot, that result is
    -- erased for good (until the next scan): if the mob is still there its
    -- live dot shows it, and if it isn't, the old marker would only mislead.
    -- Waits a moment after the scan so the burst (and the position-mode
    -- vote) is complete before anything is judged.
    local me
    if os.clock() - widescan.scan_clock >= widescan_erase_delay then
        me = windower.ffxi.get_mob_by_target('me')
    end
    local erase_sq = widescan_erase_range * widescan_erase_range
    local list, keep = {}, {}
    for _, e in ipairs(widescan.entries) do
        if widescan.scan_x or mode == 'abs' or mode == 'absf' then
            local x, y = fn(e.ox, e.oy, widescan.scan_x or 0, widescan.scan_y or 0)
            if me and me.x and me.y and (x - me.x) ^ 2 + (y - me.y) ^ 2 <= erase_sq then
                e = nil
            else
                list[#list + 1] = { i = e.i, n = e.n, l = e.l, k = e.k, x = round1(x), y = round1(y) }
            end
        end
        if e then
            keep[#keep + 1] = e
        end
    end
    widescan.entries = keep
    if #list == 0 then
        return nil
    end
    return {
        s = math.floor(os.clock() - widescan.scan_clock),
        m = mode,
        d = list,
    }
end

function build_widescan_track()
    local t = widescan.track
    -- No update for 10s means the server stopped sending (lost track).
    if not t or os.clock() - t.clock > 10 then
        return nil
    end
    return { i = t.i, n = t.n, x = round1(t.x), y = round1(t.y),
             z = t.z and round1(t.z) or nil }
end

end }
