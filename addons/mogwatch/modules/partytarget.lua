-- MogWatch addon: Target a party member from the app's Party page.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.10.0', run = function(mw) setfenv(1, mw)
-- A tap on a party member in the app asks for /target with that member's
-- party slot (<p1>, <a10>...), the way a player would type it. Only names
-- in your party or alliance right now are accepted. Like every game
-- command, it goes through the PIN and local-network checks in gamecmd.lua.

local SLOTS = { 'p0', 'p1', 'p2', 'p3', 'p4', 'p5',
                'a10', 'a11', 'a12', 'a13', 'a14', 'a15', 'a20', 'a21', 'a22', 'a23', 'a24', 'a25' }

function game_commands.actions.target(name)
    name = tostring(name or '')
    if name == '' or #name > 24 or name:find('[^%w \'%.%-]') then
        return nil, 'not a party member: ' .. name
    end
    local ok, party = pcall(windower.ffxi.get_party)
    if not ok or type(party) ~= 'table' then
        return nil, 'the party list is not available right now'
    end
    for _, slot in ipairs(SLOTS) do
        local m = party[slot]
        if type(m) == 'table' and m.name == name then
            return slot == 'p0' and '/target <me>' or ('/target <%s>'):format(slot)
        end
    end
    return nil, name .. ' is not in your party'
end

end }
