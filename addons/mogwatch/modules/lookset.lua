-- MogWatch addon: Saved looks for lockstyle (head, body, hands, legs, feet).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- The app can save what you're wearing in these five slots under a name,
-- and put that look back on with one tap: /equip for each saved piece,
-- then /lockstyle on to lock it, one command a second. The player asked for that order once; it
-- doesn't repeat. If any piece is missing or your job can't wear it,
-- nothing at all is sent. Like every game command, it goes through the PIN
-- and local-network checks in gamecmd.lua.

local G = game_commands
local LOOK_SLOTS = { 'head', 'body', 'hands', 'legs', 'feet' }
local STEP_GAP = 1              -- seconds between two typed commands (one per frame, never together)
local LOCK_DELAY = 2            -- seconds for the gear to go on before locking

-- What you're wearing in the five slots, for the status frame:
-- { {slot, item id, name}, ... } (id 0 when the slot is empty). Read at
-- most once a second.
local look_cache, look_at = nil, -1
function G.look_frame()
    local now = os.clock()
    if look_cache and now - look_at < 1 then return look_cache end
    look_at = now
    local ok, eq = pcall(windower.ffxi.get_items, 'equipment')
    if not ok or type(eq) ~= 'table' then return look_cache end
    local out = {}
    for _, slot in ipairs(LOOK_SLOTS) do
        local idx, bag, id, name = eq[slot] or 0, eq[slot .. '_bag'] or 0, 0, ''
        if idx > 0 then
            local okI, it = pcall(windower.ffxi.get_items, bag, idx)
            if okI and type(it) == 'table' and (it.id or 0) > 0 then
                id = it.id
                local item = G.item_res(id)
                name = item and (item.en or item.english or item.name) or ''
            end
        end
        out[#out + 1] = { slot, id, name }
    end
    look_cache = protocol_freeze and protocol_freeze(out) or out
    return look_cache
end

-- Whether a job (by id) may wear an item: res gives a set of job ids or a
-- bit mask.
local function job_ok(item, job_id)
    local j = item.jobs
    if type(j) == 'table' then
        for k, v in pairs(j) do
            if (v == true and k == job_id) or v == job_id then return true end
        end
        return false
    elseif type(j) == 'number' then
        return math.floor(j / 2 ^ job_id) % 2 == 1
    end
    return true
end

local function in_equip_bags(item_id)
    for key, bag_id in pairs(G.EQUIP_BAGS) do
        if G.find_in_bag(key, bag_id, item_id) then return true end
    end
    return false
end

-- ids: the item numbers for head, body, hands, legs and feet, separated by
-- spaces (0 = leave that slot as it is).
function G.actions.look(ids)
    local list = {}
    for v in tostring(ids or ''):gmatch('%S+') do list[#list + 1] = tonumber(v) end
    if #list ~= #LOOK_SLOTS then return nil, 'that saved look is not readable' end
    local okP, me = pcall(windower.ffxi.get_player)
    local job_id = okP and type(me) == 'table' and me.main_job_id or nil
    local level = okP and type(me) == 'table' and me.main_job_level or 99
    local now = {}
    for i, slot in ipairs(LOOK_SLOTS) do
        local id = list[i]
        if not id then return nil, 'that saved look is not readable' end
        if id > 0 then
            local item = G.item_res(id)
            if not item then return nil, 'unknown item in that look (#' .. id .. ')' end
            local name = G.quoted_name(item)
            if not name then return nil, 'that item\'s name can\'t be typed: #' .. id end
            if not G.slot_set(item)[G.SLOT_ID[slot]] then return nil, name .. ' does not go on your ' .. slot end
            if job_id and not job_ok(item, job_id) then return nil, name .. ' can\'t be worn on your current job' end
            if (tonumber(item.level) or 0) > (tonumber(level) or 99) then
                return nil, name .. ' needs a higher level'
            end
            if not in_equip_bags(id) then return nil, name .. ' is not in your inventory or wardrobes' end
            now[#now + 1] = ('/equip %s %s'):format(slot, name)
        end
    end
    if #now == 0 then return nil, 'that look has no gear in it' end
    -- put each piece on, then lock what you're wearing. Lockstyle is never
    -- turned off here: the game refuses to turn it back on that soon.
    local steps = {}
    for _, c in ipairs(now) do steps[#steps + 1] = c end
    steps[#steps + 1] = '/lockstyle on'
    return { steps = steps, gap = STEP_GAP, last_gap = LOCK_DELAY,
             busy = 'still putting on a saved look; try again in a few seconds.' }
end

end }
