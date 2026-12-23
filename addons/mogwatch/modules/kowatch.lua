-- MogWatch addon: KO watch (1.11.0). Which Raise you can cast right now, for the app's Healer view.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- The Healer view moves a KO'd party member to the top in red, with how
-- long they've been down and the Raise to use. This says which Raise: the
-- strongest one you have learned and can cast on your main or support job
-- at your level now (Arise, Raise III, Raise II, Raise), or nothing when
-- you can't raise. It only reads; nothing is sent to the game.

ko_watch = {}

local RAISES = { 494, 140, 13, 12 }     -- Arise, Raise III, Raise II, Raise (strongest first)
local cache, cache_at = nil, -1e9

local function level_ok(spell, job_id, level)
    local need = type(spell.levels) == 'table' and job_id and spell.levels[job_id]
    return need and level and level >= need
end

local function best_raise()
    if not res or not res.spells then return nil end
    local okP, me = pcall(windower.ffxi.get_player)
    local okS, known = pcall(windower.ffxi.get_spells)
    if not okP or type(me) ~= 'table' or not okS or type(known) ~= 'table' then return nil end
    for _, id in ipairs(RAISES) do
        local s = res.spells[id]
        if s and known[id] and (level_ok(s, me.main_job_id, me.main_job_level)
                                or level_ok(s, me.sub_job_id, me.sub_job_level)) then
            return s.en
        end
    end
    return nil
end

-- For the status frame: { r = 'Raise II' } or { } when you can't raise.
-- Worked out at most every 5 seconds.
function ko_watch.frame()
    local now = os.clock()
    if cache and now - cache_at < 5 then return cache end
    cache_at = now
    local r = best_raise()
    if not cache or cache.r ~= r then
        cache = protocol_freeze and protocol_freeze({ r = r }) or { r = r }
    end
    return cache
end

end }
