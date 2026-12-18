-- MogWatch addon: Load, unload and the per-frame send/receive loop.
-- Part of the MogWatch addon (mogwatch.lua loads it). Runs with the
-- addon's shared table as its globals, so names shared between files
-- are fields of that table; everything else is local to this file.
return { version = '1.12.0', run = function(mw) setfenv(1, mw)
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

-- A status update, or handling the app's commands, that takes over 50 ms
-- holds the game up for that long (addons run on the game's thread). The
-- app is told (perfnotes.lua); nothing is printed in game.

windower.register_event('prerender', function()
    if DISABLE_NETWORKING_FOR_TESTING then
        return
    end
    local now = os.clock()

    local rt0 = os.clock()
    bridge.guard_tick('receive', receive_commands)
    local rt1 = os.clock()
    if (rt1 - rt0) > 0.05 then
        perf_notes.slow('commands', rt1 - rt0, rt1)
    end

    -- A slice of the map dots' reading (dotscan.lua), within its time budget.
    -- (A plain pcall: a problem there mustn't drop the connection.)
    pcall(dot_scan.step)

    if (now - last_send) >= send_interval then
        local st0 = os.clock()
        bridge.guard_tick('send', send_status)
        local st1 = os.clock()
        if (st1 - st0) > 0.05 then
            perf_notes.slow('status', st1 - st0, st1, send_parts)
        end
        last_send = now
    end
end)

end }
