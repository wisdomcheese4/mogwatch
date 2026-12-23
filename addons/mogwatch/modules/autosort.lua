-- MogWatch addon: Auto sort from the app (the Auto sort button on the
-- Inventory page).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- One tap asks the game to sort one bag, the same request the game's own
-- Sort sends (outgoing packet 0x03A with the bag's number). The game does
-- the sorting; nothing is moved item by item, and it is sent once. Like
-- every game command, it needs the PIN and the local network (gamecmd.lua).
-- The idea of sending the game's sort request comes from the Treasury
-- addon by Ihina; this is MogWatch's own code.

local G = game_commands

local BAGS = { inventory = 0, satchel = 5, sack = 6, case = 7, wardrobe = 8, wardrobe2 = 10, wardrobe3 = 11,
               wardrobe4 = 12, wardrobe5 = 13, wardrobe6 = 14, wardrobe7 = 15, wardrobe8 = 16 }
local LABELS = { inventory = 'Inventory', satchel = 'Mog Satchel', sack = 'Mog Sack', case = 'Mog Case',
                 wardrobe = 'Mog Wardrobe' }
for i = 2, 8 do LABELS['wardrobe' .. i] = 'Mog Wardrobe ' .. i end

function G.actions.sort(bag_key)
    bag_key = bag_key or 'inventory'
    local id = BAGS[bag_key]
    if not id then return nil, 'MogWatch can\'t sort that bag' end
    if not packets or not packets.new or not packets.inject then
        return nil, 'this Windower has no packets library, so MogWatch can\'t ask the game to sort'
    end
    local info = windower.ffxi.get_info()
    if not info or not info.logged_in then return nil, 'you are not logged in' end
    local bag = windower.ffxi.get_items(id)
    if not bag or bag.enabled == false or (bag.max or 0) == 0 then
        return nil, LABELS[bag_key] .. ' is not available to you'
    end
    return {
        steps = { function()
            packets.inject(packets.new('outgoing', 0x03A, { ['Bag'] = id }))
            return true
        end },
        what = 'sort your ' .. LABELS[bag_key],
    }
end

end }
