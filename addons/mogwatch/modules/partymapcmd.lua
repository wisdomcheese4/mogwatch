-- MogWatch addon: Party positions from the app (the Party button on the map).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- One tap asks the game where your faraway party and alliance members are,
-- the same request the game sends when you open its map (outgoing packet
-- 0x0D2, "Party Marker Request" in Windower's packets library, with the zone
-- you're in). The answers come back the usual way (0x0A0, partymarkers.lua)
-- and show on the map. It never asks again on its own. Like every game
-- command, it needs the PIN and the local network (gamecmd.lua).

local G = game_commands

function G.actions.partymap()
    if not packets or not packets.new or not packets.inject then
        return nil, 'this Windower has no packets library, so MogWatch can\'t ask where your party is'
    end
    local info = windower.ffxi.get_info()
    if not info or not info.logged_in then return nil, 'you are not logged in' end
    if not info.zone then return nil, 'MogWatch doesn\'t know which zone you\'re in yet' end
    return {
        steps = { function()
            packets.inject(packets.new('outgoing', 0x0D2, { ['Zone'] = info.zone }))
            return true
        end },
        what = 'party positions',
    }
end

end }
