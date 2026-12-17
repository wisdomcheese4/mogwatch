-- MogWatch addon: Put items in your bazaar, change their price, take them out.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.11.1', run = function(mw) setfenv(1, mw)
-- From the app's Inventory (right-click an item, or tap it on a phone) pick
-- Bazaar..., type a price and tap Set. That sends the same three requests the
-- game's own bazaar menu sends: open your bazaar to set prices (outgoing
-- 0x10B), the price for that inventory slot (0x10A), close it again (0x109).
-- A price of 0 takes the item out of your bazaar. Only your inventory can be
-- in a bazaar, so an item in another bag (Satchel, Sack, Case, a Wardrobe, or
-- in your Mog House the Safe, Storage or Locker) is taken out to your
-- inventory first and priced two seconds later: one tap, one request, its
-- steps once each. Two seconds after the price, one look sees whether the
-- game took it and the app says so. Nothing repeats. Like every game command,
-- it needs the PIN and the local network (gamecmd.lua).

local G = game_commands
local GAP = 2
local MAX_PRICE = 999999999
local OPEN, PRICE, CLOSE = 0x10B, 0x10A, 0x109
local IN_BAZAAR = 25                 -- an inventory item's status while it's in your bazaar

local function name_of(r) return r and (r.en or r.english) or 'that item' end

local function inject(id, fields)
    packets.inject(packets.new('outgoing', id, fields or {}))
end

-- open, price, close: the game's own bazaar menu, for one inventory slot
local function set_price(slot, price)
    if not packets or not packets.new or not packets.inject then
        return false, 'this Windower can\'t send that request (packets library missing)'
    end
    inject(OPEN, { _unknown1 = 0 })
    inject(PRICE, { ['Inventory Index'] = slot, Price = price })
    inject(CLOSE)
    return true
end

-- The item in an inventory slot, in your bazaar or not (bagmove's item_at
-- turns down items in a bazaar, which is just what this one is for).
local function inventory_item(spec)
    local id, slot = tostring(spec or ''):match('^(%d+):(%d+)$')
    id, slot = tonumber(id), tonumber(slot)
    if not id or not slot then return nil, 'that item is not readable' end
    local inv = G.read_bag(0)
    local it = inv and inv[slot]
    if type(it) ~= 'table' or it.id ~= id or (tonumber(it.count) or 0) < 1 then
        return nil, 'that item is not there any more (the list may be a moment behind)'
    end
    local status = tonumber(it.status) or 0
    if status == 5 then return nil, 'you are wearing that; take it off first' end
    if status ~= 0 and status ~= IN_BAZAAR then return nil, 'that item is in use (a trade or a synth)' end
    return { id = id, slot = slot, count = tonumber(it.count) or 1, res = G.item_res(id),
             price = tonumber(it.bazaar) or 0, listed = status == IN_BAZAAR or (tonumber(it.bazaar) or 0) > 0 }
end

-- Two seconds after the price: did the game take it?
local function check(slot, item_id, price, name)
    return function()
        local inv = G.read_bag(0)
        local it = inv and inv[slot]
        local now = type(it) == 'table' and it.id == item_id and (tonumber(it.bazaar) or 0) or nil
        if price == 0 then
            if now == nil or now == 0 then return true end
            return false, name .. ' is still in your bazaar; the game didn\'t take it out.'
        end
        if now == price then return true end
        return false, ('the game didn\'t take the price for %s. Rare/Ex items can\'t go in a bazaar, ' ..
            'and you can\'t set one up everywhere (in a Mog House, an event or a fight).'):format(name)
    end
end

local function what_text(name, count, price, was)
    local n = count > 1 and (' x' .. count) or ''
    if price == 0 then return ('take %s%s out of your bazaar'):format(name, n) end
    if was and was > 0 then return ('change %s%s to %s gil each in your bazaar'):format(name, n, G.gil_text(price)) end
    return ('put %s%s in your bazaar for %s gil each'):format(name, n, G.gil_text(price))
end

G.gil_text = G.gil_text or function(n)
    local s = tostring(math.floor(n))
    while true do
        local a, k = s:gsub('^(%d+)(%d%d%d)', '%1,%2')
        s = a
        if k == 0 then return s end
    end
end

function G.actions.bazaar(bag_key, spec, price_text)
    local price = tonumber(tostring(price_text or ''):match('^%d+$') or '')
    if not price or price > MAX_PRICE then
        return nil, 'the price has to be a whole number of gil, 0 (take it out) up to 999,999,999'
    end
    if bag_key == 'inventory' then
        local item, why = inventory_item(spec)
        if not item then return nil, why end
        local name = name_of(item.res)
        if price == 0 and not item.listed then return nil, name .. ' isn\'t in your bazaar' end
        if price > 0 and item.listed and item.price == price then
            return nil, ('%s is already in your bazaar for %s gil'):format(name, G.gil_text(price))
        end
        return {
            steps = { function() return set_price(item.slot, price) end, check(item.slot, item.id, price, name) },
            gap = GAP,
            what = what_text(name, item.count, price, item.price),
            busy = 'still setting a bazaar price; try again in a few seconds.',
        }
    end
    if price == 0 then return nil, 'only items in your inventory can be in your bazaar' end
    local from = G.bag_id(bag_key)
    if not from then return nil, 'items can go in your bazaar from your inventory and the bags MogWatch can move from' end
    local item, why = G.item_at(bag_key, spec)
    if not item then return nil, why end
    local name = name_of(item.res)
    if G.free_slots('inventory') < 1 then
        return nil, 'your inventory is full; the item goes there before it can go in your bazaar, so make room first'
    end
    local before = G.stacks_of(item.id)
    local landed = {}         -- the inventory slot it arrived in
    return {
        steps = {
            function() windower.ffxi.get_item(from, item.slot, item.count); return true end,
            function()
                for i, got in pairs(G.stacks_of(item.id)) do
                    if got > (before[i] or 0) then landed.slot = i end
                end
                if not landed.slot then
                    return false, ('%s did not reach your inventory in time, so it wasn\'t priced. It may still be in %s.')
                        :format(name, G.bag_label(bag_key))
                end
                return set_price(landed.slot, price)
            end,
            function()
                if not landed.slot then return true end
                return check(landed.slot, item.id, price, name)()
            end,
        },
        gap = GAP,
        what = what_text(name, item.count, price) .. (' (from %s, through your inventory)'):format(G.bag_label(bag_key)),
        busy = 'still moving an item to your bazaar; try again in a few seconds.',
    }
end

end }
