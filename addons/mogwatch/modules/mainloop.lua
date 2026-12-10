-- MogWatch addon: Load, unload and the per-frame send/receive loop.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.6.1', run = function(mw) setfenv(1, mw)
windower.register_event('load', function()
    if not socket then
        print(('MogWatch addon: socket transport unavailable (%s).'):format(socket_source or 'unknown error'))
        return
    end
    if not socket.udp then
        print(('MogWatch addon: UDP status transport unavailable (%s).'):format(socket_source or 'unknown error'))
    else
        print(('MogWatch addon: sending binary UDP status to %s:%d using %s.'):format(host, port, socket_source or 'socket'))
    end
    if not res then
        print('MogWatch addon: the Windower "resources" library did not load; '
            .. 'job/buff/zone names will be blank.')
    end
    last_send = os.clock()
end)

windower.register_event('unload', function()
    was_connected = false
    close_connection()
    close_status_client()
end)

-- Diagnostic flag from earlier isolation tests, confirmed the freeze is
-- fixed by status_warmup_seconds above (no freeze even without this flag).
-- Left here in case it's ever useful again, but should stay false.
local DISABLE_NETWORKING_FOR_TESTING = false

-- A status update that takes over 50 ms holds up the game for that long
-- (addons run on the game's thread). Say so in the chat log, with the
-- parts that took the longest, but at most once every 30 seconds, with a
-- count of the slow updates in between, so it never floods the log.
slow_note_every = 30
local slow_sends, last_slow_note, last_slow_receive_note = 0, -1e9, -1e9

function note_slow_send(took, now)
    slow_sends = slow_sends + 1
    if (now - last_slow_note) < slow_note_every then
        return
    end
    local parts = {}
    for name, t in pairs(send_parts or {}) do
        if t >= 0.005 then
            parts[#parts + 1] = { name = name, t = t }
        end
    end
    table.sort(parts, function(a, b) return a.t > b.t end)
    local text = {}
    for i = 1, math.min(#parts, 3) do
        text[i] = ('%s %d ms'):format(parts[i].name, parts[i].t * 1000)
    end
    local where = #text > 0 and (' (' .. table.concat(text, ', ') .. ')') or ''
    local also = ''
    if last_slow_note > -1e9 and slow_sends > 1 then
        also = (' %d slow updates in the last %d s.'):format(slow_sends, math.floor(now - last_slow_note + 0.5))
    end
    print(('MogWatch: a status update took %d ms%s.%s'):format(took * 1000, where, also))
    last_slow_note, slow_sends = now, 0
end

windower.register_event('prerender', function()
    if DISABLE_NETWORKING_FOR_TESTING then
        return
    end
    local now = os.clock()

    local rt0 = os.clock()
    bridge.guard_tick('receive', receive_commands)
    local rt1 = os.clock()
    if (rt1 - rt0) > 0.05 and (rt1 - last_slow_receive_note) >= slow_note_every then
        last_slow_receive_note = rt1
        print(('MogWatch: handling the app\'s commands took %d ms.'):format((rt1 - rt0) * 1000))
    end

    if (now - last_send) >= send_interval then
        local st0 = os.clock()
        bridge.guard_tick('send', send_status)
        local st1 = os.clock()
        if (st1 - st0) > 0.05 then
            note_slow_send(st1 - st0, st1)
        end
        last_send = now
    end
end)

end }
