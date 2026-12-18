-- MogWatch addon: Synthesize from the app's recipe lookup (one tap, one synth).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.0', run = function(mw) setfenv(1, mw)
-- The Synth button on the app's recipe lookup asks for one synthesis of that
-- recipe. Like every game command it needs game commands on, the PIN and
-- the local network (gamecmd.lua), and it is off until you turn game
-- commands on. One tap sends the game's synthesis request (outgoing 0x096)
-- once: nothing repeats, nothing is queued, nothing is retried, and a
-- second tap before the result comes back is refused.
--
-- It only goes ahead when the crystal and every ingredient are in your
-- inventory (the game only synthesizes from there), you're standing idle,
-- and MogWatch knows the request's check byte for that recipe. That byte
-- depends on the crystal, the first ingredient and how many ingredients
-- there are; MogWatch learns it from a synthesis you do yourself in game
-- (it's read from the request the game sends) and keeps it in
-- data/synthcheck.txt. So each recipe needs one synth by hand first.
-- Otherwise it says what's missing or what to do.
--
-- The craft addon by Mojo showed which fields of the request a synthesis
-- uses; this is MogWatch's own code.

local G = game_commands
local FILE = 'data/synthcheck.txt'
local WAIT = 20                 -- seconds to wait for a result before another synth may be asked for
local checks = nil              -- 'crystal:first:count' -> { a, b } (the request's bytes 04 and 05)
local waiting_until = -1e9

local function path() return windower.addon_path .. FILE end
local function load_checks()
    if checks then return checks end
    checks = {}
    local f = io.open(path(), 'rb')
    if f then
        for line in (f:read('*a') or ''):gmatch('[^\r\n]+') do
            local k, a, b = line:match('^(%d+:%d+:%d+)\t(%d+)\t(%d+)$')
            if k then checks[k] = { tonumber(a), tonumber(b) } end
        end
        f:close()
    end
    return checks
end
local function save_checks()
    local keys = {}
    for k in pairs(checks) do keys[#keys + 1] = k end
    table.sort(keys)
    local lines = {}
    for _, k in ipairs(keys) do lines[#lines + 1] = ('%s\t%d\t%d'):format(k, checks[k][1], checks[k][2]) end
    local f = io.open(path(), 'wb')
    if not f then return end
    f:write(table.concat(lines, '\n') .. '\n')
    f:close()
end
local function key(crystal, first, count) return ('%d:%d:%d'):format(crystal, first, count) end

local function u16(data, at) local a, b = data:byte(at, at + 1); return (a or 0) + (b or 0) * 256 end

-- A synthesis you did in game: remember its check byte for that recipe.
local function learn(data)
    if type(data) ~= 'string' or #data < 0x22 then return false end
    local crystal, count, first = u16(data, 7), data:byte(10) or 0, u16(data, 11)
    if crystal == 0 or count < 1 or count > 8 or first == 0 then return false end
    load_checks()
    local k = key(crystal, first, count)
    local v = { data:byte(5), data:byte(6) }
    local old = checks[k]
    if not old or old[1] ~= v[1] or old[2] ~= v[2] then
        checks[k] = v
        save_checks()
    end
    return true
end

windower.register_event('outgoing chunk', function(id, original, _modified, injected)
    if id == 0x096 and not injected then pcall(learn, original) end
end)

local prev_result = synth_log and synth_log.on_result
if synth_log then
    synth_log.on_result = function(e)
        waiting_until = -1e9
        if prev_result then prev_result(e) end
    end
end

local function name_of(id)
    local r = G.item_res(id)
    return r and (r.en or r.english) or ('item #' .. tostring(id))
end

-- Where an item is, outside the inventory: 'your Mog Satchel', or nil.
local function elsewhere(id)
    for _, bag in ipairs({ 'satchel', 'sack', 'case', 'wardrobe', 'wardrobe2', 'wardrobe3', 'wardrobe4' }) do
        local b = G.read_bag(G.bag_id(bag) or -1)
        if b then
            for i = 1, math.min(tonumber(b.max) or 80, 80) do
                local it = b[i]
                if type(it) == 'table' and it.id == id and (tonumber(it.count) or 0) > 0 then return G.bag_label(bag) end
            end
        end
    end
    return nil
end

-- Inventory slots for `need` of an item (free ones only: not equipped, in
-- the bazaar or a trade). Returns { slot, slot, ... } or nil, how many it has.
local function take(inv, used, id, need)
    local out = {}
    for i = 1, math.min(tonumber(inv.max) or 80, 80) do
        local it = inv[i]
        if #out >= need then break end
        if type(it) == 'table' and it.id == id and (tonumber(it.status) or 0) == 0 then
            local left = (tonumber(it.count) or 0) - (used[i] or 0)
            while left > 0 and #out < need do
                out[#out + 1] = i
                used[i] = (used[i] or 0) + 1
                left = left - 1
            end
        end
    end
    if #out < need then return nil, #out end
    return out
end

-- spec: "id:count,id:count" (up to 8 ingredients in all)
function G.actions.synth(crystal, spec)
    crystal = tonumber(crystal)
    if not crystal then return nil, 'that recipe has no crystal' end
    local want, total = {}, 0
    for id, n in tostring(spec or ''):gmatch('(%d+):(%d+)') do
        id, n = tonumber(id), tonumber(n)
        if n > 0 then want[#want + 1] = { id = id, n = n }; total = total + n end
    end
    if #want == 0 or total > 8 then return nil, 'that is not a recipe MogWatch can send' end
    if os.clock() < waiting_until then return nil, 'still waiting for the last synthesis; try again in a moment' end
    local p = windower.ffxi.get_player()
    if not p or (tonumber(p.status) or 0) ~= 0 then
        return nil, 'stand still first (not fighting, resting, or in a menu or event)'
    end
    local inv = G.read_bag(0)
    if not inv then return nil, 'your inventory is not readable right now' end
    local used, missing, away = {}, {}, {}
    local crystal_slot = take(inv, used, crystal, 1)
    if not crystal_slot then
        local where = elsewhere(crystal)
        if where then away[#away + 1] = name_of(crystal) .. ' (in ' .. where .. ')' else missing[#missing + 1] = name_of(crystal) end
    end
    local slots = {}
    for _, w in ipairs(want) do
        local got, have = take(inv, used, w.id, w.n)
        if got then
            slots[w.id] = got
        else
            local where = elsewhere(w.id)
            local label = name_of(w.id) .. (w.n > 1 and (' x' .. w.n) or '') .. (have > 0 and (' (you have ' .. have .. ')') or '')
            if where then away[#away + 1] = label .. ' (in ' .. where .. ')' else missing[#missing + 1] = label end
        end
    end
    if #missing > 0 or #away > 0 then
        local parts = {}
        if #missing > 0 then parts[#parts + 1] = 'missing ' .. table.concat(missing, ', ') end
        if #away > 0 then parts[#parts + 1] = 'move to your inventory first: ' .. table.concat(away, ', ') end
        return nil, 'can\'t synthesize: ' .. table.concat(parts, '; ')
    end
    -- the first ingredient decides the check byte: use one MogWatch has learned
    load_checks()
    local first, check
    for _, w in ipairs(want) do
        local c = checks[key(crystal, w.id, total)]
        if c then first, check = w, c; break end
    end
    if not first then
        return nil, ('do this synthesis once yourself in game first, so MogWatch can learn the game\'s check for it '
                     .. '(%s with %s)'):format(name_of(crystal), name_of(want[1].id))
    end
    local order = { first }
    for _, w in ipairs(want) do if w ~= first then order[#order + 1] = w end end
    local fields = { ['_unknown1'] = check[1], ['_unknown2'] = check[2], ['Crystal'] = crystal,
                     ['Crystal Index'] = crystal_slot[1], ['Ingredient count'] = total }
    local k = 0
    for _, w in ipairs(order) do
        for _, slot in ipairs(slots[w.id]) do
            k = k + 1
            fields['Ingredient ' .. k] = w.id
            fields['Ingredient Index ' .. k] = slot
        end
    end
    for j = k + 1, 8 do fields['Ingredient ' .. j] = 0; fields['Ingredient Index ' .. j] = 0 end
    local made = name_of(crystal)
    return {
        steps = { function()
            if not packets or not packets.new or not packets.inject then
                return false, 'this Windower can\'t send that request (packets library missing)'
            end
            packets.inject(packets.new('outgoing', 0x096, fields))
            waiting_until = os.clock() + WAIT
            return true
        end },
        what = ('one synthesis (%s, %d ingredient%s)'):format(made, total, total == 1 and '' or 's'),
    }
end

synth_cmd = { _learn = learn, _checks = function() return load_checks() end }

end }
