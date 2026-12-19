-- MogWatch addon: Mog House moves: Mog Safe, Safe 2, Storage and Locker.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.1', run = function(mw) setfenv(1, mw)
-- In your Mog House, "Move to" in the app also offers Mog Safe, Mog Safe 2,
-- Storage and Mog Locker, and items in them can be moved out. The game only
-- reaches those bags there, so outside it they aren't offered, and a request
-- for one is refused. Moves work like the others (bagmove.lua): one tap,
-- through your inventory when neither bag is your inventory (two steps), and
-- if your inventory is full to start with, nothing moves. If the second step
-- fails, the item goes back (putback.lua).

local G = game_commands

local function in_mog_house()
    local ok, info = pcall(windower.ffxi.get_info)
    return ok and type(info) == 'table' and info.mog_house == true
end
G.in_mog_house = in_mog_house

local BAGS = {
    safe = { 1, 'your Mog Safe', 'Mog Safe' }, safe2 = { 9, 'your Mog Safe 2', 'Mog Safe 2' },
    storage = { 2, 'your Storage', 'Storage' }, locker = { 4, 'your Mog Locker', 'Mog Locker' },
}
G.extra_bags = G.extra_bags or {}
for key, b in pairs(BAGS) do
    local short = b[3]
    G.extra_bags[key] = {
        id = b[1], label = b[2],
        reachable = function()
            if in_mog_house() then return true end
            return false, short .. ' can only be reached in your Mog House'
        end,
    }
end

-- For the status frame: true while you're in your Mog House (the app only
-- offers these bags then).
mog_house = { frame = function() return in_mog_house() or nil end }

end }
