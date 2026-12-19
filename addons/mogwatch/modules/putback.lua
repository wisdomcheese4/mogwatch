-- MogWatch addon: Put it back: when a move through your inventory stops halfway.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.1', run = function(mw) setfenv(1, mw)
-- A move between two bags that aren't your inventory goes through it
-- (bagmove.lua): out of the first bag, then into the second. If that second
-- step can't happen (the bag filled up in the meantime, or the game won't
-- put that item there), the item would be left in your inventory. Instead
-- it goes back to the bag it came from, once, and the app says why.
--
-- Nothing here runs on its own: it's part of the one move you asked for.
-- After the second step, one look a couple of seconds later sees whether the
-- item left your inventory; if it's still there, it goes back. No retries.

local G = game_commands

-- Puts `amount` of what's in inventory slot `slot` back in its first bag
-- (bag number `from_id`, key `from_key`). Returns false and the message
-- for the app (the request didn't finish as asked, whichever way this goes).
function G.put_back(from_id, from_key, slot, amount, name, why)
    local label = G.bag_label(from_key)
    if from_key == 'inventory' then
        return false, ('%s; %s is still in your inventory.'):format(why, name)
    end
    if G.free_slots_id(from_id) < 1 then
        return false, ('%s, and %s has no room now; %s is in your inventory.'):format(why, label, name)
    end
    local ok = pcall(windower.ffxi.put_item, from_id, slot, amount)
    if not ok then
        return false, ('%s; %s is in your inventory.'):format(why, name)
    end
    return false, ('%s; %s was put back in %s.'):format(why, name, label)
end

-- The step after "put it in the other bag": did it leave the inventory?
-- `moving` is filled in by that step: { slot =, amount =, had = } (had: how
-- many were in that inventory slot just before).
function G.arrived_check(from_id, from_key, to_key, item_id, name, moving)
    return function()
        if not moving.slot then return true end      -- the step before already said what happened
        local now = G.stacks_of(item_id)[moving.slot] or 0
        if now < moving.had then return true end    -- it left: done
        return G.put_back(from_id, from_key, moving.slot, moving.amount, name,
            ('%s didn\'t take %s (it may be full, or that item can\'t go there)'):format(G.bag_label(to_key), name))
    end
end

end }
