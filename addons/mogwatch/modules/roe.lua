-- MogWatch addon: Records of Eminence objectives and their progress.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.0', run = function(mw) setfenv(1, mw)
-- The game sends your objectives in two packets:
--   0x111  the objectives you've undertaken (up to 30) with how far along
--          each one is, and the limited-time (Unity) one. Sent when you
--          log in or zone, and again whenever progress changes.
--   0x112  which objectives you've completed, in four parts.
-- This keeps the latest of each for the app, which has the objectives'
-- names and goals (from Windower's res folder) and shows them on its
-- Records of Eminence page. The game's own progress lines ("Records of
-- Eminence: <objective>." then "Progress: 3/5.", packet 0x02D messages 697
-- and 698) give each objective's real goal, which is sent along too.
-- Reading these sends nothing to the game;
-- undertaking and canceling objectives is in roecmd.lua.
--
-- The roe addon by Cair showed that these packets carry the objective
-- list; the reading here is MogWatch's own.

roe_tracker = (function()
    local MAX_ACTIVE = 30
    local active = nil          -- { {id, progress}, ... } once 0x111 has come, else nil
    local limited = nil         -- { id, progress } or nil
    local done_parts = {}       -- order (0-3) -> 128 bytes of completion flags
    local updated = nil         -- os.time() of the last 0x111
    local goals = {}            -- objective -> goal, from the game's "Progress: 3/5." lines
    local goal_count = 0
    local named, named_at = nil, -1e9   -- the objective a "Records of Eminence: ..." line just named
    local frozen, dirty = nil, true

    local function u32(data, at)
        local b1, b2, b3, b4 = data:byte(at, at + 3)
        if not b4 then return nil end
        return ((b4 * 256 + b3) * 256 + b2) * 256 + b1
    end

    -- An objective slot: 12 bits of objective number, 20 bits of progress.
    local function slot(data, at)
        local v = u32(data, at)
        if not v or v == 0 then return nil end
        local id = v % 4096
        if id == 0 then return nil end
        return { id, math.floor(v / 4096) }
    end

    local function on_update(data)
        if type(data) ~= 'string' or #data < 0x7C then return false end
        local list = {}
        for i = 0, MAX_ACTIVE - 1 do
            local s = slot(data, 5 + i * 4)
            if s then list[#list + 1] = s end
        end
        active = list
        limited = #data >= 0x104 and slot(data, 0x101) or nil
        updated = os.time()
        dirty = true
        return true
    end

    local function on_log(data)
        if type(data) ~= 'string' or #data < 0x88 then return false end
        local order = u32(data, 0x85)
        if not order or order > 3 then return false end
        done_parts[order] = data:sub(5, 0x84)
        dirty = true
        return true
    end

    -- 0x02D: 697 names the objective (param 1), 698 gives progress/goal.
    local function on_message(data)
        if type(data) ~= 'string' or #data < 0x1A then return false end
        local msg = data:byte(0x19) + data:byte(0x1A) * 256
        if msg == 697 then
            named, named_at = u32(data, 0x11), os.clock()
        elseif msg == 698 and named and os.clock() - named_at < 2 then
            local goal = u32(data, 0x15)
            if goal and goal > 0 and goal < 1000000 and goals[named] ~= goal then
                if not goals[named] then goal_count = goal_count + 1 end
                if goal_count <= 200 then goals[named] = goal; dirty = true end
            end
            named = nil
        else
            return false
        end
        return true
    end

    local function hex(s)
        return (s:gsub('.', function(c) return ('%02x'):format(c:byte()) end))
    end

    -- Whether you have undertaken an objective (with_limited: counting the
    -- limited-time one too).
    local function is_active(id, with_limited)
        for _, s in ipairs(active or {}) do
            if s[1] == id then return true end
        end
        return with_limited == true and limited ~= nil and limited[1] == id
    end

    -- Whether an objective is marked completed (nil: not known yet).
    local function is_done(id)
        local part = done_parts[math.floor(id / 1024)]
        if not part then return nil end
        local byte = part:byte(math.floor((id % 1024) / 8) + 1) or 0
        return math.floor(byte / 2 ^ (id % 8)) % 2 == 1
    end

    local function frame()
        if dirty then
            dirty = false
            local a = {}
            for _, s in ipairs(active or {}) do a[#a + 1] = s[1] .. ':' .. s[2] end
            local done
            if done_parts[0] or done_parts[1] or done_parts[2] or done_parts[3] then
                done = {}
                for i = 0, 3 do done[i + 1] = done_parts[i] and hex(done_parts[i]) or '' end
            end
            local g = {}
            for id, goal in pairs(goals) do g[#g + 1] = id .. ':' .. goal end
            frozen = protocol_freeze({ known = active ~= nil, a = table.concat(a, ' '), g = table.concat(g, ' '),
                                       lt = limited and (limited[1] .. ':' .. limited[2]) or nil,
                                       done = done, at = updated, max = MAX_ACTIVE })
        end
        return frozen
    end

    windower.register_event('incoming chunk', function(id, data)
        if id == 0x111 then pcall(on_update, data)
        elseif id == 0x112 then pcall(on_log, data)
        elseif id == 0x02D then pcall(on_message, data) end
    end)

    return { frame = frame, is_active = is_active, is_done = is_done, MAX = MAX_ACTIVE,
             count = function() return active and #active or nil end,
             _on_update = on_update, _on_log = on_log, _on_message = on_message }
end)()

end }
