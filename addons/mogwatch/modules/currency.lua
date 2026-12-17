-- MogWatch addon: Currencies (sparks, Unity accolades and the rest) from chat lines.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.11.1', run = function(mw) setfenv(1, mw)
-- The game prints a line when you gain a currency, often with your new
-- total: "You receive 1,000 sparks of eminence and now possess a total of
-- 45,000.", "You receive 100 Unity accolades for a total of 5,300!",
-- "Kaelynn obtains 500 bayld.". Each such line becomes one event for the
-- app: which currency, how much was gained, and the total when the line
-- gives one. The app keeps the totals (per character, between sessions)
-- and shows them on its Currency page.
--
-- Only the game's own system lines count: chat from players (say, party,
-- linkshell, tells...) is skipped, so nobody can change your numbers by
-- typing them. This only reads lines; it sends nothing to the game.

currency_tracker = (function()
    -- key, the words the game uses (lower case), and an optional word
    -- that can sit between the number and the name ("points of").
    local CURRENCIES = {
        { 'sparks', 'sparks of eminence' },
        { 'accolades', 'unity accolades' },
        { 'conquest', 'conquest points' },
        { 'standing', 'imperial standing', 'points of ' },
        { 'notes', 'allied notes' },
        { 'bayld', 'bayld' },
        { 'cruor', 'cruor' },
        { 'beads', 'escha beads' },
        { 'silt', 'escha silt' },
        { 'plasm', 'mweya plasm corpuscles' },
        { 'hallmarks', 'hallmarks' },
        { 'potpourri', 'potpourri' },
        { 'gallimaufry', 'gallimaufry' },
        { 'kinetic', 'kinetic units' },
        { 'ichor', 'ichor' },
        { 'credits', 'resistance credits' },
        { 'segments', 'mog segments' },
        { 'zeni', 'zeni', 'points of ' },
        { 'login', 'login points' },
        { 'domain', 'domain points' },
        { 'voidstones', 'voidstones' },
    }
    -- Player chat (say, shout, tell, party, linkshell, emote, yell, Unity,
    -- linkshell 2...): never read for currencies.
    local PLAYER_MODES = {}
    for m = 0, 15 do PLAYER_MODES[m] = true end
    for _, m in ipairs({ 26, 27, 212, 213, 214, 215, 216, 217, 218, 219, 220, 221, 222 }) do PLAYER_MODES[m] = true end
    -- Words that mark a line as a gain or a total, not an NPC's price.
    local GAIN_WORDS = { 'receive', 'obtain', 'earn', 'gain', 'award', 'acquire', 'get ' }
    local MAX_EVENTS = 30

    local session = os.time() * 1000 + math.random(0, 999)
    local events, n = {}, 0
    local frozen, dirty = nil, true

    local function strip(text)
        text = text:gsub('\239[\39\40]', '')
        text = text:gsub('[\30\31\127].', '')
        text = text:gsub('%c', ' ')
        return text
    end

    local function number(s)
        if not s then return nil end
        local v = tonumber((s:gsub(',', '')))
        return v and v >= 0 and v < 1e12 and v or nil
    end

    local function has_any(low, words)
        for _, w in ipairs(words) do
            if low:find(w, 1, true) then return true end
        end
        return false
    end

    -- One chat line. Returns the event it made, or nil.
    local function on_line(text, mode)
        if type(text) ~= 'string' or PLAYER_MODES[mode] then return nil end
        local low = strip(text):lower()
        if not low:find('%d') or not has_any(low, GAIN_WORDS) and not low:find('total', 1, true) then return nil end
        for _, c in ipairs(CURRENCIES) do
            local key, name, between = c[1], c[2], c[3]
            local at = low:find(name, 1, true)
            if at then
                local before = low:sub(1, at - 1)
                if between and before:sub(-#between) == between then before = before:sub(1, -#between - 1) end
                local just_before = number(before:match('([%d,]+)%s+$'))
                local gained, total
                if before:match('total of%s+[%d,]+%s+$') or before:match('have%s+[%d,]+%s+$')
                    or before:match('possess%s+[%d,]+%s+$') then
                    total = just_before                         -- "you now have a total of 3,000 bayld"
                else
                    gained = just_before
                    total = number(low:match('total of%s+([%d,]+)', at))
                        or number(low:match('now have%s+([%d,]+)', at))
                        or number(low:match('now possess%s+([%d,]+)', at))
                end
                -- "Pippaporo obtains 500 bayld.": someone else's
                local who = before:match('^(%a+)%s+%a+%s+[%d,]+%s+$')
                local me = windower.ffxi.get_player()
                me = me and me.name and me.name:lower() or nil
                if who and who ~= 'you' and me and who ~= me then return nil end
                if gained or total then
                    if gained and not total and not has_any(before, GAIN_WORDS) then return nil end
                    n = n + 1
                    local e = { i = n, k = key, g = gained, t = total, at = os.time() }
                    events[#events + 1] = e
                    if #events > MAX_EVENTS then table.remove(events, 1) end
                    dirty = true
                    return e
                end
                return nil
            end
        end
        return nil
    end

    local function frame()
        if dirty then
            dirty = false
            frozen = protocol_freeze({ s = session, n = n, e = events })
        end
        return frozen
    end

    windower.register_event('incoming text', function(original, _modified, mode)
        pcall(on_line, original, mode)
    end)

    return { frame = frame, _on_line = on_line }
end)()

end }
