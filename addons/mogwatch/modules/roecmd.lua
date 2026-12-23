-- MogWatch addon: Undertake and cancel Records of Eminence objectives from the app.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- The app's Records of Eminence page has Accept next to objectives you
-- haven't undertaken and Cancel next to the ones you have (Cancel asks
-- first). One tap sends the game's own "undertake" or "cancel" request for
-- that one objective, once, the same request the game's Records of
-- Eminence menu sends. Nothing repeats. Like every game command, it needs
-- the PIN and the local network (gamecmd.lua).
--
-- The roe addon by Cair does this with typed commands; this is
-- MogWatch's own version for the app.

local G = game_commands
local START, CANCEL = 0x10C, 0x10D
local WAIT = 5                -- seconds a request is remembered, so a second tap doesn't send it again
local recent = {}             -- 'accept:id' / 'cancel:id' -> os.clock() when it was sent

local function once(key, step)
    local at = recent[key]
    if at and os.clock() - at < WAIT then return nil end
    recent[key] = os.clock()
    return step
end

local function send(packet_id, objective)
    return function()
        if not packets or not packets.new or not packets.inject then
            return false, 'this Windower can\'t send that request (packets library missing)'
        end
        packets.inject(packets.new('outgoing', packet_id, { ['RoE Quest'] = objective }))
        return true
    end
end

function G.actions.roe(what, objective)
    local id = tonumber(objective)
    if not id or id ~= math.floor(id) or id < 1 or id > 4095 then return nil, 'not a Records of Eminence objective' end
    local R = roe_tracker
    if what == 'accept' then
        if R.count() == nil then
            return nil, 'MogWatch hasn\'t seen your objectives yet; zone once (or make progress on one) and try again.'
        end
        if R.is_active(id, true) then return nil, 'you have already undertaken that objective' end
        if R.count() >= R.MAX then return nil, ('you already have %d objectives; cancel one first'):format(R.MAX) end
        local step = once('accept:' .. id, send(START, id))
        if not step then return nil, 'already sent; waiting for the game to answer' end
        return { steps = { step }, what = 'undertake objective #' .. id }
    elseif what == 'cancel' then
        if R.count() == nil then
            return nil, 'MogWatch hasn\'t seen your objectives yet; zone once (or make progress on one) and try again.'
        end
        if not R.is_active(id) then return nil, 'that objective isn\'t one you have undertaken' end
        local step = once('cancel:' .. id, send(CANCEL, id))
        if not step then return nil, 'already sent; waiting for the game to answer' end
        return { steps = { step }, what = 'cancel objective #' .. id }
    end
    return nil, 'unknown Records of Eminence request'
end

end }
