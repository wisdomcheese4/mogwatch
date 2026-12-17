-- MogWatch addon: Temporary items for the app's Inventory page.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.11.1', run = function(mw) setfenv(1, mw)
-- Temporary items (the ones a battlefield or event hands out, gone when you
-- leave) live in a bag of their own that doesn't use your inventory's
-- slots. The app lists them in their own section of Loot > Inventory, with
-- one-tap Use (the normal /item command, game commands only). The shared
-- bag reader (inventory.lua) already reads that bag in turn; this sends its
-- items whenever they change: { it = { {name, count, id, actions, '', slot}, ... } }.

local G = game_commands
local built, seen = nil, nil

local function frame()
    local stamp = bags.stamp('temporary')
    if stamp == seen and built then return built end
    local bag = bags.get('temporary')
    if type(bag) ~= 'table' then return built end
    seen = stamp
    local list = {}
    for i = 1, math.min(tonumber(bag.max) or 80, 80) do
        local it = bag[i]
        if type(it) == 'table' and it.id and it.id ~= 0 and it.id ~= 65535 then
            local r = G.item_res(it.id)
            local name = r and (r.en or r.english or r.name) or ('Item #' .. tostring(it.id))
            list[#list + 1] = { name, tonumber(it.count) or 1, it.id, G.item_actions(r), '', i }
        end
    end
    built = protocol_freeze({ it = list })
    return built
end

temp_items = { frame = frame }

end }
