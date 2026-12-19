-- MogWatch addon: Toss (drop) an item from the app's Inventory page.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.1', run = function(mw) setfenv(1, mw)
-- Right-click an item in your inventory (tap it on a phone) and pick Toss.
-- The app always asks "Toss ...? It's gone for good" first; only after you
-- confirm does the request come here. The whole stack is dropped, once,
-- like the game's own Drop. This is the inventory toss; items in other bags
-- go through your inventory first (tossany.lua). Like every game command,
-- it needs the PIN and the local network (gamecmd.lua).

local G = game_commands

function G.actions.toss(bag_key, spec)
    if bag_key ~= 'inventory' then return nil, 'items can only be tossed from your inventory' end
    local item, why = G.item_at('inventory', spec)
    if not item then return nil, why end
    local r = item.res
    local name = r and (r.en or r.english) or 'that item'
    return {
        steps = { function() windower.ffxi.drop_item(item.slot, item.count); return true end },
        what = ('toss %s%s'):format(name, item.count > 1 and (' x' .. item.count) or ''),
    }
end

end }
