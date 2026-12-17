-- MogWatch addon: How many of some items you have, in every bag (for the recipe lookup).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.11.1', run = function(mw) setfenv(1, mw)
-- The app's recipe lookup asks "MOGREQ1 have <id>,<id>,..." (up to 40
-- items) to mark the crystal and ingredients you already have. The answer
-- goes in the frame's 'have' part: { q = the request's number,
-- c = { ["id"] = { inv = in your inventory, all = in every bag you can reach } } }.
-- It only reads your bags; nothing in the game changes.

bag_count = (function()
    local BAGS = { 0, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15, 16 }      -- inventory, satchel, sack, case, wardrobes
    local MH_BAGS = { 1, 2, 4, 9 }                                  -- safe, storage, locker, safe 2 (in your Mog House)
    local q, answer, frozen, sent = 0, nil, nil, 0

    local function count(ids)
        local want, out = {}, {}
        for _, id in ipairs(ids) do want[id] = true; out[tostring(id)] = { inv = 0, all = 0 } end
        local bags = {}
        for _, b in ipairs(BAGS) do bags[#bags + 1] = b end
        local info = windower.ffxi.get_info()
        if info and info.mog_house then for _, b in ipairs(MH_BAGS) do bags[#bags + 1] = b end end
        for _, b in ipairs(bags) do
            local ok, bag = pcall(windower.ffxi.get_items, b)
            if ok and type(bag) == 'table' and bag.enabled ~= false then
                for i = 1, math.min(tonumber(bag.max) or 80, 80) do
                    local it = bag[i]
                    if type(it) == 'table' and want[it.id] then
                        local c = out[tostring(it.id)]
                        local n = tonumber(it.count) or 0
                        c.all = c.all + n
                        if b == 0 then c.inv = c.inv + n end
                    end
                end
            end
        end
        return out
    end

    local function handle_line(line)
        local list = type(line) == 'string' and line:match('^MOGREQ1 have ([%d,]+)$')
        if not list then return false end
        local ids = {}
        for id in list:gmatch('%d+') do
            if #ids < 40 then ids[#ids + 1] = tonumber(id) end
        end
        q = q + 1
        local ok, c = pcall(count, ids)
        answer = { q = q, c = ok and c or {} }
        frozen, sent = nil, 0
        return true
    end

    local function frame()
        if not answer then return nil end
        sent = sent + 1
        if sent > 25 then answer, frozen, sent = nil, nil, 0; return nil end    -- on a few seconds of frames, then drop it
        if not frozen then frozen = protocol_freeze(answer) end
        return frozen
    end

    app_requests = app_requests or {}
    app_requests[#app_requests + 1] = handle_line
    return { frame = frame, handle_line = handle_line, _count = count }
end)()

end }
