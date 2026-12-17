-- MogWatch addon: every currency, read the way the game's own Currencies
-- menu reads them. Part of the MogWatch addon (mogwatch.lua loads it). Runs
-- with the addon's shared table as its globals, so names shared between
-- files are fields of that table; everything else is local to this file.
return { version = '1.11.1', run = function(mw) setfenv(1, mw)
-- When you open Currencies (or Currencies 2) in game, the client sends an
-- empty request (0x10F, 0x115) and the server answers with every currency
-- you hold (0x113, 0x118). MogWatch sends the same two requests:
--   * once a few seconds after the addon loads or you log in, and
--   * when the app's Currency page opens (the app sends the line
--     "MOGREQ1 currencies"), at most once every 30 seconds.
-- It only asks for the lists; nothing in the game changes. The answers are
-- read with Windower's own packet definitions (libs/packets) and passed
-- to the app as 'curm'; the chat-line tracker (modules/currency.lua) keeps
-- counting what you gain in between.

currency_menu = (function()
    local REQUESTS = { 0x10F, 0x115 }
    local GAP = 30                      -- seconds between requests at most
    local RESEND = 20                   -- seconds between resends of the same lists
    local last_ask = -GAP
    local lists = {}                    -- [1] = Currencies, [2] = Currencies 2: label -> number
    local stamp, frozen, burst, next_send = 0, nil, 0, 0

    -- Windower's coroutine.schedule (later, on its own); nothing if it isn't there.
    local function later(fn, seconds)
        if coroutine and coroutine.schedule then coroutine.schedule(fn, seconds) end
    end

    local function logged_in()
        local info = windower.ffxi.get_info()
        return info and info.logged_in and windower.ffxi.get_player() ~= nil
    end

    -- Asks the game for both lists, the way its Currencies menu does.
    -- Returns true when the requests went out.
    local function request()
        local now = os.clock()
        if now - last_ask < GAP or not logged_in() then return false end
        if not packets or not packets.new or not packets.inject then return false end
        last_ask = now
        packets.inject(packets.new('outgoing', REQUESTS[1]))
        later(function()
            if logged_in() then packets.inject(packets.new('outgoing', REQUESTS[2])) end
        end, 1)
        return true
    end

    -- One answer (0x113 or 0x118), already parsed by Windower's packets library.
    local function on_list(which, parsed)
        local out = {}
        for label, v in pairs(parsed) do
            if type(label) == 'string' and type(v) == 'number' and label:sub(1, 1) ~= '_'
               and label ~= 'id' and label ~= 'size' and label ~= 'sync' and v >= 0 then
                out[label] = v
            end
        end
        lists[which] = out
        stamp = stamp + 1
        frozen = nil
        burst = 3                        -- send on the next few frames, then now and then
        return out
    end

    -- For the status frame: the lists, right after they change and every
    -- RESEND seconds after that (so an app started later gets them too).
    local function frame()
        if stamp == 0 then return nil end
        local now = os.clock()
        if burst <= 0 and now < next_send then return nil end
        if burst > 0 then burst = burst - 1 end
        next_send = now + RESEND
        if not frozen then
            frozen = protocol_freeze({ s = stamp, a = lists[1], b = lists[2] })
        end
        return frozen
    end

    -- A line from the app; true when it was this request.
    local function handle_line(line)
        if line ~= 'MOGREQ1 currencies' then return false end
        request()
        return true
    end

    windower.register_event('incoming chunk', function(id, data)
        if (id == 0x113 or id == 0x118) and packets and packets.parse then
            local ok, parsed = pcall(packets.parse, 'incoming', data)
            if ok and type(parsed) == 'table' then pcall(on_list, id == 0x113 and 1 or 2, parsed) end
        end
    end)
    windower.register_event('login', function()
        later(request, 10)
    end)
    later(request, 6)

    return { frame = frame, request = request, handle_line = handle_line, _on_list = on_list }
end)()

end }
