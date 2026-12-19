-- MogWatch addon: Toss from any bag (through your inventory).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.1', run = function(mw) setfenv(1, mw)
-- The game only drops items from your inventory (toss.lua). For an item in
-- another bag (Satchel, Sack, Case, a Wardrobe, or in your Mog House the
-- Safe, Storage or Locker), the app still asks "Toss ...?" first; once you
-- confirm, this takes the item out to your inventory and, two seconds later,
-- drops exactly what arrived. One request, two steps, once each. If your
-- inventory is full to start with, nothing moves. If the item doesn't reach
-- your inventory in time, nothing is dropped.

local G = game_commands
local GAP = 2
local inventory_toss = G.actions.toss

function G.actions.toss(bag_key, spec)
    if bag_key == 'inventory' then return inventory_toss(bag_key, spec) end
    if bag_key == 'temporary' then return nil, 'temporary items can\'t be tossed from MogWatch' end
    local from = G.bag_id(bag_key)
    if not from then return nil, 'items can be tossed from your inventory and the bags MogWatch can move from' end
    local item, why = G.item_at(bag_key, spec)
    if not item then return nil, why end
    local r = item.res
    local name = r and (r.en or r.english) or 'that item'
    if G.free_slots('inventory') < 1 then
        return nil, 'your inventory is full; the item goes there before it can be tossed, so make room first'
    end
    local before = G.stacks_of(item.id)
    local label = G.bag_label(bag_key)
    return {
        steps = {
            function() windower.ffxi.get_item(from, item.slot, item.count); return true end,
            function()
                local slot, amount
                for i, got in pairs(G.stacks_of(item.id)) do
                    local was = before[i] or 0
                    if got > was then slot, amount = i, math.min(got - was, item.count) end
                end
                if not slot then
                    return false, ('%s did not reach your inventory in time, so nothing was tossed. It may still be in %s.')
                        :format(name, label)
                end
                windower.ffxi.drop_item(slot, amount)
                return true
            end,
        },
        gap = GAP,
        what = ('toss %s%s (from %s, through your inventory)'):format(name, item.count > 1 and (' x' .. item.count) or '',
                                                                     label),
        busy = 'still tossing an item through your inventory; try again in a few seconds.',
    }
end

end }
