-- MogWatch addon: Move items between bags from the app's Inventory page.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.5.0', run = function(mw) setfenv(1, mw)
-- Right-click an item (tap it on a phone) and pick "Move to ...":
--   * any item between your inventory, Mog Satchel, Mog Sack and Mog Case
--   * gear between any of those and any Mog Wardrobe (and wardrobe to
--     wardrobe), either way
-- The game only moves items in and out of your inventory, so a move that
-- doesn't touch the inventory goes through it: one tap takes the item out to
-- your inventory, and two seconds later puts it in the bag you picked. If
-- your inventory (or the bag you picked) is full, nothing moves and the app
-- says so. When there's more than one, the app asks: move them all, or
-- type how many. A move is asked for once; nothing repeats. Like every game
-- command, it needs the PIN and the local network (gamecmd.lua).

local G = game_commands
local THROUGH_GAP = 2      -- seconds for the item to arrive in the inventory before it goes on

local GENERAL = { inventory = 0, satchel = 5, sack = 6, case = 7 }
local WARDROBES = { wardrobe = 8, wardrobe2 = 10, wardrobe3 = 11, wardrobe4 = 12, wardrobe5 = 13,
                    wardrobe6 = 14, wardrobe7 = 15, wardrobe8 = 16 }
local LABELS = { inventory = 'your inventory', satchel = 'your Mog Satchel', sack = 'your Mog Sack',
                 case = 'your Mog Case', wardrobe = 'Mog Wardrobe' }
for i = 2, 8 do LABELS['wardrobe' .. i] = 'Mog Wardrobe ' .. i end

local function bag_id(key) return GENERAL[key] or WARDROBES[key] end
G.bag_label = function(key) return LABELS[key] or key end

-- A bag's contents, and whether it has a free slot.
local function read_bag(id)
    local ok, bag = pcall(windower.ffxi.get_items, id)
    if not ok or type(bag) ~= 'table' then return nil end
    return bag
end
local function free_slots(bag)
    if not bag or bag.enabled == false then return 0 end
    local max, used = math.min(tonumber(bag.max) or 0, 80), 0
    for i = 1, max do
        local it = bag[i]
        if type(it) == 'table' and it.id and it.id ~= 0 then used = used + 1 end
    end
    return max - used
end
G.free_slots = function(key) return free_slots(read_bag(bag_id(key) or -1)) end

-- "id:slot" from the app: the item and where it sits in its bag.
function G.item_at(bag_key, spec)
    local id, slot = tostring(spec or ''):match('^(%d+):(%d+)$')
    id, slot = tonumber(id), tonumber(slot)
    local b = GENERAL[bag_key] or WARDROBES[bag_key] or (bag_key == 'temporary' and 3) or nil
    if not id or not slot or not b then return nil, 'that item is not readable' end
    local bag = read_bag(b)
    local it = bag and bag[slot]
    if type(it) ~= 'table' or it.id ~= id or (tonumber(it.count) or 0) < 1 then
        return nil, 'that item is not there any more (the list may be a moment behind)'
    end
    if (tonumber(it.status) or 0) == 5 then return nil, 'you are wearing that; take it off first' end
    if (tonumber(it.status) or 0) ~= 0 then return nil, 'that item is in use (bazaar or trade)' end
    return { id = id, slot = slot, bag = b, count = tonumber(it.count) or 1, res = G.item_res(id) }
end

local function is_gear(r)
    return type(r) == 'table' and (r.category == 'Weapon' or r.category == 'Armor')
end
local function item_name(r) return r and (r.en or r.english) or 'that item' end

-- Inventory slots holding an item number: { [slot] = count }.
local function stacks_of(id)
    local out, inv = {}, read_bag(0)
    if not inv then return out end
    for i = 1, math.min(tonumber(inv and inv.max) or 80, 80) do
        local it = inv[i]
        if type(it) == 'table' and it.id == id then out[i] = tonumber(it.count) or 1 end
    end
    return out
end

function G.actions.move(from, to, spec, how_many)
    local a, b = bag_id(from), bag_id(to)
    if not a or not b then
        return nil, 'items can be moved between your inventory, Mog Satchel, Mog Sack, Mog Case and wardrobes'
    end
    if from == to then return nil, 'that item is already there' end
    local item, why = G.item_at(from, spec)
    if not item then return nil, why end
    local name = item_name(item.res)
    -- how many: 'all' (or nothing, from an older app) is the whole stack
    local n = item.count
    if how_many ~= nil and how_many ~= '' and how_many ~= 'all' then
        n = tonumber(tostring(how_many):match('^%d+$') or '')
        if not n or n < 1 then return nil, 'how many to move has to be a number, 1 or more' end
        if n > item.count then
            return nil, ('there %s only %d %s there'):format(item.count == 1 and 'is' or 'are', item.count, name)
        end
    end
    if (WARDROBES[from] or WARDROBES[to]) and not is_gear(item.res) then
        return nil, 'only gear goes in a wardrobe'
    end
    local target = read_bag(b)
    if not target or target.enabled == false then return nil, LABELS[to] .. ' is not available to you' end
    if free_slots(target) < 1 then return nil, LABELS[to] .. ' is full' end
    local what = ('move %s%s to %s'):format(name, n > 1 and (' x' .. n) or '', LABELS[to])
    if from == 'inventory' then
        return { steps = { function() windower.ffxi.put_item(b, item.slot, n); return true end }, what = what }
    end
    if free_slots(read_bag(0)) < 1 then
        return nil, to == 'inventory' and 'your inventory is full' or
            'your inventory is full; the item has to pass through it, so make room first'
    end
    if to == 'inventory' then
        return { steps = { function() windower.ffxi.get_item(a, item.slot, n); return true end }, what = what }
    end
    -- through the inventory: out now, on to the other bag once it's arrived
    local before = stacks_of(item.id)
    return {
        steps = {
            function() windower.ffxi.get_item(a, item.slot, n); return true end,
            function()
                local slot, amount
                for i, got in pairs(stacks_of(item.id)) do
                    local was = before[i] or 0
                    if got > was then slot, amount = i, math.min(got - was, n) end
                end
                if not slot then
                    return false, name .. ' did not reach your inventory in time; it may still be in its bag. ' ..
                        'Check, and move it from where it is.'
                end
                if free_slots(read_bag(b)) < 1 then
                    return false, LABELS[to] .. ' filled up; ' .. name .. ' is in your inventory now.'
                end
                windower.ffxi.put_item(b, slot, amount)
                return true
            end,
        },
        gap = THROUGH_GAP,
        what = what .. ' (through your inventory)',
        busy = 'still moving an item through your inventory; try again in a few seconds.',
    }
end

end }
