-- MogWatch addon: Slow-update notes, sent to the app (1.9.1).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.11.0', run = function(mw) setfenv(1, mw)
-- Addons run on the game's own thread, so a status update or the handling
-- of the app's commands that takes over 50 ms holds the game up for that
-- long. Until 1.9.0 MogWatch said so in the game's chat log; players found
-- that distracting (reported by Shiva.Paulu on FFXIAH), so the notes now go to the MogWatch app
-- with the next status frame (its 'perf' field), and the app lists them
-- under Menu > Slow updates. Nothing is printed in game.
--
-- At most one note per kind every 10 seconds, with how many slow ones
-- there were since the last note, so a bad patch never floods anything.
-- Notes wait here (up to 20) while the app isn't connected.

perf_notes = {
    every = 10,                 -- seconds between two notes of the same kind
    max_waiting = 20,
}

local waiting = {}              -- notes not sent to the app yet
local last_note = {}            -- kind -> os.clock() of its last note
local since = {}                -- kind -> slow ones since its last note (that one included)

-- kind: 'status' (building and sending a status update) or 'commands'
-- (handling what the app sent). took: seconds. parts: optional table of
-- name -> seconds; the three biggest over 5 ms go with the note.
function perf_notes.slow(kind, took, now, parts)
    since[kind] = (since[kind] or 0) + 1
    if last_note[kind] and (now - last_note[kind]) < perf_notes.every then
        return
    end
    local list = {}
    for name, t in pairs(parts or {}) do
        if t >= 0.005 then
            list[#list + 1] = { name = name, t = t }
        end
    end
    table.sort(list, function(a, b) return a.t > b.t end)
    local text = {}
    for i = 1, math.min(#list, 3) do
        text[i] = ('%s %d ms'):format(list[i].name, list[i].t * 1000)
    end
    waiting[#waiting + 1] = {
        k = kind,
        ms = math.floor(took * 1000 + 0.5),
        p = #text > 0 and table.concat(text, ', ') or nil,
        n = since[kind],                                    -- slow ones this note stands for
        s = last_note[kind] and math.floor(now - last_note[kind] + 0.5) or nil,   -- over how many seconds
        t = os.time(),
    }
    if #waiting > perf_notes.max_waiting then
        table.remove(waiting, 1)
    end
    last_note[kind], since[kind] = now, 0
end

-- The notes for the status frame being built, or nil; each goes once.
function perf_notes.frame()
    if #waiting == 0 then
        return nil
    end
    local out = waiting
    waiting = {}
    return out
end

end }
