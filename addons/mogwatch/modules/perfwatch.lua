-- MogWatch addon: //mogwatch perf, a short in-game measurement (1.12.2).
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.2', run = function(mw) setfenv(1, mw)
-- Addons run on the game's own thread, so anything MogWatch does in a frame
-- makes that frame longer. "//mogwatch perf" (or "//mogwatch perf 120" for
-- a longer one) measures for 60 seconds while you play:
--   * every frame that took over 60 ms (a hitch you can feel), with what
--     MogWatch did since the frame before it and how long each part took;
--   * how long each of MogWatch's event handlers and each Windower call it
--     makes takes, in total and at worst;
--   * how much memory MogWatch uses and how fast it makes garbage, and the
--     frames in which Lua's garbage collector freed some.
-- Then it writes it all to data/perf-<date>-<time>.txt in the addon's
-- folder. Nothing is printed in game.
--
-- This file loads before every other part of the addon, so it can wrap the
-- handlers they register and the Windower calls they make. While no
-- measurement runs, each wrapper only checks one flag.

perf_watch = (function()
local perf_watch = {}

local HITCH = 0.060             -- a frame longer than this is a hitch
local MAX_HITCHES = 300         -- hitches written out in full (all are counted)
local clock = os.clock
local gc_count = collectgarbage
local rec = nil                 -- the measurement running now, or nil

local function stat(map, key)
    local s = map[key]
    if not s then
        s = { n = 0, t = 0, max = 0, kb = 0 }
        map[key] = s
    end
    return s
end

-- What a handler did, added to the current frame and to the totals.
local function note(key, took, kb_before, kb_after)
    local r = rec
    if not r then return end
    local s = stat(r.handlers, key)
    s.n, s.t = s.n + 1, s.t + took
    if took > s.max then s.max = took end
    if kb_after >= kb_before then
        s.kb = s.kb + (kb_after - kb_before)
        r.made = r.made + (kb_after - kb_before)
    else
        r.gc_frees = r.gc_frees + 1                -- the collector freed memory during this handler
        r.frame_gc = r.frame_gc + (kb_before - kb_after)
    end
    r.frame[key] = (r.frame[key] or 0) + took
    r.frame_total = r.frame_total + took
end

local function finish(key, t0, kb0, ...)
    if rec then note(key, clock() - t0, kb0, gc_count('count')) end
    return ...
end

local function where(fn)
    local ok, info = pcall(debug.getinfo, fn, 'S')
    local src = ok and info and info.source or '?'
    return (src:match('([%w_]+)%.lua$') or src:sub(-20)) .. ':' .. tostring(ok and info and info.linedefined or 0)
end

-- Every handler registered from here on is wrapped (the rest of the addon
-- registers after this file has run).
local plain_register = windower.register_event
windower.register_event = function(name, fn, ...)
    if type(fn) ~= 'function' then return plain_register(name, fn, ...) end
    local key = name .. ' ' .. where(fn)
    return plain_register(name, function(...)
        if not rec then return fn(...) end
        return finish(key, clock(), gc_count('count'), fn(...))
    end, ...)
end

-- And every Windower call into the game (windower.ffxi.*), looked up at
-- call time by the rest of the addon.
local function call_done(key, t0, ...)
    local r = rec
    if r then
        local s = stat(r.calls, key)
        local took = clock() - t0
        s.n, s.t = s.n + 1, s.t + took
        if took > s.max then s.max = took end
    end
    return ...
end
pcall(function()
    local wrapped = {}
    for name, fn in pairs(windower.ffxi) do
        if type(fn) == 'function' then
            local key = 'windower.ffxi.' .. name
            wrapped[name] = function(...)
                if not rec then return fn(...) end
                return call_done(key, clock(), fn(...))
            end
        end
    end
    for name, fn in pairs(wrapped) do windower.ffxi[name] = fn end
end)

local function ms(v) return ('%.1f'):format(v * 1000) end

local function top(map, n, by)
    local list = {}
    for k, s in pairs(map) do list[#list + 1] = { k = k, s = s } end
    table.sort(list, function(a, b) return a.s[by] > b.s[by] end)
    local out = {}
    for i = 1, math.min(n, #list) do out[i] = list[i] end
    return out
end

local function write_out(r)
    local now = clock()
    local secs = math.max(now - r.started, 0.001)
    local lines = {}
    local function add(s) lines[#lines + 1] = s end
    add(('MogWatch %s performance measurement, %s, %d seconds'):format(
        _addon.version or '?', os.date('%Y-%m-%d %H:%M'), math.floor(secs + 0.5)))
    add(('frames %d (%.1f a second), hitches over %d ms: %d, worst frame %s ms'):format(
        r.frames, r.frames / secs, HITCH * 1000, r.hitch_count, ms(r.worst)))
    local mine = 0
    for _, s in pairs(r.handlers) do mine = mine + s.t end
    add(('MogWatch: %s ms a second in its handlers; memory %.1f MB at the start, %.1f MB at the end; '
        .. 'made about %d KB a second of garbage; the collector freed memory during %d handler calls')
        :format(ms(mine / secs), r.kb_start / 1024, gc_count('count') / 1024, math.floor(r.made / secs), r.gc_frees))
    add('')
    add('Hitches (frame ms, MogWatch ms in it, KB freed by the collector in it, the biggest parts):')
    for _, h in ipairs(r.hitches) do
        add(('  %+7.1fs  frame %6s ms  MogWatch %6s ms  gc %5d KB  %s'):format(h.at, ms(h.gap), ms(h.mine), h.gc, h.parts))
    end
    add('')
    add('Handlers, by total time (calls, total ms, worst ms, KB made):')
    for _, e in ipairs(top(r.handlers, 25, 't')) do
        add(('  %-44s %6d %9s %8s %8d'):format(e.k, e.s.n, ms(e.s.t), ms(e.s.max), math.floor(e.s.kb)))
    end
    add('')
    add('Windower calls, by total time (calls, total ms, worst ms):')
    for _, e in ipairs(top(r.calls, 25, 't')) do
        add(('  %-44s %6d %9s %8s'):format(e.k, e.s.n, ms(e.s.t), ms(e.s.max)))
    end
    local dir = windower.addon_path .. 'data/'
    if windower.dir_exists and not windower.dir_exists(dir) and windower.create_dir then
        pcall(windower.create_dir, dir)
    end
    local path = dir .. 'perf-' .. os.date('%Y%m%d-%H%M%S') .. '.txt'
    local f = io.open(path, 'w')
    if f then
        f:write(table.concat(lines, '\n'), '\n')
        f:close()
    end
    perf_watch.last_file = path
end

-- Starts a measurement of `seconds` (60 if not given).
function perf_watch.start(seconds)
    seconds = math.max(10, math.min(tonumber(seconds) or 60, 600))
    local now = clock()
    rec = {
        started = now, ends = now + seconds, last_frame = nil,
        frames = 0, worst = 0, hitch_count = 0, hitches = {},
        handlers = {}, calls = {}, made = 0, gc_frees = 0,
        frame = {}, frame_total = 0, frame_gc = 0,
        kb_start = gc_count('count'),
    }
end

function perf_watch.running() return rec ~= nil end

-- Each frame (registered before any other prerender handler, so a frame's
-- work is counted from here to the next frame).
plain_register('prerender', function()
    local r = rec
    if not r then return end
    local now = clock()
    if r.last_frame then
        local gap = now - r.last_frame
        r.frames = r.frames + 1
        if gap > r.worst then r.worst = gap end
        if gap > HITCH then
            r.hitch_count = r.hitch_count + 1
            if #r.hitches < MAX_HITCHES then
                local parts = {}
                for k, t in pairs(r.frame) do parts[#parts + 1] = { k = k, t = t } end
                table.sort(parts, function(a, b) return a.t > b.t end)
                local text = {}
                for i = 1, math.min(4, #parts) do text[i] = parts[i].k .. ' ' .. ms(parts[i].t) end
                r.hitches[#r.hitches + 1] = { at = now - r.started, gap = gap, mine = r.frame_total,
                    gc = math.floor(r.frame_gc), parts = table.concat(text, ', ') }
            end
        end
    end
    r.last_frame = now
    for k in pairs(r.frame) do r.frame[k] = nil end
    r.frame_total, r.frame_gc = 0, 0
    if now >= r.ends then
        rec = nil
        pcall(write_out, r)
    end
end)

plain_register('addon command', function(cmd, arg1)
    if type(cmd) == 'string' and cmd:lower() == 'perf' then
        perf_watch.start(arg1)
    end
end)

return perf_watch
end)()

end }
