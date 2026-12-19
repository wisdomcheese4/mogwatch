-- MogWatch addon: Widescan from the app (the Widescan button on the map).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.1', run = function(mw) setfenv(1, mw)
-- One tap asks the game for one widescan, the same request the game's own
-- Widescan menu sends (outgoing packet 0x0F4, Flags 1). The results come
-- back the usual way (widescan.lua) and show on the map and in the app's
-- widescan list. It never scans again on its own. Like every game command,
-- it needs the PIN and the local network (gamecmd.lua).

local G = game_commands

function G.actions.widescan()
    if not packets or not packets.new or not packets.inject then
        return nil, 'this Windower has no packets library, so MogWatch can\'t ask for a widescan'
    end
    local info = windower.ffxi.get_info()
    if not info or not info.logged_in then return nil, 'you are not logged in' end
    return {
        steps = { function()
            packets.inject(packets.new('outgoing', 0x0F4, { ['Flags'] = 1 }))
            return true
        end },
        what = 'widescan',
    }
end

end }
