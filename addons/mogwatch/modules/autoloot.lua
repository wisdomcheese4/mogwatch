-- MogWatch addon: Auto loot / auto pass and auto toss lists.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.1', run = function(mw) setfenv(1, mw)
-- The lists are kept by the MogWatch app, per character (Treasure pool >
-- Auto loot / pass, Inventory > Auto toss). Turning one on is a game
-- command: the app asks "Turn on...?" first, then sends the lists here with
-- the PIN (gamecmd.lua). From then on, until it's turned off, zoning aside,
-- or the addon reloads (which turns both off):
--
--   Auto loot / pass: an item on the loot list that comes into the
--   treasure pool gets one Lot; an item on the pass list gets one Pass.
--   Once per item, like pressing Lot or Pass in the game's Treasure menu,
--   a second or so after it drops, one item at a time. Items already in
--   the pool when it's turned on are handled the same way, if you haven't
--   lotted or passed on them yet. Nothing else is ever lotted or passed.
--   Changing the lists while it's on takes effect right away: the app sends
--   the new lists, items already in the pool are looked at again with them,
--   and a Lot or Pass still waiting its turn goes by the list as it is then
--   (taken off the list: nothing is sent).
--
--   Auto toss: while it's on, any item on the toss list that is in your
--   inventory (the Inventory bag only: never Mog Safe, Satchel, Wardrobes or
--   any other bag) is dropped, the whole stack, whether you just got it or
--   had it already. That happens when it's turned on and whenever a listed
--   item comes into the inventory. Favorites are never on the list (the app
--   leaves them out). The drop goes straight to the game, like MogWatch's
--   Toss, so the game's own "Are you sure?" box for some items doesn't come up.
--
-- Nothing here repeats: each pool item gets at most one Lot or Pass, and
-- each item that comes into the inventory at most one toss.

local G = game_commands
local FIRST_DELAY = 1.0      -- seconds after an item drops into the pool
local STEP_GAP = 0.6         -- seconds between two automatic actions
local MAX_IDS = 400

auto_loot = {}
local A = auto_loot
local st = { on = false, toss = false, loot = {}, pass = {}, tosslist = {}, nl = 0, np = 0, nt = 0 }
local handled = {}          -- pool slot -> 'item:ts' already lotted / passed (or decided not to)
local slot_item = {}        -- pool slot -> item id (from 0x0D2), for when it leaves the pool
local acted = {}            -- pool slot -> item id auto loot lotted or passed on
local queued = {}           -- pool slot -> item id whose Lot / Pass is waiting its turn
local list_rev = 0          -- goes up each time the lists come from the app
local pending = {}          -- inventory slot -> true while its toss is waiting its turn
local queue, queue_busy = {}, false
local done = {}             -- recent automatic actions, newest first, for the app
local seq = 0
local frozen, sig = nil, nil

local function me()
    local p = windower.ffxi.get_player()
    return p
end

local function item_name(id)
    local r = res and res.items and res.items[id]
    return r and (r.en or r.english) or ('item #' .. tostring(id))
end

local function note(kind, id, count, ok, why)
    seq = seq + 1
    table.insert(done, 1, { k = kind, n = item_name(id), c = count, ok = ok and true or false, m = why, i = seq })
    while #done > 8 do table.remove(done) end
end

-- "123 456 789" -> set of ids
local function id_set(text)
    local out, n = {}, 0
    for v in tostring(text or ''):gmatch('%d+') do
        local id = tonumber(v)
        if id and id > 0 and id < 65535 and not out[id] and n < MAX_IDS then
            out[id], n = true, n + 1
        end
    end
    return out, n
end

-- One automatic action at a time, STEP_GAP apart (the game takes one per frame).
local function run_queue()
    if queue_busy or #queue == 0 then return end
    queue_busy = true
    local job = table.remove(queue, 1)
    local ok, err = pcall(job)
    if not ok then windower.add_to_chat(207, 'MogWatch: auto loot: ' .. tostring(err)) end
    coroutine.schedule(function()
        queue_busy = false
        run_queue()
    end, STEP_GAP)
end

local function push(job, delay)
    coroutine.schedule(function()
        queue[#queue + 1] = job
        run_queue()
    end, delay or 0)
end

-- What I've done on a pool slot: 'lot' / 'pass' / nil (from treasure.lua).
local function my_choice(slot)
    local p = me()
    local name = p and p.name
    local s = treasure and treasure.status() or nil
    for _, e in ipairs(s and s.pool or {}) do
        if e.slot == slot then
            for _, l in ipairs(e.lots or {}) do
                if l.n == name then return l.pass and 'pass' or 'lot' end
            end
        end
    end
    return nil
end

local function pool_item(slot)
    local ok, items = pcall(windower.ffxi.get_items)
    local tr = ok and type(items) == 'table' and items.treasure or nil
    local t = type(tr) == 'table' and tr[slot] or nil
    local id = type(t) == 'table' and tonumber(t.item_id) or nil
    return (id and id > 0) and id or nil
end

local function list_kind(id)
    return st.loot[id] and 'lot' or (st.pass[id] and 'pass') or nil
end

-- Decide once for a pool slot holding `id` (looked at again when the lists change).
local function consider(slot, id, key, delay)
    if not st.on or handled[slot] == key then return end
    handled[slot] = key
    if not list_kind(id) or acted[slot] == id or queued[slot] == id then return end
    queued[slot] = id
    push(function()
        if queued[slot] == id then queued[slot] = nil end
        if not st.on then return end
        local kind = list_kind(id)                           -- the list as it is now
        if not kind then return end                          -- taken off the list meanwhile
        if pool_item(slot) ~= id then return end            -- gone, or another item now
        if acted[slot] == id or my_choice(slot) then return end   -- lotted or passed already
        local f = windower.ffxi[kind == 'lot' and 'lot_item' or 'pass_item']
        if not f then note(kind, id, 1, false, 'this Windower can\'t lot or pass'); return end
        f(slot)
        acted[slot] = id
        note(kind, id, 1, true)
    end, delay or FIRST_DELAY)
end

local function sweep_pool()
    local ok, items = pcall(windower.ffxi.get_items)
    local tr = ok and type(items) == 'table' and items.treasure or nil
    if type(tr) ~= 'table' then return end
    local d = 0.3
    for slot = 0, 9 do
        local t = tr[slot]
        local id = type(t) == 'table' and tonumber(t.item_id) or nil
        if id and id > 0 then
            local old = slot_item[slot]
            slot_item[slot] = { id = id, c = math.max(1, tonumber(t.count) or 1),
                                key = old and old.id == id and old.key or nil }
            consider(slot, id, id .. ':list' .. list_rev, d)
            d = d + STEP_GAP
        end
    end
end

-- -- auto toss --------------------------------------------------------------

-- A short record of what auto toss did, in data/autotoss-log.txt, only while
-- it's on (to find out why something wasn't tossed).
local function tlog(fmt, ...)
    if not st.toss then return end
    local path = windower.addon_path .. 'data/autotoss-log.txt'
    local f = io.open(path, 'a')
    if not f then return end
    local size = f:seek('end') or 0
    if size > 100000 then f:close(); f = io.open(path, 'w'); if not f then return end end
    local ok, line = pcall(string.format, fmt, ...)
    f:write(os.date('%Y-%m-%d %H:%M:%S '), ok and line or fmt, '\n')
    f:close()
end

-- Drop what's in inventory slot `index` (bag 0, the Inventory only) if it's
-- on the toss list. Checked again when its turn comes.
local function toss_slot(index, delay)
    if pending[index] then return end
    pending[index] = true
    push(function()
        pending[index] = nil
        if not st.toss then return end
        local ok, it = pcall(windower.ffxi.get_items, 0, index)
        if not ok or type(it) ~= 'table' then return end
        local id, n = tonumber(it.id) or 0, tonumber(it.count) or 0
        if id == 0 or n <= 0 or not st.tosslist[id] then return end
        if (tonumber(it.status) or 0) ~= 0 then         -- equipped, in a bazaar, ...
            tlog('not dropped: %s in slot %d is in use (status %s)', item_name(id), index, tostring(it.status))
            return
        end
        windower.ffxi.drop_item(index, n)
        tlog('dropped %s x%d from inventory slot %d', item_name(id), n, index)
        note('toss', id, n, true)
    end, delay or FIRST_DELAY)
end

-- Every listed item in the inventory now (when it's turned on, or the list changes).
local function toss_all_listed()
    local ok, bag = pcall(windower.ffxi.get_items, 0)
    if not ok or type(bag) ~= 'table' then return end
    for i = 1, tonumber(bag.max) or 80 do
        local it = bag[i]
        if type(it) == 'table' and st.tosslist[tonumber(it.id) or 0] and (tonumber(it.count) or 0) > 0 then
            toss_slot(i, 0.3)
        end
    end
end

-- -- what the app sends -------------------------------------------------------

-- autoloot on|off <loot ids> <pass ids>
function G.actions.autoloot(onoff, loot_ids, pass_ids)
    if onoff ~= 'on' and onoff ~= 'off' then return nil, 'unknown setting' end
    local loot, nl = id_set(loot_ids)
    local pass, np = id_set(pass_ids)
    for id in pairs(loot) do
        if pass[id] then pass[id] = nil; np = np - 1 end      -- loot wins if both
    end
    return {
        steps = { function()
            st.loot, st.pass, st.nl, st.np = loot, pass, nl, np
            st.on = onoff == 'on'
            list_rev = list_rev + 1
            -- turned on, or new lists while on: look at the pool again
            if st.on then sweep_pool() end
            return true
        end },
        what = onoff == 'on' and ('auto loot / pass is on: %d to lot, %d to pass'):format(nl, np)
                              or 'auto loot / pass is off',
    }
end

-- autotoss on|off <toss ids>
function G.actions.autotoss(onoff, toss_ids)
    if onoff ~= 'on' and onoff ~= 'off' then return nil, 'unknown setting' end
    local list, nt = id_set(toss_ids)
    return {
        steps = { function()
            st.tosslist, st.nt = list, nt
            st.toss = onoff == 'on'
            if st.toss then tlog('auto toss on: %d item(s) listed', nt); toss_all_listed() end
            return true
        end },
        what = onoff == 'on' and ('auto toss is on: %d item%s'):format(nt, nt == 1 and '' or 's')
                              or 'auto toss is off',
    }
end

local function left_pool(p)
    local slot = p['Index']
    if slot and (tonumber(p['Drop']) or 0) ~= 0 then
        slot_item[slot] = nil
        handled[slot], acted[slot], queued[slot] = nil, nil, nil
    end
end

windower.register_event('incoming chunk', function(id, original)
    if not packets then return end
    if id == 0x0D2 then
        local ok, p = pcall(packets.parse, 'incoming', original)
        if ok and p and p['Item'] and p['Item'] ~= 0 and p['Index'] then
            local key = p['Item'] .. ':' .. tostring(p['Timestamp'])
            local old = slot_item[p['Index']]
            if old and (old.id ~= p['Item'] or (old.key and old.key ~= key)) then
                acted[p['Index']], queued[p['Index']] = nil, nil     -- a new item in that slot
            end
            slot_item[p['Index']] = { id = p['Item'], c = math.max(1, tonumber(p['Count']) or 1), key = key }
            consider(p['Index'], p['Item'], key)
        end
    elseif id == 0x0D3 then
        local ok, p = pcall(packets.parse, 'incoming', original)
        if ok and p then pcall(left_pool, p) end
    elseif (id == 0x020 or id == 0x01F or id == 0x01E) and st.toss then
        -- something changed in a bag slot: only the Inventory (bag 0) counts
        local ok, p = pcall(packets.parse, 'incoming', original)
        if ok and p and p['Bag'] == 0 and p['Index'] and (tonumber(p['Count']) or 0) > 0 then
            local item = tonumber(p['Item'])          -- 0x01E has none: checked when its turn comes
            if not item or item == 0 or st.tosslist[item] then toss_slot(p['Index']) end
        end
    end
end)

windower.register_event('zone change', function()
    handled, slot_item, queue, pending, acted, queued = {}, {}, {}, {}, {}, {}
end)

-- For the status frame: on/off, how many items on each list, and the last
-- few things done automatically.
function A.status()
    local top = done[1]
    local s = table.concat({ tostring(st.on), tostring(st.toss), st.nl, st.np, st.nt, top and top.i or 0 }, '|')
    if s ~= sig then
        sig = s
        frozen = protocol_freeze({ on = st.on, toss = st.toss, nl = st.nl, np = st.np, nt = st.nt, done = done })
    end
    return frozen
end

-- for tests
A._state, A._toss_slot, A._left, A._consider = st, toss_slot, left_pool, consider

end }
