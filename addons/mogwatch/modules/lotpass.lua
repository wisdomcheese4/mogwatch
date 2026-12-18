-- MogWatch addon: Lot and Pass on treasure pool items from the app.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.0', run = function(mw) setfenv(1, mw)
-- The Treasure pool page has Lot and Pass next to each item, and Lot all /
-- Pass all above the list. One tap lots or passes once, exactly like the
-- game's own Treasure menu. Lot all and Pass all go through the items one
-- at a time, half a second apart, and only on items you haven't lotted or
-- passed on yet. Nothing repeats. Like every
-- game command, it needs the PIN and the local network (gamecmd.lua).

local G = game_commands
local GAP = 0.5            -- seconds between two items for Lot all / Pass all

local function me()
    local p = windower.ffxi.get_player()
    return p and p.name or nil
end

-- What's in the pool now: { [slot] = {name =, mine = lot | -1 (passed) | nil} }.
local function pool_now()
    local out, name = {}, me()
    local st = treasure and treasure.status() or nil
    for _, e in ipairs(st and st.pool or {}) do
        local mine
        for _, l in ipairs(e.lots or {}) do
            if l.n == name then mine = l.pass and -1 or l.lot end
        end
        out[e.slot] = { name = e.name or 'that item', mine = mine }
    end
    -- items that were in the pool before the addon was loaded
    local ok, items = pcall(windower.ffxi.get_items)
    local tr = ok and type(items) == 'table' and items.treasure or nil
    if type(tr) == 'table' then
        for slot = 0, 9 do
            local t = tr[slot]
            if type(t) == 'table' and (tonumber(t.item_id) or 0) > 0 and not out[slot] then
                local r = res and res.items and res.items[t.item_id]
                out[slot] = { name = r and (r.en or r.english) or 'that item' }
            end
        end
    end
    return out
end

local function one(fn_name, slot)
    return function()
        local f = windower.ffxi[fn_name]
        if not f then return false, 'this Windower can\'t lot or pass' end
        f(slot)
        return true
    end
end

local function make(kind, which)
    local fn_name = kind == 'lot' and 'lot_item' or 'pass_item'
    local pool = pool_now()
    if which == 'all' then
        local steps, names = {}, {}
        for slot = 0, 9 do
            local e = pool[slot]
            -- only items you haven't lotted or passed on yet (Pass all never
            -- takes back a lot you made)
            if e and e.mine == nil then
                steps[#steps + 1] = one(fn_name, slot)
                names[#names + 1] = e.name
            end
        end
        if #steps == 0 then
            return nil, kind == 'lot' and 'nothing left to lot on' or 'nothing left to pass'
        end
        return { steps = steps, gap = GAP, what = (kind == 'lot' and 'lot on ' or 'pass on ') .. table.concat(names, ', '),
                 busy = 'still going through the treasure pool; try again in a few seconds.' }
    end
    local slot = tonumber(which)
    if not slot or slot ~= math.floor(slot) or slot < 0 or slot > 9 then return nil, 'not a treasure pool item' end
    local e = pool[slot]
    if not e then return nil, 'that item is not in the treasure pool any more' end
    if kind == 'lot' and e.mine and e.mine >= 0 then return nil, 'you already lotted on ' .. e.name end
    if e.mine == -1 then return nil, 'you already passed on ' .. e.name end
    return { steps = { one(fn_name, slot) }, what = kind .. ' on ' .. e.name }
end

function G.actions.lot(which) return make('lot', which) end
G.actions['pass'] = function(which) return make('pass', which) end

end }
