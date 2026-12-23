-- MogWatch addon: export and import the Counter's saved sets (1.10.0).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- The Counter keeps its saved sets in this addon (modules/counter.lua), so
-- the MogWatch app asks here:
--
--   //counter exportsets <number>  writes every saved set to
--       data/counter-sets-out.txt (the number goes on the first line, so the
--       app knows the file is the one it asked for). The app turns it into
--       the file you picked.
--   //counter importsets  reads data/counter-sets-in.txt (written by the
--       app from a file you picked), deletes it, and adds its sets to your
--       saved sets. A set with a name you have already gets " (2)" added,
--       unless it holds the same items (then it's left out). Nothing on the
--       Counter changes: load a set to use it.
--
-- How it went is in the Counter's status (share = {seq, ok, msg}) for the
-- app to show. Nothing is printed in the game's chat log.
--
-- The text files, one line each:  MOGWATCH-COUNTER-SETS 1 [number]
--   set<TAB>name, then drop / personal / usable<TAB>item name lines.

-- (few locals: the test build puts every module into one file, and Lua
-- allows 200 there)
local C = {
    OUT = 'data/counter-sets-out.txt', IN = 'data/counter-sets-in.txt',
    HEAD = 'MOGWATCH-COUNTER-SETS 1', KINDS = { 'drop', 'personal', 'usable' },
    MAX_SETS = 100, MAX_ITEMS = 500, MAX_BYTES = 512 * 1024, NAME_LEN = 60,
    state = { seq = 0, ok = true, msg = '' },
}

counter_share = {}     -- counter.lua fills in .sets() and .save()

function C.report(ok, msg)
    C.state.seq, C.state.ok, C.state.msg = C.state.seq + 1, ok, msg
    if counter_status_changed then counter_status_changed() end
end

function counter_share.status()
    return { seq = C.state.seq, ok = C.state.ok, msg = C.state.msg }
end

function C.sorted_keys(t)
    local out = {}
    for k in pairs(t or {}) do out[#out + 1] = k end
    table.sort(out, function(a, b) return a:lower() < b:lower() end)
    return out
end

-- printable text only, trimmed and shortened
function C.clean(s, n)
    s = tostring(s or ''):gsub('[^\32-\126]', ''):gsub('^%s+', ''):gsub('%s+$', '')
    return s:sub(1, n)
end

function C.write_file(rel, text)
    local path = windower.addon_path .. rel
    local f = io.open(path .. '.tmp', 'wb')
    if not f then return false end
    f:write(text)
    f:close()
    os.remove(path)
    return os.rename(path .. '.tmp', path) and true or false
end

function counter_share.export(nonce)
    local sets = counter_share.sets and counter_share.sets() or {}
    local lines = { C.HEAD .. ' ' .. (tostring(nonce or ''):match('^%d+$') or '') }
    local n = 0
    for _, name in ipairs(C.sorted_keys(sets)) do
        n = n + 1
        lines[#lines + 1] = 'set\t' .. C.clean(name, C.NAME_LEN)
        for _, kind in ipairs(C.KINDS) do
            for _, item in ipairs(C.sorted_keys(sets[name][kind])) do
                lines[#lines + 1] = kind .. '\t' .. C.clean(item, 80)
            end
        end
    end
    if not C.write_file(C.OUT, table.concat(lines, '\n') .. '\n') then
        C.report(false, 'Couldn\'t write ' .. C.OUT .. ' in the addon folder.')
        return
    end
    C.report(true, ('Exported %d saved set%s.'):format(n, n == 1 and '' or 's'))
end

function C.read_sets(text)
    local list, cur, kinds = {}, nil, { drop = true, personal = true, usable = true }
    local first = true
    for line in (text .. '\n'):gmatch('([^\n]*)\n') do
        line = line:gsub('\r$', '')
        if first then
            if line:sub(1, #C.HEAD) ~= C.HEAD then return nil end
            first = false
        else
            local kind, value = line:match('^(%a+)\t(.*)$')
            if kind == 'set' then
                local name = C.clean(value, C.NAME_LEN)
                cur = nil
                if name ~= '' then
                    cur = { name = name, items = { drop = {}, personal = {}, usable = {} }, n = 0 }
                    list[#list + 1] = cur
                end
            elseif cur and kinds[kind] then
                local item = C.clean(value, 80)
                if item ~= '' and cur.n < C.MAX_ITEMS and not cur.items[kind][item] then
                    cur.items[kind][item] = true
                    cur.n = cur.n + 1
                end
            end
        end
    end
    if first then return nil end
    local out = {}
    for _, s in ipairs(list) do
        if s.n > 0 then out[#out + 1] = s end
    end
    return out
end

-- the same items (upper / lower case aside)
function C.same(a, b)
    local function low(t)
        local out = {}
        for item in pairs(t or {}) do out[item:lower()] = true end
        return out
    end
    for _, kind in ipairs(C.KINDS) do
        local x, y = low(a[kind]), low(b[kind])
        for item in pairs(x) do if not y[item] then return false end end
        for item in pairs(y) do if not x[item] then return false end end
    end
    return true
end

function C.free_name(name, sets)
    local taken = {}
    for k in pairs(sets) do taken[k:lower()] = true end
    if not taken[name:lower()] then return name end
    local n = 2
    while true do
        local tail = (' (%d)'):format(n)
        local try = name:sub(1, C.NAME_LEN - #tail):gsub('%s+$', '') .. tail
        if not taken[try:lower()] then return try end
        n = n + 1
    end
end

function counter_share.import()
    local path = windower.addon_path .. C.IN
    local f = io.open(path, 'rb')
    if not f then
        C.report(false, 'No sets came from the app; try Import again.')
        return
    end
    local text = f:read(C.MAX_BYTES + 1) or ''
    f:close()
    os.remove(path)
    local incoming = #text <= C.MAX_BYTES and C.read_sets(text)
    if not incoming then
        C.report(false, 'That file is not a MogWatch Counter sets file.')
        return
    end
    if #incoming == 0 then
        C.report(false, 'There are no sets in that file.')
        return
    end
    local sets = counter_share.sets and counter_share.sets()
    if not sets then
        C.report(false, 'The Counter isn\'t ready yet; try again in a moment.')
        return
    end
    local count = 0
    for _ in pairs(sets) do count = count + 1 end
    local added, renamed, already, full = {}, {}, 0, 0
    for _, s in ipairs(incoming) do
        local dup = false
        for k, v in pairs(sets) do
            if k:lower() == s.name:lower() and C.same(v, s.items) then dup = true break end
        end
        if dup then
            already = already + 1
        elseif count >= C.MAX_SETS then
            full = full + 1
        else
            local name = C.free_name(s.name, sets)
            if name ~= s.name then renamed[#renamed + 1] = ('"%s" was taken, so it\'s "%s".'):format(s.name, name) end
            sets[name] = s.items
            added[#added + 1] = '"' .. name .. '"'
            count = count + 1
        end
    end
    if #added == 0 then
        if full > 0 then
            C.report(false, ('You have %d saved sets already; delete some first.'):format(C.MAX_SETS))
        else
            C.report(false, 'Nothing new: every set in that file is here already.')
        end
        return
    end
    if counter_share.save then counter_share.save() end
    local parts = { ('Imported %d set%s: %s.'):format(#added, #added == 1 and '' or 's', table.concat(added, ', ')) }
    for _, r in ipairs(renamed) do parts[#parts + 1] = r end
    if already > 0 then parts[#parts + 1] = ('%d %s here already.'):format(already, already == 1 and 'was' or 'were') end
    if full > 0 then parts[#parts + 1] = ('%d left out: you have %d sets now (the most).'):format(full, C.MAX_SETS) end
    parts[#parts + 1] = 'Load one to use it.'
    C.report(true, table.concat(parts, ' '))
end

counter_share._read = C.read_sets      -- for tests

end }
